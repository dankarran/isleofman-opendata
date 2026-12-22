# Manx street names

**[View the report](https://dankarran.github.io/isleofman-opendata/reports/manx-street-names/)**

For each town, village and hamlet on the Island, a map of its named streets, coloured by whether they have a Manx name in OpenStreetMap. Use it to see how far each place's Manx street names have been mapped, and which streets still need them.

## What's in it

  * A page per town, village and hamlet, with a map of its named streets.
  * Streets are coloured by whether they have a Manx name (the `name:gv` tag).
  * Footways, cycleways and paths are shown only if they already have a Manx name.
  * A "Help add Manx names" panel on each page, linking to the [mapping suggestions](../mapping-suggestions/) for the place's street signs, and the number of signs to check in each place on the index page.

## Data sources

  * [OpenStreetMap](https://www.openstreetmap.org)

## How it's built

Built by `src/reports/manx_street_names.py`. The places and their areas are those in the [Gazetteer](../gazetteer/), with a dashed line only for a boundary or outline mapped in OpenStreetMap. The mapping suggestions report is built first, as the number of signs comes from its `places.json`.
