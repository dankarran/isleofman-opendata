import csv
import json
import os
from urllib.parse import quote

from src.helpers import log


"""
Shared by the datasets made from Wikidata (data/wikidata/outputs/)
"""


def item_url(qid):
    return f"https://www.wikidata.org/wiki/{qid}"


def wikipedia_url(lang, title):
    """The address of a Wikipedia page from its title, or an empty string if there isn't one."""
    return f"https://{lang}.wikipedia.org/wiki/{page_path(title)}" if title else ""


def commons_url(title):
    """The address of a Wikimedia Commons page, such as File:... or Category:..."""
    return f"https://commons.wikimedia.org/wiki/{page_path(title)}"


def page_path(title):
    return quote(title.replace(" ", "_"), safe="/:(),!*'")


def qid_sort_key(qid):
    return int(qid[1:]) if qid[1:].isdigit() else 0


def write_csv(path, columns, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_items(path, items):
    """Keep the details fetched for each item, for the reports to use."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fp:
        json.dump(items, fp, ensure_ascii=False, indent=1, sort_keys=True)
        fp.write("\n")


def read_items(path, qids):
    """The details last fetched for items by the Wikidata update (update.py --wikidata), by item ID."""
    items = {}
    if os.path.exists(path):
        with open(path) as fp:
            items = json.load(fp)
    missing = [qid for qid in qids if qid not in items]
    if missing:
        log(f"No details yet for {len(missing)} Wikidata items: run update.py --wikidata to fetch them")
    return items
