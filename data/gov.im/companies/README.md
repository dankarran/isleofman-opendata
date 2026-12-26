# Isle of Man Companies Registry

Information about companies registered on the Isle of Man.

## Datasets

  * Live companies index :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/companies/outputs/companies-live.csv)
  * Non-live companies index :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/companies/outputs/companies-non-live.csv)
  * Old company names index :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/companies/outputs/old-names.csv)
  * Registries :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/companies/outputs/registries.csv)
  * Addressing (split from the whole addresses, see [below](#addressing))
    * Registered addresses, with how many companies have each :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/companies/outputs/addressing/addresses.csv)
    * Streets :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/companies/outputs/addressing/streets.csv)
    * Localities :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/companies/outputs/addressing/localities.csv)
    * Towns :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/companies/outputs/addressing/towns.csv)
    * Postcodes :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/companies/outputs/addressing/postcodes.csv)
    * Parishes :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/companies/outputs/addressing/parishes.csv)
    * Issues (names that aren't known, or may be misspelt) :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/companies/outputs/addressing/issues.csv)

## Open data provider

  * [Isle of Man Government](https://www.gov.im/about-the-government/government/open-data/)
    * [Companies Registry](https://www.gov.im/about-the-government/departments/enterprise/central-registry/companies-registry/)

## Known issues

  * *Incomplete data* - there isn't a consolidated published list, so the list here is based on searching using common terms and then any companies missing from the sequence. Some companies may fall through the net.

## Addressing

Registered addresses only come as whole addresses. `outputs/addressing/addresses.csv` has each different one (`Address`) split into the
same columns as the [land transaction addresses](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/land-transactions/README.md), using the names of
places and streets in OpenStreetMap and the land transactions. It also has:

  * `Companies` - how many companies have the address
  * `PO_Box` - the number of a PO Box
  * `Street_Source` - where the street's name is known from, or blank if it was only worked out from the address, which 
    includes many misspelt ones

It's done automatically, so some will be wrong, house names most often. A parish is only given where the address names one that isn't also a town or village. Where an address has two streets, `Street_Name` 
is the one with the house number, and the other is in `Locality`.

Misspelt towns and streets are corrected where they're in [addressing/corrections](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/addressing/README.md), and
`outputs/addressing/issues.csv` lists the names that still aren't known, with the known name each is probably meant to be
where there's one like it. Many are right, but not in OpenStreetMap yet. It also has streets only known from the land
transactions (`Source`) that are nearly the same as one in OpenStreetMap, as either could be misspelt.

`localities.csv` leaves out any with a road, street, promenade, flat, floor, level number, office or box in them, or ending in something like a postcode from
elsewhere. They're still in `addresses.csv`.

It's updated along with the rest of the data. To redo it with the latest names from OpenStreetMap, run 
`python update.py --addressing`.

## Data retrieval

The Companies Registry doesn't currently publish a complete list of companies, though they note they may look into this in the future.

The companies index is built up by searching for common terms in the Companies Registry which should cover the majority 
of company names. Any company numbers in the sequence that haven't been seen are then searched for using company number.

Current search terms:
  * *L* (includes Ltd, Limited, LLC, PLC, LP, etc.)
  * *INC*
  * *FOUNDATION*
  * *PARTNER*
  * *CORP*
  * *A*, *E*, *I*, *O*, *U*

## Other resources

  * [Company search](https://services.gov.im/ded/services/companiesregistry/welcome.iom)
  * [General statistics report](https://app.powerbi.com/view?r=eyJrIjoiZWU4NzI5MGUtMGUxYS00ZDVkLThkYmYtNjFhMzU5ZGQ2N2EzIiwidCI6IjM5YzAwODM2LWVkMTItNDhkYS05Yjk3LTU5NGQ4MDhmMDNlNSIsImMiOjl9)
  * [Public Records Office - registered dissolved company files](https://archives.gov.im/TreeBrowse.aspx?src=CalmView.Catalog&field=RefNo&key=S2)

## License

Contains public sector information licensed under the [Isle of Man Open Government Licence](https://www.gov.im/about-this-site/open-government-licence/).
