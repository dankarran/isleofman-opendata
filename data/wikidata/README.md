# Wikidata

[Wikidata](https://www.wikidata.org) is a free database of structured facts that anyone can edit, and the source of many of the names and links in Wikipedia.

## Datasets

  * Country names in Manx :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/wikidata/outputs/country-names/country-names.csv)

There is one line for each country or territory with a current ISO 3166-1 code, and Kosovo, which has the widely used code `XK`. Those without a Manx name on Wikidata are included with `name_gv` empty, to show what's missing.

| Field | Meaning |
| --- | --- |
| `iso_code` | the two-letter ISO 3166-1 code |
| `name_en`, `name_gv` | the English and Manx names: the item's labels on Wikidata |
| `wikidata_id`, `wikidata_url` | the country's Wikidata item, and a link to it |
| `wikipedia_en_url`, `wikipedia_gv_url` | links to the country's pages on the English and Manx Wikipedias, empty where there isn't one |
| `osm_relation_id`, `osm_relation_url` | the country's boundary relation in OpenStreetMap, and a link to it |
| `osm_name`, `osm_name_en`, `osm_name_gv` | the relation's name in the country's own language or languages (`name`), in English (`name:en`) and in Manx (`name:gv`) |
| `lat`, `lon` | the item's coordinates on Wikidata: a point to place a label, not a calculated centroid. Most are near the middle of the country, but some are not: Norway's is in Oslo and Portugal's is in Lisbon |

Things to know about the names:

  * Many Manx names start with the article (_yn_, _y_ or _ny_), usually in lower case as on Wikidata, so capitalise it to use a name on its own, such as on a map.
  * The names in Wikidata and OpenStreetMap are added by volunteers and don't always agree, so both are given. They haven't been checked here.
  * Where the Manx name is the same as the English one, it may be the name used in Manx or one that hasn't been translated.

England, Scotland, Wales and Northern Ireland don't have codes of their own in ISO 3166-1, so they aren't included.

To add or correct a name, edit the label in Manx (`gv`) on the country's Wikidata item. It will be included in the next update.

The other files in this directory (`manx-place-names.json` and `registered-buildings.json`) are copies of the details that the [reports](../../reports/) use from Wikidata, kept so that the reports can be rebuilt offline.

## Updating

`python update.py --country-names` queries the [Wikidata Query Service](https://query.wikidata.org) and the [Overpass API](https://wiki.openstreetmap.org/wiki/Overpass_API). No account or token is needed.

## Open data providers

  * [Wikidata](https://www.wikidata.org)
  * [OpenStreetMap](https://www.openstreetmap.org)

## License

Data from Wikidata is available under [CC0](https://creativecommons.org/publicdomain/zero/1.0/). The OpenStreetMap columns (those starting `osm_`) contain data from [OpenStreetMap](https://www.openstreetmap.org/copyright), licensed under the [Open Database License](https://opendatacommons.org/licenses/odbl/).
