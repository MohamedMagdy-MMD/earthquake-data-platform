# Operating the catalog

## Release checks

From the project root with dependencies installed, run the same checks as GitHub Actions.

```sh
python -m unittest discover -s tests -v
python tests/run_postgis.py
```

The second command requires Docker with Linux containers. It starts a disposable PostgreSQL 17 / PostGIS 3.5 instance on a random loopback port. A random password and synthetic events keep tests independent of local credentials and USGS availability. The runner stops the container after the suite. The database probe checks exact replay, newer and older revisions, invalid input and rollback.

CI runs for main pushes, pull requests, weekly checks and manual dispatches. Version tags rerun tests before publishing source through GitHub Releases. No job connects to the operational database.

## Monitoring and triage

After the initial backfill and first sync, run `python src/health.py` with the same local environment as the loader. The check uses a consistent read-only snapshot. It reads the entire revision index and catalog, so schedule it away from peak usage.

| Signal | Response |
| --- | --- |
| Exit 0 | Cursor within 36 hours, trusted rows present, queue empty, latest revisions aligned and no errors in trusted reporting. |
| Warning on stderr | Inspect open quality exceptions. Counts are per rule. Excluded records can coexist with a healthy pipeline. |
| Nonzero exit | Investigate the JSON checks or connection error. A missing cursor, clock reversal or lag over 36 hours requires attention. |

The 36-hour threshold allows 12 hours of delay beyond the daily schedule. Cursor freshness measures loader activity, not USGS completeness. Run the monitor independently of ingestion to detect missed starts. The optional [Windows monitor](../monitor.ps1) registers a separate local check and records alerts in logs/health.log. No external notification service is configured.

## Recovery

| Failure | Action | Verify |
| --- | --- | --- |
| USGS timeout, throttling or 5xx | Inspect logs/sync.log. After bounded HTTP retries, rerun sync once service recovers. | Cursor advances after commit. |
| Query exceeds the record limit | Inspect the affected interval. The fetcher bisects until one minute, then stops if unsafe. Investigate before resuming. | No truncated response is committed. |
| Invalid payload or interrupted transaction | Inspect the failing record locally. Fix the source or parser and rerun from the last committed cursor. Never advance it manually to bypass errors. | Reconciliation shows zero stale or missing keys. |
| Another loader holds the lock | Check the active backfill or sync. Wait for it to finish. | A single loader obtains the lock. |
| Interrupted historical load | Restart backfill. Committed days are skipped. | Check audit.backfill_log and run validation after completion. |
| Suspected missing revision outside the overlap | Compare affected IDs against the source in an isolated database before planning a historical reload. | Review source deletions and merged IDs separately. |

## Four timestamp exceptions

In the [published snapshot](validation-snapshot.json), four records had an update time before the event time. Retain those payloads for investigation and exclude them from trusted reporting. The 925 missing magnitudes and five missing locations are warnings. Review them by rule before selecting an analytical denominator.

```sql
SELECT q.event_id, q.rule_code, e.event_time, e.updated_time
FROM quality.event_exceptions q
JOIN core.earthquakes e USING (event_id)
WHERE q.resolved_at IS NULL AND q.severity = 'ERROR'
ORDER BY q.event_id;
```

Compare the timestamps with the latest source revision. A newer valid revision replaces the current row. Validation sets resolved_at and restores eligibility when all errors clear. The integration test exercises this path with synthetic data. Historical exceptions remain visible in the snapshot. The spatial function queries the full catalog, so join its results to analytics.vw_trusted_events by event_id for trusted-only reporting.
