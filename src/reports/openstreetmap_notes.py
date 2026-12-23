import os
import re
import json
import html
from collections import Counter
from datetime import datetime
from shapely.geometry import Point
from src.helpers import log
from src.reports import places as settlements
from src.reports.updated import format_date
from src.reports.page import breadcrumbs, map_header, page_footer, page_title, site_header
from src.reports.mapping_suggestions.photos import NOTE_METRES, note_photos
from src.reports.urban_landuse import SORT_SCRIPT, groups_in_order, group_key, read_place_areas, OUTSIDE, OUTSIDE_TYPE

"""
OpenStreetMap notes report

The notes open on the Isle of Man when they were last downloaded (src/osm_notes.py), with their replies, coloured by
how long ago they were opened. Each is listed under the city, town, village or hamlet it is in (see places.py), or
the parish for one outside them. Who wrote them isn't in the dataset, so isn't shown; each links to its own page on
openstreetmap.org, where it can be answered.

A note with Mapillary photos taken near it has a link to the latest of them, which says if they were taken since the
note was opened, as those are more likely to answer it (photos.py in mapping_suggestions).

Writes:
  index.html  map of the notes, with a list that can be filtered by place, replies and text
  list.html   table of every note, sortable by any column
"""


# TITLE: page headings; SHORT_TITLE: <title>, the list of reports and breadcrumbs. They're the same unless a report needs
# a longer heading.
TITLE = "OpenStreetMap notes"
SHORT_TITLE = TITLE

notes_file = "data/openstreetmap/outputs/notes/notes.geojson"

# Age when the notes were downloaded: key, label, colour and the most days since it was opened
AGES = [
    ("recent", "Opened in the last 6 months", "#1a9641", 183),
    ("months", "6 months to a year ago", "#0571b0", 365),
    ("year", "1 to 2 years ago", "#e08214", 730),
    ("older", "More than 2 years ago", "#b2182b", None),
]

# What happened with a reply, where it's more than a comment
ACTIONS = {"closed": "Closed", "reopened": "Reopened", "hidden": "Hidden"}

URL_RE = re.compile(r"https?://[^\s<>\"]+")


def openstreetmap_notes(output_dir):
    os.makedirs(output_dir, exist_ok=True)

    with open(notes_file) as fp:
        source = json.load(fp)
    places, parishes = read_place_areas()
    notes = read_notes(source, places, parishes)
    summary = summarise(notes, places, parishes)
    log(f"OpenStreetMap notes: {summary['total']} open, {summary['replied']} with replies")

    updated = {"date": source["timestamp"][:10], "basis": "OpenStreetMap notes"}
    data = {"ages": [{"key": key, "label": label, "colour": colour} for key, label, colour, _ in AGES],
            "actions": ACTIONS, "notes": notes}
    with open(os.path.join(output_dir, "index.html"), "w") as fp:
        fp.write(map_html(summary, data, updated))
    with open(os.path.join(output_dir, "list.html"), "w") as fp:
        fp.write(list_html(summary, notes, updated))
    return updated


"""
Notes
"""


def parse_time(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def age_key(days):
    return next(key for key, _, _, most in AGES if most is None or days <= most)


def area_at(point, areas):
    """The one of areas a point is in, or None. A point in both a town and a place within it is the town's."""
    found = [a for a in areas if a["utm"].intersects(point)]
    return max(found, key=lambda a: "boundary" in a) if found else None


def read_notes(source, places, parishes):
    """The notes, newest first."""
    downloaded = parse_time(source["timestamp"])
    notes = []
    for f in source["features"]:
        p = f["properties"]
        lon, lat = f["geometry"]["coordinates"]
        point = settlements.to_utm(Point(lon, lat))
        place, parish = area_at(point, places), area_at(point, parishes)
        notes.append({
            "id": p["id"],
            "lat": lat,
            "lon": lon,
            "opened": p["opened"][:10],
            "active": p["last_activity"][:10],
            "age": age_key((downloaded - parse_time(p["opened"])).days),
            "text": p["text"],
            "events": [{"date": r["date"][:10], "action": r["action"], "text": r["text"]} for r in p["replies"]],
            # closing or reopening a note without saying anything isn't a reply
            "replies": sum(1 for r in p["replies"] if r["text"]),
            "photos": note_photos(lon, lat, p["opened"]),
            "group": place["name"] if place else group_key(parish),
            "where": place["name"] if place else f"{parish['name']} parish" if parish else "Offshore",
        })
    return sorted(notes, key=lambda n: (n["opened"], n["id"]), reverse=True)


def summarise(notes, places, parishes):
    by_group = Counter(n["group"] for n in notes)
    groups = groups_in_order(places, parishes)
    return {
        "total": len(notes),
        "replied": sum(1 for n in notes if n["replies"]),
        "oldest": min((n["opened"] for n in notes), default=None),
        "groups": [{**g, "count": by_group[g["key"]]} for g in groups if by_group[g["key"]]],
    }


"""
Pages
"""

HEAD = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>{extra}
  <link rel="stylesheet" href="../assets/style.css">
</head>"""


def stats_text(s):
    if not s["total"]:
        return "There were no open notes on OpenStreetMap."
    return (f"{s['total']:,} open notes left on OpenStreetMap, {s['replied']:,} of them with replies. "
            f"The oldest is from {format_date(s['oldest'])}.")


def intro_html(summary):
    return (f"{html.escape(stats_text(summary))} Some may have been closed since. If you know the answer to one, "
            f"open it on OpenStreetMap to reply.")


def map_html(summary, data, updated):
    # the text is whatever people have written, so no < is left for the browser to read as a tag
    data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    extra = """
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
        integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">"""

    def options(rows):
        return "".join(f'<option value="{html.escape(r["key"])}">{html.escape(r["label"])} ({r["count"]})</option>'
                       for r in rows)
    outside = [g for g in summary["groups"] if g["type"] == OUTSIDE_TYPE]
    place_options = "".join(f'<optgroup label="{heading}">{options(rows)}</optgroup>'
                            for heading, rows in settlements.grouped(summary["groups"], lambda g: g["type"]))
    if outside:
        place_options += f'<optgroup label="{OUTSIDE}">{options(outside)}</optgroup>'
    return HEAD.format(title=page_title(SHORT_TITLE), extra=extra) + f"""
<body class="map-page">
  {map_header(TITLE,
               f'<p>{intro_html(summary)} <a href="list.html">Table of every note</a></p>')}
  <div class="layout">
    <aside class="cr-aside">
      <div class="legend" id="legend"></div>
      <div class="cr-controls">
        <select id="place" aria-label="Place"><option value="">Everywhere</option>{place_options}</select>
        <select id="replies" aria-label="Replies">
          <option value="">Any replies</option>
          <option value="none">No replies</option>
          <option value="some">With replies</option>
        </select>
        <select id="sort" aria-label="Sort">
          <option value="newest">Newest first</option>
          <option value="oldest">Oldest first</option>
          <option value="active">Latest activity</option>
        </select>
        <input type="search" id="filter" placeholder="Filter by text or place">
      </div>
      <p class="muted cr-count" id="count"></p>
      <ul id="notes" class="items on-items"></ul>
    </aside>
    <div id="map"></div>
  </div>
  {page_footer(updated)}
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
          integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" crossorigin=""></script>
  <script>const DATA = {data_json};</script>
  <script src="map.js"></script>
</body>
</html>
"""


def linkify(text):
    """Escaped text with its web addresses as links (as in map.js)."""
    out, end = "", 0
    for match in URL_RE.finditer(text):
        url = match.group().rstrip(".,;:!?)'")
        out += html.escape(text[end:match.start()])
        out += f'<a href="{html.escape(url)}" rel="nofollow noopener">{html.escape(url)}</a>'
        end = match.start() + len(url)
    return out + html.escape(text[end:])


def event_html(event):
    action = f"{ACTIONS[event['action']]} " if event["action"] in ACTIONS else ""
    text = f"<br>{linkify(event['text'])}" if event["text"] else ""
    return f'<div class="on-reply"><span class="muted">{action}{format_date(event["date"])}</span>{text}</div>'


def photos_html(photos):
    """A link to Mapillary's map near a note (the same as photoLink in map.js)"""
    if not photos:
        return ""
    url = (f"https://www.mapillary.com/app/?lat={photos['lat']}&lng={photos['lon']}&z=18"
           f"&dateFrom={photos['date']}&dateTo={photos['date']}")
    details = [photos["when"]] + (["360°"] if photos["pano"] else []) + \
        (["since the note was opened"] if photos["since"] else [])
    return (f'<a href="{html.escape(url)}">{html.escape(photos["text"])}</a> '
            f'<span class="muted">{", ".join(details)}</span>')


def list_html(summary, notes, updated):
    e = html.escape
    colours = {key: colour for key, _, colour, _ in AGES}
    rows = []
    for n in notes:
        rows.append(f"""      <tr>
        <td data-sort="{n['opened']}"><span class="dot" style="background:{colours[n['age']]}"></span>{format_date(n['opened'])}</td>
        <td><a href="https://www.openstreetmap.org/note/{n['id']}">{n['id']}</a></td>
        <td data-sort="{e(n['where'])}">{e(n['where'])}</td>
        <td class="on-text">{linkify(n['text'])}{''.join(event_html(r) for r in n['events'])}</td>
        <td class="num">{n['replies']}</td>
        <td data-sort="{n['active']}">{format_date(n['active'])}</td>
        <td data-sort="{n['photos']['date'] if n['photos'] else ''}">{photos_html(n['photos'])}</td>
      </tr>""")

    ages = Counter(n["age"] for n in notes)
    legend = " · ".join(f'<span><span class="dot" style="display:inline-block;background:{colour}"></span> '
                        f'{e(label)}: {ages[key]}</span>' for key, label, colour, _ in AGES if ages[key])

    return HEAD.format(title=page_title(f"{SHORT_TITLE}: table"), extra="") + f"""
<body>
  {site_header()}
  <main class="page wide">
    {breadcrumbs(SHORT_TITLE)}
    <h1>{TITLE}</h1>
    <p>{intro_html(summary)}</p>
    <p class="pb-statuses">{legend}</p>
    <p class="muted">Source: the <a href="../../data/openstreetmap/outputs/notes/">open notes</a> dataset, from the
      OpenStreetMap API. Who wrote each note isn't included here, but is shown on its own page. The places are those in
      the <a href="../gazetteer/index.html">gazetteer</a>. The links to street-level photos are to the latest within
      {NOTE_METRES} m of a note on <a href="https://www.mapillary.com">Mapillary</a>
      (<a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>).</p>
    <table class="cr-table on-table sortable">
      <thead><tr><th aria-sort="descending">Opened</th><th data-type="num">Note</th><th>Place</th><th>Text and replies</th>
        <th class="num" data-type="num">Replies</th><th>Latest activity</th><th>Mapillary photos</th></tr></thead>
      <tbody>
{chr(10).join(rows)}
      </tbody>
    </table>
  </main>
  {page_footer(updated)}
  <script>{SORT_SCRIPT}</script>
</body>
</html>
"""
