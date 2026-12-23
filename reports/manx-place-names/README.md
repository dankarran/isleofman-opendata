# Manx place names

**[View the report](https://dankarran.github.io/isleofman-opendata/reports/manx-place-names/)**

A map of every named place and natural feature in OpenStreetMap, from towns and villages down to localities and farms, plus peaks, bays, headlands and more, labelled with its Manx name where it has one.

## What's in it

  * Every named `place=*` and `natural=*` point (areas and lines are left out), labelled with its Manx name (`name:gv`), or its `name` where it has none.
  * Places are coloured by whether they have a Manx name. Places without `name:gv` whose name contains a common Manx element (such as `bal`, `cronk` or `beg`) are flagged as a possible Manx name, with links to the [mapping suggestions](../mapping-suggestions/) task to check them.
  * Links to the English and Manx Wikipedia pages, through the OpenStreetMap `wikidata` tag.
  * Filters for cities, towns and villages, or the smaller places.
  * A table page with counts by type of place and by parish, town and village, and the places listed under each. Areas are the `admin_level=8` boundaries in the OpenStreetMap admin boundaries dataset; places just offshore are counted in the nearest area.

## Data sources

  * [OpenStreetMap](https://www.openstreetmap.org)
  * [Wikidata](https://www.wikidata.org)

## How it's built

Built by `src/reports/manx_place_names.py`. Wikipedia links come from `data/wikidata/sources/manx-place-names.json`, updated with `python update.py --wikidata` along with a CSV [dataset](../../data/wikidata/).
