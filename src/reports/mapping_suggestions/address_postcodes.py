import re
import csv
import glob
import json
import math
from datetime import datetime
from functools import lru_cache
from collections import defaultdict
from src.addressing import FIELDS, parse_address, parse_postcode, read_rows, tokens
from src.helpers import log

"""
Postcodes for OpenStreetMap addresses, from addresses seen in other datasets

Land transaction addresses, Companies Registry registered addresses and planning application addresses
usually have a postcode. Where the rest of such an address can be tied to an address in OpenStreetMap that has
no addr:postcode yet, the postcode can be added to it, with a source:addr:postcode naming the dataset.

Matching an address:

  1. Addresses are already split into house number, house name, street, locality and so on: the land transactions
     come that way, and the others are split by src/addressing.py, in their outputs/addressing folders.
  2. The street, and failing that the locality, town and parish, are compared with each addr:street, addr:substreet
     and addr:place in OpenStreetMap, with common abbreviations spelled out (Rd -> road) and street, saint and St
     treated as the same word, so 'ST GEORGES ST' matches 'St George's Street'.
  3. OpenStreetMap addresses without a postcode there with the same house number, or with a house name that's in the
     address's house name or sub-unit, are candidates.
  4. A candidate is only kept near where the postcode is: near OpenStreetMap features that already have
     that postcode, or failing that near ones in the same sector plus alpha (IM2 4D for IM2 4DF) or sector
     (IM2 4). This rules out a street of the same name in another town. How near sets the confidence.
     For a postcode not in OpenStreetMap at all, high confidence is close to others in its sector plus alpha,
     with no dataset giving a different one.
  5. Low and medium confidence go up a level where neighbours agree: at least two of the three nearest other
     addresses on the same street have the same postcode, matched from records of their own (see
     agreeing_neighbours).

Suggestions of a postcode not in OpenStreetMap at all have the flag "new-postcode", whatever their confidence:
adding it puts a new postcode on the map.

Where datasets suggest different postcodes for one OpenStreetMap address, it is listed as a conflict, with
no postcode suggested. Where more than one dataset gives the postcode suggested, source:addr:postcode names the
one listed first in the task's sources.

The same matching finds postcodes in OpenStreetMap that the datasets disagree with (see find_disputed).
"""

addresses_file = "data/openstreetmap/outputs/addresses/addresses.geojson"
postcode_files = [
    "data/openstreetmap/outputs/postcodes/postcodes.geojson",        # addr:postcode
    "data/openstreetmap/outputs/postal_codes/postal_codes.geojson",  # postal_code (on streets and places)
]
non_geographic_file = "data/openstreetmap/sources/corrections/non-geographic-postcodes.csv"

# Districts used for PO boxes and large users, which have no location
NON_GEOGRAPHIC_DISTRICTS = {"IM86", "IM87", "IM99"}

COMPANIES_DIR = "data/gov.im/companies/outputs/"
PLANNING_DIR = "data/gov.im/planning-applications/outputs/"
IDOX_DIR = "data/gov.im/planning-applications/sources/weekly-idox/"
IDOX_URL = "https://pbc.gov.im/online-applications/applicationDetails.do?activeTab=summary&keyVal="
LAND_TRANSACTIONS_FILE = "data/gov.im/land-transactions/outputs/land-transactions.csv"

# Confidence from how far the candidate is from features with the postcode, or failing that with the
# same sector plus alpha or sector (metres), the first that applies. Further away than all of these, the
# match is dropped. "new": only where the postcode isn't in OpenStreetMap at all.
CONFIDENCE = [
    ("high", "sector_alpha", 150, "new"),
    ("high", "postcode", 250),
    ("medium", "postcode", 600),
    ("medium", "sector_alpha", 300),
    ("low", "sector_alpha", 800),
    ("low", "sector", 800),
]

# Neighbours that raise the confidence a level: how many of how many nearest, and how near (metres)
MIN_NEIGHBOURS = 2
NEAREST_NEIGHBOURS = 3
NEIGHBOUR_METRES = 75
# How far along a street to look for addresses the datasets have with its OpenStreetMap postcode (metres)
STREET_METRES = 500
RAISED = {"low": "medium", "medium": "high"}

# Shortest house name (in characters) looked for in an address, so short words don't match by chance
HOUSENAME_MIN_CHARS = 4
# Records listed as evidence for each suggestion (planning applications first, then companies)
MAX_EVIDENCE = 6
# Where datasets give different postcodes for an address, the most common one is suggested if it was seen
# at least this many times as often as all the others together; otherwise the address is a conflict
MAJORITY = 2


def norm_number(value):
    return "".join(tokens(value))


def postcode_parts(postcode):
    """IM2 4DF -> {postcode: IM2 4DF, sector_alpha: IM2 4D, sector: IM2 4}"""
    return {"postcode": postcode, "sector_alpha": postcode[:-1], "sector": postcode[:-2]}


def distance(a, b):
    """Approximate distance in metres between two (lat, lon) points (fine at this scale)."""
    kx = math.cos(math.radians((a[0] + b[0]) / 2))
    return math.hypot(a[0] - b[0], (a[1] - b[1]) * kx) * 111320


"""
Datasets with addresses
"""


@lru_cache(maxsize=None)
def split_addresses(outputs_dir):
    """A dataset's addresses split into their parts, by the text of the address"""
    return {row["Address"]: {k: row[k] for k in FIELDS} for row in read_rows(outputs_dir + "addressing/addresses.csv")}


def address_parts(address, outputs_dir):
    """The parts of an address, split now if it isn't in the dataset yet"""
    address = " ".join(address.split())
    return street_number_only(split_addresses(outputs_dir).get(address) or parse_address(address), address)


def street_number_only(parts, address):
    """The parts with a number that was before the house name rather than the street as part of the name, as it may be a
    flat's: 5 Ellan Veen, College Green isn't 5 College Green"""
    before_name = f" {' '.join(tokens(parts['House_Number'] + ' ' + parts['House_Name']))} "
    if parts["House_Number"] and parts["House_Name"] and before_name in f" {' '.join(tokens(address))} ":
        return {**parts, "House_Number": "", "House_Name": f"{parts['House_Number']} {parts['House_Name']}"}
    return parts


def land_transaction_parts(row, address):
    """The parts of a land transaction's address. Some have the number in with the house name or street (1 Glen Roy
    Cottages, Old Laxey Hill), so are split again from the whole address."""
    if not row["House_Number"] and any(re.match(r"\d", row[k]) for k in ("House_Name", "Street_Name")):
        return street_number_only(parse_address(address), address)
    return {**{k: row[k] for k in FIELDS}, "Postcode": parse_postcode(row["Postcode"])}


def read_land_transactions():
    """One record per address in the land transactions, with the date of its latest transaction. The address
    is put together from its parts in the usual order, so it can be matched like the others."""
    records = {}
    with open(LAND_TRANSACTIONS_FILE, newline="") as fp:
        for row in csv.DictReader(fp):
            row = {k: " ".join((v or "").split()) for k, v in row.items()}
            if not row["Postcode"]:
                continue
            parts = [row["SubUnit_Name"], row["House_Name"],
                     " ".join(v for v in (row["House_Number"], row["Street_Name"]) if v),
                     row["Locality"], row["Town"], row["Postcode"]]
            address = ", ".join(v for v in parts if v)
            when = row["CompletionDate"] or row["MinCompletionDate"] or row["Acquisition_Date"]
            try:
                when = datetime.strptime(when, "%d/%m/%Y").date()
            except ValueError:
                when = None
            key = address.lower()
            if key not in records or (when and (not records[key]["date"] or when > records[key]["date"])):
                records[key] = {"text": f"Completed {when:%d %b %Y}" if when else "Land transaction",
                                "date": when, "url": "", "address": address,
                                "parts": land_transaction_parts(row, address)}
    return list(records.values())


def read_companies(filename):
    records = []
    with open(COMPANIES_DIR + filename, newline="") as fp:
        for row in csv.DictReader(fp):
            address = (row["Registered Address"] or "").strip()
            if not address:
                continue
            records.append({
                "text": row["Name"].strip(),
                "date": row["Inc/Reg Date"],
                "url": row["URL"],
                "address": re.sub(r",?\s*Isle of Man\s*$", "", address, flags=re.I),
                "parts": address_parts(address, COMPANIES_DIR),
            })
    return records


def read_planning_idox():
    """Planning applications in the saved Idox weekly lists, which keep the address apart from the proposal."""
    records = {}
    for path in sorted(glob.glob(IDOX_DIR + "*/*.csv")):
        with open(path, newline="") as fp:
            for row in csv.DictReader(fp):
                address = " ".join((row["Address"] or "").split())
                if not address:
                    continue
                records[row["PA Ref"]] = {
                    "text": row["PA Ref"],
                    "date": row["Received"],
                    "url": IDOX_URL + row["Key Val"] if row.get("Key Val") else "",
                    "address": address.replace(" Isle Of Man", "").replace(" Isle of Man", ""),
                    "parts": address_parts(address, PLANNING_DIR),
                }
    return list(records.values())


# Datasets with addresses, which a task picks from in its options:
#   label   what each record is, in the list of evidence
#   tag     source:addr:postcode for a postcode from this dataset
#   read    function returning its records, each {text, url, address, date, parts}: text and url say what the record
#           is, and parts is the address split into the land transactions' columns
SOURCES = {
    "land-transactions": {
        "label": "Land transaction",
        "tag": "Isle of Man Government Land Registry Land Transactions",
        "read": read_land_transactions,
    },
    "planning-idox": {
        "label": "Planning application",
        "tag": "Isle of Man Government Planning Applications",
        "read": read_planning_idox,
    },
    "companies-live": {
        "label": "Company",
        "tag": "Isle of Man Government Companies Registry",
        "read": lambda: read_companies("companies-live.csv"),
    },
    "companies-non-live": {
        "label": "Company (no longer live)",
        "tag": "Isle of Man Government Companies Registry",
        "read": lambda: read_companies("companies-non-live.csv"),
    },
}


"""
OpenStreetMap
"""


def read_non_geographic():
    with open(non_geographic_file, newline="") as fp:
        return {row["postcode"] for row in csv.DictReader(fp)}


def read_osm_addresses():
    with open(addresses_file) as fp:
        return [f["properties"] for f in json.load(fp)["features"]]


def postcode_locations(addresses):
    """Points of OpenStreetMap features with each postcode, sector plus alpha and sector."""
    points = {"postcode": defaultdict(list), "sector_alpha": defaultdict(list), "sector": defaultdict(list)}
    seen = set()
    features = list(addresses)
    for path in postcode_files:
        with open(path) as fp:
            features += [f["properties"] for f in json.load(fp)["features"]]
    for p in features:
        key = (p["osm_type"], p["osm_id"])
        code = (p.get("addr:postcode") or p.get("postal_code") or "").strip().upper()
        if key in seen or not re.match(r"^IM\d{1,2} \d[A-Z]{2}$", code):
            continue
        seen.add(key)
        for level, value in postcode_parts(code).items():
            points[level][value].append((float(p["lat"]), float(p["lon"])))
    return points


def street_index(addresses):
    """OpenStreetMap addresses without a postcode, by the words of their street, substreet or place, as
    (address, whether its house number goes with that street). Where there is a substreet (a terrace on
    a road), the house number is the one on the terrace."""
    index = defaultdict(list)
    for p in addresses:
        if p.get("addr:postcode"):
            continue
        for key in ("addr:street", "addr:substreet", "addr:place"):
            words = tuple(tokens(p.get(key)))
            if words:
                numbered = key == "addr:substreet" or not p.get("addr:substreet")
                index[words].append((p, numbered))
    return index


"""
Matching
"""


def house_numbers(text):
    """The house numbers in an address: 6 & 8 -> 6, 8. A range is only itself (6-8), as its ends often have a
    postcode of their own."""
    return {norm_number(n) for n in re.split(r",|&|\band\b", text, flags=re.I) if n.strip()}


def find_candidates(parts, index):
    """OpenStreetMap addresses (without a postcode) that an address, split into its parts, could be."""
    numbers = house_numbers(parts["House_Number"])
    names = [parts["SubUnit_Name"], parts["House_Name"]]
    # what's the street here may be the name of a building on another one (1 Brewery Court, Bridge Street)
    street_names = names + [f"{parts['House_Number']} {parts['Street_Name']}"]
    places = [p for k in ("Locality", "Town", "Parish") for p in parts[k].split(",")]
    found = {}
    for i, name in enumerate([parts["Street_Name"], *places]):
        # the house number goes with the street, or with a place if there isn't one (5 Abbeylands)
        has_number = i == 0 or not parts["Street_Name"]
        text = " | ".join(" ".join(tokens(n)) for n in (names if i == 0 else street_names))
        for p, numbered in index.get(tuple(tokens(name)), []):
            osm_number = norm_number(p.get("addr:housenumber"))
            osm_name = " ".join(tokens(p.get("addr:housename")))
            if osm_number:
                if not (has_number and numbered and osm_number in numbers):
                    continue
                how = "house number"
            elif len(osm_name) >= HOUSENAME_MIN_CHARS and f" {osm_name} " in f" {text} ":
                how = "house name"
            else:
                continue
            found[(p["osm_type"], p["osm_id"])] = (p, how)
    return list(found.values())


def confidence(point, postcode, locations):
    """(confidence, level, metres) from the nearest feature with the postcode, or None if too far."""
    parts = postcode_parts(postcode)
    nearest = {}
    for level, value in parts.items():
        pts = locations[level].get(value)
        nearest[level] = min(distance(point, q) for q in pts) if pts else None
    for label, level, metres, *only in CONFIDENCE:
        if only == ["new"] and nearest["postcode"] is not None:
            continue
        if nearest[level] is not None and nearest[level] <= metres:
            return label, level, round(nearest[level])
    return None


def street_key(p):
    return " ".join(tokens(p.get("addr:street") or p.get("addr:place") or ""))


def agreeing_neighbours(matched, addresses):
    """
    {key: number of neighbours that agree}, for matched addresses where enough of the nearest ones do to raise the
    confidence.

    matched is {key: (OSM address, postcode, records giving it)}. Neighbours are other addresses on the same street
    within NEIGHBOUR_METRES: those matched to a postcode by a record that isn't one of this address's own (one record
    can match several addresses), and those with a postcode in OpenStreetMap. The nearest ones count, rather than most
    of them, as a street's postcode can change along it.
    """
    streets = defaultdict(list)  # street -> [(house, point, postcode, records or None if from OpenStreetMap)]

    def add(p, postcode, records):
        house = (p.get("addr:housenumber") or "", (p.get("addr:housename") or "").lower())
        if street_key(p) and any(house):
            streets[street_key(p)].append((house, (float(p["lat"]), float(p["lon"])), postcode, records))
        return house

    for p in addresses:
        if p.get("addr:postcode"):
            add(p, p["addr:postcode"], None)
    houses = {key: add(*match) for key, match in matched.items()}

    agreeing = {}
    for key, (p, postcode, records) in matched.items():
        point = (float(p["lat"]), float(p["lon"]))
        near = {}  # (house, postcode) -> metres
        for house, q, code, theirs in streets.get(street_key(p), []):
            if house == houses[key] or not (theirs is None or theirs - records):
                continue
            metres = distance(point, q)
            if metres <= min(NEIGHBOUR_METRES, near.get((house, code), NEIGHBOUR_METRES)):
                near[house, code] = metres
        nearest = sorted(near, key=lambda n: (near[n], n))[:NEAREST_NEIGHBOURS]
        if sum(1 for _, code in nearest if code == postcode) >= MIN_NEIGHBOURS:
            agreeing[key] = sum(1 for _, code in near if code == postcode)
    return agreeing


def house_number(p):
    digits = re.match(r"\d+", p.get("addr:housenumber") or "")
    return int(digits.group()) if digits else 0


def osm_label(p):
    number = p.get("addr:housenumber") or ""
    street = p.get("addr:street") or p.get("addr:place") or ""
    parts = [p.get("addr:unit") and f"Unit {p['addr:unit']}", p.get("addr:housename"),
             " ".join(v for v in (number, p.get("addr:substreet") or "") if v),
             street, p.get("addr:place") if p.get("addr:street") else "", p.get("addr:city") or ""]
    return ", ".join(v for v in parts if v)


def task_datasets(task):
    """The datasets in order of preference, for source:addr:postcode and the evidence"""
    return list(task.get("options", {}).get("sources", SOURCES))


@lru_cache(maxsize=None)
def read_records(dataset):
    return [{**r, "dataset": dataset, "source": SOURCES[dataset]["label"]} for r in SOURCES[dataset]["read"]()]


def match_records(datasets, index, locations):
    """The datasets' addresses matched to those in the index: {key: [{postcode, record, how, confidence}]} and
    {key: OSM address}, with (osm_type, osm_id) keys, and how many addresses had a postcode to check."""
    non_geographic = read_non_geographic()
    matches, osm = defaultdict(list), {}
    checked = 0
    for record in (r for dataset in datasets for r in read_records(dataset)):
        postcode = record["parts"]["Postcode"]
        if not postcode or postcode.split(" ")[0] in NON_GEOGRAPHIC_DISTRICTS or postcode in non_geographic:
            continue
        checked += 1
        for p, how in find_candidates(record["parts"], index):
            conf = confidence((float(p["lat"]), float(p["lon"])), postcode, locations)
            if not conf:
                continue
            key = (p["osm_type"], p["osm_id"])
            osm[key] = p
            matches[key].append({"postcode": postcode, "record": record, "how": how, "confidence": conf})
    return matches, osm, checked


def count_postcodes(matches, osm):
    """How many different records give each postcode (the same company is often listed more than once):
    {key: ([(records, postcode)] with most first, records giving any but the first, whether they conflict)}, and
    those that don't conflict as {key: (OSM address, postcode, records giving it)}."""
    counted, matched = {}, {}
    for key, found in matches.items():
        seen = defaultdict(set)
        for m in found:
            seen[m["postcode"]].add((m["record"]["text"], m["record"]["address"].lower()))
        counts = sorted(((len(v), code) for code, v in seen.items()), reverse=True)
        top_count, top = counts[0]
        others = sum(n for n, _ in counts[1:])
        conflict = bool(others) and top_count < MAJORITY * others
        counted[key] = (counts, others, conflict)
        if not conflict:
            matched[key] = (osm[key], top, seen[top])
    return counted, matched


def evidence(found, top, datasets):
    """One line per record, in the order of the datasets, those giving the suggested postcode first"""
    records = {}
    for m in found:
        records.setdefault((m["record"]["source"], m["record"]["text"], m["record"]["address"].lower()), m)
    found = sorted(records.values(), key=lambda m: (datasets.index(m["record"]["dataset"]),
                                                    m["postcode"] != top, m["record"]["text"]))
    return {
        "evidence_count": len(found),
        "evidence": [{
            "source": m["record"]["source"],
            "text": m["record"]["text"],
            "address": m["record"]["address"],
            "url": m["record"]["url"],
            "value": m["postcode"],
        } for m in found[:MAX_EVIDENCE]],
    }


def find(task):
    """Suggestions to add addr:postcode to OpenStreetMap addresses, from the task's address datasets."""
    datasets = task_datasets(task)
    addresses = read_osm_addresses()
    locations = postcode_locations(addresses)
    matches, osm, checked = match_records(datasets, street_index(addresses), locations)
    counted, matched = count_postcodes(matches, osm)
    neighbours = agreeing_neighbours(matched, addresses)

    suggestions = []
    ranks = {"high": 0, "medium": 1, "low": 2}
    for key, found in matches.items():
        p = osm[key]
        counts, others, conflict = counted[key]
        top_count, top = counts[0]
        if conflict:
            status, tags, new = "conflict", {}, False
            note = "Datasets give different postcodes: " + ", ".join(f"{code} ({n})" for n, code in counts)
        else:
            best = min((m for m in found if m["postcode"] == top), key=lambda m: ranks[m["confidence"][0]])
            label, level, metres = best["confidence"]
            parts = postcode_parts(top)
            new = not locations["postcode"].get(top)
            mapped = f"{top} isn't in OpenStreetMap yet" if new else f"{top} is only in OpenStreetMap further away"
            where = {"postcode": f"{metres} m from a feature with {top}",
                     "sector_alpha": f"{mapped}; {metres} m from one in {parts['sector_alpha']}",
                     "sector": f"{mapped}; {metres} m from one in sector {parts['sector']}",
                     }[level]
            dataset = min((m["record"]["dataset"] for m in found if m["postcode"] == top), key=datasets.index)
            raised = RAISED.get(label) if key in neighbours else None
            if new and others:  # a new postcode is only high confidence if no dataset disagrees
                raised = None if raised == "high" else raised
                label = "medium" if label == "high" else label
            status, tags = label, {"addr:postcode": top, "source:addr:postcode": SOURCES[dataset]["tag"]}
            note = f"Matched on {best['how']}. {where}."
            if raised:
                note += (f" Raised from {label} confidence, as {neighbours[key]} neighbours on "
                         f"{p.get('addr:street') or p.get('addr:place')} have {top} too.")
                status = raised
            if others:
                note += " Also given: " + ", ".join(f"{code} ({n})" for n, code in counts[1:]) + \
                        f", against {top_count} for {top}."
        suggestions.append({
            "elements": [{"type": p["osm_type"], "id": p["osm_id"]}],
            "lat": float(p["lat"]),
            "lon": float(p["lon"]),
            "title": osm_label(p) or f"{p['osm_type']} {p['osm_id']}",
            "status": status,
            **({"flags": ["new-postcode"]} if new else {}),
            "note": note,
            "tags": tags,
            **evidence(found, top, datasets),
        })

    order = {"high": 0, "medium": 1, "low": 2, "conflict": 3}
    suggestions.sort(key=lambda s: (order[s["status"]], not s.get("flags"), s["title"].lower()))
    log(f"  Address postcodes: {checked} addresses with a postcode checked, {len(suggestions)} OpenStreetMap "
        f"addresses matched ({sum(1 for s in suggestions if s['status'] == 'conflict')} with conflicting postcodes)")
    return suggestions


def find_disputed(task):
    """
    Suggestions to check addr:postcode on OpenStreetMap addresses, where the task's address datasets give another.

    One record with another postcode is often old, mistyped or a company's office elsewhere, so they are only
    suggested where neighbours agree: at least two of the three nearest addresses on the street that match a record
    have the datasets' postcode too (see agreeing_neighbours). Postcodes in OpenStreetMap don't count as neighbours
    here, as a whole street can have the same wrong one. Addresses where any record has the OpenStreetMap postcode
    are left out.
    """
    datasets = task_datasets(task)
    addresses = read_osm_addresses()
    locations = postcode_locations(addresses)
    # every address, as if none had a postcode
    index = street_index([{**p, "addr:postcode": "", "current": p.get("addr:postcode") or ""} for p in addresses])
    matches, osm, _ = match_records(datasets, index, locations)
    counted, matched = count_postcodes(matches, osm)
    neighbours = agreeing_neighbours(matched, [])

    streets = defaultdict(list)  # street -> [(point, postcode)], from the datasets
    for p, postcode, _ in matched.values():
        streets[street_key(p)].append(((float(p["lat"]), float(p["lon"])), postcode))

    suggestions = []
    for key, n in neighbours.items():
        p, top, _ = matched[key]
        codes = {c.strip().upper() for c in p["current"].split(";") if c.strip()}
        counts, others, _ = counted[key]
        if not codes or any(code in codes for _, code in counts):
            continue
        point = (float(p["lat"]), float(p["lon"]))
        used = any(code in codes and distance(point, q) <= STREET_METRES for q, code in streets[street_key(p)])
        street = p.get("addr:street") or p.get("addr:place")
        note = (f"The datasets give {top}, as they do for {n} neighbours on {street}. " +
                (f"They have {p['current']} for other addresses on the street, so it may change near here."
                 if used else f"They don't have {p['current']} for any address on this part of the street."))
        if others:
            note += " Also given: " + ", ".join(f"{code} ({c})" for c, code in counts[1:]) + \
                    f", against {counts[0][0]} for {top}."
        dataset = min((m["record"]["dataset"] for m in matches[key] if m["postcode"] == top), key=datasets.index)
        suggestions.append({
            "elements": [{"type": p["osm_type"], "id": p["osm_id"]}],
            "lat": point[0],
            "lon": point[1],
            "title": osm_label(p) or f"{p['osm_type']} {p['osm_id']}",
            "status": "used" if used else "unused",
            "note": note,
            "current": {"addr:postcode": p["current"],
                        **{k: p[k] for k in ("source:addr:postcode", "source:addr", "source") if p.get(k)}},
            "tags": {"addr:postcode": top, "source:addr:postcode": SOURCES[dataset]["tag"]},
            **evidence(matches[key], top, datasets),
            "_sort": (used, street.lower(), house_number(p), key),
        })
    suggestions.sort(key=lambda s: s.pop("_sort"))
    log(f"  Address postcodes to check: {len(suggestions)}")
    return suggestions
