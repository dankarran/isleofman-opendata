# Address corrections

Misspelt names in the addresses of [companies](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/companies/README.md) and
[planning applications](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/planning-applications/README.md), and what they should be, used when splitting the addresses
into their parts:

  * Towns, villages and other places :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/addressing/corrections/towns.csv)
  * Streets :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/addressing/corrections/streets.csv)

Each has a `From` and a `To`. Capitals, punctuation, spaces and abbreviations (Rd, Ave) don't matter in `From`, and `To` has to
be a name that's in OpenStreetMap or the land transactions, or it's ignored with a warning. A correction applies all over the
Island. Misspelt towns in the [land transactions corrections](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/land-transactions/sources/corrections/towns.csv) are used too.

A street with a blank `To` is one whose right spelling isn't certain. It's kept as it's written, and listed in the issues.

These are only for mistakes. Another name for somewhere (The Braaid for Braaid) is best added to it in OpenStreetMap, as
`alt_name` or `loc_name`: the addresses then use its main name, and any correction here for that name is ignored.

Nothing has to be kept up to date here. To add more, look for any with a `Suggestion` in the `issues.csv` of
[companies](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/companies/outputs/addressing/issues.csv) or
[planning applications](https://github.com/dankarran/isleofman-opendata/blob/main/data/gov.im/planning-applications/outputs/addressing/issues.csv), and check it's right, as some are of a
different street with a similar name. Then run `python update.py --addressing --reports`.
