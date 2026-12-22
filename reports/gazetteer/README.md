# Gazetteer

**[View the report](https://dankarran.github.io/isleofman-opendata/reports/gazetteer/)**

A page for each city, town, village and hamlet in OpenStreetMap, with an interactive map and a list of its streets.

## What's in it

  * A page for every `place=city`, `town`, `village` or `hamlet` point, with a map and a list of its streets. The index lists cities and towns, villages, and hamlets separately.
  * Every way with the same name in a place is treated as one street. Streets whose ways don't join up are noted.
  * Pavements and footpaths named after the road they run beside or join are left out as part of that street. Other named paths are listed as streets of their own, such as streets mapped as footways, and terraces along a street.
  * A street can be linked to after `#` in the page address, such as [`ramsey.html#poyll-dooey-road`](https://dankarran.github.io/isleofman-opendata/reports/gazetteer/ramsey.html#poyll-dooey-road).
  * An "Improve this place" panel, with the number of [mapping suggestions](../mapping-suggestions/) there for each task, those with a question for people who know the place first, linking to them on the map.
  * Each page has a static map image, with an inset showing where the place is on the island, used as its link preview and on the index page.

## Data sources

  * [OpenStreetMap](https://www.openstreetmap.org)

## How it's built

Built by `src/reports/gazetteer.py`.

  * The places and their areas come from OpenStreetMap through `src/reports/places.py`, shared by all the reports that use them. A place's area is its town or village boundary, else its mapped outline or a 600 m circle around its centre, taking in residential streets up to 1 km away. Areas stop at a line halfway to neighbouring places, so they don't overlap, except for places inside a town, such as Gansey in Port Saint Mary, which are in both. The map shows a dashed line only for a boundary or outline mapped in OpenStreetMap.
  * A path named after a road is kept where it mostly runs beside a road with a different name, as at Drury Terrace on Ballaquayle Road, which has a side street with the same name.
  * The suggestions in each place come from `reports/mapping-suggestions/places.json`, so the mapping suggestions report is built before this one.
  * The static map images (`images/<place>.png`) are drawn with Pillow from the OpenStreetMap data and used as the page's `og:image`. Main roads (the [main roads](../../data/openstreetmap/outputs/main-roads/) dataset) are drawn whether or not they have a name, so they link up; smaller roads only where they are named.
