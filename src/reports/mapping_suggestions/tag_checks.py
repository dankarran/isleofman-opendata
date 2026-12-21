import json
import math
from shapely import STRtree
from shapely.geometry import Point, shape
from shapely.ops import transform, unary_union
from src.reports.mapping_suggestions.street_ends import StreetEnds

"""
Tag checks: a simple kind of task set up entirely in tasks.py

A tag check looks through one of the OpenStreetMap datasets (data/openstreetmap/outputs/<dataset>/) for
features that have some tags but not others, such as name:gv:signed=yes without name:gv. Ways of the same
street are often split up, so features with the same value of a tag (such as name) close to each other can
be grouped into one suggestion. A group counts as having a tag if any of its features has it, so a street
with the tag on some of its ways is left out.

Optionally, suggestions can be split by whether they are near other features in the dataset (such as streets
that already have a Manx name), with those near them listed first.

Optionally, a suggestion about a street can have links to Mapillary at its ends, where there are photos
(street_ends.py).
"""

outputs_dir = "data/openstreetmap/outputs/"

# Features grouped by group_by are joined when their lines or points are this close (metres)
GROUP_METRES = 100

# Degrees to metres, near enough on the Isle of Man
LAT_METRES = 111320
LON_METRES = LAT_METRES * math.cos(math.radians(54.25))


def matches(props, where):
    """where: {key: value}, where value is a string, a list of strings, True (any value) or False (absent)"""
    for key, wanted in where.items():
        value = props.get(key)
        if wanted is True:
            if not value:
                return False
        elif wanted is False:
            if value:
                return False
        elif isinstance(wanted, (list, tuple, set)):
            if value not in wanted:
                return False
        elif value != wanted:
            return False
    return True


def metres(x, y):
    """Longitude and latitude to metres (for distances only)"""
    return x * LON_METRES, y * LAT_METRES


def to_metres(lon, lat):
    return Point(metres(lon, lat))


def read(dataset):
    """The dataset's features as (properties, geometry in metres)."""
    with open(f"{outputs_dir}{dataset}/{dataset}.geojson") as fp:
        features = json.load(fp)["features"]
    return [(f["properties"], transform(metres, shape(f["geometry"]))) for f in features]


def group(features, key):
    """Lists of features with the same value of key whose geometries are within GROUP_METRES of one another
    (chained, so the ways of a long street join up)."""
    by_value = {}
    for f in features:
        by_value.setdefault(f[0].get(key) or id(f), []).append(f)

    groups = []
    for same in by_value.values():
        parts = []
        for f in same:
            joined = [g for g in parts if any(f[1].distance(h[1]) <= GROUP_METRES for h in g)]
            for g in joined:
                parts.remove(g)
            parts.append([f] + [h for g in joined for h in g])
        groups += parts
    return groups


def find(task):
    options = task["options"]
    features = read(options["dataset"])
    missing = options.get("missing", [])
    if options.get("group_by"):
        found = [f for f in features if matches(f[0], options.get("where", {}))]
        groups = [g for g in group(found, options["group_by"])
                  if not any(p.get(key) for p, _ in g for key in missing)]
    else:
        where = {**options.get("where", {}), **{key: False for key in missing}}
        groups = [[f] for f in features if matches(f[0], where)]

    near = options.get("near")
    if near:
        others = [(p, g) for p, g in features if matches(p, near["where"])]
        tree = STRtree([g for _, g in others])

    street_ends = StreetEnds(features, metres) if options.get("street_photos") else None

    suggestions = []
    for g in groups:
        g.sort(key=lambda f: (f[0]["osm_type"], int(f[0]["osm_id"])))
        first = g[0][0]
        props = [p for p, _ in g]
        suggestion = {
            "elements": [{"type": p["osm_type"], "id": p["osm_id"]} for p in props],
            "lat": sum(float(p["lat"]) for p in props) / len(props),
            "lon": sum(float(p["lon"]) for p in props) / len(props),
            "title": first.get(options.get("title_tag", "name")) or f"{first['osm_type']} {first['osm_id']}",
            "note": options.get("note", ""),
            "current": {k: first[k] for k in options.get("show_tags", []) if first.get(k)},
            "tags": {},
        }
        if near:
            # the nearest of the other features, named in the note (such as the street with a Manx name, a clue to
            # which end of this one is likelier to be signed in Manx)
            here = unary_union([geometry for _, geometry in g])
            nearest = tree.nearest(here) if others else None
            away = here.distance(others[nearest][1]) if nearest is not None else math.inf
            suggestion["status"] = "near" if away <= near["metres"] else "other"
            if suggestion["status"] == "near":
                other = others[nearest][0]
                name = other.get("name") or "a feature"
                gv = other.get("name:gv")
                fields = {k.replace(":", "_"): v for k, v in other.items() if isinstance(v, str)}
                fields.update(metres=round(away), name=name,
                              label=f"{name} ({gv})" if gv and gv != name else name,
                              distance="Next to" if away < 1 else f"{round(away)} m from")
                text = near["note"].format(**fields)
                suggestion["note"] = (suggestion["note"] + " " + text).strip()
        if street_ends:
            suggestion["photos"] = [
                {"end": f["end"], "at": f["at"], "year": f["year"], "pano": f["pano"],
                 "lat": round(f["y"] / LAT_METRES, 6), "lon": round(f["x"] / LON_METRES, 6)}
                for f in street_ends.photos(g)]
        suggestions.append(suggestion)

    order = ["near", "other"]
    suggestions.sort(key=lambda s: (order.index(s["status"]) if "status" in s else 0, s["title"].lower()))
    return suggestions
