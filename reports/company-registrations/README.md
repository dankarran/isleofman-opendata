# New company registrations

**[View the report](https://dankarran.github.io/isleofman-opendata/reports/company-registrations/)**

Companies, business names, foundations and partnerships registered since 2024 that are still live in the Companies Registry, mapped at their registered address, or as near to it as can be found.

## What's in it

  * Counts by year, postcode district, type of registration, month and land use.
  * A map placing each company at its registered address, street or postcode, coloured by the urban land use area it falls in (or is within 10 m of, such as on a road beside it), with a list that can be filtered by type and sorted by date or name.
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

  * A company is placed, using the first of these that's found in OpenStreetMap:
    * at its registered address, matched by house number and street or by the name of the building;
    * on the street in the address, beside the closest house number that's mapped;
    * on an address with its postcode, or inside the postcode area where only that is mapped.
  * An address or street has to be near its postcode, or its postcode's sector, or if there's no postcode, in or near a town, village or hamlet in the address, so that one with the same name elsewhere isn't used. The matching is in `src/reports/address_locations.py`. Adding addresses to OpenStreetMap places more companies exactly.
  * Where neither the address nor the postcode is in OpenStreetMap, a company is placed at an approximate location inside its sector plus alpha or sector boundary from the Postcodes report, and shown as a ring.
  * Each year's companies are loaded from their own data file (`data-<year>.js`) only when that tab is opened, so the pages stay small as years are added.
  * For the IM99 list, addresses written differently for the same building are merged, and both live and dissolved companies are used to find a building's geographic postcode.
