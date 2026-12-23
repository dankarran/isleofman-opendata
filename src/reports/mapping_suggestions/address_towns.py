import re
from collections import Counter, defaultdict
from shapely.geometry import Point
from shapely.prepared import prep
from src.reports.mapping_suggestions.address_postcodes import distance, read_osm_addresses, street_key

"""
The town and country of addresses whose other tags are being added

An address in OpenStreetMap that is missing its postcode is often missing addr:city and addr:country too, so a
suggestion that adds address tags to one also has those it doesn't have. One that says where it is another way, such
as with addr:place, is left without an addr:city.

The town is the first of these that gives one, and is left out if none does:

  1. The addr:city of the nearest addresses on the same street, where they all agree.
  2. The addr:city of the nearest addresses of any street, where they all agree and it is also the place whose area
     the address is in. Neither is enough alone: neighbours can be over a boundary, and the areas of small places
     take in houses that go by the town next to them.
  3. The town in the address of the record it was matched to, if it is one used in OpenStreetMap. This is right less
     often (some give the parish), so the suggestion's note says to check it.

A town is spelt the way most addresses in OpenStreetMap have it (Port Saint Mary, not Port St Mary).
"""

COUNTRY = "IM"
# An address with any of these isn't given an addr:city
PLACE_KEYS = ["addr:city", "addr:town", "addr:village", "addr:hamlet", "addr:place"]
NOT_TOWNS = {"isle of man"}

STREET_METRES, STREET_NEIGHBOURS, MIN_STREET_NEIGHBOURS = 300, 5, 2
NEAR_METRES, NEAR_NEIGHBOURS, MIN_NEAR_NEIGHBOURS = 200, 5, 3
MIN_USES = 5  # addresses with a town before one in a record is taken to be it

# Degrees in a cell of the grid for finding addresses nearby, each at least NEAR_METRES
LAT_CELL, LON_CELL = 0.005, 0.008


def town_key(name):
    """Port St Mary, Port St. Mary and Port Saint Mary are the same"""
    return " ".join(re.sub(r"\bst\b\.?", "saint", (name or "").lower().replace("'", "").replace("\u2019", "")).split())


class Towns:
    def __init__(self, places):
        self.addresses = {(p["osm_type"], str(p["osm_id"])): p for p in read_osm_addresses()}
        self.areas = [(town_key(place["name"]), prep(place["geometry"])) for place in places]
        self.streets, self.grid = defaultdict(list), defaultdict(list)
        spellings = defaultdict(Counter)
        for key, p in self.addresses.items():
            town = p.get("addr:city") or ""
            if not town or "," in town or town_key(town) in NOT_TOWNS:
                continue
            spellings[town_key(town)][town] += 1
            entry = (key, self.point(p), town_key(town))
            self.streets[street_key(p)].append(entry)
            self.grid[self.cell(self.point(p))].append(entry)
        self.spelling = {key: names.most_common(1)[0][0] for key, names in spellings.items()}
        self.known = {key for key, names in spellings.items() if sum(names.values()) >= MIN_USES}

    @staticmethod
    def point(p):
        return float(p["lat"]), float(p["lon"])

    @staticmethod
    def cell(point):
        return int(point[0] // LAT_CELL), int(point[1] // LON_CELL)

    @staticmethod
    def agreed(key, point, entries, metres, most, least):
        """The town of the nearest entries, if there are enough and they all have the same one"""
        near = sorted((distance(point, q), town) for other, q, town in entries if other != key)
        towns = [town for d, town in near[:most] if d <= metres]
        return towns[0] if len(towns) >= least and len(set(towns)) == 1 else None

    def in_record(self, addresses):
        """The last part of the records' addresses that is a town, if they agree"""
        found = set()
        for address in addresses:
            parts = [town_key(part) for part in address.split(",")]
            found.update([part for part in parts if part in self.known][-1:])
        return found.pop() if len(found) == 1 else None

    def town(self, key, records=()):
        """(town or None, whether it is only from a record) for an address, a key of self.addresses.
        records: addresses of the records matched to it"""
        p = self.addresses[key]
        point = self.point(p)
        street = street_key(p)
        found = street and self.agreed(key, point, self.streets[street], STREET_METRES, STREET_NEIGHBOURS,
                                       MIN_STREET_NEIGHBOURS)
        if not found:
            row, column = self.cell(point)
            nearby = [entry for i in (-1, 0, 1) for j in (-1, 0, 1) for entry in self.grid.get((row + i, column + j), ())]
            found = self.agreed(key, point, nearby, NEAR_METRES, NEAR_NEIGHBOURS, MIN_NEAR_NEIGHBOURS)
            if found not in [name for name, area in self.areas if area.covers(Point(point[1], point[0]))]:
                found = None
        if found:
            return self.spelling[found], False
        return self.spelling.get(self.in_record(records)), True


def add_towns(tasks, places):
    """Adds addr:city and addr:country to the tags of suggestions that have address tags to add, for features with
    neither in OpenStreetMap already. Returns how many of each were added."""
    towns = Towns(places)
    added = Counter()
    for task in tasks:
        for s in task["suggestions"]:
            tags = s.get("tags") or {}
            if not any(k.startswith("addr:") for k in tags):
                continue
            keys = [(e["type"], str(e["id"])) for e in s["elements"]]
            # a feature that isn't in the addresses has no address tags yet
            has = {k for key in keys for k, v in towns.addresses.get(key, {}).items() if v} | set(tags)
            extra = {}
            if not has & set(PLACE_KEYS) and all(key in towns.addresses for key in keys):
                found = {towns.town(key, [e["address"] for e in s.get("evidence", [])]) for key in keys}
                town, from_record = min(found, key=str)
                if len(found) == 1 and town:
                    extra["addr:city"] = town
                    if from_record:
                        s["note"] = f"{s['note']} Check the town, as it's only from the dataset.".strip()
                        added["from records"] += 1
            if "addr:country" not in has:
                extra["addr:country"] = COUNTRY
            added.update(extra.keys())
            # with the other address tags, before their source
            address = {k: v for k, v in tags.items() if k.startswith("addr:")}
            if extra:
                s["tags"] = {**address, **extra, **{k: v for k, v in tags.items() if k not in address}}
    return added
