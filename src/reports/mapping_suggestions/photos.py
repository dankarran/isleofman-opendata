import json
from datetime import date
from functools import lru_cache
from shapely import STRtree
from shapely.geometry import shape
from shapely.ops import nearest_points, transform
from src.reports.mapping_suggestions.metres import LAT_METRES, LON_METRES, metres, to_metres

"""
Mapillary photos near a place, from the image sequences in data/mapillary/

Where each photo was taken isn't in that dataset, only the line of each sequence (a run of photos taken one
after another), so a place has photos if a sequence passes near it, and the links are to Mapillary's map of
the place, not to a photo. The map is filtered to the day of the latest sequence near the place (dateFrom and
dateTo, which include the day itself), so it shows the photos the link describes; the filter can be cleared
there to see any others.

A suggestion's photos are a list of links, each made by link():
  text       what is there: "North end, at Albany Road"
  date       the day of the latest photos, for the map's filter: "2026-08-26"
  when       the same day to show: "26 August 2026"
  pano       whether any of that day's photos are 360°
  lat, lon   where to open Mapillary's map
  since      only for an open note's (note_photos): whether they were taken since it was opened
"""

sequences_file = "data/mapillary/outputs/sequences/sequences.geojson"

# How close to a note photos were taken: what it is about can be seen from further than a sign can be read, and the
# note may not be exactly on it
NOTE_METRES = 50


class Sequences:
    def __init__(self, sequences):
        """sequences: as (properties, geometry in metres)"""
        self.sequences = sequences
        self.tree = STRtree([g for _, g in sequences])
        scores = [p["quality_score"] for p, _ in sequences if p.get("quality_score") is not None]
        self.average_quality = sum(scores) / len(scores) if scores else 0

    def better(self):
        """Only the sequences of above average quality, by Mapillary's own score, for reading signs"""
        return Sequences([s for s in self.sequences if (s[0].get("quality_score") or 0) > self.average_quality])

    def near(self, geometry, distance, since=None):
        """The sequences within a distance (metres) of a place, nearest first; since: only those taken after a
        date (YYYY-MM-DD)"""
        found = [self.sequences[i] for i in self.tree.query(geometry, predicate="dwithin", distance=distance)]
        if since:
            found = [s for s in found if s[0]["captured_at"][:10] > since]
        return sorted(found, key=lambda s: (s[1].distance(geometry), s[0]["sequence_id"]))


@lru_cache(maxsize=1)
def read_sequences():
    with open(sequences_file) as fp:
        features = json.load(fp)["features"]
    return Sequences([(f["properties"], transform(metres, shape(f["geometry"]))) for f in features])


def nearest_on(sequence, geometry):
    """The point of a sequence's line nearest to a place"""
    return nearest_points(sequence[1], geometry)[0]


def link(text, point, near):
    """A link to the latest day's photos from the sequences near a point (in metres)"""
    day = max(p["captured_at"][:10] for p, _ in near)
    taken = date.fromisoformat(day)
    return {"text": text, "date": day, "when": f"{taken.day} {taken:%B %Y}",
            "pano": any(p["is_pano"] for p, _ in near if p["captured_at"][:10] == day),
            "lat": round(point.y / LAT_METRES, 6), "lon": round(point.x / LON_METRES, 6)}


def note_photos(lon, lat, opened):
    """A link to where the latest photos near a note were taken, with whether that was since it was opened, or None"""
    point = to_metres(lon, lat)
    near = read_sequences().near(point, NOTE_METRES)
    if not near:
        return None
    latest = max(near, key=lambda s: s[0]["captured_at"])
    away = round(latest[1].distance(point))
    # the day a note was opened isn't since, as the photos may be from earlier in it
    photos = link(f"{away} m from the note" if away else "At the note", nearest_on(latest, point), near)
    return {**photos, "since": photos["date"] > opened[:10]}
