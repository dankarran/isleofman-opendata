# Isle of Man Planning Applications data

A variety of datasets related to planning applications and appeals, including address details.

## Datasets

  * Planning applications
    * 2011-2023 :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/planning-applications/outputs/planning-applications.csv)
    * 2023-Now :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/planning-applications/outputs/planning-applications-weekly.csv)
      * To Nov 2024 from the weekly press lists on services.gov.im
      * From Nov 2024 from the [weekly lists](https://pbc.gov.im/online-applications/search.do?action=weeklyList) of applications validated each week on pbc.gov.im (see [#9](https://github.com/dankarran/isleofman-opendata/issues/9)), with the local authority from each application's parish. (The local authority is blank for weeks before late November 2026, which were back-filled from the lists alone to keep the load on the server down.) `Pub Date` is the Monday the week starts on, `Date` is the date the application was validated, and `URL` links to the application on pbc.gov.im. Map data from pbc.gov.im isn't used, as it isn't covered by the Open Government Licence.
  * Delegated decisions
    * 2011-2023 :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/planning-applications/outputs/delegated-decisions.csv)
  * Appeals 
    * 2011-2023 :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/planning-applications/outputs/appeals.csv)
  * Addressing (split from the whole addresses, see [below](#addressing))
    * Addresses, with the applications for each :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/planning-applications/outputs/addressing/addresses.csv)
    * Streets :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/planning-applications/outputs/addressing/streets.csv)
    * Localities :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/planning-applications/outputs/addressing/localities.csv)
    * Towns :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/planning-applications/outputs/addressing/towns.csv)
    * Postcodes :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/planning-applications/outputs/addressing/postcodes.csv)
    * Parishes :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/planning-applications/outputs/addressing/parishes.csv)
    * Issues (names that aren't known, or may be misspelt) :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/planning-applications/outputs/addressing/issues.csv)

## Addressing

Planning applications only come as whole addresses. `outputs/addressing/addresses.csv` has each different one (`Address`) split into the
same columns as the [land transaction addresses](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/land-transactions/README.md), using the names of
places and streets in OpenStreetMap and the land transactions. It also has:

  * `Applications` and `PA_Refs` - how many applications have the address, and their references
  * `PO_Box` - the number of a PO Box
  * `Address_Start_Inferred` - `Y` for addresses only in the weekly lists to Nov 2024, which joined the proposal and address
    together. Where the address starts is worked out from the capital letters, so some have the end of the proposal in 
    the house name.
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

## Open data provider

  * [Isle of Man Government](https://www.gov.im/about-the-government/government/open-data/)
    * [Planning applications](https://www.gov.im/about-the-government/government/open-data/energy-and-environment/planning-application-data/)

## License

Contains public sector information licensed under the [Isle of Man Open Government Licence](https://www.gov.im/about-this-site/open-government-licence/).
