# Isle of Man Land Transactions data

Information about land transactions from ~2001 onwards, including address and pricing details.

## Datasets

  * Land transactions (with hash, partially cleansed with corrections) :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/land-transactions/outputs/land-transactions.csv)
  * Addressing (some known issues filtered out)
    * Addresses (unfiltered) :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/land-transactions/outputs/addressing/addresses.csv)
    * Streets :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/land-transactions/outputs/addressing/streets.csv)
    * Localities :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/land-transactions/outputs/addressing/localities.csv)
    * Towns :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/land-transactions/outputs/addressing/towns.csv)
    * Postcodes :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/land-transactions/outputs/addressing/postcodes.csv)
    * Parishes :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/land-transactions/outputs/addressing/parishes.csv)
  * Issues noted during processing (with hash of transaction) :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/land-transactions/outputs/issues.csv)

## Open data provider

  * [Isle of Man Government](https://www.gov.im/about-the-government/government/open-data/)
    * [Land transactions](https://www.gov.im/about-the-government/government/open-data/economy/land-transactions/)

## Known issues

  * *Data quality* - addressing data is often messy, with information ending up in the wrong columns, and this dataset is no different
  * *Incomplete data* - addressing data is incomplete as it's based on where land transactions have taken place since the process began to be digitised

## Automatic fixes

Spaces around house numbers and house names are removed, as most house numbers have one at the start in the source.

House numbers at the start of the street name are moved to the house number, where that's empty: `24 Sprucewood View` 
becomes `24` and `Sprucewood View`, and `4 And 5 Hillside Terrace` becomes `4 And 5` and `Hillside Terrace`. Street names 
that start with a number but aren't clearly a numbered address on one street are left as they are and noted as issues, 
such as `5 Acres` or `142 Bucks Road And 2A Windsor Road`.

## Fixing issues

To fix issues in land transactions, copy row from [outputs/issue-rows.csv](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/land-transactions/outputs/issue-rows.csv) and paste 
into [sources/corrections/rows.csv](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/land-transactions/sources/corrections/rows.csv) then update any fields necessary.

## Updating data

Run `python update.py --land-transactions`. This finds the current CSV link on the gov.im
[land transactions](https://www.gov.im/about-the-government/government/open-data/economy/land-transactions/) page and:

  * if it's different from the URL in [sources/sources.json](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/land-transactions/sources/sources.json), downloads and processes the new file, then updates the URL there
  * if it's the same, skips the update
  * if the link can't be found or the file can't be downloaded, logs a warning and leaves the data as it was

To reprocess the local file, such as after adding corrections, add `--land-transactions-skip-download`.

## License

Contains public sector information licensed under the [Isle of Man Open Government Licence](https://www.gov.im/about-this-site/open-government-licence/).
