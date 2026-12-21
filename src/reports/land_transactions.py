import os
import csv
import glob
import html
import hashlib
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from statistics import median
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
New land transactions report

Land transactions completed since the start of FIRST_YEAR, from the monthly Land Registry transaction report,
broken down by year, postcode district, parish, price and the land use where they are. Like the New company
registrations and New planning applications reports (whose postcode and land use lookups this uses), a
transaction is put on the map at its postcode where that postcode is in the OpenStreetMap postcodes data, with
the urban land use area (residential, commercial, industrial ...) the point falls in. Where the postcode isn't in
OpenStreetMap, it goes at an approximate location instead: a point in the boundary of its postcode's sector plus
alpha (IM2 4D for IM2 4DF) or sector (IM2 4) from the Postcodes report, where there is one.

Transactions are dated by their completion date (MinCompletionDate, when the transaction was completed at the
Land Registry), which runs up to the end of the month before each monthly file; the acquisition date (when the
land was bought, often months earlier) is shown too. A transaction is one row of the dataset: a purchase of
several parcels or flats can be more than one row.

Writes:
  data.js       what the map and the table (map.js and list.js) share: years, counts, labels and the names of
                the yearly data files
  data-<year>.js
                the transactions completed in that year and the locations of their postcodes, which the pages
                load when that year is opened (years.js), so each page only loads the years it shows
  index.html    map of transactions, with a list that can be filtered and sorted
  list.html     table of every transaction, sortable by date, price, address and the other columns
  summary.html  counts and median prices by year, district, parish, price, land use and month, and postcodes not
                yet in OpenStreetMap
"""


# TITLE: page headings and <title>, for findability; SHORT_TITLE: home page cards, the reports index and breadcrumbs
TITLE = "Isle of Man New Land Transactions"
SHORT_TITLE = "New land transactions"
# How to read the map. Also shown under the legend by map.js; repeated in the intro for narrow screens,
# where the legend leaves it out to save room.
MAP_NOTE = "Circle size: transactions at the postcode. Dashed: placed at a postcode area rather than an address. " \
           "Rings: postcode not in OpenStreetMap, placed in its sector."

# Transactions completed from the start of this year onwards
FIRST_YEAR = 2024
# Transactions completed in this many days up to the latest one count as recent. The data is refreshed
# monthly, so this is long enough to always cover more than the latest month.
RECENT_DAYS = 60

transactions_file = "data/gov.im/land-transactions/outputs/land-transactions.csv"

# Price bands, by the consideration paid: (label, lowest price in the band), in the order listed
BANDS = [
    ("No consideration", 0),
    ("Under £100,000", 0.01),
    ("£100,000 to £250,000", 100_000),
    ("£250,000 to £500,000", 250_000),
    ("£500,000 to £1 million", 500_000),
    ("£1 million and over", 1_000_000),
]
BAND_LABELS = [label for label, _ in BANDS]


def land_transactions(output_dir):
    os.makedirs(output_dir, exist_ok=True)

    transactions = read_transactions()
    locations = read_postcode_locations()
    landuse = LanduseLookup(landuse_file)
    places = district_places()
    boundaries = read_postcode_boundaries()

    located = locate(transactions, locations, landuse)
    approx = approximate(transactions, located, boundaries)
    summary = summarise(transactions, located, approx, places, boundaries)
    log(f"New land transactions: {summary['total']} since {FIRST_YEAR}, "
        f"{summary['mapped']} on the map ({summary['mapped_point']} at an address, "
        f"{summary['mapped_area']} at a postcode area), {summary['unmatched']} postcodes not in OpenStreetMap "
        f"({summary['approximate']} at an approximate location), {summary['no_postcode']} with no postcode")

    # land transactions and OpenStreetMap together, so dated when generated
    updated = generated()
    write_data(output_dir, summary, transactions, located, approx)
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


def parse_date(text):
    try:
        return datetime.strptime(text.strip(), "%d/%m/%Y").date()
    except ValueError:
        return None


def parse_money(text):
    try:
        return float(text.replace(",", "").strip())
    except ValueError:
        return None


def band_index(price):
    if not price:
        return 0
    return max(i for i, (_, low) in enumerate(BANDS) if price >= low)


def clean(text):
    return " ".join((text or "").split())


def full_address(row):
    """Flat, house name, number and street, locality and town, without the empty or repeated parts."""
    street = " ".join(p for p in (clean(row["House_Number"]), clean(row["Street_Name"])) if p)
    parts = []
    for part in (clean(row["SubUnit_Name"]), clean(row["House_Name"]), street, clean(row["Locality"]),
                 clean(row["Town"])):
        if part and part.lower() not in {p.lower() for p in parts}:
            parts.append(part)
    return ", ".join(parts)


def read_transactions():
    """Transactions completed since FIRST_YEAR, newest first."""
    transactions = []
    with open(transactions_file, newline="") as fp:
        for row in csv.DictReader(fp):
            date = parse_date(row["MinCompletionDate"])
            if not date or date.year < FIRST_YEAR:
                continue
            postcode = address_postcode(row["Postcode"] or "")
            price = parse_money(row["Consideration"]) or 0
            transactions.append({
                "hash": row["Hash"],
                "date": date,
                "acquired": parse_date(row["Acquisition_Date"]),
                "price": price,
                "value": parse_money(row["Market_Value"]),
                "band": BAND_LABELS[band_index(price)],
                "address": full_address(row),
                "town": clean(row["Town"]),
                "parish": clean(row["Parish"]),
                "postcode": postcode,
                "district": postcode.split(" ")[0] if postcode else "",
            })
    transactions.sort(key=lambda t: (-t["date"].toordinal(), t["address"]))
    return transactions


def location_status(transaction, located):
    """Where a transaction sits: point / area (on the map), non-geographic, unmatched or no postcode."""
    code = transaction["postcode"]
    if not code:
        return "no-postcode"
    if code in located:
        return located[code]["precision"]
    if transaction["district"] in NON_GEOGRAPHIC_DISTRICTS:
        return "non-geographic"
    return "unmatched"


"""
Summary
"""


def summarise(transactions, located, approx, places, boundaries):
    years = sorted({t["date"].year for t in transactions})
    latest = max(t["date"] for t in transactions)
    recent_from = latest - timedelta(days=RECENT_DAYS - 1)

    by_district = defaultdict(Counter)
    by_parish = defaultdict(Counter)
    by_band = defaultdict(Counter)
    by_landuse = defaultdict(Counter)
    by_month = Counter()
    prices = defaultdict(list)
    district_prices = defaultdict(list)
    statuses = Counter()
    unmatched = defaultdict(list)

    for t in transactions:
        year = t["date"].year
        status = location_status(t, located)
        statuses[status] += 1
        by_district[t["district"]][year] += 1
        by_parish[t["parish"]][year] += 1
        by_band[t["band"]][year] += 1
        by_month[t["date"].strftime("%Y-%m")] += 1
        if t["price"]:
            prices[year].append(t["price"])
            district_prices[t["district"]].append(t["price"])
        if t["postcode"] in located:
            by_landuse[located[t["postcode"]]["landuse"]][year] += 1
        elif t["postcode"] in approx:
            by_landuse[APPROX][year] += 1
        if status == "unmatched":
            unmatched[t["postcode"]].append(t)

    def row(counts):
        return {"years": [counts[y] for y in years], "total": sum(counts.values())}

    def median_of(values):
        return round(median(values)) if values else None

    districts = [
        dict(row(by_district[d]), district=d or "No postcode", median=median_of(district_prices[d]),
             places=["Non-geographic (PO boxes and large users)"] if d in NON_GEOGRAPHIC_DISTRICTS else places.get(d, []))
        for d in sorted(by_district, key=district_sort_key)
    ]
    parishes = [dict(row(by_parish[p]), parish=p or "No parish") for p in sorted(by_parish, key=lambda p: (not p, p))]
    bands = [dict(row(by_band[b]), band=b) for b in BAND_LABELS if by_band[b]]
    landuse_labels = dict(LANDUSE, **{APPROX: APPROX_LABEL})
    landuses = [dict(row(by_landuse[k]), key=k, label=label) for k, label in landuse_labels.items() if by_landuse[k]]

    # every month from the first transaction to the latest, including any with none
    months = []
    month = transactions[-1]["date"].replace(day=1)
    while month <= latest:
        key = month.strftime("%Y-%m")
        months.append({"month": key, "label": month.strftime("%b %Y"), "count": by_month[key]})
        month = (month + timedelta(days=32)).replace(day=1)

    missing = [
        {"postcode": code, "count": len(items), "address": items[0]["address"],
         "closest": closest_boundary(code, boundaries)}
        for code, items in sorted(unmatched.items(), key=lambda i: (-len(i[1]), i[0]))
    ]

    return {
        "total": len(transactions),
        "years": years,
        "year_totals": [sum(t["date"].year == y for t in transactions) for y in years],
        "year_medians": [median_of(prices[y]) for y in years],
        "year_values": [round(sum(prices[y])) for y in years],
        "median": median_of([p for y in years for p in prices[y]]),
        "first": transactions[-1]["date"].isoformat(),
        "latest": latest.isoformat(),
        "recent_from": recent_from.isoformat(),
        "recent": sum(t["date"] >= recent_from for t in transactions),
        "mapped": statuses["point"] + statuses["area"],
        "mapped_point": statuses["point"],
        "mapped_area": statuses["area"],
        "non_geographic": statuses["non-geographic"],
        "unmatched": statuses["unmatched"],
        "unmatched_postcodes": len(unmatched),
        "approximate": sum(t["postcode"] in approx for t in transactions),
        "no_postcode": statuses["no-postcode"],
        "districts": districts,
        "parishes": parishes,
        "bands": bands,
        "landuses": landuses,
        "months": months,
        "missing": missing,
    }


"""
Pages
"""

SOURCES = """<p class="muted">Sources: the <a href="../../data/gov.im/land-transactions/">land transactions
      dataset</a> (the <a href="https://www.gov.im/about-the-government/government/open-data/economy/land-transactions/">Land
      Registry transaction report</a>, published monthly, by the date each transaction was completed at the Land
      Registry), and the OpenStreetMap <a href="../../data/openstreetmap/outputs/postcodes/">postcodes</a> and
      <a href="../../data/openstreetmap/outputs/urban-landuse/">urban land use</a> datasets. Transactions are
      placed at their postcode. Contains public sector information licensed under the Isle of Man Open Government
      Licence.</p>"""

NAV = """<p class="tabs-links"><a href="index.html">Map</a> · <a href="list.html">All transactions</a> ·
      <a href="summary.html">Summary by year and district</a></p>"""


def money(n):
    return f"£{n:,.0f}" if n is not None else ""


def years_text(summary):
    parts = [f"{n:,} in {y}" for y, n in zip(summary["years"], summary["year_totals"])]
    return ", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]


def stats_text(summary):
    return (f"{summary['total']:,} land transactions completed since {FIRST_YEAR} "
            f"({years_text(summary)}, to {format_date(summary['latest'])}); "
            f"{summary['recent']:,} in the latest {RECENT_DAYS} days.")


def map_stats_text(summary):
    return (f"{summary['mapped']:,} are on the map at their postcode; "
            f"{summary['unmatched']:,} have a postcode not yet in OpenStreetMap, {summary['approximate']:,} of them "
            f"shown at an approximate location in the postcode's sector, and "
            f"{summary['no_postcode']:,} have no postcode.")


def write_data(output_dir, summary, transactions, located, approx):
    """data.js, and a data-<year>.js for each year with its transactions and their postcodes' locations."""
    band_index_of = {b: i for i, b in enumerate(BAND_LABELS)}

    files = {}
    for year in summary["years"]:
        items = [t for t in transactions if t["date"].year == year]
        codes = {t["postcode"] for t in items}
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
            # [completion ISO date, acquisition ISO date, price band index, postcode, consideration,
            #  market value, address, parish]
            "transactions": [
                [t["date"].isoformat(), t["acquired"].isoformat() if t["acquired"] else "",
                 band_index_of[t["band"]], t["postcode"], round(t["price"]),
                 round(t["value"]) if t["value"] is not None else None, t["address"], t["parish"]]
                for t in items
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
        "bands": BAND_LABELS,
        "non_geographic_districts": sorted(NON_GEOGRAPHIC_DISTRICTS),
        "map_note": MAP_NOTE,
        "files": files,
    }
    with open(os.path.join(output_dir, "data.js"), "w") as fp:
        fp.write(f"const DATA = {json_script(meta)};\nconst YEAR_DATA = {{}};\n")


def band_options():
    return "".join(f'<option>{html.escape(b)}</option>' for b in BAND_LABELS)


def map_html(summary, updated):
    extra = """
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
        integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">"""
    return HEAD.format(title=TITLE, extra=extra) + f"""
<body class="map-page">
  {map_header('<a href="../../index.html">Isle of Man open data</a>', TITLE, updated,
               f'''<p>{html.escape(stats_text(summary))} {html.escape(map_stats_text(summary))}</p>
      <p class="narrow-only muted">{html.escape(MAP_NOTE)}</p>
      <p><a href="list.html">Table of all transactions</a> · <a href="summary.html">Summary by year and district</a></p>''')}
  <div class="layout">
    <aside class="cr-aside">
      <div class="tabs cr-tabs" id="periods" role="tablist" aria-label="Completed"></div>
      <div class="legend" id="legend"></div>
      <div class="cr-controls">
        <select id="band" aria-label="Price"><option value="">All prices</option>{band_options()}</select>
        <select id="sort" aria-label="Sort">
          <option value="newest">Newest first</option>
          <option value="oldest">Oldest first</option>
          <option value="highest">Highest price first</option>
          <option value="lowest">Lowest price first</option>
        </select>
        <input type="search" id="filter" placeholder="Filter by address, postcode or parish">
      </div>
      <p class="muted cr-count" id="count"></p>
      <ul id="transactions" class="items cr-items"></ul>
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
    return HEAD.format(title=f"{TITLE}: all transactions", extra="") + f"""
<body>
  <main class="page wide">
    <p class="crumbs"><a href="../../index.html">Isle of Man open data</a> / <a href="index.html">{SHORT_TITLE}</a></p>
    <h1>{TITLE}</h1>
    {updated_html(updated)}
    <p>{e(stats_text(summary))}</p>
    {NAV}
    {SOURCES}

    <div class="tabs cr-tabs cr-page-tabs" id="periods" role="tablist" aria-label="Completed"></div>
    <div class="cr-controls cr-table-controls">
      <input type="search" id="filter" placeholder="Filter by address, postcode or parish">
      <select id="band" aria-label="Price"><option value="">All prices</option>{band_options()}</select>
      <span class="muted" id="count"></span>
    </div>
    <p class="muted">Click a column heading to sort by it. Price: the consideration paid; market value where the
      Land Registry recorded one.</p>
    <table class="cr-table sortable" id="transactions">
      <thead><tr><th data-key="date" aria-sort="descending">Completed</th><th data-key="acquired">Acquired</th>
        <th data-key="price" class="num">Price</th><th data-key="value" class="num">Market value</th>
        <th data-key="address">Address</th><th data-key="postcode">Postcode</th>
        <th data-key="district">District</th><th data-key="parish">Parish</th>
        <th data-key="landuse">Land use at postcode</th></tr></thead>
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

    price_cells = "".join(f'<td class="num">{money(m)}</td>' for m in summary["year_medians"])
    value_cells = "".join(f'<td class="num">{money(v)}</td>' for v in summary["year_values"])
    district_rows = "\n".join(
        f'      <tr><td><strong>{e(d["district"])}</strong></td>{year_cells(d)}<td class="num">{money(d["median"])}</td>'
        f'<td class="muted">{e(" · ".join(d["places"]))}</td></tr>'
        for d in summary["districts"]
    )
    parish_rows = "\n".join(f'      <tr><td>{e(p["parish"])}</td>{year_cells(p)}</tr>' for p in summary["parishes"])
    band_rows = "\n".join(f'      <tr><td>{e(b["band"])}</td>{year_cells(b)}</tr>' for b in summary["bands"])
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

    <h2>By year</h2>
    <table class="cr-summary">
      <thead><tr><th></th>{years_head}</tr></thead>
      <tbody>
      <tr><td>Transactions</td>{year_cells(totals)}</tr>
      <tr><td>Median price</td>{price_cells}<td class="num"><strong>{money(summary["median"])}</strong></td></tr>
      <tr><td>Total paid</td>{value_cells}<td class="num"><strong>{money(sum(summary["year_values"]))}</strong></td></tr>
      </tbody>
    </table>
    <p class="muted">Median price and total paid: of the transactions with a consideration, leaving out those with
      none (such as gifts and transfers). A purchase of several parcels or flats can be more than one transaction,
      each with the whole price, so the total paid counts some prices more than once.</p>

    <h2>By postcode district</h2>
    <table class="cr-summary">
      <thead><tr><th>District</th>{years_head}<th class="num">Median price</th><th>Main places</th></tr></thead>
      <tbody>
{district_rows}
      </tbody>
      <tfoot><tr><th>Total</th>{year_cells(totals)}<td class="num">{money(summary["median"])}</td><td></td></tr></tfoot>
    </table>
    <p class="muted">District: the postcode district of the transaction's address. Median price: over all the
      years. Main places: the most common towns and villages (<code>addr:city</code>) in the district's
      OpenStreetMap addresses.</p>

    <h2>By parish</h2>
    <table class="cr-summary">
      <thead><tr><th>Parish</th>{years_head}</tr></thead>
      <tbody>
{parish_rows}
      </tbody>
      <tfoot><tr><th>Total</th>{year_cells(totals)}</tr></tfoot>
    </table>
    <p class="muted">The parish recorded by the Land Registry.</p>

    <h2>By price</h2>
    <table class="cr-summary">
      <thead><tr><th>Price</th>{years_head}</tr></thead>
      <tbody>
{band_rows}
      </tbody>
      <tfoot><tr><th>Total</th>{year_cells(totals)}</tr></tfoot>
    </table>
    <p class="muted">By the consideration paid. No consideration: recorded as nothing paid, such as gifts and
      transfers between family members or companies.</p>

    <h2>By land use</h2>
    <table class="cr-summary">
      <thead><tr><th>Land use at the postcode</th>{years_head}</tr></thead>
      <tbody>
{landuse_rows}
      </tbody>
    </table>
    <p class="muted">For the {with_landuse:,} transactions on the map: the OpenStreetMap urban land use area
      (<code>landuse=*</code>) that their postcode's point falls in. Only urban land use is included, so
      transactions in the countryside, and in towns where no land use area is mapped yet, are counted as no urban
      land use mapped. Approximate location: postcode not in OpenStreetMap, placed in its sector, where the land
      use says little.</p>

    <h2>By month</h2>
    <table class="cr-summary cr-months">
      <thead><tr><th>Month</th><th class="num">Completed</th><th></th></tr></thead>
      <tbody>
{month_rows}
      </tbody>
    </table>

    <h2>Postcodes not in OpenStreetMap</h2>
    <p>{plural(summary['unmatched_postcodes'], 'postcode')} used by {plural(summary['unmatched'], 'transaction')}
      since {FIRST_YEAR} have no address or area in OpenStreetMap, so those transactions are shown on the map only
      at an approximate location, inside the nearest mapped boundary below (unless that's the whole district).
      Some are new or rural addresses still to be mapped, others typing mistakes. Nearest mapped links to the
      smallest area around the postcode that the <a href="../postcodes/index.html">Postcodes report</a> has a
      boundary for: its sector plus alpha (IM2 4D for IM2 4DF), sector (IM2 4) or district (IM2).</p>
    <table class="cr-summary">
      <thead><tr><th>Postcode</th><th class="num">Transactions</th><th>Nearest mapped</th>
        <th>Address</th></tr></thead>
      <tbody>
{missing_rows}
      </tbody>
    </table>
  </main>
</body>
</html>
"""
