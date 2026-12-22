# Gazetteer

**[View the report](https://dankarran.github.io/isleofman-opendata/reports/gazetteer/)**

A page for each city, town and village in OpenStreetMap, with an interactive map and a list of its streets.

## What's in it

  * A page for every `place=city`, `town` or `village`, and any hamlet in the [Manx street names](../manx-street-names/) report (Ballabeg), with a map and a list of its streets.
  * Every way with the same name in a place is treated as one street. Streets whose ways don't join up are noted.
  * Pavements and footpaths named after the road they run beside or join are left out as part of that street. Other named paths are listed as streets of their own, such as streets mapped as footways, and terraces along a street.
  * A street can be linked to after `#` in the page address, such as [`ramsey.html#poyll-dooey-road`](https://dankarran.github.io/isleofman-opendata/reports/gazetteer/ramsey.html#poyll-dooey-road).
  * An "Improve this place" panel, with the number of [mapping suggestions](../mapping-suggestions/) there for each task, those with a question for people who know the place first, linking to them on the map.
  * Each page has a static map image, used as its link preview and on the index page.

## Data sources

  * [OpenStreetMap](https://www.openstreetmap.org)

## How it's built

Built by `src/reports/gazetteer.py`.

  * A place's area is worked out as in the [Manx street names](../manx-street-names/) report: its town or village boundary, else its mapped outline or a circle around its centre, with villages taking in nearby residential streets.
  * A path named after a road is kept where it mostly runs beside a road with a different name, as at Drury Terrace on Ballaquayle Road, which has a side street with the same name.
  * The suggestions in each place come from `reports/mapping-suggestions/places.json`, so the mapping suggestions report is built before this one.
  * The static map images (`images/<place>.png`) are drawn with Pillow from the OpenStreetMap data and used as the page's `og:image`.
