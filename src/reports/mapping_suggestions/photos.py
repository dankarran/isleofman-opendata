import json
from datetime import date
from functools import lru_cache
from shapely import STRtree
from shapely.geometry import shape
from shapely.ops import nearest_points, transform
from src.reports.mapping_suggestions.metres import LAT_METRES, LON_METRES, metres

"""
Mapillary photos near a place, from the image sequences in data/mapillary/

Where each photo was taken isn't in that dataset, only the line of each sequence (a run of photos taken one
after another), so a place has photos if a sequence passes near it, and the links are to Mapillary's map of
the place, not to a photo.

A suggestion's photos are a list of links, each made by link():
  text       what is there: "North end, at Albany Road"
  when       when the latest of the photos were taken: "2023", "August 2026"
  pano       whether any of the photos are 360°
  lat, lon   where to open Mapillary's map
"""

sequences_file = "data/mapillary/outputs/sequences/sequences.geojson"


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


def link(text, point, near, when="%Y"):
    """A link for the sequences near a point (in metres); when: the format of the date of the latest"""
    latest = max(p["captured_at"] for p, _ in near)
    return {"text": text, "when": date.fromisoformat(latest[:10]).strftime(when),
            "pano": any(p["is_pano"] for p, _ in near),
            "lat": round(point.y / LAT_METRES, 6), "lon": round(point.x / LON_METRES, 6)}
