"""Incremental sync for the existing MMD PostgreSQL 17 database."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import logging

UTC = timezone.utc
ROOT = Path(__file__).resolve().parents[1]
START = datetime(2015, 1, 1, tzinfo=UTC)
URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"


def fetch(session, start, end, since):
    params = dict(format="geojson", eventtype="earthquake", nodata=204,
                  starttime=start.isoformat(), endtime=end.isoformat(),
                  updatedafter=since.isoformat(), limit=10000)
    response = session.get(URL, params=params, timeout=(10, 90))
    if response.status_code == 204:
        return []
    if response.status_code != 400:
        response.raise_for_status()
        events = response.json()["features"]
        if not isinstance(events, list):
            raise ValueError("Unexpected GeoJSON response")
        if len(events) < 10000:
            return events
    elif "limit" not in response.text.lower():
        response.raise_for_status()
    if end - start <= timedelta(minutes=1):
        raise ValueError("Cannot safely split this event window")
    mid = start + (end - start) / 2
    return fetch(session, start, mid, since) + fetch(session, mid, end, since)


def merge(db, events):
    from psycopg.types.json import Jsonb
    with db.cursor() as cur:
        cur.execute("""CREATE TEMP TABLE incoming
            (id text, ms bigint, body jsonb) ON COMMIT DROP""")
        with cur.copy("COPY incoming FROM STDIN") as stream:
            for row in events:
                stream.write_row((row["id"], row["properties"]["updated"], Jsonb(row)))
        cur.execute("""INSERT INTO raw.earthquake_events(event_id, source_updated_ms, payload)
            SELECT id, ms, body FROM incoming ORDER BY id, ms ON CONFLICT DO NOTHING""")
        inserted = cur.rowcount
        cur.execute("CALL core.refresh_incremental()")
        return inserted


def main():
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
    from database import get_connection

    with get_connection() as db, requests.Session() as session:
        db.autocommit = True
        if db.execute("SELECT current_database(),inet_server_port()").fetchone() != ("mmd_earthquake",5432):
            raise RuntimeError("Check the database and port in .env")
        if not db.execute("SELECT pg_try_advisory_lock(710315)").fetchone()[0]:
            raise RuntimeError("Another sync is running")
        session.mount("https://", HTTPAdapter(max_retries=Retry(
            total=4, backoff_factor=1, status_forcelist=[429,500,502,503,504])))
        db.execute("""CREATE TABLE IF NOT EXISTS audit.usgs_sync
            (id int PRIMARY KEY CHECK(id=1), cursor_at timestamptz NOT NULL)""")
        cursor = db.execute("SELECT cursor_at FROM audit.usgs_sync WHERE id=1").fetchone()
        end = datetime.now(UTC)
        # First catch-up covers new events in 2026 and older events revised since then.
        since = (cursor[0] if cursor else datetime(2026,1,1,tzinfo=UTC)) - timedelta(days=1)
        if since >= end:
            raise RuntimeError("Check system time and sync cursor")
        events = fetch(session, START, end, since)
        with db.transaction():
            inserted = merge(db, events)
            db.execute("CALL quality.validate_events()")
            db.execute("""INSERT INTO audit.usgs_sync VALUES(1,%s)
                ON CONFLICT(id) DO UPDATE SET cursor_at=excluded.cursor_at""",(end,))
        logging.info("received=%d inserted=%d cursor=%s", len(events), inserted, end)


if __name__ == "__main__":
    (ROOT/"logs").mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(ROOT/"logs"/"sync.log"),logging.StreamHandler()])
    try:
        main()
    except Exception:
        logging.exception("Sync failed")
        raise
