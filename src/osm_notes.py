import csv
import json
import os
from datetime import datetime, timezone

import requests

from src.helpers import log, prompt

"""
OpenStreetMap notes: the open notes on the Isle of Man

Notes are messages left on the map for mappers, such as something to check or a mistake. They aren't part of the map
data (so aren't in the Geofabrik extract or Overpass), and come from the OpenStreetMap API, which needs no account or
token to read them. Each run replaces the last, so notes closed since then drop out.

Who wrote each note and reply is left out of the outputs. It can be seen on the note's page on openstreetmap.org.

The area to look in is under "notes" in sources.json.
"""

data_dir = "data/openstreetmap/"
api_url = "https://api.openstreetmap.org/api/0.6/notes.json"
# the most the API gives in one request
MAX_NOTES = 10000

CSV_COLUMNS = ["id", "url", "lat", "lon", "opened", "last_activity", "replies", "text", "reply_text"]


def openstreetmap_notes(interactive=True):
    if interactive:
        update_text = prompt("Download open OpenStreetMap notes? (y/N) ")
        if update_text != "y":
            return

    with open(data_dir + "sources/sources.json") as fp:
        sources = json.load(fp)["notes"]

    for source in sources:
        log(" - Downloading", source["title"])
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        features = [build_feature(f) for f in fetch_notes(source["bbox"])]
        features.sort(key=lambda f: f["properties"]["id"])
        write_outputs(source, features, timestamp)
        log("    ", len(features), "open notes written")


def fetch_notes(bbox):
    """The open notes in a [south, west, north, east] box, as the API's GeoJSON features."""
    south, west, north, east = bbox
    response = requests.get(api_url, timeout=120, headers={"User-Agent": "Isle of Man Open Data"}, params={
        "bbox": f"{west},{south},{east},{north}",
        "closed": 0,  # only those open now
        "limit": MAX_NOTES,
    })
    response.raise_for_status()
    features = response.json()["features"]
    if len(features) >= MAX_NOTES:
        raise RuntimeError(f"The OpenStreetMap API gave its limit of {MAX_NOTES} notes, so some may be missing")
    return features


def iso_date(text):
    """The API's 2026-12-17 13:35:35 UTC as 2026-12-17T13:35:35Z"""
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def build_feature(note):
    p = note["properties"]
    comments = [{"date": iso_date(c["date"]), "action": c["action"],
                 "text": (c.get("text") or "").replace("\r\n", "\n").strip()} for c in p["comments"]]
    # the first is the note itself, unless a moderator has hidden it
    opening = comments.pop(0) if comments and comments[0]["action"] == "opened" else None
    opened = iso_date(p["date_created"])
    return {
        "type": "Feature",
        "geometry": note["geometry"],
        "properties": {
            "id": p["id"],
            "url": f"https://www.openstreetmap.org/note/{p['id']}",
            "opened": opened,
            "last_activity": comments[-1]["date"] if comments else opened,
            "text": opening["text"] if opening else "",
            # anything since: comments, and the note being closed or reopened
            "replies": comments,
        },
    }


def write_outputs(source, features, timestamp):
    label = source["label"]
    output_dir = data_dir + "outputs/" + label + "/"
    os.makedirs(output_dir, exist_ok=True)

    if "geojson" in source["output_formats"]:
        with open(output_dir + label + ".geojson", "w") as fp:
            json.dump({"type": "FeatureCollection", "timestamp": timestamp, "features": features}, fp, indent=2,
                      ensure_ascii=False)
            fp.write("\n")

    if "csv" in source["output_formats"]:
        with open(output_dir + label + ".csv", "w", newline="") as fp:
            writer = csv.DictWriter(fp, CSV_COLUMNS, quoting=csv.QUOTE_ALL, lineterminator="\n")
            writer.writeheader()
            for f in features:
                p = f["properties"]
                lon, lat = f["geometry"]["coordinates"]
                writer.writerow({**p, "lat": lat, "lon": lon, "replies": sum(1 for r in p["replies"] if r["text"]),
                                 "reply_text": "\n\n".join(f"{r['date'][:10]} ({r['action']}): {r['text']}"
                                                           for r in p["replies"])})
