import os
import re
import csv
import glob
import json
import html
import hashlib
import difflib
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pyproj import Transformer
from shapely.geometry import shape, Point
from shapely.ops import transform
from shapely.strtree import STRtree
from src.helpers import log
from src.reports.address_locations import address_locator
from src.reports.updated import generated, format_date
from src.reports.page import breadcrumbs, map_header, page_footer, page_title, site_header

"""
New company registrations report

Companies, business names, foundations and partnerships incorporated or registered since the start of
FIRST_YEAR that are still live in the Companies Registry index, broken down by year and by postcode
district of their registered address. A company is put on the map at that address where it can be matched
to one in OpenStreetMap, or failing that on its street (see address_locations.py). Otherwise it goes at its
postcode, where that's in the OpenStreetMap postcodes data. Each has the urban land use area (residential,
commercial, industrial ...) the point falls in. Where the postcode isn't in OpenStreetMap either, the company
goes at an approximate location instead: a point in the boundary of its postcode's sector plus alpha (IM2 4D
for IM2 4DF) or sector (IM2 4) from the Postcodes report, where there is one.

Writes:
  data.js       what the map and the table (map.js and list.js) share: years, counts, labels and the names of
                the yearly data files
  data-<year>.js
                the companies registered in that year and their locations, which the pages
                load when that year is opened (years.js), so each page only loads the years it shows
  index.html    map of registered addresses, with a list of the companies that can be filtered and sorted
  list.html     table of every company, sortable by date, name and the other columns
  summary.html  counts by year, district, type of registration, month and land use, the busiest
                registered postcodes, postcodes not yet in OpenStreetMap, and the buildings behind the
                non-geographic (IM99) postcodes, to help map them
"""


# TITLE: page headings; SHORT_TITLE: <title>, the list of reports and breadcrumbs. They're the same unless a report needs
# a longer heading.
TITLE = "New company registrations"
SHORT_TITLE = TITLE
# How to read the map. Also shown under the legend by map.js; repeated in the intro for narrow screens,
# where the legend leaves it out to save room.
MAP_NOTE = "Circle size: companies there. Dashed: on the street in the address, or at its postcode, rather than at " \
           "the address itself. Rings: neither the address nor its postcode is in OpenStreetMap, placed in the " \
           "postcode's sector."

# Registrations from the start of this year onwards
FIRST_YEAR = 2024

companies_file = "data/gov.im/companies/outputs/companies-live.csv"
# with the live companies, for the geographic postcodes other companies give for a building
companies_non_live_file = "data/gov.im/companies/outputs/companies-non-live.csv"
postcodes_dir = "data/openstreetmap/outputs/postcodes/"
postcode_points_file = postcodes_dir + "postcodes.geojson"
postcode_areas_file = postcodes_dir + "postcode_areas.geojson"
non_geographic_file = "data/openstreetmap/sources/corrections/non-geographic-postcodes.csv"
landuse_file = "data/openstreetmap/outputs/urban-landuse/urban-landuse.geojson"

COMPANY_URL = "https://services.gov.im/ded/services/companiesregistry/viewcompany.iom?Id="

# A postcode at the end of a registered address. The sector digit is sometimes typed as I or O.
ADDRESS_POSTCODE_RE = re.compile(r"\bIM\s*([0-9]{1,2})\s*([0-9IO])\s*([A-Z]{2})\b", re.I)
# Districts used for PO boxes and large users, which have no location
NON_GEOGRAPHIC_DISTRICTS = {"IM86", "IM87", "IM99"}

# Short labels for the Registry Type column
TYPES = {
    "1931 Act Company": "1931 Act company",
    "2006 Act Company": "2006 Act company",
    "Business Name": "Business name",
    "Foundation": "Foundation",
    "Limited Partnership": "Limited partnership",
    "Limited Liability Company": "Limited liability company",
    "Foreign Company": "Foreign company",
}

# Land use of the urban area a postcode point falls in (the urban-landuse dataset), in legend order
LANDUSE = {
    "residential": "Residential",
    "commercial": "Commercial",
    "retail": "Retail",
    "industrial": "Industrial",
    "construction": "Construction",
    "brownfield": "Brownfield",
    "other": "Other urban land use",
    "none": "No urban land use mapped",
}

# Where a company was placed: at its address, on its street, or where its postcode was found: on OSM address points,
# only as a postcode area, or (for an approximate location) only its sector plus alpha or sector
PRECISION = {
    "address": "Matched to this address in OpenStreetMap",
    "street": "On the street in the address, as the address itself wasn't found in OpenStreetMap",
    "point": "On an OpenStreetMap address with the postcode",
    "area": "Centre of an OpenStreetMap postcode area",
    "sector_alpha": "Postcode not in OpenStreetMap: placed in its sector plus alpha",
    "sector": "Postcode not in OpenStreetMap: placed in its sector",
}
# Land use key for companies at an approximate location, where the land use there says little
APPROX = "approx"
APPROX_LABEL = "Approximate location"

# Main places in each district: the most common addr:city values in its OpenStreetMap addresses, used at least
# MIN_PLACE_ADDRESSES times (addr:place is often a street or estate name, so is left out)
TOP_PLACES = 4
MIN_PLACE_ADDRESSES = 5
# Busiest registered postcodes listed on the summary page
TOP_POSTCODES = 25
# Companies registered in this many days up to the latest registration count as recent
RECENT_DAYS = 30

COORD_PRECISION = 5


def company_registrations(output_dir):
    os.makedirs(output_dir, exist_ok=True)

    companies = read_companies()
    locations = read_postcode_locations()
    landuse = LanduseLookup(landuse_file)
    places = district_places()
    boundaries = read_postcode_boundaries()

    located = locate(companies, locations, landuse)
    approx = approximate(companies, located, boundaries)
    place(companies, located, landuse)
    summary = summarise(companies, located, approx, places, boundaries)
    summary["non_geographic_groups"] = non_geographic_groups(companies, locations)
    log(f"New company registrations: {summary['total']} since {FIRST_YEAR}, "
        f"{summary['mapped_address']} at their address, {summary['mapped_street']} on its street, "
        f"{summary['mapped_postcode']} at their postcode, {summary['approximate']} at an approximate location, "
        f"{summary['non_geographic']} non-geographic postcodes")

    # companies index and OpenStreetMap together, so dated when generated
    updated = generated()
    write_data(output_dir, summary, companies, located, approx)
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


def read_companies():
    """Live companies registered since FIRST_YEAR, newest first."""
    companies = []
    with open(companies_file, newline="") as fp:
        for row in csv.DictReader(fp):
            try:
                date = datetime.strptime(row["Inc/Reg Date"].strip(), "%d %b %Y").date()
            except ValueError:
                continue
            if date.year < FIRST_YEAR:
                continue
            address = (row["Registered Address"] or "").strip()
            postcode = address_postcode(address)
            companies.append({
                "name": row["Name"].strip(),
                "number": row["Number"],
                "date": date,
                "type": TYPES.get(row["Registry Type"], row["Registry Type"]),
                "url": row["URL"],
                "address": tidy_address(address),
                "postcode": postcode,
                "district": postcode.split(" ")[0] if postcode else "",
            })
    companies.sort(key=lambda c: (-c["date"].toordinal(), c["name"].lower()))
    return companies


def address_postcode(address):
    matches = ADDRESS_POSTCODE_RE.findall(address)
    if not matches:
        return ""
    district, sector, unit = matches[-1]
    sector = sector.upper().replace("I", "1").replace("O", "0")
    return f"IM{district} {sector}{unit.upper()}"


# A PO Box anywhere in an address: "PO Box 665", "P.O. BOX 1", "P O Box, 23", "Box 192"
PO_BOX_RE = re.compile(r"\b(?:P\.?\s*O\.?\s*)?BOX\s*,?\s*(?:NO\.?\s*)?\d+\w*", re.I)
# Parts of an address that name a floor or unit within a building, left out when matching addresses
UNIT_PART_RE = re.compile(r"^(?:(?:ground|first|second|third|fourth|fifth|sixth|seventh|\d+(?:st|nd|rd|th))\s+floor"
                          r"|level\s+\w+|suite\s+\w+|unit\s+\w+|\d+)$", re.I)


def building_address(address):
    """A registered address without its PO Box, postcode or country, e.g. "BRIDGE CHAMBERS, WEST QUAY, RAMSEY"
    for "PO Box 665, BRIDGE CHAMBERS, WEST QUAY, RAMSEY, IM99 4PD, Isle of Man"."""
    address = re.sub(r",?\s*" + ADDRESS_POSTCODE_RE.pattern, "", tidy_address(address), flags=re.I)
    address = PO_BOX_RE.sub("", address)
    parts = [p.strip() for p in address.split(",")]
    # a PO Box number written apart from "PO Box" ("PO Box, 227, ...") is left as a bare number at the start
    while parts and (not parts[0] or parts[0].isdigit()):
        parts.pop(0)
    return re.sub(r"\s+", " ", ", ".join(p for p in parts if p))


def address_key(address):
    """For matching addresses written differently: "2a Lord Street" and "2A LORD STREET", and the same
    building with or without a floor ("2nd Floor, 2a Lord Street")."""
    parts = [p.strip() for p in address.split(",") if not UNIT_PART_RE.match(p.strip())]
    return re.sub(r"[^a-z0-9]", "", "".join(parts).lower())


def tidy_address(address):
    # every address ends with the country
    return re.sub(r",\s*Isle of Man\s*$", "", address, flags=re.I)


def read_non_geographic():
    with open(non_geographic_file, newline="") as fp:
        return {row["postcode"] for row in csv.DictReader(fp)}


def read_postcode_locations():
    """A point for each postcode in OpenStreetMap, by postcode.

    Where addresses carry the postcode, the one nearest their middle (so the point is on a real address);
    otherwise a point inside the postcode area (postcodes only tagged postal_code on an area)."""
    non_geographic = read_non_geographic()

    with open(postcode_points_file) as fp:
        features = json.load(fp)["features"]
    points = defaultdict(list)
    for f in features:
        p = f["properties"]
        code = (p.get("addr:postcode") or "").strip()
        if code and code not in non_geographic:
            points[code].append((float(p["lon"]), float(p["lat"])))

    locations = {}
    for code, coords in points.items():
        mx = sum(x for x, _ in coords) / len(coords)
        my = sum(y for _, y in coords) / len(coords)
        x, y = min(coords, key=lambda c: (c[0] - mx) ** 2 + (c[1] - my) ** 2)
        locations[code] = {"lon": x, "lat": y, "precision": "point"}

    with open(postcode_areas_file) as fp:
        for f in json.load(fp)["features"]:
            code = f["properties"]["area"]
            if code in locations or code in non_geographic:
                continue
            centre = shape(f["geometry"]).representative_point()
            locations[code] = {"lon": centre.x, "lat": centre.y, "precision": "area"}
    return locations


# Postcode boundary levels in the Postcodes report, finest first: (property and file name, label)
BOUNDARY_LEVELS = [("sector_alpha", "sector plus alpha"), ("sector", "sector"), ("district", "district")]
# Levels small enough to give an approximate location (a district covers too much)
APPROX_LEVELS = {"sector_alpha", "sector"}


def read_postcode_boundaries():
    """A point inside each boundary of the Postcodes report, as (lon, lat) by code, by level."""
    boundaries = {}
    for key, _ in BOUNDARY_LEVELS:
        with open(f"{postcodes_dir}postcode_{key}s.geojson") as fp:
            features = json.load(fp)["features"]
        boundaries[key] = {}
        for f in features:
            point = shape(f["geometry"]).representative_point()
            boundaries[key][f["properties"][key]] = (point.x, point.y)
    return boundaries


def closest_boundary(postcode, boundaries):
    """The finest boundary in the Postcodes report that a postcode falls in, e.g. IM2 4D for IM2 4DF,
    as {code, level, label}, or None."""
    district, inward = postcode.split(" ")
    candidates = {"sector_alpha": f"{district} {inward[:2]}", "sector": f"{district} {inward[:1]}", "district": district}
    for key, label in BOUNDARY_LEVELS:
        if candidates[key] in boundaries[key]:
            return {"code": candidates[key], "level": key, "label": label}
    return None


# How far outside a land use area a point can be and still count as in it, in metres. Areas are often drawn to
# the edge of the road, so a point on a road between two of them would otherwise be in neither.
LANDUSE_BUFFER_M = 10

# For distances in metres
to_metres = Transformer.from_crs("EPSG:4326", "EPSG:32630", always_xy=True).transform


class LanduseLookup:
    """The urban land use area a point falls in (the smallest, where they overlap), or if it's in none, the
    nearest within LANDUSE_BUFFER_M."""

    def __init__(self, path):
        with open(path) as fp:
            features = json.load(fp)["features"]
        self.areas = []
        for f in features:
            p = f["properties"]
            landuse = p.get("landuse") or ""
            self.areas.append({
                "geometry": transform(to_metres, shape(f["geometry"])),
                "key": landuse if landuse in LANDUSE else "other",
                "landuse": landuse,
                "name": p.get("name") or "",
            })
        self.tree = STRtree([a["geometry"] for a in self.areas])

    def find(self, lon, lat):
        point = Point(*to_metres(lon, lat))
        hits = [self.areas[i] for i in self.tree.query(point, predicate="within")]
        if hits:
            return min(hits, key=lambda a: a["geometry"].area)
        near = [self.areas[i] for i in self.tree.query(point, predicate="dwithin", distance=LANDUSE_BUFFER_M)]
        return min(near, key=lambda a: a["geometry"].distance(point), default=None)


def district_places():
    """Most common towns and villages in each district's OpenStreetMap addresses."""
    with open(postcode_points_file) as fp:
        features = json.load(fp)["features"]
    places = defaultdict(Counter)
    for f in features:
        p = f["properties"]
        code = (p.get("addr:postcode") or "").strip()
        place = (p.get("addr:city") or "").strip()
        # skip combined values such as "Braddan, Douglas"
        if code and place and "," not in place:
            places[code.split(" ")[0]][place] += 1
    return {d: [n for n, count in c.most_common(TOP_PLACES) if count >= MIN_PLACE_ADDRESSES]
            for d, c in places.items()}


"""
Locations
"""


def locate(companies, locations, landuse):
    """A location for each postcode used by the companies, with its land use, by postcode."""
    located = {}
    for code in sorted({c["postcode"] for c in companies if c["postcode"]}):
        location = locations.get(code)
        if not location:
            continue
        area = landuse.find(location["lon"], location["lat"])
        located[code] = {
            "postcode": code,
            "lat": round(location["lat"], COORD_PRECISION),
            "lon": round(location["lon"], COORD_PRECISION),
            "precision": location["precision"],
            "landuse": area["key"] if area else "none",
            "landuse_label": landuse_label(area),
        }
    return located


def approximate(companies, located, boundaries):
    """An approximate location for each postcode not in OpenStreetMap, in its sector plus alpha or sector,
    by postcode."""
    approx = {}
    for code in sorted({c["postcode"] for c in companies if c["postcode"]}):
        if code in located or code.split(" ")[0] in NON_GEOGRAPHIC_DISTRICTS:
            continue
        closest = closest_boundary(code, boundaries)
        if not closest or closest["level"] not in APPROX_LEVELS:
            continue
        lon, lat = boundaries[closest["level"]][closest["code"]]
        approx[code] = {
            "lat": round(lat, COORD_PRECISION),
            "lon": round(lon, COORD_PRECISION),
            "precision": closest["level"],
            "code": closest["code"],
            "label": f"Approximate: in {closest['code']} ({closest['label']})",
        }
    return approx


def place(items, located, landuse):
    """Sets each item's place, its key in the locations: its address or street where that's found in OpenStreetMap,
    adding it to located, or else its postcode. Those with no postcode are found by the town or village they name."""
    locator = address_locator()
    for item in items:
        code = item["place"] = item["postcode"]
        if code.split(" ")[0] in NON_GEOGRAPHIC_DISTRICTS and code not in located:
            continue
        found = locator.find(item["address"], code)
        if not found:
            continue
        item["place"] = found["key"]
        if found["key"] not in located:
            area = landuse.find(found["lon"], found["lat"])
            located[found["key"]] = {
                "lat": round(found["lat"], COORD_PRECISION),
                "lon": round(found["lon"], COORD_PRECISION),
                "precision": found["precision"],
                "landuse": area["key"] if area else "none",
                "landuse_label": landuse_label(area),
                "name": found["name"],
            }


def postcode_unmatched(item, located):
    """Whether an item has a postcode that should be in OpenStreetMap but isn't, wherever the item is placed."""
    return bool(item["postcode"]) and item["postcode"] not in located and \
        item["district"] not in NON_GEOGRAPHIC_DISTRICTS


def location_data(items, located, approx):
    """The locations of the items, for the pages, as {place: [lat, lon, precision, land use key, land use label, and
    the name of the address or street, or for an approximate location the code of the boundary it's in]}."""
    places = {item["place"] for item in items}
    data = {}
    for key in sorted(places & set(located)):
        l = located[key]
        data[key] = [l["lat"], l["lon"], l["precision"], l["landuse"], l["landuse_label"]]
        if l.get("name"):
            data[key].append(l["name"])
    for key in sorted(places & set(approx)):
        l = approx[key]
        data[key] = [l["lat"], l["lon"], l["precision"], APPROX, l["label"], l["code"]]
    return data


def place_column(item):
    """The end of an item's row in the data files: its place, left out where that's its postcode."""
    return [item["place"]] if item["place"] != item["postcode"] else []


def landuse_label(area):
    if not area:
        return LANDUSE["none"]
    label = LANDUSE[area["key"]] if area["key"] != "other" else area["landuse"].replace("_", " ").capitalize()
    return f"{label}: {area['name']}" if area["name"] else label


def location_status(company, located):
    """Where a company sits: address / street / point / area (on the map), non-geographic, unmatched or no postcode."""
    if company["place"] in located:
        return located[company["place"]]["precision"]
    if not company["postcode"]:
        return "no-postcode"
    if company["district"] in NON_GEOGRAPHIC_DISTRICTS:
        return "non-geographic"
    return "unmatched"


"""
Summary
"""


def district_sort_key(district):
    if not district:
        return (2, 0)
    number = int(district[2:])
    return (1 if district in NON_GEOGRAPHIC_DISTRICTS else 0, number)


def summarise(companies, located, approx, places, boundaries):
    years = sorted({c["date"].year for c in companies})
    latest = max(c["date"] for c in companies)
    recent_from = latest - timedelta(days=RECENT_DAYS - 1)

    by_district = defaultdict(Counter)
    by_type = defaultdict(Counter)
    by_landuse = defaultdict(Counter)
    by_month = Counter()
    statuses = Counter()
    postcodes = defaultdict(list)
    unmatched = defaultdict(list)

    for c in companies:
        year = c["date"].year
        status = location_status(c, located)
        statuses[status] += 1
        by_district[c["district"]][year] += 1
        by_type[c["type"]][year] += 1
        by_month[c["date"].strftime("%Y-%m")] += 1
        if c["place"] in located:
            by_landuse[located[c["place"]]["landuse"]][year] += 1
        if c["postcode"] in located:
            postcodes[c["postcode"]].append(c)
        if postcode_unmatched(c, located):
            unmatched[c["postcode"]].append(c)

    def row(counts):
        return {"years": [counts[y] for y in years], "total": sum(counts.values())}

    districts = [
        dict(row(by_district[d]), district=d or "No postcode",
             places=["Non-geographic (PO boxes and large users)"] if d in NON_GEOGRAPHIC_DISTRICTS else places.get(d, []))
        for d in sorted(by_district, key=district_sort_key)
    ]
    types = [dict(row(counts), type=t) for t, counts in sorted(by_type.items(), key=lambda i: -sum(i[1].values()))]
    landuses = [dict(row(by_landuse[k]), key=k, label=label) for k, label in LANDUSE.items() if by_landuse[k]]

    # every month from the first registration to the latest, including any with none
    months = []
    month = companies[-1]["date"].replace(day=1)
    while month <= latest:
        key = month.strftime("%Y-%m")
        months.append({"month": key, "label": month.strftime("%b %Y"), "count": by_month[key]})
        month = (month + timedelta(days=32)).replace(day=1)

    busiest = []
    for code, items in sorted(postcodes.items(), key=lambda i: (-len(i[1]), i[0]))[:TOP_POSTCODES]:
        address = Counter(c["address"] for c in items).most_common(1)[0][0]
        busiest.append({"postcode": code, "count": len(items), "address": address,
                        "landuse": located[code]["landuse"], "landuse_label": located[code]["landuse_label"]})

    missing = [
        {"postcode": code, "count": len(items), "address": Counter(c["address"] for c in items).most_common(1)[0][0],
         "closest": closest_boundary(code, boundaries)}
        for code, items in sorted(unmatched.items(), key=lambda i: (-len(i[1]), i[0]))
    ]

    return {
        "total": len(companies),
        "years": years,
        "year_totals": [sum(c["date"].year == y for c in companies) for y in years],
        "latest": latest.isoformat(),
        "recent_from": recent_from.isoformat(),
        "recent": sum(c["date"] >= recent_from for c in companies),
        "mapped_address": statuses["address"],
        "mapped_street": statuses["street"],
        "mapped_postcode": statuses["point"] + statuses["area"],
        "non_geographic": statuses["non-geographic"],
        "unmatched": sum(len(items) for items in unmatched.values()),
        "unmatched_postcodes": len(unmatched),
        "approximate": sum(c["place"] in approx for c in companies),
        "no_postcode": statuses["no-postcode"],
        "districts": districts,
        "types": types,
        "landuses": landuses,
        "months": months,
        "busiest": busiest,
        "missing": missing,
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

SOURCES = f"""<p class="muted">Sources: the <a href="../../data/gov.im/companies/">Companies Registry dataset</a>
      (live companies, business names, foundations and partnerships, by their incorporation or registration date;
      those since dissolved or struck off are not included, and the index is built by searching the registry, so
      a few may be missing), and the OpenStreetMap <a href="../../data/openstreetmap/outputs/postcodes/">postcodes</a>
      and <a href="../../data/openstreetmap/outputs/urban-landuse/">urban land use</a> datasets. Companies are placed
      at their registered address or on its street where that can be found in OpenStreetMap, or else at its postcode.
      The registered address is often a corporate service provider's office rather than where the business operates.</p>"""

NAV = """<p class="tabs-links"><a href="index.html">Map</a> · <a href="list.html">All companies</a> ·
      <a href="summary.html">Summary by year and district</a></p>"""


def plural(n, word):
    if n == 1:
        return f"{n:,} {word}"
    return f"{n:,} {word[:-1] + 'ies' if word.endswith('y') else word + 's'}"


def years_text(summary):
    parts = [f"{n:,} in {y}" for y, n in zip(summary["years"], summary["year_totals"])]
    return ", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]


def stats_text(summary):
    return (f"{summary['total']:,} live companies and business names registered since {FIRST_YEAR} "
            f"({years_text(summary)}, to {format_date(summary['latest'])}); "
            f"{summary['recent']:,} in the latest {RECENT_DAYS} days.")


def map_stats_text(summary):
    return (f"{summary['mapped_address']:,} are on the map at their registered address, "
            f"{summary['mapped_street']:,} on its street, {summary['mapped_postcode']:,} at its postcode and "
            f"{summary['approximate']:,} at an approximate location in the postcode's sector; "
            f"{summary['non_geographic']:,} have a non-geographic postcode, so aren't on it.")


def json_script(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def write_data(output_dir, summary, companies, located, approx):
    """data.js, and a data-<year>.js for each year with its companies and their postcodes' locations."""
    types = sorted({c["type"] for c in companies})
    type_index = {t: i for i, t in enumerate(types)}

    files = {}
    for year in summary["years"]:
        items = [c for c in companies if c["date"].year == year]
        data = {
            "locations": location_data(items, located, approx),
            # [name, number, ISO date, type index, postcode, registry id or URL, address, place if not the postcode]
            "companies": [
                [c["name"], c["number"], c["date"].isoformat(), type_index[c["type"]], c["postcode"],
                 c["url"][len(COMPANY_URL):] if c["url"].startswith(COMPANY_URL) else c["url"], c["address"],
                 *place_column(c)]
                for c in items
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
        "company_url": COMPANY_URL,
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
    return HEAD.format(title=page_title(SHORT_TITLE), extra=extra) + f"""
<body class="map-page">
  {map_header(TITLE,
               f'''<p>{html.escape(stats_text(summary))} {html.escape(map_stats_text(summary))}</p>
      <p class="narrow-only muted">{html.escape(MAP_NOTE)}</p>
      <p><a href="list.html">Table of all companies</a> · <a href="summary.html">Summary by year and district</a></p>''')}
  <div class="layout">
    <aside class="cr-aside">
      <div class="tabs cr-tabs" id="periods" role="tablist" aria-label="Registered"></div>
      <div class="legend" id="legend"></div>
      <div class="cr-controls">
        <select id="type" aria-label="Type of registration"><option value="">All types</option></select>
        <select id="sort" aria-label="Sort">
          <option value="newest">Newest first</option>
          <option value="oldest">Oldest first</option>
          <option value="az">A to Z</option>
          <option value="za">Z to A</option>
        </select>
        <input type="search" id="filter" placeholder="Filter by name, number, postcode or address">
      </div>
      <p class="muted cr-count" id="count"></p>
      <ul id="companies" class="items cr-items"></ul>
    </aside>
    <div id="map"></div>
  </div>
  {page_footer(updated)}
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
    return HEAD.format(title=page_title(f"{SHORT_TITLE}: all companies"), extra="") + f"""
<body>
  {site_header()}
  <main class="page wide">
    {breadcrumbs(SHORT_TITLE)}
    <h1>{TITLE}</h1>
    <p>{e(stats_text(summary))}</p>
    {NAV}
    {SOURCES}

    <div class="tabs cr-tabs cr-page-tabs" id="periods" role="tablist" aria-label="Registered"></div>
    <div class="cr-controls cr-table-controls">
      <input type="search" id="filter" placeholder="Filter by name, number, postcode or address">
      <select id="type" aria-label="Type of registration"><option value="">All types</option>{type_options}</select>
      <span class="muted" id="count"></span>
    </div>
    <p class="muted">Click a column heading to sort by it.</p>
    <table class="cr-table sortable" id="companies">
      <thead><tr><th data-key="date" aria-sort="descending">Registered</th><th data-key="name">Name</th>
        <th data-key="number">Number</th><th data-key="type">Type</th><th data-key="postcode">Postcode</th>
        <th data-key="district">District</th><th data-key="landuse">Land use</th>
        <th data-key="address">Registered address</th></tr></thead>
      <tbody></tbody>
    </table>
  </main>
  {page_footer(updated)}
  <script src="data.js"></script>
  <script src="../assets/hash.js"></script>
  <script src="years.js"></script>
  <script src="list.js"></script>
</body>
</html>
"""


def year_cells(row):
    return "".join(f'<td class="num">{n:,}</td>' for n in row["years"]) + f'<td class="num"><strong>{row["total"]:,}</strong></td>'


def year_headers(summary, latest):
    cells = []
    for y in summary["years"]:
        partial = f' <span class="muted">to {latest.day} {latest:%b}</span>' if y == latest.year and (latest.month, latest.day) != (12, 31) else ""
        cells.append(f'<th class="num">{y}{partial}</th>')
    return "".join(cells) + '<th class="num">Total</th>'


"""
Non-geographic postcodes
"""

# Groups of companies listed for each non-geographic postcode, and the least companies a group needs
MIN_GROUP_COMPANIES = 2


def non_geographic_groups(companies, locations):
    """Live companies with a non-geographic postcode, grouped by postcode and building (the address without its
    PO Box), with the geographic postcode other companies at the same building give, to help map them.

    Most IM99 postcodes are PO Boxes at a corporate service provider's office, so belong to one building,
    though some (such as a PO Box that has moved) turn up at several."""
    recent = {c["number"] for c in companies}
    groups = {}
    geographic = defaultdict(Counter)

    for path in (companies_file, companies_non_live_file):
        with open(path, newline="") as fp:
            for row in csv.DictReader(fp):
                address = (row["Registered Address"] or "").strip()
                postcode = address_postcode(address)
                if not postcode:
                    continue
                building = building_address(address)
                key = address_key(building)
                if postcode.split(" ")[0] not in NON_GEOGRAPHIC_DISTRICTS:
                    if key:
                        geographic[key][postcode] += 1
                    continue
                if path != companies_file:
                    continue
                group = groups.setdefault((postcode, key), {
                    "postcode": postcode, "key": key, "variants": Counter(), "live": 0, "recent": 0})
                group["variants"][building] += 1
                group["live"] += 1
                group["recent"] += row["Number"] in recent

    merged = merge_similar(groups.values())
    by_postcode = Counter()
    for g in merged:
        by_postcode[g["postcode"]] += g["live"]
    # IM99 postcodes mistyped without one of the 9s look like IM9 ones, so aren't evidence of a building
    mistyped = {"IM9 " + g["postcode"].split(" ")[1] for g in merged}

    result = []
    for g in merged:
        if g["live"] < MIN_GROUP_COMPANIES and not g["recent"]:
            continue
        # the same building with a geographic postcode, under any of the ways its address is written
        found = Counter()
        for key in g["keys"]:
            found.update(geographic.get(key, Counter()))
        candidates = [(code, n) for code, n in found.most_common() if code not in mistyped]
        suggestion = None
        if candidates:
            code, n = candidates[0]
            location = locations.get(code)
            suggestion = {"postcode": code, "companies": n,
                          "lat": round(location["lat"], COORD_PRECISION) if location else None,
                          "lon": round(location["lon"], COORD_PRECISION) if location else None}
        mapped = locations.get(g["postcode"])
        result.append({
            "postcode": g["postcode"],
            "address": g["variants"].most_common(1)[0][0] or "(PO Box only)",
            "live": g["live"],
            "recent": g["recent"],
            "in_osm": {"lat": round(mapped["lat"], COORD_PRECISION), "lon": round(mapped["lon"], COORD_PRECISION)}
            if mapped else None,
            "suggestion": suggestion,
        })
    result.sort(key=lambda g: (-by_postcode[g["postcode"]], g["postcode"], -g["live"]))
    return result


# How alike two addresses need to be (difflib ratio of their keys) to count as the same building
SIMILAR_ADDRESS = 0.85


def merge_similar(groups):
    """Groups with the same postcode whose addresses are the same building written differently (a typo, or
    one inside the other, such as "10a Prospect Hill" in "Level 6, 10A Prospect Hill"), merged into the
    biggest."""
    merged = []
    for g in sorted(groups, key=lambda g: -g["live"]):
        target = next((m for m in merged if m["postcode"] == g["postcode"] and similar_keys(m["key"], g["key"])), None)
        if target:
            target["variants"].update(g["variants"])
            target["live"] += g["live"]
            target["recent"] += g["recent"]
            target["keys"].add(g["key"])
        else:
            merged.append(dict(g, variants=Counter(g["variants"]), keys={g["key"]}))
    return merged


def similar_keys(a, b):
    if not a or not b:
        return a == b
    return a in b or b in a or difflib.SequenceMatcher(None, a, b).ratio() >= SIMILAR_ADDRESS


def osm_map_url(lat, lon, zoom=19):
    return f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map={zoom}/{lat}/{lon}"


def non_geographic_rows(groups):
    e = html.escape
    rows = []
    for g in groups:
        if g["in_osm"]:
            where = f'<a href="{osm_map_url(g["in_osm"]["lat"], g["in_osm"]["lon"])}">Already in OpenStreetMap</a>'
        elif g["suggestion"]:
            sug = g["suggestion"]
            code = sug["postcode"]
            where = (f'<a href="../postcodes/index.html#{code.replace(" ", "%20")}">{e(code)}</a> '
                     f'<span class="muted">{plural(sug["companies"], "company")}</span>')
            if sug["lat"] is not None:
                where += (f'<br><a href="https://www.openstreetmap.org/edit#map=19/{sug["lat"]}/{sug["lon"]}">'
                          f'Edit there in OpenStreetMap</a>')
            else:
                where += '<br><span class="muted">not in OpenStreetMap either</span>'
        else:
            where = '<span class="muted">none found</span>'
        query = f'{g["address"]}, Isle of Man'.replace(" ", "+")
        search = (f'<a href="https://www.openstreetmap.org/search?query={html.escape(query)}">Search</a>'
                  if not g["address"].startswith("(") else "")
        rows.append(f'      <tr><td>{e(g["postcode"])}</td><td>{e(g["address"])}</td>'
                    f'<td class="num">{g["recent"]:,}</td><td class="num">{g["live"]:,}</td>'
                    f'<td>{where}</td><td>{search}</td></tr>')
    return "\n".join(rows)


def closest_link(closest):
    if not closest:
        return ""
    code = closest["code"]
    return (f'<a href="../postcodes/index.html#{code.replace(" ", "%20")}">{html.escape(code)}</a> '
            f'<span class="muted">{html.escape(closest["label"])}</span>')


def places_cell(district):
    text = html.escape(" · ".join(district["places"]))
    if district["district"] in NON_GEOGRAPHIC_DISTRICTS:
        return f'<a href="#non-geographic">{text}</a>'
    return text


def summary_html(summary, updated):
    e = html.escape
    latest = datetime.fromisoformat(summary["latest"])
    years_head = year_headers(summary, latest)
    totals = {"years": summary["year_totals"], "total": summary["total"]}

    district_rows = "\n".join(
        f'      <tr><td><strong>{e(d["district"])}</strong></td>{year_cells(d)}'
        f'<td class="muted">{places_cell(d)}</td></tr>'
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

    busiest_rows = "\n".join(
        f'      <tr><td>{e(p["postcode"])}</td><td class="num">{p["count"]:,}</td><td>{e(p["address"])}</td>'
        f'<td><span class="dot lu-{p["landuse"]}"></span>{e(p["landuse_label"])}</td></tr>'
        for p in summary["busiest"]
    )
    missing_rows = "\n".join(
        f'      <tr><td>{e(p["postcode"])}</td><td class="num">{p["count"]:,}</td><td>{closest_link(p["closest"])}</td>'
        f'<td>{e(p["address"])}</td></tr>'
        for p in summary["missing"]
    )
    mapped_landuse = sum(l["total"] for l in summary["landuses"])

    return HEAD.format(title=page_title(f"{SHORT_TITLE}: summary"), extra="") + f"""
<body>
  {site_header()}
  <main class="page wide">
    {breadcrumbs(SHORT_TITLE)}
    <h1>{TITLE}</h1>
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
    <p class="muted">District: the postcode district of the registered address. Main places: the most common
      towns and villages (<code>addr:city</code>) in the district's OpenStreetMap addresses.</p>

    <h2>By type of registration</h2>
    <table class="cr-summary">
      <thead><tr><th>Type</th>{years_head}</tr></thead>
      <tbody>
{type_rows}
      </tbody>
      <tfoot><tr><th>Total</th>{year_cells(totals)}</tr></tfoot>
    </table>

    <h2>By land use</h2>
    <table class="cr-summary">
      <thead><tr><th>Land use</th>{years_head}</tr></thead>
      <tbody>
{landuse_rows}
      </tbody>
    </table>
    <p class="muted">For the {mapped_landuse:,} companies on the map: the OpenStreetMap urban land use area
      (<code>landuse=*</code>) that their point on the map falls in, or is within {LANDUSE_BUFFER_M} m of
      (such as on a road beside it).</p>

    <h2>By month</h2>
    <table class="cr-summary cr-months">
      <thead><tr><th>Month</th><th class="num">Registered</th><th></th></tr></thead>
      <tbody>
{month_rows}
      </tbody>
    </table>

    <h2>Busiest registered postcodes</h2>
    <p>The {len(summary['busiest'])} postcodes with the most new registrations on the map, mostly the offices of
      corporate service providers, accountants and lawyers.</p>
    <table class="cr-summary">
      <thead><tr><th>Postcode</th><th class="num">Companies</th><th>Most common registered address</th>
        <th>Land use</th></tr></thead>
      <tbody>
{busiest_rows}
      </tbody>
    </table>

    <h2>Postcodes not in OpenStreetMap</h2>
    <p>{plural(summary['unmatched_postcodes'], 'postcode')} used by {plural(summary['unmatched'], 'company')}
      registered since {FIRST_YEAR} have no address or area in OpenStreetMap, so where the
      address or its street can't be found either, those companies are shown on the map only at an approximate
      location, inside the nearest mapped boundary below (unless that's the whole district).
      Some are typing mistakes in the registered address; others are addresses still to be mapped. Nearest mapped
      links to the smallest area around the postcode that the <a href="../postcodes/index.html">Postcodes report</a>
      has a boundary for: its sector plus alpha (IM2 4D for IM2 4DF), sector (IM2 4) or district (IM2).</p>
    <table class="cr-summary">
      <thead><tr><th>Postcode</th><th class="num">Companies</th><th>Nearest mapped</th>
        <th>Most common registered address</th></tr></thead>
      <tbody>
{missing_rows}
      </tbody>
    </table>

    <h2 id="non-geographic">Non-geographic (IM99) postcodes</h2>
    <p>IM99 postcodes are meant to be non-geographic, mostly PO Boxes, so they are left off the map. But most
      belong to one office, often a corporate service provider's, so could be mapped as an address there. These
      are the buildings in the registered addresses of live companies with an IM99 postcode (with the PO Box
      taken out), grouped by postcode. Same building elsewhere is the geographic postcode other companies,
      live or dissolved, give for that building: a good clue to where it is, and a link to edit it in
      OpenStreetMap. Buildings with only one company, none registered since {FIRST_YEAR}, are left out.</p>
    <table class="cr-summary cr-im99">
      <thead><tr><th>Postcode</th><th>Building</th><th class="num">Since {FIRST_YEAR}</th>
        <th class="num">All live</th><th>Same building elsewhere</th><th>Find</th></tr></thead>
      <tbody>
{non_geographic_rows(summary["non_geographic_groups"])}
      </tbody>
    </table>
  </main>
  {page_footer(updated)}
</body>
</html>
"""
