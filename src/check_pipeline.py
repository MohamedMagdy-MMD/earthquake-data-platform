import psycopg
from uuid import uuid4
from database import get_connection
from sync import merge


def run():
    key = "probe-" + uuid4().hex
    def revision(ms, mag):
        return dict(id=key, properties=dict(time=1000, updated=ms, mag=mag,
                    type="earthquake", tsunami=0), geometry=dict(coordinates=[35,28,7]))

    with get_connection() as db:
        try:
            if db.execute("SELECT current_database(),inet_server_port()").fetchone() != ("mmd_earthquake",5432):
                raise RuntimeError("Wrong database")
            db.execute("SELECT pg_advisory_xact_lock(710315)")
            if db.execute("SELECT EXISTS(SELECT FROM staging.pending_events)").fetchone()[0]:
                raise RuntimeError("Run only when queue is empty")
            for ms, mag, added, expected in [(2000,4.1,1,4.1),(2000,4.1,0,4.1),
                                              (4000,4.3,1,4.3),(3000,4.2,1,4.3)]:
                n = merge(db, [revision(ms, mag)])
                db.execute("DROP TABLE pg_temp.incoming")
                actual = db.execute("SELECT magnitude FROM core.earthquakes WHERE event_id=%s",(key,)).fetchone()
                if n != added or actual != (expected,):
                    raise RuntimeError((ms,n,actual))
            db.execute("SAVEPOINT simulated_failure")
            db.execute("INSERT INTO raw.earthquake_events(event_id,source_updated_ms,payload) VALUES (%s,5000,'{}')",(key,))
            try:
                db.execute("CALL core.refresh_incremental()")
            except psycopg.errors.NotNullViolation:
                db.execute("ROLLBACK TO SAVEPOINT simulated_failure")
            else:
                raise RuntimeError("Invalid revision accepted")
        finally:
            db.rollback()
        for table in ("raw.earthquake_events","core.earthquakes","staging.pending_events"):
            if db.execute(f"SELECT 1 FROM {table} WHERE event_id=%s",(key,)).fetchone():
                raise RuntimeError("Rollback check failed")
    print("PASS insert / replay / update / stale revision / invalid input / rollback")


if __name__ == "__main__":
    run()
