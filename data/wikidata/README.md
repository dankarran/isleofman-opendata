# Wikidata

[Wikidata](https://www.wikidata.org) is a free database of structured facts that anyone can edit, and the source of many of the names and links in Wikipedia.

## Datasets

  * Country names in Manx :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/wikidata/outputs/country-names/country-names.csv)
  * Manx place names :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/wikidata/outputs/manx-place-names/manx-place-names.csv)
  * Registered buildings :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/wikidata/outputs/registered-buildings/registered-buildings.csv)

### Country names in Manx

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

### Manx place names

There is one line for each named place or natural feature mapped as a point in OpenStreetMap that has a `wikidata` tag. Places without one aren't included: the [Manx place names report](../../reports/manx-place-names/) has them all.

| Field | Meaning |
| --- | --- |
| `name_en`, `name_gv` | the English and Manx names: the item's labels on Wikidata, empty where it doesn't have one |
| `wikidata_id`, `wikidata_url` | the place's Wikidata item, and a link to it |
| `wikipedia_en_url`, `wikipedia_gv_url` | links to its pages on the English and Manx Wikipedias, empty where there isn't one |
| `osm_tag` | the kind of place in OpenStreetMap, such as `place=village` or `natural=peak` |
| `osm_url` | a link to the place in OpenStreetMap |
| `osm_name`, `osm_name_gv` | its name (`name`) and Manx name (`name:gv`) in OpenStreetMap |
| `lat`, `lon` | its position in OpenStreetMap |

### Registered buildings

There is one line for each Wikidata item linked from a registered building in OpenStreetMap (one with a `ref:registered_building` tag). It doesn't have every registered building: see the [Protected Buildings Register](../gov.im/registered-buildings/) for those. Where a field has more than one value, they are separated by semicolons.

| Field | Meaning |
| --- | --- |
| `registered_building` | the building's number in the register |
| `name_en`, `name_gv`, `description` | the item's English and Manx labels and English description on Wikidata |
| `wikidata_id`, `wikidata_url` | the building's Wikidata item, and a link to it |
| `wikipedia_en_url`, `wikipedia_gv_url` | links to its pages on the English and Manx Wikipedias, empty where there isn't one |
| `instance_of`, `architect`, `architectural_style`, `heritage_designation` | what the item says about the building, in English |
| `inception`, `demolished` | when it was built and demolished, as precisely as is known, such as `1832`, `1830s` or `19th century` |
| `image_url`, `commons_category_url` | links to a picture of it, and to more, on Wikimedia Commons. Each picture has its own licence, given on its page |
| `osm_urls` | links to the building in OpenStreetMap, which can be mapped in several parts |
| `osm_name`, `osm_name_gv` | its name (`name`) and Manx name (`name:gv`) in OpenStreetMap |
| `lat`, `lon` | the middle of the building in OpenStreetMap, or of its parts |

### Sources

The files in [sources](sources/) are the details of the places and buildings as last fetched from Wikidata, which the [reports](../../reports/) use.

## Updating

`python update.py --wikidata` updates all three datasets. The country names come from the [Wikidata Query Service](https://query.wikidata.org) and the [Overpass API](https://wiki.openstreetmap.org/wiki/Overpass_API). No account or token is needed.

The Manx place names and registered buildings are for the places and buildings in the OpenStreetMap datasets, so update those first (`--openstreetmap`). The reports that use them only change when they are next built, with `python update.py --reports`.

## Open data providers

  * [Wikidata](https://www.wikidata.org)
  * [OpenStreetMap](https://www.openstreetmap.org)

## License

Data from Wikidata is available under [CC0](https://creativecommons.org/publicdomain/zero/1.0/). The OpenStreetMap columns (those starting `osm_`, and `lat` and `lon` in the Manx place names and registered buildings) contain data from [OpenStreetMap](https://www.openstreetmap.org/copyright), licensed under the [Open Database License](https://opendatacommons.org/licenses/odbl/).
