WITH latest AS (
 SELECT event_id, max(source_updated_ms) AS ms
 FROM raw.earthquake_events GROUP BY event_id
)
SELECT count(*) FILTER (WHERE c.event_id IS NULL) AS missing_core,
 count(*) FILTER (WHERE l.event_id IS NULL) AS extra_core,
 count(*) FILTER (WHERE l.ms <> c.source_updated_ms) AS stale_core,
 (SELECT count(*) FROM staging.pending_events) AS pending,
 (SELECT count(*) FROM analytics.vw_trusted_events) AS trusted
FROM latest l FULL JOIN core.earthquakes c USING(event_id);
