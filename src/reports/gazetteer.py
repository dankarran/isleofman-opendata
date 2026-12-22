import os
import re
import json
import html
import unicodedata
from collections import Counter
import geopandas
from pyproj import Transformer
from shapely.geometry import shape, box
from shapely.ops import unary_union
from PIL import Image, ImageDraw, ImageFont
from src.helpers import log
from src.reports import manx_street_names
from src.reports.manx_street_names import places_with_roads, round_geometry
from src.reports.updated import osm_updated, updated_html
from src.reports.page import map_header

"""
Gazetteer report

A page for each city, town and village in OpenStreetMap (place=city/town/village points), with an
interactive map and a list of its streets, and a static map image used as the page's preview image
(og:image) and on the index page.

A place's area is worked out the same way as for the Manx street names report: its town or village
boundary (an admin_level=8 boundary tagged place=*) where it has one, else its place=* outline, else
a circle around its point, with villages taking in nearby residential streets. Within a place, every
OSM way with the same name is treated as one street, even where the ways don't join up.

Each page also links to the mapping suggestions in the place, from the places.json written by the Mapping
suggestions report, which is built first (see reports in __init__.py) and uses place_areas from here.
"""

TITLE = "Isle of Man gazetteer"
SHORT_TITLE = "Gazetteer"

# Where the published pages live, for the absolute og:image and og:url links share previews need
SITE_URL = "https://dankarran.github.io/isleofman-opendata/reports/gazetteer/"

osm_dir = "data/openstreetmap/"
highways_file = osm_dir + "outputs/named-highways/named-highways.geojson"
boundaries_file = osm_dir + "outputs/admin-boundaries/admin-boundaries.geojson"
places_file = osm_dir + "outputs/named-places/named-places.geojson"

# The number of suggestions for each task in each place, and the tasks' titles
suggestion_places_file = "reports/mapping-suggestions/places.json"
suggestion_tasks_file = "reports/mapping-suggestions/tasks.json"

PLACE_TYPES = ["city", "town", "village"]

# Named highways that aren't streets or paths
NOT_STREETS = {"corridor", "bus_stop", "platform", "raceway", "elevator", "proposed"}
# Paths are included, as some streets are mapped as footways (such as First Avenue in Onchan),
# but drawn thinner and marked as paths in the list where a street is only paths
PATHS = {"footway", "cycleway", "path", "steps", "bridleway"}
# Paths that come within this distance of a road with the same name are its pavements, or join it, and
# are left out, unless they run beside a road with another name (see without_pavements)
PAVEMENT_DISTANCE_M = 25
# Spacing of the points along a path used to find the road it runs beside
PAVEMENT_SAMPLE_M = 5
# A street's ways closer than this are counted as joined up (more than the shortest piece of road kept)
JOIN_GAP_M = 2 * manx_street_names.MIN_LENGTH_M

# Tags copied onto each way for the map popups
TAGS = ["name", "name:gv", "alt_name", "ref", "highway"]

# Static map images: the usual size for link previews (og:image)
IMAGE_SIZE = (1200, 630)
# drawn this many times larger, then scaled down, to smooth the lines
IMAGE_SCALE = 2
IMAGE_SEA = (170, 211, 223)
IMAGE_LAND = (242, 239, 233)
IMAGE_CONTEXT = (205, 202, 196)
IMAGE_STREET = (11, 92, 173)
# line widths in pixels (before scaling) by kind of road
IMAGE_WIDTHS = {"trunk": 7, "primary": 7, "primary_link": 5, "secondary": 6, "tertiary": 5,
                **{path: 2 for path in PATHS}}
IMAGE_WIDTH_DEFAULT = 3.5


def read_places():
    """The named highways, and what places_with_roads needs: (places, highways, boundaries, osm_places)."""
    # read_file is very slow on this file (every OSM tag becomes a column), so parse it directly
    with open(highways_file) as fp:
        features = [f for f in json.load(fp)["features"] if f["properties"].get("highway") not in NOT_STREETS]
    highways = geopandas.GeoDataFrame.from_features(features, crs=4326)

    with open(boundaries_file) as fp:
        boundary_features = json.load(fp)["features"]
    boundaries = {f["properties"].get("@id"): f for f in boundary_features}
    with open(places_file) as fp:
        osm_places = {f"{f['properties']['osm_type']}/{f['properties']['osm_id']}": f
                      for f in json.load(fp)["features"]}

    return gazetteer_places(osm_places, boundary_features), highways, boundaries, osm_places


def place_areas():
    """Each place in the gazetteer, sorted by name, and its area: [(place, geometry)]. A few areas overlap.
    Used by the Mapping suggestions report."""
    return [(place, geometry) for place, geometry, *_ in places_with_roads(*read_places())]


def read_suggestions():
    """The mapping suggestions in each place: {place slug: [{id, title, mode, count}]}, in the tasks' order."""
    with open(suggestion_tasks_file) as fp:
        tasks = json.load(fp)
    with open(suggestion_places_file) as fp:
        places = json.load(fp)
    return {p["slug"]: [{"id": t["id"], "title": t["title"], "mode": t["mode"], "count": p["suggestions"][t["id"]]}
                        for t in tasks if p["suggestions"].get(t["id"])] for p in places}


def gazetteer(output_dir):
    os.makedirs(os.path.join(output_dir, "images"), exist_ok=True)

    places, highways, boundaries, osm_places = read_places()
    suggestions = read_suggestions()
    # whole ways, before they are cut to a place's area, for telling whether a street's ways join up
    way_geometries = dict(zip(highways["osm_id"], highways.geometry))
    # every road that isn't a path, for finding which road a pavement runs beside
    road_lines = highways.loc[~highways["highway"].isin(PATHS), ["name", "geometry"]].to_crs(32630) \
        .reset_index(drop=True)

    # the island's land, for the static maps: the sheadings reach to the coast
    land = unary_union([shape(f["geometry"]) for f in boundaries.values()
                        if f["properties"].get("admin_level") == "6"])

    updated = osm_updated()

    summaries = []
    for place, geometry, name_gv, area_note, roads, others in places_with_roads(places, highways, boundaries,
                                                                                 osm_places):
        name_gv = place["name_gv"] or name_gv
        summary = build_place(output_dir, place, geometry, name_gv, area_note, roads, others, highways,
                              way_geometries, road_lines, land, updated, suggestions.get(place["slug"], []))
        summaries.append(summary)
        log(f"{place['name']}: {summary['streets']} streets from {summary['ways']} ways")

    write_index(output_dir, summaries, updated)
    return updated


def gazetteer_places(osm_places, boundary_features):
    """Every place=city/town/village point, with where its area comes from (in the form the Manx
    street names report uses): its boundary, else its outline, else a circle around the point."""
    town_boundaries = {f["properties"]["name"]: f["properties"]["@id"] for f in boundary_features
                       if f["properties"].get("admin_level") == "8" and f["properties"].get("place") in PLACE_TYPES}
    outlines = {f["properties"]["name"]: key for key, f in osm_places.items()
                if f["properties"]["osm_type"] == "way" and f["properties"].get("place") in PLACE_TYPES}
    # sizes already worked out for villages without an outline in the Manx street names report
    radii = {p["node"]: p["radius_m"] for p in manx_street_names.PLACES if "node" in p and "radius_m" in p}

    places = []
    for key, feature in osm_places.items():
        props = feature["properties"]
        if props["osm_type"] != "node" or props.get("place") not in PLACE_TYPES:
            continue
        name = props["name"]
        place = {"slug": slugify(name), "name": name, "name_gv": props.get("name:gv") or "",
                 "type": props["place"], "node": key}
        if name in town_boundaries:
            place["boundary"] = town_boundaries[name]
        elif name in outlines:
            place["area"] = outlines[name]
        elif key in radii:
            place["radius_m"] = radii[key]
        places.append(place)
    return places


def slugify(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def build_place(output_dir, place, geometry, name_gv, area_note, roads, others, highways, way_geometries,
                road_lines, land, updated, suggestions):
    roads = without_pavements(roads, road_lines)
    streets = group_streets(roads, way_geometries)

    features = []
    for index, street in enumerate(streets):
        for _, row in street["rows"].iterrows():
            props = {tag: row[tag] for tag in TAGS if tag in row and isinstance(row[tag], str) and row[tag]}
            props["osm_id"] = int(row["osm_id"])
            props["street"] = index
            features.append({
                "type": "Feature",
                "geometry": round_geometry(row.geometry.__geo_interface__),
                "properties": props,
            })

    summary = {
        "slug": place["slug"],
        "name": place["name"],
        "name_gv": name_gv,
        "type": place["type"],
        "area_note": area_note,
        "streets": len(streets),
        "ways": sum(s["ways"] for s in streets),
        "length_km": round(sum(s["length_m"] for s in streets) / 1000, 1),
    }

    data = {
        "place": summary,
        "boundary": round_geometry(geometry.__geo_interface__),
        "others": others,
        "streets": [{k: v for k, v in s.items() if k != "rows"} for s in streets],
        "roads": {"type": "FeatureCollection", "features": features},
    }

    image = os.path.join("images", place["slug"] + ".png")
    draw_map(os.path.join(output_dir, image), summary, roads, geometry, highways, land)

    with open(os.path.join(output_dir, place["slug"] + ".html"), "w") as fp:
        fp.write(place_html(summary, data, image, updated, suggestions))

    return summary


def without_pavements(roads, road_lines):
    """Leave out pavements and footpaths that run beside or join a road with the same name (such as
    the pavements either side of Hawarden Avenue), as they are part of that street.

    A path named after a road is kept as a street in its own right where it runs beside a road with a
    different name and mostly away from its namesake: a terrace along another road, even where a side
    street with the same name ends near it (as at Drury Terrace on Ballaquayle Road). Streets that
    are only paths are always kept.
    road_lines: every named road that isn't a path, in UTM."""
    roads = roads.reset_index(drop=True)
    is_path = roads["highway"].isin(PATHS)
    # only paths that share their name with a road in the place can be its pavements
    road_names = set(roads.loc[~is_path, "name"])
    candidates = roads[is_path & roads["name"].isin(road_names)].to_crs(32630)
    drop = []
    for i, row in candidates.iterrows():
        namesake = unary_union(road_lines.geometry[road_lines["name"] == row["name"]].tolist())
        points = sample_points(row.geometry)
        near = sum(namesake.distance(p) <= PAVEMENT_DISTANCE_M for p in points) / len(points)
        beside = beside_road(points, road_lines)
        if beside and beside != row["name"] and near < 0.5:
            continue
        if near > 0:
            drop.append(i)
    return roads.drop(index=drop)


def sample_points(line):
    """Points every PAVEMENT_SAMPLE_M or so along a line, including its ends."""
    count = max(2, int(line.length // PAVEMENT_SAMPLE_M) + 1)
    return [line.interpolate(i / (count - 1), normalized=True) for i in range(count)]


def beside_road(points, road_lines):
    """The name of the road nearest to most of the points along a path, or None if no road is
    (or the path is mostly further than PAVEMENT_DISTANCE_M from any road)."""
    points_idx, roads_idx = road_lines.sindex.nearest(points, max_distance=PAVEMENT_DISTANCE_M)
    # one nearest road for each point (the first, where several are as near)
    nearest = {}
    for p, r in zip(points_idx, roads_idx):
        nearest.setdefault(p, road_lines["name"].iloc[r])
    if not nearest:
        return None
    name, n = Counter(nearest.values()).most_common(1)[0]
    return name if n > len(points) / 2 else None


def group_streets(roads, way_geometries):
    """One entry per street name, sorted by name. Every way with the same name in a place is
    taken to be the same street, even where the ways don't join up."""
    streets = []
    used_ids = set()
    for name, rows in sorted(roads.groupby("name"), key=lambda item: sort_key(item[0])):
        lengths = rows["length_m"]
        # the street's length and whether it's in separate parts come from its roads, leaving out
        # pavements mapped as named footways alongside them, unless it is only paths
        is_path = rows["highway"].isin(PATHS)
        main = rows if is_path.all() else rows[~is_path]

        def values(tag):
            """Distinct values of a tag, those on the most road length first."""
            if tag not in rows:
                return []
            totals = Counter()
            for value, length in zip(rows[tag], lengths):
                if isinstance(value, str) and value:
                    for part in value.split(";"):
                        totals[part.strip()] += length
            return [value for value, _ in totals.most_common()]

        # pieces more than JOIN_GAP_M apart, using the whole ways so a street that only leaves the area
        # for a stretch isn't counted as separate parts, and bridging the short ways left out as slivers
        whole = geopandas.GeoSeries([way_geometries[i] for i in main["osm_id"].unique()], crs=4326)
        joined = unary_union(whole.to_crs(32630).buffer(JOIN_GAP_M / 2).tolist())
        parts = len(getattr(joined, "geoms", [joined]))

        # a unique id for the street, used in links to it (page.html#id)
        street_id = slugify(name) or "street"
        while street_id in used_ids:
            street_id += "-2"
        used_ids.add(street_id)

        minx, miny, maxx, maxy = rows.total_bounds
        streets.append({
            "id": street_id,
            "name": name,
            "name_gv": values("name:gv"),
            "alt_name": values("alt_name"),
            "ref": values("ref"),
            "highway": values("highway"),
            "path": bool(is_path.all()),
            "length_m": round(float(main["length_m"].sum())),
            "ways": int(rows["osm_id"].nunique()),
            "parts": parts,
            "bounds": [round(miny, 6), round(minx, 6), round(maxy, 6), round(maxx, 6)],
            "rows": rows,
        })
    return streets


def sort_key(name):
    """Sort streets by name, ignoring case and a leading "The"."""
    key = name.casefold()
    return key[4:] if key.startswith("the ") else key


def draw_map(path, summary, roads, area, highways, land):
    """A static map of the place's streets over the other named roads, with its name, saved as a PNG."""
    width, height = IMAGE_SIZE
    scale = IMAGE_SCALE
    to_utm = Transformer.from_crs(4326, 32630, always_xy=True)

    # fit the place's streets (or its area, if it has none) into the image, with a margin
    extent = roads.total_bounds if len(roads) else area.bounds
    minx, miny = to_utm.transform(extent[0], extent[1])
    maxx, maxy = to_utm.transform(extent[2], extent[3])
    margin = 0.08
    span_x = max(maxx - minx, 300) * (1 + 2 * margin)
    span_y = max(maxy - miny, 300) * (1 + 2 * margin)
    # fit the streets into the space above the label
    panel_h = label_height(summary)
    metres_per_px = max(span_x / width, span_y / (height - panel_h))
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    cy -= panel_h / 2 * metres_per_px
    left, top = cx - width / 2 * metres_per_px, cy + height / 2 * metres_per_px

    def project(coords):
        xs, ys = to_utm.transform(*zip(*coords))
        return [((x - left) / metres_per_px * scale, (top - y) / metres_per_px * scale) for x, y in zip(xs, ys)]

    # the image's area in lat/lon, to pick out what's in view
    to_wgs = Transformer.from_crs(32630, 4326, always_xy=True)
    west, south = to_wgs.transform(left, top - height * metres_per_px)
    east, north = to_wgs.transform(left + width * metres_per_px, top)
    view = box(west, south, east, north)

    img = Image.new("RGB", (width * scale, height * scale), IMAGE_SEA)
    draw = ImageDraw.Draw(img)

    visible_land = land.intersection(view.buffer(0.01))
    for polygon in getattr(visible_land, "geoms", [visible_land]):
        if polygon.geom_type != "Polygon" or polygon.is_empty:
            continue
        draw.polygon(project(polygon.exterior.coords), fill=IMAGE_LAND)
        for interior in polygon.interiors:
            draw.polygon(project(interior.coords), fill=IMAGE_SEA)

    # thinner lines for bigger places, so a town's streets don't run together
    thinning = min(1.2, (8 / metres_per_px) ** 0.5)

    def draw_lines(geometry, colour, line_width):
        for line in getattr(geometry, "geoms", [geometry]):
            if line.geom_type == "LineString" and len(line.coords) > 1:
                draw.line(project(line.coords), fill=colour, width=max(2, round(line_width * thinning * scale)),
                          joint="curve")

    # every other named road in view, for context
    nearby = highways.iloc[sorted(highways.sindex.query(view, predicate="intersects"))]
    for geometry in nearby.geometry:
        draw_lines(geometry, IMAGE_CONTEXT, 2)

    # the place's streets, minor roads first so main roads are drawn on top
    ordered = sorted(zip(roads["highway"], roads.geometry), key=lambda r: IMAGE_WIDTHS.get(r[0], 0))
    for highway, geometry in ordered:
        draw_lines(geometry, IMAGE_STREET, IMAGE_WIDTHS.get(highway, IMAGE_WIDTH_DEFAULT))

    draw_label(draw, summary, width, height, scale)

    img = img.resize(IMAGE_SIZE, Image.LANCZOS)
    # a palette image is a fraction of the size and looks the same for a map like this
    img.quantize(colors=128, method=Image.Quantize.MEDIANCUT).save(path, optimize=True)


LABEL_PAD = 24
LABEL_GAP = 8


def label_fonts():
    s = IMAGE_SCALE
    return (ImageFont.load_default(size=56 * s), ImageFont.load_default(size=40 * s),
            ImageFont.load_default(size=26 * s), ImageFont.load_default(size=18 * s))


def label_height(summary):
    """Height of the label panel along the bottom of the image, in pixels before scaling."""
    title_font, _, sub_font, _ = label_fonts()
    title_h = title_font.getbbox(summary["name"])[3]
    sub_h = sub_font.getbbox("Ag")[3]
    return (title_h + LABEL_GAP + sub_h) / IMAGE_SCALE + 2 * LABEL_PAD


def draw_label(draw, summary, width, height, scale):
    """The place's name, with its Manx name beside it, and a line about the report below, in a white
    panel along the bottom of the image, with the OpenStreetMap credit above it."""
    s = scale
    title_font, gv_font, sub_font, small_font = label_fonts()
    panel_top = (height - label_height(summary)) * s
    draw.rectangle([0, panel_top, width * s, height * s], fill=(255, 255, 255))

    x, y = (LABEL_PAD + 8) * s, panel_top + LABEL_PAD * s
    draw.text((x, y), summary["name"], font=title_font, fill=(20, 20, 20), anchor="la")
    if summary["name_gv"] and summary["name_gv"] != summary["name"]:
        # on the same baseline as the name
        baseline = y + title_font.getmetrics()[0]
        gv_x = x + draw.textlength(summary["name"], font=title_font) + 24 * s
        draw.text((gv_x, baseline), summary["name_gv"], font=gv_font, fill=(90, 90, 90), anchor="ls")

    count = f"{summary['streets']} street" + ("" if summary["streets"] == 1 else "s")
    sub = f"{TITLE} · {summary['type'].capitalize()} · {count}"
    sub_y = y + title_font.getbbox(summary["name"])[3] + LABEL_GAP * s
    draw.text((x, sub_y), sub, font=sub_font, fill=IMAGE_STREET)

    credit = "© OpenStreetMap contributors"
    credit_w = draw.textlength(credit, font=small_font)
    draw.text((width * s - credit_w - 12 * s, panel_top - 28 * s), credit, font=small_font, fill=(90, 90, 90))


def place_title(summary):
    name = summary["name"]
    if summary["name_gv"] and summary["name_gv"] != summary["name"]:
        name += f" / {summary['name_gv']}"
    return name


def improve_html(summary, suggestions):
    """The Improve this place panel: links to the place's mapping suggestions, those for people who know it first"""
    if not suggestions:
        return ""
    name = html.escape(summary["name"])
    report = "../mapping-suggestions/index.html"
    total = sum(t["count"] for t in suggestions)

    def task_list(mode, heading):
        items = "".join(
            f"""
          <li><a href="{report}#{t['id']}&amp;place={summary['slug']}">{html.escape(t['title'])}</a>
            <span class="muted">{t['count']:,}</span></li>""" for t in suggestions if t["mode"] == mode)
        return f"""
        <p>{heading}</p>
        <ul>{items}
        </ul>""" if items else ""

    survey = task_list("survey", f"<strong>If you know {name}</strong>, or are out and about there. Choose one on the "
                                 f"map to answer its question, with no account needed:")
    remote = task_list("remote", "<strong>From home</strong>, by editing OpenStreetMap:")
    return f"""
      <details class="gz-improve">
        <summary>Improve this place <span class="muted">{total:,} suggestion{"" if total == 1 else "s"}</span></summary>{survey}{remote}
        <p><a href="{report}#place={summary['slug']}">See them all on a map</a></p>
      </details>"""


def place_html(summary, data, image, updated, suggestions):
    name = place_title(summary)
    title = html.escape(f"{name} - {TITLE}")
    count = f"{summary['streets']} street" + ("" if summary["streets"] == 1 else "s")
    description = html.escape(f"{summary['name']}, Isle of Man: a map and list of its {count} "
                              f"({summary['length_km']} km of road), from OpenStreetMap.")
    page_url = SITE_URL + summary["slug"] + ".html"
    image_url = SITE_URL + image
    # Embed the data inline so the page also works when opened from disk
    data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <meta name="description" content="{description}">
  <meta property="og:type" content="website">
  <meta property="og:title" content="{html.escape(name)}">
  <meta property="og:description" content="{description}">
  <meta property="og:url" content="{page_url}">
  <meta property="og:image" content="{image_url}">
  <meta property="og:image:width" content="{IMAGE_SIZE[0]}">
  <meta property="og:image:height" content="{IMAGE_SIZE[1]}">
  <meta property="og:image:alt" content="{html.escape(f'Map of the streets of {summary["name"]}')}">
  <meta name="twitter:card" content="summary_large_image">
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
        integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">
  <link rel="stylesheet" href="../assets/style.css">
</head>
<body class="map-page">
  {map_header(f'<a href="../../index.html">Isle of Man open data</a> / <a href="index.html">{SHORT_TITLE}</a>',
               html.escape(name), updated,
               f'''<p>{summary["type"].capitalize()} · {count} · {summary["length_km"]} km of road ·
      <a href="{image}">Map image</a></p>
      <p class="muted">Area: {html.escape(summary["area_note"])} (dashed line)</p>''')}
  <div class="layout">
    <aside>{improve_html(summary, suggestions)}
      <input type="search" id="filter" placeholder="Filter streets">
      <ul id="streets" class="gz-streets"></ul>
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


def write_index(output_dir, summaries, updated):
    def card(s):
        gv = f'<span class="gv">{html.escape(s["name_gv"])}</span>' \
            if s["name_gv"] and s["name_gv"] != s["name"] else ""
        return f"""      <li>
        <a href="{s['slug']}.html">
          <img src="images/{s['slug']}.png" alt="" width="{IMAGE_SIZE[0]}" height="{IMAGE_SIZE[1]}" loading="lazy">
          <strong>{html.escape(s['name'])}</strong>
        </a>
        {gv}
        <span class="muted">{s['streets']} streets · {s['length_km']} km</span>
      </li>"""

    groups = [
        ("Cities and towns", [s for s in summaries if s["type"] in ("city", "town")]),
        ("Villages", [s for s in summaries if s["type"] == "village"]),
    ]
    sections = "\n".join(
        f"""    <h2>{heading}</h2>
    <ul class="gz-cards">
{chr(10).join(card(s) for s in items)}
    </ul>"""
        for heading, items in groups if items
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
  <main class="page wide">
    <p class="crumbs"><a href="../../index.html">Isle of Man open data</a></p>
    <h1>{TITLE}</h1>
    {updated_html(updated)}
    <p>The streets of each city, town and village (<code>place=city</code>, <code>town</code> or
      <code>village</code>) in OpenStreetMap, from the
      <a href="../../data/openstreetmap/outputs/named-highways/">named highways</a> dataset.
      A place's area is its town or village boundary where it has one, otherwise its mapped outline or the
      area around its centre, taking in nearby residential streets. Every way with the same name in a place
      is treated as one street. Pavements and footpaths named after the road they run beside or join are
      left out as part of that street; other named paths, such as terraces along a street, are listed as
      streets of their own and marked as paths.</p>
{sections}
  </main>
</body>
</html>
"""
    with open(os.path.join(output_dir, "index.html"), "w") as fp:
        fp.write(page)
