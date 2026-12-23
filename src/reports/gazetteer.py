import os
import json
import html
from collections import Counter
import geopandas
import pandas
from pyproj import Transformer
from shapely.geometry import shape, box
from shapely.ops import unary_union
from PIL import Image, ImageDraw, ImageFont
from src.helpers import log
from src.reports import improve, places
from src.reports.places import round_geometry, slugify
from src.reports.updated import osm_updated
from src.reports.page import breadcrumbs, map_header, page_footer, page_title, site_header

"""
Gazetteer report

A page for each city, town, village and hamlet in OpenStreetMap, with an interactive map and a list of its
streets, and a static map image used as the page's preview image (og:image) and on the index page.

The places and their areas come from places.py, as in the other reports. Within a place, every
OSM way with the same name is treated as one street, even where the ways don't join up.

Each page also links to the mapping suggestions in the place, from the places.json written by the Mapping
suggestions report, which is built first (see reports in __init__.py).
"""

# TITLE: page headings; SHORT_TITLE: <title>, the list of reports and breadcrumbs. They're the same unless a report needs
# a longer heading.
TITLE = "Gazetteer"
SHORT_TITLE = TITLE

# Where the published pages live, for the absolute og:image and og:url links share previews need
SITE_URL = "https://dankarran.github.io/isleofman-opendata/reports/gazetteer/"

osm_dir = "data/openstreetmap/"
highways_file = osm_dir + "outputs/named-highways/named-highways.geojson"
# trunk, primary and secondary roads with or without a name, so main roads don't have gaps on the static maps
main_roads_file = osm_dir + "outputs/main-roads/main-roads.geojson"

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
JOIN_GAP_M = 2 * places.MIN_LENGTH_M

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
IMAGE_WIDTHS = {"trunk": 7, "primary": 7, "secondary": 6, "tertiary": 5,
                "trunk_link": 5, "primary_link": 5, "secondary_link": 5, **{path: 2 for path in PATHS}}
IMAGE_WIDTH_DEFAULT = 3.5
# The inset down the right of the map, showing where on the island the place is
INSET_WIDTH = 300
INSET_MARGIN = 26
# width of the white line between the map and the inset, which share their colours
INSET_DIVIDER = 12


def gazetteer(output_dir):
    os.makedirs(os.path.join(output_dir, "images"), exist_ok=True)

    # read_file is very slow on this file (every OSM tag becomes a column), so parse it directly
    with open(highways_file) as fp:
        features = [f for f in json.load(fp)["features"] if f["properties"].get("highway") not in NOT_STREETS]
    highways = geopandas.GeoDataFrame.from_features(features, crs=4326)

    with open(main_roads_file) as fp:
        main_roads = geopandas.GeoDataFrame.from_features(json.load(fp)["features"], crs=4326)

    suggestions = {p["slug"]: p["tasks"] for p in improve.read_places()}
    # whole ways, before they are cut to a place's area, for telling whether a street's ways join up
    way_geometries = dict(zip(highways["osm_id"], highways.geometry))
    # every road that isn't a path, for finding which road a pavement runs beside
    road_lines = highways.loc[~highways["highway"].isin(PATHS), ["name", "geometry"]].to_crs(32630) \
        .reset_index(drop=True)

    # the island's land, for the static maps: the sheadings reach to the coast
    land = unary_union([shape(f["geometry"]) for f in places.read_boundaries()
                        if f["properties"].get("admin_level") == "6"])

    updated = osm_updated()

    place_list = places.read_places()
    summaries = []
    for place in place_list:
        summary = build_place(output_dir, place, places.roads_in_place(highways, place),
                              places.markers(place_list, place), highways, main_roads, way_geometries, road_lines, land,
                              updated, suggestions.get(place["slug"], []))
        summaries.append(summary)
        log(f"{place['name']}: {summary['streets']} streets from {summary['ways']} ways")

    write_index(output_dir, summaries, updated)
    places.remove_old_pages(output_dir, place_list)
    return updated


def build_place(output_dir, place, roads, others, highways, main_roads, way_geometries, road_lines, land, updated,
                suggestions):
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
        "name_gv": place["name_gv"],
        "type": place["type"],
        "area_note": place["area_note"],
        "streets": len(streets),
        "ways": sum(s["ways"] for s in streets),
        "length_km": round(sum(s["length_m"] for s in streets) / 1000, 1),
    }

    data = {
        "place": summary,
        "boundary": places.outline_geojson(place),
        "others": others,
        "streets": [{k: v for k, v in s.items() if k != "rows"} for s in streets],
        "roads": {"type": "FeatureCollection", "features": features},
    }

    image = os.path.join("images", place["slug"] + ".png")
    draw_map(os.path.join(output_dir, image), summary, roads, place, highways, main_roads, land)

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


def unnamed_main_roads(main_roads, place):
    """The main roads in a place that have no name, cut to its area. In the wider area around a village's core,
    only those with the road number of a main road in the core, as only streets carrying on from the core are
    taken in there (see places.roads_in_place)."""
    unnamed = main_roads[main_roads["name"].isna()]
    core = places.roads_in(unnamed, place["core"])
    ring = place["geometry"].difference(place["core"])
    if "boundary" in place or ring.is_empty:
        return core
    refs = set(places.roads_in(main_roads, place["core"])["ref"].dropna())
    return pandas.concat([core, places.roads_in(unnamed[unnamed["ref"].isin(refs)], ring)])


def draw_map(path, summary, roads, place, highways, main_roads, land):
    """A static map of the place's streets over the other main and named roads, with an inset of where it is on
    the island and its name, saved as a PNG. Main roads are drawn whether or not they have a name, so they
    link up; smaller roads only if they are named."""
    columns = ["highway", "geometry"]
    roads = pandas.concat([roads[columns], unnamed_main_roads(main_roads, place)[columns]])
    width, height = IMAGE_SIZE
    scale = IMAGE_SCALE
    to_utm = Transformer.from_crs(4326, 32630, always_xy=True)

    # fit the place's streets (or its area, if it has none) into the image, with a margin
    extent = roads.total_bounds if len(roads) else place["geometry"].bounds
    minx, miny = to_utm.transform(extent[0], extent[1])
    maxx, maxy = to_utm.transform(extent[2], extent[3])
    margin = 0.08
    span_x = max(maxx - minx, 300) * (1 + 2 * margin)
    span_y = max(maxy - miny, 300) * (1 + 2 * margin)
    # fit the streets into the space above the label and left of the inset
    panel_h = label_height()
    metres_per_px = max(span_x / (width - INSET_WIDTH - INSET_DIVIDER), span_y / (height - panel_h))
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    cx += (INSET_WIDTH + INSET_DIVIDER) / 2 * metres_per_px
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
                points = project(line.coords)
                pixels = max(2, round(line_width * thinning * scale))
                draw.line(points, fill=colour, width=pixels, joint="curve")
                # rounded ends, so the pieces of a road join without a nick between them
                r = pixels / 2
                for x, y in (points[0], points[-1]):
                    draw.ellipse([x - r, y - r, x + r, y + r], fill=colour)

    # every other named road and main road in view, for context
    for layer in (highways, main_roads):
        for geometry in layer.geometry.iloc[sorted(layer.sindex.query(view, predicate="intersects"))]:
            draw_lines(geometry, IMAGE_CONTEXT, 2)

    # the place's streets, minor roads first so main roads are drawn on top
    ordered = sorted(zip(roads["highway"], roads.geometry), key=lambda r: IMAGE_WIDTHS.get(r[0], 0))
    for highway, geometry in ordered:
        draw_lines(geometry, IMAGE_STREET, IMAGE_WIDTHS.get(highway, IMAGE_WIDTH_DEFAULT))

    draw_inset(draw, land, to_utm.transform(place["lon"], place["lat"]), width, height - panel_h, scale)
    draw_label(draw, summary, width, height, scale)

    img = img.resize(IMAGE_SIZE, Image.LANCZOS)
    # a palette image is a fraction of the size and looks the same for a map like this (the default way of
    # choosing the palette, median cut, can lose the colours of small details)
    img.quantize(colors=128, method=Image.Quantize.FASTOCTREE).save(path, optimize=True)


def draw_inset(draw, land, point, width, height, scale):
    """The whole island in grey with a dot at the place (point, in UTM), in a panel down the right of the
    map, which is height pixels tall (before scaling)."""
    s = scale
    left = width - INSET_WIDTH
    draw.rectangle([left * s, 0, width * s, height * s], fill=IMAGE_SEA)
    draw.rectangle([(left - INSET_DIVIDER) * s, 0, left * s, height * s], fill=(255, 255, 255))

    island = geopandas.GeoSeries([land], crs=4326).to_crs(32630).iloc[0]
    minx, miny, maxx, maxy = island.bounds
    metres_per_px = max((maxx - minx) / (INSET_WIDTH - 2 * INSET_MARGIN), (maxy - miny) / (height - 2 * INSET_MARGIN))
    cx, cy = left + INSET_WIDTH / 2, height / 2

    def project(x, y):
        return ((cx + (x - (minx + maxx) / 2) / metres_per_px) * s, (cy - (y - (miny + maxy) / 2) / metres_per_px) * s)

    for polygon in getattr(island, "geoms", [island]):
        draw.polygon([project(x, y) for x, y in polygon.exterior.coords], fill=IMAGE_LAND)

    x, y = project(*point)
    for radius, colour in ((13, (255, 255, 255)), (9.5, IMAGE_STREET)):
        draw.ellipse([x - radius * s, y - radius * s, x + radius * s, y + radius * s], fill=colour)


LABEL_PAD = 24
LABEL_GAP = 8


def label_fonts():
    s = IMAGE_SCALE
    return (ImageFont.load_default(size=56 * s), ImageFont.load_default(size=40 * s),
            ImageFont.load_default(size=26 * s), ImageFont.load_default(size=15 * s))


def label_height():
    """Height of the label panel along the bottom of the image, in pixels before scaling: the same for every
    place, whatever letters are in its name, so the thumbnails on the index page can crop it off."""
    title_font, _, sub_font, _ = label_fonts()
    title_h = title_font.getbbox("Ag")[3]
    sub_h = sub_font.getbbox("Ag")[3]
    return (title_h + LABEL_GAP + sub_h) / IMAGE_SCALE + 2 * LABEL_PAD


def draw_label(draw, summary, width, height, scale):
    """The place's name, with its Manx name beside it, and a line about the report below, in a white
    panel along the bottom of the image, with the OpenStreetMap credit above it, in the corner of the inset."""
    s = scale
    title_font, gv_font, sub_font, small_font = label_fonts()
    panel_top = (height - label_height()) * s
    draw.rectangle([0, panel_top, width * s, height * s], fill=(255, 255, 255))

    x, y = (LABEL_PAD + 8) * s, panel_top + LABEL_PAD * s
    draw.text((x, y), summary["name"], font=title_font, fill=(20, 20, 20), anchor="la")
    if summary["name_gv"] and summary["name_gv"] != summary["name"]:
        # on the same baseline as the name
        baseline = y + title_font.getmetrics()[0]
        gv_x = x + draw.textlength(summary["name"], font=title_font) + 24 * s
        draw.text((gv_x, baseline), summary["name_gv"], font=gv_font, fill=(90, 90, 90), anchor="ls")

    sub = f"{TITLE} · {summary['type'].capitalize()}"
    sub_y = y + title_font.getbbox("Ag")[3] + LABEL_GAP * s
    draw.text((x, sub_y), sub, font=sub_font, fill=IMAGE_STREET)

    credit = "© OpenStreetMap contributors"
    credit_w = draw.textlength(credit, font=small_font)
    draw.text(((width - 10) * s - credit_w, panel_top - 24 * s), credit, font=small_font, fill=(90, 90, 90))


def place_title(summary):
    name = summary["name"]
    if summary["name_gv"] and summary["name_gv"] != summary["name"]:
        name += f" / {summary['name_gv']}"
    return name


def improve_html(summary, suggestions):
    """The Improve this place panel: links to the place's mapping suggestions, those for people who know it first"""
    if not suggestions:
        return ""
    ask = [t for t in suggestions if t["ask"]]
    edit = [t for t in suggestions if not t["ask"]]
    body = ""
    if ask:
        body += f"""
        <p><strong>If you know {html.escape(summary["name"])}</strong>, or are out and about there. Choose one on the map to answer its question, with no account needed:</p>{improve.task_list(ask, summary["slug"])}"""
    if edit:
        body += f"""
        <p><strong>From home</strong>, by editing OpenStreetMap:</p>{improve.task_list(edit, summary["slug"])}"""
    body += f"""
        <p><a href="{improve.REPORT_URL}#place={summary['slug']}">See them all on a map</a></p>"""
    return improve.panel("Improve this place", sum(t["count"] for t in suggestions), body)


def place_html(summary, data, image, updated, suggestions):
    name = place_title(summary)
    title = html.escape(f"{name} - {SHORT_TITLE}")
    count = f"{summary['streets']} street" + ("" if summary["streets"] == 1 else "s")
    description = html.escape(f"{summary['name']}, Isle of Man: a map and list of its streets, "
                              "from OpenStreetMap.")
    page_url = SITE_URL + summary["slug"] + ".html"
    image_url = SITE_URL + image
    # Embed the data inline so the page also works when opened from disk
    data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{page_title(title)}</title>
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
  {map_header(html.escape(name),
               f'''<p>{summary["type"].capitalize()} · {count} · {summary["length_km"]} km of road ·
      <a href="{image}">Map image</a></p>
      <p class="muted">Area: {html.escape(summary["area_note"])}</p>''', breadcrumbs(SHORT_TITLE))}
  <div class="layout">
    <aside>{improve_html(summary, suggestions)}
      <input type="search" id="filter" placeholder="Filter streets">
      <ul id="streets" class="gz-streets"></ul>
    </aside>
    <div id="map"></div>
  </div>
  {page_footer(updated)}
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
      </li>"""

    sections = "\n".join(
        f"""    <h2>{heading}</h2>
    <ul class="gz-cards">
{chr(10).join(card(s) for s in items)}
    </ul>"""
        for heading, items in places.grouped(summaries, lambda s: s["type"])
    )

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{page_title(SHORT_TITLE)}</title>
  <link rel="stylesheet" href="../assets/style.css">
</head>
<body>
  {site_header()}
  <main class="page wide">
    <h1>{TITLE}</h1>
    <p>The streets of each city, town, village and hamlet in OpenStreetMap (<code>place=*</code>), from the
      <a href="../../data/openstreetmap/outputs/named-highways/">named highways</a> dataset.
      A place's area is its town or village boundary where it has one, otherwise its mapped outline or the
      area around its centre, taking in nearby residential streets and stopping halfway to neighbouring places.
      Every way with the same name in a place
      is treated as one street. Pavements and footpaths named after the road they run beside or join are
      left out as part of that street; other named paths, such as terraces along a street, are listed as
      streets of their own and marked as paths.</p>
{sections}
  </main>
  {page_footer(updated)}
</body>
</html>
"""
    with open(os.path.join(output_dir, "index.html"), "w") as fp:
        fp.write(page)
