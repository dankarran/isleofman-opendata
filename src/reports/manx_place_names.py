import os
import json
import html
from collections import defaultdict
from urllib.parse import quote
from shapely.geometry import shape, Point
from src.helpers import log
from src.wikidata import item_url, qid_sort_key, read_items, wikipedia_url as page_url, write_csv, write_items
from src.reports.updated import osm_updated
from src.reports.page import breadcrumbs, map_header, page_footer, page_title, site_header
from src.reports import improve
from src.reports import places as settlements
from src.reports.registered_buildings import get_entities, label

"""
Manx place names report

Every named place=* and natural=* point in OpenStreetMap (towns, villages, hamlets, localities, farms, peaks,
bays, headlands ...), labelled
with its Manx name (name:gv), or its default name where it has no Manx name, and coloured by whether it
has a Manx name. Places without name:gv whose name contains a common Manx element (bal, cronk, beg ...)
are flagged as possibly already having a Manx name, each linked to the mapping suggestions task to check it. Places and features mapped as areas or lines are left
out: the main places also have a point. Natural features count with the other places, not the settlements.

Writes:
  index.html  map of the places, which can be filtered to cities, towns and villages or to the other places
  list.html   counts by type of place and a table of every place

update_dataset() makes the Wikidata Manx place names dataset (data/wikidata/outputs/manx-place-names/), of the
places with a Wikidata item, and fetches the details that the report uses. It's run by update.py --wikidata.
"""

# TITLE: page headings; SHORT_TITLE: <title>, the list of reports and breadcrumbs. They're the same unless a report needs
# a longer heading.
TITLE = "Manx place names"
SHORT_TITLE = TITLE

places_file = "data/openstreetmap/outputs/named-places/named-places.geojson"
natural_file = "data/openstreetmap/outputs/named-natural/named-natural.geojson"
# Names and Wikipedia page titles for the places' wikidata items, fetched by update_dataset()
wikidata_cache_file = "data/wikidata/sources/manx-place-names.json"
csv_file = "data/wikidata/outputs/manx-place-names/manx-place-names.csv"

COLUMNS = ["name_en", "name_gv", "wikidata_id", "wikidata_url", "wikipedia_en_url", "wikipedia_gv_url", "osm_tag",
           "osm_url", "osm_name", "osm_name_gv", "lat", "lon"]

PRECISION = 6

# place=* values counted as settlements; every other value is one of the smaller places
SETTLEMENTS = ["city", "town", "village"]

GROUPS = {
    "settlement": "Cities, towns and villages",
    "other": "Other places (hamlets, localities, farms, natural features ...)",
}

# The mapping suggestions task to check the possible Manx names
POSSIBLE_TASK = "manx-name-possible"

STATUSES = {
    "manx": "Manx name (name:gv)",
    "possible": "Possible Manx name",
    "missing": "No Manx name",
}

# Places are grouped by local authority area: the admin_level=8 boundaries, which are the parishes, with the
# towns and the villages that have their own commissioners as separate areas cut out of them. Places just
# offshore (rocks, gullets, bays ...) go to the nearest area within this distance.
NEAREST_AREA_M = 3000
# Places for the whole island rather than somewhere on it
WHOLE_ISLAND = "Whole island"
WHOLE_ISLAND_PLACES = {"country", "archipelago"}

# Parts of Manx place names: a place without name:gv whose name contains one of these (ignoring case) may
# already be a Manx name, which could be copied to name:gv
MANX_ELEMENTS = ["beg", "veg", "mooar", "moar", "voar", "ard", "bal", "-e-", "-y-", "-na-", "-ny-", " ny ", "ker",
                 "knock", "dhoo", "gob", "cronk", "close", "croit", "poyll", "pooil", "gue", "cooil", "cor", "creg",
                 "eary", "eairy", "glion", "gren", "lag", "lh", "mull", "mwyl", "ren", "rhe", "slieau", "chibbyr",
                 "bane", "vane", "booil"]


def manx_elements(name):
    """The Manx elements found in a name."""
    lower = name.lower()
    return [m for m in MANX_ELEMENTS if m in lower]


def manx_place_names(output_dir):
    os.makedirs(output_dir, exist_ok=True)

    places, areas = read_places()
    summary = summarise(places, areas)
    log(f"Manx place names: {summary['total']} places, {summary['manx']} with name:gv "
        f"({summary['manx_pct']}%), {summary['by_group']['settlement']['total']} cities, towns and villages")

    updated = osm_updated()
    data = {"groups": GROUPS, "statuses": STATUSES, "summary": summary, "places": places}
    with open(os.path.join(output_dir, "index.html"), "w") as fp:
        fp.write(map_html(summary, data, updated))
    with open(os.path.join(output_dir, "list.html"), "w") as fp:
        fp.write(list_html(summary, places, updated))
    return updated


"""
Source
"""


def read_points():
    """Every place and natural feature mapped as a point. Also used by the mapping suggestions task for the
    possible Manx names."""
    places = []
    seen = set()
    # a node tagged both place=* and natural=* (such as Douglas Head) is listed once, as a place
    for filepath, key in ((places_file, "place"), (natural_file, "natural")):
        with open(filepath) as fp:
            features = json.load(fp)["features"]
        for f in features:
            p = f["properties"]
            # points only: places and natural features mapped as areas or lines (ways) are left out
            if p.get("osm_type") != "node" or int(p["osm_id"]) in seen:
                continue
            seen.add(int(p["osm_id"]))
            places.append(read_place(p, key))
    return places


def read_places():
    places = read_points()
    link_street_pages(places)
    add_wikipedia(places)
    areas = add_areas(places)
    return sorted(places, key=place_sort_key), areas


def read_place(p, key):
    """One place from a named-places (key "place") or named-natural (key "natural") feature's properties."""
    name = (p.get("name") or "").strip()
    name_en = (p.get("name:en") or "").strip()
    name_gv = (p.get("name:gv") or "").strip()
    kind = p.get(key) or ""
    elements = [] if name_gv else manx_elements(name)
    return {
        "id": int(p["osm_id"]),
        "type": p.get("osm_type") or "node",
        "lat": round(float(p["lat"]), PRECISION),
        "lon": round(float(p["lon"]), PRECISION),
        # the tag that makes it a place: place=farm, natural=peak ...
        "key": key,
        "place": kind,
        "group": "settlement" if key == "place" and kind in SETTLEMENTS else "other",
        "name": name,
        "name_en": name_en if name_en != name else "",
        "name_gv": name_gv,
        # the map label: the Manx name, falling back to the default name
        "label": name_gv or name,
        "status": "manx" if name_gv else ("possible" if elements else "missing"),
        "elements": elements,
        "wikidata": p.get("wikidata") or "",
    }


def read_areas():
    """Local authority areas: [(name, Manx name, kind, geometry in metres)]."""
    # those that aren't parishes: the boundaries of cities, towns and villages
    kinds = {p["boundary"]: p["type"] for p in settlements.read_places() if "boundary" in p}
    return [(f["properties"]["name"], f["properties"].get("name:gv", ""),
             kinds.get(f["properties"]["@id"], "parish"), settlements.to_utm(shape(f["geometry"])))
            for f in settlements.read_boundaries()
            if f["properties"].get("admin_level") == "8" and f["geometry"]["type"] in ("Polygon", "MultiPolygon")]


def add_areas(places):
    """Add the local authority area each place is in ("area"), or the nearest one for places just offshore."""
    areas = read_areas()
    for p in places:
        if p["key"] == "place" and p["place"] in WHOLE_ISLAND_PLACES:
            p["area"] = WHOLE_ISLAND
            continue
        point = settlements.to_utm(Point(p["lon"], p["lat"]))
        inside = next((name for name, _, _, geometry in areas if geometry.contains(point)), None)
        if inside:
            p["area"] = inside
            continue
        metres, nearest = min((geometry.distance(point), name) for name, _, _, geometry in areas)
        if metres <= NEAREST_AREA_M:
            p["area"] = nearest
        else:
            p["area"] = WHOLE_ISLAND
            log(f"Manx place names: {p['name']} is {round(metres)} m from the nearest area")
    return {name: {"name_gv": name_gv, "kind": kind} for name, name_gv, kind, _ in areas}


def add_wikipedia(places):
    """Add the English and Manx Wikipedia page titles ("enwiki", "gvwiki") from each place's Wikidata item."""
    items = read_items(wikidata_cache_file, wikidata_ids(places))
    for p in places:
        for site in ("enwiki", "gvwiki"):
            if site in items.get(p["wikidata"], {}):
                p[site] = items[p["wikidata"]][site]


def wikidata_ids(places):
    return sorted({p["wikidata"] for p in places if p["wikidata"]})


def update_dataset():
    """Fetch the places' details from Wikidata, for the dataset and the report."""
    places = read_points()
    items = fetch_wikidata(wikidata_ids(places))
    write_items(wikidata_cache_file, items)
    write_dataset(places, items)


def write_dataset(places, items):
    """The places with a Wikidata item as a CSV, with their names on Wikidata and in OpenStreetMap."""
    rows = []
    for p in places:
        qid = p["wikidata"]
        if not qid:
            continue
        item = items.get(qid, {})
        rows.append({
            "name_en": item.get("label", ""),
            "name_gv": item.get("label_gv", ""),
            "wikidata_id": qid,
            "wikidata_url": item_url(qid),
            "wikipedia_en_url": page_url("en", item.get("enwiki")),
            "wikipedia_gv_url": page_url("gv", item.get("gvwiki")),
            "osm_tag": f"{p['key']}={p['place']}",
            "osm_url": f"https://www.openstreetmap.org/{p['type']}/{p['id']}",
            "osm_name": p["name"],
            "osm_name_gv": p["name_gv"],
            "lat": p["lat"],
            "lon": p["lon"],
        })
    rows.sort(key=lambda r: (r["osm_name"].lower(), qid_sort_key(r["wikidata_id"])))
    write_csv(csv_file, COLUMNS, rows)
    log(f"Wrote {len(rows)} places to {csv_file}")


def fetch_wikidata(qids):
    """English and Manx names and Wikipedia page titles for each Wikidata item."""
    log(f"Fetching {len(qids)} items from Wikidata")
    entities = get_entities(qids, props="labels|sitelinks", languages="en|gv|mul")

    items = {}
    for qid, entity in entities.items():
        sitelinks = {site: link["title"] for site, link in entity.get("sitelinks", {}).items()
                     if site in ("enwiki", "gvwiki")}
        names = {"label": label(entity), "label_gv": label(entity, "gv")}
        item = {**{key: name for key, name in names.items() if name}, **sitelinks}
        if item:
            items[qid] = item
    return items


def link_street_pages(points):
    """Add the slug and name of each place's Manx street names page ("streets", "streets_name")."""
    pages = {p["node"]: p for p in settlements.read_places()}
    for point in points:
        page = pages.get(f"node/{point['id']}")
        if page:
            point["streets"] = page["slug"]
            point["streets_name"] = page["name"]


def place_sort_key(p):
    # cities, towns and villages first, then the rest
    return (0 if p["group"] == "settlement" else 1, p["label"].lower(), p["id"])


def pct(part, whole):
    return round(100 * part / whole) if whole else 0


def area_slug(name):
    return "area-" + "-".join(name.lower().split())


def summarise(places, areas):
    by_area = defaultdict(lambda: {"total": 0, **{s: 0 for s in STATUSES}})
    by_group = {g: {"total": 0, **{s: 0 for s in STATUSES}} for g in GROUPS}
    by_place = defaultdict(lambda: {"total": 0, **{s: 0 for s in STATUSES}})
    by_status = defaultdict(int)
    for p in places:
        by_group[p["group"]]["total"] += 1
        by_group[p["group"]][p["status"]] += 1
        by_place[(p["key"], p["place"])]["total"] += 1
        by_place[(p["key"], p["place"])][p["status"]] += 1
        by_status[p["status"]] += 1
        by_area[p["area"]]["total"] += 1
        by_area[p["area"]][p["status"]] += 1

    return {
        "total": len(places),
        "manx": by_status["manx"],
        "manx_pct": pct(by_status["manx"], len(places)),
        "by_status": {s: by_status[s] for s in STATUSES},
        "by_group": by_group,
        # parishes, towns and villages in alphabetical order, then places for the whole island
        "by_area": sorted(
            ({"area": k, "slug": area_slug(k), **areas.get(k, {"name_gv": "", "kind": ""}), **v}
             for k, v in by_area.items()),
            key=lambda r: (r["area"] == WHOLE_ISLAND, r["area"])),
        # biggest types of place first, settlements in their usual order at the top
        # biggest types first, places before natural features
        "by_place": sorted(
            ({"key": k, "place": v, **counts} for (k, v), counts in by_place.items()),
            key=lambda r: (SETTLEMENTS.index(r["place"]) if r["key"] == "place" and r["place"] in SETTLEMENTS
                           else len(SETTLEMENTS), r["key"] == "natural", -r["total"], r["place"])),
    }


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

SOURCES = ("""<p class="muted">Source: the OpenStreetMap
      <a href="../../data/openstreetmap/outputs/named-places/">named places</a> (<code>place=*</code>
      with a <code>name</code>) and <a href="../../data/openstreetmap/outputs/named-natural/">named natural
      features</a> (<code>natural=*</code> with a <code>name</code>) datasets, points only: places and features
      mapped as areas or lines are left out. Labels show the Manx name
      (<code>name:gv</code>) where there is one, otherwise the default name (<code>name</code>).
      A possible Manx name is a place without <code>name:gv</code> whose name contains one of """
           + ", ".join(f"<code>{m}</code>" if m.strip() == m else f"<code>&quot;{m}&quot;</code>"
                       for m in MANX_ELEMENTS) + """. Some will be English names that
      happen to contain one, so check before copying a name to <code>name:gv</code>: there is a
      <a href="../mapping-suggestions/index.html#manx-name-possible">mapping suggestions task</a> to help. Wikipedia links (English
      and Manx) come from the <a href="https://www.wikidata.org/">Wikidata</a> item in the place's
      <code>wikidata</code> tag.</p>""")


def stats_text(s):
    settlements = s["by_group"]["settlement"]
    natural = sum(r["total"] for r in s["by_place"] if r["key"] == "natural")
    return (f"{s['total']} places in OpenStreetMap ({natural} of them natural features), {s['manx']} of them ({s['manx_pct']}%) with a Manx name "
            f"and {s['by_status']['possible']} more with a possible Manx name. "
            f"Cities, towns and villages: {settlements['manx']} of {settlements['total']}.")


def improve_html(summary):
    """The panel linking to the mapping suggestions task for the possible Manx names"""
    count = summary["by_status"]["possible"]
    if not count:
        return ""
    return improve.panel("Help add Manx names", count, f"""
        <p>These places have a name that looks Manx, but no Manx name in OpenStreetMap. If you know the language or
          the place, you can say whether it is one and how it's spelt, with no account needed.</p>
        <p><a href="{improve.REPORT_URL}#{POSSIBLE_TASK}">Check the possible Manx names</a></p>""")


def map_html(summary, data, updated):
    data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    extra = """
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
        integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">"""
    return HEAD.format(title=page_title(SHORT_TITLE), extra=extra) + f"""
<body class="map-page">
  {map_header(TITLE,
               f'<p>{html.escape(stats_text(summary))} <a href="list.html">Table of places</a></p>')}
  <div class="layout">
    <aside>
      <div class="legend" id="legend"></div>{improve_html(summary)}
      <div class="tabs" id="groups">
        <button data-group="all" class="active">All</button>
        <button data-group="settlement">Towns &amp; villages</button>
        <button data-group="other">Other</button>
      </div>
      <input id="filter" type="search" placeholder="Filter by name or type of place">
      <ul id="places" class="items pn-items"></ul>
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


def wikipedia_url(lang, title):
    return f"https://{lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"


def osm_link(p, text):
    return f'<a href="https://www.openstreetmap.org/{p["type"]}/{p["id"]}">{html.escape(text)}</a>'


def list_html(summary, places, updated):
    e = html.escape

    type_rows = "\n".join(
        f"""      <tr><td><code>{e(r['key'])}={e(r['place'] or '(blank)')}</code></td><td class="num">{r['total']}</td>
        <td class="num">{r['manx']}</td><td class="num">{r['possible']}</td><td class="num">{r['missing']}</td>
        <td class="num">{pct(r['manx'], r['total'])}%</td></tr>"""
        for r in summary["by_place"]
    )

    def area_title(r):
        return r["area"] + (f" / {r['name_gv']}" if r["name_gv"] else "")

    area_rows = "\n".join(
        f"""      <tr><td><a href="#{r['slug']}">{e(area_title(r))}</a></td><td>{e(r['kind'])}</td>
        <td class="num">{r['total']}</td><td class="num">{r['manx']}</td><td class="num">{r['possible']}</td>
        <td class="num">{r['missing']}</td><td class="num">{pct(r['manx'], r['total'])}%</td></tr>"""
        for r in summary["by_area"]
    )

    def place_rows(area):
        rows = []
        for p in places:
            if p["area"] != area:
                continue
            wikidata = (f'<a href="https://www.wikidata.org/wiki/{e(p["wikidata"])}">{e(p["wikidata"])}</a>'
                        if p["wikidata"] else "")
            streets = f'<a href="../manx-street-names/{p["streets"]}.html">streets</a>' if p.get("streets") else ""
            wikipedia = " · ".join(
                f'<a href="{wikipedia_url(lang, p[site])}">{e(p[site])}</a> <span class="muted">{lang}</span>'
                for site, lang in (("enwiki", "en"), ("gvwiki", "gv")) if p.get(site))
            rows.append(f"""      <tr class="{p['status']}">
        <td><span class="dot"></span>{osm_link(p, p['name_gv'] or '–')}</td><td>{e(p['name'])}</td>
        <td>{e(p['name_en'])}</td><td>{e(p['key'])}={e(p['place'])}</td><td>{wikidata}</td><td>{wikipedia}</td><td>{streets}</td>
      </tr>""")
        return "\n".join(rows)

    status_counts = " · ".join(
        f'<span class="{s}"><span class="dot"></span> {e(label)}: {summary["by_status"][s]}</span>'
        for s, label in STATUSES.items()
    )

    def place_table(r):
        kind = f' <span class="muted">{e(r["kind"])}</span>' if r["kind"] else ""
        return f"""<h2 id="{r['slug']}">{e(area_title(r))}{kind}</h2>
    <p>{r['total']} places, {r['manx']} with a Manx name, {r['possible']} with a possible Manx name and {r['missing']} without.</p>
    <table class="pn-table">
      <thead><tr><th>Manx name</th><th>Name</th><th>English name</th><th>Type</th><th>Wikidata</th><th>Wikipedia</th><th>Street names</th></tr></thead>
      <tbody>
{place_rows(r['area'])}
      </tbody>
    </table>"""

    return HEAD.format(title=page_title(f"{SHORT_TITLE}: table"), extra="") + f"""
<body>
  {site_header()}
  <main class="page wide">
    {breadcrumbs(SHORT_TITLE)}
    <h1>{TITLE}</h1>
    <p>{e(stats_text(summary))}</p>
    <p class="pn-statuses">{status_counts}</p>
    {SOURCES}

    <h2>By type of place</h2>
    <table class="pn-table">
      <thead><tr><th>Tag</th><th class="num">Places</th><th class="num">Manx name</th>
        <th class="num">Possible Manx name</th><th class="num">No Manx name</th><th class="num">With Manx name</th></tr></thead>
      <tbody>
{type_rows}
      </tbody>
    </table>

    <h2>By parish, town and village</h2>
    <p>Places are grouped by local authority area: the parishes, with the towns and the villages that have their
      own commissioners as separate areas. Places just offshore are counted in the nearest area.</p>
    <table class="pn-table">
      <thead><tr><th>Area</th><th>Kind</th><th class="num">Places</th><th class="num">Manx name</th>
        <th class="num">Possible Manx name</th><th class="num">No Manx name</th><th class="num">With Manx name</th></tr></thead>
      <tbody>
{area_rows}
      </tbody>
    </table>

    {"".join(place_table(r) for r in summary["by_area"])}
  </main>
  {page_footer(updated)}
</body>
</html>
"""
