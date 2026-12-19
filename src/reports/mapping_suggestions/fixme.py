from datetime import date
from src.reports.mapping_suggestions import tag_checks
from src.reports.mapping_suggestions.construction import age_text, as_date

"""
Fixme notes to resolve

Every node and way in OpenStreetMap with a fixme (or FIXME) tag: a note left by a mapper about something they
weren't sure of, or couldn't finish. Some can be resolved from home (with imagery or other open data), others
need a visit. The same note on features close together (five walls marked "what is this?") is one suggestion.

Listed with the oldest first, by when the feature was last edited in OpenStreetMap (osm_timestamp): the older a
note, the more likely it has been dealt with but not removed, or been forgotten.
"""

STATUSES = {
    "over-5-years": "Not edited for over 5 years",
    "2-5-years": "Not edited for 2 to 5 years",
    "recent": "Edited in the last 2 years",
}

FIXME_KEYS = ["fixme", "FIXME"]
# Tags that say what a feature is, the first one found naming it when it has no name
KIND_KEYS = ["amenity", "shop", "tourism", "leisure", "historic", "man_made", "office", "craft", "emergency",
             "public_transport", "railway", "highway", "waterway", "natural", "landuse", "place", "power",
             "barrier", "building", "boundary"]
SHOW_TAGS = ["name"] + KIND_KEYS + ["addr:housenumber", "addr:housename", "addr:street", "note", "source"]


def kind(p):
    """What a feature is, from its tags: Footway, Building, an address, or Untagged node or way"""
    for key in KIND_KEYS:
        value = p.get(key)
        if value:
            if value == "yes":
                return key.replace("_", " ").capitalize()
            return value.split(";")[0].replace("_", " ").capitalize()
    street = p.get("addr:street") or p.get("addr:place")
    house = " ".join(v for v in (p.get("addr:housenumber") or p.get("addr:housename"), street) if v)
    if house:
        return house
    if not any(k not in ("lat", "lon", "fixme", "FIXME", "source", "note") and not k.startswith(("osm_", "_")) for k in p):
        return f"Untagged {p.get('osm_type', 'feature')}"
    return "Feature"


def find(task, today=None):
    today = today or date.today()
    features = []
    for p, g in tag_checks.read("fixme"):
        text = next((p[k].strip() for k in FIXME_KEYS if p.get(k)), "")
        if text:
            features.append(({**p, "_fixme": text.lower()}, g))

    suggestions = []
    for group in tag_checks.group(features, "_fixme"):
        props = sorted((p for p, _ in group), key=lambda p: (p["osm_type"], int(p["osm_id"])))
        first = props[0]
        text = next(first[k].strip() for k in FIXME_KEYS if first.get(k))
        edited = max((d for d in (as_date(p.get("osm_timestamp")) for p in props) if d), default=None)
        days = (today - edited).days if edited else None
        if days is None or days > 5 * 365:
            status = "over-5-years"
        elif days > 2 * 365:
            status = "2-5-years"
        else:
            status = "recent"

        names = sorted({p["name"] for p in props if p.get("name")})
        title = names[0] if len(names) == 1 else kind(first)
        if len(props) > 1:
            title = f"{title} ({len(props)} features)"
        note = f"Fixme: \u201c{text}\u201d."
        if edited:
            note += (f" Last edited {edited.isoformat()}, {age_text(days)} ago"
                     + (f" (version {first['osm_version']})" if len(props) == 1 and first.get("osm_version") else "")
                     + ".")

        suggestions.append({
            "elements": [{"type": p["osm_type"], "id": p["osm_id"]} for p in props],
            "lat": sum(float(p["lat"]) for p in props) / len(props),
            "lon": sum(float(p["lon"]) for p in props) / len(props),
            "title": title,
            "status": status,
            "note": note,
            "current": {k: first[k] for k in FIXME_KEYS + SHOW_TAGS if first.get(k)},
            "tags": {},
            "edited": edited.isoformat() if edited else "",
        })

    order = list(STATUSES)
    suggestions.sort(key=lambda s: (order.index(s["status"]), s["edited"], s["title"].lower()))
    for s in suggestions:
        del s["edited"]
    return suggestions
