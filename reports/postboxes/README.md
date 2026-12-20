# Postboxes

**[View the report](https://dankarran.github.io/isleofman-opendata/reports/postboxes/)**

A map and tables of the postboxes mapped in OpenStreetMap, flagging gaps in their numbering, which may point to postboxes not yet mapped.

## What's in it

  * Numbers missing from the `ref` sequence, with nearby unnumbered postboxes that might fill them.
  * Postboxes without a `ref`, separating those tagged `ref:signed=no`.
  * Duplicate refs, and refs that aren't numbers.

## Data sources

  * [OpenStreetMap](https://www.openstreetmap.org)

## How it's built

Built by `src/reports/postboxes.py`.
