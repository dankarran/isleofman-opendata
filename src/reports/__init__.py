import os
from src.helpers import log, prompt
from src.reports.manx_street_names import manx_street_names
from src.reports.registered_buildings import registered_buildings

"""
Reports: static HTML pages built from the processed datasets

"""

reports_dir = "reports/"

REPORTS = [
    {
        "slug": "manx-street-names",
        "title": "Manx street names",
        "description": "Which roads in each town and village have a Manx name (name:gv) in OpenStreetMap.",
        "build": manx_street_names,
    },
    {
        "slug": "registered-buildings",
        "title": "Registered buildings",
        "description": "The Protected Buildings Register, how much of it is mapped in OpenStreetMap, with details from Wikidata.",
        "build": registered_buildings,
    },
]


def reports(interactive=True):
    log("# Reports")

    if interactive:
        update_text = prompt("Regenerate reports? (y/N) ")
        if update_text != "y":
            return

    for report in REPORTS:
        log(f"Building report: {report['title']}")
        report["build"](os.path.join(reports_dir, report["slug"]))

    write_index()


def write_index():
    items = "\n".join(
        f'      <li><a href="{r["slug"]}/index.html">{r["title"]}</a> - {r["description"]}</li>'
        for r in REPORTS
    )
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Isle of Man open data reports</title>
  <link rel="stylesheet" href="assets/style.css">
</head>
<body>
  <main class="page">
    <h1>Isle of Man open data reports</h1>
    <ul>
{items}
    </ul>
  </main>
</body>
</html>
"""
    with open(os.path.join(reports_dir, "index.html"), "w") as fp:
        fp.write(html)
