import csv
from collections import defaultdict
from datetime import datetime
from shapely.strtree import STRtree
from src.helpers import log
from src.addressing import POSTCODE_RE, STREET_TYPES, parse_postcode, tokens
from src.reports.mapping_suggestions import address_postcodes as ap
from src.reports.mapping_suggestions import tag_checks
from src.reports.mapping_suggestions.buildings import street_names

"""
Farms: place=farm and the farmyards around them

Farms were mostly mapped as a place=farm node from the names on the 1:25,000 map, which didn't always make clear
which buildings a name belonged to. Each farm node (or way) from the named places dataset is checked against the
farmyards (landuse=farmyard) and the government datasets with addresses, for these improvements:

  name-farmyard  the node is inside a farmyard with no name (or within NEAR_METRES of one that has no other farm
                 in or near it): the farm's name can go on the farmyard too
  draw-farmyard  there's no farmyard around or near the node: draw it from aerial imagery
  postcode       the farm has no postal_code (or addr:postcode), and an address in a land transaction, planning
                 application or company's registered address has its name, with a postcode close enough to it
                 (see CONFIDENCE): postal_code can be added, with source:postal_code naming the dataset
  address        the farm has a farmyard with no address, and a land transaction for an address with the farm's
                 name whose postcode is the farm's (or close enough to it): the address's parts can go on the
                 farmyard. The land transactions' street is sometimes a village or district (Ballaugh, West
                 Baldwin), so it is only addr:street where it ends in a word such as Road, Lane or Hill, or a
                 road of that name is within STREET_METRES, and otherwise addr:place (if it isn't the town)
  buildings      a farmyard (any, not only those of a farm node) has no buildings mapped in it

Names match with or without a "Farm" (or "Farmhouse") on the end, and with or without "The" at the start, so
Ballakeigh matches "Ballakeigh Farm". Land transactions are matched on their house name; companies on the first
part of their address (up to the first comma); and the text of any address where the name is followed by Farm
(planning applications have no commas to go by).

Farm names are often used more than once on the island, so a match is only kept when its postcode is close to
the farm: near OpenStreetMap features with that postcode, or failing that others in its sector plus alpha
(IM7 4B for IM7 4BA) or sector (IM7 4). The distances are larger than for town addresses, as rural postcodes
cover more ground. Where a record matches more than one farm of the same name, it is only kept for the one
closest to its postcode. A farm (or its farmyard) that has a postcode already only matches records with it.
"""

farmyards_dataset = "farmyards"
places_dataset = "named-places"

STATUSES = {
    "name-farmyard": "Name the farmyard",
    "draw-farmyard": "Draw the farmyard",
    "postcode": "Add the postcode",
    "address": "Add the full address",
    "buildings": "Draw the farm buildings",
}

# A farm node this close to a farmyard with no name, and no other farm node in or near it, is taken as its farm
NEAR_METRES = 100
# Buildings this close to a farm node with no farmyard are counted in its note, as a guide to where to look
BUILDINGS_METRES = 150

# A land transaction's street is addr:street if a road with that name is this close to the farmyard (metres)
STREET_METRES = 500
# A land transaction's street ending in one of these words is a road (even one further away, or not yet named)
ROAD_WORDS = STREET_TYPES | {"hill", "straight", "street", "st", "highway", "bypass", "mount"}

# How close a postcode must be to the farm for a match to count: (confidence, level, metres), the first that
# applies. Level: features with the same postcode, sector plus alpha or sector.
CONFIDENCE = [
    ("high", "postcode", 500),
    ("medium", "postcode", 1500),
    ("medium", "sector_alpha", 1000),
    ("low", "sector_alpha", 2500),
    ("low", "sector", 2000),
]
RANKS = {"high": 0, "medium": 1, "low": 2}

# Words dropped from the end of a name before matching
FARM_WORDS = {"farm", "farmhouse", "farms"}
# Most words in a name found before Farm in an address's text
MAX_NAME_WORDS = 4
# Words before a name that make it another farm (Lower Milntown Farm isn't Milntown)
QUALIFIERS = {"lower", "upper", "higher", "north", "south", "east", "west", "little", "great", "old", "new",
              "middle", "nether", "big"}

NAME_TAGS = ["name", "alt_name", "name:en", "old_name", "official_name"]
SHOW_TAGS = ["place", "landuse", "name", "name:gv", "alt_name", "postal_code", "addr:housename", "addr:street",
             "addr:place", "addr:city", "addr:postcode", "building"]
ADDRESS_KEYS = ["addr:housename", "addr:housenumber", "addr:street", "addr:place", "addr:postcode"]


def name_key(text):
    words = tokens(text)
    while words and words[-1] in FARM_WORDS:
        words = words[:-1]
    if words and words[0] == "the":
        words = words[1:]
    return tuple(words)


def farm_names(p):
    keys = set()
    for tag in NAME_TAGS:
        for value in (p.get(tag) or "").split(";"):
            key = name_key(value)
            if key:
                keys.add(key)
    return keys


"""
Government datasets
"""


def read_land_transactions():
    """Addresses in the land transactions with a house name and postcode, with their parts kept apart, and the
    date of the latest transaction."""
    records = {}
    with open(ap.LAND_TRANSACTIONS_FILE, newline="") as fp:
        for row in csv.DictReader(fp):
            row = {k: " ".join((v or "").split()) for k, v in row.items()}
            if not row["Postcode"] or not row["House_Name"] or row["SubUnit_Name"] or row["House_Number"]:
                continue
            parts = [row["House_Name"], row["Street_Name"], row["Locality"], row["Town"], row["Postcode"]]
            address = ", ".join(v for v in parts if v)
            when = row["CompletionDate"] or row["MinCompletionDate"] or row["Acquisition_Date"]
            try:
                when = datetime.strptime(when, "%d/%m/%Y").date()
            except ValueError:
                when = None
            key = address.lower()
            if key not in records or (when and (not records[key]["date"] or when > records[key]["date"])):
                records[key] = {"text": f"Completed {when:%d %b %Y}" if when else "Land transaction",
                                "date": when, "url": "", "address": address, "row": row,
                                "keys": {name_key(row["House_Name"])}}
    return list(records.values())


def text_keys(address, first_part=True):
    """Farm names an address could be for: its first part (up to a comma), and the words before any Farm
    (not counting a name that follows Lower, North and the like, which is part of another farm's name)."""
    keys = set()
    if first_part and "," in address:
        keys.add(name_key(address.split(",")[0]))
    words = tokens(POSTCODE_RE.sub(" ", address))
    for i, word in enumerate(words):
        if word in FARM_WORDS:
            for n in range(1, MAX_NAME_WORDS + 1):
                if i - n >= 0 and (i - n == 0 or words[i - n - 1] not in QUALIFIERS):
                    keys.add(tuple(words[i - n:i]))
    keys.discard(())
    return keys


def read_records(datasets):
    """Records from the datasets, by the farm names they could be for."""
    by_name = defaultdict(list)
    non_geographic = ap.read_non_geographic()
    for dataset in datasets:
        if dataset == "land-transactions":
            records = read_land_transactions()
        else:
            records = ap.SOURCES[dataset]["read"]()
            for r in records:
                r["keys"] = text_keys(r["address"])
        for r in records:
            postcode = parse_postcode(r["address"])
            if not postcode or postcode.split(" ")[0] in ap.NON_GEOGRAPHIC_DISTRICTS or postcode in non_geographic:
                continue
            r = {**r, "dataset": dataset, "source": ap.SOURCES[dataset]["label"], "postcode": postcode}
            for key in r["keys"]:
                by_name[key].append(r)
    return by_name


def confidence(point, postcode, locations):
    """(confidence, level, metres) from the nearest feature with the postcode (or its sector plus alpha, or
    sector), or None if too far. point is (lat, lon)."""
    nearest = {}
    for level, value in ap.postcode_parts(postcode).items():
        points = locations[level].get(value)
        nearest[level] = min(ap.distance(point, q) for q in points) if points else None
    for label, level, metres in CONFIDENCE:
        if nearest[level] is not None and nearest[level] <= metres:
            return label, level, round(nearest[level])
    return None


def where_text(postcode, conf):
    label, level, metres = conf
    parts = ap.postcode_parts(postcode)
    return {"postcode": f"{metres} m from a feature with {postcode}",
            "sector_alpha": f"{postcode} isn't in OpenStreetMap yet; {metres} m from one in {parts['sector_alpha']}",
            "sector": f"{postcode} isn't in OpenStreetMap yet; {metres} m from one in sector {parts['sector']}",
            }[level]


def evidence(found):
    return [{"source": m["record"]["source"], "text": m["record"]["text"], "address": m["record"]["address"],
             "url": m["record"]["url"], "value": m["record"]["postcode"]} for m in found]


"""
Finding the suggestions
"""


def element(p):
    if "@id" in p:
        osm_type, osm_id = p["@id"].split("/")
        return {"type": osm_type, "id": int(osm_id)}
    return {"type": p["osm_type"], "id": int(p["osm_id"])}


def same(a, b):
    return element(a) == element(b)


def current(*props):
    out = {}
    for p in props:
        for k in SHOW_TAGS:
            if p.get(k) and k not in out:
                out[k] = p[k]
    return out


def find(task):
    options = task.get("options", {})
    datasets = list(options.get("sources", ap.SOURCES))

    places = tag_checks.read(places_dataset)
    farms = [(p, g.centroid if g.geom_type != "Point" else g) for p, g in places if p.get("place") == "farm"]
    yards = tag_checks.read(farmyards_dataset)
    yard_tree = STRtree([g for _, g in yards])
    farm_tree = STRtree([g for _, g in farms])
    buildings = STRtree([g for _, g in tag_checks.read("buildings")])

    streets = tag_checks.read("named-highways")
    street_tree = STRtree([g for _, g in streets])

    def is_street(name, geometry):
        words = tuple(tokens(name))
        if words and words[-1] in ROAD_WORDS:
            return True
        return any(words in street_names([streets[i][0]])
                   for i in street_tree.query(geometry, predicate="dwithin", distance=STREET_METRES))

    addresses = ap.read_osm_addresses()
    locations = ap.postcode_locations(addresses)
    records = read_records(datasets)

    def farms_at(yard):
        """Farm nodes inside the farmyard or within NEAR_METRES of it"""
        return [farms[i] for i in farm_tree.query(yard, predicate="dwithin", distance=NEAR_METRES)]

    # each farm's farmyard, and the records matching it
    info = []
    for p, point in farms:
        latlon = (float(p["lat"]), float(p["lon"]))

        # its farmyard: one it is in (or is), or failing that the nearest unnamed one close by with no other farm
        inside = [i for i in yard_tree.query(point, predicate="intersects")]
        yard, how = None, ""
        if inside:
            yard, how = inside[0], "inside"
        else:
            near = sorted(yard_tree.query(point, predicate="dwithin", distance=NEAR_METRES),
                          key=lambda i: yards[i][1].distance(point))
            for i in near:
                yp, yg = yards[i]
                if not yp.get("name") and all(same(fp, p) for fp, _ in farms_at(yg)):
                    yard, how = i, f"{round(yg.distance(point))} m from"
                    break
        yp = yards[yard][0] if yard is not None else None

        # matches in the government datasets, kept where the postcode is close to the farm
        has_postcode = next((x.get("postal_code") or x.get("addr:postcode") for x in (p, yp) if x
                             and (x.get("postal_code") or x.get("addr:postcode"))), "")
        found = []
        seen = set()
        for key in farm_names(p):
            for r in records.get(key, []):
                if id(r) in seen:
                    continue
                seen.add(id(r))
                if has_postcode:
                    conf = ("high", "postcode", 0) if r["postcode"] == has_postcode else None
                else:
                    conf = confidence(latlon, r["postcode"], locations)
                if conf:
                    found.append({"record": r, "confidence": conf})
        info.append({"yard": yard, "how": how, "has_postcode": has_postcode, "found": found})

    # a record matching farms of the same name in different places is kept for the closest
    closest = {}
    for i in info:
        for m in i["found"]:
            rank = (RANKS[m["confidence"][0]], m["confidence"][2])
            closest[id(m["record"])] = min(closest.get(id(m["record"]), rank), rank)
    for i in info:
        i["found"] = [m for m in i["found"]
                      if (RANKS[m["confidence"][0]], m["confidence"][2]) == closest[id(m["record"])]]

    suggestions = []
    yard_farm = {}  # farmyard index -> the farm it was matched to, for titles
    for (p, point), i in zip(farms, info):
        name = p["name"]
        here = {"lat": float(p["lat"]), "lon": float(p["lon"])}
        yard, how, has_postcode, found = i["yard"], i["how"], i["has_postcode"], i["found"]
        yp, yg = yards[yard] if yard is not None else (None, None)
        if yard is not None:
            yard_farm.setdefault(yard, p)

        # 1 and 2: name the farmyard, or draw one
        if yard is not None and not same(yp, p):
            others = [fp for fp, _ in farms_at(yg) if not same(fp, p)]
            if not yp.get("name") and not others:
                tags = {"name": name}
                for k in ("name:gv", "name:en", "alt_name"):
                    if p.get(k):
                        tags[k] = p[k]
                at = yg.representative_point()
                suggestions.append({
                    "elements": [element(yp)],
                    "lat": at.y / tag_checks.LAT_METRES, "lon": at.x / tag_checks.LON_METRES,
                    "title": name, "status": "name-farmyard",
                    "note": f"The farm node {name} is {how} this farmyard, which has no name.",
                    "current": current(yp), "tags": tags, "_sort": (name.lower(),),
                })
        elif yard is None:
            near = len(buildings.query(point, predicate="dwithin", distance=BUILDINGS_METRES))
            note = (f"No farmyard (landuse=farmyard) around the farm node or within {NEAR_METRES} m of it. "
                    + (f"{near} building{'s' if near != 1 else ''} mapped within {BUILDINGS_METRES} m."
                       if near else f"No buildings mapped within {BUILDINGS_METRES} m either."))
            suggestions.append({
                "elements": [element(p)], **here, "title": name, "status": "draw-farmyard",
                "note": note, "current": current(p), "tags": {}, "_sort": (-near, name.lower()),
            })

        # 3: the postcode
        if found and not has_postcode:
            by_code = defaultdict(set)
            for m in found:
                by_code[m["record"]["postcode"]].add((m["record"]["dataset"], m["record"]["address"].lower()))
            counts = sorted(((len(v), code) for code, v in by_code.items()), reverse=True)
            top_count, top = counts[0]
            others = sum(n for n, _ in counts[1:])
            best = min((m for m in found if m["record"]["postcode"] == top), key=lambda m: RANKS[m["confidence"][0]])
            if others and top_count < 2 * others:
                tags = {}
                note = "Datasets give different postcodes: " + ", ".join(f"{c} ({n})" for n, c in counts) + "."
                rank = 3
            else:
                dataset = min((m["record"]["dataset"] for m in found if m["record"]["postcode"] == top),
                              key=datasets.index)
                tags = {"postal_code": top, "source:postal_code": ap.SOURCES[dataset]["tag"]}
                note = f"{best['confidence'][0].capitalize()} confidence: {where_text(top, best['confidence'])}."
                if others:
                    note += " Also given: " + ", ".join(f"{c} ({n})" for n, c in counts[1:]) + "."
                rank = RANKS[best["confidence"][0]]
            found.sort(key=lambda m: (m["record"]["postcode"] != top, datasets.index(m["record"]["dataset"]),
                                      m["record"]["address"]))
            suggestions.append({
                "elements": [element(p)], **here, "title": name, "status": "postcode", "note": note,
                "current": current(p), "tags": tags, "evidence": evidence(found[:10]), "evidence_count": len(found),
                "_sort": (rank, name.lower()),
            })

        # 4: the full address, on the farmyard, from the latest land transaction that matched
        transactions = [m for m in found if m["record"]["dataset"] == "land-transactions"]
        target = yp if yp is not None else None
        if transactions and target is not None and not any(target.get(k) for k in ADDRESS_KEYS) \
                and not any(p.get(k) for k in ADDRESS_KEYS):
            codes = {m["record"]["postcode"] for m in transactions}
            if len(codes) == 1 or has_postcode:
                latest = max(transactions, key=lambda m: (RANKS[m["confidence"][0]] * -1,
                                                          m["record"]["date"] or datetime.min.date()))
                row = latest["record"]["row"]
                street, place, town = row["Street_Name"], row["Locality"], row["Town"]
                if town.lower() == "isle of man":
                    town = ""
                if street and not is_street(street, yg):
                    street, place = "", place or street
                if place.lower() in (town.lower(), row["House_Name"].lower()):
                    place = ""
                tags = {"addr:housename": row["House_Name"], "addr:street": street,
                        "addr:place": place, "addr:city": town, "addr:postcode": row["Postcode"],
                        "source:addr": ap.SOURCES["land-transactions"]["tag"]}
                tags = {k: v for k, v in tags.items() if v}
                at = yg.representative_point()
                where = ("the farm's postal_code" if has_postcode
                         else where_text(row["Postcode"], latest["confidence"]))
                suggestions.append({
                    "elements": [element(yp)],
                    "lat": at.y / tag_checks.LAT_METRES, "lon": at.x / tag_checks.LON_METRES,
                    "title": name, "status": "address",
                    "note": f"A land transaction for {row['House_Name']} has the postcode {row['Postcode']} "
                            f"({where}). The farmyard has no address yet.",
                    "current": current(yp), "tags": tags, "evidence": evidence(transactions[:10]),
                    "evidence_count": len(transactions),
                    "_sort": (RANKS[latest["confidence"][0]], name.lower()),
                })

    # 5: farmyards with no buildings
    for i, (yp, yg) in enumerate(yards):
        if len(buildings.query(yg, predicate="intersects")):
            continue
        farm = yard_farm.get(i)
        title = yp.get("name") or (farm and farm["name"]) or "Farmyard"
        hectares = yg.area / 10000
        at = yg.representative_point()
        suggestions.append({
            "elements": [element(yp)],
            "lat": at.y / tag_checks.LAT_METRES, "lon": at.x / tag_checks.LON_METRES,
            "title": title, "status": "buildings",
            "note": f"{hectares:.2f} hectares, with no buildings mapped in it."
                    + (f" The farm node {farm['name']} is in or near it." if farm and not yp.get("name") else ""),
            "current": current(yp), "tags": {}, "_sort": (-hectares,),
        })

    order = list(STATUSES)
    suggestions.sort(key=lambda s: (order.index(s["status"]), s["_sort"]))
    for s in suggestions:
        del s["_sort"]
    counts = defaultdict(int)
    for s in suggestions:
        counts[s["status"]] += 1
    log("  Farms:", ", ".join(f"{k} {counts[k]}" for k in STATUSES))
    return suggestions
