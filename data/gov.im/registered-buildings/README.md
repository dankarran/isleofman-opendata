# Isle of Man Registered Buildings data

A dataset extracted from Registered Building information provided by the Isle of Man Government.

## Datasets

  * Register: :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/registered-buildings/outputs/register.csv)
  * Index: :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/registered-buildings/outputs/index.csv)
  * Extracted information: :spiral_notepad: [Markdown](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/registered-buildings/outputs)

## Notes

  * The register is what the Isle of Man Government's web pages list as registered and de-registered buildings, with links to their documents. `Status` says which list each one is in; no dates are given for de-registered buildings. Dates are all written as DD/MM/YYYY; everything else, including any mistakes, is as published. Update it with `python update.py --registered-buildings`.
  * The index and extracted information were put together separately, in 2025, and aren't updated with the register.
  * Caution: text in the index and extracted information is extracted from PDFs using OCR and then run through AI to extract details. Use with caution until files have been reviewed and edited.
  * TBC: may contain Crown Copyright data. Actual PDF copies and image extracts have been excluded, but can be accessed via links provided.

## See also

  * OpenStreetMap
    * Registered buildings :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/openstreetmap/outputs/registered-buildings/registered-buildings.csv) [GeoJSON](https://github.com/dankarran/isleofman-opendata/blob/main/data/openstreetmap/outputs/registered-buildings/registered-buildings.geojson) :link: [view on geojson.io](https://geojson.io/#id=github:dankarran/isleofman-opendata/blob/main/data/openstreetmap/outputs/registered-buildings/registered-buildings.geojson)

## Open data provider

  * [Isle of Man Government](https://www.gov.im/about-the-government/government/open-data/)
    * [Registered Buildings](https://pabc.gov.im/rbc/registered-buildings-and-conservation/protected-buildings-register/)
    * [De-registered Buildings](https://pabc.gov.im/rbc/registered-buildings-and-conservation/de-registered/)

## License

TBC: Contains public sector information licensed under the [Isle of Man Open Government Licence](https://www.gov.im/about-this-site/open-government-licence/).