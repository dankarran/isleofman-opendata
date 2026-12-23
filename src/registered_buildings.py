import csv
import json
import os
import re
import urllib.parse
from datetime import datetime

import bs4
import requests

from src.helpers import get_url, log, prompt

"""
Registered buildings: the Isle of Man Government's Protected Buildings Register

Downloads the register's web page, which has a table of buildings for each district, and the page listing buildings
that have been de-registered, and writes them as one CSV with only what those pages say. Each run replaces the last,
and logs what has changed since.

The other files in the dataset's outputs directory (index.csv, ai-extracted.csv and the rb-* directories) were made
separately, by the scripts in scripts/registered_buildings, and aren't touched here.
"""

data_dir = "data/gov.im/registered-buildings/"
sources_file = data_dir + "sources/sources.json"
output_file = data_dir + "outputs/register.csv"

CSV_COLUMNS = ["RB_Number", "Property", "District", "Status", "Date_Registered", "Document_URL"]
# the pages' column headings, lower case
REGISTER_HEADINGS = ["rb no.", "property", "date registered"]
DEREGISTERED_HEADINGS = ["rb no.", "property", "parish"]


def registered_buildings(interactive=True):
    log("# Registered Buildings - Isle of Man Government")

    if interactive and prompt("Download the Protected Buildings Register? (y/N) ") != "y":
        return

    with open(sources_file) as fp:
        sources = json.load(fp)

    try:
        registered = parse_register(download(sources["register"]), sources["register"])
        deregistered = parse_deregistered(download(sources["deregistered"]), sources["deregistered"],
                                          {b["District"] for b in registered})
        buildings = combine(registered + deregistered)
    except (requests.RequestException, ValueError) as e:
        log(" - WARNING: Registered Buildings not updated:", e)
        return

    log_changes(read_previous(), buildings)
    write_data(buildings)


def download(url):
    log(" - Downloading", url)
    r = get_url(url)
    r.raise_for_status()
    return r.text


"""
Parsing

These raise a ValueError for anything unexpected in a page, so that a change to its layout (or an error page) doesn't
quietly lose buildings from the CSV.
"""


def parse_register(page, page_url):
    """The buildings in the register, which has a section with a table for each district."""
    buildings = []

    for section in bs4.BeautifulSoup(page, "html.parser").select(".accordion-item"):
        heading = section.select_one(".accordion-header .heading-text")
        district = clean(heading.get_text()) if heading else ""
        rows = parse_rows(section, REGISTER_HEADINGS, page_url)
        if not district or not rows:
            raise ValueError(f"no district name or buildings in a section of {page_url} ({district or 'unnamed'})")

        for number, name, registered, url in rows:
            buildings.append(building(number, name, district, "Registered", format_date(registered), url))

    if not buildings:
        raise ValueError(f"no buildings found on {page_url}")

    return buildings


def parse_deregistered(page, page_url, districts):
    """
    The buildings that have been de-registered, in a single table without dates. Its parishes are the register's
    districts in capitals, so are given the register's spelling.
    """
    spellings = {d.upper(): d for d in districts}
    rows = parse_rows(bs4.BeautifulSoup(page, "html.parser"), DEREGISTERED_HEADINGS, page_url)
    if not rows:
        raise ValueError(f"no buildings found on {page_url}")

    return [building(number, name, spellings.get(parish.upper(), parish), "De-registered", "", url)
            for number, name, parish, url in rows]


def parse_rows(element, headings, page_url):
    """The number, name, third column and document URL of each building in the tables in part of a page."""
    rows = []

    for table in element.find_all("table"):
        has_headings = False
        for row in table.find_all("tr"):
            cells = row.find_all(["td", "th"])
            values = [clean(cell.get_text()) for cell in cells]
            if not any(values):
                continue
            if [v.lower() for v in values] == headings:
                has_headings = True
                continue
            if not has_headings or len(values) != 3 or not re.match(r"\d", values[0]) or not values[1]:
                raise ValueError(f"unexpected row on {page_url}: {values}")

            links = [urllib.parse.urljoin(page_url, a["href"].strip()) for a in cells[1].find_all("a", href=True)]
            rows.append((*values, " ".join(dict.fromkeys(links))))

    return rows


def building(number, name, district, status, registered, url):
    return dict(zip(CSV_COLUMNS, [number, name, district, status, registered, url]))


def combine(buildings):
    """Buildings in RB number order, checking that each is only listed once."""
    numbers = [b["RB_Number"] for b in buildings]
    repeated = sorted({n for n in numbers if numbers.count(n) > 1}, key=number_key)
    if repeated:
        raise ValueError(f"listed more than once: RB {', '.join(repeated)}")

    return sorted(buildings, key=lambda b: number_key(b["RB_Number"]))


def clean(text):
    """Text with non-breaking spaces and runs of whitespace as single spaces."""
    return " ".join(text.split())


def format_date(text):
    """A date as DD/MM/YYYY. Most in the register already are, but a few are like 3/03/2017 or 11/11/15."""
    for date_format in ["%d/%m/%Y", "%d/%m/%y"]:
        try:
            return datetime.strptime(text, date_format).strftime("%d/%m/%Y")
        except ValueError:
            pass
    log(f"     WARNING: date not recognised, so left as it is: '{text}'")
    return text


def number_key(number):
    """Sorts RB numbers such as 241/REGBLD2 by the numbers in them."""
    return [int(n) for n in re.findall(r"\d+", number)]


def read_previous():
    if not os.path.exists(output_file):
        return []
    with open(output_file, newline="") as fp:
        return list(csv.DictReader(fp))


def log_changes(previous, buildings):
    if not previous:
        return

    before = {b["RB_Number"]: b for b in previous}
    after = {b["RB_Number"]: b for b in buildings}

    for number, b in after.items():
        if number not in before:
            log(f"     Added: RB {number}, {b['Property']} ({b['District']})")
        else:
            for column in CSV_COLUMNS:
                if before[number].get(column) != b[column]:
                    log(f"     Changed: RB {number} {column}, from '{before[number].get(column)}' to '{b[column]}'")
    for number, b in before.items():
        if number not in after:
            log(f"     No longer listed: RB {number}, {b['Property']} ({b['District']})")

    if before == after:
        log("     No changes since the last update")


def write_data(buildings):
    with open(output_file, "w", newline="") as fp:
        writer = csv.DictWriter(fp, CSV_COLUMNS, quoting=csv.QUOTE_ALL, lineterminator="\n")
        writer.writeheader()
        writer.writerows(buildings)

    deregistered = sum(b["Status"] == "De-registered" for b in buildings)
    log(f"     {len(buildings) - deregistered} registered and {deregistered} de-registered buildings "
        f"written to {output_file}")
