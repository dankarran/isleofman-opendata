from collections import defaultdict
from shapely.geometry import Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree
from src.helpers import log
from src.reports.mapping_suggestions import house_numbers, tag_checks
from src.addressing import tokens
from src.reports.mapping_suggestions.photos import link, nearest_on, read_sequences
from src.reports.mapping_suggestions.street_ends import direction

"""
Survey tasks about buildings, from the OpenStreetMap buildings, named highways, addresses and urban land use
datasets

  rural_unnamed   buildings outside the urban land use areas, near a road, with no name or address: a visit
                  can find a house name on the gate or door. Buildings in areas such as farmyards (part
                  of the farm, see farms.py), schools and shops are left out (the ignore_areas option). Other buildings close together (such as a farm with no farmyard mapped)
                  are one suggestion; a group of GROUP_BUILDINGS or more is more likely a hamlet or a row of
                  houses with no land use mapped around it, so has a status of its own. Links to Mapillary
                  photos taken near the buildings are only to those of above average quality, for a better
                  chance of reading a name.
  urban_numbers   streets mostly in urban land use areas with buildings along them, but fewer than a few
                  addresses mapped (with a house number or house name, and addr:street set to the street's
                  name, or another name of it such as its alt_name): walking the street gives the numbers.
                  Each says how far the numbers are known to go, from the addresses in other datasets
                  (house_numbers.py). Where they have no numbers but several house names, it's to check the
                  names instead, and a street with neither is left out.

Small buildings and those that don't usually have an address of their own (garages, sheds, barns ..., in the
ignore_buildings option) are left out. Distances are in metres, from the buildings' and streets' outlines and lines.
"""

STREET_HIGHWAYS = ["trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street",
                   "pedestrian", "trunk_link", "primary_link", "secondary_link", "tertiary_link"]

# Buildings tagged as homes, which are listed first among rural buildings
HOME_BUILDINGS = {"house", "detached", "semidetached_house", "bungalow", "residential", "farm", "cottage",
                  "terrace", "farmhouse"}
# The datasets with the areas a task can ignore the buildings in (its ignore_areas option). For an area with another
# tag, add it to one of them in data/openstreetmap/sources/sources.json.
AREA_DATASETS = ["farmyards", "facilities"]
# Smallest building counted (square metres), to leave out sheds tagged building=yes
MIN_AREA = 30
# Other names of a street that its addresses may use in addr:street, as well as its name (several can be given,
# separated by ";"): Duke's Road has alt_name=Upper Duke's Road on some of its ways, which its addresses use, and
# Bayr y Trooan has name:en=Truggan Road, the name its addresses use
OTHER_NAME_TAGS = ["alt_name", "name:en", "name:gv", "alt_name:en", "alt_name:gv", "official_name", "loc_name",
                   "loc_name:en", "short_name"]
# Rural buildings close together in groups this big or bigger are listed as a group of buildings
GROUP_BUILDINGS = 5


# How close to a rural building photos were taken, for its name to be readable, and links to them for a group:
# how far apart, and how many
PHOTO_METRES = 30
PHOTO_APART = 50
MAX_PHOTOS = 3


def building_photos(sequences, buildings):
    """Links to where photos were taken near a group of buildings, the closest to any of them first"""
    spots = []
    for g in buildings:
        near = sequences.near(g, PHOTO_METRES)
        if near:
            spots.append((g.distance(near[0][1]), nearest_on(near[0], g), near))
    chosen = []
    for spot in sorted(spots, key=lambda s: s[0]):
        if len(chosen) < MAX_PHOTOS and all(spot[1].distance(c[1]) > PHOTO_APART for c in chosen):
            chosen.append(spot)
    centre = unary_union(buildings).centroid

    def text(away, point):
        metres = max(round(away), 1)
        if len(buildings) == 1:
            return f"{metres} m from the building"
        return f"{direction(centre, point)} side, {metres} m from a building"

    return [link(text(away, point), point, near) for away, point, near in chosen]


class Areas:
    """Land use areas, indexed so points and lines can be checked against them quickly."""

    def __init__(self, areas):
        self.areas = areas
        self.tree = STRtree(areas)

    def contains(self, point):
        return len(self.tree.query(point, predicate="within")) > 0

    def share(self, line):
        """How much of a line (0 to 1) is in the areas"""
        nearby = [self.areas[i] for i in self.tree.query(line)]
        if not nearby or not line.length:
            return 0
        return line.intersection(unary_union(nearby)).length / line.length


def read_areas(dataset, wanted=None):
    """wanted: only the areas with any of these tags, {key: value} as in tag_checks.matches"""
    return Areas([g if g.is_valid else g.buffer(0) for p, g in tag_checks.read(dataset)
                  if wanted is None or any(tag_checks.matches(p, {k: v}) for k, v in wanted.items())])


def ignored_areas(wanted):
    """The areas in AREA_DATASETS with any of the tags a task ignores. A tag that none of them has is logged, as
    it may need adding to a dataset."""
    features = [p for dataset in AREA_DATASETS for p, _ in tag_checks.read(dataset)]
    for key, values in wanted.items():
        for value in values if isinstance(values, (list, tuple, set)) else [values]:
            if not any(tag_checks.matches(p, {key: value}) for p in features):
                log(f"  Buildings: no areas with {key}={'*' if value is True else value} in {', '.join(AREA_DATASETS)}")
    return Areas([g for dataset in AREA_DATASETS for g in read_areas(dataset, wanted).areas])


def load(ignore_buildings=()):
    """Buildings (with their outline as a polygon) other than the types to ignore, streets, address points and the urban land use area."""
    buildings = []
    for p, geometry in tag_checks.read("buildings"):
        if geometry.geom_type == "LineString" and geometry.is_closed and len(geometry.coords) >= 4:
            geometry = Polygon(geometry.coords)
            if not geometry.is_valid:
                geometry = geometry.buffer(0)
        if p.get("building") in ignore_buildings or (geometry.area and geometry.area < MIN_AREA):
            continue
        buildings.append((p, geometry))
    streets = [f for f in tag_checks.read("named-highways") if f[0].get("highway") in STREET_HIGHWAYS]
    addresses = [(p, tag_checks.to_metres(float(p["lon"]), float(p["lat"])))
                 for p in (f[0] for f in tag_checks.read("addresses"))]
    urban = read_areas("urban-landuse")
    return buildings, streets, addresses, urban


def street_names(props):
    """Every name of a street, from all of its ways, as words to match addresses against."""
    names = set()
    for p in props:
        for key in ["name"] + OTHER_NAME_TAGS:
            names.update(tuple(tokens(v)) for v in (p.get(key) or "").split(";") if v.strip())
    return names


def has_name_or_address(p):
    return bool(p.get("name") or any(k.startswith("addr:") for k in p))


def rural_unnamed(task):
    options = task.get("options", {})
    road_metres = options.get("road_metres", 200)
    cluster_metres = options.get("cluster_metres", 50)
    buildings, streets, addresses, urban = load(options.get("ignore_buildings", ()))

    ignored = ignored_areas(options.get("ignore_areas", {}))
    address_points = STRtree([point for _, point in addresses])
    street_tree = STRtree([g for _, g in streets])

    found = []
    for p, g in buildings:
        if has_name_or_address(p) or urban.contains(g.centroid) or ignored.contains(g.centroid):
            continue
        # an address on a node inside the building, or on an area around it
        if any(g.contains(address_points.geometries[i]) for i in address_points.query(g)):
            continue
        nearest = street_tree.nearest(g)
        metres = g.distance(streets[nearest][1])
        if metres <= road_metres:
            found.append((p, g, streets[nearest][0].get("name"), metres))

    # buildings close together (a farm and its outbuildings) are one suggestion
    tree = STRtree([g for _, g, _, _ in found])
    parent = list(range(len(found)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, (_, g, _, _) in enumerate(found):
        for j in tree.query(g, predicate="dwithin", distance=cluster_metres):
            parent[root(i)] = root(int(j))
    clusters = defaultdict(list)
    for i in range(len(found)):
        clusters[root(i)].append(found[i])

    sequences = read_sequences().better()
    suggestions = []
    for members in clusters.values():
        members.sort(key=lambda m: m[3])
        p, _, road, metres = members[0]
        homes = [m for m in members if m[0].get("building") in HOME_BUILDINGS]
        status = "group" if len(members) >= GROUP_BUILDINGS else "home" if homes else "other"
        props = [m[0] for m in members]
        count = f"{len(members)} buildings" if len(members) > 1 else "Building"
        suggestions.append({
            "elements": [{"type": q["osm_type"], "id": q["osm_id"]} for q in props],
            "lat": sum(float(q["lat"]) for q in props) / len(props),
            "lon": sum(float(q["lon"]) for q in props) / len(props),
            "title": f"{count} near {road}",
            "status": status,
            "note": f"No name or address. {round(metres)} m from {road}.",
            "current": {"building": ", ".join(sorted({q.get("building", "yes") for q in props}))},
            "tags": {},
            "photos": building_photos(sequences, [m[1] for m in members]),
            "sort": ((road or "").lower(), metres),
        })
    order = ["home", "other", "group"]
    suggestions.sort(key=lambda s: (order.index(s["status"]), s["sort"]))
    for s in suggestions:
        del s["sort"]
    return suggestions


def urban_numbers(task):
    options = task.get("options", {})
    building_metres = options.get("building_metres", 50)
    min_buildings = options.get("min_buildings", 3)
    max_addresses = options.get("max_addresses", 2)
    urban_share = options.get("urban_share", 0.5)
    min_names = options.get("min_names", 3)
    buildings, streets, addresses, urban = load(options.get("ignore_buildings", ()))

    building_tree = STRtree([g for _, g in buildings])
    by_street = defaultdict(list)  # street name words -> (("number" or "name", value), point) of addresses
    for p, point in addresses:
        if p.get("addr:housenumber"):
            label = ("number", p["addr:housenumber"])
        elif p.get("addr:housename"):
            label = ("name", p["addr:housename"])
        else:
            continue
        for key in ("addr:street", "addr:substreet"):
            if p.get(key):
                by_street[tuple(tokens(p[key]))].append((label, point))

    groups = [(group, street_names(p for p, _ in group), unary_union([g for _, g in group]))
              for group in tag_checks.group(streets, "name")]
    known = house_numbers.known_on_streets([(names, line) for _, names, line in groups])

    suggestions, skipped = [], 0
    for i, (group, street_words, line) in enumerate(groups):
        group.sort(key=lambda f: int(f[0]["osm_id"]))
        if urban.share(line) < urban_share:
            continue
        near = set(int(i) for i in building_tree.query(line, predicate="dwithin", distance=building_metres))
        if len(near) < min_buildings:
            continue
        name = group[0][0]["name"]
        found = {label for words in street_words for label, point in by_street.get(words, [])
                 if line.distance(point) <= 150}
        if len(found) > max_addresses:
            continue
        numbers = sorted(v for kind, v in found if kind == "number")
        names = sorted(v for kind, v in found if kind == "name")
        mapped = ([f"house numbers {', '.join(numbers)}"] if numbers else []) + \
                 ([f"house names {', '.join(names)}"] if names else [])
        known_numbers, known_names = house_numbers.summarise(known[i], numbers, len(near))
        if known_numbers:
            status = "few" if found else "none"
            text = house_numbers.numbers_text(known_numbers)
            if len(known_names) >= min_names:
                text += f" {len(known_names)} house names are known without a number too."
        elif len(known_names) >= min_names:
            status = "names"
            text = f"No house numbers known, but {len(known_names)} house names, such as {', '.join(known_names[:3])}."
        else:
            skipped += 1
            continue
        spelling = house_numbers.usual_spelling(known[i], street_words)
        if spelling:
            text += f" Most records have {spelling}, so check the name on the sign."
        props = [p for p, _ in group]
        suggestions.append({
            "elements": [{"type": p["osm_type"], "id": p["osm_id"]} for p in props],
            "lat": sum(float(p["lat"]) for p in props) / len(props),
            "lon": sum(float(p["lon"]) for p in props) / len(props),
            "title": name,
            "status": status,
            "note": f"{text} {len(near)} buildings within {building_metres} m; "
                    + (f"mapped: {'; '.join(mapped)}." if mapped else "no addresses mapped."),
            "current": {"highway": props[0].get("highway", "")},
            "tags": {},
            **(house_numbers.highest_evidence(known_numbers) if known_numbers else {}),
            "buildings": len(near),
        })
    log(f"  House numbers: {skipped} streets left out, with no house numbers and few or no names known")
    order = ["none", "few", "names"]
    suggestions.sort(key=lambda s: (order.index(s["status"]), -s["buildings"], s["title"].lower()))
    for s in suggestions:
        del s["buildings"]
    return suggestions
