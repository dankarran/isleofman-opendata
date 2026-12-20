# Postcodes

**[View the report](https://dankarran.github.io/isleofman-opendata/reports/postcodes/)**

A picture of Isle of Man postcodes as mapped in OpenStreetMap: a map of postcode districts, sectors, sectors plus alpha and full postcodes, built from the addresses that carry them, with a summary of each district.

## What's in it

  * A map of postcode areas at each level, from district (IM1) down to full postcode (IM1 1AA). Each area is drawn around the mapped features that have that postcode.
  * A summary of each district beside the map, and a table page of the districts and their sectors.
  * The map can open at a district, sector or postcode given after `#` in its address, such as [`postcodes/index.html#IM2%204D`](https://dankarran.github.io/isleofman-opendata/reports/postcodes/index.html#IM2%204D). Other reports link to it this way.

## Data sources

  * [OpenStreetMap](https://www.openstreetmap.org)

## How it's built

Built by `src/reports/postcodes.py` from the postcode boundaries generated from OpenStreetMap data (`--generate-postcode-boundaries`, see [INSTRUCTIONS.md](../../INSTRUCTIONS.md)).
