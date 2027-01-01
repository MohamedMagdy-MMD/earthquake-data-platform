# MMD | Earthquake revision pipeline
Mohamed Magdy · PostgreSQL 17 · PostGIS 3.5 · Python

A late revision can change a previously published magnitude. Raw storage retains distinct (event ID, update timestamp) pairs. The queue drives a conditional upsert so older revisions cannot overwrite newer values.

## Baseline before live sync
The 2015–2025 UTC load completed 4,018 daily batches. Raw and core each contained 1,691,492 events. Four automatic records from network mb had negative update intervals. They remain in core for review. Missing magnitude generated 911 warnings. The trusted view returned 1,691,488 events. Two successful procedure calls left an empty queue. The last call affected zero rows in 2 ms.

The 127 MB GiST index supports radius queries. Counts within 500 km were 17 for Riyadh, 63 for Jeddah and 39 for Cairo. See docs/benchmark.csv for the original warm-run comparison. The 2023 magnitude >= 6 query separately confirmed idx_earthquakes_strong with 147 rows, 129 shared hits and 0.303 ms execution. Timings depend on cache state and hardware.

## Scope
The first sync requests revisions since 2025-12-31 UTC for event times from 2015 onward, including 2026 events. Later calls replay a 24-hour overlap. The cursor commits with raw, core and quality changes. SQL errors roll back the batch. Failures are logged locally. Quality checks still scan all core rows. Large responses split by event time and are collected in memory. Equal keys keep the first payload. Deletions, merged event IDs and historical revisions outside the overlap require separate reconciliation. Filter event_time to [2015-01-01, 2026-01-01) UTC for historical reporting. Export a snapshot before sync if exact baseline values matter.

Source https://earthquake.usgs.gov/fdsnws/event/1/
