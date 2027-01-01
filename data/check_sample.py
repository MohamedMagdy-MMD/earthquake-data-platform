from pathlib import Path
import sys
import csv
import re
from datetime import datetime
from math import isfinite

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
sample = root / "data/sample/events.csv"
if not __debug__:
    raise RuntimeError("Run without -O to enable validation")

with sample.open(encoding="utf8", newline="") as stream:
    rows = list(csv.DictReader(stream))
assert len(rows) == len({r["event_id"] for r in rows}) == 1000
for r in rows:
    assert list(r) == "event_id event_time updated_time magnitude longitude latitude depth_km".split()
    assert re.fullmatch(r"[a-zA-Z0-9_-]+", r["event_id"])
    assert datetime.fromisoformat(r["updated_time"]) >= datetime.fromisoformat(r["event_time"])
    assert -180 <= float(r["longitude"]) <= 180 and -90 <= float(r["latitude"]) <= 90
    assert 5 <= float(r["magnitude"]) < 11 and isfinite(float(r["depth_km"]))
print("1000 unique events, M6+:", sum(float(r["magnitude"]) >= 6 for r in rows))
