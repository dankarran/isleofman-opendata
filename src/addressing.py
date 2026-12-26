import re
import csv
import glob
import json
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from functools import lru_cache

from src.helpers import log

"""
Addresses split into their parts, for datasets that only have them as one line of text

The Companies Registry and planning applications give an address as a single text. This splits each into the columns the
land transactions have (sub-unit, house number, house name, street, locality, town, postcode and parish), using the
names of places and streets known from OpenStreetMap and the land transactions, and writes them to each dataset's
outputs/addressing folder. The text handling here (tokens, parse_postcode) is shared with the reports.

Reading an address, which works back from the end as that's the most predictable part:

  1. The country, postcode and any PO Box are taken off.
  2. Names of places at the end are taken off. The last is the town, unless it's only the name of a parish (Malew),
     and any before it are the locality.
  3. The street is the known one that's now at the end. Where there's another before it that has the house number
     (9 Ballatessan Meadow, Patrick Road), that's the street and the later one goes in the locality, as in the land
     transactions. A name that isn't known is only taken as a street if a house number or commas show where it starts,
     and Street_Source is blank for it.
  4. A number just before the street is the house number, unless it's a flat, unit or the like. In a description of
     somewhere without an address of its own (Land Adjacent To 5 ...) it stays in the description.
  5. What's left is the sub-unit (Flat 4, First Floor) and the house name.

Names of places and streets are written as they are in the source of the name, so they are the same however an address
was typed. Nothing is guessed from the postcode. Misspelt names are only corrected where they're in the corrections files
(data/gov.im/addressing/corrections), and names that still aren't known are listed in each dataset's addressing/issues.csv,
with the known name each is probably meant to be.
"""

companies_dir = "data/gov.im/companies/outputs/"
planning_dir = "data/gov.im/planning-applications/"
land_addresses_file = "data/gov.im/land-transactions/outputs/addressing/addresses.csv"
osm_outputs = "data/openstreetmap/outputs/"
# Misspelt names, as From and To, and those of towns in the land transactions
corrections_dir = "data/gov.im/addressing/corrections/"
land_towns_corrections_file = "data/gov.im/land-transactions/sources/corrections/towns.csv"

"""
Text
"""

# A postcode in an address. The sector digit is sometimes typed as I or O.
POSTCODE_RE = re.compile(r"\bIM\s*([0-9]{1,2})\s*([0-9IO])\s*([A-Z]{2})\b", re.I)

# Words spelled out before matching. Street, saint and st all become "st".
ABBREVIATIONS = {
    "street": "st", "saint": "st", "str": "st",
    "rd": "road", "ave": "avenue", "av": "avenue", "tce": "terrace", "terr": "terrace",
    "cres": "crescent", "cresc": "crescent", "sq": "square", "prom": "promenade", "dr": "drive",
    "ln": "lane", "cl": "close", "ct": "court", "gdns": "gardens", "gdn": "garden", "pk": "park",
    "pl": "place", "mt": "mount", "est": "estate", "hts": "heights", "bldgs": "buildings",
    "upr": "upper", "lwr": "lower", "nth": "north", "sth": "south", "mkt": "market", "qy": "quay",
}
# A number after one of these is a flat or unit, not the house number
UNIT_WORDS = {"flat", "flats", "unit", "units", "apartment", "apartments", "apt", "suite", "room", "floor",
              "office", "offices", "box", "po", "plot", "plots", "field", "fields", "no"}
# A street match followed by one of these is part of a longer street (2 Berkeley Street Lane)
# (not "st", which is as often the start of the next word: Douglas Road, St Johns)
STREET_TYPES = {"road", "lane", "avenue", "terrace", "crescent", "square", "promenade", "drive", "close",
                "court", "gardens", "place", "way", "walk", "row", "grove", "mews", "quay", "parade", "rise",
                "brow", "meadows", "heights"}

TOKEN_RE = re.compile(r"\d+[a-z]?(?:-\d+[a-z]?)?|[a-z0-9]+")
NUMBER_RE = re.compile(r"^\d+[a-z]?(?:-\d+[a-z]?)?$")
MAX_STREET_WORDS = 8


def tokens(text):
    text = (text or "").lower().replace("&", " and ").replace("'", "").replace("\u2019", "")
    text = re.sub(r"(\d)\s*[\u2013/]\s*(\d)", r"\1-\2", text)  # 5–7, 5/7 -> 5-7
    return [ABBREVIATIONS.get(t, t) for t in TOKEN_RE.findall(text)]


def parse_postcode(text):
    matches = POSTCODE_RE.findall(text or "")
    if not matches:
        return ""
    district, sector, unit = matches[-1]
    sector = sector.upper().replace("I", "1").replace("O", "0")
    return f"IM{district} {sector}{unit.upper()}"


def name_key(text):
    """For comparing names however they're spaced or abbreviated: Glenmaye and Glen Maye, St. Johns and Saint John's"""
    return "".join(tokens(text))


"""
Known places and streets
"""

SETTLEMENTS = {"city", "town", "village", "hamlet"}
SMALLER_PLACES = {"suburb", "neighbourhood", "locality", "estate"}
# A place name only found in the land transactions has to be in this many addresses, as some are mistakes
MIN_PLACE_ADDRESSES = 3
# and a street name without a word such as Road in it in this many, as some are house names
MIN_STREET_ADDRESSES = 2
# Words that end a street's name, besides the usual types
MORE_STREET_TYPES = STREET_TYPES | {"st", "hill", "park", "estate", "view", "green", "bank", "villas"}
NOT_A_NAME_RE = re.compile(r"\d|[&()]|\b(?:and|abutting|adjacent|adjoining|at|allotment|land|lands|near|nr|off|opposite|"
                           r"parcel|part|pathway|plot|private|rear|isle of man)\b", re.I)


# Tags with the names of roads and places, which can have several separated by ";". The first is the main one.
NAME_TAGS = ("name", "name:en", "alt_name", "alt_name:en", "loc_name", "loc_name:en")


def osm_names(p):
    """The names something has in OpenStreetMap, its main one first"""
    names = [name.strip() for k in NAME_TAGS for name in (p.get(k) or "").split(";")]
    return list(dict.fromkeys(name for name in names if name))


class Names:
    """The names of places and streets, by name_key."""

    def __init__(self, land_transactions=True):
        self.parishes, self.towns, self.localities = {}, {}, {}
        self.streets = {}  # key -> (name, where it's from)
        self.add_openstreetmap()
        if land_transactions:
            self.add_land_transactions()
        # somewhere that's also a street is taken as the street, unless it's a settlement or the only place in the address
        self.also_streets = {k: v for k, v in self.localities.items() if k not in self.towns and k in self.streets}
        self.localities = {k: v for k, v in self.localities.items() if k not in self.towns and k not in self.streets}
        self.add_corrections()
        self.places = {**self.parishes, **self.localities, **self.towns}

    def add_corrections(self):
        """Misspelt names, as other keys for the names they should be. A name that's in OpenStreetMap isn't a mistake."""
        for path in (land_towns_corrections_file, corrections_dir + "towns.csv"):
            for wrong, right in read_corrections(path):
                if wrong in self.in_openstreetmap:
                    continue
                kinds = [names for names in (self.towns, self.localities, self.parishes) if right in names]
                if kinds:
                    kinds[0][wrong] = kinds[0][right]
                elif path != land_towns_corrections_file:
                    log("    ", "WARNING: town correction to a name that isn't known:", right)
        for wrong, right in read_corrections(corrections_dir + "streets.csv"):
            if wrong in self.in_openstreetmap:
                continue
            if right in self.streets:
                self.streets[wrong] = self.streets[right]
            else:
                log("    ", "WARNING: street correction to a name that isn't known:", right)
        # streets whose right spelling isn't certain, which are kept as they are, with no source
        for row in read_rows(corrections_dir + "streets.csv"):
            if not row["To"]:
                self.streets.setdefault(name_key(row["From"]), (row["From"], ""))

    def add_openstreetmap(self):
        roads, address_streets = Counter(), Counter()
        for p in read_properties("named-highways"):
            roads.update(osm_names(p))
        for p in read_properties("addresses"):
            address_streets.update({p[k] for k in ("addr:street", "addr:substreet") if p.get(k)})
        # the most common spelling, those of roads first
        for names in (roads, address_streets):
            for name, _ in sorted(names.items(), key=lambda n: (-n[1], n[0])):
                if len(name_key(name)) > 2:
                    self.streets.setdefault(name_key(name), (name, "OpenStreetMap"))
        # some estates are only in the land use areas, as the named places don't have relations
        places = read_properties("named-places") + [p for p in read_properties("urban-landuse")
                                                    if p.get("place") and p.get("name")]
        places.sort(key=lambda p: p["name"])
        # other names (Glenmaye, Tromode Industrial Estate) are written as the main one, and give way to a place that
        # has one as its main name
        for main in (True, False):
            for p in places:
                known = self.towns if p["place"] in SETTLEMENTS else self.localities if p["place"] in SMALLER_PLACES else None
                if known is not None:
                    for name in osm_names(p)[:1] if main else osm_names(p)[1:]:
                        known.setdefault(name_key(name), p["name"])
                        if known is self.towns:
                            known.setdefault(name_key(name + " Village"), p["name"])
        self.in_openstreetmap = {*self.streets, *self.towns, *self.localities}

    def add_land_transactions(self):
        towns, localities, streets = Counter(), Counter(), Counter()
        with open(land_addresses_file, newline="") as fp:
            for row in csv.DictReader(fp):
                if row["Parish"]:
                    self.parishes.setdefault(name_key(row["Parish"]), row["Parish"])
                towns[row["Town"]] += 1
                localities[row["Locality"]] += 1
                streets[row["Street_Name"]] += 1
        for names, known in ((towns, self.towns), (localities, self.localities)):
            for name, count in sorted(names.items(), key=lambda n: (-n[1], n[0])):
                words = tokens(name)
                if count >= MIN_PLACE_ADDRESSES and words and not NOT_A_NAME_RE.search(name) \
                        and words[-1] not in STREET_TYPES | {"st"} and "".join(words) not in self.parishes:
                    known.setdefault("".join(words), name)
        for name, count in sorted(streets.items(), key=lambda n: (-n[1], n[0])):
            words = tokens(name)
            if words and not NOT_A_NAME_RE.search(name) and "".join(words) not in {**self.towns, **self.parishes} \
                    and (count >= MIN_STREET_ADDRESSES or words[-1] in STREET_TYPES | {"st"}):
                self.streets.setdefault("".join(words), (name, "Land transactions"))


def read_corrections(path):
    """[(From, To)] by name_key, without any that are only spaced or abbreviated differently, or are of two places
    (Tromode, Douglas), which are split anyway"""
    pairs = [(name_key(row["From"]), name_key(row["To"])) for row in read_rows(path)
             if row["To"] and "," not in row["From"]]
    return [(wrong, right) for wrong, right in pairs if wrong != right]


def read_properties(dataset):
    with open(f"{osm_outputs}{dataset}/{dataset}.geojson") as fp:
        return [f["properties"] for f in json.load(fp)["features"]]


@lru_cache(maxsize=None)
def known_names():
    return Names()


"""
Splitting an address
"""

FIELDS = ["SubUnit_Name", "House_Number", "House_Name", "Street_Name", "Locality", "Town", "Postcode", "Parish"]
EXTRA_FIELDS = ["PO_Box", "Street_Source"]

# What's left of a postcode at the end that isn't complete or valid: IM3, 1M9 2AX, IM2 3A2
BAD_POSTCODE_RE = re.compile(r"[\s,]+[I1]M\s*(?:\d\w*(?:\s+\w{2,4})?)?[\s,.]*$", re.I)
COUNTRY_RE = re.compile(r"(?:[\s,]*\b(?:Isle\s+of\s+Mans?|IOM)\b[\s,.]*)+$", re.I)
PO_BOX_RE = re.compile(r"\b(?:P\.?\s*O\.?\s*)BOX\s*,?\s*(?:NO\.?\s*)?(\d+\w*)", re.I)
ORDINAL = r"(?:ground|first|second|third|fourth|fifth|sixth|seventh|top|upper|lower|\d+(?:st|nd|rd|th))"
UNIT_VALUE = r"(?:\w*\d[\w./-]*|[a-z]|one|two|three|four|five|six)\b"
UNIT = (rf"(?:(?:(?:part|rear|front|lower|upper)\s+)*{ORDINAL}(?:\s*(?:&|and)\s*{ORDINAL})?\s+floors?(?:\s+(?:flat|office|suite))?"
        rf"(?:\s+(?:flat|office|suite|unit|room)s?\s+{UNIT_VALUE})?|basement(?:\s+flat)?|penthouse|"
        rf"(?:flat|unit|apartment|apt|suite|room|office|level|block|shop|store|studio|garage|floor|hangar)s?\.?\s+(?:no\.?\s*)?"
        rf"{UNIT_VALUE}(?:\s*(?:,|&|and|-|to)\s*\w*\d[\w./]*)*)")
UNITS_RE = re.compile(rf"^{UNIT}(?:[\s,]+{UNIT})*(?=[\s,]|$)", re.I)
UNIT_PART_RE = re.compile(rf"^{UNIT}$", re.I)
# A number before a name ending in one of these is a flat or office in it (8 Beresford House)
BUILDING_WORDS = {"house", "court", "chambers", "buildings", "building", "mansions", "apartments", "flats", "lodge",
                  "centre", "center", "hall", "tower"}
NOT_STREET_WORDS = BUILDING_WORDS | {"cottage", "farm", "farmhouse", "barn", "bungalow"}
# Descriptions of somewhere by what it's near or was, where a number may be a neighbour's or a field's
DESCRIPTION_RE = re.compile(r"^(?:land|lands|plots?|fields?|part|parts|site|sites|area|adjacent|adjoining|opposite|rear|"
                            r"proposed|parcel|garages?|corner|junction|between|off|car\s+park|former\s+site)\b"
                            r"|\b(?:adjacent|adjoining|opposite|rear\s+of|off|next\s+to|junction)\b(?:\s+to)?\s*$", re.I)


class Word:
    """A word of an address as it was typed, with its tokens for matching"""

    def __init__(self, text, part, words):
        self.text, self.part, self.tokens = text, part, words
        self.key = "".join(words)


def split_words(text):
    text = re.sub(r"(\d[A-Za-z]?)\s*[-\u2013/]\s*(\d)", r"\1-\2", text)  # 54 / 58 -> 54-58
    text = re.sub(r"\b(flat|unit|apartment)(\d)", r"\1 \2", text, flags=re.I)  # Flat1 -> Flat 1
    text = re.sub(r"(\d)(?=(?!st\b|nd\b|rd\b|th\b)[A-Za-z]{3})", r"\1 ", text)  # 31Faaie -> 31 Faaie
    words = []
    for part, value in enumerate(text.split(",")):
        for word in value.split():
            found = tokens(word)
            if found:
                words.append(Word(word, part, found))
    return words


def join(words):
    """Words as typed, with commas where they had them"""
    text = ""
    for i, word in enumerate(words):
        if i:
            text += ", " if word.part != words[i - 1].part else " "
        text += word.text
    return tidy(text)


def tidy(text):
    """Capitalised like a name if it was typed in capitals"""
    text = text.strip(" ,.;-")
    if any(c.islower() for c in re.sub(r"\d+(?:st|nd|rd|th)\b", "", text)):
        return text
    text = re.sub(r"[^\W\d_]+(?:['\u2019][^\W\d_]+)?", lambda m: m.group().capitalize(), text)
    return re.sub(r"(\d)(St|Nd|Rd|Th)\b", lambda m: m.group(1) + m.group(2).lower(),
                  re.sub(r"(\d)([a-z])\b", lambda m: m.group(1) + m.group(2).upper(), text))


def known_at_end(words, known):
    """How many of the words at the end are the longest name in known"""
    for length in range(min(len(words), MAX_STREET_WORDS), 0, -1):
        if "".join(w.key for w in words[-length:]) in known:
            return length
    return 0


def number_at_end(words):
    """How many of the words at the end are a house number, or numbers (7 & 8), and not a flat's"""
    if not words or not NUMBER_RE.match(words[-1].key):
        return 0
    count = 1
    while len(words) > count:
        if NUMBER_RE.match(words[-count - 1].key) and words[-count - 1].part != words[-count].part \
                and not unit_before(words[:-count - 1], words[-count - 1]):
            count += 1  # 7, 8 Brisbane Street
        elif len(words) > count + 1 and words[-count - 1].key == "and" and NUMBER_RE.match(words[-count - 2].key):
            count += 2
        else:
            break
    return 0 if unit_before(words[:-count], words[-count]) else count


def unit_before(words, number):
    """Whether the words before a number make it a unit's (Flat 4), other than as the end of a name (Glenside
    Apartments 65 Royal Avenue)"""
    if not words or words[-1].key not in UNIT_WORDS | {"level", "block", "shop", "store", "studio", "garage", "hangar"}:
        return False
    return words[-1].part == number.part and not (
        words[-1].key in ("apartments", "flats", "offices") and len(words) > 1 and words[-2].part == words[-1].part)


@lru_cache(maxsize=None)
def parse_address(text, names=None):
    """An address's parts, as {field: text}, for FIELDS and EXTRA_FIELDS. Those it doesn't have are blank."""
    names = names or known_names()
    found = dict.fromkeys(FIELDS + EXTRA_FIELDS, "")
    text = " ".join((text or "").split())
    found["Postcode"] = parse_postcode(text)
    text = COUNTRY_RE.sub("", POSTCODE_RE.sub(" ", text).strip(" ,."))
    if not found["Postcode"]:
        text = COUNTRY_RE.sub("", BAD_POSTCODE_RE.sub("", text))
    box = PO_BOX_RE.search(text)
    if box:
        found["PO_Box"] = box.group(1)
        text = PO_BOX_RE.sub("", text)
    words = split_words(text)

    words = take_places(words, found, names)
    words = take_street(words, found, names)
    take_building(words, found)
    return found


def take_places(words, found, names):
    localities = []
    commas = bool(words) and words[-1].part > 0
    while words:
        length = known_at_end(words, names.places)
        if not length or known_at_end(words, names.streets) > length:
            break
        before = words[:-length]
        # 5 Abbeylands: a street, or a house with the name of a place
        if number_at_end(before):
            break
        key = "".join(w.key for w in words[-length:])
        # with commas to go by, the end of a house's name (Ballakinnish Bungalow) isn't a place
        if key in names.localities and commas and before and before[-1].part == words[-length].part:
            break
        if key in names.towns and not found["Town"]:
            found["Town"] = names.towns[key]
        elif key in names.parishes and key not in names.towns and not found["Parish"] and not found["Town"]:
            found["Parish"] = names.parishes[key]
        elif names.places[key] not in localities + [found["Town"], found["Parish"]]:
            localities.insert(0, names.places[key])
        words = before
    found["Locality"] = ", ".join(localities)
    return words


def take_street(words, found, names):
    """Sets the street and house number, and returns the words before them"""
    def add_locality(name):
        if name:
            found["Locality"] = ", ".join(v for v in (name, found["Locality"]) if v)

    streets = []  # (name, source), from the end
    rest = words
    while rest:
        length = known_at_end(rest, names.streets)
        if not length:
            break
        street = names.streets["".join(w.key for w in rest[-length:])]
        before = rest[:-length]
        count = number_at_end(before)
        # a terrace or the like on a longer street, but not a house (Mountain View, Beaumont Road) that has the name of
        # a street somewhere else
        # (going by the known name, as the one typed may be misspelt: Lezayre Riad)
        if count or not streets or tokens(street[0])[-1] in STREET_TYPES - BUILDING_WORDS:
            streets.append((street, before, count))
        if count:
            break
        rest = before
    # the same for one that isn't known, where it has a part of its own (Colas Drive, Balthane Industrial Estate)
    if streets and not streets[-1][2] and streets[-1][1] and len({w.part for w in streets[-1][1]}) > 1 \
            and streets[-1][1][-1].tokens[-1] in STREET_TYPES - BUILDING_WORDS:
        street = unknown_street(streets[-1][1], names, add_locality)
        if street:
            streets.append(street)

    if not streets:
        streets = [s for s in [unknown_street(words, names, add_locality)] if s]
        if not streets:
            return words
    # the one with a number, or else the last in the address
    (name, source), before, count = streets[-1]
    if len(streets) > 1:
        add_locality(streets[0][0][0])
    key = name_key(name)
    if key in names.also_streets and not count and not (found["Town"] or found["Parish"] or found["Locality"]):
        found["Locality"] = names.also_streets[key]
        return before
    found["Street_Name"], found["Street_Source"] = name, source
    if count and not DESCRIPTION_RE.search(join(before[:-count])):
        found["House_Number"] = join(before[-count:]).upper().replace("AND", "and")
        return before[:-count]
    return before


def unknown_street(words, names, add_locality):
    """A street that isn't at the end, or isn't one of the known ones, as ((name, where the name is from), words before
    it, how many of them are its number)"""
    parts = [[i for i, w in enumerate(words) if w.part == part] for part in sorted({w.part for w in words}, reverse=True)]

    # a known street, with something that isn't known after it, such as an estate or a misspelt town
    for part in parts[1:]:
        end = part[-1] + 1
        length = known_at_end(words[part[0]:end], names.streets)
        if length:
            add_locality(join(words[end:]))
            before = words[:end - length]
            return names.streets["".join(w.key for w in words[end - length:end])], before, number_at_end(before)

    # words after a house number, or a part of its own that ends in a word like Road
    for numbered in (True, False):
        for part in parts:
            end = part[-1] + 1
            typed = words[part[-1]].tokens[-1] in MORE_STREET_TYPES
            starts = [i + 1 for i in part[:-1] if NUMBER_RE.match(words[i].key)]
            if not numbered:
                starts = [part[0]] if typed and len(parts) > 1 and len(part) > 1 and not starts else []
            for start in reversed(starts):
                name, count = words[start:end], number_at_end(words[:start])
                if numbered and not (count and (typed or start - count <= part[0])):
                    continue
                if len(name) <= 5 and name[-1].key not in NOT_STREET_WORDS and not NOT_A_NAME_RE.search(join(name)):
                    add_locality(join(words[end:]))
                    return (join(name), ""), words[:start], count
    return None


def take_building(words, found):
    """Sets the sub-unit and house name from what's left"""
    text = join(words)
    units = []
    match = UNITS_RE.match(text)
    if match:
        units.append(match.group())
        text = text[match.end():]
    parts = []
    for part in (p.strip() for p in text.split(",")):
        (units if UNIT_PART_RE.match(part) else parts).append(part)
    name = ", ".join(p for p in parts if p).strip(" ,-")
    number = re.match(r"^(\d+[A-Za-z]?(?:-\d+[A-Za-z]?)?)(?:[\s,]+(.*))?$", name)
    if number:
        last = tokens(number.group(2))[-1:] or [""]
        if found["House_Number"] or last[0] in BUILDING_WORDS:
            units.append(number.group(1).upper())
            name = number.group(2) or ""
        elif found["Street_Name"] or number.group(2):
            found["House_Number"] = number.group(1).upper()
            name = number.group(2) or ""
    found["SubUnit_Name"] = ", ".join(u.strip(" ,") for u in units)
    found["House_Name"] = name


"""
Addresses at the end of a planning application's details
"""

# What can't be in an address, so it starts after the last of these: a word that isn't capitalised (every word is in the
# addresses), the end of a sentence or bracket, or the reference of another application
NOT_ADDRESS_RE = re.compile(r"^[^A-Za-z0-9]*[a-z]|[).;:]$|^\d+/\d+/\w+|^PA$|^(?:PVC|UPVC|PVCu|uPVC)$")
ABBREVIATED_RE = re.compile(r"^(?:St|Mt|Rd|Ave|No|Nr|Dr|[A-Z])\.$")


def address_in_details(details):
    """The address from the end of an application's proposal and address, where the two were only given together"""
    words = details.split()
    for i in range(len(words) - 1, -1, -1):
        if NOT_ADDRESS_RE.search(words[i]) and not ABBREVIATED_RE.match(words[i]) and words[i] != "&":
            return " ".join(words[i + 1:])
    return " ".join(words)


"""
Datasets
"""


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as fp:
        return list(csv.DictReader(fp))


def company_addresses():
    """{address: how many companies have it}"""
    counts = Counter()
    for filename in ("companies-live.csv", "companies-non-live.csv"):
        counts.update(" ".join((r["Registered Address"] or "").split()) for r in read_rows(companies_dir + filename))
    counts.pop("", None)
    return counts


def planning_addresses():
    """{address: references of the applications that have it}, and the addresses that were only given joined to the
    proposal, so may not start in the right place"""
    addresses, joined, separate = defaultdict(set), set(), set()

    def add(address, ref, among):
        address = " ".join((address or "").split())
        if address:
            addresses[address].add(ref.strip())
            among.add(address)

    outputs = planning_dir + "outputs/"
    for filename in ("planning-applications.csv", "delegated-decisions.csv", "appeals.csv"):
        for row in read_rows(outputs + filename):
            add(row["Property Address"], row["PA Ref"], separate)
    idox = set()
    for path in sorted(glob.glob(planning_dir + "sources/weekly-idox/*/*.csv")):
        for row in read_rows(path):
            idox.add(row["PA Ref"])
            add(row["Address"], row["PA Ref"], separate)
    for row in read_rows(outputs + "planning-applications-weekly.csv"):
        if row["PA Ref"] not in idox:
            add(address_in_details(row["Details"]), row["PA Ref"], joined)
    return addresses, joined - separate


def company_addressing():
    counts = company_addresses()
    write_addressing(companies_dir, [
        {"Address": address, **parse_address(address), "Companies": count} for address, count in counts.items()
    ], ["Companies"])


def planning_addressing():
    addresses, joined = planning_addresses()
    write_addressing(planning_dir + "outputs/", [
        {"Address": address, **parse_address(address), "Applications": len(refs), "PA_Refs": ";".join(sorted(refs)),
         "Address_Start_Inferred": "Y" if address in joined else ""} for address, refs in addresses.items()
    ], ["Applications", "PA_Refs", "Address_Start_Inferred"])


# Localities left out of the list of them, though still in the addresses: the second street of an address, parts of
# buildings (but not The Level, which is a place), and anything ending like a postcode, as an Isle of Man one has been
# taken off (Amersham, Bucks, HP7 9FB)
NOT_LOCALITY_RE = re.compile(r"\b(?:roads?|rd|streets?|prom\w*|flats?|floors?|level \d+|offices?|box)\b|\b\d(?!st|nd|rd|th)[a-z]{2}\W*$", re.I)


def write_addressing(outputs_dir, rows, extra):
    """The addresses, and lists of the names and postcodes in them, as for the land transactions"""
    folder = outputs_dir + "addressing/"
    rows.sort(key=lambda r: (r["Street_Name"], r["Town"], r["House_Number"], r["House_Name"], r["SubUnit_Name"],
                             r["Address"]))
    write_csv(folder + "addresses.csv", FIELDS + EXTRA_FIELDS + ["Address"] + extra, rows)

    streets = Counter((r["Street_Name"], r["Town"] or r["Parish"], r["Street_Source"]) for r in rows if r["Street_Name"])
    write_csv(folder + "streets.csv", ["Name", "Town", "Source", "Addresses"],
              [dict(zip(("Name", "Town", "Source", "Addresses"), (*key, n))) for key, n in sorted(streets.items())])
    for field, filename in (("Locality", "localities"), ("Town", "towns"), ("Parish", "parishes")):
        values = Counter(r[field] for r in rows if r[field] and not (field == "Locality" and NOT_LOCALITY_RE.search(r[field])))
        write_csv(f"{folder}{filename}.csv", ["Name", "Addresses"],
                  [{"Name": name, "Addresses": n} for name, n in sorted(values.items())])
    write_csv(folder + "postcodes.csv", ["Postcode"],
              [{"Postcode": code} for code in sorted({r["Postcode"] for r in rows if r["Postcode"]})])

    issues = address_issues(rows)
    write_csv(folder + "issues.csv", ["Type", "Name", "Source", "Suggestion", "Addresses", "Example"], issues)

    known = sum(1 for r in rows if r["Street_Source"])
    log("    ", len(rows), "addresses written:", known, "on a known street,",
        sum(1 for r in rows if r["Street_Name"]) - known, "on another,",
        sum(1 for r in rows if r["Town"] or r["Parish"]), "with a town or parish")
    log("    ", len(issues), "names that aren't known or may be misspelt,", sum(1 for i in issues if i["Suggestion"]), "with a suggestion")


# How alike a name has to be to a known one to suggest it, and to one that's in another address with the same postcode
SIMILAR_NAME = 0.88
SIMILAR_NAME_NEARBY = 0.8


def closest_name(key, names, nearby):
    """The known name most like one that isn't known, those nearby first, or blank"""
    for keys, similar in ((nearby & names.keys(), SIMILAR_NAME_NEARBY), (names, SIMILAR_NAME)):
        # sorted, so a tie always gives the same one
        matchers = [(SequenceMatcher(None, key, k), k) for k in sorted(keys) if abs(len(k) - len(key)) <= 3]
        # quick_ratio is never less than ratio, and much faster
        alike = [(m.ratio(), k) for m, k in matchers if m.quick_ratio() >= similar]
        best = max(alike, key=lambda a: a[0], default=(0, ""))
        if best[0] >= similar:
            return names[best[1]]
    return ""


def address_issues(rows):
    """The names in addresses that aren't known: a street with a blank Street_Source, and what's in the locality where
    there's no town. Many are only missing from OpenStreetMap, but a misspelt one usually has a Suggestion, to add to the
    corrections. Streets only known from the land transactions (the Source) are included if one in OpenStreetMap has nearly
    the same name, as either could be misspelt, or both could be right."""
    names = known_names()
    streets = {k: name for k, (name, source) in names.streets.items() if source}
    osm_streets = {k: name for k, (name, source) in names.streets.items() if source == "OpenStreetMap"}
    street_nearby, town_nearby = defaultdict(set), defaultdict(set)
    for r in rows:
        if r["Postcode"] and r["Street_Source"]:
            street_nearby[r["Postcode"]].add(name_key(r["Street_Name"]))
        if r["Postcode"] and r["Town"]:
            town_nearby[r["Postcode"][:-2]].add(name_key(r["Town"]))

    found = defaultdict(list)  # (type, name, source) -> rows
    for r in rows:
        if r["Street_Name"] and r["Street_Source"] != "OpenStreetMap":
            found["Street", r["Street_Name"], r["Street_Source"]].append(r)
        place = r["Locality"].split(",")[-1].strip()
        if place and not r["Town"] and not r["Parish"] and name_key(place) not in {**names.places, **names.also_streets}:
            found["Town", place, ""].append(r)

    issues = []
    for (kind, name, source), among in found.items():
        near = set()
        for r in among:
            near |= street_nearby[r["Postcode"]] if kind == "Street" else town_nearby[r["Postcode"][:-2]]
        known = names.places if kind == "Town" else osm_streets if source else streets
        suggestion = closest_name(name_key(name), known, near)
        if suggestion or not source:
            issues.append({"Type": kind, "Name": name, "Source": source, "Suggestion": suggestion, "Addresses": len(among),
                           "Example": among[0]["Address"]})
    return sorted(issues, key=lambda i: (i["Type"], not i["Suggestion"], i["Name"]))


def write_csv(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as fp:
        writer = csv.DictWriter(fp, fields, quoting=csv.QUOTE_ALL, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def addressing(companies=True, planning=True):
    if companies:
        log(" - Company addresses")
        company_addressing()
    if planning:
        log(" - Planning application addresses")
        planning_addressing()
