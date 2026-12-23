import requests

from src.country_names import country_names
from src.helpers import log, prompt
from src.reports.manx_place_names import update_dataset as manx_place_names
from src.reports.registered_buildings import update_dataset as registered_buildings


"""
Update all the datasets made from Wikidata (data/wikidata/outputs/)

This is the only thing that fetches from Wikidata. The Manx place names and registered buildings reports use the
details it keeps in data/wikidata/sources/.
"""


def wikidata(interactive=True):
    if interactive and prompt("Download updated Wikidata datasets? (y/N) ") != "y":
        return False

    for name, update in (("Manx place names", manx_place_names), ("registered buildings", registered_buildings),
                         ("country names", country_names)):
        try:
            update()
        except (requests.RequestException, RuntimeError) as e:
            # nothing has been written, so carry on with the existing files, and any reports still get built
            log(f"Could not update the {name} ({e}), keeping the existing files")
    return True
