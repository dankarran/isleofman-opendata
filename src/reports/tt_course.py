import os
import re
import json
import html
from shapely.geometry import shape, LineString, Point
from shapely.ops import transform
from src.helpers import log
from src.osm_relations import projections, METRES_PER_MILE
from src.reports.updated import osm_updated, updated_html
from src.reports.page import map_header

"""
Isle of Man TT Mountain Course report

The Snaefell Mountain Course as mapped in OpenStreetMap (relation 188240): the roads that make it up and the named
corners, milestones and other features along it, each with its distance from the start line. Also lists things
that may need fixing in OpenStreetMap:

  - gaps in the course, where consecutive roads in the relation don't join (a road missing from the relation)
  - milestones beside the course that aren't members of the relation
  - members of the relation with no tags (usually a stray road node)
  - fixme tags on members

Writes:
  index.html  map of the course with mile markers and features, with the features listed in course order
  list.html   tables of the course roads, the features and the issues
"""

# TITLE: page headings and <title>, for findability; SHORT_TITLE: home page cards, the reports index and breadcrumbs
TITLE = "Isle of Man TT Mountain Course"
SHORT_TITLE = "TT course"

course_file = "data/openstreetmap/outputs/tt-course/tt-course.geojson"
RELATION_ID = 188240

PRECISION = 6

# Kinds of feature, for the map's colours and legend
KINDS = {
    "start": "Start line",
    "milestone": "Milestone",
    "milestone-missing": "Milestone not in the relation",
    "corner": "Named place or corner",
    "building": "Building",
    "untagged": "Member with no tags",
}

# Tags shown for each feature, in this order
DETAIL_TAGS = [
    ("name:gv", "Manx name"),
    ("alt_name", "Also known as"),
    ("old_name", "Formerly"),
    ("description", "Description"),
    ("highway", "highway"),
    ("tourism", "tourism"),
    ("place", "place"),
    ("historic", "historic"),
    ("building", "building"),
    ("amenity", "amenity"),
    ("fixme", "Fixme"),
]

MILESTONE_RE = re.compile(r"^(\d+)(?:st|nd|rd|th)\s+Milestone$", re.I)


def tt_course(output_dir):
    os.makedirs(output_dir, exist_ok=True)

    with open(course_file) as fp:
        features = json.load(fp)["features"]

    route, roads, items = split_features(features)
    to_metres, to_degrees = projections([{"lon": c[0], "lat": c[1]} for c in route_coords(route)])
    line = transform(to_metres, LineString(route_coords(route)))

    summary = summarise(route, roads, items)
    log(f"TT course: {summary['miles']} miles, {summary['roads']} roads, {summary['features']} features, "
        f"{summary['milestones']} milestones ({summary['milestones_missing']} not in the relation), "
        f"{summary['gaps']} gaps")

    road_groups = group_roads(roads, line, to_metres)
    data = {
        "kinds": KINDS,
        "summary": summary,
        "route": round_geometry(route["geometry"]),
        "gaps": route["properties"].get("@gaps", []),
        "miles": mile_markers(line, to_degrees),
        "items": items,
    }

    updated = osm_updated()
    with open(os.path.join(output_dir, "index.html"), "w") as fp:
        fp.write(map_html(summary, data, updated))
    with open(os.path.join(output_dir, "list.html"), "w") as fp:
        fp.write(list_html(summary, road_groups, items, data["gaps"], updated))
    return updated


"""
Source
"""


def split_features(features):
    route = features[0]
    roads = [f for f in features if f["properties"]["@part"] == "road"]
    items = []
    for f in features:
        p = f["properties"]
        if p["@part"] != "feature":
            continue
        point = shape(f["geometry"]).representative_point()
        tags = {k: v for k, v in p.items() if not k.startswith("@")}
        items.append({
            "type": p["@type"],
            "id": p["@id"],
            "lat": round(point.y, PRECISION),
            "lon": round(point.x, PRECISION),
            "name": tags.get("name", ""),
            "kind": kind(p, tags),
            "member": p["@member"],
            "miles": p.get("@distance_miles"),
            "offset": p.get("@offset_m"),
            "tags": {k: tags[k] for k, _ in DETAIL_TAGS if tags.get(k)},
            "wikidata": tags.get("wikidata", ""),
            "wikipedia": tags.get("wikipedia", ""),
            "milestone": milestone_number(tags),
        })
    items.sort(key=lambda i: (i["miles"] if i["miles"] is not None else 1e9, i["id"]))
    return route, roads, items


def kind(p, tags):
    if not tags:
        return "untagged"
    if tags.get("highway") == "milestone":
        return "milestone" if p["@member"] else "milestone-missing"
    if "start line" in tags.get("name", "").lower():
        return "start"
    if p["@type"] == "way" and tags.get("building"):
        return "building"
    return "corner"


def milestone_number(tags):
    match = MILESTONE_RE.match(tags.get("name", "").strip())
    return int(match.group(1)) if match else None


def route_coords(route):
    g = route["geometry"]
    return g["coordinates"] if g["type"] == "LineString" else [c for part in g["coordinates"] for c in part]


def round_geometry(geometry):
    def rnd(coords):
        if isinstance(coords[0], (int, float)):
            return [round(coords[0], PRECISION), round(coords[1], PRECISION)]
        return [rnd(c) for c in coords]
    return {"type": geometry["type"], "coordinates": rnd(geometry["coordinates"])}


def summarise(route, roads, items):
    p = route["properties"]
    milestones = [i for i in items if i["kind"] in ("milestone", "milestone-missing")]
    return {
        "name": p.get("name", ""),
        "name_gv": p.get("name:gv", ""),
        "alt_name": p.get("alt_name", ""),
        "wikipedia": p.get("wikipedia", ""),
        "wikidata": p.get("wikidata", ""),
        "miles": round(p["@distance_miles"], 2),
        "km": round(p["@distance_km"], 2),
        "roads": len(roads),
        "features": sum(1 for i in items if i["kind"] in ("start", "corner", "building")),
        "milestones": len(milestones),
        "milestones_missing": sum(1 for i in milestones if not i["member"]),
        "untagged": sum(1 for i in items if i["kind"] == "untagged"),
        "fixme": sum(1 for i in items if "fixme" in i["tags"]),
        "gaps": len(p.get("@gaps", [])),
        "by_kind": {k: sum(1 for i in items if i["kind"] == k) for k in KINDS},
    }


"""
Course roads and mile markers
"""


def group_roads(roads, line, to_metres):
    """Consecutive course roads with the same name and ref, with the stretch of the course they cover"""
    length = line.length
    spans = []
    for f in roads:
        p = f["properties"]
        way = transform(to_metres, LineString(f["geometry"]["coordinates"]))
        # the way's vertices that are on the course (not the unused part of a roundabout)
        on_course = [line.project(Point(c)) for c in way.coords if line.distance(Point(c)) < 2]
        if not on_course:
            continue
        start, end = min(on_course), max(on_course)
        if end - start > length / 2:
            # the way spans the start line: list it from the start (its stretch before the start line is the
            # last few metres of the lap)
            start, end = 0, max(d for d in on_course if d < length / 2)
        spans.append({"name": p.get("name", ""), "ref": p.get("ref", ""), "start": start, "end": end,
                      "ids": [p["@id"]]})

    spans.sort(key=lambda s: (s["start"], s["end"]))
    groups = []
    for s in spans:
        if groups and (groups[-1]["name"], groups[-1]["ref"]) == (s["name"], s["ref"]):
            groups[-1]["end"] = max(groups[-1]["end"], s["end"])
            groups[-1]["ids"] += s["ids"]
        else:
            groups.append(dict(s))
    for g in groups:
        g["from"] = round(max(g["start"], 0) / METRES_PER_MILE, 2)
        g["to"] = round(g["end"] / METRES_PER_MILE, 2)
    return groups


def mile_markers(line, to_degrees):
    markers = []
    mile = 1
    while mile * METRES_PER_MILE < line.length:
        point = line.interpolate(mile * METRES_PER_MILE)
        lon, lat = to_degrees(point.x, point.y)
        markers.append({"mile": mile, "lat": round(lat, PRECISION), "lon": round(lon, PRECISION)})
        mile += 1
    return markers


"""
Pages
"""

HEAD = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>{extra}
  <link rel="stylesheet" href="../assets/style.css">
</head>"""

SOURCES = f"""<p class="muted">Source: the OpenStreetMap
      <a href="../../data/openstreetmap/outputs/tt-course/">TT course dataset</a>, built from the
      <a href="https://www.openstreetmap.org/relation/{RELATION_ID}">Snaefell Mountain Course relation</a>.
      The course is the relation's roads joined in order and measured from the start line, so distances are as
      mapped and may differ a little from official figures. Milestones within 15 m of the course are included even
      if they aren't in the relation.</p>"""


def stats_text(s):
    text = (f"{s['miles']} miles ({s['km']} km) over {s['roads']} roads in OpenStreetMap, with {s['features']} "
            f"named features along the course and {s['milestones']} milestones")
    if s["milestones_missing"]:
        text += f" ({s['milestones_missing']} not in the relation)"
    text += "."
    if s["gaps"]:
        text += f" The course has {s['gaps']} gap{'s' if s['gaps'] > 1 else ''} where its roads don't join."
    return text


def map_html(summary, data, updated):
    data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    extra = """
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
        integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">"""
    return HEAD.format(title=TITLE, extra=extra) + f"""
<body class="map-page">
  {map_header('<a href="../../index.html">Isle of Man open data</a>', TITLE, updated,
               f'<p>{html.escape(stats_text(summary))} <a href="list.html">Tables of roads, features and issues</a></p>')}
  <div class="layout">
    <aside>
      <div class="legend" id="legend"></div>
      <input id="filter" type="search" placeholder="Filter by name">
      <ul id="features" class="items tt-items"></ul>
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


def osm_link(item, text):
    return (f'<a href="https://www.openstreetmap.org/{item["type"]}/{item["id"]}">'
            f'{html.escape(text)}</a>')


def item_name(item):
    if item["name"]:
        return item["name"]
    if item["kind"] in ("milestone", "milestone-missing"):
        return "Milestone"
    return f"{item['type']} {item['id']}"


def wiki_links(item):
    e = html.escape
    links = []
    if item["wikipedia"]:
        lang, _, title = item["wikipedia"].partition(":")
        if title:
            links.append(f'<a href="https://{e(lang)}.wikipedia.org/wiki/{e(title.replace(" ", "_"))}">Wikipedia</a>')
    if item["wikidata"]:
        links.append(f'<a href="https://www.wikidata.org/wiki/{e(item["wikidata"])}">{e(item["wikidata"])}</a>')
    return " · ".join(links)


def list_html(summary, road_groups, items, gaps, updated):
    e = html.escape

    road_rows = "\n".join(
        f"""      <tr><td class="num">{g['from']:.2f}</td><td class="num">{g['to']:.2f}</td>
        <td>{e(g['name']) or '<span class="muted">(no name)</span>'}</td><td>{e(g['ref'])}</td>
        <td class="num">{len(g['ids'])}</td></tr>"""
        for g in road_groups
    )

    feature_rows = []
    for i in items:
        if i["kind"] == "untagged":
            continue
        t = i["tags"]
        feature_rows.append(f"""      <tr class="tt-{i['kind']}">
        <td class="num">{i['miles']:.2f}</td>
        <td><span class="dot"></span>{osm_link(i, item_name(i))}</td><td>{e(KINDS[i['kind']])}</td>
        <td>{e(t.get('name:gv', ''))}</td><td>{e(t.get('alt_name', ''))}</td><td>{wiki_links(i)}</td>
        <td class="num">{i['offset']:.0f}</td>
      </tr>""")

    issues = []
    for g in gaps:
        issues.append(f"""      <li>Gap of {g['metres']:.1f} m in the course between
        <a href="https://www.openstreetmap.org/way/{g['from']}">way {g['from']}</a> and
        <a href="https://www.openstreetmap.org/way/{g['to']}">way {g['to']}</a>: a road between them is probably
        missing from the relation.</li>""")
    for i in items:
        if i["kind"] == "milestone-missing":
            issues.append(f"""      <li>{osm_link(i, item_name(i))} at {i['miles']:.2f} miles, {i['offset']:.0f} m
        from the course, isn't in the relation.</li>""")
        elif i["kind"] == "untagged":
            issues.append(f"""      <li>{osm_link(i, f"{i['type'].capitalize()} {i['id']}")} at {i['miles']:.2f} miles is
        in the relation but has no tags.</li>""")
        if "fixme" in i["tags"]:
            issues.append(f"""      <li>{osm_link(i, item_name(i))}: fixme "{e(i['tags']['fixme'])}"</li>""")

    kind_counts = " · ".join(
        f'<span class="tt-{k}"><span class="dot"></span> {e(label)}: {summary["by_kind"][k]}</span>'
        for k, label in KINDS.items() if summary["by_kind"][k]
    )

    return HEAD.format(title=f"{TITLE}: tables", extra="") + f"""
<body>
  <main class="page wide">
    <p class="crumbs"><a href="../../index.html">Isle of Man open data</a> / <a href="index.html">{SHORT_TITLE}</a></p>
    <h1>{TITLE}</h1>
    {updated_html(updated)}
    <p>{e(stats_text(summary))}</p>
    <p class="tt-kinds">{kind_counts}</p>
    {SOURCES}

    <h2>Possible issues</h2>
    {'<ul>' + chr(10).join(issues) + '</ul>' if issues else '<p>None found.</p>'}

    <h2>Features along the course</h2>
    <p>Distances are in miles from the start line. Offset: how far the feature is from the course, in metres.</p>
    <table class="pb-table tt-table">
      <thead><tr><th class="num">Miles</th><th>Name</th><th>Kind</th><th>Manx name</th><th>Also known as</th>
        <th>Links</th><th class="num">Offset</th></tr></thead>
      <tbody>
{chr(10).join(feature_rows)}
      </tbody>
    </table>

    <h2>Course roads</h2>
    <p>The roads the course follows, in order, from and to (in miles from the start line).</p>
    <table class="pb-table">
      <thead><tr><th class="num">From</th><th class="num">To</th><th>Road</th><th>Ref</th>
        <th class="num">Ways</th></tr></thead>
      <tbody>
{road_rows}
      </tbody>
    </table>
  </main>
</body>
</html>
"""
