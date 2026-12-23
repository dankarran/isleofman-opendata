import os
import csv
import json
import html
import time
import requests
from collections import defaultdict
from shapely.geometry import shape
from src.helpers import log
from src.reports.updated import generated, updated_html
from src.reports.page import breadcrumbs, map_header

"""
Registered buildings report

Combines the gov.im Protected Buildings Register and list of de-registered buildings (with details
extracted earlier from the registration PDFs, for the buildings that have them) with the registered buildings mapped in OpenStreetMap, and adds what Wikidata knows about
each building through the OSM wikidata=* tag.

Writes:
  index.html  map of the buildings mapped in OSM, with a list of every building
  list.html   table of every building, including those not yet mapped
"""


# TITLE: page headings and <title>, for findability; SHORT_TITLE: home page cards, the reports index and breadcrumbs
TITLE = "Isle of Man Registered Buildings"
SHORT_TITLE = "Registered buildings"

register_file = "data/gov.im/registered-buildings/outputs/register.csv"
# only used for the details extracted from the registration PDFs, which aren't in the register itself
details_file = "data/gov.im/registered-buildings/outputs/index.csv"
osm_file = "data/openstreetmap/outputs/registered-buildings/registered-buildings.geojson"
# Wikidata answers are kept here so the report can be rebuilt offline
wikidata_cache_file = "data/wikidata/registered-buildings.json"

WIKIDATA_API = "https://www.wikidata.org/w/api.php"
USER_AGENT = "Isle of Man Open Data"

# Wikidata properties shown for each building. Values that are items get their labels looked up.
WD_PROPS = {
    "P31": "instance of",
    "P571": "inception",
    "P84": "architect",
    "P149": "architectural style",
    "P1435": "heritage designation",
    "P576": "demolished",
}
NOT_IN_REGISTER = "Not in register"
# the status filter's options, by the value kept in the page's address; the pages open on the first
STATUSES = {
    "registered": "Registered",
    "deregistered": "De-registered",
    "unlisted": NOT_IN_REGISTER,
}

WD_IMAGE = "P18"
WD_COMMONS_CATEGORY = "P373"


def registered_buildings(output_dir):
    os.makedirs(output_dir, exist_ok=True)

    register = read_csv(register_file)
    details = read_csv(details_file)
    osm = read_osm()
    qids = sorted({q for features in osm.values() for f in features for q in f["wikidata"]})
    wikidata = load_wikidata(qids)

    buildings = merge(register, details, osm, wikidata)
    summary = summarise(buildings)
    log(f"Registered buildings: {summary['registered']} registered, {summary['mapped']} mapped in OSM, "
        f"{summary['wikidata']} with Wikidata, {summary['osm_only']} in OSM but not the register")

    # register, OpenStreetMap and Wikidata together, so dated when generated
    updated = generated()
    data = {"summary": summary, "buildings": buildings}
    with open(os.path.join(output_dir, "index.html"), "w") as fp:
        fp.write(map_html(summary, data, updated))
    with open(os.path.join(output_dir, "list.html"), "w") as fp:
        fp.write(list_html(summary, buildings, updated))
    return updated


"""
Sources
"""


def read_csv(path):
    """Rows of a gov.im registered buildings file, by RB number."""
    with open(path, newline="") as fp:
        return {row["RB_Number"]: row for row in csv.DictReader(fp)}


def read_osm():
    """OSM features tagged ref:registered_building, by RB number (one feature can carry several)."""
    with open(osm_file) as fp:
        features = json.load(fp)["features"]

    by_ref = defaultdict(list)
    for f in features:
        p = f["properties"]
        geometry = shape(f["geometry"])
        # building outlines come through as closed lines
        if geometry.geom_type == "LineString" and geometry.is_closed:
            outline = [[round(y, 6), round(x, 6)] for x, y in geometry.coords]
        else:
            outline = None
        centre = geometry.centroid
        item = {
            "type": p["osm_type"],
            "id": int(p["osm_id"]),
            "name": p.get("name") or "",
            "name_gv": p.get("name:gv") or "",
            "lat": round(centre.y, 6),
            "lon": round(centre.x, 6),
            "outline": outline,
            "wikidata": split_values(p.get("wikidata")),
        }
        for ref in split_values(p.get("ref:registered_building")):
            by_ref[ref].append(item)
    return by_ref


def split_values(value):
    if not value:
        return []
    return [v.strip() for v in str(value).split(";") if v.strip()]


"""
Wikidata
"""


def load_wikidata(qids):
    """Details for each Wikidata item, fetched from the API, or from the cache if that fails."""
    cache = {}
    if os.path.exists(wikidata_cache_file):
        with open(wikidata_cache_file) as fp:
            cache = json.load(fp)

    try:
        items = fetch_wikidata(qids)
    except requests.RequestException as e:
        log(f"Could not fetch Wikidata ({e}), using cached copy")
        return cache

    os.makedirs(os.path.dirname(wikidata_cache_file), exist_ok=True)
    with open(wikidata_cache_file, "w") as fp:
        json.dump(items, fp, ensure_ascii=False, indent=1, sort_keys=True)
    return items


def fetch_wikidata(qids):
    log(f"Fetching {len(qids)} items from Wikidata")
    entities = get_entities(qids, props="labels|descriptions|claims|sitelinks")

    # labels for the items the claims point to (architects, styles, ...)
    linked = set()
    for entity in entities.values():
        for prop in WD_PROPS:
            for value in claim_values(entity, prop):
                if isinstance(value, dict) and value.get("id"):
                    linked.add(value["id"])
    labels = {qid: label(e) for qid, e in get_entities(sorted(linked), props="labels").items()}

    items = {}
    for qid, entity in entities.items():
        if "missing" in entity:
            continue
        item = {"label": label(entity), "description": text(entity.get("descriptions"))}

        for prop, name in WD_PROPS.items():
            values = []
            for value in claim_values(entity, prop):
                if isinstance(value, dict) and value.get("id"):
                    values.append(labels.get(value["id"]) or value["id"])
                elif isinstance(value, dict) and value.get("time"):
                    values.append(format_time(value))
            if values:
                item[name] = list(dict.fromkeys(values))

        images = claim_values(entity, WD_IMAGE)
        if images:
            item["image"] = images[0]
        categories = claim_values(entity, WD_COMMONS_CATEGORY)
        if categories:
            item["commons"] = categories[0]
        sitelinks = entity.get("sitelinks", {})
        if "enwiki" in sitelinks:
            item["enwiki"] = sitelinks["enwiki"]["title"]
        if "gvwiki" in sitelinks:
            item["gvwiki"] = sitelinks["gvwiki"]["title"]
        items[qid] = item
    return items


# Pause between Wikidata requests, and how often to retry one that is rate limited
WD_REQUEST_DELAY_S = 2
WD_RETRIES = 4
WD_RETRY_DELAY_S = 10
WD_MAX_RETRY_DELAY_S = 120


def get_entities(ids, props):
    entities = {}
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    # the API takes at most 50 ids a request
    for i in range(0, len(ids), 50):
        if i:
            time.sleep(WD_REQUEST_DELAY_S)
        r = get_with_retry(session, {
            "action": "wbgetentities",
            "ids": "|".join(ids[i:i + 50]),
            "props": props,
            "languages": "en",
            "sitefilter": "enwiki|gvwiki",
            "format": "json",
        })
        entities.update(r.json().get("entities", {}))
    return entities


def get_with_retry(session, params):
    """GET from the Wikidata API, waiting and retrying when rate limited (429) or the server is busy (5xx)."""
    for attempt in range(WD_RETRIES + 1):
        r = session.get(WIKIDATA_API, params=params, timeout=60)
        if (r.status_code != 429 and r.status_code < 500) or attempt == WD_RETRIES:
            r.raise_for_status()
            return r
        wait = retry_after(r) or WD_RETRY_DELAY_S * 2 ** attempt
        wait = min(wait, WD_MAX_RETRY_DELAY_S)
        log(f"Wikidata returned {r.status_code}, retrying in {wait}s")
        time.sleep(wait)


def retry_after(response):
    """Seconds to wait from a Retry-After header, if it gives a number."""
    try:
        return int(response.headers.get("Retry-After", ""))
    except ValueError:
        return None


def claim_values(entity, prop):
    values = []
    claims = entity.get("claims", {}).get(prop, [])
    # use the preferred value(s) if there are any, otherwise all normal ones
    preferred = [c for c in claims if c.get("rank") == "preferred"]
    for claim in preferred or [c for c in claims if c.get("rank") != "deprecated"]:
        snak = claim.get("mainsnak", {})
        if snak.get("snaktype") == "value":
            values.append(snak["datavalue"]["value"])
    return values


def label(entity):
    return text(entity.get("labels"))


def text(values):
    return (values or {}).get("en", {}).get("value", "")


def format_time(value):
    """A Wikidata time as text, to the precision it is known to."""
    t = value["time"]  # e.g. +1832-00-00T00:00:00Z
    year = int(t[1:t.index("-", 1)])
    precision = value.get("precision", 9)
    if precision >= 11:
        return t[1:11].lstrip("0")
    if precision == 10:
        return t[1:8].lstrip("0")
    if precision == 9:
        return str(year)
    if precision == 8:
        return f"{year // 10 * 10}s"
    if precision == 7:
        century = (year - 1) // 100 + 1
        return f"{century}{ordinal(century)} century"
    return str(year)


def ordinal(n):
    if 10 <= n % 100 <= 20:
        return "th"
    return {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


"""
Merging
"""


def merge(register, details, osm, wikidata):
    buildings = []
    for ref in sorted(set(register) | set(osm), key=rb_sort_key):
        row = register.get(ref)
        features = osm.get(ref, [])
        qids = list(dict.fromkeys(q for f in features for q in f["wikidata"]))

        building = {
            "rb": ref,
            "in_register": row is not None,
            "osm": features,
            "wikidata": [dict(wikidata.get(q, {}), qid=q) for q in qids],
        }
        if row:
            extracted = details.get(ref, {})
            building.update({
                "name": row["Property"],
                "parish": row["District"],
                "status": row["Status"],
                "registered": row["Date_Registered"],
                "deregistered": extracted.get("deregistration_date_text") or "",
                "features": extracted.get("Features") or "",
                "pdf": first_link(row["Document_URL"]),
                "architects": json_list(extracted.get("architect_names")),
                "builders": json_list(extracted.get("builder_names")),
                "reasons": json_list(extracted.get("reasons_for_registration")),
                "built": built_text(extracted),
                "md": extracted.get("md_path") or "",
            })
        else:
            building.update({
                "name": next((f["name"] for f in features if f["name"]), ""),
                "parish": "",
                "status": NOT_IN_REGISTER,
            })

        if features:
            building["lat"] = round(sum(f["lat"] for f in features) / len(features), 6)
            building["lon"] = round(sum(f["lon"] for f in features) / len(features), 6)
        building["category"] = category(building)
        buildings.append(building)
    return buildings


def rb_sort_key(ref):
    # plain numbers in order, then the others (e.g. 241/REGBLD1)
    return (0, int(ref), "") if ref.isdigit() else (1, 0, ref)


def first_link(links):
    return split_values(links.replace(" ", ";"))[0] if links else ""


def json_list(value):
    if not value:
        return []
    try:
        values = json.loads(value)
    except ValueError:
        return [value]
    return [str(v) for v in values if v] if isinstance(values, list) else [str(values)]


def built_text(row):
    start = row.get("construction_start_date_text") or ""
    end = row.get("construction_end_date_text") or ""
    if start and end and start != end:
        return f"{start} - {end}"
    return start or end


def category(building):
    """Status shown on the map and list."""
    if not building["in_register"]:
        return "osm-only"
    if building["status"] != "Registered":
        return "deregistered"
    if not building["osm"]:
        return "unmapped"
    if building["wikidata"]:
        return "wikidata"
    return "mapped"


def summarise(buildings):
    registered = [b for b in buildings if b["in_register"] and b["status"] == "Registered"]
    by_parish = defaultdict(lambda: {"registered": 0, "mapped": 0, "wikidata": 0})
    for b in registered:
        p = by_parish[b["parish"] or "Unknown"]
        p["registered"] += 1
        p["mapped"] += bool(b["osm"])
        p["wikidata"] += bool(b["wikidata"])

    return {
        "registered": len(registered),
        "deregistered": sum(b["category"] == "deregistered" for b in buildings),
        "mapped": sum(bool(b["osm"]) for b in registered),
        "wikidata": sum(bool(b["wikidata"]) for b in registered),
        "osm_only": sum(b["category"] == "osm-only" for b in buildings),
        "parishes": [dict(v, parish=k) for k, v in sorted(by_parish.items())],
    }


"""
Pages
"""

CATEGORIES = {
    "wikidata": "Mapped in OSM, with Wikidata",
    "mapped": "Mapped in OSM, no Wikidata",
    "unmapped": "Not yet mapped in OSM",
    "deregistered": "De-registered",
    "osm-only": "In OSM, not in the register",
}

HEAD = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>{extra}
  <link rel="stylesheet" href="../assets/style.css">
</head>"""

SOURCES = """<p class="muted">Sources: the gov.im
      <a href="https://pabc.gov.im/rbc/registered-buildings-and-conservation/protected-buildings-register/">Protected Buildings Register</a>
      and list of <a href="https://pabc.gov.im/rbc/registered-buildings-and-conservation/de-registered/">de-registered buildings</a>
      (<a href="../../data/gov.im/registered-buildings/">registered buildings dataset</a>; details such as architects and
      dates are extracted from the registration PDFs by OCR and AI, so may be wrong),
      the OpenStreetMap <a href="../../data/openstreetmap/outputs/registered-buildings/">registered buildings</a> dataset
      (<code>ref:registered_building</code>) and <a href="https://www.wikidata.org/">Wikidata</a>, through the OSM
      <code>wikidata</code> tag.</p>"""


def stats_text(summary):
    return (f"{summary['registered']} registered buildings: {summary['mapped']} mapped in OpenStreetMap, "
            f"{summary['wikidata']} linked to Wikidata.")


def status_key(building):
    return next(key for key, status in STATUSES.items() if status == building["status"])


def status_select(buildings):
    """The status filter, with the statuses that any building has. Without its script, a page shows every status."""
    present = {b["status"] for b in buildings}
    options = "".join(f'<option value="{key}">{html.escape(status)}</option>'
                      for key, status in STATUSES.items() if status in present)
    return f'<select id="status" aria-label="Status">{options}<option value="all">Any status</option></select>'


def map_html(summary, data, updated):
    data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    extra = """
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
        integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">"""
    return HEAD.format(title=TITLE, extra=extra) + f"""
<body class="map-page">
  {map_header('<a href="../../index.html">Isle of Man open data</a>', TITLE, updated,
               f'<p>{html.escape(stats_text(summary))} <a href="list.html">Table of all buildings and parishes</a></p>')}
  <div class="layout">
    <aside class="cr-aside">
      <div class="legend" id="legend"></div>
      <div class="cr-controls">
        {status_select(data["buildings"])}
        <input type="search" id="filter" placeholder="Filter buildings, parishes, architects">
      </div>
      <p class="muted cr-count" id="count"></p>
      <ul id="buildings" class="items"></ul>
    </aside>
    <div id="map"></div>
  </div>
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
          integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" crossorigin=""></script>
  <a id="data-base" href="../../data/" hidden></a>
  <script>const DATA = {data_json};</script>
  <script src="map.js"></script>
</body>
</html>
"""


def list_html(summary, buildings, updated):
    e = html.escape
    parish_rows = "\n".join(
        f"""      <tr><td>{e(p['parish'])}</td><td class="num">{p['registered']}</td>
        <td class="num">{p['mapped']}</td><td class="num">{p['wikidata']}</td></tr>"""
        for p in summary["parishes"]
    )

    rows = []
    for b in buildings:
        osm = " ".join(
            f'<a href="https://www.openstreetmap.org/{f["type"]}/{f["id"]}">{f["type"][0]}{f["id"]}</a>'
            for f in b["osm"]
        )
        wd = " ".join(f'<a href="https://www.wikidata.org/wiki/{w["qid"]}">{w["qid"]}</a>' for w in b["wikidata"])
        name = e(b["name"])
        if b.get("pdf"):
            name = f'<a href="{e(b["pdf"])}">{name}</a>'
        built = b.get("built") or "; ".join(v for w in b["wikidata"] for v in w.get("inception", []))
        architects = b.get("architects") or [v for w in b["wikidata"] for v in w.get("architect", [])]
        rows.append(f"""      <tr class="{b['category']}" data-status="{status_key(b)}">
        <td>{e(b['rb'])}</td><td>{name}</td><td>{e(b['parish'])}</td><td>{e(b.get('registered', ''))}</td>
        <td><span class="dot"></span>{e(CATEGORIES[b['category']])}</td>
        <td>{e(built)}</td><td>{e(', '.join(dict.fromkeys(architects)))}</td><td>{osm}</td><td>{wd}</td>
      </tr>""")

    osm_only = (f" {summary['osm_only']} RB numbers used in OpenStreetMap are not in the register."
                if summary["osm_only"] else "")

    return HEAD.format(title=f"{TITLE}: table", extra="") + f"""
<body>
  <main class="page wide">
    {breadcrumbs(SHORT_TITLE)}
    <h1>{TITLE}</h1>
    {updated_html(updated)}
    <p>{e(stats_text(summary))} {summary['deregistered']} others have been de-registered.{osm_only}</p>
    {SOURCES}

    <h2>By parish</h2>
    <table>
      <thead><tr><th>Parish</th><th class="num">Registered</th><th class="num">Mapped in OSM</th>
        <th class="num">With Wikidata</th></tr></thead>
      <tbody>
{parish_rows}
      </tbody>
    </table>

    <h2>All buildings</h2>
    <div class="cr-controls cr-table-controls">
      <input type="search" id="filter" placeholder="Filter buildings, parishes, architects">
      {status_select(buildings)}
      <span class="muted" id="count"></span>
    </div>
    <table class="rb-table" id="buildings">
      <thead><tr><th>RB</th><th>Building</th><th>Parish</th><th>Registered</th><th>Status</th>
        <th>Built</th><th>Architect</th><th>OSM</th><th>Wikidata</th></tr></thead>
      <tbody>
{chr(10).join(rows)}
      </tbody>
    </table>
  </main>
  <script src="../assets/hash.js"></script>
  <script src="list.js"></script>
</body>
</html>
"""
