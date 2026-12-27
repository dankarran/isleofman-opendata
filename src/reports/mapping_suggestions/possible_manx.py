import re
import json
from difflib import SequenceMatcher
from shapely.geometry import shape
from shapely.ops import transform
from src.reports import manx_place_names
from src.reports.mapping_suggestions import tag_checks

"""
Possible Manx names: places and natural features with no name:gv whose name may already be Manx

These are the possible Manx names in the Manx place names report: points whose name contains a common part of Manx
names (MANX_ELEMENTS there). Some are English names that happen to contain one, and some are Manx names in an
anglicised spelling, so the name isn't offered as a tag to add. Where another place of the same name (with or
without "Farm") has a Manx name, it is given in the note, as a guide to the spelling.

A road nearby named after the place is a better sign, if the road has a Manx name with the place's name in it: Fistard
Road is Raad Fistard, and Ballafletcher Road is Raad Balley Fletcher. The two needn't be spelt the same, but have to
be similar, as some roads have an unrelated Manx name (Grenaby Road is Bayr Lhean, wide road). A place whose name has
no common part of Manx names is included too, where a road's Manx name has its name as it is (Bayr Niarbyl).

Places with an English name, or a partly English one, are also included where the road's Manx name translates it: Mount
Rule Road is Raad Cronk Rule. TRANSLATIONS has the words looked for, which keeps out roads with an unrelated Manx name.
"""

STATUSES = {
    "road": "In the Manx name of a road nearby",
    "translated": "Translated in the Manx name of a road nearby",
    "known": "Same name has a Manx name elsewhere",
    "several": "Several Manx elements",
    "one": "One Manx element",
}

highways_file = "data/openstreetmap/outputs/named-highways/named-highways.geojson"
ROAD_METRES = 2000
# How alike a place's name and the one in the road's Manx name have to be, from 0 to 1 (Baldhoon and Vall Dowin are)
MIN_SIMILARITY = 0.5
# Words after the place's name in the English name of a road
ROAD_WORDS = {"road", "lane", "street", "avenue", "drive", "close", "grove", "park", "hill", "way", "walk", "court",
              "crescent", "terrace", "view", "back", "glen", "mews", "place"}
# English words in place names, and the Manx ones a road's Manx name can have for them, including with their first
# letter changed after another word. "-town" is the end of a word (Poortown).
TRANSLATIONS = {
    "mount": {"cronk", "chronk", "slieau", "clieau"},
    "hill": {"cronk", "chronk", "slieau", "clieau"},
    "port": {"purt", "phurt"},
    "bay": {"baie", "vaie"},
    "point": {"gob", "ghob", "kione", "chione", "rheynn"},
    "glen": {"glion", "ghlion", "glen"},
    "park": {"pairk", "phairk"},
    "bridge": {"droghad"},
    "mill": {"mwyllin", "vwyllin"},
    "church": {"keeill", "cheeill", "killey", "skeerey"},
    "north": {"twoaie", "hwoaie"},
    "south": {"jiass", "yiass"},
    "east": {"hiar", "shiar"},
    "west": {"heear", "sheear"},
    "-town": {"balley", "valley"},
}
ARTICLES = {"y", "yn", "ny"}


def key(name):
    return name.lower().removesuffix(" farm").strip()


def words(name):
    return re.findall(r"[^\W\d_]+", name.lower().replace("'", "").replace("\u2019", ""))


def read_roads():
    """Roads with a Manx name, as {name, name_gv, type, id, geometry in metres}"""
    with open(highways_file) as fp:
        features = json.load(fp)["features"]
    return [{"name": p.get("name") or "", "name_gv": p["name:gv"], "type": p["osm_type"], "id": p["osm_id"],
             "geometry": transform(tag_checks.metres, shape(f["geometry"]))}
            for f in features for p in [f["properties"]] if p.get("name:gv")]


def similarity(place, road):
    """How alike a place's name is to the one in a road's Manx name, from 0 to 1, or 0 if it isn't named after it"""
    place, english, manx = words(key(place)), words(road["name"]), words(road["name_gv"])
    # without the word for road, and any article after it
    without = manx[2:] if manx[1:2] and manx[1] in ARTICLES else manx[1:]
    if place and place in (manx, without):
        return 1
    if not place or english[:len(place)] != place or not set(english[len(place):]) <= ROAD_WORDS:
        return 0
    return max(SequenceMatcher(None, "".join(place), "".join(name)).ratio() for name in (manx, without))


def translates(place, road):
    """1 if a road is named after a place and its Manx name translates part of the place's name, otherwise 0"""
    place, english, manx = words(key(place)), words(road["name"]), set(words(road["name_gv"]))
    tail = english[len(place):]
    if not place or english[:len(place)] != place or not set(tail) <= ROAD_WORDS:
        return 0
    # words also in the rest of the road's name, such as Glen Road, could be what is translated
    parts = [word for word in place if word in TRANSLATIONS and word not in tail]
    town = any(word.endswith("town") and word != "town" for word in place)
    if len(place) > 1 and any(TRANSLATIONS[word] & manx for word in parts) or town and TRANSLATIONS["-town"] & manx:
        return 1
    return 0


def named_road(p, roads, alike=similarity):
    """The road nearby whose Manx name is most alike to the place's name, with its metres away, or None. alike is the
    function that compares them."""
    at = tag_checks.to_metres(p["lon"], p["lat"])
    found = []
    for road in roads:
        score = alike(p["name"], road)
        if score >= MIN_SIMILARITY and (metres := road["geometry"].distance(at)) <= ROAD_METRES:
            found.append((-score, metres, road["id"], road))
    if not found:
        return None
    score, metres, _, road = min(found, key=lambda f: f[:3])
    return {**road, "similarity": -score, "metres": round(metres)}


def find(task):
    points = manx_place_names.read_points()
    roads = read_roads()
    known = {}
    for p in points:
        if p["name_gv"]:
            known.setdefault(key(p["name"]), set()).add(p["name_gv"])

    suggestions = []
    for p in points:
        if p["name_gv"]:
            continue
        road, translated = named_road(p, roads), None
        # one only partly like it is more likely a translation, unless the place's name looks Manx
        if not road or (p["status"] != "possible" and road["similarity"] < 1):
            road = translated = named_road(p, roads, translates)
        if p["status"] != "possible" and not road:
            continue
        # not those that are only part of another, such as the ren in gren
        elements = [m.strip() for m in p["elements"] if not any(m != o and m in o for o in p["elements"])]
        elsewhere = sorted(known.get(key(p["name"]), []))
        note = "No Manx name mapped" + (f", but the name contains {' and '.join(elements)}." if elements else ".")
        if road:
            distance = f"{road['metres']} m away" if road["metres"] else "beside it"
            note += f" {road['name'] or 'A road'}, {distance}, has the Manx name {road['name_gv']}."
        if elsewhere:
            note += f" Another place of this name has the Manx name {' or '.join(elsewhere)}."
        suggestions.append({
            "elements": [{"type": p["type"], "id": p["id"]}],
            "lat": p["lat"], "lon": p["lon"],
            "title": p["name"],
            "status": "translated" if translated else "road" if road else "known" if elsewhere else "several" if len(elements) > 1 else "one",
            "note": note,
            "current": {p["key"]: p["place"]},
            "tags": {},
            **({"evidence": [{"source": "Road", "text": road["name_gv"], "address": road["name"], "value": "",
                              "url": f"https://www.openstreetmap.org/{road['type']}/{road['id']}"}]} if road else {}),
        })
    order = list(STATUSES)
    suggestions.sort(key=lambda s: (order.index(s["status"]), s["title"].lower()))
    return suggestions
