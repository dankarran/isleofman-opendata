import os
import re
import json
import html
import math
from collections import defaultdict
from src.helpers import log
from src.reports.updated import osm_updated, updated_html
from src.reports.page import map_header

"""
Postboxes report

Isle of Man postboxes as mapped in OpenStreetMap. Isle of Man Post numbers its boxes in sequence
(ref=1, 2, 3 ... with the odd letter suffix such as 10A), so a number missing from the sequence
suggests a postbox that is not mapped yet, or is mapped without its ref. The report flags:

  - numbers missing from the sequence (gaps between 1 and the highest ref mapped)
  - postboxes without a ref (separating those tagged ref:signed=no, whose box shows no number)
  - refs used on more than one postbox
  - refs that are not a number with an optional letter suffix

Writes:
  index.html  map of the postboxes, coloured by status, with the issues listed alongside
  list.html   tables of the missing numbers and of every postbox
"""


# TITLE: page headings and <title>, for findability; SHORT_TITLE: home page cards, the reports index and breadcrumbs
TITLE = "Isle of Man Postboxes"
SHORT_TITLE = "Postboxes"

postboxes_file = "data/openstreetmap/outputs/postboxes/postboxes.geojson"

# A number with an optional letter suffix: 10, 10A, 58a, 41 S
REF_RE = re.compile(r"^(\d+)\s*([A-Za-z]?)$")

# Unreferenced postboxes this close to a missing number's neighbours are suggested as candidates
NEARBY_METRES = 1500
MAX_CANDIDATES = 4

PRECISION = 6

STATUSES = {
    "ok": "Numbered",
    "duplicate": "Number used more than once",
    "nonstandard": "Ref is not a number",
    "unsigned": "No ref (ref:signed=no)",
    "noref": "No ref",
}

# Tags shown for each postbox, in this order
DETAIL_TAGS = [
    ("ref:signed", "Ref signed"),
    ("post_box:type", "Type"),
    ("post_box:mounting", "Mounting"),
    ("royal_cypher", "Royal cypher"),
    ("collection_times", "Collections"),
    ("operator", "Operator"),
    ("check_date", "Checked"),
    ("mapillary", "Mapillary"),
]


def postboxes(output_dir):
    os.makedirs(output_dir, exist_ok=True)

    boxes = read_postboxes()
    gaps = find_gaps(boxes)
    summary = summarise(boxes, gaps)
    log(f"Postboxes: {summary['total']} postboxes, {summary['numbered']} numbered up to "
        f"{summary['highest']}, {summary['missing']} numbers missing, {summary['without_ref']} without a ref")

    updated = osm_updated()
    data = {"statuses": STATUSES, "summary": summary, "boxes": boxes, "gaps": gaps}
    with open(os.path.join(output_dir, "index.html"), "w") as fp:
        fp.write(map_html(summary, data, updated))
    with open(os.path.join(output_dir, "list.html"), "w") as fp:
        fp.write(list_html(summary, boxes, gaps, updated))
    return updated


"""
Source
"""


def read_postboxes():
    with open(postboxes_file) as fp:
        source = json.load(fp)["features"]

    boxes = []
    for f in source:
        p = f["properties"]
        ref = (p.get("ref") or "").strip()
        match = REF_RE.match(ref)
        boxes.append({
            "id": int(p["osm_id"]),
            "lat": round(float(p["lat"]), PRECISION),
            "lon": round(float(p["lon"]), PRECISION),
            "ref": ref,
            "number": int(match.group(1)) if match else None,
            "suffix": match.group(2).upper() if match else "",
            "label": p.get("ref_name") or p.get("name") or "",
            "tags": {k: p[k] for k, _ in DETAIL_TAGS if p.get(k)},
        })

    counts = defaultdict(int)
    for b in boxes:
        if b["number"] is not None:
            counts[(b["number"], b["suffix"])] += 1

    for b in boxes:
        if b["number"] is not None:
            b["status"] = "duplicate" if counts[(b["number"], b["suffix"])] > 1 else "ok"
        elif b["ref"]:
            b["status"] = "nonstandard"
        elif b["tags"].get("ref:signed") == "no":
            b["status"] = "unsigned"
        else:
            b["status"] = "noref"

    return sorted(boxes, key=box_sort_key)


def box_sort_key(b):
    # numbered boxes in order, then other refs, then those without a ref
    if b["number"] is not None:
        return (0, b["number"], b["suffix"], b["id"])
    return (1 if b["ref"] else 2, b["ref"].lower(), b["label"].lower(), b["id"])


"""
Missing numbers
"""


def distance(a, b):
    """Approximate distance between two boxes in metres (fine at this scale)."""
    kx = math.cos(math.radians((a["lat"] + b["lat"]) / 2))
    return math.hypot(a["lat"] - b["lat"], (a["lon"] - b["lon"]) * kx) * 111320


def find_gaps(boxes):
    """Runs of numbers missing between 1 and the highest ref, with the boxes either side of each run
    and unreferenced boxes near them that might be the missing ones."""
    by_number = defaultdict(list)
    for b in boxes:
        if b["number"] is not None:
            by_number[b["number"]].append(b)
    if not by_number:
        return []

    # A number counts as present only on a box without a suffix: 21B alone suggests a missing 21
    present = {b["number"] for b in boxes if b["number"] is not None and not b["suffix"]}
    unreferenced = [b for b in boxes if b["status"] in ("noref", "nonstandard")]
    missing = [n for n in range(1, max(by_number) + 1) if n not in present]

    runs = []
    for n in missing:
        if runs and runs[-1][1] == n - 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])

    gaps = []
    for first, last in runs:
        before = by_number.get(first - 1, [])
        after = by_number.get(last + 1, [])
        # suffixed boxes numbered within the gap, such as 21B when 21 is missing
        within = [b for n in range(first, last + 1) for b in by_number.get(n, [])]
        neighbours = before + within + after
        candidates = []
        for u in unreferenced:
            d = min(distance(u, b) for b in neighbours)
            if d <= NEARBY_METRES:
                candidates.append((d, u))
        candidates.sort(key=lambda c: c[0])
        gaps.append({
            "first": first,
            "last": last,
            "count": last - first + 1,
            "before": [b["id"] for b in before],
            "within": [b["id"] for b in within],
            "after": [b["id"] for b in after],
            "candidates": [{"id": u["id"], "metres": round(d)} for d, u in candidates[:MAX_CANDIDATES]],
        })
    return gaps


def summarise(boxes, gaps):
    numbered = [b for b in boxes if b["number"] is not None]
    by_status = defaultdict(int)
    for b in boxes:
        by_status[b["status"]] += 1
    return {
        "total": len(boxes),
        "numbered": len(numbered),
        "highest": max((b["number"] for b in numbered), default=0),
        "distinct": len({b["number"] for b in numbered}),
        "missing": sum(g["count"] for g in gaps),
        "gaps": len(gaps),
        "without_ref": by_status["noref"] + by_status["unsigned"],
        "by_status": {s: by_status[s] for s in STATUSES},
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

SOURCES = """<p class="muted">Source: the OpenStreetMap
      <a href="../../data/openstreetmap/outputs/postboxes/">postboxes dataset</a> (<code>amenity=post_box</code>).
      Postbox numbers come from <code>ref</code>. Missing numbers are those between 1 and the highest number
      mapped that no postbox carries without a letter suffix: some may be boxes that have been removed, or numbers that were never
      used, rather than boxes waiting to be mapped. Numbers above the highest mapped can't be detected.</p>"""


def stats_text(s):
    return (f"{s['total']} postboxes in OpenStreetMap, {s['numbered']} of them numbered (highest {s['highest']}). "
            f"{s['missing']} numbers are missing from the sequence and {s['without_ref']} postboxes have no ref.")


def range_text(g):
    return str(g["first"]) if g["count"] == 1 else f"{g['first']}–{g['last']}"


def map_html(summary, data, updated):
    data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    extra = """
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
        integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">"""
    return HEAD.format(title=TITLE, extra=extra) + f"""
<body class="map-page">
  {map_header('<a href="../../index.html">Isle of Man open data</a>', TITLE, updated,
               f'<p>{html.escape(stats_text(summary))} <a href="list.html">Tables of missing numbers and postboxes</a></p>')}
  <div class="layout">
    <aside>
      <div class="legend" id="legend"></div>
      <div class="tabs" id="tabs">
        <button data-tab="boxes" class="active">All postboxes</button>
        <button data-tab="gaps">Missing numbers</button>
      </div>
      <input id="filter" type="search" placeholder="Filter by number or name">
      <ul id="boxes" class="items"></ul>
      <ul id="gaps" class="items" hidden></ul>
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


def osm_link(box_id, text):
    return f'<a href="https://www.openstreetmap.org/node/{box_id}">{html.escape(text)}</a>'


def box_text(b):
    return " ".join(v for v in (b["ref"] or "(no ref)", b["label"]) if v)


def list_html(summary, boxes, gaps, updated):
    e = html.escape
    by_id = {b["id"]: b for b in boxes}

    def links(ids):
        return ", ".join(osm_link(i, box_text(by_id[i])) for i in ids) or '<span class="muted">none</span>'

    gap_rows = []
    for g in gaps:
        candidates = ", ".join(
            osm_link(c["id"], by_id[c["id"]]["ref"] or by_id[c["id"]]["label"] or f"node {c['id']}")
            + f' <span class="muted">{c["metres"]:,} m</span>'
            for c in g["candidates"]
        )
        gap_rows.append(f"""      <tr>
        <td><strong>{e(range_text(g))}</strong></td><td class="num">{g['count']}</td>
        <td>{links(g['before'])}</td><td>{links(g['after'])}</td><td>{links(g['within']) if g['within'] else ''}</td>
        <td>{candidates}</td>
      </tr>""")

    box_rows = []
    for b in boxes:
        t = b["tags"]
        mapillary = (f'<a href="https://www.mapillary.com/app/?pKey={e(t["mapillary"])}">photo</a>'
                     if t.get("mapillary") else "")
        box_rows.append(f"""      <tr class="{b['status']}">
        <td><span class="dot"></span>{osm_link(b['id'], b['ref'] or '–')}</td><td>{e(b['label'])}</td>
        <td>{e(STATUSES[b['status']]) if b['status'] != 'ok' else ''}</td>
        <td>{e(t.get('post_box:type', ''))}</td><td>{e(t.get('post_box:mounting', ''))}</td>
        <td>{e(t.get('royal_cypher', ''))}</td><td>{e(t.get('collection_times', ''))}</td>
        <td>{e(t.get('operator', ''))}</td><td>{e(t.get('check_date', ''))}</td><td>{mapillary}</td>
      </tr>""")

    status_counts = " · ".join(
        f'<span class="{s}"><span class="dot"></span> {e(label)}: {summary["by_status"][s]}</span>'
        for s, label in STATUSES.items() if summary["by_status"][s]
    )

    return HEAD.format(title=f"{TITLE}: tables", extra="") + f"""
<body>
  <main class="page wide">
    <p class="crumbs"><a href="../../index.html">Isle of Man open data</a> / <a href="index.html">{SHORT_TITLE}</a></p>
    <h1>{TITLE}</h1>
    {updated_html(updated)}
    <p>{e(stats_text(summary))}</p>
    <p class="pb-statuses">{status_counts}</p>
    {SOURCES}

    <h2>Missing numbers</h2>
    <p>{summary['missing']} numbers in {summary['gaps']} gaps. Before and after: the postboxes either side of
      each gap, which are often nearby. Suffixed refs: postboxes numbered within the gap with a letter, such as
      21B when there is no 21. Possible matches: postboxes without a number (or with a ref that isn't
      a number) within {NEARBY_METRES:,} m of them.</p>
    <table class="pb-table">
      <thead><tr><th>Missing</th><th class="num">Count</th><th>Before</th><th>After</th>
        <th>Suffixed refs</th><th>Possible matches</th></tr></thead>
      <tbody>
{chr(10).join(gap_rows)}
      </tbody>
    </table>

    <h2>All postboxes</h2>
    <table class="pb-table">
      <thead><tr><th>Ref</th><th>Name</th><th>Issue</th><th>Type</th><th>Mounting</th><th>Cypher</th>
        <th>Collections</th><th>Operator</th><th>Checked</th><th>Mapillary</th></tr></thead>
      <tbody>
{chr(10).join(box_rows)}
      </tbody>
    </table>
  </main>
</body>
</html>
"""
