# Urban land use

**[View the report](https://dankarran.github.io/isleofman-opendata/reports/urban-landuse/)**

A map of the urban land use areas in OpenStreetMap, such as residential, commercial, retail and industrial land, with the town, village, hamlet or parish each falls in, and how many hectares of each use there are in every place.

## What's in it

  * Areas tagged `landuse=residential`, `commercial`, `retail`, `industrial`, `construction`, `brownfield` and other urban uses such as `railway` and `religious`.
  * Coloured the same as the land use on the company registrations, planning applications and land transactions maps.
  * Each area's name where it has one, and the city, town, village or hamlet it falls within. An area is counted in the place it overlaps most, and in the town where a place is inside one; areas outside every place are grouped by parish.
  * The map's list can be filtered by place, land use and name. A place can also be given after `#` in the address, such as [`urban-landuse/index.html#Ramsey`](https://dankarran.github.io/isleofman-opendata/reports/urban-landuse/index.html#Ramsey).
  * A table page with the hectares of each land use in each place, and every area, sortable by any column.

## Data sources

  * [OpenStreetMap](https://www.openstreetmap.org) (the urban-landuse dataset)

## How it's built

Built by `src/reports/urban_landuse.py`. The places and their areas are those in the [Gazetteer](../gazetteer/).
