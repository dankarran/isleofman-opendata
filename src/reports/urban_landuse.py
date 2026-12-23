import os
import json
import html
from collections import Counter, defaultdict
from shapely.geometry import shape, mapping
from shapely.strtree import STRtree
from src.helpers import log
from src.reports.updated import osm_updated
from src.reports.page import breadcrumbs, map_header, page_footer, page_title, site_header
from src.reports import places as settlements
from src.reports.company_registrations import LANDUSE

"""
Urban land use report

The urban land use areas mapped in OpenStreetMap (landuse=residential, commercial, retail, industrial,
construction, brownfield and the other urban kinds in the urban-landuse dataset), on a map coloured as in
the other reports, with their names where they have one and the city, town, village or hamlet each falls within.

The places and their areas come from places.py, as in the other reports. An area goes to the place it overlaps most; one that overlaps none is
outside the towns, villages and hamlets, and is grouped by the parish it overlaps most instead (the admin_level=8
boundaries that aren't towns or villages).

Writes:
  index.html  map of the areas, with a list that can be filtered by place and land use
  list.html   tables of land use by place and of every area, sortable by any column
"""


# TITLE: page headings; SHORT_TITLE: <title>, the list of reports and breadcrumbs. They're the same unless a report needs
# a longer heading.
TITLE = "Urban land use"
SHORT_TITLE = TITLE

landuse_file = "data/openstreetmap/outputs/urban-landuse/urban-landuse.geojson"

# Land use keys in legend order, as in the other reports (no "none": every area here has a land use)
KEYS = {k: label for k, label in LANDUSE.items() if k != "none"}
# Shown for areas outside every place
OUTSIDE = "Outside towns, villages and hamlets"
OUTSIDE_TYPE = "outside"

# Tags shown for each area, in this order
DETAIL_TAGS = [
    ("name:gv", "Manx name"),
    ("name:en", "English name"),
    ("alt_name", "Other name"),
    ("old_name", "Old name"),
    ("residential", "Residential"),
    ("industrial", "Industrial"),
    ("religion", "Religion"),
    ("operator", "Operator"),
    ("construction", "Construction"),
    ("start_date", "Start date"),
    ("opening_date", "Opening date"),
    ("website", "Website"),
    ("wikipedia", "Wikipedia"),
    ("note", "Note"),
    ("fixme", "Fixme"),
]

# Coordinates kept to about a metre, and outlines simplified to the same, to keep the page small
COORD_PRECISION = 5
SIMPLIFY_DEGREES = 0.00001
UTM = 32630


def urban_landuse(output_dir):
    os.makedirs(output_dir, exist_ok=True)

    places, parishes = read_place_areas()
    areas = read_areas(places, parishes)
    summary = summarise(areas, places, parishes)
    log(f"Urban land use: {summary['total']} areas, {summary['named']} named, "
        f"{summary['in_places']} in {summary['places_with_areas']} places")

    updated = osm_updated()
    data = {"landuse": KEYS, "tags": dict(DETAIL_TAGS), "summary": summary, "areas": areas}
    with open(os.path.join(output_dir, "index.html"), "w") as fp:
        fp.write(map_html(summary, data, updated))
    with open(os.path.join(output_dir, "list.html"), "w") as fp:
        fp.write(list_html(summary, areas, updated))
    return updated


"""
Places
"""


def read_place_areas():
    """Each city, town, village and hamlet, and each parish, with its area ("utm") in UTM metres."""
    place_list = [{**p, "utm": settlements.to_utm(p["geometry"])} for p in settlements.read_places()]

    parishes = [{"name": f["properties"]["name"], "utm": settlements.to_utm(shape(f["geometry"]))}
                for f in settlements.read_boundaries()
                if f["properties"].get("admin_level") == "8" and not f["properties"].get("place")]
    return place_list, sorted(parishes, key=lambda p: p["name"])


def most_overlap(utm, areas, tree):
    """The one of areas that utm overlaps most, or None. Land in both a town and a place within it (such as
    Gansey in Port Saint Mary) is the town's."""
    overlaps = [(utm.intersection(areas[i]["utm"]).area, areas[i]) for i in tree.query(utm, predicate="intersects")]
    overlaps = [o for o in overlaps if o[0] > 0]
    return max(overlaps, key=lambda o: (round(o[0]), "boundary" in o[1]))[1] if overlaps else None


"""
Areas
"""


def read_areas(places, parishes):
    with open(landuse_file) as fp:
        features = json.load(fp)["features"]

    place_tree = STRtree([p["utm"] for p in places])
    parish_tree = STRtree([p["utm"] for p in parishes])
    areas = []
    for f in features:
        p = f["properties"]
        geometry = shape(f["geometry"])
        utm = settlements.to_utm(geometry)
        landuse = p.get("landuse") or ""
        key = landuse if landuse in KEYS else "other"
        osm_type, osm_id = p["@id"].split("/")

        place = most_overlap(utm, places, place_tree)
        parish = most_overlap(utm, parishes, parish_tree)

        point = geometry.representative_point()
        areas.append({
            "id": int(osm_id),
            "type": osm_type,
            "landuse": landuse,
            "key": key,
            "label": landuse_label(key, landuse),
            "name": p.get("name") or "",
            "place": place["name"] if place else "",
            "parish": parish["name"] if parish else "",
            # what the area is grouped under: its place, or for one outside them its parish
            "group": place["name"] if place else group_key(parish),
            "ha": round(utm.area / 10000, 2),
            "lat": round(point.y, COORD_PRECISION),
            "lon": round(point.x, COORD_PRECISION),
            "tags": {k: p[k] for k, _ in DETAIL_TAGS if p.get(k)},
            "geometry": round_geometry(mapping(geometry.simplify(SIMPLIFY_DEGREES, preserve_topology=True))),
        })

    # by place, then parish, then land use in legend order, then largest first
    order = {k: i for i, k in enumerate(KEYS)}
    groups = {g["key"]: i for i, g in enumerate(groups_in_order(places, parishes))}
    return sorted(areas, key=lambda a: (groups[a["group"]], order[a["key"]], -a["ha"]))


def group_key(parish):
    return f"parish:{parish['name']}" if parish else "outside"


def groups_in_order(places, parishes):
    """The cities, towns, villages and hamlets, then the parishes for areas outside them, then anywhere else (offshore)."""
    return ([{"key": p["name"], "label": p["name"], "name_gv": p["name_gv"], "type": p["type"]} for p in places]
            + [{"key": group_key(p), "label": f"{p['name']} parish", "name_gv": "", "type": OUTSIDE_TYPE}
               for p in parishes]
            + [{"key": "outside", "label": OUTSIDE, "name_gv": "", "type": OUTSIDE_TYPE}])


def landuse_label(key, landuse):
    return KEYS[key] if key != "other" else landuse.replace("_", " ").capitalize()


def round_geometry(geometry):
    def rnd(coords):
        if isinstance(coords[0], (int, float)):
            return [round(c, COORD_PRECISION) for c in coords]
        return [rnd(c) for c in coords]
    return {"type": geometry["type"], "coordinates": rnd(geometry["coordinates"])}


def summarise(areas, places, parishes):
    by_key = Counter(a["key"] for a in areas)
    ha_by_key = defaultdict(float)
    by_place = defaultdict(lambda: {"count": 0, "named": 0, "ha": defaultdict(float), "counts": Counter()})
    for a in areas:
        ha_by_key[a["key"]] += a["ha"]
        row = by_place[a["group"]]
        row["count"] += 1
        row["named"] += bool(a["name"])
        row["ha"][a["key"]] += a["ha"]
        row["counts"][a["key"]] += 1

    place_rows = []
    for g in groups_in_order(places, parishes):
        if g["key"] not in by_place:
            continue
        row = by_place[g["key"]]
        place_rows.append({
            "key": g["key"], "label": g["label"], "name_gv": g["name_gv"], "type": g["type"],
            "in_place": g["type"] != OUTSIDE_TYPE,
            "count": row["count"], "named": row["named"],
            "ha": {k: round(v, 1) for k, v in row["ha"].items()},
            "counts": dict(row["counts"]),
            "total_ha": round(sum(row["ha"].values()), 1),
        })

    return {
        "total": len(areas),
        "named": sum(1 for a in areas if a["name"]),
        "in_places": sum(1 for a in areas if a["place"]),
        "places_with_areas": sum(1 for r in place_rows if r["in_place"]),
        "total_ha": round(sum(a["ha"] for a in areas), 1),
        "by_key": {k: by_key[k] for k in KEYS if by_key[k]},
        "ha_by_key": {k: round(ha_by_key[k], 1) for k in KEYS if by_key[k]},
        "others": dict(Counter(a["landuse"] for a in areas if a["key"] == "other").most_common()),
        "by_place": place_rows,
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
      <a href="../../data/openstreetmap/outputs/urban-landuse/">urban land use</a> dataset (<code>landuse=*</code>
      areas for residential, commercial, retail, industrial, construction, brownfield and other urban uses), with
      places from the <a href="../gazetteer/index.html">gazetteer</a>: a town or village's boundary where it has
      one, else the land within {reach:g} km of a place's centre that is nearer it than any other place, along with
      its outline if it's mapped. An area is counted in the place it overlaps most.</p>"""


def sources_html():
    return SOURCES.format(reach=settlements.REACH_M / 1000)


def stats_text(s):
    return (f"{s['total']:,} urban land use areas mapped in OpenStreetMap, covering {s['total_ha']:,.0f} hectares. "
            f"{s['named']} have a name, and {s['in_places']} are in {s['places_with_areas']} cities, towns, "
            f"villages and hamlets.")


def map_html(summary, data, updated):
    data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    extra = """
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
        integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">"""
    def options(rows):
        return "".join(f'<option value="{html.escape(r["key"])}">{html.escape(r["label"])}</option>' for r in rows)
    place_options = ("".join(f'<optgroup label="{heading}">{options(rows)}</optgroup>'
                             for heading, rows in settlements.grouped(summary["by_place"], lambda r: r["type"])) +
                     f'<optgroup label="{OUTSIDE}">{options(r for r in summary["by_place"] if not r["in_place"])}</optgroup>')
    return HEAD.format(title=page_title(SHORT_TITLE), extra=extra) + f"""
<body class="map-page">
  {map_header(TITLE,
               f'<p>{html.escape(stats_text(summary))} <a href="list.html">Tables of land use by place and of every area</a></p>')}
  <div class="layout">
    <aside class="cr-aside">
      <div class="legend" id="legend"></div>
      <div class="cr-controls">
        <select id="place" aria-label="Place"><option value="">Everywhere</option>{place_options}</select>
        <select id="sort" aria-label="Sort">
          <option value="place">By place</option>
          <option value="largest">Largest first</option>
          <option value="az">A to Z</option>
        </select>
        <input type="search" id="filter" placeholder="Filter by name or place">
      </div>
      <p class="muted cr-count" id="count"></p>
      <ul id="areas" class="items ul-items"></ul>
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


def osm_link(a, text):
    return f'<a href="https://www.openstreetmap.org/{a["type"]}/{a["id"]}">{html.escape(text)}</a>'


def list_html(summary, areas, updated):
    e = html.escape
    keys = list(summary["by_key"])

    def ha(v):
        return f"{v:,.1f}" if v else ""

    head_keys = "".join(f'<th class="num" data-type="num"><span class="dot lu-{k}"></span>{e(KEYS[k])}</th>'
                        for k in keys)
    place_rows = []
    for r in summary["by_place"]:
        name = e(r["label"]) if r["in_place"] else f'<span class="muted">{e(r["label"])}</span>'
        if r["name_gv"]:
            name += f' <span class="muted">{e(r["name_gv"])}</span>'
        cells = "".join(f'<td class="num">{ha(r["ha"].get(k, 0))}</td>' for k in keys)
        place_rows.append(f"""      <tr>
        <td data-sort="{e(r['label'] if r['in_place'] else '~' + r['label'])}">{name}</td><td>{e(r['type'] if r['in_place'] else '')}</td><td class="num">{r['count']}</td>
        <td class="num">{r['named']}</td>{cells}<td class="num">{ha(r['total_ha'])}</td>
      </tr>""")
    total_cells = "".join(f'<td class="num">{ha(summary["ha_by_key"][k])}</td>' for k in keys)

    area_rows = []
    for a in areas:
        name = a["name"] or a["tags"].get("name:gv") or ""
        area_rows.append(f"""      <tr>
        <td>{osm_link(a, name) if name else osm_link(a, '–')}</td>
        <td data-sort="{a['key']}"><span class="dot lu-{a['key']}"></span>{e(a['label'])}</td>
        <td data-sort="{e(a['place'] or '~')}">{e(a['place']) if a['place'] else f'<span class="muted">{OUTSIDE}</span>'}</td>
        <td>{e(a['parish'])}</td>
        <td class="num" data-sort="{a['ha']}">{a['ha']:,.2f}</td>
      </tr>""")

    others = ", ".join(f"<code>{e(k)}</code> ({v})" for k, v in summary["others"].items())

    return HEAD.format(title=page_title(f"{SHORT_TITLE}: tables"), extra="") + f"""
<body>
  {site_header()}
  <main class="page wide">
    {breadcrumbs(SHORT_TITLE)}
    <h1>{TITLE}</h1>
    <p>{e(stats_text(summary))}</p>
    {sources_html()}

    <h2>Land use by place</h2>
    <p>Hectares of each land use mapped in each city, town, village and hamlet, then in each parish outside them.
      {KEYS['other']}: {others}.</p>
    <table class="cr-summary ul-table sortable">
      <thead><tr><th>Place</th><th>Type</th><th class="num" data-type="num">Areas</th>
        <th class="num" data-type="num">Named</th>{head_keys}<th class="num" data-type="num">Total</th></tr></thead>
      <tbody>
{chr(10).join(place_rows)}
      </tbody>
      <tfoot><tr><th>Total</th><td></td><td class="num">{summary['total']}</td><td class="num">{summary['named']}</td>
        {total_cells}<td class="num">{ha(summary['total_ha'])}</td></tr></tfoot>
    </table>

    <h2>All areas</h2>
    <table class="cr-table ul-table sortable">
      <thead><tr><th>Name</th><th>Land use</th><th>Place</th><th>Parish</th><th class="num" data-type="num">Hectares</th></tr></thead>
      <tbody>
{chr(10).join(area_rows)}
      </tbody>
    </table>
  </main>
  {page_footer(updated)}
  <script>{SORT_SCRIPT}</script>
</body>
</html>
"""


# Sorts a table by the column heading clicked, using a cell's data-sort value where it has one
SORT_SCRIPT = """
document.querySelectorAll("table.sortable").forEach((table) => {
  const body = table.tBodies[0];
  table.querySelectorAll("thead th").forEach((th, col) => {
    th.addEventListener("click", () => {
      // numbers largest first, text A to Z, then the other way on the next click
      const num = th.dataset.type === "num";
      const current = th.getAttribute("aria-sort");
      const order = current ? (current === "ascending" ? "descending" : "ascending") : (num ? "descending" : "ascending");
      const dir = order === "ascending" ? 1 : -1;
      table.querySelectorAll("thead th").forEach((h) => h.removeAttribute("aria-sort"));
      th.setAttribute("aria-sort", order);
      const value = (row) => {
        const cell = row.cells[col];
        const v = cell.dataset.sort !== undefined ? cell.dataset.sort : cell.textContent.trim();
        return num ? parseFloat(v.replace(/,/g, "")) || 0 : v;
      };
      const rows = [...body.rows].sort((a, b) => {
        const x = value(a), y = value(b);
        return dir * (num ? x - y : x.localeCompare(y, "en", {numeric: true, sensitivity: "base"}));
      });
      rows.forEach((r) => body.appendChild(r));
    });
  });
});
"""
