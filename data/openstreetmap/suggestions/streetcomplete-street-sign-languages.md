# StreetComplete quest idea: street sign names in another language

A draft proposal for a StreetComplete quest that asks for the name on a street sign in a second language, such as Manx on the Isle of Man or Welsh in Wales. It is written to be posted as a comment on [streetcomplete/StreetComplete#3411](https://github.com/streetcomplete/StreetComplete/issues/3411), the open "new quest" issue where this has already been discussed.

## Background from the StreetComplete issues

  * [#3411](https://github.com/streetcomplete/StreetComplete/issues/3411) (open, labelled "new quest"). The road name quest stops asking once a street has any name. The maintainer, westnordost, said re-asking would need data on where **every** street sign is multilingual, or every user would be asked for a name that isn't on the sign. He asked for a list in this form:
    ```
    IE: [en, ga]
    HK: [zh, en]
    ```
    matkoniecz suggested that "every road has a name in language X" is enough if there is an "unsigned" answer that tags `name:xx:signed=no`. Later in the thread, asked whether a shop name not in Thai would be tagged `name:th:signed=no`, westnordost answered "I guess so".
  * [#4220](https://github.com/streetcomplete/StreetComplete/issues/4220) (closed). A quest for adding names in a language of the user's choice was turned down: it would ask about too many streets whose signs don't have that language.
  * [#4876](https://github.com/streetcomplete/StreetComplete/issues/4876) (closed). An overlay for multilingual names was discussed. westnordost said a user setting for languages isn't "StreetComplete-y", pointed to the country metadata, suggested a quest might be better than an overlay since names rarely change, and noted a way to mark a street as having no multilingual name would be needed.

So the open questions are which regions to ask in, and what to tag when the sign doesn't have the language. This proposal answers both.

## What StreetComplete already has

  * `officialLanguages` in the [country metadata](https://github.com/streetcomplete/countrymetadata), per country and region. For the Isle of Man it is `[gv, en]` and for Wales (`GB-WLS`) `[en, cy]`. It isn't a list of languages on street signs: it covers 385 regions, many with languages that are rarely on signs.
  * `additionalStreetsignLanguages`, languages on signs that aren't official, such as `KR: [ko-Latn, en]`. This is closer, but it doesn't say the language is on (nearly) every sign.
  * The road name quest (`AddRoadName`) already lets users enter a street's name in several languages, but only for streets with no name at all. It skips streets tagged `name:signed=no`.

## Proposal

### Data: a list of street sign languages per region

A new country metadata file, for example `streetsignNameLanguages.yml`, listing the regions where street signs regularly show the name in another language and that language's name is wanted. It is kept short and checked with the local OpenStreetMap communities, not derived from `officialLanguages`:

```yaml
IM: [gv]       # Isle of Man: Manx
GB-WLS: [cy]   # Wales: Welsh
IE: [ga]       # Ireland: Irish
```

Other regions to confirm with their communities: Brussels (`fr`/`nl`), Hong Kong, Israel, Basque Country, Catalonia, Galicia and bilingual Finnish municipalities.

### Quest

  * **Question:** "What is the Manx name on this street's sign?" (the language name filled in from the list).
  * **Applies to:** the same roads as the road name quest (`highway` primary to residential, living street, pedestrian, not private), which have a `name`, in a listed region, where for a listed language:
    * `name:<lang>` isn't set,
    * `name:<lang>:signed` isn't set, and
    * `name:signed` isn't `no`.
  * **Answers:**
    1. Type the name as signed → `name:<lang>=…`. It can reuse the keyboard and language handling of the road name form.
    2. "The sign doesn't show a Manx name" → `name:<lang>:signed=no`. The quest is then not asked again.
    3. "The name above is already in Manx" → `name:<lang>` set to the value of `name`. This is for places where `name` is in that language but `name:<lang>` isn't tagged, which is common in parts of Wales.
    4. The usual "can't say" for streets whose sign can't be seen.

### Against the quest guidelines

  * **Answerable by a passer-by:** yes. Street name signs are on the street, and the answer is copied from the sign. No knowledge of the language is needed.
  * **Atomic:** yes, one name per question.
  * **Established tags:** `name:<lang>` is long established. `name:<lang>:signed=no` follows `name:signed=no` (about 44,000 uses, documented on the wiki) and the `*:signed` pattern used by `maxweight`, `opening_hours`, `ref` and others. It is new to most languages so far: `name:en:signed` has 81 uses, `name:zh:signed` 75 and `name:gv:signed` 69 (taginfo, December 2026). Maintainers suggested it in #3411.
  * **No spam:** a region is listed only if signs there regularly have the language, so the answer differs from street to street. Every answer changes a tag, so no street is asked twice.
  * **Effort versus impact:** on the Isle of Man alone, about 1,870 distinct street names, of which about 440 have `name:gv` (from the [Isle of Man open data](https://github.com/dankarran/isleofman-opendata)). Wales and Ireland would add tens of thousands of streets.

### Questions for the maintainers

  * Tag keys that depend on the region. The quest's filter would need the language of the country the street is in, so it can't be one fixed filter like other quests. Does the app have a pattern for this, or would the quest need one filter per listed language?
  * Whether the "already in this language" answer belongs in the quest, or whether the quest should only fill in a missing `name:<lang>`.
  * Whether to also ask for place names and bus stops later, or keep this to streets.
