import os
import re
import json
import html
from collections import Counter
from shapely import prepare
from shapely.geometry import Point, Polygon, shape
from src.helpers import log
from src.reports.updated import osm_updated
from src.reports.page import breadcrumbs, map_header, page_footer, page_title, site_header
from src.reports import places as settlements
from src.reports.mapping_suggestions.tasks import TASKS
from src.reports.urban_landuse import SORT_SCRIPT

"""
Addresses report

Every address mapped in OpenStreetMap (the nodes and ways with address tags in the addresses dataset), each at its
point, or the centroid of its area. An address is full if it has every one of PARTS, otherwise partial.

An address with a suggestion in any of the mapping suggestions tasks in SUGGESTION_TASKS links to it. Those are
read from the tasks' GeoJSON files, so the Mapping suggestions report is built before this one (see reports in
__init__.py).

Writes:
  data.js     the addresses, for the map
  index.html  map of the addresses, coloured by whether they are full, with a list that can be filtered
  list.html   tables of what is missing, and of the addresses in each place
"""


# TITLE: page headings; SHORT_TITLE: <title>, the list of reports and breadcrumbs. They're the same unless a report needs
# a longer heading.
TITLE = "Addresses"
SHORT_TITLE = TITLE

addresses_file = "data/openstreetmap/outputs/addresses/addresses.geojson"
suggestions_dir = "reports/mapping-suggestions/tasks/"

STATUSES = {"full": "Full address", "partial": "Partial address"}

# What a full address has: any one of the tags for each part. addr:place counts as both the street and the town, as
# rural addresses often have it instead of either.
PARTS = {
    "property": {"label": "House number or name",
                 "tags": ["addr:housenumber", "addr:housename", "addr:unit"]},
    "street": {"label": "Street or place",
               "tags": ["addr:street", "addr:substreet", "addr:place"]},
    "town": {"label": "Town or village",
             "tags": ["addr:city", "addr:town", "addr:village", "addr:hamlet", "addr:place"]},
    "postcode": {"label": "Postcode",
                 "tags": ["addr:postcode"]},
}

# Mapping suggestions tasks to link addresses to, with the text of the link
SUGGESTION_TASKS = {
    "address-postcode": "Add the postcode",
    "address-postcode-check": "Check the postcode",
    "address-street": "Fix the street name",
}

OUTSIDE = "Outside towns, villages and hamlets"

COORD_PRECISION = 6


def addresses(output_dir):
    os.makedirs(output_dir, exist_ok=True)

    places = settlements.read_places()
    found = read_addresses(places, read_suggestions())
    summary = summarise(found, places)
    log(f"Addresses: {summary['total']} addresses, {summary['full']} full, {summary['suggested']} with a suggestion")

    updated = osm_updated()
    with open(os.path.join(output_dir, "data.js"), "w") as fp:
        fp.write(data_js(found, places))
    with open(os.path.join(output_dir, "index.html"), "w") as fp:
        fp.write(map_html(summary, updated))
    with open(os.path.join(output_dir, "list.html"), "w") as fp:
        fp.write(list_html(summary, updated))
    return updated


"""
Addresses
"""


def read_suggestions():
    """The suggestions for each address: {"way/123": [{task, status, open}]}. open is the suggestion's key on the
    mapping suggestions map (s.key in its map.js), which is by its first address where it covers several."""
    suggestions = {}
    for task in SUGGESTION_TASKS:
        with open(f"{suggestions_dir}{task}.geojson") as fp:
            features = json.load(fp)["features"]
        for f in features:
            elements = f["properties"]["osm"].split(";")
            status = f["properties"]["status"]
            for element in elements:
                suggestions.setdefault(element, []).append(
                    {"task": task, "status": status, "open": f"{task}/{elements[0]}/{status}"})
    return suggestions


def centre(geometry):
    """A point, or the centroid of an area. Areas come through as closed lines."""
    if geometry.geom_type == "LineString" and geometry.is_closed and len(geometry.coords) > 3:
        geometry = Polygon(geometry.coords)
    return geometry.centroid


def natural(text):
    """Sort key putting 2 before 10"""
    return [(0, int(t), "") if t.isdigit() else (1, 0, t) for t in re.findall(r"\d+|\D+", (text or "").lower())]


def read_addresses(places, suggestions):
    for place in places:
        prepare(place["geometry"])
    with open(addresses_file) as fp:
        features = json.load(fp)["features"]

    found = []
    for f in features:
        p = f["properties"]
        key = f"{p['osm_type']}/{p['osm_id']}"
        point = centre(shape(f["geometry"]))
        missing = [part for part, spec in PARTS.items() if not any(p.get(tag) for tag in spec["tags"])]
        found.append({
            "id": key,
            "lat": round(float(point.y), COORD_PRECISION),
            "lon": round(float(point.x), COORD_PRECISION),
            "name": p.get("name") or "",
            # without the addr: they all start with
            "tags": {k[len("addr:"):]: v for k, v in p.items() if k.startswith("addr:")},
            "missing": missing,
            # two where places overlap, none in the countryside
            "places": [i for i, place in enumerate(places)
                       if place["geometry"].covers(Point(point.x, point.y))],
            "suggestions": suggestions.get(key, []),
        })
    # along each street in turn, those without one last
    def order(a):
        t = a["tags"]
        street = t.get("street") or t.get("place") or ""
        return (not street, street.lower(), (t.get("city") or "").lower(), (t.get("substreet") or "").lower(),
                natural(t.get("housenumber")), (t.get("housename") or a["name"]).lower(), natural(t.get("unit")), a["id"])
    return sorted(found, key=order)


def counts(found):
    missing = Counter(part for a in found for part in a["missing"])
    tasks = Counter(task for a in found for task in {s["task"] for s in a["suggestions"]})
    return {
        "total": len(found),
        "full": sum(1 for a in found if not a["missing"]),
        "missing": {part: missing[part] for part in PARTS},
        "suggested": sum(1 for a in found if a["suggestions"]),
        "tasks": {task: tasks[task] for task in SUGGESTION_TASKS},
    }


def summarise(found, places):
    by_place = []
    for i, place in enumerate(places):
        inside = [a for a in found if i in a["places"]]
        if inside:
            by_place.append({**{k: place[k] for k in ("slug", "name", "name_gv", "type")}, **counts(inside)})
    return {**counts(found), "by_place": by_place,
            "outside": counts([a for a in found if not a["places"]]),
            # partial addresses by what they are missing, most common first
            "combinations": Counter(tuple(a["missing"]) for a in found if a["missing"]).most_common()}


"""
Pages
"""


def json_script(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def data_js(found, places):
    """The data for the map, with an address on each line, leaving out anything empty"""
    tasks = {t["id"]: t for t in TASKS}
    about = {
        "statuses": STATUSES,
        "parts": {part: spec["label"] for part, spec in PARTS.items()},
        "places": [{k: p[k] for k in ("slug", "name", "type")} for p in places],
        "tasks": {task: {"text": text, "statuses": tasks[task]["statuses"]}
                  for task, text in SUGGESTION_TASKS.items()},
    }
    rows = ",\n".join(json_script({k: v for k, v in a.items() if v not in ("", [])}) for a in found)
    return (f"// Written by src/reports/addresses.py; read by map.js\n"
            f"const DATA = {json_script(about)};\nDATA.addresses = [\n{rows}\n];\n")


HEAD = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>{extra}
  <link rel="stylesheet" href="../assets/style.css">
</head>"""


def percent(n, total):
    share = 100 * n / total if total else 0
    # not rounded to all or none of them unless it is
    if 0 < share < 1:
        return "<1%"
    if 99 < share < 100:
        return ">99%"
    return f"{share:.0f}%"


def stats_text(s):
    return (f"{s['total']:,} addresses mapped in OpenStreetMap. {s['full']:,} ({percent(s['full'], s['total'])}) are "
            f"full, with a house number or name, a street or place, a town or village, and a postcode. The other "
            f"{s['total'] - s['full']:,} are missing at least one of those.")


def map_html(summary, updated):
    e = html.escape
    extra = """
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
        integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">"""

    def options(rows):
        return "".join(f'<option value="{e(value)}">{e(label)}</option>' for value, label in rows)

    place_options = "".join(
        f'<optgroup label="{heading}">{options((r["slug"], r["name"]) for r in rows)}</optgroup>'
        for heading, rows in settlements.grouped(summary["by_place"], lambda r: r["type"]))
    missing_options = options((part, f"No {spec['label'].lower()}") for part, spec in PARTS.items())
    return HEAD.format(title=page_title(SHORT_TITLE), extra=extra) + f"""
<body class="map-page">
  {map_header(TITLE,
               f'<p>{e(stats_text(summary))} {summary["suggested"]:,} have a mapping suggestion to improve them. '
               f'<a href="list.html">Tables of what is missing in each place</a></p>')}
  <div class="layout">
    <aside class="cr-aside">
      <div class="legend" id="legend"></div>
      <div class="cr-controls ad-controls">
        <select id="place" aria-label="Place"><option value="">Everywhere</option>{place_options}<option value="outside">{OUTSIDE}</option></select>
        <select id="missing" aria-label="Missing"><option value="">Complete or not</option>{missing_options}</select>
        <select id="suggestion" aria-label="Suggestion"><option value="">With or without a suggestion</option><option value="any">Any suggestion</option>{options(SUGGESTION_TASKS.items())}</select>
        <input type="search" id="filter" placeholder="Filter by address, name or postcode">
      </div>
      <p class="muted cr-count" id="count"></p>
      <ul id="addresses" class="items ms-items"></ul>
    </aside>
    <div id="map"></div>
  </div>
  {page_footer(updated)}
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
          integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" crossorigin=""></script>
  <script src="data.js"></script>
  <script src="map.js"></script>
</body>
</html>
"""


def list_html(summary, updated):
    e = html.escape

    def cells(c, link=None):
        """Counts for a row. link: the place's options in the address of the map, to link each number to its addresses"""
        def number(n, options):
            if not n:
                return '<td class="num" data-sort="0"></td>'
            text = f'<a href="index.html#{link}&amp;{options}">{n:,}</a>' if link else f"{n:,}"
            return f'<td class="num" data-sort="{n}">{text}</td>'
        share = c["full"] / c["total"] if c["total"] else 0
        return (f'<td class="num">{c["total"]:,}</td>'
                f'{number(c["full"], "hide=partial")}'
                f'<td class="num" data-sort="{share:.4f}">{percent(c["full"], c["total"])}</td>'
                + "".join(number(c["missing"][part], f"missing={part}") for part in PARTS)
                + "".join(number(c["tasks"][task], f"suggestion={task}") for task in SUGGESTION_TASKS))

    rows = []
    for r in summary["by_place"]:
        manx = f' <span class="muted">{e(r["name_gv"])}</span>' if r["name_gv"] else ""
        rows.append(f"""      <tr>
        <td data-sort="{e(r['name'])}"><a href="index.html#place={r['slug']}">{e(r['name'])}</a>{manx}</td><td>{e(r['type'])}</td>
        {cells(r, f"place={r['slug']}")}
      </tr>""")
    if summary["outside"]["total"]:
        rows.append(f"""      <tr>
        <td data-sort="~"><a href="index.html#place=outside">{OUTSIDE}</a></td><td></td>
        {cells(summary["outside"], "place=outside")}
      </tr>""")

    combinations = "\n".join(
        f"      <tr><td>{e(', '.join(PARTS[part]['label'] for part in parts))}</td>"
        f"<td class=\"num\">{n:,}</td></tr>" for parts, n in summary["combinations"])
    definition = "\n".join(
        f"      <li>{e(spec['label'])}: {', '.join(f'<code>{t}</code>' for t in spec['tags'])}</li>"
        for spec in PARTS.values())
    part_heads = "".join(f'<th class="num" data-type="num">No {e(spec["label"].lower())}</th>' for spec in PARTS.values())
    task_heads = "".join(f'<th class="num" data-type="num">{e(text)}</th>' for text in SUGGESTION_TASKS.values())

    return HEAD.format(title=page_title(f"{SHORT_TITLE}: tables"), extra="") + f"""
<body>
  {site_header()}
  <main class="page wide">
    {breadcrumbs(SHORT_TITLE)}
    <h1>{TITLE}</h1>
    <p>{e(stats_text(summary))}</p>
    <p class="muted">Source: the OpenStreetMap <a href="../../data/openstreetmap/outputs/addresses/">addresses</a>
      dataset, which can be downloaded in full, with places from the <a href="../gazetteer/index.html">gazetteer</a>.
      The suggestions are from the <a href="../mapping-suggestions/index.html#tasks={','.join(SUGGESTION_TASKS)}">mapping
      suggestions</a>.</p>

    <h2>What counts as a full address</h2>
    <p>One with at least one of the tags for each of these. The name of a shop or a school (<code>name</code>) isn't
      counted as a house name. <code>addr:place</code> counts as both the street and the town, as rural addresses often
      have it instead of either.</p>
    <ul>
{definition}
    </ul>

    <h2>Addresses by place</h2>
    <p>How many addresses in each place are full, how many are missing each part, and how many have a mapping
      suggestion. Each number links to its addresses on the map. An address where two places overlap is counted
      in both, but only once in the total.</p>
    <table class="cr-summary ad-table sortable">
      <thead><tr><th>Place</th><th>Type</th><th class="num" data-type="num">Addresses</th>
        <th class="num" data-type="num">Full</th><th class="num" data-type="num">% full</th>
        {part_heads}{task_heads}</tr></thead>
      <tbody>
{chr(10).join(rows)}
      </tbody>
      <tfoot><tr><th>Total</th><td></td>{cells(summary)}</tr></tfoot>
    </table>

    <h2>What partial addresses are missing</h2>
    <table class="cr-summary">
      <thead><tr><th>Missing</th><th class="num">Addresses</th></tr></thead>
      <tbody>
{combinations}
      </tbody>
    </table>
  </main>
  {page_footer(updated)}
  <script>{SORT_SCRIPT}</script>
</body>
</html>
"""
