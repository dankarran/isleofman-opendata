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
  * Addressing
    * Postcodes :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/planning-applications/outputs/addressing/postcodes.csv)

## Open data provider

  * [Isle of Man Government](https://www.gov.im/about-the-government/government/open-data/)
    * [Planning applications](https://www.gov.im/about-the-government/government/open-data/energy-and-environment/planning-application-data/)

## License

Contains public sector information licensed under the [Isle of Man Open Government Licence](https://www.gov.im/about-this-site/open-government-licence/).
