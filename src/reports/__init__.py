import os
import json
from src.helpers import log, prompt
from src.reports.manx_street_names import manx_street_names
from src.reports.registered_buildings import registered_buildings
from src.reports.postcodes import postcodes
from src.reports.postboxes import postboxes
from src.reports.updated import format_date

"""
Reports: static HTML pages built from the processed datasets

"""

reports_dir = "reports/"

REPORTS = [
    {
        "slug": "manx-street-names",
        "title": "Manx street names",
        "description": "Which roads in each town and village have a Manx name (name:gv) in OpenStreetMap.",
        # summary: longer HTML text for the card on the site's home page
        "summary": "For each town and village, a map of named streets coloured by whether they have a Manx name "
                   "(<code>name:gv</code>) in OpenStreetMap.",
        "build": manx_street_names,
    },
    {
        "slug": "registered-buildings",
        "title": "Registered buildings",
        "description": "The Protected Buildings Register, how much of it is mapped in OpenStreetMap, with details from Wikidata.",
        "summary": "A map and table of the Protected Buildings Register, showing which buildings are mapped in "
                   "OpenStreetMap, with pictures and details from Wikidata.",
        "build": registered_buildings,
    },
    {
        "slug": "postcodes",
        "title": "Postcodes",
        "description": "Postcode districts, sectors and postcodes as mapped in OpenStreetMap, with a summary of each district.",
        "summary": "A map of postcode districts, sectors and postcodes built from addresses in OpenStreetMap, "
                   "with a summary of each district.",
        "build": postcodes,
    },
    {
        "slug": "postboxes",
        "title": "Postboxes",
        "description": "Postboxes in OpenStreetMap, with gaps in the numbering and boxes missing a ref.",
        "summary": "A map and table of postboxes in OpenStreetMap, flagging numbers missing from the sequence "
                   "(possibly unmapped boxes) and postboxes without a <code>ref</code>.",
        "build": postboxes,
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
        report["updated"] = report["build"](os.path.join(reports_dir, report["slug"]))

    write_index()


def write_index():
    items = "\n".join(
        f'      <li><a href="{r["slug"]}/index.html">{r["title"]}</a> - {r["description"]}'
        + (f' <span class="muted">Updated {format_date(r["updated"]["date"])}</span>' if r.get("updated") else "")
        + '</li>'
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

    # The publish workflow builds the report cards on the site's home page from this
    listing = [
        {"slug": r["slug"], "title": r["title"], "summary": r.get("summary") or r["description"],
         **({"updated": r["updated"]["date"]} if r.get("updated") else {})}
        for r in REPORTS
    ]
    with open(os.path.join(reports_dir, "reports.json"), "w") as fp:
        json.dump(listing, fp, ensure_ascii=False, indent=2)
        fp.write("\n")
