# Earthquake Data Platform

**Mohamed Magdy · MMD**  |  Data Engineering

[![Pipeline checks](https://github.com/MohamedMagdy-MMD/earthquake-data-platform/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/MohamedMagdy-MMD/earthquake-data-platform/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/MohamedMagdy-MMD/earthquake-data-platform)](https://github.com/MohamedMagdy-MMD/earthquake-data-platform/releases/latest)

[Sample data](data/sample/events.csv) · [Data dictionary](data/README.md#data-dictionary) · [Reproduce the checks](data/README.md#reproduce-the-pipeline-checks)

[Engineering decisions](docs/decisions.md) · [Monitoring and recovery](docs/operations.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Copyright and attribution](NOTICE.md)

![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-336791?logo=postgresql&logoColor=white)
![PostGIS](https://img.shields.io/badge/PostGIS-3.5-007568)
![Psycopg](https://img.shields.io/badge/Psycopg-3-245F91)
![USGS](https://img.shields.io/badge/USGS-GeoJSON-102F46)
![PowerShell](https://img.shields.io/badge/PowerShell-Task_Scheduler-465B70)

USGS can revise an earthquake's magnitude or location days after the first report. Counting each revision as another earthquake inflates totals. This pipeline keeps the versions it receives, publishes one current row per event, and lets analysts inspect records withheld from the trusted view.

| Current events | Trusted events | Open errors | Pending IDs |
| ---: | ---: | ---: | ---: |
| **1,829,002** | **1,828,998** | **4** | **0** |

[Validation snapshot](docs/validation-snapshot.json) · 1 January 2027 UTC · Last successful sync cursor 31 December 2026, 21:07 UTC

![Animated data pipeline from USGS through Python and PostgreSQL to trusted and spatial views](images/Earthquake-Data-Pipeline.gif)

[Architecture](#system-architecture) · [Ingestion](#data-ingestion) · [Schema](#database-design) · [Revisions](#incremental-loading) · [Quality](#data-quality) · [Storage](#storage) · [Map](#spatial-analysis) · [Indexes](#indexing-strategy) · [Performance](#query-performance) · [Scheduling](#automated-synchronization) · [Results](#final-results-and-validation) · [Run locally](#run-locally)

## System architecture

The [USGS Earthquake Catalog API](https://earthquake.usgs.gov/fdsnws/event/1/) supplies GeoJSON. Python stages the response with PostgreSQL COPY. An insert trigger queues changed IDs. The merge reads only those IDs and chooses the most recent version.

The two views answer different questions. Use `analytics.vw_trusted_events` for reporting and `analytics.vw_spatial_events` to investigate the entire current catalog, including flagged events.

![Architecture showing the raw history, pending queue, current catalog, quality checks and PostGIS branch](images/Earthquake-Architecture.png)

## Data ingestion

[Historical backfill](src/backfill.py) covers 2015–2025 in daily UTC batches. Each successful batch records its date so a restart skips committed work. [Incremental sync](src/sync.py) checks for updates across the full event history. Both loaders acquire the same advisory lock.

A request returning 10,000 features or a limit error causes the loader to split its event-time window in half. A window that cannot safely split raises an error rather than silently dropping records.

![Backfill and incremental fetch paths, retry logic, COPY staging and transactional checkpoints](images/Earthquake-Data-Ingestion.png)

## Database design

The raw key combines `event_id` and `source_updated_ms`. The current table uses only `event_id`. This difference lets one event accumulate revisions without multiplying rows in reports. The seven tables have logical links through the pipeline and no declared foreign keys. [Schema and procedures](sql/01_schema.sql)

![Database diagram with seven tables, primary keys, column types and logical relationships](images/Earthquake-Database-ERD.png)

## Incremental loading

The loader reads the last committed cursor and subtracts one day. The overlap intentionally fetches records again. Three rules control the result.

| Incoming record | Raw history | Current catalog |
| --- | --- | --- |
| Same ID and update timestamp | Keep the first payload | No new queue entry |
| Previously unseen older revision | Retain the revision | Keep the newer version |
| New event or newer revision | Insert the revision | Insert or advance the current row |

The [first recorded sync](docs/sync.csv) received **163,144** features, inserted **137,510** distinct keys and skipped **25,634** conflicts. [Historical baseline](docs/baseline.md)

![Timeline of the overlap and decision paths for duplicates, new records and stale revisions](images/Earthquake-Incremental-Loading.png)

## Data quality

The validation procedure checks every current row. An update earlier than the event or an event in the future blocks the record from the trusted view. Missing magnitude, location or depth produces a warning. A warning alone does not exclude a row.

Each event and rule pair has one exception record. A later successful check sets `resolved_at`. A recurring violation reopens the same record.

![Error and warning rules and the decision to include an event in trusted reporting](images/Earthquake-Data-Quality.png)

## Storage

The seven tables and their associated indexes occupied **2,584.6 MiB**. The raw layer accounted for 1,905.5 MiB, including its primary key. In the current catalog, indexes occupied 349.2 MiB, slightly more than table storage at 324.9 MiB. [Size measurements in bytes](docs/sizes.json)

![PostgreSQL storage by schema, table and index with the spatial index footprint](images/Earthquake-PostgreSQL-Storage.png)

## Spatial analysis

Of 21,095 events with magnitude 5 or greater, **759** fell within 500 km of the magnitude 8.8 Kamchatka epicenter. The count includes the main event and spans the full 2015–2026 observation period. Proximity alone does not establish an aftershock relationship.

![World map of magnitude 5 and larger earthquakes with a radius analysis around Kamchatka](images/Earthquake-PostGIS-Spatial-Analysis.png)

The [PostGIS function](sql/02_spatial.sql) accepts longitude, latitude and kilometers. It converts kilometers to meters for `ST_DWithin`. The map uses [Natural Earth](https://www.naturalearthdata.com/) land boundaries.

```sql
SELECT count(*) AS events_m5_plus,
       count(*) FILTER (WHERE magnitude >= 6) AS events_m6_plus,
       count(*) FILTER (WHERE magnitude >= 7) AS events_m7_plus
FROM analytics.nearby_events(160.2395, 52.4948, 500)
WHERE magnitude >= 5
  AND event_time >= '2015-01-01 00:00+00'
  AND event_time <  '2027-01-01 00:00+00';
```

## Indexing strategy

Twelve B-tree indexes cover identity, range and composite lookups. Two of those are partial indexes. The GiST index supports radius searches on WGS 84 geography. The planner chose a sequential scan for the pending queue lookup. Its primary key still enforces uniqueness.

![Actual index definitions matched to thirteen example query plans](images/Earthquake-Indexing-Strategy.png)

## Query performance

The largest reduction came from filtering magnitude 6 and above in 2023. PostgreSQL could scan a much smaller partial index containing only strong events.

| Query | Sequential scan | Indexed plan | Time saved |
| --- | ---: | ---: | ---: |
| January 2024 | 195.787 ms | 5.573 ms | 97.15% |
| Magnitude ≥ 7 | 178.734 ms | 0.470 ms | 99.74% |
| US network, January 2024 | 241.574 ms | 0.441 ms | 99.82% |
| Magnitude ≥ 6 in 2023 | 200.936 ms | 0.078 ms | 99.96% |

![Log-scale comparison of PostgreSQL execution times with and without index paths](images/Earthquake-Query-Performance.png)

Each query ran four times per mode on one database snapshot. The figures average the last three executions and exclude planning time. Both modes returned the same row counts. These results depend on hardware, cache state and load. The [query text and timings](docs/query-measurements.json) back this chart. [Earlier measurements](docs/benchmark.csv) use a different snapshot. [Example benchmark SQL](sql/09_benchmark.sql)

## Automated synchronization

[The optional Windows task](schedule.ps1) specifies 09:00 local time daily. A successful run commits the data and cursor together. A transaction error rolls back both, and the next attempt starts from the previous cursor. The animation illustrates configured behavior. Automatic scheduling was not verified on the measured installation.

![Animated daily sync showing the database lock, USGS requests, commit and rollback paths](images/Earthquake-Automated-Synchronization.gif)

## Final results and validation

[Reconciliation](sql/08_verify.sql) found no missing IDs, extra IDs, stale revisions or pending work. Four events had update timestamps earlier than their event times. All four remained available for inspection and none appeared in trusted reporting. The 930 warnings comprised 925 missing magnitudes and five missing location names.

![Validation results for catalog consistency, quality exceptions and geographic points](images/Earthquake-Final-Results-Validation.png)

These checks establish internal consistency. They cannot confirm source completeness or real-world location accuracy. A source deletion, merged ID or correction missed by the overlap may require a separate reconciliation. Large responses accumulate in memory, and quality checks still scan the full current catalog.

## Run locally

**Quick verification without the historical download.** After installing the dependencies below, run `python tests/run_postgis.py` with Docker running. This uses a temporary database and synthetic events. The [test and recovery guide](docs/operations.md) explains the checks and their limits.

Use Python 3.14, PostgreSQL 17 on port 5432 and PostGIS 3.5. Create an empty development database named `mmd_earthquake`. Run [the schema installer](sql/01_schema.sql) in that database with permission to create the PostGIS extension.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Set local database credentials in the ignored `.env` file. The [integration probe](src/check_pipeline.py) requires an empty queue and a development database. It checks insertion, replay, newer and stale revisions, invalid input and rollback. Sequences can advance even when test rows roll back.

```powershell
.\.venv\Scripts\python.exe src/check_pipeline.py
.\.venv\Scripts\python.exe src/backfill.py
```

Backfill downloads multiple years of public records. Restart it to resume after interruption. Apply [the spatial setup](sql/02_spatial.sql), run `.\.venv\Scripts\python.exe src/sync.py`, then execute [the verification query](sql/08_verify.sql). Expect zeros in the first four columns. Source updates can change the trusted count.

The published installer, connection helper and backfill consolidate the original local implementation. Measurements come from the working database. A complete rebuild of this package from an empty database has not been verified. The repository distributes code, diagrams and aggregate results only.
