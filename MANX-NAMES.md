# Tagging Manx names in OpenStreetMap

**Draft for discussion, 1 January 2027.** This is a proposal, not an agreed convention. The choices that need agreement from mappers and Manx speakers are under [Questions to settle](#questions-to-settle).

`name:gv` holds a name in Manx, but "the Manx name" can mean several things: an old farm name in an English spelling, the form a scholar recorded, or a modern translation on a street sign. This guide suggests how to tell them apart and which tag each belongs in.

## In short

  1. **Record names, don't make them.** Every `name:gv` should come from a sign, a source or someone who knows the name. Don't translate or respell a name yourself.
  2. **Spell it as signed.** Where there's a sign, its Manx goes in `name:gv`. Other spellings go in `alt_name:gv`.
  3. **Don't turn Balla- into Balley by rule**, or copy Balla- into `name:gv` by rule.
  4. **`name:en` is the name people use in English**, even if the words are Manx. It isn't a place for translations.
  5. **Say where it came from**, with `source:name:gv` and `name:gv:signed`.

## Kinds of name

| Kind | Example | Where it belongs |
| --- | --- | --- |
| Everyday name, often Manx in an English spelling | Ballakilley, Ballasalla | `name`, and `name:en` |
| Manx name in a Manx spelling | Balley Killey, Balley Sallagh | `name:gv` |
| Manx name used as it is by everyone | Close Caaig, Spooyt Vane | `name` and `name:gv` |
| Manx version of an English name | Straid y Vargee (Market Street) | `name:gv`, if signed or from a source |
| Another Manx spelling or name | Creg y Whaullian (Creg y Whualliam) | `alt_name:gv` |
| Manx name no longer used | Slieau Chiarn Gerjoil (Slieau Lhost) | `old_name:gv` |
| English translation shown on a sign, but not used | Chough Close (Close Caaig) | `alt_name:en`: see [Translations into English](#translations-into-english) |
| English explanation of what a name means | "White Spout" (Spooyt Vane) | Not a name: see [Translations into English](#translations-into-english) |

## Balla- and Balley

*Balley* is the Manx word for a farm, homestead, village or town. A [Culture Vannin column](https://www.iomtoday.co.im/news/entertainment/ballas-begs-and-cronks-how-places-are-named-in-the-manx-language-841629) describes Balley as the original Manx spelling and Balla as the anglicised one.

That doesn't make one right and the other wrong:

  * **Balla- is the established name.** It's what is on maps and in addresses, so it belongs in `name`.
  * **Balley isn't only a modern revival.** Kneen was already giving [forms with Balley](https://www.isle-of-man.com/manxnotebook/fulltext/pn1925/bh.htm) in 1925. What may be modern is a particular form on a particular sign.
  * **Older records vary too.** [Megaw's study](https://open.journals.ed.ac.uk/ScottishStudies/article/download/501/527/556) lists early spellings such as *Balesalc* (1428) for Ballasalla. An older spelling isn't automatically a more Manx one.

Changing the spelling by rule goes wrong, because more than the first word can differ:

| `name` | `name:gv` in OpenStreetMap | What a rule would miss |
| --- | --- | --- |
| Ballakilley | Balley Killey | Nothing: the simple case |
| Ballaugh | Balley ny Loughey, or Balley ny Loghey | The article, and the second word |
| Ballaquayle Road | Bayr Valley 'c Phaayl | The surname, from *mac*, "son of" |
| Ballakilpheric | Balley Keeill Pharick | *Keeill*, "church" |
| Baldrine | Balley Drine | It doesn't start with Balla- |

The form after another word can also change: Raad **Valley** Cross is the road of **Balley** Cross. Keep the change in the road's name, but don't carry it back to the place.

**If you only know the Balla- form,** leave `name:gv` empty. A gap is more useful than a guess, as it shows the name still needs checking. Use Balla- in `name:gv` only if a Manx sign or source spells it that way.

## Which Manx form goes in `name:gv`?

Use the first of these that you have:

  1. **The sign on the ground.**
  2. **A form supplied by a Manx language body**, such as [Coonceil ny Gaelgey](https://en.wikipedia.org/wiki/Coonceil_ny_Gaelgey), the advisory council that produces authoritative translations.
  3. **A map or document** that OpenStreetMap is allowed to use, such as the government's 1:25,000 map already cited on many names.
  4. **A historical source** that's out of copyright, such as Kneen or Moore. See [Historical maps and gazetteers](HISTORICAL-SOURCES.md#place-name-books).
  5. **Local knowledge** of a name that is really used.

Then:

  * **If they disagree,** the higher one goes in `name:gv` and the other in `alt_name:gv`. Don't replace a signed form because another seems more correct.
  * **If two signs disagree,** use the one on more signs, or the newer one, and put the other in `alt_name:gv`.
  * **If a sign has an obvious mistake,** still record it, and explain in a `note`. Ask a Manx speaker before deciding it's wrong.
  * **Capital letters** can follow normal writing, as many signs are all in capitals: Bayr y Traie, not Bayr Y Traie.

Broderick's *Placenames of the Isle of Man* is the modern scholarly standard, but is in copyright. Use it to understand a name, not to copy from.

## Translations into English

Some streets were named in Manx, and their signs also have an English translation. In 1985 Tynwald approved a recommendation that street signs should be bilingual "[except where the traditional Manx name is the accepted form](https://www.ssns.org.uk/wp-content/uploads/2019/10/12_Gawne_Man_2002_pp_173-183.pdf)". So even then, a Manx name wasn't expected to need an English one.

OpenStreetMap's [`name:en` page](https://wiki.openstreetmap.org/wiki/Key:name:en) says it's for the name that English speakers use, and not about names that are English in origin. Maps in English may show `name:en` instead of `name`, so a translation there would replace the name that everyone uses.

### Is the English name used?

Search for both in addresses. These are the rows mentioning each name in this repository's land transactions, live companies and annual planning applications, added together:

| Manx name | Rows | English name | Rows | So the name in use is |
| --- | ---: | --- | ---: | --- |
| Raad Bridjeen | 90 | Oystercatcher Road | 0 | Manx |
| Corran Pirragh | 60 | Kittiwake Crescent | 0 | Manx |
| Close Caaig | 48 | Chough Close | 0 | Manx |
| Raad Kirree Varrey | 46 | Storm Petrel Road | 0 | Manx |
| Imman Stronnag | 39 | Guillemot Drive | 0 | Manx |
| Bayr Yude Noo | 0 | St Jude's Road | 121 | English |
| Bayr Balleyleigh | 0 | Ballaleigh Road | 51 | English |
| Bayr y Trooan | 0 | Truggan Road | 36 | English |

All eight have the Manx in `name` and the English in `name:en` today, but they're two different situations. We haven't checked what their signs say. Addresses aren't proof on their own, so check the sign and ask locally too.

### How to tag them

  * **English name used:** put it in `name` and `name:en`, and the Manx in `name:gv`.
  * **Translation on the sign, but not used:** put the Manx in `name` and `name:gv`. Leave out `name:en`, and put the translation in `alt_name:en`, so that it's still recorded and can be searched for.
  * **Translation not on a sign, and not used:** it isn't a name. Leave it out, or put the meaning in `name:etymology:description`. That tag is widely used elsewhere, but has no wiki page of its own.

A translation can become a real name. If people use it, treat it as one.

## Recording the evidence

| Tag | Use |
| --- | --- |
| `name:gv:signed=yes` | A sign shows a Manx name. Add it alongside `name:gv`, or on its own if you couldn't read the name |
| `name:gv:signed=no` | You checked the signs, and there's no Manx name |
| `source:name:gv` | Where the name and spelling came from, such as `street sign`, `Isle of Man Government 1:25000 map (2007)` or `Kneen, Place-Names (1925)` |
| `source:alt_name:gv` | The same, for the other spelling |
| `note` | Anything the next mapper should know, such as signs that disagree |

[`name:gv:signed`](https://wiki.openstreetmap.org/wiki/Key:name:gv:signed) is already documented. `source:name:gv` follows the same pattern as [`source:name`](https://wiki.openstreetmap.org/wiki/Key:source:name). A photo on [Mapillary](https://www.mapillary.com) lets others check a sign.

## Worked examples

These show the pattern. We haven't checked the signs, so don't copy the `signed` and `street sign` tags without looking.

**A farm with a known Manx form**

```
name=Ballakilley
name:en=Ballakilley
name:gv=Balley Killey
source:name:gv=<where the spelling came from>
```

**A farm where only the Balla- form is known**

```
name=Ballaexample
```

**An English street name with a Manx version on the sign**

```
name=Market Street
name:en=Market Street
name:gv=Straid y Vargee
name:gv:signed=yes
source:name:gv=street sign
```

**A Manx street name with an unused translation on the sign**

```
name=Close Caaig
name:gv=Close Caaig
name:gv:signed=yes
alt_name:en=Chough Close
source:name:gv=street sign
```

**A sign and a historical source that differ** (made-up road)

```
name=Example Road
name:en=Example Road
name:gv=<form on the sign>
name:gv:signed=yes
source:name:gv=street sign
alt_name:gv=<form in Kneen>
source:alt_name:gv=Kneen, Place-Names (1925)
```

## Where things stand

From this repository's OpenStreetMap data, last updated in December 2026:

  * 2,121 features have `name:gv`. On 675 of them it's the same as `name`.
  * Only 30 of them have `source:name:gv`, and 4 have `name:gv:signed`. So for most Manx names, we can't tell whether the spelling came from a sign. Others may have a more general `source` or `source:name`.
  * 398 places (`place=*`) have a name starting Balla- or Bally-, and 375 of those have no `name:gv`. Of the rest, 16 use Balley, 5 repeat the Balla- form and 2 have something else.

### Names worth checking

These look like mistakes, but check the source or the sign before changing them:

  * [Ooigyn Dhoo](https://osm.org/node/10141404661): `name:gv=Origin Dhoo`
  * [Creg Mooar](https://osm.org/node/10145032832): `name:gv=Greg Mooar`
  * [Dreem Long](https://osm.org/node/10145032842): `name:gv=Dream Long`
  * [Dreemskerry Farm](https://osm.org/node/9197112051): `name:gv=Stashoon Laksaa`, which is Laxey Station
  * [Kerroogarroo Fort](https://osm.org/way/225093594): `name:gv=Ballachurry`, which looks like a different name for it
  * Names with more than one Manx spelling, such as Shore Road: Bayr y Traie, Bayr ny Traie, Bayre y Traie and Raad y Traie. Different streets can have different names, so only signs can settle these

## Questions to settle

  1. **Balla- in `name:gv`.** Should it be left empty until a Manx spelling is found, as suggested here, or hold the Balla- form, as these names are Manx in origin?
  2. **Signs against Manx language advice.** If Coonceil ny Gaelgey's form differs from the sign, should the sign still come first?
  3. **Historical forms.** Are forms from Kneen suitable for `name:gv` where there's no sign, or only for `alt_name:gv`? He was interpreting names, as well as recording them.
  4. **Using official forms.** Is there a list of the Manx names supplied for signs, and could it be released under an open licence?

## Next steps

  1. Ask Culture Vannin and Coonceil ny Gaelgey for their views on this draft, and about a list of names.
  2. Discuss it with Isle of Man mappers, and try it on a handful of streets with clear photos.
  3. Add what's agreed to the OpenStreetMap wiki, which now has only [brief advice](https://wiki.openstreetmap.org/wiki/WikiProject_Isle_of_Man#Mapping_names_in_Manx_and_English) for the Island.
  4. Only then, review existing names one by one. Bulk changes would need to follow OpenStreetMap's [rules for automated edits](https://wiki.openstreetmap.org/wiki/Automated_Edits_code_of_conduct), and would repeat the problem of changing spellings by rule.
  5. Update the [mapping suggestions](reports/mapping-suggestions/) to match, such as a check for names with no source, or for a `name:en` that looks like a translation.
