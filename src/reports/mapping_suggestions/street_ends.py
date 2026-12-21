import math
from collections import Counter
from shapely import STRtree
from shapely.geometry import Point
from shapely.ops import unary_union
from src.reports.mapping_suggestions.photos import link, read_sequences

"""
Street ends: where a street's name signs are likely to be, with whether there are Mapillary photos there

Name signs are mostly at the ends of a street, where it meets others, rather than at its middle where the
suggestion's marker is. The ends are the nodes at the end of only one of the street's ways. A close with
several arms has many, mostly dead ends without a sign, so where there are more than two only those that meet
another named street are kept. A loop has none, so its junctions with other named streets are used.

Only named streets are known here (the named-highways dataset), so an end that meets none may be a dead end
or join an unnamed road.
"""

PHOTO_METRES = 20  # how close a sequence's line passes to an end: the width of a junction, and GPS error
MERGE_METRES = 40  # ends this close that meet the same street (or none) are one, such as the two sides of a dual carriageway
TOUCHING = 0.5  # streets that share a node

COMPASS = ["North", "North-east", "East", "South-east", "South", "South-west", "West", "North-west"]


def direction(centre, point):
    angle = math.degrees(math.atan2(point.x - centre.x, point.y - centre.y))
    return COMPASS[round(angle / 45) % 8]


class StreetEnds:
    def __init__(self, streets):
        """streets: every named street, as (properties, geometry in metres)"""
        self.streets = streets
        self.tree = STRtree([g for _, g in streets])
        self.sequences = read_sequences()

    def meets(self, point, name):
        """The other named streets at a point, with their Manx names: {name: name:gv or None}"""
        found = {}
        for i in self.tree.query(point, predicate="dwithin", distance=TOUCHING):
            p = self.streets[i][0]
            if p.get("name") and p["name"] != name:
                found[p["name"]] = found.get(p["name"]) or p.get("name:gv")
        return dict(sorted(found.items()))

    def ends(self, ways):
        """The ends of a street, given its ways as (properties, geometry): [(point, streets it meets)]"""
        name = ways[0][0].get("name")
        uses = Counter()
        for _, g in ways:
            coords = list(g.coords)
            uses.update([coords[0], coords[-1]])
            uses.update(coords[1:-1] * 2)  # a way ending part way along another isn't an end
        found = [(Point(c), self.meets(Point(c), name)) for c, n in uses.items() if n == 1]
        if not found:
            found = [(Point(c), self.meets(Point(c), name)) for c in uses]
            found = [f for f in found if f[1]]

        merged = []
        for point, streets in found:
            if not any(point.distance(p) <= MERGE_METRES and (streets.keys() & s.keys() or not (streets or s))
                       for p, s in merged):
                merged.append((point, streets))
        if len(merged) > 2:
            merged = [f for f in merged if f[1]] or merged
        return merged

    def photos(self, ways):
        """Links to the ends of a street with Mapillary photos nearby, from north round to north-west, with the
        streets each meets"""
        centre = unary_union([g for _, g in ways]).centroid
        found = []
        for point, streets in self.ends(ways):
            near = self.sequences.near(point, PHOTO_METRES)
            if near:
                end = direction(centre, point)
                at = " / ".join(f"{n} ({gv})" if gv and gv != n else n for n, gv in streets.items())
                found.append((COMPASS.index(end), at, link(f"{end} end" + (f", at {at}" if at else ""), point, near)))
        return [f[2] for f in sorted(found, key=lambda f: f[:2])]
