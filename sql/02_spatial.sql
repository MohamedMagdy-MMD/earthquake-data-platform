CREATE INDEX IF NOT EXISTS idx_earthquakes_time ON core.earthquakes(event_time);
CREATE INDEX IF NOT EXISTS idx_earthquakes_magnitude ON core.earthquakes(magnitude);
CREATE INDEX IF NOT EXISTS idx_earthquakes_network_time ON core.earthquakes(network_code,event_time);
CREATE INDEX IF NOT EXISTS idx_earthquakes_strong ON core.earthquakes(event_time) WHERE magnitude>=6;
CREATE INDEX IF NOT EXISTS idx_earthquakes_geography ON core.earthquakes USING gist
 ((ST_SetSRID(ST_MakePoint(longitude,latitude),4326)::geography));
CREATE OR REPLACE VIEW analytics.vw_spatial_events AS
 SELECT e.*, ST_SetSRID(ST_MakePoint(longitude,latitude),4326)::geography AS geolocation FROM core.earthquakes e;
CREATE OR REPLACE FUNCTION analytics.nearby_events(p_longitude float8,p_latitude float8,p_radius_km float8)
RETURNS TABLE(event_id text,event_time timestamptz,magnitude float8,location_name text,distance_km float8)
LANGUAGE sql STABLE AS $$
 SELECT e.event_id,e.event_time,e.magnitude,e.location_name,ST_Distance(e.geolocation,p.g)/1000
 FROM analytics.vw_spatial_events e CROSS JOIN
 (SELECT ST_SetSRID(ST_MakePoint($1,$2),4326)::geography AS g) p
 WHERE ST_DWithin(e.geolocation,p.g,$3*1000)
$$;
ANALYZE core.earthquakes;
