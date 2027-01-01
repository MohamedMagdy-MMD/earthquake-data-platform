"""Read-only warehouse check. Emit JSON and exit nonzero on an unhealthy sync."""
import json
import logging
from pathlib import Path

VERIFY = (Path(__file__).resolve().parents[1] / "sql/08_verify.sql").read_text()


def check(db, max_hours=36):
    with db.transaction():
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        missing, extra, stale, pending, trusted = db.execute(VERIFY).fetchone()
        age, errors, warnings, leaks = db.execute("""
            SELECT (SELECT extract(epoch FROM now()-cursor_at)/3600
                    FROM audit.usgs_sync WHERE id=1),
                   count(*) FILTER (WHERE severity='ERROR'),
                   count(*) FILTER (WHERE severity='WARNING'),
                   count(*) FILTER (WHERE severity='ERROR' AND EXISTS
                       (SELECT FROM analytics.vw_trusted_events t WHERE t.event_id=q.event_id))
            FROM quality.event_exceptions q WHERE resolved_at IS NULL
        """).fetchone()
    healthy = (age is not None and 0 <= age <= max_hours and trusted > 0
               and not any((missing, extra, stale, pending, leaks)))
    return dict(healthy=healthy, cursor_age_hours=float(age) if age is not None else None,
                missing=missing, extra=extra, stale=stale, pending=pending,
                trusted=trusted, errors=errors, warnings=warnings, leaked_errors=leaks)


def main():
    from database import get_connection
    with get_connection() as db:
        result = check(db)
    print(json.dumps(result))
    if result["errors"] or result["warnings"]:
        logging.warning("Review open exceptions in quality.event_exceptions")
    if not result["healthy"]:
        raise SystemExit("ALERT: check the sync cursor, queue and trusted catalog")


if __name__ == "__main__":
    main()
