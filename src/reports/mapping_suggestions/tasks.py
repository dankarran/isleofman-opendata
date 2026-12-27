from src.reports.mapping_suggestions import address_postcodes, buildings, construction, farms, notes, possible_manx, residential, street_names, tag_checks

"""
The tasks in the Mapping suggestions report

Each task finds OpenStreetMap features that could be improved, and is either done remotely ("remote", armchair
mapping from other data or imagery) or needs a visit ("survey", checking something on the ground).

To add a task, add an entry to TASKS:

  id          short name, used in the page address (index.html#<id>) and the task's GeoJSON file
  title       what to do, as an instruction: "Add the postcode to an address"
  mode        "remote" or "survey"
  colour      marker colour on the map
  summary     a sentence on what the task finds and why it helps (HTML)
  how         how to do it, shown with every suggestion as its mapping tips (HTML). Optional if there are tips
  tips        optional: {status: how to do those (HTML)}, shown before how with the suggestions of that status
              only, for a task whose statuses are different jobs or need different care. A tip for a flag is
              shown instead of the status's
  photo_tip   optional: how to use the Mapillary photos (HTML), shown after how with suggestions that have some
  ask         optional: for tasks someone local may know the answer to without editing the map, {"question", "note"}:
              what to ask them, and the start of an OpenStreetMap note for them to finish (text, with {title}
              for the suggestion's title, {link} for its first feature's address, {fixme} for its fixme tag and
              {road} for the Manx name of the road in its evidence).
              Shown with a link to leave a note at that spot
  asks        optional: {status: an ask}, for a task where only the suggestions of some statuses have a question,
              or each status has its own
  sources     keys of SOURCES in src/reports/__init__.py, for the badges
  datasets    the datasets it uses, as "<provider key>:<slug>" from data/*/datasets.json (such as osm:farmyards),
              so the tiles on the site's Datasets page can link to it (a tag_check's own dataset is added)
  statuses    optional: labels for the suggestions' status values, in order (such as confidence)
  flags       optional: {flag: label}, for something that can be true of suggestions of any status (such as a new
              postcode), with a tick box to show only those
  find        function(task) returning the suggestions, each a dict of:
                elements   [{"type": "node" | "way", "id": 123}], the OpenStreetMap features to edit
                           (empty for an open note, which isn't on one)
                osm_note   optional: the id of an open OpenStreetMap note to resolve
                lat, lon   where to show it on the map
                title      what it is: an address, a street name
                note       why it is suggested (text)
                tags       optional: tags to add, {key: value} (offered as a one-click JOSM edit). Where they
                           include address tags, any missing addr:city and addr:country are added to them
                           (see address_towns.py)
                current    optional: relevant tags it has now, {key: value}
                evidence   optional: [{source, text, url, address, value}], the records behind it
                photos     optional: places with Mapillary photos nearby, [{text, date, when, pano, lat, lon}]
                           (see photos.py)
                status     optional: one of the task's statuses
                flags      optional: a list of the task's flags
              in the order they should be listed
  options     anything find needs

A task that only looks for features with some tags but not others can use tag_check, with no code of its own:
it reads one of the datasets in data/openstreetmap/outputs/ (add a query for a new one to
data/openstreetmap/sources/sources.json).
"""


def tag_check(dataset, where, missing=(), group_by=None, show_tags=(), note="", near=None,
              street_photos=False, **task):
    """A task finding features in an OpenStreetMap dataset that match `where` but lack the `missing` tags.

    where: {key: value}, value a string, a list of strings, True (any value) or False (absent)
    group_by: a tag (such as name) whose features near each other are one suggestion, for streets split
              into several ways
    near: optional, to list first the suggestions near other features of the dataset, with statuses "near"
          and "other" (give their labels in statuses): {"where": <as above, for the other features>,
          "metres": <how near>, "note": <added to the note of those near, with {metres} or
          {distance} ("Next to" or "<n> m from"), and the nearest one's {name}, {label} (its name with its
          Manx name, if different, in brackets) and other tags (: as _, such as {name_gv})>}
    street_photos: whether to link to Mapillary at the ends of each street that have photos (street_ends.py)
    """
    return {
        **task,
        "datasets": task.get("datasets") or [f"osm:{dataset}"],
        "find": tag_checks.find,
        "options": {"dataset": dataset, "where": where, "missing": list(missing), "group_by": group_by,
                    "show_tags": list(show_tags), "note": note, "near": near,
                    "street_photos": street_photos},
    }


# Highway types that are streets, for tasks about street names and signs (not paths, tracks or service roads)
STREET_HIGHWAYS = ["trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street",
                   "pedestrian", "trunk_link", "primary_link", "secondary_link", "tertiary_link"]


# Types of building (building=*) that don't usually have a name or address of their own, for tasks about buildings
MINOR_BUILDINGS = ["garage", "garages", "shed", "greenhouse", "roof", "hut", "ruins", "bunker", "carport",
                   "construction", "service", "kiosk", "toilets", "transformer_tower", "container", "barn",
                   "farm_auxiliary", "stable", "cowshed", "sty", "silo", "storage_tank", "water_tower", "boathouse",
                   "bridge", "tent", "static_caravan", "outbuilding", "allotment_house", "shelter"]


TASKS = [
    {
        "id": "address-postcode",
        "title": "Add the postcode to an address",
        "mode": "remote",
        "colour": "#0b5cad",
        "sources": ["govim", "osm"],
        "datasets": ["osm:addresses", "osm:postcodes", "osm:postal_codes", "govim:land-transactions",
                     "govim:planning-applications", "govim:companies"],
        "summary": "OpenStreetMap addresses with no <code>addr:postcode</code> that match the address of a "
                   "land transaction, a planning application or a company's registered address, near features "
                   "that already have that postcode (or, for a postcode not yet mapped, others in its sector).",
        "how": "Check the address matches, then add <code>addr:postcode</code>, with "
               "<code>source:addr:postcode</code> naming the dataset. <code>addr:city</code> and "
               "<code>addr:country</code> are included where it doesn't have them: the town is the one its neighbours "
               "have, or failing that the one in the dataset.",
        "tips": {
            "new-postcode": "This postcode isn't in OpenStreetMap yet, so adding it puts it on the map. The "
                            "confidence is from how close others in the same sector are, and whether neighbours "
                            "are matched to it too.",
            "high": "Other features with this postcode, or neighbours matched to it too, are close by, so it's "
                    "likely to be right.",
            "conflict": "The datasets disagree about this postcode, so check another source before adding one.",
        },
        "statuses": {"high": "High confidence", "medium": "Medium confidence", "low": "Low confidence",
                     "conflict": "Conflicting postcodes"},
        "flags": {"new-postcode": "New postcode"},
        "find": address_postcodes.find,
        # datasets with addresses, in order of preference for source:addr:postcode where more than one agrees
        "options": {"sources": ["land-transactions", "planning-idox", "companies-live", "companies-non-live"]},
    },
    {
        "id": "address-postcode-check",
        "title": "Check the postcode of an address",
        "mode": "remote",
        "colour": "#6a3d9a",
        "sources": ["govim", "osm"],
        "datasets": ["osm:addresses", "osm:postcodes", "osm:postal_codes", "govim:land-transactions",
                     "govim:planning-applications", "govim:companies"],
        "summary": "Addresses whose <code>addr:postcode</code> isn't the one in land transactions, planning "
                   "applications or companies' registered addresses, where neighbours on the street have the "
                   "datasets' postcode too.",
        "how": "Either could be wrong. Look at the address's history in OpenStreetMap for where its postcode came "
               "from, and keep it if that's a better source, such as someone who lives there. Otherwise change "
               "<code>addr:postcode</code>, with <code>source:addr:postcode</code> naming the dataset.",
        "tips": {
            "used": "The street has both postcodes, so check which side of the change this address is on.",
        },
        "statuses": {"unused": "Not used on this street in the datasets", "used": "Used elsewhere on the street"},
        "find": address_postcodes.find_disputed,
        "options": {"sources": ["land-transactions", "planning-idox", "companies-live", "companies-non-live"]},
    },
    {
        "id": "address-street",
        "title": "Fix the street name of an address",
        "mode": "remote",
        "colour": "#e6ab02",
        "sources": ["osm"],
        "datasets": ["osm:addresses", "osm:named-highways"],
        "summary": "Addresses whose <code>addr:street</code> isn't the name of any street within 500 m (nor "
                   "another name of one: its <code>alt_name</code>, <code>name:en</code> or <code>name:gv</code>, "
                   "as addresses often use the English name of a street signed in Manx), and addresses with a house number "
                   "but no <code>addr:street</code> or <code>addr:place</code>. Addresses with the same street "
                   "close together are one suggestion.",
        "tips": {
            "typo": "The street nearby is spelt nearly the same, so correct <code>addr:street</code> to match it, "
                    "once you're sure it's the same street.",
            "unknown": "The street may be unmapped, unnamed or named differently, or the address may be wrong: check "
                       "imagery or other sources.",
            "missing": "Add <code>addr:street</code> (or <code>addr:place</code>) for the street the house is on.",
        },
        "statuses": {"typo": "Nearly matches a street nearby", "unknown": "No street of that name nearby",
                     "missing": "No street given"},
        "find": street_names.address_streets,
        "options": {},
    },
    {
        "id": "street-name-variant",
        "title": "Check a street name spelt two ways",
        "mode": "remote",
        "colour": "#666666",
        "sources": ["osm"],
        "datasets": ["osm:named-highways"],
        "summary": "Streets whose ways are named in two nearly identical ways where they meet, such as a "
                   "letter missing or doubled, or a space in one but not the other.",
        "how": "Check which spelling is right (from street signs, imagery or official sources), then rename the "
               "other ways, and change <code>addr:street</code> on any addresses that use the wrong spelling. "
               "The name used on more of the street is suggested, but that isn't always the right one.",
        "find": street_names.name_variants,
        "options": {},
    },
    {
        "id": "residential-buildings",
        "title": "Draw the buildings in a residential area",
        "mode": "remote",
        "colour": "#17becf",
        "sources": ["osm"],
        "datasets": ["osm:urban-landuse", "osm:buildings"],
        "summary": "Residential land use areas (<code>landuse=residential</code>) with no buildings mapped inside "
                   "them, largest first.",
        "how": "Trace the buildings from aerial imagery, tagging houses <code>building=house</code> (or "
               "<code>building=detached</code>, <code>semidetached_house</code>, <code>terrace</code> ...) and "
               "garages and sheds as such. If no houses have been built yet, change the area to "
               "<code>landuse=construction</code> or <code>landuse=greenfield</code> instead.",
        "statuses": residential.STATUSES,
        "find": residential.find,
        "options": {},
    },
    {
        "id": "farm",
        "title": "Improve the mapping of a farm",
        "mode": "remote",
        "colour": "#bcbd22",
        "sources": ["osm", "govim"],
        "datasets": ["osm:named-places", "osm:farmyards", "osm:buildings", "govim:land-transactions",
                     "govim:planning-applications", "govim:companies"],
        "summary": "Farms mapped as a <code>place=farm</code> node (often from the 1:25,000 map, which didn't "
                   "always make clear which buildings a name was for), checked against the farmyards "
                   "(<code>landuse=farmyard</code>) and the government datasets with addresses: name a farmyard the "
                   "node is in or next to, draw a farmyard where there's none, add a postcode or a full address "
                   "found under the farm's name (with or without \"Farm\") near where the farm is, and draw the "
                   "buildings in farmyards that have none.",
        "tips": {
            "name-farmyard": "Add the farm's <code>name</code> to the farmyard, checking on imagery that it is the "
                             "farm's.",
            "draw-farmyard": "Trace the yard and buildings around the farm node from aerial imagery as "
                             "<code>landuse=farmyard</code>, with the farm's name.",
            "postcode": "Check the address is this farm (farm names are used more than once on the island), then add "
                        "<code>postal_code</code> with <code>source:postal_code</code>.",
            "address": "Check the address is this farm (farm names are used more than once on the island), then add "
                       "the address tags to the farmyard, or to the farmhouse if it is mapped.",
            "buildings": "Trace the farmhouse and farm buildings in the yard from aerial imagery.",
        },
        "how": "If it's no longer a working farm, change <code>place=farm</code> to <code>place=locality</code> (or "
               "<code>place=isolated_dwelling</code> if it's now a single house), and map the area as what it is "
               "now, such as <code>landuse=residential</code>, instead of a farmyard.",
        "statuses": farms.STATUSES,
        "find": farms.find,
        # datasets with addresses, in order of preference for source:postal_code where more than one agrees
        "options": {"sources": ["land-transactions", "planning-idox", "companies-live", "companies-non-live"]},
    },
    {
        "id": "resolve-note",
        "title": "Resolve a note",
        "mode": "remote",
        "colour": "#1b9e77",
        "sources": ["osm", "mapillary"],
        "datasets": ["osm:notes", "osm:fixme", "mapillary:sequences"],
        "summary": "Open notes left on OpenStreetMap by anyone who spotted something to check or fix (also in the "
                   "<a href=\"../openstreetmap-notes/index.html\">OpenStreetMap notes</a> report, with all their "
                   "replies), and nodes and ways with a <code>fixme</code> (or <code>FIXME</code>) tag, left by a "
                   "mapper about something they weren't sure of or couldn't finish. The same fixme on features close "
                   "together is one suggestion. The oldest of each are listed first, as the most likely to have been "
                   "dealt with but not closed or removed.",
        "how": "Use imagery or other open data, or a visit when it needs one (a name, a sign, whether something is "
               "still there).",
        "photo_tip": "The Mapillary photos may show the answer, more likely if they were taken since the note was "
                     "opened.",
        "tips": {
            "note": "Read the whole note on OpenStreetMap, as it may have been answered or closed since. Make any "
                    "change to the map, then close the note, saying what you did. If it can't be resolved yet, reply "
                    "with what you found and leave it open.",
            "fixme": "Fix what the note asks, then remove the <code>fixme</code> tag. If it can't be resolved yet, "
                     "leave it, adding to the note what you found.",
        },
        # an open note is replied to instead (see popup in map.js)
        "asks": {
            "fixme": {"question": "A mapper wasn't sure about this. Do you know, or could you have a look?",
                      "note": "{link} has the fixme \u201c{fixme}\u201d. What I know: "},
        },
        "statuses": notes.STATUSES,
        "find": notes.find,
        "options": {},
    },
    tag_check(
        id="manx-name-signed",
        title="Read the Manx name on the street sign",
        mode="survey",
        colour="#1a9641",
        sources=["osm"],
        summary="Streets and other features tagged <code>name:gv:signed=yes</code>, so the sign shows a Manx "
                "name, but with no <code>name:gv</code> yet.",
        how="Read the Manx name on the sign and add it as <code>name:gv</code>, spelt as signed. A photo "
            "helps others check it. If the sign has no Manx name, set <code>name:gv:signed=no</code>.",
        ask={"question": "What Manx name is on the sign for {title}?",
             "note": "The Manx name on the street sign for {title} is: "},
        dataset="manx-names-signed",
        where={"name:gv:signed": "yes"},
        missing=["name:gv"],
        group_by="name",
        show_tags=["highway"],
        note="Signed with a Manx name, which isn't mapped yet.",
    ),
    tag_check(
        id="manx-name-unknown",
        title="Check a street sign for a Manx name",
        mode="survey",
        colour="#7570b3",
        sources=["osm", "mapillary"],
        summary="Named streets with no Manx name (<code>name:gv</code>) and nothing yet recorded about whether "
                "their sign shows one (<code>name:gv:signed</code>), those near streets that already have a Manx "
                "name first, as signs are often put up across an area at once.",
        how="Look at the street's name signs. If one shows a Manx name, add it as <code>name:gv</code>, spelt "
            "as signed, with <code>name:gv:signed=yes</code>. If none does, add <code>name:gv:signed=no</code>, "
            "so the street isn't checked again. A photo helps others check it.",
        photo_tip="The Mapillary photos may show the sign: check when they were taken, and only add "
                  "<code>name:gv:signed=no</code> from one if you can read the whole sign.",
        ask={"question": "Is there a Manx name on the sign for {title}? If so, what is it?",
             "note": "Manx name on the street sign for {title} (or none): "},
        statuses={"near": "Near streets with a Manx name", "other": "Other streets"},
        dataset="named-highways",
        # also linked from the Manx names on signs dataset, where its answers are recorded
        datasets=["osm:named-highways", "osm:manx-names-signed", "mapillary:sequences"],
        where={"highway": STREET_HIGHWAYS},
        missing=["name:gv", "name:gv:signed"],
        group_by="name",
        show_tags=["highway"],
        near={"where": {"name:gv": True}, "metres": 100,
              "note": "{distance} {label}, which has a Manx name."},
        street_photos=True,
    ),
    {
        "id": "manx-name-possible",
        "title": "Check a possible Manx place name",
        "mode": "remote",
        "colour": "#b2182b",
        "sources": ["osm"],
        "datasets": ["osm:named-places", "osm:named-natural", "osm:named-highways"],
        "summary": "Places and natural features with no Manx name (<code>name:gv</code>) whose name contains a common "
                   "part of Manx names, such as <code>bal</code> or <code>cronk</code>, so may already be one. These "
                   "are the possible Manx names in the <a href=\"../manx-place-names/index.html\">Manx place "
                   "names</a> report. Those with the name in the Manx name of a road nearby, such as Fistard and "
                   "<code>Raad Fistard</code>, are first, and include a few without a common part. "
                   "Next are places with an English name that a road's Manx name translates, such as Mount Rule and "
                   "<code>Raad Cronk Rule</code>.",
        "tips": {
            "road": "The road's Manx name suggests this one is Manx, and how it's spelt. Its first letter may have "
                    "changed after a word like Raad or Bayr: Raad <em>Valley</em> Cross is the road of "
                    "<em>Balley</em> Cross.",
            "translated": "The road's Manx name translates this place's name, so may have its Manx name in it, after "
                          "the words for the road: Mount Murray Back Road is Raad Cooyl <em>Cronk Murray</em>. Its "
                          "first letter may have changed after them: Raad <em>Vradda</em> Heear is the road of "
                          "<em>Bradda</em> West.",
        },
        "how": "If the name is Manx, add it as <code>name:gv</code>, in its Manx spelling. That's often the same as "
               "the name on the map, but not always: Ballakilley is Balley Killey. Check with someone who knows "
               "Manx or a source that OpenStreetMap can use, rather than copying the name across. Some are "
               "English names that happen to contain a Manx element: leave those as they are.",
        "ask": {"question": "Is {title} a Manx name? If so, how is it spelt in Manx?",
                "note": "Manx spelling of {title} (or not a Manx name), and how I know: "},
        "asks": {"translated": {
            "question": "The road here is called {road} in Manx. What is {title} called in Manx?",
            "note": "Manx name of {title}, and how I know: "}},
        "statuses": possible_manx.STATUSES,
        "find": possible_manx.find,
        "options": {},
    },
    {
        "id": "rural-building",
        "title": "Find the name of a rural building",
        "mode": "survey",
        "colour": "#e7298a",
        "sources": ["osm", "mapillary"],
        "datasets": ["osm:buildings", "osm:named-highways", "osm:urban-landuse", "osm:farmyards",
                     "osm:facilities", "mapillary:sequences"],
        "summary": "Buildings outside the mapped urban land use areas, within 200 m of a named road, with no name "
                   "or address in OpenStreetMap, nor an address on a point inside them. Buildings within 50 m "
                   "of each other are one suggestion. Garages, sheds, barns and other buildings that don't "
                   "usually have an address are left out, and so are those in a farmyard, which are part of the farm "
                   "(see <a href=\"#farm\">Improve the mapping of a farm</a>), or in the grounds of a school, "
                   "shop, sports centre, campsite, quarry or other such site.",
        "how": "Look for a name or number on the gate, door or post box, or ask. Add it as "
               "<code>addr:housename</code> (or <code>addr:housenumber</code>) with <code>addr:street</code> "
               "or <code>addr:place</code>, and <code>addr:postcode</code> if you know it.",
        "tips": {"group": "A group of houses this size may need <code>landuse=residential</code> drawn around it, as "
                          "well as their names."},
        "photo_tip": "The name may be readable in the Mapillary photos.",
        "ask": {"question": "Do you know the name or number shown outside?",
                "note": "The house name or number shown outside is: "},
        "statuses": {"home": "Tagged as a house", "other": "Other buildings",
                     "group": "Group of 5 or more buildings"},
        "find": buildings.rural_unnamed,
        "options": {
            "road_metres": 200,
            "cluster_metres": 50,
            # areas whose buildings are ignored, {key: [values]}, or True for any value: any in the farmyards and
            # facilities datasets (add others to those in data/openstreetmap/sources/sources.json)
            "ignore_areas": {
                "landuse": ["farmyard", "quarry", "landfill", "cemetery", "military", "recreation_ground",
                            "plant_nursery", "greenhouse_horticulture", "animal_keeping", "ferry_terminal"],
                "amenity": ["school", "kindergarten", "college", "university", "hospital", "clinic", "prison",
                            "police", "fire_station", "place_of_worship", "grave_yard", "community_centre", "fuel",
                            "recycling", "restaurant", "pub", "cafe"],
                "shop": True,
                "leisure": ["sports_centre", "golf_course", "horse_riding", "marina", "park", "track"],
                "tourism": ["zoo", "museum", "attraction", "hotel", "camp_site", "caravan_site"],
                "man_made": ["wastewater_plant", "water_works", "pumping_station", "works", "pier", "breakwater"],
                "power": ["plant", "substation"],
                "aeroway": ["aerodrome"],
                "historic": ["castle"],
                "railway": ["station"],
            },
            # types of building ignored (building=*)
            "ignore_buildings": MINOR_BUILDINGS + [
                "agricultural", "beach_hut", "conservatory", "depot", "glamping_pod", "grandstand", "hangar",
                "hospital", "industrial", "parking", "pavilion", "portacabin", "riding_hall", "school", "tower",
                "train_station", "utility", "warehouse"],
        },
    },
    {
        "id": "urban-house-numbers",
        "title": "Add house numbers or names along a street",
        "mode": "survey",
        "colour": "#a6761d",
        "sources": ["osm", "govim"],
        "datasets": ["osm:buildings", "osm:named-highways", "osm:addresses", "osm:urban-landuse",
                     "govim:land-transactions", "govim:planning-applications", "govim:companies"],
        "summary": "Streets mostly inside the mapped urban land use areas, with at least 3 buildings within 50 m, "
                   "but fewer than 3 addresses mapped on them (addresses with <code>addr:housenumber</code> "
                   "or <code>addr:housename</code>, and that <code>addr:street</code>, or another name of the street such as its "
                   "<code>alt_name</code>), those with the most buildings first. Each says how far the numbers go at least, "
                   "from the addresses of companies, planning applications and land transactions. Where those only have house "
                   "names, it's to check the names instead, and streets with neither are left out.",
        "how": "Walk the street noting the number or name on each door or gate, then add <code>addr:housenumber</code> or "
               "<code>addr:housename</code>, and <code>addr:street</code>, to each building (or an address point for "
               "each flat or unit). Numbers usually run odd on one side and even on the other, so a few readings can "
               "fill in the rest. The ones known are only those in the records, so there may be more.",
        "tips": {"names": "Check whether the houses have numbers at all, or only names."},
        "ask": {"question": "Do you know how the houses on {title} are numbered?",
                "note": "House numbers on {title} (where they start and end, and which side is odd or even): "},
        "asks": {"names": {"question": "Do the houses on {title} have numbers, or only names?",
                           "note": "Houses on {title} (whether they have numbers, and the names of any that don't): "}},
        "statuses": {"none": "No addresses", "few": "1 or 2 addresses", "names": "House names only"},
        "find": buildings.urban_numbers,
        "options": {"building_metres": 50, "min_buildings": 3, "max_addresses": 2, "urban_share": 0.5, "min_names": 3,
                    "ignore_buildings": MINOR_BUILDINGS},
    },
    {
        "id": "construction-site",
        "title": "Check how a construction site is getting on",
        "mode": "survey",
        "colour": "#d95f02",
        "sources": ["osm", "mapillary"],
        "datasets": ["osm:construction", "mapillary:sequences"],
        "summary": "Areas mapped as <code>landuse=construction</code>, which need updating once the work is "
                   "finished: any whose <code>opening_date</code> has passed first, then those that haven't been "
                   "edited or checked (<code>check_date</code>) for longest.",
        "how": "If it's finished, change the land use to what was built (such as <code>landuse=residential"
               "</code>) and map the new buildings, roads and addresses. If work is still going on, add "
               "<code>check_date</code> with the date of the visit, and anything learnt such as "
               "<code>opening_date</code>.",
        "photo_tip": "The Mapillary photos were taken since the site was last updated, so may show how far it had "
                     "got: use the date they were taken for <code>check_date</code>.",
        "ask": {"question": "Is work still going on here, or is it finished? What was built?",
                "note": "This is mapped as a construction site. What's there now, and when it was seen: "},
        "statuses": construction.STATUSES,
        "find": construction.find,
        "options": {},
    },
]
