# Addresses

**[View the report](https://dankarran.github.io/isleofman-opendata/reports/addresses/)**

A map of every address in OpenStreetMap, showing which are full and which are partial, with links to suggestions for improving them.

## What's in it

  * Each address at its point, or at the centroid of its area, such as a building.
  * A full address has all of these. A partial one is missing at least one:
    * a house number or name, or a unit (`addr:housenumber`, `addr:housename` or `addr:unit`)
    * a street or place (`addr:street`, `addr:substreet` or `addr:place`)
    * a town or village (`addr:city`, `addr:town`, `addr:village`, `addr:hamlet` or `addr:place`)
    * a postcode (`addr:postcode`)
  * Addresses with a suggestion in the "Add the postcode to an address", "Check the postcode of an address" or "Fix the street name of an address" tasks are outlined, and link to it on the [mapping suggestions](../mapping-suggestions/) map.
  * The list can be filtered by place, by what is missing, by suggestion and by text, such as [addresses in Peel with no postcode](https://dankarran.github.io/isleofman-opendata/reports/addresses/index.html#place=peel&missing=postcode).
  * A table page with the number of full addresses, and what is missing, in each place.

The name of a shop or a school (`name`) isn't counted as a house name, so an address with only that is partial. `addr:place` counts as both the street and the town, as rural addresses often have it instead of either.

Addresses on relations, such as buildings with a courtyard, aren't included, as they aren't in the dataset.

## Data sources

  * [OpenStreetMap](https://www.openstreetmap.org) (the addresses dataset)

## How it's built

Built by `src/reports/addresses.py`, after the mapping suggestions it links to. The places and their areas are those in the [Gazetteer](../gazetteer/).
