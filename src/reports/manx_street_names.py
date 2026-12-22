import os
import json
import html
import geopandas
import pandas
from shapely.geometry import shape, Point, Polygon
from shapely.ops import unary_union
from src.helpers import log
from src.reports import improve
from src.reports.updated import osm_updated, updated_html
from src.reports.page import map_header

"""
Manx street names report

For each town/village, shows named streets (not footways, cycleways or paths), coloured by whether
they have a Manx name (name:gv) in OpenStreetMap, with links to the mapping suggestions for its street signs.

"""

# No separate short title: the same is used on the home page cards, headings and <title>
TITLE = "Manx street names"
SHORT_TITLE = TITLE

osm_dir = "data/openstreetmap/"
highways_file = osm_dir + "outputs/named-highways/named-highways.geojson"
boundaries_file = osm_dir + "outputs/admin-boundaries/admin-boundaries.geojson"
places_file = osm_dir + "outputs/named-places/named-places.geojson"

# Footways, cycleways and paths are left out unless they already have a Manx
# name. Every other named highway type is included.
PATH_HIGHWAYS = {"footway", "cycleway", "path"}


def include_way(props):
    return props.get("highway") not in PATH_HIGHWAYS or bool(props.get("name:gv"))


# Road pieces shorter than this inside a boundary are left out (edge slivers)
MIN_LENGTH_M = 10

# Padding added around a village outline so roads along its edge are included
AREA_BUFFER_M = 25
# Default radius around a village's centre point when it has no boundary or outline
DEFAULT_RADIUS_M = 600

# Villages (places without an administrative boundary) also take in residential
# streets up to this far from the village centre, to catch nearby estates, and
# streets from the core area carry on out to the same distance. The
# extra reach is split halfway between neighbouring places and never goes into a
# town's boundary, so no street is counted for two places.
VILLAGE_REACH_M = 1000
REACH_HIGHWAYS = {"residential", "living_street", "service", "pedestrian"}

# Places to build pages for. The area for each comes from, in order of preference:
#   boundary: an administrative boundary (town/village commissioners' area)
#   area: the place=* outline mapped in OSM (a closed way)
#   node: the place=* point, with a circle of radius_m around it
PLACES = [
    {"slug": "douglas", "name": "Douglas", "boundary": "relation/1061138"},
    {"slug": "ramsey", "name": "Ramsey", "boundary": "relation/1061132"},
    {"slug": "peel", "name": "Peel", "boundary": "relation/1061133"},
    {"slug": "port-erin", "name": "Port Erin", "boundary": "relation/1032811"},
    {"slug": "port-st-mary", "name": "Port St Mary", "boundary": "relation/1034178"},
    {"slug": "castletown", "name": "Castletown", "boundary": "relation/1031319"},
    {"slug": "laxey", "name": "Laxey", "boundary": "relation/1061137"},
    {"slug": "onchan", "name": "Onchan", "boundary": "relation/1061142"},
    {"slug": "glen-vine", "name": "Glen Vine", "area": "way/38336588"},
    {"slug": "colby", "name": "Colby", "area": "way/60499872"},
    {"slug": "bride", "name": "Bride", "area": "way/81765835"},
    {"slug": "andreas", "name": "Andreas", "area": "way/83352983"},
    {"slug": "kirk-michael", "name": "Kirk Michael", "area": "way/114185354"},
    {"slug": "union-mills", "name": "Union Mills", "area": "way/79240227"},
    {"slug": "ballaugh", "name": "Ballaugh", "area": "way/83354912"},
    {"slug": "foxdale", "name": "Foxdale", "area": "way/83376253"},
    {"slug": "crosby", "name": "Crosby", "node": "node/1773962836", "radius_m": 500},
    {"slug": "ballasalla", "name": "Ballasalla", "node": "node/1287831031", "radius_m": 900},
    {"slug": "ballabeg", "name": "Ballabeg", "node": "node/283519563", "radius_m": 550},
    {"slug": "sulby", "name": "Sulby", "node": "node/967364100"},
    {"slug": "st-johns", "name": "St John's", "node": "node/283504450"},
    {"slug": "jurby", "name": "Jurby", "node": "node/4498568404"},
]

# The mapping suggestions tasks for street signs: those known to have a Manx name, and those to check for one
SIGN_TASKS = ["manx-name-signed", "manx-name-unknown"]

# Tags copied onto each road for the map popups
TAGS = ["name", "name:en", "name:gv", "name:gv:signed", "alt_name", "ref", "highway"]


def way_status(props):
    """Status of one way: manx, unsigned, signed-missing or missing."""
    if props.get("name:gv"):
        return "manx"
    signed = props.get("name:gv:signed")
    if signed == "no":
        return "unsigned"
    if signed == "yes":
        return "signed-missing"
    return "missing"


def manx_street_names(output_dir):
    os.makedirs(output_dir, exist_ok=True)

    # read_file is very slow on this file (every OSM tag becomes a column), so parse it directly
    with open(highways_file) as fp:
        features = [f for f in json.load(fp)["features"] if include_way(f["properties"])]
    highways = geopandas.GeoDataFrame.from_features(features, crs=4326)

    with open(boundaries_file) as fp:
        boundaries = {f["properties"].get("@id"): f for f in json.load(fp)["features"]}
    with open(places_file) as fp:
        osm_places = {f"{f['properties']['osm_type']}/{f['properties']['osm_id']}": f
                      for f in json.load(fp)["features"]}

    # the streets and places are OpenStreetMap data; the boundaries only limit each place's area
    updated = osm_updated()

    suggestions = improve.read_places()

    summaries = []
    for place, geometry, name_gv, area_note, roads, others in places_with_roads(PLACES, highways, boundaries,
                                                                                 osm_places):
        summary = build_place(output_dir, place, geometry, name_gv, area_note, roads, updated, others,
                              sign_suggestions(place, suggestions))
        summaries.append(summary)
        log(f"{place['name']}: {summary['ways']} ways, {summary['names']} street names, "
            f"{summary['manx_pct']}% of road length has name:gv")

    write_place_index(output_dir, summaries, updated)
    return updated


def places_with_roads(places, highways, boundaries, osm_places):
    """Each place's area and the roads in it, sorted by name: a list of
    (place, area geometry, Manx name, description of the area, roads, markers for the other places).
    Also used by the gazetteer report."""
    # work out every place's area first, so each page can show markers for the others
    areas = []
    for place in sorted(places, key=lambda p: p["name"]):
        area = place_area(place, boundaries, osm_places)
        if area is None:
            log(f"No area found for {place['name']}, skipping")
            continue
        areas.append((place, *area))

    markers = [place_marker(place, geometry, name_gv, osm_places) for place, geometry, name_gv, _ in areas]

    town_areas = unary_union([geometry for place, geometry, _, _ in areas if "boundary" in place])

    results = []
    for (place, geometry, name_gv, area_note), marker in zip(areas, markers):
        others = [m for m in markers if m["slug"] != place["slug"]]

        roads = roads_in(highways, geometry)
        if "boundary" not in place:
            # widen a village to take in nearby residential streets
            reach = village_reach(geometry, marker, others, town_areas)
            ring = reach.difference(geometry)
            if not ring.is_empty:
                # residential streets, plus any street that carries on from the core
                in_reach = highways["highway"].isin(REACH_HIGHWAYS) | highways["name"].isin(set(roads["name"]))
                ring_roads = roads_in(highways[in_reach], ring)
                roads = pandas.concat([roads, ring_roads])
            geometry = reach
            area_note += (f", plus residential streets and streets running on from it, "
                          f"within {VILLAGE_REACH_M / 1000:g} km of the village centre")

        results.append((place, geometry, name_gv, area_note, roads, others))
    return results


def roads_in(highways, geometry):
    """Roads within an area, cut to the area's edge."""
    # spatial index lookup; much faster than testing every way against the area
    idx = highways.sindex.query(geometry, predicate="intersects")
    roads = highways.iloc[sorted(idx)].copy()
    return clip_to_boundary(roads, geometry)


def village_reach(core, marker, others, town_areas):
    """The core area plus a circle around the village centre, limited to the
    land nearer this place than any other and kept out of the towns."""
    centre = to_utm(Point(marker["lon"], marker["lat"]))
    reach = centre.buffer(VILLAGE_REACH_M)
    for other in others:
        other_centre = to_utm(Point(other["lon"], other["lat"]))
        if centre.distance(other_centre) < 2 * VILLAGE_REACH_M:
            reach = reach.intersection(nearer_half(centre, other_centre))
    reach = from_utm(reach).difference(town_areas)
    return unary_union([core, reach])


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


def to_utm(geometry):
    return geopandas.GeoSeries([geometry], crs=4326).to_crs(32630).iloc[0]


def from_utm(geometry):
    return geopandas.GeoSeries([geometry], crs=32630).to_crs(4326).iloc[0]


def place_marker(place, geometry, name_gv, osm_places):
    """Where to put a marker for a place on the other places' maps: its OSM
    place point if it has one, otherwise a point inside its area."""
    feature = osm_places.get(place.get("node", "")) or place_point(place["name"], osm_places)
    point = shape(feature["geometry"]) if feature else geometry.representative_point()
    return {
        "slug": place["slug"],
        "name": place["name"],
        "name_gv": name_gv,
        "lat": round(point.y, 6),
        "lon": round(point.x, 6),
    }


def place_point(name, osm_places):
    """The OSM place=city/town/village point with this name, if there is one."""
    for feature in osm_places.values():
        props = feature["properties"]
        if (props.get("osm_type") == "node" and props.get("name") == name
                and props.get("place") in ("city", "town", "village")):
            return feature
    return None


def place_area(place, boundaries, osm_places):
    """The area for a place: (geometry, Manx name, description of the area)."""
    if "boundary" in place:
        feature = boundaries.get(place["boundary"])
        if not feature:
            return None
        return (shape(feature["geometry"]), feature["properties"].get("name:gv", ""),
                "Administrative boundary")

    key = place.get("area") or place.get("node")
    feature = osm_places.get(key)
    if not feature:
        return None
    geometry = shape(feature["geometry"])
    name_gv = feature["properties"].get("name:gv") or ""

    if "area" in place:
        # place outlines come through as closed lines
        if geometry.geom_type == "LineString":
            geometry = Polygon(geometry.coords)
        return (buffer_m(geometry, AREA_BUFFER_M), name_gv,
                f"Village outline mapped in OpenStreetMap, plus {AREA_BUFFER_M} m")

    radius = place.get("radius_m", DEFAULT_RADIUS_M)
    return (buffer_m(geometry, radius), name_gv,
            f"Within {radius} m of the village centre (no boundary mapped)")


def buffer_m(geometry, metres):
    """Buffer a WGS84 geometry by a distance in metres."""
    series = geopandas.GeoSeries([geometry], crs=4326).to_crs(32630)
    return series.buffer(metres).to_crs(4326).iloc[0]


def clip_to_boundary(roads, boundary_geometry):
    """Cut roads to the part inside the boundary, so a road that runs out of
    town is only drawn and counted where it is in the town."""
    clipped = roads.intersection(boundary_geometry)
    # keep only line parts (an intersection can also give stray points)
    roads["geometry"] = clipped.apply(lambda g: linemerge_parts(g))
    roads = roads[~roads.geometry.is_empty & roads.geometry.notna()].copy()

    # lengths in metres, using UTM zone 30N
    roads["length_m"] = roads.to_crs(32630).length.round(1)
    # drop slivers where a road outside only touches the boundary
    return roads[roads["length_m"] >= MIN_LENGTH_M]


def linemerge_parts(geometry):
    if geometry.geom_type in ("LineString", "MultiLineString"):
        return geometry
    lines = [g for g in getattr(geometry, "geoms", []) if g.geom_type in ("LineString", "MultiLineString")]
    if not lines:
        return None
    return unary_union(lines)


def sign_suggestions(place, suggestions):
    """The street sign tasks with suggestions in a place, as {slug, tasks, count}, with the slug the mapping
    suggestions use for it, which can differ (port-saint-mary)."""
    match = next((p for p in suggestions if improve.same_name(p["name"], place["name"])), None)
    if not match:
        log(f"Manx street names: no mapping suggestions place for {place['name']}")
        return {"slug": "", "tasks": [], "count": 0}
    tasks = [t for t in match["tasks"] if t["id"] in SIGN_TASKS]
    return {"slug": match["slug"], "tasks": tasks, "count": sum(t["count"] for t in tasks)}


def signs_url(signs):
    """Both tasks' suggestions in the place, on the mapping suggestions map"""
    return f"{improve.REPORT_URL}#tasks={','.join(SIGN_TASKS)}&amp;place={signs['slug']}"


def improve_html(summary, signs):
    if not signs["count"]:
        return ""
    return improve.panel("Help add Manx names", signs["count"], f"""
        <p><strong>If you know {html.escape(summary["name"])}</strong>, or are out and about there, you can say what's
          on its street signs, with no account needed:</p>{improve.task_list(signs["tasks"], signs["slug"])}
        <p><a href="{signs_url(signs)}">See them all on a map</a></p>""")


def build_place(output_dir, place, geometry, name_gv, area_note, roads, updated, others, signs):
    features = []
    for _, row in roads.iterrows():
        props = {tag: row[tag] for tag in TAGS if tag in row and isinstance(row[tag], str) and row[tag]}
        props["osm_id"] = int(row["osm_id"])
        props["status"] = way_status(props)
        props["length_m"] = float(row["length_m"])
        features.append({
            "type": "Feature",
            "geometry": round_geometry(row.geometry.__geo_interface__),
            "properties": props,
        })

    total_m = sum(f["properties"]["length_m"] for f in features) or 1
    manx_m = sum(f["properties"]["length_m"] for f in features if f["properties"]["status"] == "manx")
    names = {f["properties"]["name"] for f in features}
    manx_names = {f["properties"]["name"] for f in features if f["properties"]["status"] == "manx"}

    summary = {
        "slug": place["slug"],
        "name": place["name"],
        "name_gv": name_gv,
        "area_note": area_note,
        "ways": len(features),
        "names": len(names),
        "manx_names": len(manx_names),
        "length_km": round(total_m / 1000, 1),
        "manx_pct": round(100 * manx_m / total_m),
    }

    data = {
        "place": summary,
        "boundary": round_geometry(geometry.__geo_interface__),
        "others": others,
        "roads": {"type": "FeatureCollection", "features": features},
    }

    with open(os.path.join(output_dir, place["slug"] + ".html"), "w") as fp:
        fp.write(place_html(summary, data, updated, signs))

    return {**summary, "signs": signs}


def round_geometry(geometry, places=6):
    def rnd(coords):
        if isinstance(coords[0], (int, float)):
            return [round(c, places) for c in coords]
        return [rnd(c) for c in coords]

    return {"type": geometry["type"], "coordinates": rnd(geometry["coordinates"])}


def place_html(summary, data, updated, signs):
    place = summary["name"]
    if summary["name_gv"] and summary["name_gv"] != summary["name"]:
        place += f" / {summary['name_gv']}"
    title = html.escape(f"{TITLE} in {place}")
    # Embed the data inline so the page also works when opened from disk
    data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
        integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">
  <link rel="stylesheet" href="../assets/style.css">
</head>
<body class="map-page">
  {map_header(f'<a href="../../index.html">Isle of Man open data</a> / <a href="index.html">{SHORT_TITLE}</a>', title, updated,
               f'''<p id="stats"></p>
      <p class="muted">Area: {html.escape(summary["area_note"])} (dashed line)</p>''')}
  <div class="layout">
    <aside>
      <div class="legend" id="legend"></div>{improve_html(summary, signs)}
      <input type="search" id="filter" placeholder="Filter streets">
      <ul id="streets"></ul>
    </aside>
    <div id="map"></div>
  </div>
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
          integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" crossorigin=""></script>
  <script>const DATA = {data_json};</script>
  <script src="map.js"></script>
</body>
</html>
"""


def write_place_index(output_dir, summaries, updated):
    rows = "\n".join(
        f"""      <tr>
        <td><a href="{s['slug']}.html">{html.escape(s['name'])}</a></td>
        <td>{html.escape(s['name_gv'])}</td>
        <td class="num">{s['names']}</td>
        <td class="num">{s['manx_names']}</td>
        <td class="num">{s['length_km']}</td>
        <td class="num">{s['manx_pct']}%</td>
        <td class="num">{f'<a href="{signs_url(s["signs"])}">{s["signs"]["count"]:,}</a>' if s["signs"]["count"] else 0}</td>
      </tr>"""
        for s in summaries
    )
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{TITLE}</title>
  <link rel="stylesheet" href="../assets/style.css">
</head>
<body>
  <main class="page">
    <p class="crumbs"><a href="../../index.html">Isle of Man open data</a></p>
    <h1>{TITLE}</h1>
    {updated_html(updated)}
    <p>Named streets from the OpenStreetMap
      <a href="../../data/openstreetmap/outputs/named-highways/">named highways</a> dataset,
      coloured by whether they have a Manx name (<code>name:gv</code>).
      Footways, cycleways and paths are only included if they already have a Manx name.</p>
    <p>If you know a place, you can help by saying what's on its street signs. The signs to check are streets with
      nothing recorded about a Manx name on their signs, or with one that hasn't been read yet, in the
      <a href="../mapping-suggestions/index.html#tasks={','.join(SIGN_TASKS)}">mapping suggestions</a>.</p>
    <table>
      <thead>
        <tr><th>Place</th><th>Manx</th><th class="num">Street names</th>
        <th class="num">With Manx name</th><th class="num">Road km</th><th class="num">Length with Manx name</th>
        <th class="num">Signs to check</th></tr>
      </thead>
      <tbody>
{rows}
      </tbody>
    </table>
  </main>
</body>
</html>
"""
    with open(os.path.join(output_dir, "index.html"), "w") as fp:
        fp.write(page)
