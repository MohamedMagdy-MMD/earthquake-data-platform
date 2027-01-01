# Earthquake catalog

[Open events.csv](sample/events.csv) · [Full setup](../README.md#run-locally) · [Operations](../docs/operations.md)

1,000 distinct events from the [USGS catalog](https://earthquake.usgs.gov/fdsnws/event/1/), projected from core.earthquakes. The first 1,000 IDs in sort order with magnitude ≥ 5, known depth and update time at or after origin. This is a stable teaching subset, not a representative seismic sample or a raw GeoJSON feed.

## Data dictionary

Field | Type | Meaning
--- | --- | ---
event_id | text | USGS identifier and current catalog key
event_time | timestamptz | UTC earthquake origin
updated_time | timestamptz | UTC source revision time
magnitude | float8 | Reported magnitude, scale may vary
longitude | float8 | Degrees east, −180 to 180
latitude | float8 | Degrees north, −90 to 90
depth_km | float8 | Depth in kilometers

## Check the sample offline

From the repository root with Python 3.12 or newer, run the following without credentials or services.

```sh
python data/check_sample.py
```

Count events of magnitude 6 or higher. Revisions share an event ID, so the full pipeline also uses the source update timestamp for raw history.

## Reproduce the pipeline checks

Use a fresh virtual environment and Docker with Linux containers. Run from the repository root. The commands below exercise the project independently of the small sample.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python tests/run_postgis.py
```

The isolated PostGIS test uses synthetic inputs for revision ordering, replay and rollback. For historical ingestion, follow the database setup in the main guide. A later USGS extract may include corrections.
