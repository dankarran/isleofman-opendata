import re
from collections import defaultdict
from shapely.ops import unary_union
from shapely.strtree import STRtree
from src.reports.mapping_suggestions import tag_checks
from src.reports.mapping_suggestions.address_postcodes import tokens
from src.reports.mapping_suggestions.buildings import street_names

"""
Remote tasks about street names, from the OpenStreetMap named highways and addresses datasets

  address_streets   addresses whose addr:street isn't the name (or another name, such as alt_name) of any
                    street within STREET_METRES: one spelt nearly the same as a street nearby (Woodbourn Road,
                    by Woodbourne Road), with that street's name suggested; or no street of that name nearby.
                    Also addresses with a house number but no addr:street or addr:place. Addresses with the
                    same street close together are one suggestion.
  name_variants     streets with ways named in two nearly identical ways where they meet (Balllaquark and
                    Ballaquark), suggesting the name used on more of the street by length. Addresses aren't
                    counted, as they often copy the street's misspelling.

Two names count as nearly identical if they are the same but for spaces (Port Way, Portway), or differ in just
one word, which is spelt with at most MAX_EDITS letters different (one for short words) and isn't a direction
(East, West, Upper ...) or a number. So Queen's Drive East and West, Murrays Lake Drive and Grove, or Beaumont
Road and Seamount Road are taken to be different streets.
"""

# How far from an address its street can be (metres)
STREET_METRES = 500
# Addresses with the same street this close together are one suggestion (metres)
GROUP_METRES = 150
# How close ways with nearly identical names must be to be compared (metres)
TOUCH_METRES = 20
# Most letters added, removed or changed in the differing word (one for words shorter than LONG_WORD)
MAX_EDITS = 2
LONG_WORD = 6

DIFFERENT_WORDS = {"east", "west", "north", "south", "upper", "lower", "old", "new", "middle", "inner", "outer",
                   "top", "bottom", "front", "back", "little", "big", "great", "high", "low"}


def words(name):
    """Words of a name for comparing spellings: lower case, without apostrophes or punctuation (not spelling
    out abbreviations, which would hide a misspelt word)"""
    return re.sub(r"[^a-z0-9 ]", " ", (name or "").lower().replace("'", "").replace("\u2019", "")).split()


def edits(a, b):
    """Letters added, removed or changed to turn one word into the other (Levenshtein distance)"""
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (x != y)))
        previous = current
    return previous[-1]


def nearly_same(a, b):
    wa, wb = words(a), words(b)
    if wa == wb or not wa or not wb:
        return False
    if "".join(wa) == "".join(wb):
        return True
    if len(wa) != len(wb):
        return False
    diffs = [(x, y) for x, y in zip(wa, wb) if x != y]
    if len(diffs) != 1:
        return False
    x, y = diffs[0]
    if x in DIFFERENT_WORDS or y in DIFFERENT_WORDS or x.isdigit() or y.isdigit():
        return False
    return edits(x, y) <= (MAX_EDITS if min(len(x), len(y)) >= LONG_WORD else 1)


def all_names(props):
    """Every name of a street way, as written"""
    names = []
    for key in ["name", "alt_name", "official_name", "loc_name", "short_name"]:
        names += [v.strip() for v in (props.get(key) or "").split(";") if v.strip()]
    return names


def times(n):
    return "once" if n == 1 else f"{n} times"


def suggestion(features, title, status, note, tags=None, current=None):
    props = [p for p, _ in features]
    props.sort(key=lambda p: (p["osm_type"], int(p["osm_id"])))
    return {
        "elements": [{"type": p["osm_type"], "id": p["osm_id"]} for p in props],
        "lat": sum(float(p["lat"]) for p in props) / len(props),
        "lon": sum(float(p["lon"]) for p in props) / len(props),
        "title": title,
        "status": status,
        "note": note,
        "tags": tags or {},
        "current": current or {},
    }


def address_streets(task):
    streets = tag_checks.read("named-highways")
    street_tree = STRtree([g for _, g in streets])
    addresses = tag_checks.read("addresses")

    flagged = []  # (props with the grouping key, geometry)
    for p, g in addresses:
        street = p.get("addr:street")
        if not street:
            if p.get("addr:housenumber") and not p.get("addr:place"):
                flagged.append(({**p, "_key": "missing"}, g))
            continue
        near = street_names(streets[i][0] for i in street_tree.query(g, predicate="dwithin", distance=STREET_METRES))
        if any(tuple(tokens(value)) not in near for value in street.split(";") if value.strip()):
            flagged.append(({**p, "_key": "street:" + street}, g))

    suggestions = []
    for group in tag_checks.group(flagged, "_key"):
        first = group[0][0]
        line = unary_union([g for _, g in group])
        count = f"{len(group)} addresses" if len(group) > 1 else "Address"
        if first["_key"] == "missing":
            nearest = streets[street_tree.nearest(line)][0].get("name")
            suggestions.append(suggestion(
                group, f"{count} near {nearest} with no street", "missing",
                f"House number but no addr:street or addr:place. Nearest street: {nearest}.",
                current={"addr:housenumber": ", ".join(sorted({p['addr:housenumber'] for p, _ in group}))}))
            continue
        street = first["addr:street"]
        near = [streets[i][0] for i in street_tree.query(line, predicate="dwithin", distance=STREET_METRES)]
        known = street_names(near)
        unmatched = [v.strip() for v in street.split(";") if v.strip() and tuple(tokens(v)) not in known]
        candidates = sorted({n for p in near for n in all_names(p) if nearly_same(unmatched[0], n)}) \
            if len(unmatched) == 1 else []
        if len(candidates) == 1:
            suggestions.append(suggestion(
                group, f"{count} on {street}", "typo",
                f"No street called {unmatched[0]} within {STREET_METRES} m, but there is a {candidates[0]}.",
                tags={"addr:street": street.replace(unmatched[0], candidates[0])}, current={"addr:street": street}))
        else:
            also = f" Similar names nearby: {', '.join(candidates)}." if candidates else ""
            suggestions.append(suggestion(
                group, f"{count} on {street}", "unknown",
                f"No street called {' or '.join(unmatched)} within {STREET_METRES} m.{also} The street may be missing or "
                f"named differently in OpenStreetMap, or the address may be wrong.",
                current={"addr:street": street}))

    order = ["typo", "unknown", "missing"]
    suggestions.sort(key=lambda s: (order.index(s["status"]), s["title"].lower()))
    return suggestions


def name_variants(task):
    streets = tag_checks.read("named-highways")
    tree = STRtree([g for _, g in streets])
    addresses = tag_checks.read("addresses")

    # pairs of names used on ways that meet, which are nearly the same
    pairs = defaultdict(set)  # (name, name) -> indexes of the ways with either name near the other
    for i, (p, g) in enumerate(streets):
        for j in tree.query(g, predicate="dwithin", distance=TOUCH_METRES):
            q = streets[j][0]
            if p["name"] < q["name"] and nearly_same(p["name"], q["name"]):
                pairs[(p["name"], q["name"])].update({i, int(j)})

    suggestions = []
    for (a, b), touching in sorted(pairs.items()):
        # the whole of each street near where they meet: its ways joined up from the ones that touch
        area = unary_union([streets[i][1] for i in touching]).buffer(500)
        ways = {name: [streets[i] for i in tree.query(area) if streets[i][0]["name"] == name] for name in (a, b)}
        counts = {name: len(ways[name]) for name in (a, b)}
        line = unary_union([streets[i][1] for i in touching])
        address_counts = {name: sum(1 for p, g in addresses if p.get("addr:street") == name
                                    and g.distance(line) <= 500) for name in (a, b)}
        score = {name: round(sum(g.length for _, g in ways[name])) for name in (a, b)}
        if score[a] == score[b]:
            rare, common = sorted((a, b), key=lambda n: (len(words(n)), n))
            tags = {}
            verdict = "Used equally, so check which is right."
        else:
            rare, common = sorted((a, b), key=lambda n: score[n])
            tags = {"name": common}
            verdict = f"{common} is used on more of the street, so {rare} may be misspelt: check before renaming."
        note = (f"Ways named {a} ({counts[a]}, {score[a]:,} m) and {b} ({counts[b]}, {score[b]:,} m) meet; "
                f"addresses within 500 m use {a} {times(address_counts[a])} and {b} {times(address_counts[b])}. "
                f"{verdict}")
        if address_counts[rare] and tags:
            n = address_counts[rare]
            note += f" Change addr:street on the {'address' if n == 1 else f'{n} addresses'} using {rare} too."
        suggestions.append(suggestion(ways[rare] or [streets[i] for i in touching if streets[i][0]["name"] == rare],
                                      f"{rare} / {common}", None, note, tags=tags, current={"name": rare}))
    suggestions.sort(key=lambda s: s["title"].lower())
    return suggestions
