# Registered buildings

**[View the report](https://dankarran.github.io/isleofman-opendata/reports/registered-buildings/)**

A map and table of the Isle of Man Government's Protected Buildings Register, showing which buildings are mapped in OpenStreetMap, with pictures and details from Wikidata.

## What's in it

  * Every registered building, on a map and in a table.
  * Whether each one is mapped in OpenStreetMap (with a `ref:registered_building` tag).
  * Details from Wikidata, through the OpenStreetMap `wikidata` tag: a picture, when it was built, its architect and links to Wikipedia.

## Data sources

  * [Isle of Man Government](https://www.gov.im/about-the-government/government/open-data/) Protected Buildings Register (see [the dataset](../../data/gov.im/registered-buildings/))
  * [OpenStreetMap](https://www.openstreetmap.org)
  * [Wikidata](https://www.wikidata.org)

## How it's built

Built by `src/reports/registered_buildings.py`. Wikidata answers are cached in `data/wikidata/registered-buildings.json` so the report can be rebuilt offline.
