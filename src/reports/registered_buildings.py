import os
import csv
import json
import html
import time
import requests
from collections import defaultdict
from shapely.geometry import shape
from src.helpers import log
from src.wikidata import commons_url, item_url, qid_sort_key, read_items, wikipedia_url, write_csv, write_items
from src.reports.updated import generated
from src.reports.page import breadcrumbs, map_header, page_footer, page_title, site_header

"""
Registered buildings report

Combines the gov.im Protected Buildings Register and list of de-registered buildings (with details
extracted earlier from the registration PDFs, for the buildings that have them) with the registered buildings mapped in OpenStreetMap, and adds what Wikidata knows about
each building through the OSM wikidata=* tag.

Writes:
  index.html  map of the buildings mapped in OSM, with a list of every building
  list.html   table of every building, including those not yet mapped

update_dataset() makes the Wikidata registered buildings dataset (data/wikidata/outputs/registered-buildings/), of
the items the buildings mapped in OpenStreetMap link to, and fetches the details that the report uses. It's run by
update.py --wikidata.
"""


# TITLE: page headings, for findability; SHORT_TITLE: <title>, home page cards, the reports index and breadcrumbs
TITLE = "Isle of Man Registered Buildings"
SHORT_TITLE = "Registered buildings"

register_file = "data/gov.im/registered-buildings/outputs/register.csv"
# only used for the details extracted from the registration PDFs, which aren't in the register itself
details_file = "data/gov.im/registered-buildings/outputs/index.csv"
osm_file = "data/openstreetmap/outputs/registered-buildings/registered-buildings.geojson"
# details of the buildings' Wikidata items, fetched by update_dataset()
wikidata_cache_file = "data/wikidata/sources/registered-buildings.json"
csv_file = "data/wikidata/outputs/registered-buildings/registered-buildings.csv"

COLUMNS = ["registered_building", "name_en", "name_gv", "description", "wikidata_id", "wikidata_url",
           "wikipedia_en_url", "wikipedia_gv_url", "instance_of", "inception", "architect", "architectural_style",
           "heritage_designation", "demolished", "image_url", "commons_category_url", "osm_urls", "osm_name",
           "osm_name_gv", "lat", "lon"]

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
    wikidata = read_items(wikidata_cache_file, wikidata_ids(osm))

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


def fetch_wikidata(qids):
    log(f"Fetching {len(qids)} items from Wikidata")
    entities = get_entities(qids, props="labels|descriptions|claims|sitelinks", languages="en|gv|mul")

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
        if label(entity, "gv"):
            item["label_gv"] = label(entity, "gv")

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


def get_entities(ids, props, languages="en|mul"):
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
            "languages": languages,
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


def label(entity, language="en"):
    name = text(entity.get("labels"), language)
    # "mul" is Wikidata's label for all languages, used where the English one would be the same. Not used for
    # Manx, as it would hide a missing name.
    return name or text(entity.get("labels"), "mul") if language == "en" else name


def text(values, language="en"):
    return (values or {}).get(language, {}).get("value", "")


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
Dataset
"""


def wikidata_ids(osm):
    return sorted({q for features in osm.values() for f in features for q in f["wikidata"]})


def update_dataset():
    """Fetch the buildings' details from Wikidata, for the dataset and the report."""
    osm = read_osm()
    wikidata = fetch_wikidata(wikidata_ids(osm))
    write_items(wikidata_cache_file, wikidata)
    write_dataset(osm, wikidata)


def write_dataset(osm, wikidata):
    """The Wikidata items as a CSV: one line for each, with the building's number and its features in OSM."""
    linked = defaultdict(lambda: {"refs": [], "features": {}})
    for ref in sorted(osm, key=rb_sort_key):
        for f in osm[ref]:
            for qid in f["wikidata"]:
                if ref not in linked[qid]["refs"]:
                    linked[qid]["refs"].append(ref)
                linked[qid]["features"][(f["type"], f["id"])] = f

    rows = []
    for qid, link in linked.items():
        item = wikidata.get(qid, {})
        features = [link["features"][key] for key in sorted(link["features"])]

        def values(name):
            return ";".join(item.get(name, []))

        rows.append({
            "registered_building": ";".join(link["refs"]),
            "name_en": item.get("label", ""),
            "name_gv": item.get("label_gv", ""),
            "description": item.get("description", ""),
            "wikidata_id": qid,
            "wikidata_url": item_url(qid),
            "wikipedia_en_url": wikipedia_url("en", item.get("enwiki")),
            "wikipedia_gv_url": wikipedia_url("gv", item.get("gvwiki")),
            "instance_of": values("instance of"),
            "inception": values("inception"),
            "architect": values("architect"),
            "architectural_style": values("architectural style"),
            "heritage_designation": values("heritage designation"),
            "demolished": values("demolished"),
            "image_url": commons_url(f"File:{item['image']}") if item.get("image") else "",
            "commons_category_url": commons_url(f"Category:{item['commons']}") if item.get("commons") else "",
            "osm_urls": ";".join(f"https://www.openstreetmap.org/{f['type']}/{f['id']}" for f in features),
            "osm_name": ";".join(dict.fromkeys(f["name"] for f in features if f["name"])),
            "osm_name_gv": ";".join(dict.fromkeys(f["name_gv"] for f in features if f["name_gv"])),
            "lat": round(sum(f["lat"] for f in features) / len(features), 6),
            "lon": round(sum(f["lon"] for f in features) / len(features), 6),
        })
    rows.sort(key=lambda r: (rb_sort_key(r["registered_building"]), qid_sort_key(r["wikidata_id"])))
    write_csv(csv_file, COLUMNS, rows)
    log(f"Wrote {len(rows)} Wikidata items to {csv_file}")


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
            # the Manx label is only for the dataset
            "wikidata": [{**{k: v for k, v in wikidata.get(q, {}).items() if k != "label_gv"}, "qid": q} for q in qids],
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
    return HEAD.format(title=page_title(SHORT_TITLE), extra=extra) + f"""
<body class="map-page">
  {map_header(TITLE,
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
  {page_footer(updated)}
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

    return HEAD.format(title=page_title(f"{SHORT_TITLE}: table"), extra="") + f"""
<body>
  {site_header()}
  <main class="page wide">
    {breadcrumbs(SHORT_TITLE)}
    <h1>{TITLE}</h1>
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
  {page_footer(updated)}
  <script src="../assets/hash.js"></script>
  <script src="list.js"></script>
</body>
</html>
"""
