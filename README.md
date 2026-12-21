# Isle of Man open data

A repository of open data for the Isle of Man.

The Isle of Man Government publishes various open datasets as part of their [Programme for Government 2016-20](https://www.gov.im/about-the-government/government/open-data), while the [OpenStreetMap](https://www.openstreetmap.org/#map=10/54.2283/-4.5792) project is a community project to map the Island, [Mapillary](https://mapillary.com) shares community provided street imagery, and Microsoft shares building outlines which have been automatically derived from satellite imagery.

## Datasets

CSV and GeoJSON files, with a summary of each dataset and download links, listed at [dankarran.github.io/isleofman-opendata](https://dankarran.github.io/isleofman-opendata/#datasets). The folders below have further details of each provider's datasets.

**[Isle of Man Government](https://dankarran.github.io/isleofman-opendata/#datasets-govim)**

  * :file_folder: [Companies](data/gov.im/companies/)
  * :file_folder: [Land transactions](data/gov.im/land-transactions/)
  * :file_folder: [Planning applications](data/gov.im/planning-applications/)
  * :file_folder: [Registered buildings](data/gov.im/registered-buildings/)

**[OpenStreetMap](https://dankarran.github.io/isleofman-opendata/#datasets-osm)**

  * :file_folder: [OpenStreetMap datasets](data/openstreetmap/): addresses, buildings, places, Manx names, shops, boundaries and more

**[Microsoft](https://dankarran.github.io/isleofman-opendata/#datasets-microsoft)**

  * :file_folder: [Global ML Building Footprints](data/microsoft/global-ml-building-footprints/)

**[Mapillary](https://dankarran.github.io/isleofman-opendata/#datasets-mapillary)**

  * :file_folder: [Image sequences](data/mapillary/)

## Reports

Maps and tables built from the datasets, published at [dankarran.github.io/isleofman-opendata](https://dankarran.github.io/isleofman-opendata/). Follow the "more" link beside a report for further details.

A report's page keeps what it is showing in its address, after `#`, so copying the address gives a link that opens it the same way: `#<main>&<option>=<value>&...`. The main part is what each report links to (a period such as `#2026`, a task such as `#farm`, a postcode such as `#IM2%204D`, a street or a place), or otherwise text to filter by, so `#ballakilley` works on any page with a filter box. The options are `q=` (the filter text), `map=<zoom>/<lat>/<lon>` (the map view), `hide=` (legend entries unticked, separated by commas) and the report's own dropdowns and tabs by name, such as `type=`, `sort=`, `status=` or `group=`. For example, [`company-registrations/index.html#2025&q=bakery&sort=az&map=13/54.15/-4.48`](https://dankarran.github.io/isleofman-opendata/reports/company-registrations/index.html#2025&q=bakery&sort=az&map=13/54.15/-4.48). Settings left as they were aren't added, and the shared code is in `reports/assets/hash.js`.

**Places and names**

  * [Gazetteer](https://dankarran.github.io/isleofman-opendata/reports/gazetteer/): a page for each city, town and village, with a map and a list of its streets. ([more](reports/gazetteer/))
  * [Manx street names](https://dankarran.github.io/isleofman-opendata/reports/manx-street-names/): for each town and village, a map of its streets showing which have a Manx name. ([more](reports/manx-street-names/))
  * [Manx place names](https://dankarran.github.io/isleofman-opendata/reports/manx-place-names/): a map of places and natural features labelled with their Manx names, with links to Wikipedia. ([more](reports/manx-place-names/))
  * [Postcodes](https://dankarran.github.io/isleofman-opendata/reports/postcodes/): a map of postcode districts, sectors and postcodes, with a summary of each district. ([more](reports/postcodes/))
  * [Urban land use](https://dankarran.github.io/isleofman-opendata/reports/urban-landuse/): residential, commercial, industrial and other urban areas, with the hectares of each in every town and village. ([more](reports/urban-landuse/))

**Heritage and landmarks**

  * [Registered buildings](https://dankarran.github.io/isleofman-opendata/reports/registered-buildings/): the Protected Buildings Register on a map, with pictures and details from Wikidata. ([more](reports/registered-buildings/))
  * [Postboxes](https://dankarran.github.io/isleofman-opendata/reports/postboxes/): a map and table of postboxes, flagging gaps in their numbering. ([more](reports/postboxes/))
  * [TT course](https://dankarran.github.io/isleofman-opendata/reports/tt-course/): the TT Mountain Course with mile markers and the named corners and features along it. ([more](reports/tt-course/))

**Activity across the Island**

  * [New company registrations](https://dankarran.github.io/isleofman-opendata/reports/company-registrations/): companies and business names registered since 2024, mapped at their registered postcode. ([more](reports/company-registrations/))
  * [New planning applications](https://dankarran.github.io/isleofman-opendata/reports/planning-applications/): planning applications received since 2025, mapped at their postcode. ([more](reports/planning-applications/))
  * [New land transactions](https://dankarran.github.io/isleofman-opendata/reports/land-transactions/): property sales completed since 2024, with prices, mapped at their postcode. ([more](reports/land-transactions/))

**Improving OpenStreetMap**

  * [Mapping suggestions](https://dankarran.github.io/isleofman-opendata/reports/mapping-suggestions/): tasks that would improve the map, from home or out and about, such as adding postcodes or reading Manx names off street signs. ([more](reports/mapping-suggestions/))

## Open data providers

  * [Isle of Man Government](https://www.gov.im/about-the-government/government/open-data/)
  * [OpenStreetMap](https://www.openstreetmap.org/#map=10/54.2283/-4.5792)
  * [Microsoft](https://github.com/microsoft/GlobalMLBuildingFootprints)
  * [Mapillary](https://www.mapillary.com)

## Projects using Isle of Man open data
(not necessarily from this project)

  * [Manx Theft Auto](https://manxtheftauto.com) Grand Theft Auto equivalent for the Isle of Man (game)
  * [Raad - The daily road across the Isle of Man](https://play.billey.im/) map-based quiz (game)
  * [Manx Property Prices](https://propertyprices.im) - listing of property transactions (finance)
  * [Kivoon](https://wiki.openstreetmap.org/wiki/Kivoon) - public transport app (mobile app)

## Other resources

  * [Humanitarian Data Exchange (HDX)](https://data.humdata.org)
    * [Isle of Man datasets](https://data.humdata.org/group/imn)
  * [Traveline National Dataset (TNDS)](https://www.travelinedata.org.uk/traveline-open-data/traveline-national-dataset/) - bus timetable data
  * [Smart Island Data Catalogue](https://smartisland.im/data)

## License

  * Contains public sector information licensed under the [Isle of Man Open Government Licence](https://www.gov.im/about-this-site/open-government-licence/).
  * Contains data from [OpenStreetMap](https://www.openstreetmap.org/#map=10/54.2283/-4.5792) licensed under the [Open Database License](https://www.openstreetmap.org/copyright).
  * Contains data from Microsoft licensed under the Open Data Commons [Open Database License](https://opendatacommons.org/licenses/odbl/) (ODbL).
  * Contains data from [Mapillary](https://www.mapillary.com) licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).