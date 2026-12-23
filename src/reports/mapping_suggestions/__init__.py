import os
import glob
import json
import html
from src.helpers import log
from src.reports.updated import generated
from src.reports.page import breadcrumbs, map_header, page_footer, page_title, site_header
from src.reports.places import GROUPS, read_places
from src.reports.mapping_suggestions.tasks import TASKS
from src.reports.mapping_suggestions import tag_checks
from src.reports.mapping_suggestions.address_towns import add_towns
from shapely import prepare
from shapely.geometry import Point, shape
from shapely.ops import nearest_points, transform, unary_union

"""
Mapping suggestions report

Tasks that would improve OpenStreetMap on the Isle of Man, found by comparing it with other datasets or by
looking for features that are likely out of date. Each task is either remote (armchair mapping, from other
data or imagery) or a survey (a visit to check something on the ground). The tasks are set up in tasks.py,
where new ones can be added. A suggestion about a line (such as a street) is marked at the nearest point on
it to its centre, so the marker sits on a street that curves. Each suggestion has the gazetteer's places whose
area its marker is in (none in the countryside, two where areas overlap), for the map's place filter.

Writes:
  data.js         the tasks and their suggestions, for the map
  index.html      map of the suggestions, which can be filtered by remote or survey, task and status, with a
                  list alongside and links to edit each one in iD or JOSM
  list.html       tables of each task's suggestions
  tasks/<id>.geojson
                  each task's suggestions as GeoJSON points, for other tools (such as MapRoulette)
  tasks.json      each task's id, title, mode, whether it asks a question, number of suggestions and the datasets it uses, which the site's
                  Datasets page uses to link each dataset's tile to the tasks that use it
  places.json     the number of each task's suggestions in each city, town and village, which the gazetteer and
                  Manx street names reports use to link to them (improve.py)
"""

# TITLE: page headings; SHORT_TITLE: <title>, the list of reports and breadcrumbs. They're the same unless a report needs
# a longer heading.
TITLE = "Mapping suggestions"
SHORT_TITLE = TITLE

MODES = {"remote": "Remote", "survey": "In person"}
MODE_TEXT = {"remote": "can be done from home (armchair mapping)",
             "survey": "need a visit, to check something on the ground"}

COORD_PRECISION = 6


def check_datasets():
    """Every dataset a task names is in a data/*/datasets.json, as <provider key>:<slug>."""
    known = set()
    for path in glob.glob("data/*/datasets.json"):
        with open(path) as fp:
            listing = json.load(fp)
        known.update(f"{listing['provider']['key']}:{d['slug']}" for d in listing["datasets"] if d.get("slug"))
    unknown = sorted({d for t in TASKS for d in t.get("datasets", []) if d not in known})
    if unknown:
        raise ValueError(f"Mapping suggestions: unknown datasets in tasks.py: {', '.join(unknown)}")


def check_tips():
    """Every task has tips for all its suggestions, and its tips and asks are for statuses (or, for tips, flags) it has."""
    for t in TASKS:
        tips, statuses = set(t.get("tips", {})), set(t.get("statuses", {}))
        if tips - statuses - set(t.get("flags", {})) or not (t.get("how") or (statuses and tips >= statuses)):
            raise ValueError(f"Mapping suggestions: tips in tasks.py don't match the statuses of {t['id']}")
        if set(t.get("asks", {})) - statuses:
            raise ValueError(f"Mapping suggestions: asks in tasks.py don't match the statuses of {t['id']}")


def open_line(g):
    """A line that isn't a closed way: the datasets give areas (buildings, sites) as closed LineStrings"""
    return g.geom_type in ("LineString", "MultiLineString") and not g.is_closed


def snap_to_lines(task, suggestions):
    """Moves the marker of a suggestion about lines (such as a street, often split into several ways) from the
    average of their centres, which is off the line where it curves, to the nearest point on them. The
    geometries come from the OpenStreetMap datasets the task names; a suggestion is left where it is unless
    all its elements are found there and are open lines (not points or areas)."""
    wanted = {(e["type"], str(e["id"])) for s in suggestions for e in s.get("elements", [])}
    geometries = {}
    for ref in task.get("datasets", []):
        provider, slug = ref.split(":", 1)
        path = f"{tag_checks.outputs_dir}{slug}/{slug}.geojson"
        if provider != "osm" or not wanted or not os.path.isfile(path):
            continue
        with open(path) as fp:
            for feature in json.load(fp)["features"]:
                p = feature["properties"]
                key = (p.get("osm_type"), str(p.get("osm_id")))
                if key in wanted and key not in geometries:
                    geometries[key] = transform(tag_checks.metres, shape(feature["geometry"]))

    for s in suggestions:
        found = [geometries.get((e["type"], str(e["id"]))) for e in s.get("elements", [])]
        if not found or None in found or not all(open_line(g) for g in found):
            continue
        at = nearest_points(unary_union(found), tag_checks.to_metres(s["lon"], s["lat"]))[0]
        s["lat"], s["lon"] = at.y / tag_checks.LAT_METRES, at.x / tag_checks.LON_METRES


def add_places(tasks):
    """Sets each suggestion's places, the slugs of those whose area it is in. Returns every place, as
    [{slug, name, type, suggestions: {task id: number}}]."""
    areas = read_places()
    for area in areas:
        prepare(area["geometry"])
    places = [{"slug": place["slug"], "name": place["name"], "type": place["type"], "suggestions": {}}
              for place in areas]
    for task in tasks:
        for s in task["suggestions"]:
            at = Point(s["lon"], s["lat"])
            found = [p for p, area in zip(places, areas) if area["geometry"].covers(at)]
            if found:
                s["places"] = [p["slug"] for p in found]
            for p in found:
                p["suggestions"][task["id"]] = p["suggestions"].get(task["id"], 0) + 1
    return places


def mapping_suggestions(output_dir):
    check_datasets()
    check_tips()
    os.makedirs(os.path.join(output_dir, "tasks"), exist_ok=True)

    tasks = []
    for task in TASKS:
        suggestions = task["find"](task)
        snap_to_lines(task, suggestions)
        for s in suggestions:
            s["lat"], s["lon"] = round(s["lat"], COORD_PRECISION), round(s["lon"], COORD_PRECISION)
        log(f"Mapping suggestions: {task['id']}: {len(suggestions)} suggestions")
        tasks.append({**{k: v for k, v in task.items() if k not in ("find", "options", "datasets")},
                      "suggestions": suggestions})
    added = add_towns(tasks, read_places())
    log(f"Mapping suggestions: added {added['addr:city']} towns ({added['from records']} only from "
        f"records) and {added['addr:country']} countries to address tags")
    places = add_places(tasks)

    for task in tasks:
        with open(os.path.join(output_dir, "tasks", f"{task['id']}.geojson"), "w") as fp:
            json.dump(task_geojson(task), fp, ensure_ascii=False, indent=1)
            fp.write("\n")

    with open(os.path.join(output_dir, "tasks.json"), "w") as fp:
        json.dump([{"id": task["id"], "title": task["title"], "mode": task["mode"], "ask": bool(task.get("ask")),
                    "suggestions": len(t["suggestions"]), "datasets": task.get("datasets", [])}
                   for task, t in zip(TASKS, tasks)], fp, ensure_ascii=False, indent=2)
        fp.write("\n")

    with open(os.path.join(output_dir, "places.json"), "w") as fp:
        json.dump(places, fp, ensure_ascii=False, indent=2)
        fp.write("\n")

    updated = generated()
    with open(os.path.join(output_dir, "data.js"), "w") as fp:
        fp.write("// Written by src/reports/mapping_suggestions; read by map.js\n")
        fp.write(f"const DATA = {json_script({'modes': MODES, 'places': [{'slug': p['slug'], 'name': p['name'], 'type': p['type']} for p in places], 'placeGroups': GROUPS, 'tasks': tasks})};\n")
    with open(os.path.join(output_dir, "index.html"), "w") as fp:
        fp.write(map_html(tasks, updated))
    with open(os.path.join(output_dir, "list.html"), "w") as fp:
        fp.write(list_html(tasks, updated))
    return updated


def json_script(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def element_ref(e):
    return f"{e['type']}/{e['id']}"


def note_url(s):
    return f"https://www.openstreetmap.org/note/{s['osm_note']}"


def task_geojson(task):
    """One point per suggestion, with the OpenStreetMap features to edit and the tags to add."""
    features = []
    for s in task["suggestions"]:
        props = {
            "task": task["id"],
            "title": s["title"],
            "note": s.get("note", ""),
            "osm": ";".join(element_ref(e) for e in s["elements"]),
        }
        if s.get("osm_note"):
            props["note_url"] = note_url(s)
        if s.get("status"):
            props["status"] = s["status"]
        if s.get("flags"):
            props["flags"] = ";".join(s["flags"])
        props.update({f"tag:{k}": v for k, v in s.get("tags", {}).items()})
        props.update({f"current:{k}": v for k, v in s.get("current", {}).items()})
        features.append({"type": "Feature", "properties": props,
                         "geometry": {"type": "Point", "coordinates": [s["lon"], s["lat"]]}})
    return {"type": "FeatureCollection", "features": features}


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

SOURCES = """<p class="muted">Sources: OpenStreetMap (the datasets in
      <a href="../../data/openstreetmap/outputs/">data/openstreetmap/outputs</a>), and the addresses of
      <a href="../../data/gov.im/land-transactions/">land transactions</a>,
      <a href="../../data/gov.im/planning-applications/">planning applications</a> and
      <a href="../../data/gov.im/companies/">Companies Registry</a> registered offices, with links to street-level
      photos from <a href="https://www.mapillary.com">Mapillary</a>
      (<a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>). Suggestions are
      worked out automatically, so check each one before editing: other datasets can be wrong or out of date,
      and OpenStreetMap may have been updated since. Tasks are set up in
      <code>src/reports/mapping_suggestions/tasks.py</code>.</p>"""


def counts_text(tasks):
    by_mode = {m: sum(len(t["suggestions"]) for t in tasks if t["mode"] == m) for m in MODES}
    return " and ".join(f"{by_mode[m]:,} {MODE_TEXT[m]}" for m in MODES) + "."


def intro_text(tasks):
    total = sum(len(t["suggestions"]) for t in tasks)
    return (f"{total:,} suggestions for improving OpenStreetMap from {len(tasks)} tasks: {counts_text(tasks)} "
            f"Pick one to see where it is, what to change and why, with links to edit it. Some ask a "
            f"question, which you can answer with a note instead, without an account.")


def map_html(tasks, updated):
    extra = """
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
        integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">"""
    tabs = '<button data-mode="" class="active">All</button>' + "".join(
        f'<button data-mode="{m}">{html.escape(label)}</button>' for m, label in MODES.items())
    return HEAD.format(title=page_title(SHORT_TITLE), extra=extra) + f"""
<body class="map-page">
  {map_header(TITLE,
               f'<p>{html.escape(intro_text(tasks))} <a href="list.html">Tables of every task</a></p>')}
  <div class="layout">
    <aside class="ms-aside">
      <div class="tabs" id="modes" role="tablist" aria-label="Where the task is done">{tabs}</div>
      <div class="legend" id="legend"></div>
      <div class="cr-controls">
        <select id="place" aria-label="Place"><option value="">Everywhere</option></select>
        <select id="status" aria-label="Status" hidden><option value="">Any status</option></select>
        <input type="search" id="filter" placeholder="Filter by name, address or postcode">
      </div>
      <div class="ms-count"><p class="muted cr-count" id="count"></p><span id="flags"></span></div>
      <ul id="suggestions" class="items ms-items"></ul>
    </aside>
    <div id="map"></div>
  </div>
  {page_footer(updated)}
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
          integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" crossorigin=""></script>
  <script src="data.js"></script>
  <script src="map.js"></script>
</body>
</html>
"""


def osm_links(s):
    if s.get("osm_note"):
        return f'<a href="{note_url(s)}">note {s["osm_note"]}</a>'
    return ", ".join(
        f'<a href="https://www.openstreetmap.org/{element_ref(e)}">{e["type"]} {e["id"]}</a>' for e in s["elements"])


def tags_html(tags):
    return "<br>".join(f"<code>{html.escape(k)}={html.escape(v)}</code>" for k, v in tags.items())


def evidence_html(s):
    e = html.escape
    items = []
    for ev in s.get("evidence", []):
        text = f'<a href="{e(ev["url"])}">{e(ev["text"])}</a>' if ev.get("url") else e(ev["text"])
        extra = f' <span class="muted">{e(ev["address"])}</span>' if ev.get("address") else ""
        items.append(f'{e(ev["source"])}: {text}{extra}')
    more = s.get("evidence_count", len(items)) - len(items)
    if more > 0:
        items.append(f'<span class="muted">and {more:,} more</span>')
    return "<br>".join(items)


def photos_html(s):
    """Links to Mapillary at the places with photos nearby (the same as photoLinks in map.js)"""
    e = html.escape
    items = []
    for p in s.get("photos", []):
        url = (f"https://www.mapillary.com/app/?lat={p['lat']}&lng={p['lon']}&z=18"
               f"&dateFrom={p['date']}&dateTo={p['date']}")
        items.append(f'<a href="{e(url)}">{e(p["text"])}</a> '
                     f'<span class="muted">{p["when"]}{", 360°" if p["pano"] else ""}'
                     f'{", since the note was opened" if p.get("since") else ""}</span>')
    return "Mapillary photos:<br>" + "<br>".join(items) if items else ""


def tips_html(task):
    """All of a task's tips, those for one status labelled with it (popups on the map show only those that apply)"""
    tips = "".join(f"<li>{html.escape({**task.get('statuses', {}), **task.get('flags', {})}[status])}: {tip}</li>"
                   for status, tip in task.get("tips", {}).items())
    general = " ".join(filter(None, [task.get("how"), task.get("photo_tip")]))
    return (f'<ul class="muted">{tips}</ul>' if tips else "") + (f'<p class="muted">{general}</p>' if general else "")


def task_section(task):
    e = html.escape
    statuses, flags = task.get("statuses", {}), task.get("flags", {})

    def status_text(s):
        return ", ".join([statuses.get(s.get("status"), s.get("status") or "")]
                         + [flags[f].lower() for f in s.get("flags", [])])

    def count_text(status):
        found = [s for s in task["suggestions"] if s.get("status") == status]
        flagged = [(label, sum(1 for s in found if f in s.get("flags", []))) for f, label in flags.items()]
        extra = ", ".join(f"{n:,} {e(label.lower())}" for label, n in flagged if n)
        return f"{e(statuses[status])}: {len(found):,}" + (f" ({extra})" if extra else "")

    rows = []
    for s in task["suggestions"]:
        status = f'<td>{e(status_text(s))}</td>' if statuses else ""
        rows.append(f"""      <tr>
        <td>{e(s['title'])}</td>{status}<td>{tags_html(s.get('tags', {}))}</td>
        <td>{e(s.get('note', ''))}{('<br>' + tags_html(s['current'])) if s.get('current') else ''}</td>
        <td>{"<br>".join(filter(None, [evidence_html(s), photos_html(s)]))}</td><td>{osm_links(s)}</td>
      </tr>""")
    counts = ""
    if statuses:
        counts = "<p>" + " · ".join(count_text(k) for k in statuses) + "</p>"
    return f"""
    <h2 id="{task['id']}">{e(task['title'])} <span class="badge ms-mode-{task['mode']}">{MODES[task['mode']]}</span></h2>
    <p>{task['summary']}</p>
    {tips_html(task)}
    <p>{len(task['suggestions']):,} suggestions · <a href="index.html#{task['id']}">Map</a> ·
      <a href="tasks/{task['id']}.geojson">GeoJSON</a></p>
    {counts}
    <table class="pb-table ms-table">
      <thead><tr><th>Feature</th>{'<th>Status</th>' if statuses else ''}<th>Add</th><th>Why</th>
        <th>Evidence</th><th>OpenStreetMap</th></tr></thead>
      <tbody>
{chr(10).join(rows)}
      </tbody>
    </table>"""


def list_html(tasks, updated):
    e = html.escape
    summary_rows = "\n".join(
        f"""      <tr><td><a href="#{t['id']}">{e(t['title'])}</a></td><td>{MODES[t['mode']]}</td>
        <td class="num">{len(t['suggestions']):,}</td><td>{t['summary']}</td>
        <td><a href="index.html#{t['id']}">Map</a> · <a href="tasks/{t['id']}.geojson">GeoJSON</a></td></tr>"""
        for t in tasks)
    return HEAD.format(title=page_title(f"{SHORT_TITLE}: tables"), extra="") + f"""
<body>
  {site_header()}
  <main class="page wide">
    {breadcrumbs(SHORT_TITLE)}
    <h1>{TITLE}</h1>
    <p>{e(intro_text(tasks))}</p>
    {SOURCES}
    <table class="pb-table">
      <thead><tr><th>Task</th><th>Where</th><th class="num">Suggestions</th><th>What it finds</th><th></th></tr></thead>
      <tbody>
{summary_rows}
      </tbody>
    </table>
{''.join(task_section(t) for t in tasks)}
  </main>
  {page_footer(updated)}
</body>
</html>
"""
