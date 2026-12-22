from src.reports import manx_place_names

"""
Possible Manx names: places and natural features with no name:gv whose name may already be Manx

These are the possible Manx names in the Manx place names report: points whose name contains a common part of Manx
names (MANX_ELEMENTS there). Some are English names that happen to contain one, and some are Manx names in an
anglicised spelling, so the name isn't offered as a tag to add. Where another place of the same name (with or
without "Farm") has a Manx name, it is given in the note, as a guide to the spelling.
"""

STATUSES = {
    "known": "Same name has a Manx name elsewhere",
    "several": "Several Manx elements",
    "one": "One Manx element",
}


def key(name):
    return name.lower().removesuffix(" farm").strip()


def find(task):
    points = manx_place_names.read_points()
    known = {}
    for p in points:
        if p["name_gv"]:
            known.setdefault(key(p["name"]), set()).add(p["name_gv"])

    suggestions = []
    for p in points:
        if p["status"] != "possible":
            continue
        # not those that are only part of another, such as the ren in gren
        elements = [m.strip() for m in p["elements"] if not any(m != o and m in o for o in p["elements"])]
        elsewhere = sorted(known.get(key(p["name"]), []))
        note = f"No Manx name mapped, but the name contains {' and '.join(elements)}."
        if elsewhere:
            note += f" Another place of this name has the Manx name {' or '.join(elsewhere)}."
        suggestions.append({
            "elements": [{"type": p["type"], "id": p["id"]}],
            "lat": p["lat"], "lon": p["lon"],
            "title": p["name"],
            "status": "known" if elsewhere else "several" if len(elements) > 1 else "one",
            "note": note,
            "current": {p["key"]: p["place"]},
            "tags": {},
        })
    order = list(STATUSES)
    suggestions.sort(key=lambda s: (order.index(s["status"]), s["title"].lower()))
    return suggestions
