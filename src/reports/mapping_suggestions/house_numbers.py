import re
from collections import Counter, defaultdict
from functools import lru_cache
from shapely.ops import transform
from src.addressing import companies_dir, known_names, name_key, planning_dir, read_rows, tokens
from src.reports.mapping_suggestions.address_postcodes import land_transaction_parts, street_number_only
from src.reports.mapping_suggestions.metres import LAT_METRES, LON_METRES

"""
House numbers and names known along each street, from the addresses of companies, planning applications and land
transactions, for the task to add house numbers (buildings.py)

An address is on the street with its street name (any name of the street) that's near its postcode, or near the town or
locality it names if it has no postcode: the same limits as for finding addresses on a map (address_locations.py). One
that could be on more than one street of that name isn't used. Where no street on the Island has the name, one spelt nearly
the same (as in street_names.py) that's near the postcode is used, as either could be misspelt: Sunningdale Drive.

The records only have some of a street's numbers, so what they show is the least there are. Only the ends of a range
(1-32) are counted. Plot numbers, and numbers far higher than the buildings along the street could need (ManxMan 888,
Kissacks Lane), are left out.
"""

SOURCES = [
    ("Company address", companies_dir + "addressing/addresses.csv"),
    ("Planning application", planning_dir + "outputs/addressing/addresses.csv"),
    ("Land transaction", "data/gov.im/land-transactions/outputs/addressing/addresses.csv"),
]

# The highest number believed on a street: this many for each building near it, or MIN_HIGHEST if that's more
NUMBERS_PER_BUILDING = 10
MIN_HIGHEST = 100
# How near a street has to be to the town or locality in an address with no postcode (metres)
PLACE_METRES = 300
# If no more numbers than this are known, they're listed
MAX_LISTED = 4

# Descriptions rather than names of houses (Land At Rock View, Former Post Office, Garage 2, Field 414234)
NOT_NAME_RE = re.compile(r"\d|&|\b(?:and|land|fields?|plots?|site|parcel|garages?|car park|units?|former|adjacent|adjoining|"
                         r"abutting|opposite|rear|between|corner|off|part|floor|flats?|apartments?|garden|yard|store|"
                         r"workshop|office|proposed|new)\b", re.I)


def read_addresses():
    """Every address with a street, as (source, address, its parts)"""
    for source, path in SOURCES:
        for row in read_rows(path):
            if not row["Street_Name"]:
                continue
            if row.get("Address"):
                address, parts = row["Address"], street_number_only(row, row["Address"])
            else:
                street = " ".join(v for v in (row["House_Number"], row["Street_Name"]) if v)
                address = ", ".join(v for v in (row["SubUnit_Name"], row["House_Name"], street, row["Locality"],
                                                row["Town"], row["Postcode"]) if v)
                parts = land_transaction_parts(row, address)
            yield source, re.sub(r",?\s*Isle of Man\b", "", address, flags=re.I), parts


def known_on_streets(streets):
    """streets: [(names as words, line in tag_checks metres)], every street on the Island, so an address isn't put on
    the wrong one of two with the same name. Returns {index: [(source, address, parts)]}."""
    # these import this package, or this file
    from src.reports.address_locations import address_locator, key_of, to_metres
    from src.reports.mapping_suggestions.street_names import nearly_same
    locator = address_locator()

    lines, by_name = [], defaultdict(list)
    for i, (names, line) in enumerate(streets):
        lines.append(transform(lambda x, y: to_metres(x / LON_METRES, y / LAT_METRES), line))
        for name in names:
            by_name[name].append(i)

    @lru_cache(maxsize=None)
    def similar(name):
        if name_key(name) in known_names().places:
            return []  # Ballakilley isn't Ballakillowey
        return sorted({i for words, found in by_name.items() if nearly_same(name, " ".join(words)) for i in found})

    def street_of(parts):
        words = tuple(tokens(parts["Street_Name"]))
        named = by_name.get(words) or (similar(" ".join(words)) if parts["Postcode"] else [])
        if not named:
            return None
        if parts["Postcode"]:
            limits, exact = locator.limits(parts["Postcode"])
        else:
            areas = [locator.places.get(key_of(parts[k])) for k in ("Town", "Locality") if parts[k]]
            limits, exact = [(area, PLACE_METRES, False) for area in areas if area is not None][:1], None
        for around, metres, only_match in limits:
            if only_match and len(named) > 1:
                continue
            near = [i for i in named if lines[i].dwithin(around, metres)]
            if near and exact:
                return min(near, key=lambda i: lines[i].distance(exact))
            if near:
                return near[0] if len(near) == 1 else None
        return None

    known = defaultdict(list)
    for source, address, parts in read_addresses():
        i = street_of(parts)
        if i is not None:
            known[i].append((source, address, parts))
    return known


def numbers_in(text):
    """The numbers in a house number, without any letters: 6 & 8A -> 6, 8; 1-32 -> 1, 32"""
    return [] if re.search(r"\bplots?\b", text, re.I) else [int(n) for n in re.findall(r"\d+", text) if int(n)]


def summarise(records, mapped, buildings):
    """({number: record it's from, or None if it's only in OpenStreetMap}, [house names, those in most records first]) for a
    street, given its records, the house numbers mapped on it and how many buildings are near it"""
    highest = max(MIN_HIGHEST, NUMBERS_PER_BUILDING * buildings)
    numbers = {n: None for text in mapped for n in numbers_in(text)}
    names = defaultdict(list)
    for record in records:
        parts = record[2]
        found = [n for n in numbers_in(parts["House_Number"]) if n <= highest]
        for n in found:
            numbers[n] = numbers.get(n) or record
        name = parts["House_Name"].strip(" ,'\"")
        if not parts["House_Number"] and name and "," not in name and not NOT_NAME_RE.search(name):
            names["".join(tokens(name))].append(name)
    # as it's most often written, but in capitals only if it always is
    written = {key: min(set(v), key=lambda n: (n.isupper(), -v.count(n), n)) for key, v in names.items()}
    return numbers, [written[key] for key in sorted(names, key=lambda k: (-len(names[k]), k))]


def usual_spelling(records, names):
    """The name most of the records have for a street, if it isn't one of its names"""
    spellings = Counter(tuple(tokens(parts["Street_Name"])) for _, _, parts in records)
    if not spellings:
        return ""
    usual, count = min(spellings.items(), key=lambda s: (-s[1], s[0]))
    if usual in names or count * 2 <= len(records):
        return ""
    written = Counter(" ".join(parts["Street_Name"].split()) for _, _, parts in records
                      if tuple(tokens(parts["Street_Name"])) == usual)
    return min(written, key=lambda n: (n.isupper(), -written[n], n))


def numbers_text(numbers):
    """Numbered up to at least 47: 13 odd numbers known (1 to 47) and 11 even (2 to 36)."""
    known = sorted(numbers)
    if len(known) == 1:
        return f"Number {known[0]} is the only one known."
    text = f"Numbered up to at least {known[-1]}"
    if len(known) <= MAX_LISTED:
        return f"{text}: {', '.join(map(str, known[:-1]))} and {known[-1]} are known."
    sides = []
    for label, side in (("odd", [n for n in known if n % 2]), ("even", [n for n in known if not n % 2])):
        if side:
            span = f"{side[0]} to {side[-1]}" if len(side) > 1 else str(side[0])
            sides.append(f"{len(side)} {label} ({span})")
    only = "" if len(sides) == 2 else ", and none on the other side"
    return f"{text}: {len(known)} numbers known, {' and '.join(sides)}{only}."


def highest_evidence(numbers):
    """The record with the highest number, to check it"""
    record = numbers[max(numbers)]
    if not record:
        return {}
    source, address, _ = record
    return {"evidence_count": 1, "evidence": [{"source": source, "text": f"Number {max(numbers)}", "address": address,
                                               "url": ""}]}
