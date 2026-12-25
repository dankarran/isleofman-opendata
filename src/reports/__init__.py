import os
import json
from src.helpers import log, prompt
from src.reports import manx_street_names, manx_place_names, registered_buildings, postcodes, postboxes, tt_course, \
    company_registrations, planning_applications, land_transactions, gazetteer, mapping_suggestions, urban_landuse, \
    openstreetmap_notes, addresses

"""
Reports: static HTML pages built from the processed datasets

"""

reports_dir = "reports/"

# Where a report's data comes from, shown as badges in the list of reports.
# The key is used for the badge's colour (badge-<key> in assets/style.css).
SOURCES = {
    "osm": "OpenStreetMap",
    "wikidata": "Wikidata",
    "govim": "IoM Government",
    "mapillary": "Mapillary",
}

# title: page headings; short_title: <title> and the list of reports
# sources: keys of SOURCES, for the data the report is built from
REPORTS = [
    {
        "slug": "manx-street-names",
        "title": manx_street_names.TITLE,
        "short_title": manx_street_names.SHORT_TITLE,
        "sources": ["osm"],
        "description": "Which roads in each town, village and hamlet have a Manx name (name:gv) in OpenStreetMap.",
        # summary: longer HTML text for its tile in the list of reports
        "summary": "For each town, village and hamlet, a map of named streets coloured by whether they have a Manx name "
                   "(<code>name:gv</code>) in OpenStreetMap.",
        "build": manx_street_names.manx_street_names,
    },
    {
        "slug": "manx-place-names",
        "title": manx_place_names.TITLE,
        "short_title": manx_place_names.SHORT_TITLE,
        "sources": ["osm"],
        "description": "Every place (towns, villages, localities, farms ...) in OpenStreetMap, labelled with its Manx name (name:gv) where it has one.",
        "summary": "A map of every place in OpenStreetMap, from towns and villages down to localities and farms, "
                   "labelled with its Manx name and coloured by whether it has one (<code>name:gv</code>).",
        "build": manx_place_names.manx_place_names,
    },
    {
        "slug": "registered-buildings",
        "title": registered_buildings.TITLE,
        "short_title": registered_buildings.SHORT_TITLE,
        "sources": ["govim", "osm", "wikidata"],
        "description": "The Protected Buildings Register, how much of it is mapped in OpenStreetMap, with details from Wikidata.",
        "summary": "A map and table of the Protected Buildings Register, showing which buildings are mapped in "
                   "OpenStreetMap, with pictures and details from Wikidata.",
        "build": registered_buildings.registered_buildings,
    },
    {
        "slug": "postcodes",
        "title": postcodes.TITLE,
        "short_title": postcodes.SHORT_TITLE,
        "sources": ["osm"],
        "description": "Postcode districts, sectors and postcodes as mapped in OpenStreetMap, with a summary of each district.",
        "summary": "A map of postcode districts, sectors and postcodes built from addresses in OpenStreetMap, "
                   "with a summary of each district.",
        "build": postcodes.postcodes,
    },
    {
        "slug": "addresses",
        "title": addresses.TITLE,
        "short_title": addresses.SHORT_TITLE,
        "sources": ["osm"],
        "description": "Every address in OpenStreetMap, showing which are full and which are missing a part such as the postcode, with links to suggestions for improving them.",
        "summary": "A map of every address in OpenStreetMap, coloured by whether it is full or missing a part such as "
                   "the postcode, with links to suggestions for improving them.",
        "build": addresses.addresses,
    },
    {
        "slug": "postboxes",
        "title": postboxes.TITLE,
        "short_title": postboxes.SHORT_TITLE,
        "sources": ["osm"],
        "description": "Postboxes in OpenStreetMap, with gaps in the numbering and boxes missing a ref.",
        "summary": "A map and table of postboxes in OpenStreetMap, flagging numbers missing from the sequence "
                   "(possibly unmapped boxes) and postboxes without a <code>ref</code>.",
        "build": postboxes.postboxes,
    },
    {
        "slug": "tt-course",
        "title": tt_course.TITLE,
        "short_title": tt_course.SHORT_TITLE,
        "sources": ["osm"],
        "description": "The TT Mountain Course in OpenStreetMap: its roads, and the corners and milestones along it.",
        "summary": "A map of the Snaefell Mountain Course with mile markers and the named corners, milestones and "
                   "other features along it, flagging gaps in the course and milestones missing from it.",
        "build": tt_course.tt_course,
    },
    {
        "slug": "company-registrations",
        "title": company_registrations.TITLE,
        "short_title": company_registrations.SHORT_TITLE,
        "sources": ["govim", "osm"],
        "description": "Companies and business names registered since 2024, by year and postcode district, mapped at their registered address with its land use.",
        "summary": "A map and sortable list of companies and business names registered since 2024, by year and "
                   "postcode district, placed at their registered address, or as near as can be found, with the land "
                   "use there.",
        "build": company_registrations.company_registrations,
    },
    {
        "slug": "planning-applications",
        "title": planning_applications.TITLE,
        "short_title": planning_applications.SHORT_TITLE,
        "sources": ["govim", "osm"],
        "description": "Planning applications received since 2025, by year, postcode district and type, mapped at their address with its land use.",
        "summary": "A map and sortable list of planning applications received since 2025, for the latest 30 days and "
                   "each year, by postcode district and type of application, placed at their address, or as "
                   "near as can be found, with the land use there.",
        "build": planning_applications.planning_applications,
    },
    {
        "slug": "land-transactions",
        "title": land_transactions.TITLE,
        "short_title": land_transactions.SHORT_TITLE,
        "sources": ["govim", "osm"],
        "description": "Land transactions completed since 2024, by year, postcode district, parish and price, mapped at their address with its land use.",
        "summary": "A map and sortable list of land transactions completed since 2024, for the latest 60 days and "
                   "each year, by postcode district, parish and price, placed at their address, or as near as "
                   "can be found, with the land use there.",
        "build": land_transactions.land_transactions,
    },
    {
        "slug": "gazetteer",
        "title": gazetteer.TITLE,
        "short_title": gazetteer.SHORT_TITLE,
        "sources": ["osm"],
        "description": "A page for each city, town, village and hamlet in OpenStreetMap, with a map and list of its streets.",
        "summary": "A page for each city, town, village and hamlet with a map and list of its streets from OpenStreetMap.",
        "build": gazetteer.gazetteer,
    },
    {
        "slug": "urban-landuse",
        "title": urban_landuse.TITLE,
        "short_title": urban_landuse.SHORT_TITLE,
        "sources": ["osm"],
        "description": "Urban land use areas (residential, commercial, retail, industrial ...) mapped in OpenStreetMap, with their names and the place each is in.",
        "summary": "A map of the urban land use areas mapped in OpenStreetMap, coloured by land use, with their "
                   "names and the city, town, village or hamlet (or parish) each falls within.",
        "build": urban_landuse.urban_landuse,
    },
    {
        "slug": "mapping-suggestions",
        "title": mapping_suggestions.TITLE,
        "short_title": mapping_suggestions.SHORT_TITLE,
        "sources": ["govim", "osm", "mapillary"],
        "description": "Tasks to improve OpenStreetMap, done remotely or by visiting, such as adding postcodes seen in land transaction, planning and company addresses.",
        "summary": "A map of tasks that would improve OpenStreetMap, from home (such as adding postcodes seen in "
                   "land transaction, planning application and company addresses) or in person (such as reading "
                   "Manx names off street signs and checking construction sites).",
        "build": mapping_suggestions.mapping_suggestions,
    },
    {
        "slug": "openstreetmap-notes",
        "title": openstreetmap_notes.TITLE,
        "short_title": openstreetmap_notes.SHORT_TITLE,
        "sources": ["osm", "mapillary"],
        "description": "Open notes left on OpenStreetMap, such as places to check or mistakes to fix, by age and place.",
        "summary": "A map and sortable table of the open notes left on OpenStreetMap, such as places to check or "
                   "mistakes to fix, with their replies and links to nearby street-level photos, coloured by age.",
        "build": openstreetmap_notes.openstreetmap_notes,
    },
]


def reports(interactive=True):
    log("# Reports")

    if interactive:
        update_text = prompt("Regenerate reports? (y/N) ")
        if update_text != "y":
            return

    # other reports link to the mapping suggestions, with the number in each place, so those are built first
    for report in sorted(REPORTS, key=lambda r: r["slug"] != "mapping-suggestions"):
        log(f"Building report: {report['title']}")
        report["updated"] = report["build"](os.path.join(reports_dir, report["slug"]))

    write_index()


def write_index():
    # The publish workflow writes the page listing the reports (reports/index.html on the gh-pages branch), which their
    # headers link to, from this
    listing = [
        {"slug": r["slug"], "title": r["title"], "short_title": r["short_title"], "summary": r.get("summary") or r["description"],
         "sources": [{"key": key, "label": SOURCES[key]} for key in r["sources"]],
         **({"updated": r["updated"]["date"]} if r.get("updated") else {})}
        for r in REPORTS
    ]
    with open(os.path.join(reports_dir, "reports.json"), "w") as fp:
        json.dump(listing, fp, ensure_ascii=False, indent=2)
        fp.write("\n")
