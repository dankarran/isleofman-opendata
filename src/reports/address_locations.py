import re
import json
from collections import defaultdict
from functools import lru_cache
from pyproj import Transformer
from shapely.geometry import shape, MultiPoint, Point
from shapely.ops import nearest_points, transform, unary_union
from src.reports.places import read_places
from src.addressing import MAX_STREET_WORDS, NUMBER_RE, POSTCODE_RE, STREET_TYPES, UNIT_WORDS, tokens
from src.reports.mapping_suggestions.address_postcodes import (
    HOUSENAME_MIN_CHARS, postcode_locations, postcode_parts, read_osm_addresses,
)

"""
Where an address is, from its text: at a building or address in OpenStreetMap, or failing that on its street

Used by the reports that put addresses on a map (companies, land transactions and planning applications), which fall
back to a location for the postcode where this finds nothing.

  1. The text is searched for street names in OpenStreetMap: named roads and paths, and the streets and terraces in
     addresses. Words are compared as in the postcode suggestions (address_postcodes.py), so Rd matches Road, and
     without their spaces and hyphens, so FAAIE-NY-CABBAL matches Faaie Ny Cabbal.
  2. "address": an address on one of those streets with the number before it in the text (or a range that takes it
     in), or else a building, address, farm or isolated dwelling with the name the text has. A name has to be a whole
     part of the text, and near the street if the text has one that's found.
  3. "street": the first of those streets. The point on it is beside the address with the closest house number, or
     else nearest to the postcode, or in the middle of the street if the postcode isn't in OpenStreetMap.

The same names turn up all over the Island, so a match has to be near the postcode: near features that have it, or if
there are none, near those in its sector plus alpha or sector. Matches with only one place they could be on the Island
can be a little further away. Where a postcode isn't in OpenStreetMap and there's more than one match near its sector,
too far apart to be the same place, there's no telling which is right, so none is used.

An address with no postcode has to be in or near a town, village or hamlet that it names instead (the areas are those
in places.py). Without one, it isn't matched, nor on a long street with no house number to show whereabouts.
"""

osm_outputs = "data/openstreetmap/outputs/"
highways_file = osm_outputs + "named-highways/named-highways.geojson"
buildings_file = osm_outputs + "buildings/buildings.geojson"
places_file = osm_outputs + "named-places/named-places.geojson"

# How near a match has to be (metres) to a feature with the postcode, or where there are none, to one in its sector plus
# alpha or sector; and how near if it's the only match on the Island
POSTCODE_METRES = 600
SECTOR_METRES = 800
ONLY_MATCH_METRES = 2000
# How near to a place named in an address with no postcode
PLACE_METRES = 300
# With no postcode or house number to go by, the longest a street can be (metres) for its middle to be near enough
LONG_STREET_METRES = 1500
# Matches this close together are taken as the same place
SAME_PLACE_METRES = 150
# How far a building matched by name can be from the street in the address
NAME_STREET_METRES = 400
# Pieces of road with the same name this close together are the same street
STREET_GAP_METRES = 150
# Further from its street than this (metres), an address's postcode is a better guide to where it is
SET_BACK_METRES = 100
# How far apart two house numbers can be for one to show whereabouts on the street the other is
NEARBY_NUMBERS = 10

# Places that are a single property, so can be matched by name
PROPERTY_PLACES = {"farm", "isolated_dwelling"}
# Places an address can end with, so what comes before one can be a whole house name
LOCALITY_PLACES = {"city", "town", "village", "hamlet", "suburb", "neighbourhood", "locality"}
UNITS = (UNIT_WORDS | {"level", "block", "garage", "parking", "space", "cellar"}) - {"no"}

to_metres = Transformer.from_crs("EPSG:4326", "EPSG:32630", always_xy=True).transform
to_degrees = Transformer.from_crs("EPSG:32630", "EPSG:4326", always_xy=True).transform


def words_in(text):
    text = POSTCODE_RE.sub(" ", text or "")
    text = re.sub(r"(\d)\s*-\s*(\d)", r"\1-\2", text)
    text = re.sub(r"(\d)(?=[A-Za-z]{3})", r"\1 ", text)  # 31Faaie -> 31 Faaie
    return tokens(text)


def key_of(text):
    return "".join(words_in(text))


def number_range(text):
    """(12, 12) for 12 or 12a, (54, 62) for 54-62, or None"""
    digits = [int(n) for n in re.findall(r"\d+", text or "")]
    return (digits[0], max(digits[0], digits[-1])) if digits else None


def number_match(wanted, number):
    """0 if two house numbers (as from tokens) are the same, 1 if one is a range that takes in the other, or None"""
    if wanted == number:
        return 0
    if "-" not in wanted + number or re.search("[a-z]", wanted + number):
        return None
    (a, b), (c, d) = number_range(wanted), number_range(number)
    # a range is usually along one side of the street, so 54-62 doesn't take in 57
    return 1 if max(a, c) <= min(b, d) and (a - c) % 2 == 0 else None


def read_features(path):
    with open(path) as fp:
        return json.load(fp)["features"]


class AddressLocator:
    def __init__(self):
        addresses = read_osm_addresses()
        self.postcodes = postcode_locations(addresses)
        self.numbered = defaultdict(list)  # street key -> [(number, address)]
        self.named = defaultdict(list)  # name key -> [property]
        self.streets = {}  # street key -> {"name", "parts": one geometry for each street with the name}
        self.localities = set()

        self.address_points = defaultdict(list)  # street key -> points of its addresses
        names = {}
        for p in addresses:
            self.add_name(p, p.get("addr:housename"))
            for key in ("addr:street", "addr:substreet", "addr:place"):
                street = key_of(p.get(key))
                if not street:
                    continue
                # where there is a terrace on a road, the number is the one on the terrace
                if p.get("addr:housenumber") and (key == "addr:substreet" or not p.get("addr:substreet")):
                    self.numbered[street].append(("".join(tokens(p["addr:housenumber"])), p))
                if key != "addr:place":
                    self.address_points[street].append(self.point(p))
                    names.setdefault(street, p[key])
        for f in read_features(buildings_file):
            self.add_name(f["properties"], f["properties"].get("name"))
        for f in read_features(places_file):
            p = f["properties"]
            if p["place"] in PROPERTY_PLACES:
                self.add_name(p, p["name"])
                if p["place"] == "farm" and not re.search(r"\bfarm$", p["name"], re.I):
                    self.add_name(p, p["name"] + " Farm")
            elif p["place"] in LOCALITY_PLACES:
                self.localities.add(key_of(p["name"]))

        self.places = {}  # settlement key -> its area
        for place in read_places():
            self.places[key_of(place["name"])] = transform(to_metres, place["geometry"])

        roads = defaultdict(list)
        for f in read_features(highways_file):
            p = f["properties"]
            line = transform(to_metres, shape(f["geometry"]))
            for street, name in {key_of(p.get(k)): p.get(k) for k in ("name", "name:en", "alt_name")}.items():
                if street:
                    roads[street].append(line)
                    names[street] = name
        # streets and terraces that are only in addresses are where those addresses are
        for street in set(roads) | set(self.address_points):
            geometry = unary_union(roads.get(street) or self.address_points[street])
            areas = geometry.buffer(STREET_GAP_METRES / 2)
            parts = [geometry.intersection(area) for area in getattr(areas, "geoms", [areas])]
            self.streets[street] = {"name": names[street], "parts": parts}

    @staticmethod
    def point(p):
        return Point(*to_metres(float(p["lon"]), float(p["lat"])))

    def add_name(self, p, name):
        name = key_of(name)
        if len(name) >= HOUSENAME_MIN_CHARS and not name.isdigit():
            self.named[name].append(p)

    @lru_cache(maxsize=None)
    def limits(self, postcode):
        """How near a match for the postcode has to be to what, the first to have any being the one to use, as
        [(points, metres, whether only for matches that are the only one on the Island)], and the points of the features
        with the postcode, if there are any."""
        points = {level: MultiPoint([to_metres(lon, lat) for lat, lon in self.postcodes[level].get(value, [])])
                  for level, value in postcode_parts(postcode).items()}
        exact = points["postcode"]
        if not exact.is_empty:
            return [(exact, POSTCODE_METRES, False), (exact, ONLY_MATCH_METRES, True)], exact
        limits = [(points["sector_alpha"], SECTOR_METRES, False), (points["sector"], SECTOR_METRES, False),
                  (points["sector"], ONLY_MATCH_METRES, True)]
        return [limit for limit in limits if not limit[0].is_empty], None

    def place_limits(self, words, spans):
        """As limits, for an address with no postcode: the places it names, in order, other than in a street's name."""
        in_streets = {i for s in spans if s["street"] not in self.places for i in range(s["start"], s["end"])}
        found = []
        start = 0
        while start < len(words):
            for end in range(min(len(words), start + MAX_STREET_WORDS), start, -1):
                area = self.places.get("".join(words[start:end]))
                if area is not None and not in_streets & set(range(start, end)):
                    found.append((area, PLACE_METRES, False))
                    start = end - 1
                    break
            start += 1
        return found, None

    def find(self, address, postcode):
        """The location of an address, with its postcode if it has one, as {key, lat, lon, precision (address or street), name}, or
        None."""
        words = words_in(address)
        spans = self.street_spans(words)
        limits, exact = self.limits(postcode) if postcode else self.place_limits(words, spans)
        if not limits:
            return None
        return (self.find_number(words, spans, postcode, limits, exact)
                or self.find_name(address, words, spans, postcode, limits, exact)
                or self.find_street(spans, limits, exact))

    def street_spans(self, words):
        """Streets named in the words, as [{street, start, end, number before it}]. Where one is within another (Peel
        Road in Old Peel Road), only the longer one."""
        spans = []
        for start in range(len(words)):
            for end in range(min(len(words), start + MAX_STREET_WORDS), start, -1):
                street = "".join(words[start:end])
                if street not in self.streets and street not in self.numbered:
                    continue
                if end < len(words) and words[end] in STREET_TYPES:
                    continue
                number = words[start - 1] if start and NUMBER_RE.match(words[start - 1]) else ""
                if number and start > 1 and words[start - 2] in UNITS:
                    number = ""
                spans.append({"street": street, "start": start, "end": end, "number": number})
                break
        return [s for s in spans if not any(
            o is not s and o["start"] <= s["start"] and s["end"] <= o["end"] for o in spans)]

    def choose(self, candidates, words, postcode, limits, exact):
        """The one of the candidates, [(rank, address or property)], in the first of the limits to have any."""
        points = [(rank, p, self.point(p)) for rank, p in candidates]
        for around, metres, only_match in limits:
            if only_match and not together(points):
                continue
            near = [(rank, p, q) for rank, p, q in points if q.dwithin(around, metres)]
            if near and exact is None and not together(near):
                # more than one place it could be: those in the town the address has
                text = "".join(words)
                near = [n for n in near if n[1].get("addr:city") and key_of(n[1]["addr:city"]) in text]
                if not together(near):
                    return None
            if near:
                return min(near, key=lambda n: (
                    n[1].get("addr:postcode") != postcode, n[0], bool(n[1].get("addr:unit")),
                    round(n[2].distance(exact)) if exact else 0, str(n[1]["osm_type"]), int(n[1]["osm_id"])))[1]
        return None

    def find_number(self, words, spans, postcode, limits, exact):
        for span in spans:
            if not span["number"]:
                continue
            matches = [(number_match(span["number"], number), p) for number, p in self.numbered.get(span["street"], [])]
            matches = [(rank, p) for rank, p in matches if rank is not None]
            found = self.choose(matches, words, postcode, limits, exact) if matches else None
            if found:
                return self.at_address(found)
        return None

    def name_keys(self, address, words, spans):
        """The parts of an address that could be the name of a building, most specific first."""
        keys = []
        for part in POSTCODE_RE.sub(" ", address).split(","):
            keys.append("".join(words_in(part)))
        # with no commas, the words up to a street, house number or locality
        starts = {s["start"] for s in spans} | {s["start"] - 1 for s in spans if s["number"]}
        for end in range(len(words), 0, -1):
            rest = "".join(words[end:])
            if not rest or end in starts or any(rest.startswith(place) for place in self.localities):
                keys.append("".join(words[:end]))
        streets = {s["street"] for s in spans}
        return [k for k in dict.fromkeys(keys) if k in self.named and k not in streets and k not in self.localities]

    def find_name(self, address, words, spans, postcode, limits, exact):
        numbers = {s["street"]: s["number"] for s in spans}
        streets = [part for s in spans if s["street"] in self.streets for part in self.streets[s["street"]]["parts"]
                   if part.dwithin(*limits[-1][:2])]
        for key in self.name_keys(address, words, spans):
            candidates = []
            for p in self.named[key]:
                number = numbers.get(key_of(p.get("addr:street")))
                other = "".join(tokens(p.get("addr:housenumber")))
                if number and other and number_match(number, other) is None:
                    continue  # another number on the street
                if streets and min(self.point(p).distance(s) for s in streets) > NAME_STREET_METRES:
                    continue
                candidates.append((0, p))
            found = self.choose(candidates, words, postcode, limits, exact) if candidates else None
            if found:
                return self.at_address(found)
        return None

    def find_street(self, spans, limits, exact):
        for span in sorted(spans, key=lambda s: not s["number"]):
            street = self.streets.get(span["street"])
            # St Johns can be a village as well as part of a street's name
            if not street or (span["street"] in self.localities and not span["number"]):
                continue
            for around, metres, only_match in limits:
                if only_match and len(street["parts"]) > 1:
                    continue
                near = [part for part in street["parts"] if part.dwithin(around, metres)]
                if not near:
                    continue
                if exact:
                    part = min(near, key=lambda g: g.distance(exact))
                elif len(near) == 1:
                    part = near[0]
                else:
                    break
                point = self.on_street(part, span, around, metres, exact)
                if not point:
                    return None
                lon, lat = to_degrees(point.x, point.y)
                return {"key": f"{street['name']} {lat:.5f},{lon:.5f}", "lat": lat, "lon": lon,
                        "precision": "street", "name": street["name"]}
        return None

    def on_street(self, part, span, around, metres, exact):
        """Whereabouts on a street an address is, or None if the postcode is the better guide."""
        wanted = number_range(span["number"])
        if wanted:
            others = []
            for number, p in self.numbered.get(span["street"], []):
                other = number_range(number)
                if other and abs(other[0] - wanted[0]) <= NEARBY_NUMBERS:
                    point = self.point(p)
                    if point.distance(part) <= SAME_PLACE_METRES:
                        gap = abs(other[0] - wanted[0])
                        # the other side of the street can be numbered differently
                        others.append((gap + (2 if gap % 2 else 0), str(p["osm_type"]), int(p["osm_id"]), point))
            if others:
                return nearest_points(part, min(others, key=lambda o: o[:3])[3])[0]
        if exact:
            point = nearest_points(part, exact)[0]
            # somewhere set back from its street, such as an estate, that has other addresses with the postcode
            if point.distance(exact) > SET_BACK_METRES and any(
                    q.dwithin(exact, 1) for q in self.address_points[span["street"]]):
                return None
            return point
        near = part.intersection(buffered(around, metres))
        if around.geom_type != "MultiPoint" and near.length > LONG_STREET_METRES:
            return None  # only a place to go by, not a postcode
        return nearest_points(near, near.centroid)[0]

    def at_address(self, p):
        street = p.get("addr:substreet") or p.get("addr:street") or p.get("addr:place") or ""
        numbered = " ".join(v for v in (p.get("addr:housenumber"), street) if v) if p.get("addr:housenumber") else ""
        name = ", ".join(v for v in (p.get("addr:housename") or (not numbered and p.get("name")), numbered) if v)
        return {"key": f"{p['osm_type']}/{p['osm_id']}", "lat": float(p["lat"]), "lon": float(p["lon"]),
                "precision": "address", "name": name}


@lru_cache(maxsize=None)
def buffered(points, metres):
    return points.buffer(metres)


@lru_cache(maxsize=None)
def address_locator():
    """The locator, shared by the reports so OpenStreetMap is only read once."""
    return AddressLocator()


def together(near):
    return bool(near) and all(q.distance(near[0][2]) <= SAME_PLACE_METRES for _, _, q in near)
