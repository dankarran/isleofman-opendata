import os
import re
import json
import unicodedata
import geopandas
import pandas
from shapely.geometry import shape, Point, Polygon
from shapely.ops import unary_union
from src.helpers import log

"""
The Island's cities, towns, villages and hamlets, and the area each covers

Shared by every report that lists places or works out which place something is in. The places are the
place=city, town, village and hamlet points in OpenStreetMap: to add, rename or reclassify one, edit it there.

A place's area is, in order of preference:
  boundary  the admin_level=8 boundary with its name, if tagged place=* (the parishes aren't)
  outline   the closed place=* way with its name, plus OUTLINE_BUFFER_M
  circle    RADIUS_M around its point

Places without a boundary also reach out to REACH_M from their point, for nearby residential streets.

So that nearby places don't overlap, circles and reaches stop at a dividing line halfway to each neighbouring
place's point, and stay out of other places' boundaries and outlines. The exception is a place whose point is
inside another's boundary or outline, such as Gansey in Port Saint Mary: it's part of that place, so its circle
is in both.
"""

osm_dir = "data/openstreetmap/"
boundaries_file = osm_dir + "outputs/admin-boundaries/admin-boundaries.geojson"
places_file = osm_dir + "outputs/named-places/named-places.geojson"

# Headings to list places under, and the place=* values in each
GROUPS = {
    "Cities and towns": ["city", "town"],
    "Villages": ["village"],
    "Hamlets": ["hamlet"],
}
TYPES = [t for types in GROUPS.values() for t in types]

# Padding added around a place's outline so roads along its edge are included
OUTLINE_BUFFER_M = 25
# Around the point of a place with no boundary or outline
RADIUS_M = 600
# How far places without a boundary reach from their point for residential streets, and for streets from the
# area above that carry on
REACH_M = 1000
REACH_HIGHWAYS = {"residential", "living_street", "service", "pedestrian"}

# Road pieces shorter than this inside an area are left out (edge slivers)
MIN_LENGTH_M = 10


def read_boundaries():
    with open(boundaries_file) as fp:
        return json.load(fp)["features"]


def read_places():
    """
    Every city, town, village and hamlet, sorted by name, as dicts with:
      slug, name, name_gv, type (the place=* value), node (its OSM id, node/...), lat, lon
      boundary   the OSM id of its boundary, if it has one
      outline    its boundary or outline exactly as mapped in OSM, if it has one
      core       its boundary, outline or circle
      geometry   the core with its reach (the same as the core for a place with a boundary)
      area_note  a description of the area
    """
    with open(places_file) as fp:
        features = [f for f in json.load(fp)["features"] if f["properties"].get("place") in TYPES]
    boundaries = {f["properties"]["name"]: f for f in read_boundaries()
                  if f["properties"].get("admin_level") == "8" and f["properties"].get("place") in TYPES}
    # place outlines come through as closed lines
    outlines = {f["properties"]["name"]: Polygon(f["geometry"]["coordinates"]) for f in features
                if f["geometry"]["type"] == "LineString"
                and f["geometry"]["coordinates"][0] == f["geometry"]["coordinates"][-1]}

    places = []
    slugs = set()
    for f in sorted(features, key=lambda f: (f["properties"]["name"], int(f["properties"]["osm_id"]))):
        p = f["properties"]
        if p["osm_type"] != "node":
            continue
        name = p["name"]
        slug = slugify(re.sub("['’]", "", name))
        if slug in slugs:
            log(f"Places: more than one place called {name}, using its OSM id for the page name")
            slug += f"-{p['osm_id']}"
        slugs.add(slug)
        point = shape(f["geometry"])
        place = {"slug": slug, "name": name, "name_gv": p.get("name:gv") or "", "type": p["place"],
                 "node": f"node/{p['osm_id']}", "lat": round(point.y, 6), "lon": round(point.x, 6),
                 "point": to_utm(point)}
        if name in boundaries:
            boundary = boundaries[name]
            place["boundary"] = boundary["properties"]["@id"]
            place["name_gv"] = place["name_gv"] or boundary["properties"].get("name:gv") or ""
            place["outline"] = shape(boundary["geometry"])
            place["mapped"] = to_utm(place["outline"])
        elif name in outlines:
            place["outline"] = outlines[name]
            place["mapped"] = to_utm(outlines[name]).buffer(OUTLINE_BUFFER_M)
        places.append(place)

    for place in places:
        add_area(place, [p for p in places if p is not place])
    for place in places:
        if "outline" in place:
            place["area_note"] += ". Dashed line: as mapped in OpenStreetMap"
        del place["point"]
        place.pop("mapped", None)
    return places


def add_area(place, others):
    """Sets a place's core, geometry and area_note."""
    if "boundary" in place:
        place["core"] = place["geometry"] = from_utm(place["mapped"])
        place["area_note"] = "Administrative boundary"
        return

    mapped = [p["mapped"] for p in others if "mapped" in p]
    if "mapped" in place:
        core = place["mapped"]
        note = f"{place['type'].capitalize()} outline mapped in OpenStreetMap, plus {OUTLINE_BUFFER_M} m"
    else:
        # the places it's in keep the circle too
        core = own_circle(place, others, RADIUS_M).difference(
            unary_union([m for m in mapped if not m.contains(place["point"])]))
        note = f"Within {RADIUS_M} m of the {place['type']}'s centre (no boundary mapped)"

    reach = own_circle(place, others, REACH_M).difference(unary_union(mapped))
    place["core"] = from_utm(core)
    place["geometry"] = from_utm(unary_union([core, reach]))
    place["area_note"] = (f"{note}, plus residential streets and streets running on from it, within "
                          f"{REACH_M / 1000:g} km of its centre. Stops halfway to neighbouring places")


def own_circle(place, others, radius):
    """A circle around a place's point, limited to the land nearer it than any other place's point."""
    centre = place["point"]
    circle = centre.buffer(radius)
    for other in others:
        if 0 < centre.distance(other["point"]) < 2 * radius:
            circle = circle.intersection(nearer_half(centre, other["point"]))
    return circle


def nearer_half(a, b, size=10000):
    """The half-plane of points nearer a than b (as a large polygon), in UTM."""
    mx, my = (a.x + b.x) / 2, (a.y + b.y) / 2
    dx, dy = b.x - a.x, b.y - a.y
    length = (dx ** 2 + dy ** 2) ** 0.5
    ux, uy = dx / length, dy / length      # towards b
    px, py = -uy, ux                       # along the dividing line
    return Polygon([
        (mx + px * size, my + py * size),
        (mx + px * size - ux * size, my + py * size - uy * size),
        (mx - px * size - ux * size, my - py * size - uy * size),
        (mx - px * size, my - py * size),
    ])


def grouped(items, place_type):
    """The items under each heading that has any: [(heading, items)]. place_type: gives an item's place=* value."""
    groups = [(heading, [i for i in items if place_type(i) in types]) for heading, types in GROUPS.items()]
    return [(heading, found) for heading, found in groups if found]


def markers(places, place):
    """The other places, to mark on a place's map."""
    return [{k: p[k] for k in ("slug", "name", "name_gv", "lat", "lon")} for p in places if p is not place]


def outline_geojson(place):
    """A place's boundary or outline as mapped in OpenStreetMap, to draw on its map, or None if its area is only
    based on distance."""
    return round_geometry(place["outline"].__geo_interface__) if "outline" in place else None


def round_geometry(geometry, places=6):
    def rnd(coords):
        if isinstance(coords[0], (int, float)):
            return [round(c, places) for c in coords]
        return [rnd(c) for c in coords]

    return {"type": geometry["type"], "coordinates": rnd(geometry["coordinates"])}


def roads_in_place(highways, place):
    """The roads in a place, cut to its area."""
    roads = roads_in(highways, place["core"])
    ring = place["geometry"].difference(place["core"])
    if "boundary" in place or ring.is_empty:
        return roads
    # further out, residential streets, plus any street that carries on from the core
    in_reach = highways["highway"].isin(REACH_HIGHWAYS) | highways["name"].isin(set(roads["name"]))
    return pandas.concat([roads, roads_in(highways[in_reach], ring)])


def roads_in(highways, geometry):
    """Roads within an area, cut to the area's edge."""
    # spatial index lookup; much faster than testing every way against the area
    idx = highways.sindex.query(geometry, predicate="intersects")
    return clip_to_area(highways.iloc[sorted(idx)].copy(), geometry)


def clip_to_area(roads, geometry):
    """Cut roads to the part inside the area, so a road that runs out of a place is only drawn and counted where
    it is in the place."""
    clipped = roads.intersection(geometry)
    # keep only line parts (an intersection can also give stray points)
    roads["geometry"] = clipped.apply(line_parts)
    roads = roads[~roads.geometry.is_empty & roads.geometry.notna()].copy()

    # lengths in metres, using UTM zone 30N
    roads["length_m"] = roads.to_crs(32630).length.round(1)
    # drop slivers where a road outside only touches the area
    return roads[roads["length_m"] >= MIN_LENGTH_M]


def line_parts(geometry):
    if geometry.geom_type in ("LineString", "MultiLineString"):
        return geometry
    lines = [g for g in getattr(geometry, "geoms", []) if g.geom_type in ("LineString", "MultiLineString")]
    return unary_union(lines) if lines else None


def to_utm(geometry):
    return geopandas.GeoSeries([geometry], crs=4326).to_crs(32630).iloc[0]


def from_utm(geometry):
    return geopandas.GeoSeries([geometry], crs=32630).to_crs(4326).iloc[0]


def remove_old_pages(output_dir, places, also_keep=()):
    """Removes the pages (and any map images) of places that are no longer in OpenStreetMap or have been renamed."""
    keep = {"index", *also_keep} | {p["slug"] for p in places}
    for folder, extension in ((output_dir, ".html"), (os.path.join(output_dir, "images"), ".png")):
        for filename in os.listdir(folder) if os.path.isdir(folder) else []:
            name, ext = os.path.splitext(filename)
            if ext == extension and name not in keep:
                log(f"Removing {filename}, as there is no longer a place for it")
                os.remove(os.path.join(folder, filename))


def slugify(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
