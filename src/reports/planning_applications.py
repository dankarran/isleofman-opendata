import os
import csv
import glob
import json
import html
import hashlib
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from src.helpers import log
from src.reports.updated import generated, updated_html, format_date
from src.reports.page import map_header
from src.reports.company_registrations import (
    LANDUSE, PRECISION, APPROX, APPROX_LABEL, NON_GEOGRAPHIC_DISTRICTS, HEAD,
    LanduseLookup, read_postcode_locations, read_postcode_boundaries, closest_boundary, district_places,
    locate, approximate, address_postcode, district_sort_key, year_cells, year_headers, closest_link,
    json_script, plural, landuse_file,
)

"""
New planning applications report

Planning applications received since the start of FIRST_YEAR, from the weekly lists, broken down by year,
postcode district, type of application and the land use where they are. Like the New company registrations
report (whose postcode and land use lookups this uses), an application is put on the map at the postcode at
the end of its address where that postcode is in the OpenStreetMap postcodes data, with the urban land use
area (residential, commercial, industrial ...) the point falls in. Where the postcode isn't in OpenStreetMap,
it goes at an approximate location instead: a point in the boundary of its postcode's sector plus alpha
(IM2 4D for IM2 4DF) or sector (IM2 4) from the Postcodes report, where there is one.

The weekly output joins each application's proposal and address into one Details field, so the proposal and
address are read separately from the saved Idox weekly lists. The report starts in 2025, the first full year of
the Idox lists: the older press lists only have the joined text.

Writes:
  data.js       what the map and the table (map.js and list.js) share: years, counts, labels and the names of
                the yearly data files
  data-<year>.js
                the applications received in that year and the locations of their postcodes, which the pages
                load when that year is opened (years.js), so each page only loads the years it shows
  index.html    map of applications, with a list that can be filtered and sorted
  list.html     table of every application, sortable by date, reference and the other columns
  summary.html  counts by year, district, type of application, land use and month, and postcodes not yet in
                OpenStreetMap
"""


# TITLE: page headings and <title>, for findability; SHORT_TITLE: home page cards, the reports index and breadcrumbs
TITLE = "Isle of Man New Planning Applications"
SHORT_TITLE = "New planning applications"
# How to read the map. Also shown under the legend by map.js; repeated in the intro for narrow screens,
# where the legend leaves it out to save room.
MAP_NOTE = "Circle size: applications at the postcode. Dashed: placed at a postcode area rather than an address. " \
           "Rings: postcode not in OpenStreetMap, placed in its sector."

# Applications from the start of this year onwards
FIRST_YEAR = 2025
# Applications received in this many days up to the latest one count as recent
RECENT_DAYS = 30

applications_file = "data/gov.im/planning-applications/outputs/planning-applications-weekly.csv"
idox_dir = "data/gov.im/planning-applications/sources/weekly-idox/"

IDOX_URL = "https://pbc.gov.im/online-applications/applicationDetails.do?activeTab=summary&keyVal="

# Types of application, by the letters at the end of the reference (24/00123/B), in the order listed
TYPES = {
    "B": "Full planning",
    "A": "Approval in principle",
    "REM": "Reserved matters",
    "C": "Change of use",
    "D": "Advertisement consent",
    "GB": "Registered building works",
    "CON": "Registered building consent",
    "MCH": "Minor change",
    "LAW": "Certificate of lawful use or development",
    "AIR": "Details required by a condition",
}


def planning_applications(output_dir):
    os.makedirs(output_dir, exist_ok=True)

    applications = read_applications()
    locations = read_postcode_locations()
    landuse = LanduseLookup(landuse_file)
    places = district_places()
    boundaries = read_postcode_boundaries()

    located = locate(applications, locations, landuse)
    approx = approximate(applications, located, boundaries)
    summary = summarise(applications, located, approx, places, boundaries)
    log(f"New planning applications: {summary['total']} since {FIRST_YEAR}, "
        f"{summary['mapped']} on the map ({summary['mapped_point']} at an address, "
        f"{summary['mapped_area']} at a postcode area), {summary['unmatched']} postcodes not in OpenStreetMap "
        f"({summary['approximate']} at an approximate location), {summary['no_postcode']} with no postcode")

    # planning lists and OpenStreetMap together, so dated when generated
    updated = generated()
    write_data(output_dir, summary, applications, located, approx)
    with open(os.path.join(output_dir, "index.html"), "w") as fp:
        fp.write(map_html(summary, updated))
    with open(os.path.join(output_dir, "list.html"), "w") as fp:
        fp.write(list_html(summary, updated))
    with open(os.path.join(output_dir, "summary.html"), "w") as fp:
        fp.write(summary_html(summary, updated))
    return updated


"""
Sources
"""


def read_idox_details():
    """Proposal, address and parish of each application in the saved Idox weekly lists, by reference."""
    details = {}
    for path in sorted(glob.glob(os.path.join(idox_dir, "*", "*.csv"))):
        with open(path, newline="") as fp:
            for row in csv.DictReader(fp):
                details[row["PA Ref"]] = {
                    "proposal": " ".join((row["Proposal"] or "").split()),
                    "address": " ".join((row["Address"] or "").split()),
                    "authority": (row["Local Authority"] or "").strip(),
                }
    return details


def type_label(ref):
    suffix = ref.rsplit("/", 1)[-1].upper()
    return TYPES.get(suffix, suffix)


def tidy_address(address):
    # most addresses end with the country before the postcode
    return " ".join(address.replace("Isle Of Man", "").replace("Isle of Man", "").split()).strip(" ,")


def read_applications():
    """Applications received since FIRST_YEAR, once each, newest first."""
    idox = read_idox_details()
    rows = {}
    with open(applications_file, newline="") as fp:
        for row in csv.DictReader(fp):
            ref = row["PA Ref"].strip()
            # some were in more than one weekly list: keep the latest listing, or the Idox one
            previous = rows.get(ref)
            if previous and previous["URL"].startswith(IDOX_URL) and not row["URL"].startswith(IDOX_URL):
                continue
            rows[ref] = row

    applications = []
    for ref, row in rows.items():
        try:
            date = datetime.strptime(row["Date"].strip(), "%d %b %Y").date()
        except ValueError:
            continue
        if date.year < FIRST_YEAR:
            continue
        details = " ".join((row["Details"] or "").split())
        known = idox.get(ref)
        proposal, address = (known["proposal"], known["address"]) if known else (details, "")
        authority = (row["Local Authority"] or "").strip() or (known["authority"] if known else "")
        postcode = address_postcode(address or details)
        applications.append({
            "ref": ref,
            "date": date,
            "type": type_label(ref),
            "url": row["URL"],
            "proposal": proposal,
            "address": tidy_address(address),
            "authority": authority.title(),
            "postcode": postcode,
            "district": postcode.split(" ")[0] if postcode else "",
        })
    applications.sort(key=lambda a: (-a["date"].toordinal(), a["ref"]))
    return applications


def location_status(application, located):
    """Where an application sits: point / area (on the map), non-geographic, unmatched or no postcode."""
    code = application["postcode"]
    if not code:
        return "no-postcode"
    if code in located:
        return located[code]["precision"]
    if application["district"] in NON_GEOGRAPHIC_DISTRICTS:
        return "non-geographic"
    return "unmatched"


"""
Summary
"""


def summarise(applications, located, approx, places, boundaries):
    years = sorted({a["date"].year for a in applications})
    latest = max(a["date"] for a in applications)
    recent_from = latest - timedelta(days=RECENT_DAYS - 1)

    by_district = defaultdict(Counter)
    by_type = defaultdict(Counter)
    by_landuse = defaultdict(Counter)
    by_month = Counter()
    statuses = Counter()
    unmatched = defaultdict(list)

    for a in applications:
        year = a["date"].year
        status = location_status(a, located)
        statuses[status] += 1
        by_district[a["district"]][year] += 1
        by_type[a["type"]][year] += 1
        by_month[a["date"].strftime("%Y-%m")] += 1
        if a["postcode"] in located:
            by_landuse[located[a["postcode"]]["landuse"]][year] += 1
        elif a["postcode"] in approx:
            by_landuse[APPROX][year] += 1
        if status == "unmatched":
            unmatched[a["postcode"]].append(a)

    def row(counts):
        return {"years": [counts[y] for y in years], "total": sum(counts.values())}

    districts = [
        dict(row(by_district[d]), district=d or "No postcode",
             places=["Non-geographic (PO boxes and large users)"] if d in NON_GEOGRAPHIC_DISTRICTS else places.get(d, []))
        for d in sorted(by_district, key=district_sort_key)
    ]
    order = {label: i for i, label in enumerate(TYPES.values())}
    types = [dict(row(by_type[t]), type=t) for t in sorted(by_type, key=lambda t: (order.get(t, len(order)), t))]
    landuse_labels = dict(LANDUSE, **{APPROX: APPROX_LABEL})
    landuses = [dict(row(by_landuse[k]), key=k, label=label) for k, label in landuse_labels.items() if by_landuse[k]]

    # every month from the first application to the latest, including any with none
    months = []
    month = applications[-1]["date"].replace(day=1)
    while month <= latest:
        key = month.strftime("%Y-%m")
        months.append({"month": key, "label": month.strftime("%b %Y"), "count": by_month[key]})
        month = (month + timedelta(days=32)).replace(day=1)

    missing = [
        {"postcode": code, "count": len(items), "address": items[0]["address"] or items[0]["proposal"],
         "closest": closest_boundary(code, boundaries)}
        for code, items in sorted(unmatched.items(), key=lambda i: (-len(i[1]), i[0]))
    ]

    return {
        "total": len(applications),
        "years": years,
        "year_totals": [sum(a["date"].year == y for a in applications) for y in years],
        "first": applications[-1]["date"].isoformat(),
        "latest": latest.isoformat(),
        "recent_from": recent_from.isoformat(),
        "recent": sum(a["date"] >= recent_from for a in applications),
        "mapped": statuses["point"] + statuses["area"],
        "mapped_point": statuses["point"],
        "mapped_area": statuses["area"],
        "non_geographic": statuses["non-geographic"],
        "unmatched": statuses["unmatched"],
        "unmatched_postcodes": len(unmatched),
        "approximate": sum(a["postcode"] in approx for a in applications),
        "no_postcode": statuses["no-postcode"],
        "districts": districts,
        "types": types,
        "landuses": landuses,
        "months": months,
        "missing": missing,
    }


"""
Pages
"""

SOURCES = """<p class="muted">Sources: the <a href="../../data/gov.im/planning-applications/">planning applications
      dataset</a> (the <a href="https://pbc.gov.im/online-applications/search.do?action=weeklyList">Idox weekly lists</a>
      of applications validated each week, by the date each application was validated), and the OpenStreetMap
      <a href="../../data/openstreetmap/outputs/postcodes/">postcodes</a> and
      <a href="../../data/openstreetmap/outputs/urban-landuse/">urban land use</a> datasets. Applications are
      placed at the postcode at the end of their address. Contains public sector information licensed under the
      Isle of Man Open Government Licence.</p>"""

NAV = """<p class="tabs-links"><a href="index.html">Map</a> · <a href="list.html">All applications</a> ·
      <a href="summary.html">Summary by year and district</a></p>"""


def years_text(summary):
    parts = [f"{n:,} in {y}" for y, n in zip(summary["years"], summary["year_totals"])]
    return ", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]


def stats_text(summary):
    return (f"{summary['total']:,} planning applications received since {FIRST_YEAR} "
            f"({years_text(summary)}, to {format_date(summary['latest'])}); "
            f"{summary['recent']:,} in the latest {RECENT_DAYS} days.")


def map_stats_text(summary):
    return (f"{summary['mapped']:,} are on the map at the postcode of their address; "
            f"{summary['unmatched']:,} have a postcode not yet in OpenStreetMap, {summary['approximate']:,} of them "
            f"shown at an approximate location in the postcode's sector, and "
            f"{summary['no_postcode']:,} have no postcode in their address.")


def write_data(output_dir, summary, applications, located, approx):
    """data.js, and a data-<year>.js for each year with its applications and their postcodes' locations."""
    types = sorted({a["type"] for a in applications})
    type_index = {t: i for i, t in enumerate(types)}

    files = {}
    for year in summary["years"]:
        items = [a for a in applications if a["date"].year == year]
        codes = {a["postcode"] for a in items}
        locations = {
            code: [located[code]["lat"], located[code]["lon"], located[code]["precision"],
                   located[code]["landuse"], located[code]["landuse_label"]]
            for code in sorted(codes & set(located))
        }
        # approximate ones add the boundary they're placed in, which their markers are grouped by
        locations.update({
            code: [approx[code]["lat"], approx[code]["lon"], approx[code]["precision"], APPROX, approx[code]["label"],
                   approx[code]["code"]]
            for code in sorted(codes & set(approx))
        })
        data = {
            # postcode: [lat, lon, precision, land use key, land use label, (approximate only) boundary code]
            "locations": locations,
            # [reference, ISO date, type index, postcode, Idox key or URL, proposal, address, local authority]
            "applications": [
                [a["ref"], a["date"].isoformat(), type_index[a["type"]], a["postcode"],
                 a["url"][len(IDOX_URL):] if a["url"].startswith(IDOX_URL) else a["url"],
                 a["proposal"], a["address"], a["authority"]]
                for a in items
            ],
        }
        content = f"YEAR_DATA[{year}] = {json_script(data)};\n"
        name = f"data-{year}.js"
        with open(os.path.join(output_dir, name), "w") as fp:
            fp.write(content)
        # these are loaded from script, out of reach of the publish workflow's cache busting, so versioned here
        files[year] = f"{name}?v={hashlib.sha256(content.encode()).hexdigest()[:10]}"

    # years no longer in the report
    for path in glob.glob(os.path.join(output_dir, "data-*.js")):
        if os.path.basename(path) not in {f.split("?")[0] for f in files.values()}:
            os.remove(path)

    meta = {
        "years": summary["years"],
        "year_totals": summary["year_totals"],
        "latest": summary["latest"],
        "recent_from": summary["recent_from"],
        "recent": summary["recent"],
        "recent_days": RECENT_DAYS,
        "landuse": dict(LANDUSE, **{APPROX: APPROX_LABEL}),
        "precision": PRECISION,
        "types": types,
        "application_url": IDOX_URL,
        "non_geographic_districts": sorted(NON_GEOGRAPHIC_DISTRICTS),
        "map_note": MAP_NOTE,
        "files": files,
    }
    with open(os.path.join(output_dir, "data.js"), "w") as fp:
        fp.write(f"const DATA = {json_script(meta)};\nconst YEAR_DATA = {{}};\n")


def map_html(summary, updated):
    extra = """
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
        integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">"""
    return HEAD.format(title=TITLE, extra=extra) + f"""
<body class="map-page">
  {map_header('<a href="../../index.html">Isle of Man open data</a>', TITLE, updated,
               f'''<p>{html.escape(stats_text(summary))} {html.escape(map_stats_text(summary))}</p>
      <p class="narrow-only muted">{html.escape(MAP_NOTE)}</p>
      <p><a href="list.html">Table of all applications</a> · <a href="summary.html">Summary by year and district</a></p>''')}
  <div class="layout">
    <aside class="cr-aside">
      <div class="tabs cr-tabs" id="periods" role="tablist" aria-label="Received"></div>
      <div class="legend" id="legend"></div>
      <div class="cr-controls">
        <select id="type" aria-label="Type of application"><option value="">All types</option></select>
        <select id="sort" aria-label="Sort">
          <option value="newest">Newest first</option>
          <option value="oldest">Oldest first</option>
        </select>
        <input type="search" id="filter" placeholder="Filter by reference, proposal, postcode or address">
      </div>
      <p class="muted cr-count" id="count"></p>
      <ul id="applications" class="items cr-items"></ul>
    </aside>
    <div id="map"></div>
  </div>
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
          integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" crossorigin=""></script>
  <script src="data.js"></script>
  <script src="years.js"></script>
  <script src="map.js"></script>
</body>
</html>
"""


def list_html(summary, updated):
    e = html.escape
    type_options = "".join(f'<option>{e(t["type"])}</option>' for t in sorted(summary["types"], key=lambda t: t["type"]))
    return HEAD.format(title=f"{TITLE}: all applications", extra="") + f"""
<body>
  <main class="page wide">
    <p class="crumbs"><a href="../../index.html">Isle of Man open data</a> / <a href="index.html">{SHORT_TITLE}</a></p>
    <h1>{TITLE}</h1>
    {updated_html(updated)}
    <p>{e(stats_text(summary))}</p>
    {NAV}
    {SOURCES}

    <div class="tabs cr-tabs cr-page-tabs" id="periods" role="tablist" aria-label="Received"></div>
    <div class="cr-controls cr-table-controls">
      <input type="search" id="filter" placeholder="Filter by reference, proposal, postcode or address">
      <select id="type" aria-label="Type of application"><option value="">All types</option>{type_options}</select>
      <span class="muted" id="count"></span>
    </div>
    <p class="muted">Click a column heading to sort by it.</p>
    <table class="cr-table sortable" id="applications">
      <thead><tr><th data-key="date" aria-sort="descending">Received</th><th data-key="ref">Reference</th>
        <th data-key="type">Type</th><th data-key="proposal">Proposal</th><th data-key="address">Address</th>
        <th data-key="postcode">Postcode</th><th data-key="district">District</th>
        <th data-key="authority">Local authority</th><th data-key="landuse">Land use at postcode</th></tr></thead>
      <tbody></tbody>
    </table>
  </main>
  <script src="data.js"></script>
  <script src="../assets/hash.js"></script>
  <script src="years.js"></script>
  <script src="list.js"></script>
</body>
</html>
"""


def summary_html(summary, updated):
    e = html.escape
    latest = datetime.fromisoformat(summary["latest"])
    years_head = year_headers(summary, latest)
    totals = {"years": summary["year_totals"], "total": summary["total"]}

    district_rows = "\n".join(
        f'      <tr><td><strong>{e(d["district"])}</strong></td>{year_cells(d)}'
        f'<td class="muted">{e(" · ".join(d["places"]))}</td></tr>'
        for d in summary["districts"]
    )
    type_rows = "\n".join(f'      <tr><td>{e(t["type"])}</td>{year_cells(t)}</tr>' for t in summary["types"])
    landuse_rows = "\n".join(
        f'      <tr><td><span class="dot lu-{l["key"]}"></span>{e(l["label"])}</td>{year_cells(l)}</tr>'
        for l in summary["landuses"]
    )

    peak = max(m["count"] for m in summary["months"]) or 1
    month_rows = "\n".join(
        f'      <tr><td>{e(m["label"])}</td><td class="num">{m["count"]:,}</td>'
        f'<td class="cr-bar-cell"><span class="cr-bar" style="width:{100 * m["count"] / peak:.1f}%"></span></td></tr>'
        for m in reversed(summary["months"])
    )
    missing_rows = "\n".join(
        f'      <tr><td>{e(p["postcode"])}</td><td class="num">{p["count"]:,}</td><td>{closest_link(p["closest"])}</td>'
        f'<td>{e(p["address"])}</td></tr>'
        for p in summary["missing"]
    )
    with_landuse = sum(l["total"] for l in summary["landuses"])

    return HEAD.format(title=f"{TITLE}: summary", extra="") + f"""
<body>
  <main class="page wide">
    <p class="crumbs"><a href="../../index.html">Isle of Man open data</a> / <a href="index.html">{SHORT_TITLE}</a></p>
    <h1>{TITLE}</h1>
    {updated_html(updated)}
    <p>{e(stats_text(summary))} {e(map_stats_text(summary))}</p>
    {NAV}
    {SOURCES}

    <h2>By postcode district</h2>
    <table class="cr-summary">
      <thead><tr><th>District</th>{years_head}<th>Main places</th></tr></thead>
      <tbody>
{district_rows}
      </tbody>
      <tfoot><tr><th>Total</th>{year_cells(totals)}<td></td></tr></tfoot>
    </table>
    <p class="muted">District: the postcode district of the application's address. Main places: the most common
      towns and villages (<code>addr:city</code>) in the district's OpenStreetMap addresses.</p>

    <h2>By type of application</h2>
    <table class="cr-summary">
      <thead><tr><th>Type</th>{years_head}</tr></thead>
      <tbody>
{type_rows}
      </tbody>
      <tfoot><tr><th>Total</th>{year_cells(totals)}</tr></tfoot>
    </table>
    <p class="muted">From the letters at the end of the reference: B full planning, A approval in principle,
      REM reserved matters, C change of use, D advertisement consent, GB works to a registered building,
      CON registered building consent, MCH minor change, LAW certificate of lawful use or development and
      AIR details required by a condition of an earlier approval.</p>

    <h2>By land use</h2>
    <table class="cr-summary">
      <thead><tr><th>Land use at the postcode</th>{years_head}</tr></thead>
      <tbody>
{landuse_rows}
      </tbody>
    </table>
    <p class="muted">For the {with_landuse:,} applications on the map: the OpenStreetMap urban land use area
      (<code>landuse=*</code>) that their postcode's point falls in. Only urban land use is included, so
      applications in the countryside, and in towns where no land use area is mapped yet, are counted as no urban
      land use mapped. Approximate location: postcode not in OpenStreetMap, placed in its sector, where the land
      use says little.</p>

    <h2>By month</h2>
    <table class="cr-summary cr-months">
      <thead><tr><th>Month</th><th class="num">Received</th><th></th></tr></thead>
      <tbody>
{month_rows}
      </tbody>
    </table>

    <h2>Postcodes not in OpenStreetMap</h2>
    <p>{plural(summary['unmatched_postcodes'], 'postcode')} used by {plural(summary['unmatched'], 'application')}
      since {FIRST_YEAR} have no address or area in OpenStreetMap, so those applications are shown on the map only
      at an approximate location, inside the nearest mapped boundary below (unless that's the whole district).
      Some are new or rural addresses still to be mapped, others typing mistakes. Nearest mapped links to the
      smallest area around the postcode that the <a href="../postcodes/index.html">Postcodes report</a> has a
      boundary for: its sector plus alpha (IM2 4D for IM2 4DF), sector (IM2 4) or district (IM2).</p>
    <table class="cr-summary">
      <thead><tr><th>Postcode</th><th class="num">Applications</th><th>Nearest mapped</th>
        <th>Address</th></tr></thead>
      <tbody>
{missing_rows}
      </tbody>
    </table>
  </main>
</body>
</html>
"""
