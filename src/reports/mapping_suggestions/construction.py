import json
import re
from datetime import date
from shapely.geometry import Polygon, shape
from shapely.ops import transform
from src.reports.mapping_suggestions.metres import metres
from src.reports.mapping_suggestions.photos import link, nearest_on, read_sequences

"""
Construction sites to check on the ground

Every landuse=construction area in OpenStreetMap is a site that will need updating once the work is done:
the land use and buildings changed to what was built, or the area removed if work never started. Sites are
listed with what is known about them, those most likely to be out of date first: any whose opening_date has
passed, then by when they were last looked at, the oldest first. That is the later of when the area was last
edited in OpenStreetMap (osm_timestamp) and any check_date or survey:date. Editing the nodes of the area
doesn't change its own timestamp, so moving its outline alone doesn't count as an update.

A site also has a link to Mapillary if photos were taken near it since it was last updated: older ones wouldn't
show anything new.

After a visit, update the site and set check_date to the day of the visit, so it drops down the list.
"""

construction_file = "data/openstreetmap/outputs/construction/construction.geojson"
PLANNING_URL = "https://services.gov.im/planningapplication/services/planning/planningapplicationdetails.iom" \
               "?ApplicationReferenceNumber="

# Statuses, most in need of a visit first: an opening date that has passed, then by years since last updated
STATUSES = {
    "opening-passed": "Opening date passed",
    "over-2-years": "Not updated for over 2 years",
    "1-2-years": "Not updated for 1 to 2 years",
    "recent": "Updated in the last year",
}

PHOTO_METRES = 50  # how close to a site photos were taken: it can be seen from further than a sign can be read

SHOW_TAGS = ["construction", "operator", "start_date", "opening_date", "check_date", "survey:date", "source",
             "note", "website", "ref:planning"]


def year_of(value):
    match = re.search(r"\b(19|20)\d\d\b", value or "")
    return int(match.group(0)) if match else None


def as_date(value):
    """A date from YYYY, YYYY-MM or YYYY-MM-DD (and timestamps), taking the start of a year or month."""
    match = re.match(r"^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", value or "")
    if not match:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2) or 1), int(match.group(3) or 1))
    except ValueError:
        return None


def age_text(days):
    years, months = days // 365, (days % 365) // 30
    if years:
        return f"{years} year{'s' if years > 1 else ''}" + (f" {months} month{'s' if months > 1 else ''}" if months else "")
    return f"{months} month{'s' if months > 1 else ''}" if months else "under a month"


def site_photos(geometry, updated):
    """A link to where the latest photos of a site since it was last updated were taken, if there are any"""
    site = transform(metres, shape(geometry))
    if site.geom_type == "LineString" and site.is_closed:
        site = Polygon(site.coords)
    near = read_sequences().near(site, PHOTO_METRES, since=updated.isoformat())
    if not near:
        return []
    latest = max(near, key=lambda s: s[0]["captured_at"])
    away = round(latest[1].distance(site))
    # where the line crosses the site, the point nearest the middle of it
    point = nearest_on(latest, site if away else site.centroid)
    return [link(f"{away} m from the site" if away else "At the site", point, near, "%B %Y")]


def find(task, today=None):
    today = today or date.today()
    with open(construction_file) as fp:
        sites = [(f["properties"], f["geometry"]) for f in json.load(fp)["features"]]

    suggestions = []
    for p, geometry in sites:
        reasons = []
        edited = as_date(p.get("osm_timestamp"))
        checked_text = p.get("check_date") or p.get("survey:date")
        checked = as_date(checked_text)
        updated = max(d for d in (edited, checked, date(1970, 1, 1)) if d)
        days = (today - updated).days

        opening = as_date(p.get("opening_date"))
        if opening and opening < today:
            status = "opening-passed"
            reasons.append(f"Opening date {p['opening_date']} has passed")
        elif days > 730:
            status = "over-2-years"
        elif days > 365:
            status = "1-2-years"
        else:
            status = "recent"

        if edited:
            reasons.append(f"Last edited {edited.isoformat()}, {age_text((today - edited).days)} ago"
                           + (f" (version {p['osm_version']})" if p.get("osm_version") else ""))
        if checked_text:
            reasons.append(f"Last checked {checked_text}")
        imagery_year = year_of(p.get("source")) if "imagery" in (p.get("source") or "").lower() else None
        if imagery_year:
            reasons.append(f"Mapped from {imagery_year} imagery")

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
            "status": status,
            "note": ". ".join(reasons) + ".",
            "current": {k: p[k] for k in SHOW_TAGS if p.get(k)},
            "tags": {},
            "evidence": evidence,
            "photos": site_photos(geometry, updated),
            "updated": updated.isoformat(),
        })

    order = list(STATUSES)
    suggestions.sort(key=lambda s: (order.index(s["status"]), s["updated"], s["title"].lower()))
    return suggestions
