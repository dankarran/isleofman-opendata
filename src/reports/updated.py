import os
import json
from datetime import datetime, timezone

"""
"Last updated" dates for the reports

A report built from a single source dataset shows when that dataset was taken, where it records it.
Otherwise (several datasets, or no timestamp) it shows the date the page was generated.
"""

# Written by the OpenStreetMap update: when the data was taken (Geofabrik extract or Overpass query)
osm_timestamp_file = "data/openstreetmap/sources/timestamp.json"


def osm_updated():
    """Date of the OpenStreetMap data, or the generation date if it isn't recorded."""
    if os.path.isfile(osm_timestamp_file):
        with open(osm_timestamp_file) as fp:
            timestamp = json.load(fp).get("timestamp")
        if timestamp:
            when = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            return {"date": when.date().isoformat(), "basis": "OpenStreetMap data"}
    return generated()


def generated():
    """Today's date, for pages built from several datasets."""
    return {"date": datetime.now(timezone.utc).date().isoformat(), "basis": "generated"}


def format_date(iso_date):
    d = datetime.fromisoformat(iso_date)
    return f"{d.day} {d:%B %Y}"


def updated_html(updated):
    """The date a report was last updated, with what it is the date of (left out on narrow screens)."""
    note = {"OpenStreetMap data": "date of the OpenStreetMap data",
            "OpenStreetMap notes": "date the notes were downloaded"}.get(updated["basis"], "date the page was generated")
    return f"""Last updated {format_date(updated['date'])} <span class="wide">({note})</span>"""
