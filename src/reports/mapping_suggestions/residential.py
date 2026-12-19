import json
from shapely.geometry import shape
from shapely.strtree import STRtree
from src.reports.mapping_suggestions import tag_checks
from src.reports.mapping_suggestions.construction import age_text, as_date
from datetime import date

"""
Residential areas with no buildings mapped

Every landuse=residential area (from the urban land use areas dataset) with no building from the buildings
dataset inside it or crossing its edge: the houses can be drawn from aerial imagery. Buildings mapped only as
part of a relation aren't in the buildings dataset, so an area built up that way would be listed too, as would
one drawn for houses not built yet (which may be better as landuse=construction or greenfield).

Listed largest first, by area.
"""

landuse_file = "data/openstreetmap/outputs/urban-landuse/urban-landuse.geojson"

STATUSES = {
    "large": "Over 1 hectare",
    "medium": "A quarter to 1 hectare",
    "small": "Under a quarter of a hectare",
}

SHOW_TAGS = ["landuse", "residential", "name", "source", "note"]


def find(task, today=None):
    today = today or date.today()
    with open(landuse_file) as fp:
        features = json.load(fp)["features"]
    areas = [(f["properties"], shape(f["geometry"])) for f in features
             if f["properties"].get("landuse") == "residential"]

    buildings = STRtree([g for _, g in tag_checks.read("buildings")])
    streets = tag_checks.read("named-highways")
    street_tree = STRtree([g for _, g in streets])

    suggestions = []
    for p, g in areas:
        g_metres = tag_checks.transform(tag_checks.metres, g)
        if len(buildings.query(g_metres, predicate="intersects")):
            continue
        hectares = g_metres.area / 10000
        status = "large" if hectares >= 1 else "medium" if hectares >= 0.25 else "small"
        point = g.representative_point()

        nearest, distance = None, None
        if streets:
            i = street_tree.nearest(g_metres)
            nearest, distance = streets[i][0].get("name"), round(streets[i][1].distance(g_metres))
        title = p.get("name") or (f"Residential area by {nearest}" if nearest and distance <= 100
                                  else "Residential area")

        note = f"{hectares:.2f} hectares, with no buildings mapped."
        if nearest:
            note += f" Nearest street: {nearest}" + (f", {distance} m away." if distance else ".")
        edited = as_date(p.get("@timestamp"))
        if edited:
            note += f" Last edited {edited.isoformat()}, {age_text((today - edited).days)} ago."

        osm_type, osm_id = p["@id"].split("/")
        suggestions.append({
            "elements": [{"type": osm_type, "id": int(osm_id)}],
            "lat": point.y,
            "lon": point.x,
            "title": title,
            "status": status,
            "note": note,
            "current": {k: p[k] for k in SHOW_TAGS if p.get(k)},
            "tags": {},
            "hectares": hectares,
        })

    order = list(STATUSES)
    suggestions.sort(key=lambda s: (order.index(s["status"]), -s["hectares"]))
    for s in suggestions:
        del s["hectares"]
    return suggestions
