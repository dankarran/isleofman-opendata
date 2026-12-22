import os
import json
import html
import geopandas
from src.helpers import log
from src.reports import improve, places
from src.reports.updated import osm_updated, updated_html
from src.reports.page import breadcrumbs, map_header

"""
Manx street names report

For each city, town, village and hamlet (see places.py), shows named streets (not footways, cycleways or paths), coloured by whether
they have a Manx name (name:gv) in OpenStreetMap, with links to the mapping suggestions for its street signs.

"""

# No separate short title: the same is used on the home page cards, headings and <title>
TITLE = "Manx street names"
SHORT_TITLE = TITLE

osm_dir = "data/openstreetmap/"
highways_file = osm_dir + "outputs/named-highways/named-highways.geojson"

# Footways, cycleways and paths are left out unless they already have a Manx
# name. Every other named highway type is included.
PATH_HIGHWAYS = {"footway", "cycleway", "path"}


def include_way(props):
    return props.get("highway") not in PATH_HIGHWAYS or bool(props.get("name:gv"))


# Pages that have changed address, to send visitors on from links to the old one
MOVED = {"port-st-mary": "port-saint-mary"}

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

    updated = osm_updated()

    suggestions = {p["slug"]: p["tasks"] for p in improve.read_places()}

    place_list = places.read_places()
    summaries = []
    for place in place_list:
        roads = places.roads_in_place(highways, place)
        summary = build_place(output_dir, place, roads, updated, places.markers(place_list, place),
                              sign_suggestions(place, suggestions))
        summaries.append(summary)
        log(f"{place['name']}: {summary['ways']} ways, {summary['names']} street names, "
            f"{summary['manx_pct']}% of road length has name:gv")

    write_place_index(output_dir, summaries, updated)
    places.remove_old_pages(output_dir, place_list, also_keep=MOVED)
    write_moved_pages(output_dir)
    return updated


def write_moved_pages(output_dir):
    for old, new in MOVED.items():
        with open(os.path.join(output_dir, old + ".html"), "w") as fp:
            fp.write(f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{TITLE}</title>
  <meta http-equiv="refresh" content="0; url={new}.html">
  <link rel="canonical" href="{new}.html">
</head>
<body>
  <p>This page has moved to <a href="{new}.html">{new}.html</a>.</p>
</body>
</html>
""")


def sign_suggestions(place, suggestions):
    """The street sign tasks with suggestions in a place, as {slug, tasks, count}."""
    tasks = [t for t in suggestions.get(place["slug"], []) if t["id"] in SIGN_TASKS]
    return {"slug": place["slug"], "tasks": tasks, "count": sum(t["count"] for t in tasks)}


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


def build_place(output_dir, place, roads, updated, others, signs):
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
        "name_gv": place["name_gv"],
        "type": place["type"],
        "area_note": place["area_note"],
        "ways": len(features),
        "names": len(names),
        "manx_names": len(manx_names),
        "length_km": round(total_m / 1000, 1),
        "manx_pct": round(100 * manx_m / total_m),
    }

    data = {
        "place": summary,
        "boundary": round_geometry(place["geometry"].__geo_interface__),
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
    def row(s):
        return f"""        <tr>
        <td><a href="{s['slug']}.html">{html.escape(s['name'])}</a></td>
        <td>{html.escape(s['name_gv'])}</td>
        <td class="num">{s['names']}</td>
        <td class="num">{s['manx_names']}</td>
        <td class="num">{s['length_km']}</td>
        <td class="num">{s['manx_pct']}%</td>
        <td class="num">{f'<a href="{signs_url(s["signs"])}">{s["signs"]["count"]:,}</a>' if s["signs"]["count"] else 0}</td>
      </tr>"""

    rows = "\n".join(
        f"""      <tbody>
        <tr><th colspan="7" scope="rowgroup" class="group">{heading}</th></tr>
{chr(10).join(row(s) for s in items)}
      </tbody>"""
        for heading, items in places.grouped(summaries, lambda s: s["type"])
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
    {breadcrumbs()}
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
{rows}
    </table>
  </main>
</body>
</html>
"""
    with open(os.path.join(output_dir, "index.html"), "w") as fp:
        fp.write(page)
