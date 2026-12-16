import os
import json
import html
import requests
from collections import defaultdict
from urllib.parse import quote
from src.helpers import log
from src.reports.updated import osm_updated, updated_html
from src.reports import manx_street_names
from src.reports.registered_buildings import get_entities

"""
Manx place names report

Every named place=* point in OpenStreetMap (towns, villages, hamlets, localities, farms ...), labelled
with its Manx name (name:gv), or its default name where it has no Manx name, and coloured by whether it
has a Manx name. Places without name:gv whose name contains a common Manx element (bal, cronk, beg ...)
are flagged as possibly already having a Manx name. Places mapped as areas are left out: the main places
also have a point.

Writes:
  index.html  map of the places, which can be filtered to cities, towns and villages or to the other places
  list.html   counts by type of place and a table of every place
"""

# No separate short title: the same is used on the home page cards, headings and <title>
TITLE = "Manx place names"
SHORT_TITLE = TITLE

places_file = "data/openstreetmap/outputs/named-places/named-places.geojson"
# Wikipedia page titles for the places' wikidata items, kept so the report can be rebuilt offline
wikidata_cache_file = "data/wikidata/manx-place-names.json"

PRECISION = 6

# place=* values counted as settlements; every other value is one of the smaller places
SETTLEMENTS = ["city", "town", "village"]

GROUPS = {
    "settlement": "Cities, towns and villages",
    "other": "Other places (hamlets, localities, farms ...)",
}

STATUSES = {
    "manx": "Manx name (name:gv)",
    "possible": "Possible Manx name",
    "missing": "No Manx name",
}

# Parts of Manx place names: a place without name:gv whose name contains one of these (ignoring case) may
# already be a Manx name, which could be copied to name:gv
MANX_ELEMENTS = ["beg", "veg", "mooar", "moar", "ard", "bal", "-e-", "-y-", "ker", "knock", "dhoo", "gob", "cronk"]


def manx_elements(name):
    """The Manx elements found in a name."""
    lower = name.lower()
    return [m for m in MANX_ELEMENTS if m in lower]


def manx_place_names(output_dir):
    os.makedirs(output_dir, exist_ok=True)

    places = read_places()
    summary = summarise(places)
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


def read_places():
    with open(places_file) as fp:
        features = json.load(fp)["features"]

    places = []
    for f in features:
        p = f["properties"]
        # points only: places mapped as areas (ways) are left out
        if p.get("osm_type") != "node":
            continue
        name = (p.get("name") or "").strip()
        name_en = (p.get("name:en") or "").strip()
        name_gv = (p.get("name:gv") or "").strip()
        kind = p.get("place") or ""
        elements = [] if name_gv else manx_elements(name)
        places.append({
            "id": int(p["osm_id"]),
            "type": p.get("osm_type") or "node",
            "lat": round(float(p["lat"]), PRECISION),
            "lon": round(float(p["lon"]), PRECISION),
            "place": kind,
            "group": "settlement" if kind in SETTLEMENTS else "other",
            "name": name,
            "name_en": name_en if name_en != name else "",
            "name_gv": name_gv,
            # the map label: the Manx name, falling back to the default or English name
            "label": name_gv or name,
            "status": "manx" if name_gv else ("possible" if elements else "missing"),
            "elements": elements,
            "wikidata": p.get("wikidata") or "",
        })

    link_street_pages(places)
    add_wikipedia(places)
    return sorted(places, key=place_sort_key)


def add_wikipedia(places):
    """Add the English and Manx Wikipedia page titles ("enwiki", "gvwiki") from each place's Wikidata item."""
    qids = sorted({p["wikidata"] for p in places if p["wikidata"]})
    pages = load_wikipedia(qids)
    for p in places:
        for site, title in pages.get(p["wikidata"], {}).items():
            p[site] = title


def load_wikipedia(qids):
    """Wikipedia page titles for each Wikidata item, fetched from the API, or from the cache if that fails."""
    try:
        log(f"Fetching {len(qids)} items from Wikidata")
        entities = get_entities(qids, props="sitelinks")
    except requests.RequestException as e:
        log(f"Could not fetch Wikidata ({e}), using cached copy")
        if os.path.exists(wikidata_cache_file):
            with open(wikidata_cache_file) as fp:
                return json.load(fp)
        return {}

    pages = {}
    for qid, entity in entities.items():
        sitelinks = {site: link["title"] for site, link in entity.get("sitelinks", {}).items()
                     if site in ("enwiki", "gvwiki")}
        if sitelinks:
            pages[qid] = sitelinks
    os.makedirs(os.path.dirname(wikidata_cache_file), exist_ok=True)
    with open(wikidata_cache_file, "w") as fp:
        json.dump(pages, fp, ensure_ascii=False, indent=1, sort_keys=True)
        fp.write("\n")
    return pages


def same_name(a, b):
    """Names match ignoring case and Saint/St (OSM has Port Saint Mary, the street names report Port St Mary)."""
    def norm(n):
        return " ".join("st" if w in ("saint", "st.") else w for w in n.lower().split())
    return norm(a) == norm(b)


def link_street_pages(places):
    """Add the slug and name of each place's Manx street names page ("streets", "streets_name"): the place point the street names
    report names, otherwise the city, town or village point with the same name."""
    for page in manx_street_names.PLACES:
        node = page.get("node", "")
        match = next((p for p in places if f"node/{p['id']}" == node), None) or next(
            (p for p in places if p["group"] == "settlement" and same_name(p["name"], page["name"])), None)
        if match:
            match["streets"] = page["slug"]
            match["streets_name"] = page["name"]
        else:
            log(f"Manx place names: no place point for the street names page {page['slug']}")


def place_sort_key(p):
    # cities, towns and villages first, then the rest
    return (0 if p["group"] == "settlement" else 1, p["label"].lower(), p["id"])


def pct(part, whole):
    return round(100 * part / whole) if whole else 0


def summarise(places):
    by_group = {g: {"total": 0, **{s: 0 for s in STATUSES}} for g in GROUPS}
    by_place = defaultdict(lambda: {"total": 0, **{s: 0 for s in STATUSES}})
    by_status = defaultdict(int)
    for p in places:
        by_group[p["group"]]["total"] += 1
        by_group[p["group"]][p["status"]] += 1
        by_place[p["place"]]["total"] += 1
        by_place[p["place"]][p["status"]] += 1
        by_status[p["status"]] += 1

    return {
        "total": len(places),
        "manx": by_status["manx"],
        "manx_pct": pct(by_status["manx"], len(places)),
        "by_status": {s: by_status[s] for s in STATUSES},
        "by_group": by_group,
        # biggest types of place first, settlements in their usual order at the top
        "by_place": sorted(
            ({"place": k, **v} for k, v in by_place.items()),
            key=lambda r: (SETTLEMENTS.index(r["place"]) if r["place"] in SETTLEMENTS else len(SETTLEMENTS),
                           -r["total"], r["place"])),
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
      <a href="../../data/openstreetmap/outputs/named-places/">named places dataset</a> (<code>place=*</code>
      with a <code>name</code>), points only: places mapped as areas are left out. Labels show the Manx name
      (<code>name:gv</code>) where there is one, otherwise the default name (<code>name</code>).
      A possible Manx name is a place without <code>name:gv</code> whose name contains one of """
           + ", ".join(f"<code>{m}</code>" for m in MANX_ELEMENTS) + """. Some will be English names that
      happen to contain one, so check before copying a name to <code>name:gv</code>. Wikipedia links (English
      and Manx) come from the <a href="https://www.wikidata.org/">Wikidata</a> item in the place's
      <code>wikidata</code> tag.</p>""")


def stats_text(s):
    settlements = s["by_group"]["settlement"]
    return (f"{s['total']} places in OpenStreetMap, {s['manx']} of them ({s['manx_pct']}%) with a Manx name "
            f"and {s['by_status']['possible']} more with a possible Manx name. "
            f"Cities, towns and villages: {settlements['manx']} of {settlements['total']}.")


def map_html(summary, data, updated):
    data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    extra = """
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
        integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">"""
    return HEAD.format(title=TITLE, extra=extra) + f"""
<body class="map-page">
  <header>
    <p class="crumbs"><a href="../index.html">Reports</a></p>
    <h1>{TITLE}</h1>
    {updated_html(updated)}
    <p>{html.escape(stats_text(summary))} <a href="list.html">Table of places</a></p>
  </header>
  <div class="layout">
    <aside>
      <div class="legend" id="legend"></div>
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
        f"""      <tr><td><code>{e(r['place'] or '(blank)')}</code></td><td class="num">{r['total']}</td>
        <td class="num">{r['manx']}</td><td class="num">{r['possible']}</td><td class="num">{r['missing']}</td>
        <td class="num">{pct(r['manx'], r['total'])}%</td></tr>"""
        for r in summary["by_place"]
    )

    def place_rows(group):
        rows = []
        for p in places:
            if p["group"] != group:
                continue
            wikidata = (f'<a href="https://www.wikidata.org/wiki/{e(p["wikidata"])}">{e(p["wikidata"])}</a>'
                        if p["wikidata"] else "")
            streets = f'<a href="../manx-street-names/{p["streets"]}.html">streets</a>' if p.get("streets") else ""
            wikipedia = " · ".join(
                f'<a href="{wikipedia_url(lang, p[site])}">{e(p[site])}</a> <span class="muted">{lang}</span>'
                for site, lang in (("enwiki", "en"), ("gvwiki", "gv")) if p.get(site))
            rows.append(f"""      <tr class="{p['status']}">
        <td><span class="dot"></span>{osm_link(p, p['name_gv'] or '–')}</td><td>{e(p['name'])}</td>
        <td>{e(p['name_en'])}</td><td>{e(p['place'])}</td><td>{wikidata}</td><td>{wikipedia}</td><td>{streets}</td>
      </tr>""")
        return "\n".join(rows)

    status_counts = " · ".join(
        f'<span class="{s}"><span class="dot"></span> {e(label)}: {summary["by_status"][s]}</span>'
        for s, label in STATUSES.items()
    )

    def place_table(group):
        g = summary["by_group"][group]
        return f"""<h2>{e(GROUPS[group])}</h2>
    <p>{g['total']} places, {g['manx']} with a Manx name, {g['possible']} with a possible Manx name and {g['missing']} without.</p>
    <table class="pn-table">
      <thead><tr><th>Manx name</th><th>Name</th><th>English name</th><th>Type</th><th>Wikidata</th><th>Wikipedia</th><th>Street names</th></tr></thead>
      <tbody>
{place_rows(group)}
      </tbody>
    </table>"""

    return HEAD.format(title=f"{TITLE}: table", extra="") + f"""
<body>
  <main class="page wide">
    <p class="crumbs"><a href="../index.html">Reports</a> / <a href="index.html">{SHORT_TITLE}</a></p>
    <h1>{TITLE}</h1>
    {updated_html(updated)}
    <p>{e(stats_text(summary))}</p>
    <p class="pn-statuses">{status_counts}</p>
    {SOURCES}

    <h2>By type of place</h2>
    <table class="pn-table">
      <thead><tr><th><code>place</code></th><th class="num">Places</th><th class="num">Manx name</th>
        <th class="num">Possible Manx name</th><th class="num">No Manx name</th><th class="num">With Manx name</th></tr></thead>
      <tbody>
{type_rows}
      </tbody>
    </table>

    {place_table('settlement')}

    {place_table('other')}
  </main>
</body>
</html>
"""
