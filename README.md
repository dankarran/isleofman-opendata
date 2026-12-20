# Isle of Man open data

This project aims to take open data for the Isle of Man and create new data products from it.

## Datasets

  * :file_folder: [Companies](https://github.com/dankarran/isleofman-opendata/tree/main/data/gov.im/companies/)
  * :file_folder: [Land transactions](https://github.com/dankarran/isleofman-opendata/tree/main/data/gov.im/land-transactions/)
  * :file_folder: [Planning applications](https://github.com/dankarran/isleofman-opendata/tree/main/data/gov.im/planning-applications/)
  * :file_folder: [Registered Buildings](https://github.com/dankarran/isleofman-opendata/tree/main/data/gov.im/registered-buildings/)
  * :file_folder: [OpenStreetMap](https://github.com/dankarran/isleofman-opendata/tree/main/data/openstreetmap/)
  * :file_folder: [Microsoft Global ML Building Footprints](https://github.com/dankarran/isleofman-opendata/tree/main/data/microsoft/global-ml-building-footprints/)
  * :file_folder: [Mapillary image sequences](https://github.com/dankarran/isleofman-opendata/tree/main/data/mapillary/)

See individual README files in relevant part of `data` directory for further details.

## Reports

Static HTML pages built from the datasets, in the `reports` directory (open `reports/index.html`, or serve the repository with `python3 -m http.server`).

  * Manx street names: for each town and village, a map of named streets (footways, cycleways and paths only if they already have a Manx name), coloured by whether they have a Manx name (`name:gv`) in OpenStreetMap. Places are listed in `src/reports/manx_street_names.py`.
  * Manx place names: a map of every named `place=*` and `natural=*` point in OpenStreetMap (towns and villages down to localities and farms, plus peaks, bays, headlands and other natural features; areas and lines are left out), labelled with its Manx name (`name:gv`), or its `name` where it has none, and coloured by whether it has a Manx name, flagging places without `name:gv` whose name contains a common Manx element (such as `bal`, `cronk` or `beg`) as a possible Manx name. Links to the English and Manx Wikipedia pages through the OSM `wikidata` tag (cached in `data/wikidata/manx-place-names.json`). Filters for cities, towns and villages or the smaller places, with a table page of counts by type of place and by parish, town and village (the `admin_level=8` boundaries in the OpenStreetMap admin boundaries dataset, with places just offshore counted in the nearest area), and the places listed under each.
  * Postboxes: a map and tables of postboxes in OpenStreetMap, flagging numbers missing from the `ref` sequence (with nearby unnumbered postboxes that might fill them), postboxes without a `ref` (separating `ref:signed=no`), duplicate refs and refs that aren't numbers.
  * Registered buildings: a map and table of the gov.im Protected Buildings Register, showing which buildings are mapped in OpenStreetMap (`ref:registered_building`) and adding details from Wikidata (picture, inception, architect, Wikipedia links) through the OSM `wikidata` tag. Wikidata answers are cached in `data/wikidata/registered-buildings.json` so the report can be rebuilt offline.
  * New company registrations: companies, business names, foundations and partnerships registered since 2024 that are still live in the Companies Registry index, with counts by year, postcode district of the registered address, type of registration, month and land use. A map places each company at its registered postcode (on an OpenStreetMap address with that postcode, or inside the postcode area where only that is mapped; where the postcode isn't in OpenStreetMap, at an approximate location inside its sector plus alpha or sector boundary from the Postcodes report, shown as a ring), coloured by the urban land use area (`landuse=*`) the point falls in, with a list that can be filtered by type and sorted by date or name. A table page lists the companies, sortable by any column. Both pages have a tab for each year and for the latest 30 days, and load each year's companies from their own data file (`data-<year>.js`) only when it is opened, so the pages stay small as years are added. The summary page lists the busiest registered postcodes and the postcodes not yet in OpenStreetMap, each linked to the smallest area around it on the Postcodes report's map (its sector plus alpha, sector or district). It also lists the buildings behind the non-geographic (IM99) postcodes, to help map them: the registered addresses of live companies with an IM99 postcode, without the PO Box and grouped by postcode (addresses written differently for the same building are merged), with the geographic postcode other companies (live or dissolved) give for the same building and a link to edit there in OpenStreetMap. The Postcodes map opens at a district, sector or postcode given after `#` in its address, such as `postcodes/index.html#IM2%204D`.
  * New planning applications: planning applications received since 2025, from the Idox weekly lists, with counts by year, postcode district, type of application (from the letters at the end of the reference), month and land use. Like the New company registrations report, a map places each application at the postcode at the end of its address, or at an approximate location in its sector plus alpha or sector where the postcode isn't in OpenStreetMap, coloured by the urban land use area the point falls in, with a list that can be filtered by type. A table page lists the applications, sortable by any column. Both open on the latest 30 days, with a tab for each year. Each application's proposal and address are shown separately, read from the saved Idox lists, which is why the report starts in 2025. The summary page lists the postcodes not yet in OpenStreetMap.
  * New land transactions: land transactions completed since 2024, from the monthly Land Registry transaction report, dated by their completion date (`MinCompletionDate`) with the acquisition date alongside, with counts and median prices by year and postcode district, and counts by parish, price band, month and land use. Like the New planning applications report, a map places each transaction at its postcode, or at an approximate location in its sector plus alpha or sector where the postcode isn't in OpenStreetMap, coloured by the urban land use area the point falls in, with a list that can be filtered by price band and sorted by date or price. A table page lists the transactions, sortable by any column. Both open on the latest 60 days (long enough to always span more than one monthly refresh), with a tab for each year. The summary page lists the postcodes not yet in OpenStreetMap.
  * Gazetteer: a page for each city, town and village in OpenStreetMap (`place=city`, `town` or `village`), with an interactive map and a list of its streets. A place's area is worked out as in the Manx street names report (its town or village boundary, else its mapped outline or a circle around its centre, with villages taking in nearby residential streets), and every way with the same name in a place is treated as one street, noting streets whose ways don't join up. Pavements and footpaths named after the road they run beside or join are left out as part of that street; other named paths are included as streets of their own, such as streets mapped as footways, and terraces along a street (a path named after a road is kept where it mostly runs beside a road with a different name, as at Drury Terrace on Ballaquayle Road, which has a side street with the same name). Each page has a static map image (`images/<place>.png`, drawn with Pillow from the OpenStreetMap data) used as its link preview (`og:image`) and on the index page. A street can be linked to after `#` in the page address, such as `ramsey.html#poyll-dooey-road`.
  * Urban land use: a map of the urban land use areas in OpenStreetMap (`landuse=residential`, `commercial`, `retail`, `industrial`, `construction`, `brownfield` and other urban uses such as `railway` and `religious`, from the urban-landuse dataset), in the same colours as the land use on the company registrations, planning applications and land transactions maps, with each area's name where it has one and the city, town or village it falls within. Places' areas are worked out as in the Gazetteer (with villages taking in the land nearer them than any other place within 1 km of their centre), and an area is counted in the place it overlaps most; areas outside every town and village are grouped by the parish they're in. The map's list can be filtered by place (also given after `#` in the page address, such as `urban-landuse/index.html#Ramsey`), land use and name, and a table page gives the hectares of each land use in each place and lists every area, sortable by any column.
  * TT course: a map of the Isle of Man TT Mountain Course (OpenStreetMap relation 188240) with mile markers and the named corners, milestones and other features along it, measured from the start line, with tables of the course roads and features. Flags gaps in the course (roads missing from the relation), milestones beside the course that aren't in the relation, and untagged members.
  * Mapping suggestions: tasks that would improve OpenStreetMap, each either remote (armchair mapping) or in person (a visit to check something on the ground), on a map that can be filtered by where, task and status, with links to edit each one in iD or JOSM (JOSM through its remote control, adding the suggested tags), a table page and a GeoJSON file for each task. Tasks are set up in `src/reports/mapping_suggestions/tasks.py`, where new ones can be added: simple ones that look for features with some tags but not others (`tag_check`) need no code of their own. So far: adding `addr:postcode` to OpenStreetMap addresses that match a land transaction address, a planning application address or a Companies Registry registered address, with a `source:addr:postcode` naming the dataset (the first of those three where more than one agrees) (house number or name and street, kept only near features that already have that postcode, or ones in its sector where it isn't mapped yet, with a confidence from how near, a top level for postcodes not yet in OpenStreetMap that are close to others in their sector plus alpha, and conflicts where the datasets disagree); fixing the street names of addresses whose `addr:street` isn't any name of a street within 500 m (`name`, `alt_name`, `name:en`, `name:gv` and others; suggesting a street nearby spelt nearly the same), or that have a house number but no street; checking street names spelt two nearly identical ways where their ways meet (suggesting the spelling used on more of the street); drawing the buildings in residential areas (`landuse=residential`) with none mapped yet, largest first; improving farms mapped as `place=farm` (naming the farmyard a farm node is in or next to, drawing a farmyard where there's none, adding a `postal_code` or a full address on the farmyard from land transactions, planning applications or company addresses with the farm's name, with or without "Farm", whose postcode is near the farm, and drawing the buildings in farmyards with none, from the new `farmyards` OpenStreetMap dataset); resolving `fixme` notes (the oldest first, the same note on features close together taken together); reading the Manx name off signs where a feature has `name:gv:signed=yes` but no `name:gv` (from the new `manx-names-signed` OpenStreetMap dataset); checking the signs of named streets with neither `name:gv` nor `name:gv:signed` for a Manx name, those within 100 m of a street that has one first (the ways of a street are taken together, so a street with either tag on any of its ways is left out); finding the names of rural buildings (outside the urban land use areas, within 200 m of a named road, with no name or address; buildings within 50 m of each other taken together); adding house numbers along streets that are mostly in urban areas, with at least 3 buildings within 50 m but fewer than 3 addresses mapped (with a house number or name, and an `addr:street` that is the street's `name`, or another of its names such as `alt_name`); and checking construction sites (`landuse=construction`), those with a passed `opening_date` first, then those not edited in OpenStreetMap or checked (`check_date`) for longest.

## Open data providers

  * [Isle of Man Government](https://www.gov.im/about-the-government/government/open-data/)
  * [OpenStreetMap](https://www.openstreetmap.org/#map=10/54.2283/-4.5792)
  * [Microsoft](https://github.com/microsoft/GlobalMLBuildingFootprints)
  * [Mapillary](https://www.mapillary.com)

## TODO

  * License options
    * No additional rights claimed on data beyond original license
    * Code probably opensource MIT license

## Updating data

The update script (`update.py`) can be run in two modes: interactive or argument-driven.

### Install packages

Setup virtualenv
```
python3 -m venv .venv
source .venv/bin/activate
```

Ensure `pip` is up-to-date
```
python3 -m pip install --upgrade pip
```

Install requirements
```
python3 -m pip install -r requirements.txt
```

### Interactive Mode

To run in interactive mode, which will prompt you for each major data category, simply run the script without any arguments:

```bash
python update.py
```

The script will ask whether you want to update each dataset (Companies, Land Transactions, etc.).

### Argument-driven Mode

To run specific updates without interactive prompts, you can use command-line arguments. This is useful for automated or targeted updates. Providing any argument will disable interactive mode.

**General dataset updates:**

*   `--land-transactions`: Run the Land Transactions update.
*   `--planning-applications`: Run the full Planning Applications update.
*   `--openstreetmap`: Run the full OpenStreetMap update. Downloads the daily [Geofabrik Isle of Man extract](https://download.geofabrik.de/europe/isle-of-man.html) and runs the queries in `data/openstreetmap/sources/sources.json` against it locally. Datasets under `relations` in that file are built from a single relation instead (such as the TT course): its members in order, with its roads joined into one line. Datasets under `boundaries` are boundary relations (such as the parishes) with their ways joined into polygons. Datasets under `areas` are polygons in the same way, from closed ways as well as relations (such as urban land use). Every feature records when it was last edited in OpenStreetMap and its version (`osm_timestamp` and `osm_version` in the CSV files and the tag query GeoJSON files, `@timestamp` and `@version` in the relation and area GeoJSON files). For a way or relation this is when the way or relation itself was last changed, which moving its nodes doesn't change.
*   `--global-ml-building-footprints`: Run the Global ML Building Footprints update.
*   `--mapillary`: Run the Mapillary image sequences update: where and when the island's street-level photos were taken, whether they're 360° and their resolution. Needs a Mapillary client access token in `MAPILLARY_ACCESS_TOKEN` or `.env` (see the [Mapillary README](https://github.com/dankarran/isleofman-opendata/tree/main/data/mapillary/)).
*   `--reports`: Regenerate the HTML reports in `reports/`.

**Granular task updates:**

* Companies
  * `--companies-latest`: Run the Companies Registry latest update.
  * `--companies-unindexed`: Fetch additional company details for latest companies.
  * `--companies-latest-details`: Run the unindexed company number search.
  * `--companies-details-live`: Run the company details lookup for live companies.
  * `--companies-details-non-live`: Run the company details lookup for non-live companies.
  * `--companies-details-new`: Run the company details lookup for new companies not previously fetched.
* Planning
  * `--update-weekly-planning`: Run only the weekly planning application list update.
  * `--update-annual-planning`: Run only the annual planning application list update.
* OpenStreetMap
  * `--openstreetmap-overpass`: Run the OpenStreetMap update by querying the Overpass API instead of using the Geofabrik extract (slower, but up to the minute rather than daily).
  * `--generate-postcode-boundaries`: Run only the postcode boundary generation from OpenStreetMap data.
  * `--openstreetmap-markdown`: Run only the OpenStreetMap markdown generation.

**Configuration:**

* Land Transactions
  * `--land-transactions-skip-download`: Skip download of file (e.g. if manual processing required first)

* Companies
  * `--companies-details-min-sleep`: Minimum sleep time (default 1s)
  * `--companies-details-max-sleep`: Minimum sleep time (default 3s)
  * `--companies-details-force`: Force re-checking details for companies already fetched

You can combine multiple arguments. For example, to run a weekly/monthly update:

```bash
python update.py --companies-latest --companies-unindexed --companies-latest-details --land-transactions --openstreetmap --generate-postcode-boundaries --reports
```

## Other resources

  * [Humanitarian Data Exchange (HDX)](https://data.humdata.org)
    * [Isle of Man datasets](https://data.humdata.org/group/imn)
  * [Traveline National Dataset (TNDS)](https://www.travelinedata.org.uk/traveline-open-data/traveline-national-dataset/) - bus timetable data

## License

  * Contains public sector information licensed under the [Isle of Man Open Government Licence](https://www.gov.im/about-this-site/open-government-licence/).
  * Contains data from [OpenStreetMap](https://www.openstreetmap.org/#map=10/54.2283/-4.5792) licensed under the [Open Database License](https://www.openstreetmap.org/copyright).
  * Contains data from Microsoft licensed under the Open Data Commons [Open Database License](https://opendatacommons.org/licenses/odbl/) (ODbL).
  * Contains data from [Mapillary](https://www.mapillary.com) licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).