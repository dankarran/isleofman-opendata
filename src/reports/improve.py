import html
import json

"""
Links from other reports to the mapping suggestions for what they show

The Mapping suggestions report writes the number of each task's suggestions, in all (tasks.json) and in each place
(places.json), so it is built before the reports that use this (see reports in __init__.py).
"""

tasks_file = "reports/mapping-suggestions/tasks.json"
places_file = "reports/mapping-suggestions/places.json"
# the mapping suggestions map, from another report's page
REPORT_URL = "../mapping-suggestions/index.html"


def same_name(a, b):
    """Names match ignoring case, apostrophes and Saint/St (OSM has Port Saint Mary and St Johns, the street
    names report Port St Mary and St John's)."""
    def norm(n):
        return " ".join("st" if w in ("saint", "st.") else w for w in n.lower().replace("'", "").split())
    return norm(a) == norm(b)


def read_places():
    """Each place with its tasks that have suggestions there, in the tasks' order:
    [{slug, name, tasks: [{id, title, mode, ask, count}]}]"""
    with open(tasks_file) as fp:
        tasks = json.load(fp)
    with open(places_file) as fp:
        places = json.load(fp)
    return [{"slug": p["slug"], "name": p["name"],
             "tasks": [{"id": t["id"], "title": t["title"], "mode": t["mode"], "ask": t["ask"],
                        "count": p["suggestions"][t["id"]]} for t in tasks if p["suggestions"].get(t["id"])]}
            for p in places]


def task_list(tasks, place_slug):
    """A list of tasks, each linked to its suggestions in the place on the map."""
    items = "".join(
        f"""
          <li><a href="{REPORT_URL}#{t['id']}&amp;place={place_slug}">{html.escape(t['title'])}</a>
            <span class="muted">{t['count']:,}</span></li>""" for t in tasks)
    return f"""
        <ul>{items}
        </ul>"""


def panel(title, count, body):
    """A panel for a map page's sidebar, folded to its title and the number of suggestions until opened."""
    return f"""
      <details class="improve">
        <summary>{html.escape(title)} <span class="muted">{count:,} suggestion{"" if count == 1 else "s"}</span></summary>{body}
      </details>"""
