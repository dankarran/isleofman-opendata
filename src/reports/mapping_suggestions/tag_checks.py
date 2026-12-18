import json
import math

"""
Tag checks: a simple kind of task set up entirely in tasks.py

A tag check looks through one of the OpenStreetMap datasets (data/openstreetmap/outputs/<dataset>/) for
features that have some tags but not others, such as name:gv:signed=yes without name:gv. Ways of the same
street are often split up, so features with the same value of a tag (such as name) close to each other can
be grouped into one suggestion.
"""

outputs_dir = "data/openstreetmap/outputs/"

# Features grouped by group_by are joined when they are this close (metres between their centres)
GROUP_METRES = 400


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


def distance(a, b):
    kx = math.cos(math.radians((a["lat"] + b["lat"]) / 2))
    return math.hypot(a["lat"] - b["lat"], (a["lon"] - b["lon"]) * kx) * 111320


def group(features, key):
    """Lists of features with the same value of key that are near one another (chained)."""
    groups = []
    for f in features:
        joined = [g for g in groups
                  if g[0].get(key) == f.get(key) and f.get(key) and any(distance(f, h) <= GROUP_METRES for h in g)]
        if not joined:
            groups.append([f])
            continue
        first = joined[0]
        first.append(f)
        for other in joined[1:]:
            first.extend(other)
            groups.remove(other)
    return groups


def find(task):
    options = task["options"]
    with open(f"{outputs_dir}{options['dataset']}/{options['dataset']}.geojson") as fp:
        features = [f["properties"] for f in json.load(fp)["features"]]
    where = dict(options.get("where", {}))
    where.update({key: False for key in options.get("missing", [])})
    found = [p for p in features if matches(p, where)]
    groups = group(found, options["group_by"]) if options.get("group_by") else [[p] for p in found]

    suggestions = []
    for g in groups:
        first = g[0]
        title_key = options.get("title_tag", "name")
        suggestions.append({
            "elements": [{"type": p["osm_type"], "id": p["osm_id"]} for p in g],
            "lat": sum(float(p["lat"]) for p in g) / len(g),
            "lon": sum(float(p["lon"]) for p in g) / len(g),
            "title": first.get(title_key) or f"{first['osm_type']} {first['osm_id']}",
            "note": options.get("note", ""),
            "current": {k: first[k] for k in options.get("show_tags", []) if first.get(k)},
            "tags": {},
        })
    suggestions.sort(key=lambda s: s["title"].lower())
    return suggestions
