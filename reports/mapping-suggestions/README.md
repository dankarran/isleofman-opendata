# Mapping suggestions

**[View the report](https://dankarran.github.io/isleofman-opendata/reports/mapping-suggestions/)**

Tasks that would improve OpenStreetMap for the Isle of Man. Some can be done remotely (armchair mapping); others need a visit to check something on the ground.

## What's in it

  * A map of tasks that can be filtered by where, place, task and status, with links to edit each one in iD or JOSM (JOSM through its remote control, adding the suggested tags).
  * For the tasks done in person, the possible Manx place names and the fixmes, a question for people who know the place, with a link to leave an OpenStreetMap note at that spot. It doesn't need an account or any editing. The note page can't be given any text, so there's an opening line to copy. An open note has a link to reply to it instead, which does need an account.
  * The address keeps the suggestion whose popup is open (`open=`), so a link to the page can point to one.
  * A place can be linked to with `place=`, on its own or with a task, such as [`#manx-name-unknown&place=laxey`](https://dankarran.github.io/isleofman-opendata/reports/mapping-suggestions/index.html#manx-name-unknown&place=laxey). Places are those in the [gazetteer](../gazetteer/), with the same areas, so some suggestions in the countryside aren't in any, and those in a place inside a town are in both.
  * A table page, and a GeoJSON file for each task.

## Tasks

  * **Address postcodes**: adding `addr:postcode` to OpenStreetMap addresses that match a land transaction, planning application or Companies Registry address, with a `source:addr:postcode` naming the dataset (the first of those three where more than one agrees).
    * Matches are on house number or name and street, kept only near features that already have that postcode, or in its sector where it isn't mapped yet.
    * Each has a confidence based on how near it is, raised a level where at least two of the three nearest neighbours on the same street have the same postcode, with conflicts where the datasets disagree. Postcodes not yet in OpenStreetMap at all are flagged as new, whatever their confidence, and can be shown on their own.
    * `addr:city` and `addr:country` are suggested too where the address doesn't have them, as they are with any address tags. The town is the one its neighbours on the street have, or addresses nearby if it's also the place they're in, or the one in the dataset's address. It's left out if none of those gives one, or if the address has another place tag such as `addr:place`.
  * **Address postcodes to check**: addresses whose `addr:postcode` isn't the one the same datasets give, where at least two of the three nearest neighbours that match a dataset have its postcode too.
  * **Address street names**: fixing addresses whose `addr:street` isn't any name of a street within 500 m (`name`, `alt_name`, `name:en`, `name:gv` and others), suggesting a street nearby spelt nearly the same; and addresses with a house number but no street.
  * **Street name spellings**: checking street names spelt two nearly identical ways where their ways meet, suggesting the spelling used on more of the street.
  * **Buildings in residential areas**: drawing the buildings in residential areas (`landuse=residential`) with none mapped yet, largest first.
  * **Farms**: improving farms mapped as `place=farm`: naming the farmyard a farm node is in or next to, drawing a farmyard where there's none, adding a `postal_code` or a full address on the farmyard (from land transactions, planning applications or company addresses with the farm's name, with or without "Farm", whose postcode is near the farm), and drawing the buildings in farmyards with none.
  * **Notes**: resolving notes of two kinds, the oldest of each first: the open notes left on OpenStreetMap (also in the [OpenStreetMap notes](../openstreetmap-notes/) report, with all their replies), with a link to the latest Mapillary photos within 50 m, and `fixme` tags on features, with the same fixme on features close together taken together. The status filter shows one kind or the other. An open note isn't on a feature, so has no `osm` in the GeoJSON, but a `note_url`.
  * **Manx names on signs**: reading the Manx name off signs where a feature has `name:gv:signed=yes` but no `name:gv`.
  * **Street signs to check**: checking the signs of named streets with neither `name:gv` nor `name:gv:signed` for a Manx name, those within 100 m of a street that has one first. The ways of a street are taken together, so a street with either tag on any of its ways is left out.
  * **Possible Manx place names**: checking whether the possible Manx names in the [Manx place names](../manx-place-names/) report are Manx, and how they're spelt. Those with the name in the Manx name of a road within 2 km come first (Fistard and `Raad Fistard`), including a few not in that report. Next are places with an English name that a road's Manx name translates (Mount Rule and `Raad Cronk Rule`), then those where another place of the same name has a Manx name. The name isn't offered as a tag to add, as many are anglicised spellings.
  * **Rural building names**: finding the names of rural buildings (outside the urban land use areas, within 200 m of a named road, with no name or address), with buildings within 50 m of each other taken together. Buildings of types that don't usually have a name (such as barns and shelters) are left out, and so are those in farmyards and in the grounds of schools, shops, sports centres, quarries and other sites: the types and areas are set in the task's `ignore_buildings` and `ignore_areas` options in `tasks.py`. An area with a tag that isn't in the `farmyards` or `facilities` dataset needs adding to one of them in `data/openstreetmap/sources/sources.json` first.
  * **House numbers**: adding house numbers or names along streets that are mostly in urban areas, with at least 3 buildings within 50 m but fewer than 3 addresses mapped (with a house number or name, and an `addr:street` that is one of the street's names).
    * Each says how far the numbers are known to go, and how many are known on each side, from the addresses of companies, planning applications and land transactions, with the record that has the highest one. The records only have some of the numbers, so it's the least there could be. Numbers far too high for the buildings along the street are left out, as they're usually something else.
    * Records with a street spelt nearly the same nearby (Sunningdale Drive, for Sunngingdale Drive) are used where no street has their spelling, with a note to check the sign if most of them do.
    * Where the records have no numbers but at least 3 house names, it's to check the names instead. Streets with neither are left out.
  * **Construction sites**: checking construction sites (`landuse=construction`), those with a passed `opening_date` first, then those not edited in OpenStreetMap or checked (`check_date`) for longest.

## Data sources

  * [OpenStreetMap](https://www.openstreetmap.org), including the `farmyards`, `facilities`, `manx-names-signed` and `notes` datasets
  * [Isle of Man Government](https://www.gov.im/about-the-government/government/open-data/) land transactions, planning applications and Companies Registry

## How it's built

Tasks are set up in `src/reports/mapping_suggestions/tasks.py`, where new ones can be added. Simple tasks that look for features with some tags but not others (`tag_check`) need no code of their own. A task's optional `ask` sets the question and the start of the note, or `asks` those for each status. Its `how` is shown as mapping tips with every suggestion, and its `tips` only with those of one status, such as the farms whose farmyard needs drawing.
