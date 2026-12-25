# New land transactions

**[View the report](https://dankarran.github.io/isleofman-opendata/reports/land-transactions/)**

Land and property transactions completed since 2024, with their prices, mapped at their address, or as near to it as can be found.

## What's in it

  * Counts and median prices by year and postcode district, and counts by parish, price band, month and land use.
  * A map placing each transaction at its address, street or postcode, coloured by the urban land use area it falls in (or is within 10 m of, such as on a road beside it), with a list that can be filtered by price band and sorted by date or price.
  * A table page listing the transactions, sortable by any column.
  * Both pages open on the latest 60 days (long enough to always span more than one monthly update), with a tab for each year.
  * A summary page listing the postcodes not yet in OpenStreetMap.

## Data sources

  * [Isle of Man Government](https://www.gov.im/about-the-government/government/open-data/) Land Registry monthly transaction report (see [the dataset](../../data/gov.im/land-transactions/))
  * [OpenStreetMap](https://www.openstreetmap.org)

## How it's built

Built by `src/reports/land_transactions.py`.

  * Transactions are dated by their completion date (`MinCompletionDate`), with the acquisition date alongside.
  * They're placed as in the [New company registrations](../company-registrations/) report: at their address, or else on its street or at their postcode, or at an approximate location in its sector plus alpha or sector where none of those are in OpenStreetMap.
