# Reviewing changes

Report reproducible issues with the Python, PostgreSQL and PostGIS versions, expected behavior and a minimal synthetic example. Remove credentials, hostnames and raw feed responses.

Before proposing a change, run both [test commands](docs/operations.md#release-checks). Include a failing regression case for a bug. For schema changes describe migration, rollback and the effect on historical revisions. For index changes include query plans and comparable row counts.

See the [rights notice](NOTICE.md) before reusing project materials.
