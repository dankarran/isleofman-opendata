# New company registrations

**[View the report](https://dankarran.github.io/isleofman-opendata/reports/company-registrations/)**

Companies, business names, foundations and partnerships registered since 2024 that are still live in the Companies Registry, mapped at the postcode of their registered address.

## What's in it

  * Counts by year, postcode district, type of registration, month and land use.
  * A map placing each company at its registered postcode, coloured by the urban land use area it falls in (or is within 10 m of, such as on a road beside it), with a list that can be filtered by type and sorted by date or name.
  * A table page listing the companies, sortable by any column.
  * Both pages have a tab for each year and for the latest 30 days.
  * A summary page listing:
    * the busiest registered postcodes;
    * the postcodes not yet in OpenStreetMap, each linked to the smallest area around it on the [Postcodes](../postcodes/) map;
    * the buildings behind the non-geographic (IM99) postcodes, to help map them: the registered addresses of live companies with an IM99 postcode, without the PO Box and grouped by postcode, with the geographic postcode other companies give for the same building and a link to edit there in OpenStreetMap.

## Data sources

  * [Isle of Man Government](https://www.gov.im/about-the-government/government/open-data/) Companies Registry (see [the dataset](../../data/gov.im/companies/))
  * [OpenStreetMap](https://www.openstreetmap.org)

## How it's built

Built by `src/reports/company_registrations.py`.

  * A company is placed on an OpenStreetMap address with its postcode, or inside the postcode area where only that is mapped. Where the postcode isn't in OpenStreetMap, it's placed at an approximate location inside its sector plus alpha or sector boundary from the Postcodes report, and shown as a ring.
  * Each year's companies are loaded from their own data file (`data-<year>.js`) only when that tab is opened, so the pages stay small as years are added.
  * For the IM99 list, addresses written differently for the same building are merged, and both live and dissolved companies are used to find a building's geographic postcode.
