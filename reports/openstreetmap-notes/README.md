# OpenStreetMap notes

**[View the report](https://dankarran.github.io/isleofman-opendata/reports/openstreetmap-notes/)**

A map and table of the open notes people have left on OpenStreetMap, such as places to check or mistakes to fix.

## What's in it

  * Each open note's text and replies, coloured by how long ago it was opened, with a link to view or answer it on OpenStreetMap.
  * A link to the latest Mapillary photos taken within 50 m of a note, saying if they were taken since it was opened.
  * The city, town, village or hamlet each is in, or the parish for one outside them.
  * The map's list can be filtered by place, age, text and whether a note has replies. A place can also be given after `#` in the address, such as [`openstreetmap-notes/index.html#Ramsey`](https://dankarran.github.io/isleofman-opendata/reports/openstreetmap-notes/index.html#Ramsey).
  * A table page with every note, sortable by any column.

The notes are those open on the date shown on the page, so some may have been closed since. Who wrote them isn't included, but is shown on each note's own page.

## Data sources

  * [OpenStreetMap](https://www.openstreetmap.org) (the notes dataset, from the OpenStreetMap API)
  * [Mapillary](https://www.mapillary.com) image sequences, for the links to nearby photos

## How it's built

Built by `src/reports/openstreetmap_notes.py` from the notes downloaded by `src/osm_notes.py`. The places and their areas are those in the [Gazetteer](../gazetteer/).
