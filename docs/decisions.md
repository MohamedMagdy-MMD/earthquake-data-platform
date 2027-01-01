# Engineering decisions

| Choice | Why | Trade-off and review trigger |
| --- | --- | --- |
| Store each received event ID and source update time once | A repeated response adds no raw revision. A later correction remains auditable. | Different payloads sharing the same key are ignored. Investigate if the source stops advancing its timestamp. |
| Revisit a day of updates across the entire event history | Old earthquakes can receive new revisions. An event-time-only cursor would miss them. | Additional reads buy overlap. Corrections arriving outside it need reconciliation. |
| Refresh queued IDs and validate before committing the cursor | A failed sync can replay from its previous checkpoint. | One writer and a full quality scan limit throughput. Measure validation time before moving to incremental rules. |
| Separate warnings from errors | Missing optional fields should not remove otherwise usable events. | Consumers must account for nulls. Spatial results require a separate trusted-ID filter. |

## Index selection

Use the [spatial definitions](../sql/02_spatial.sql) alongside the [benchmark queries](../sql/09_benchmark.sql). Time and magnitude B-trees support independent filters. The network/time index puts equality before the date range. A smaller time index covers magnitude ≥ 6 when the predicate implies that condition. GiST on geography supports distance filtering in metres. The partial exception index targets unresolved records.

Indexes add storage and write costs. The [four measured workloads](benchmark.csv) compare baseline and planner execution on one installation. They do not measure GiST speedup. Compare returned rows, buffers and repeated timings on representative hardware before changing indexes. Avoid using machine-specific millisecond thresholds in hosted CI.
