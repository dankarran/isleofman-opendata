# Instructions

The project is intended to be useful without having to install or update anything yourself. However, if you wish to do so, this page should be useful.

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

*   `--land-transactions`: Run the Land Transactions update. Finds the current CSV link on the gov.im page and updates `sources.json` if it has changed; if not, the update is skipped.
*   `--planning-applications`: Run the full Planning Applications update.
*   `--addressing`: Split the addresses in companies and planning applications into their parts (house number, street, town ...), in each one's `outputs/addressing` folder. This is also done whenever those are updated, so is only needed to use the latest street and place names after an OpenStreetMap or land transactions update.
*   `--registered-buildings`: Download the Protected Buildings Register from its [gov.im page](https://pabc.gov.im/rbc/registered-buildings-and-conservation/protected-buildings-register/), and the list of [de-registered buildings](https://pabc.gov.im/rbc/registered-buildings-and-conservation/de-registered/), to `register.csv`, logging any buildings added, changed or removed since the last run. The other registered buildings files (`index.csv`, where the report gets details such as architects, and the text extracted from the registration documents) aren't updated by this. Follow it with `--reports` to update the report.
*   `--openstreetmap`: Run the full OpenStreetMap update. Downloads the daily [Geofabrik Isle of Man extract](https://download.geofabrik.de/europe/isle-of-man.html) and runs the queries in `data/openstreetmap/sources/sources.json` against it locally. Datasets under `relations` in that file are built from a single relation instead (such as the TT course): its members in order, with its roads joined into one line. Datasets under `boundaries` are boundary relations (such as the parishes) with their ways joined into polygons. Datasets under `areas` are polygons in the same way, from closed ways as well as relations (such as urban land use). Every feature records when it was last edited in OpenStreetMap and its version (`osm_timestamp` and `osm_version` in the CSV files and the tag query GeoJSON files, `@timestamp` and `@version` in the relation and area GeoJSON files). For a way or relation this is when the way or relation itself was last changed, which moving its nodes doesn't change.
*   `--global-ml-building-footprints`: Run the Global ML Building Footprints update.
*   `--mapillary`: Run the Mapillary image sequences update: where and when the island's street-level photos were taken, whether they're 360° and their resolution. Needs a Mapillary client access token in `MAPILLARY_ACCESS_TOKEN` or `.env` (see the [Mapillary README](https://github.com/dankarran/isleofman-opendata/tree/main/data/mapillary/)).
*   `--elevation`: Download the Copernicus elevation data, and make the hill shading from it. Not part of the regular updates, as the source rarely changes (see the [Copernicus README](data/copernicus/README.md)).
*   `--wikidata`: Run the update of the Wikidata datasets: country names in Manx, Manx place names and registered buildings. The last two are for the places and buildings in the OpenStreetMap datasets, so run it with or after `--openstreetmap`. Follow it with `--reports` to update the reports that use them (see the [Wikidata README](data/wikidata/README.md)).
*   `--reports`: Regenerate the HTML reports in `reports/`. Nothing is downloaded for them: details from Wikidata are those last fetched with `--wikidata`.

**Granular task updates:**

* Companies
  * `--companies-latest`: Run the Companies Registry latest update.
  * `--companies-unindexed`: Fetch additional company details for latest companies.
  * `--companies-latest-details`: Run the unindexed company number search.
  * `--companies-details-live`: Run the company details lookup for live companies.
  * `--companies-details-non-live`: Run the company details lookup for non-live companies.
  * `--companies-details-new`: Run the company details lookup for new companies not previously fetched.
* Planning
  * `--update-weekly-planning`: Download only the weekly planning application lists, and update the outputs from them.
  * `--update-annual-planning`: Download any annual planning application files not already saved, and update the outputs from them.
* OpenStreetMap
  * `--openstreetmap-overpass`: Run the OpenStreetMap update by querying the Overpass API instead of using the Geofabrik extract (slower, but up to the minute rather than daily).
  * `--generate-postcode-boundaries`: Run only the postcode boundary generation from OpenStreetMap data.
  * `--openstreetmap-notes`: Download the open [notes](https://wiki.openstreetmap.org/wiki/Notes) on the Island from the OpenStreetMap API. Not part of `--openstreetmap`, as notes aren't in the Geofabrik extract. No account or token is needed. Follow it with `--reports` to update the notes report and the mapping suggestions.
  * `--openstreetmap-markdown`: Run only the OpenStreetMap markdown generation, which also rewrites `data/openstreetmap/datasets.json` from `sources.json`.

**Configuration:**

* Land Transactions
  * `--land-transactions-skip-download`: Skip the check for a new file and reprocess the local one (e.g. after adding corrections, or if manual processing required first). Use with `--land-transactions`.

* Companies
  * `--companies-details-min-sleep`: Minimum sleep time (default 1s)
  * `--companies-details-max-sleep`: Minimum sleep time (default 3s)
  * `--companies-details-force`: Force re-checking details for companies already fetched

You can combine multiple arguments. Some examples:

daily update:

```bash
python update.py --openstreetmap --openstreetmap-notes --generate-postcode-boundaries --addressing --reports
```

weekly update:

```bash
python update.py --companies-latest --companies-unindexed --companies-latest-details --update-weekly-planning --openstreetmap --openstreetmap-notes --generate-postcode-boundaries --wikidata --addressing --reports
```

monthly update:

```bash
python update.py --companies-latest --companies-unindexed --companies-latest-details --update-weekly-planning --openstreetmap --openstreetmap-notes --generate-postcode-boundaries --land-transactions --wikidata --addressing --reports
```


## Datasets on GitHub Pages

The [Datasets page](https://dankarran.github.io/isleofman-opendata/datasets/) on GitHub Pages is built by the publish workflow (`.github/scripts/site_pages.py`, which also writes the home page and the list of reports) from a `datasets.json` file in each provider's data directory (`data/gov.im`, `data/openstreetmap`, `data/microsoft`, `data/mapillary`, `data/wikidata`, `data/copernicus`). Each file names the provider and lists its datasets, each with a title, an optional group and summary, its README, its files, usually CSV and GeoJSON (paths relative to the file, with `"hidden": true` on any to leave off the page) and, under `reports`, the slugs of any reports built closely on it (from `reports/reports.json`), which its tile links to. It can also link to example projects elsewhere that use the same data, listed under `projects` with a `name` and `url`; add them to the list of projects in the [README](README.md) too. Add a dataset by adding it to its provider's file; a new provider needs a new `datasets.json` and, for its badge colour, a `badge-<key>` style in `reports/assets/style.css`. The OpenStreetMap file is generated from `sources.json` with `--openstreetmap-markdown`, so edit `sources.json` rather than the generated file.

## The data viewer

The [data viewer](https://dankarran.github.io/isleofman-opendata/viewer/) previews any CSV or GeoJSON file on the main branch as a table and, if it has locations, a map, with filters for each column. Put the file's path after `#` to link to it, such as [`viewer/#data/openstreetmap/outputs/shops/shops.geojson`](https://dankarran.github.io/isleofman-opendata/viewer/#data/openstreetmap/outputs/shops/shops.geojson). The filters are kept in the address too, so a link opens the file the same way. The options are listed at the top of `viewer/viewer.js`.

The files are read from GitHub, not published with the site, and only files in this repository can be opened. Files over 10 MB aren't previewed, only linked to download (`MAX_PREVIEW` in `.github/scripts/site_pages.py`). The publish workflow writes the page and its list of files. The list is only as recent as the last publish, but a newer file can still be opened by its path.

## The "Help improve this" page

[CONTRIBUTING.md](CONTRIBUTING.md) is published on GitHub Pages as `contributing.html` by the publish workflow (`.github/scripts/contributing_page.py`), so edit the Markdown file to change it. The list of links to its sections is shown as cards, with the pictures in `reports/assets/personas/`. If you rename one of those sections, update `PERSONAS` in the script too, or its card loses its picture. Every page links to it from the site's header.

## Header and footer

Every page has the same header and footer, from `src/page_layout.py`, and a `<title>` ending in the site's name. The report pages get them when they're regenerated with `--reports`, and the other pages when they're written by the publish workflow. The header links to the reports, the datasets and the "Help improve this" page, and highlights the one the page is part of. The home page has no footer, as the licences are on the page itself. The footer of a report page has the date it was last updated. Browsers set to dark mode get dark colours, which are set as CSS variables at the top of `reports/assets/style.css`, so use those rather than fixed colours in new styles.

## Places in the reports

The cities, towns, villages and hamlets in the reports, and the area each covers, come from OpenStreetMap through `src/reports/places.py`. There's no list to maintain here: to add, rename or reclassify a place, edit its `place=*` point in OpenStreetMap, then run the updates. A place without a town or village boundary gets a more accurate area if its outline is mapped as a closed `place=*` way with the same name.

If a place is renamed, its pages change address. To send visitors on from an old Manx street names page, add it to `MOVED` in `src/reports/manx_street_names.py`.
