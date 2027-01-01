from datetime import datetime, timedelta
from time import perf_counter, sleep
import requests
from database import get_connection
from sync import UTC, START, fetch, merge


def run():
    with get_connection() as db, requests.Session() as session:
        db.autocommit = True
        if not db.execute("SELECT pg_try_advisory_lock(710315)").fetchone()[0]:
            raise RuntimeError("Another loader holds the lock")
        done = {r[0] for r in db.execute("SELECT batch_date FROM audit.backfill_log")}
        for i in range((datetime(2026,1,1,tzinfo=UTC)-START).days):
            day = START + timedelta(days=i)
            if day.date() in done:
                continue
            start = perf_counter()
            rows = fetch(session, day, day+timedelta(days=1)-timedelta(milliseconds=1),
                         START-timedelta(days=365))
            with db.transaction():
                n = merge(db, rows)
                db.execute("""INSERT INTO audit.backfill_log
                    (batch_date,source_records,inserted_records,execution_seconds) VALUES(%s,%s,%s,%s)""",
                    (day.date(),len(rows),n,perf_counter()-start))
            print(day.date(), n, flush=True)
            sleep(.5)
        db.execute("CALL quality.validate_events()")


if __name__ == "__main__":
    run()
