import os
import json
import html
import geopandas
from shapely.ops import unary_union
from src.helpers import log

"""
Manx street names report

For each town/village, shows named streets (not footways, cycleways or paths), coloured by whether
they have a Manx name (name:gv) in OpenStreetMap.

"""

osm_dir = "data/openstreetmap/"
highways_file = osm_dir + "outputs/named-highways/named-highways.geojson"
boundaries_file = osm_dir + "sources/manual/admin_boundaries.geojson"

# Footways, cycleways and paths are left out unless they already have a Manx
# name. Every other named highway type is included.
PATH_HIGHWAYS = {"footway", "cycleway", "path"}


def include_way(props):
    return props.get("highway") not in PATH_HIGHWAYS or bool(props.get("name:gv"))


# Road pieces shorter than this inside a boundary are left out (edge slivers)
MIN_LENGTH_M = 10

# Places to build pages for, matched to boundaries by their OSM id.
PLACES = [
    {"slug": "douglas", "name": "Douglas", "boundary": "relation/1061138"},
    {"slug": "ramsey", "name": "Ramsey", "boundary": "relation/1061132"},
    {"slug": "peel", "name": "Peel", "boundary": "relation/1061133"},
    {"slug": "port-erin", "name": "Port Erin", "boundary": "relation/1032811"},
    {"slug": "port-st-mary", "name": "Port St Mary", "boundary": "relation/1034178"},
    {"slug": "castletown", "name": "Castletown", "boundary": "relation/1031319"},
    {"slug": "laxey", "name": "Laxey", "boundary": "relation/1061137"},
]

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

    boundaries = geopandas.read_file(boundaries_file)

    summaries = []
    for place in sorted(PLACES, key=lambda p: p["name"]):
        match = boundaries[boundaries["@id"] == place["boundary"]]
        if match.empty:
            log(f"Boundary {place['boundary']} for {place['name']} not found, skipping")
            continue
        boundary = match.iloc[0]

        # spatial index lookup; much faster than testing every way against the boundary
        idx = highways.sindex.query(boundary.geometry, predicate="intersects")
        roads = highways.iloc[sorted(idx)].copy()
        roads = clip_to_boundary(roads, boundary.geometry)
        summary = build_place(output_dir, place, boundary, roads)
        summaries.append(summary)
        log(f"{place['name']}: {summary['ways']} ways, {summary['names']} street names, "
            f"{summary['manx_pct']}% of road length has name:gv")

    write_place_index(output_dir, summaries)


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


def build_place(output_dir, place, boundary, roads):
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
        "name_gv": boundary.get("name:gv") if isinstance(boundary.get("name:gv"), str) else "",
        "ways": len(features),
        "names": len(names),
        "manx_names": len(manx_names),
        "length_km": round(total_m / 1000, 1),
        "manx_pct": round(100 * manx_m / total_m),
    }

    data = {
        "place": summary,
        "boundary": round_geometry(boundary.geometry.__geo_interface__),
        "roads": {"type": "FeatureCollection", "features": features},
    }

    with open(os.path.join(output_dir, place["slug"] + ".html"), "w") as fp:
        fp.write(place_html(summary, data))

    return summary


def round_geometry(geometry, places=6):
    def rnd(coords):
        if isinstance(coords[0], (int, float)):
            return [round(c, places) for c in coords]
        return [rnd(c) for c in coords]

    return {"type": geometry["type"], "coordinates": rnd(geometry["coordinates"])}


def place_html(summary, data):
    title = summary["name"]
    if summary["name_gv"] and summary["name_gv"] != summary["name"]:
        title += f" / {summary['name_gv']}"
    title = html.escape(title)
    # Embed the data inline so the page also works when opened from disk
    data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Manx street names: {title}</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
        integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">
  <link rel="stylesheet" href="../assets/style.css">
</head>
<body class="map-page">
  <header>
    <p class="crumbs"><a href="../index.html">Reports</a> / <a href="index.html">Manx street names</a></p>
    <h1>{title}</h1>
    <p id="stats"></p>
  </header>
  <div class="layout">
    <aside>
      <div class="legend" id="legend"></div>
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


def write_place_index(output_dir, summaries):
    rows = "\n".join(
        f"""      <tr>
        <td><a href="{s['slug']}.html">{html.escape(s['name'])}</a></td>
        <td>{html.escape(s['name_gv'])}</td>
        <td class="num">{s['names']}</td>
        <td class="num">{s['manx_names']}</td>
        <td class="num">{s['length_km']}</td>
        <td class="num">{s['manx_pct']}%</td>
      </tr>"""
        for s in summaries
    )
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Manx street names</title>
  <link rel="stylesheet" href="../assets/style.css">
</head>
<body>
  <main class="page">
    <p class="crumbs"><a href="../index.html">Reports</a></p>
    <h1>Manx street names</h1>
    <p>Named streets from the OpenStreetMap
      <a href="../../data/openstreetmap/outputs/named-highways/">named highways</a> dataset,
      coloured by whether they have a Manx name (<code>name:gv</code>).
      Footways, cycleways and paths are only included if they already have a Manx name.</p>
    <table>
      <thead>
        <tr><th>Place</th><th>Manx</th><th class="num">Street names</th>
        <th class="num">With name:gv</th><th class="num">Road km</th><th class="num">Length with name:gv</th></tr>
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
