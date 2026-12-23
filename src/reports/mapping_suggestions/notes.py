import json
from datetime import date
from src.reports.mapping_suggestions import fixme
from src.reports.mapping_suggestions.construction import age_text, as_date
from src.reports.mapping_suggestions.photos import note_photos

"""
Notes to resolve, of two kinds

  note   an open note on OpenStreetMap: a message left at a spot on the map, by someone who may not edit it. It isn't
         on any feature, so a suggestion for one has no elements, but the note's id (osm_note) instead. It has a link
         to Mapillary if photos were taken near it, as in the OpenStreetMap notes report
  fixme  a fixme tag on a feature, left by a mapper (see fixme.py)

Both are listed with the oldest first, the open notes before the fixmes.
"""

STATUSES = {
    "note": "Open note",
    "fixme": "Fixme tag",
}

notes_file = "data/openstreetmap/outputs/notes/notes.geojson"
# Longest title, taken from the start of the note
TITLE_LENGTH = 70


def find(task):
    return open_notes() + fixme.find(task)


def shorten(text):
    if len(text) <= TITLE_LENGTH:
        return text
    return text[:TITLE_LENGTH].rsplit(" ", 1)[0].rstrip(" ,.;:-") + "…"


def open_notes(today=None):
    today = today or date.today()
    with open(notes_file) as fp:
        features = json.load(fp)["features"]

    suggestions = []
    for f in sorted(features, key=lambda f: (f["properties"]["opened"], f["properties"]["id"])):
        p = f["properties"]
        lon, lat = f["geometry"]["coordinates"]
        text = " ".join(p["text"].split())
        title = shorten(text) or f"Note {p['id']}"
        opened = as_date(p["opened"])
        about = [f"\u201c{text}\u201d"] if title != text and text else []
        about.append(f"Opened {opened.isoformat()}, {age_text((today - opened).days)} ago.")
        replies = [r for r in p["replies"] if r["text"]]
        if replies:
            last = replies[-1]
            about.append(f"{'Reply' if len(replies) == 1 else f'{len(replies)} replies, the last'} on "
                         f"{last['date'][:10]}: \u201c{' '.join(last['text'].split())}\u201d")
        photos = note_photos(lon, lat, p["opened"])
        suggestions.append({
            "elements": [],
            "osm_note": p["id"],
            "lat": lat,
            "lon": lon,
            "title": title,
            "status": "note",
            "note": " ".join(about),
            "tags": {},
            "photos": [photos] if photos else [],
        })
    return suggestions
