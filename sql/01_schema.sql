BEGIN;
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS analytics;
CREATE SCHEMA IF NOT EXISTS quality;
CREATE SCHEMA IF NOT EXISTS audit;
CREATE TABLE IF NOT EXISTS raw.earthquake_events(
 event_id text, source_updated_ms bigint, payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
 ingested_at timestamptz NOT NULL DEFAULT now(), CONSTRAINT pk_earthquake_events PRIMARY KEY(event_id,source_updated_ms));
CREATE TABLE IF NOT EXISTS core.earthquakes(
 event_id text PRIMARY KEY, event_time timestamptz NOT NULL, updated_time timestamptz NOT NULL,
 magnitude float8, magnitude_type text, location_name text,
 longitude float8 NOT NULL CHECK(longitude BETWEEN -180 AND 180),
 latitude float8 NOT NULL CHECK(latitude BETWEEN -90 AND 90), depth_km float8,
 significance integer, tsunami smallint CHECK(tsunami IN (0,1)), event_status text, event_type text,
 network_code text, felt_reports integer, alert_level text, source_updated_ms bigint NOT NULL,
 processed_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS staging.pending_events(event_id text PRIMARY KEY,queued_at timestamptz DEFAULT clock_timestamp());
CREATE TABLE IF NOT EXISTS audit.pipeline_runs(run_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 started_at timestamptz DEFAULT clock_timestamp(),finished_at timestamptz,affected_rows bigint,execution_seconds numeric(12,3),status text);
CREATE TABLE IF NOT EXISTS audit.backfill_log(batch_date date PRIMARY KEY,source_records integer,inserted_records integer,
 execution_seconds numeric(12,3),completed_at timestamptz DEFAULT clock_timestamp());
CREATE OR REPLACE FUNCTION staging.enqueue_event() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 INSERT INTO staging.pending_events(event_id) VALUES(NEW.event_id)
 ON CONFLICT(event_id) DO UPDATE SET queued_at=clock_timestamp();
 RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER trg_enqueue_event AFTER INSERT ON raw.earthquake_events
 FOR EACH ROW EXECUTE FUNCTION staging.enqueue_event();
CREATE OR REPLACE PROCEDURE core.refresh_earthquakes() LANGUAGE plpgsql AS $$
BEGIN
 INSERT INTO staging.pending_events(event_id) SELECT DISTINCT event_id FROM raw.earthquake_events ON CONFLICT DO NOTHING;
 CALL core.refresh_incremental();
END $$;
CREATE OR REPLACE PROCEDURE core.refresh_incremental() LANGUAGE plpgsql AS $$
DECLARE started timestamptz := clock_timestamp(); n bigint;
BEGIN
 WITH queue AS (DELETE FROM staging.pending_events RETURNING event_id),
 latest AS (SELECT DISTINCT ON(event_id) event_id,source_updated_ms,payload
 FROM raw.earthquake_events JOIN queue USING(event_id) ORDER BY event_id,source_updated_ms DESC)
 INSERT INTO core.earthquakes AS c(event_id,event_time,updated_time,magnitude,magnitude_type,location_name,
 longitude,latitude,depth_km,significance,tsunami,event_status,event_type,network_code,felt_reports,alert_level,source_updated_ms)
 SELECT event_id,to_timestamp((payload#>>'{properties,time}')::bigint/1000.0),to_timestamp(source_updated_ms/1000.0),
 (payload#>>'{properties,mag}')::float8,payload#>>'{properties,magType}',payload#>>'{properties,place}',
 (payload#>>'{geometry,coordinates,0}')::float8,(payload#>>'{geometry,coordinates,1}')::float8,
 (payload#>>'{geometry,coordinates,2}')::float8,(payload#>>'{properties,sig}')::int,
 (payload#>>'{properties,tsunami}')::smallint,payload#>>'{properties,status}',payload#>>'{properties,type}',
 payload#>>'{properties,net}',(payload#>>'{properties,felt}')::int,payload#>>'{properties,alert}',source_updated_ms
 FROM latest WHERE true ON CONFLICT(event_id) DO UPDATE SET
 (event_time,updated_time,magnitude,magnitude_type,location_name,longitude,latitude,depth_km,significance,tsunami,
 event_status,event_type,network_code,felt_reports,alert_level,source_updated_ms,processed_at)=
 (excluded.event_time,excluded.updated_time,excluded.magnitude,excluded.magnitude_type,excluded.location_name,
 excluded.longitude,excluded.latitude,excluded.depth_km,excluded.significance,excluded.tsunami,excluded.event_status,
 excluded.event_type,excluded.network_code,excluded.felt_reports,excluded.alert_level,excluded.source_updated_ms,clock_timestamp())
 WHERE excluded.source_updated_ms>c.source_updated_ms;
 GET DIAGNOSTICS n=ROW_COUNT;
 INSERT INTO audit.pipeline_runs(started_at,finished_at,affected_rows,execution_seconds,status)
 VALUES(started,clock_timestamp(),n,extract(epoch FROM clock_timestamp()-started),'SUCCESS');
END $$;
CREATE TABLE IF NOT EXISTS quality.event_exceptions(event_id text,rule_code text,severity text,observed_value text,
 detected_at timestamptz DEFAULT now(),resolved_at timestamptz,PRIMARY KEY(event_id,rule_code));
CREATE OR REPLACE PROCEDURE quality.validate_events() LANGUAGE plpgsql AS $$
BEGIN
 CREATE TEMP TABLE violations ON COMMIT DROP AS
 SELECT e.event_id,v.rule_code,v.severity,v.observed_value FROM core.earthquakes e
 CROSS JOIN LATERAL (VALUES
 ('INVALID_UPDATE_TIME','ERROR',updated_time::text,updated_time<event_time),
 ('FUTURE_EVENT','ERROR',event_time::text,event_time>now()),
 ('MISSING_MAGNITUDE','WARNING',NULL,magnitude IS NULL),
 ('MISSING_LOCATION','WARNING',location_name,nullif(trim(location_name),'') IS NULL),
 ('MISSING_DEPTH','WARNING',NULL,depth_km IS NULL)) v(rule_code,severity,observed_value,failed)
 WHERE v.failed;
 INSERT INTO quality.event_exceptions(event_id,rule_code,severity,observed_value)
 SELECT * FROM violations WHERE true ON CONFLICT(event_id,rule_code) DO UPDATE SET
 severity=excluded.severity,observed_value=excluded.observed_value,resolved_at=NULL;
 UPDATE quality.event_exceptions q SET resolved_at=now() WHERE resolved_at IS NULL
 AND NOT EXISTS(SELECT FROM violations v WHERE (q.event_id,q.rule_code)=(v.event_id,v.rule_code));
 DROP TABLE pg_temp.violations;
END $$;
CREATE OR REPLACE VIEW analytics.vw_trusted_events AS SELECT * FROM core.earthquakes c
 WHERE NOT EXISTS(SELECT FROM quality.event_exceptions q WHERE q.event_id=c.event_id AND severity='ERROR' AND resolved_at IS NULL);
CREATE INDEX IF NOT EXISTS idx_active_exceptions
 ON quality.event_exceptions(event_id,severity) WHERE resolved_at IS NULL;
COMMIT;
