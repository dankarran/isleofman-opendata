import json
import re
from datetime import date

"""
Construction sites to check on the ground

Every landuse=construction area in OpenStreetMap is a site that will need updating once the work is done:
the land use and buildings changed to what was built, or the area removed if work never started. Sites are
listed with what is known about them, those most likely to be out of date first:

  - an opening_date that has passed
  - never checked (no check_date or survey:date), or last checked more than STALE_YEARS ago
  - mapped from old aerial imagery (a year in source before STALE_YEARS ago)

After a visit, update the site and set check_date to the day of the visit, so it drops down the list.
"""

construction_file = "data/openstreetmap/outputs/construction/construction.geojson"
PLANNING_URL = "https://services.gov.im/planningapplication/services/planning/planningapplicationdetails.iom" \
               "?ApplicationReferenceNumber="

STALE_YEARS = 1

SHOW_TAGS = ["construction", "operator", "start_date", "opening_date", "check_date", "survey:date", "source",
             "note", "website", "ref:planning"]


def year_of(value):
    match = re.search(r"\b(19|20)\d\d\b", value or "")
    return int(match.group(0)) if match else None


def find(task, today=None):
    today = today or date.today()
    with open(construction_file) as fp:
        sites = [f["properties"] for f in json.load(fp)["features"]]

    suggestions = []
    for p in sites:
        reasons = []
        priority = 0
        opening = p.get("opening_date") or ""
        if opening and opening[:10] < today.isoformat():
            reasons.append(f"Opening date {opening} has passed")
            priority += 3
        checked = p.get("check_date") or p.get("survey:date")
        if not checked:
            reasons.append("Never checked")
            priority += 2
        elif (year_of(checked) or 0) < today.year - STALE_YEARS:
            reasons.append(f"Last checked {checked}")
            priority += 2
        imagery_year = year_of(p.get("source")) if "imagery" in (p.get("source") or "").lower() else None
        if imagery_year and imagery_year < today.year - STALE_YEARS:
            reasons.append(f"Mapped from {imagery_year} imagery")
            priority += 1

        evidence = []
        for ref in re.findall(r"\b\d\d/\d{5}/[A-Z]+\b", " ".join(p.get(k) or "" for k in ("ref:planning", "note"))):
            evidence.append({"source": "Planning application", "text": ref, "url": PLANNING_URL + ref})

        name = p.get("name") or (f"{p['construction'].replace('_', ' ').capitalize()} construction site"
                                 if p.get("construction") else "Construction site")
        suggestions.append({
            "elements": [{"type": p["osm_type"], "id": p["osm_id"]}],
            "lat": float(p["lat"]),
            "lon": float(p["lon"]),
            "title": name,
            "note": ". ".join(reasons) + ("." if reasons else ""),
            "current": {k: p[k] for k in SHOW_TAGS if p.get(k)},
            "tags": {},
            "evidence": evidence,
            "priority": priority,
        })

    suggestions.sort(key=lambda s: (-s["priority"], s["title"].lower()))
    return suggestions
