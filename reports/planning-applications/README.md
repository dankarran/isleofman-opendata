# New planning applications

**[View the report](https://dankarran.github.io/isleofman-opendata/reports/planning-applications/)**

Planning applications received since 2025, mapped at their address, or as near to it as can be found.

## What's in it

  * Counts by year, postcode district, type of application, month and land use.
  * A map placing each application at its address, street or postcode, coloured by the urban land use area it falls in (or is within 10 m of, such as on a road beside it), with a list that can be filtered by type.
  * A table page listing the applications, sortable by any column.
  * Both pages open on the latest 30 days, with a tab for each year.
  * Each application's proposal and address are shown separately.
  * A summary page listing the postcodes not yet in OpenStreetMap.

## Data sources

  * [Isle of Man Government](https://www.gov.im/about-the-government/government/open-data/) planning applications, from the Idox weekly lists (see [the dataset](../../data/gov.im/planning-applications/))
  * [OpenStreetMap](https://www.openstreetmap.org)

## How it's built

Built by `src/reports/planning_applications.py`.

  * The type of application comes from the letters at the end of its reference.
  * Applications are placed as in the [New company registrations](../company-registrations/) report: at their address, or else on its street or at the postcode at the end of the address, or at an approximate location in its sector plus alpha or sector where none of those are in OpenStreetMap.
  * The proposal and address are read from the saved Idox lists, which is why the report starts in 2025.
