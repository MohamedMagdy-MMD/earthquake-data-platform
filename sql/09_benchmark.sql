-- Compare the same query with default planner settings and with index paths disabled.
-- Run each mode four times. Discard the first run and average the other three.
BEGIN;
SET LOCAL enable_indexscan = off;
SET LOCAL enable_indexonlyscan = off;
SET LOCAL enable_bitmapscan = off;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF)
SELECT * FROM core.earthquakes WHERE magnitude>=6 AND event_time>='2023-01-01 00:00+00' AND event_time<'2024-01-01 00:00+00';
ROLLBACK;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF)
SELECT * FROM core.earthquakes WHERE magnitude>=6 AND event_time>='2023-01-01 00:00+00' AND event_time<'2024-01-01 00:00+00';
