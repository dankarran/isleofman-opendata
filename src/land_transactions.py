import os
import pandas as pd
import csv
import json
import re
import urllib.parse

import bs4
import requests

from src.helpers import add_md5_hash_column, get_url, log, prompt


"""
Land Transactions data processing

"""

data_dir = 'data/gov.im/land-transactions/'
source_file_path = data_dir + 'sources/land-transactions.csv'
sources_file = data_dir + 'sources/sources.json'

invalid_streets_regex = '^$|[0-9]|[(]|Abutting|Adjacent |Adjoining |At |Allotment ' \
                            + '|^Land |^Lands |^Lane |^Off |Of Land |Opposite ' \
                            + '|^Parcel |Part Of |Pathway |Patio Area |Plot |Private |Rear Of '
invalid_localities_regex = '[0-9]|&| And |Abutting|Adjacent To|Adjoining| Road| Drive| Street|^$'
invalid_towns_regex = ' Road|[0-9]|Isle [oO]f Man|Part Of| And |^Nr '
# House numbers at the start of a street name: one (24, 35A), or a range or list (4 - 8, 11/12, 5 And 5A,
# 15, 17 And 19), followed by the rest of the street name
house_number_regex = r'^(\d+[A-Za-z]?(?:(?:\s*(?:[-/&,]|\bAnd\b)\s*|\s+)\d+[A-Za-z]?)*)\s+(\S.*)$'
# What can follow a number that isn't a house number, or isn't only one street: quantities (5 Acres, 2 Garages Off
# Westbourne Drive), and more than one thing (21 Stanley Road And Garage Premises)
not_numbered_street_regex = r'^(?:Acre|Field|Garage)s?\b|\bAnd\b|[&,]'
im_postcode_regex = '^IM[0-9]9? [0-9][A-Z]{2}$'

issues = []
issue_rows = []


def land_transactions(interactive=True, skip_download=False):
    log("# Land Transactions - Isle of Man Government")

    with open(sources_file) as fp:
        sources = json.load(fp)

    new_url = None

    if should_download(interactive=interactive, skip_download=skip_download):
        try:
            latest_url = find_latest_url(sources["website"])

            if latest_url == sources["url"] and os.path.isfile(source_file_path):
                log(" - No new Land Transactions file since", latest_url)
                log("    ", "Skipping (use --land-transactions-skip-download to reprocess the local file)")
                return

            download_data(latest_url)
        except (requests.RequestException, ValueError) as e:
            log(" - WARNING: Land Transactions not updated:", e)
            return

        new_url = latest_url

    data = load_data()
    data = process_data(data)
    write_data(data)

    write_issues()

    # Only record the new URL once everything has worked, so that a failed run is retried next time
    if new_url and new_url != sources["url"]:
        sources["url"] = new_url
        with open(sources_file, "w") as fp:
            json.dump(sources, fp, indent=2)
        log(" - Updated URL in sources.json to", new_url)


def should_download(interactive=True, skip_download=False):
    if not interactive:
        return not skip_download

    if not os.path.isfile(source_file_path):
        return True

    return prompt("Check for and download updated land transactions file? (y/N) ") == "y"


def find_latest_url(page_url):
    """The URL of the land transactions CSV linked from its gov.im page. The file name changes with each release."""
    log(" - Checking for the latest Land Transactions file")

    r = get_url(page_url)
    r.raise_for_status()

    urls = []
    for link in bs4.BeautifulSoup(r.text, "html.parser").find_all("a", href=True):
        url = urllib.parse.urljoin(page_url, link["href"].strip())
        file_name = urllib.parse.urlparse(url).path.rsplit("/", 1)[-1].lower()
        if file_name.endswith(".csv") and "land" in file_name and "transaction" in file_name and url not in urls:
            urls.append(url)

    if len(urls) != 1:
        raise ValueError(f"expected one land transactions CSV link on {page_url}, found {len(urls)} {urls}")

    return urls[0]


def download_data(url):
    log(" - Downloading", url)

    r = get_url(url)
    r.raise_for_status()

    # gov.im can return an error page with a 200 status, so check before replacing the local copy
    header = r.content.split(b"\n", 1)[0]
    if b"Street_Name" not in header or b"Postcode" not in header:
        raise ValueError(f"{url} doesn't look like the land transactions CSV")

    with open(source_file_path, "wb") as fp:
        fp.write(r.content)

    log("    ", "Land Transactions retrieved and saved to source directory")


def load_data():
    log(" - Loading Land Transactions")

    data = pd.read_csv(source_file_path)

    log("    ", len(data), "rows loaded")

    return data


def process_data(data):
    log(" - Processing Land Transactions")

    data = add_hash(data)
    data = apply_corrections(data)

    data = process_addresses(data)

    return data


def write_data(data):
    log(" - Writing Land Transactions")

    data.to_csv(data_dir + 'outputs/land-transactions.csv', index=False, quoting=csv.QUOTE_ALL)

    log("    ", len(data), "rows written")


def write_issues():
    log(" - Writing issues")

    issues_df = pd.DataFrame(issues)
    issues_df = issues_df.rename(columns={0: "Hash", 1: "Description"})
    issues_df.to_csv(data_dir + 'outputs/issues.csv', index=False, quoting=csv.QUOTE_ALL)

    log("    ", len(issues_df), "issues written")

    issue_rows_df = pd.DataFrame(issue_rows)
    issue_rows_df = issue_rows_df.rename(columns={0: "Hash", 1: "Description"})
    issue_rows_df.to_csv(data_dir + 'outputs/issue-rows.csv', index=False, quoting=csv.QUOTE_ALL)

    log("    ", len(issue_rows_df), "issue rows written")


def add_hash(data):
    log(" - Adding hash column")

    data = add_md5_hash_column(data, 'Hash')

    # Move Hash column to start
    data = data[['Hash'] + [col for col in data.columns if col != 'Hash']]

    return data


def apply_corrections(data):
    log(" - Applying data corrections")
    log("    ", len(data), "rows passed in")

    corrections_dir = data_dir + 'sources/corrections/'

    # Column renaming
    data = data.rename(columns={"Parish_": "Parish"})

    # Replace nan entries with empty string
    # see https://stackoverflow.com/questions/14162723/replacing-pandas-or-numpy-nan-with-a-none-to-use-with-mysqldb
    data = data.where(pd.notnull(data), "")

    # Town corrections - e.g. misspellings
    town_corrections_csv = corrections_dir + 'towns.csv'
    town_corrections = pd.read_csv(town_corrections_csv)
    data["Town"] = data["Town"].replace(town_corrections["From"].to_list(), town_corrections["To"].to_list())

    # Whole row corrections
    row_corrections_csv = corrections_dir + 'rows.csv'
    row_corrections = pd.read_csv(row_corrections_csv)
    row_corrections = row_corrections.where(pd.notnull(row_corrections), "")
    for index, row in row_corrections.iterrows():
        data.loc[data["Hash"] == row["Hash"], [
            "SubUnit_Name",
            "House_Number",
            "House_Name",
            "Street_Name",
            "Locality",
            "Town",
            "Postcode",
            "Parish",
            "Market_Value",
            "Consideration",
            "Acquisition_Date",
            "CompletionDate"
        ]] = [
            row["SubUnit_Name"],
            row["House_Number"],
            row["House_Name"],
            row["Street_Name"],
            row["Locality"],
            row["Town"],
            row["Postcode"],
            row["Parish"],
            row["Market_Value"],
            row["Consideration"],
            row["Acquisition_Date"],
            row["CompletionDate"]
        ]

    log("    ", len(data), "rows passed back")

    return data


def process_addresses(data):
    # most house numbers have a leading space in the source, and some house names have spaces around them
    for column in ("House_Number", "House_Name"):
        data[column] = data[column].astype(str).str.strip()

    data = extract_house_numbers(data)
    data = process_parishes(data)
    data = process_towns(data)
    data = process_localities(data)
    data = process_streets(data)
    data = process_postcodes(data)

    # full addresses
    # TODO: probably want a cleansed dataset too
    address_fields = ["SubUnit_Name", "House_Number", "House_Name", "Street_Name",
                      "Locality", "Town", "Postcode", "Parish"]
    address_sort = ["Street_Name", "Town", "House_Number", "House_Name", "SubUnit_Name"]
    addresses = data[address_fields].sort_values(by=address_sort)
    addresses = addresses.drop_duplicates()
    addresses.to_csv(data_dir + 'outputs/addressing/addresses.csv', index=False, quoting=csv.QUOTE_ALL)

    log("    ", len(addresses), "addresses added")

    return data


def extract_house_numbers(data):
    """Move house numbers from the start of the street name (24 Sprucewood View) to the house number, where that's
    empty and what's left is a single valid street name. Any others are left as they are, to be noted as issues."""
    log(" - House numbers")

    streets = data["Street_Name"].astype(str).str.strip()
    parts = streets.str.extract(house_number_regex, flags=re.IGNORECASE)

    rows = parts[1].notna() & (data["House_Number"] == "") \
        & ~parts[1].str.contains(invalid_streets_regex, na=False) \
        & ~parts[1].str.contains(not_numbered_street_regex, flags=re.IGNORECASE, na=False)

    data.loc[rows, "House_Number"] = parts.loc[rows, 0]
    data.loc[rows, "Street_Name"] = parts.loc[rows, 1]

    log("    ", rows.sum(), "house numbers moved from street names")

    return data


def process_parishes(data):
    # Parishes
    log(" - Parishes")

    data["Parish"] = data["Parish"].astype(str)
    data["Parish"] = data["Parish"].str.strip()

    parishes = data[["Parish"]].sort_values(by=["Parish"])
    parishes = parishes.drop_duplicates()
    parishes = parishes.rename(columns={"Parish": "Name"})
    parishes.to_csv(data_dir + 'outputs/addressing/parishes.csv', index=False, quoting=csv.QUOTE_ALL)

    log("    ", len(parishes), "parishes added")

    return data


def process_towns(data):
    # Towns
    log(" - Towns")

    data["Town"] = data["Town"].astype(str)
    data["Town"] = data["Town"].str.strip()

    # exclude known non-towns not fixed in corrections file
    invalid_towns_rows = data["Town"].str.contains(invalid_towns_regex)

    towns = data[~invalid_towns_rows]
    towns = towns[["Town"]].sort_values(by=["Town"])
    towns = towns.drop_duplicates()
    towns = towns.rename(columns={"Town": "Name"})
    towns.to_csv(data_dir + 'outputs/addressing/towns.csv', index=False, quoting=csv.QUOTE_ALL)

    log("    ", len(towns), "towns added")

    # handle issues
    for index, row in data[invalid_towns_rows].iterrows():
        issue = row["Town"] + " is an invalid town name"
        issues.append([row["Hash"], issue])
        row["Issue"] = issue
        issue_rows.append(row)

    log("    ", len(data[invalid_towns_rows]), "issues added")

    return data


def process_localities(data):
    # Localities
    log(" - Localities")

    data["Locality"] = data["Locality"].astype(str)
    data["Locality"] = data["Locality"].str.strip()

    # exclude known non-localities
    invalid_localities_rows = data["Locality"].str.contains(invalid_localities_regex)

    localities = data[~invalid_localities_rows]
    localities = localities[["Locality"]].sort_values(by=["Locality"])
    localities = localities.dropna()
    localities = localities.drop_duplicates()
    localities = localities.rename(columns={"Locality": "Name"})
    localities.to_csv(data_dir + 'outputs/addressing/localities.csv', index=False, quoting=csv.QUOTE_ALL)

    log("    ", len(localities), "localities added")

    # handle issues
    issue_count = 0
    data[invalid_localities_rows].dropna()
    for index, row in data[invalid_localities_rows].iterrows():
        if row["Locality"] != "":
            issue = row["Locality"] + " is an invalid locality name"
            issues.append([row["Hash"], issue])
            row["Issue"] = issue
            issue_rows.append(row)
            issue_count = issue_count + 1

    log("    ", issue_count, "issues added")

    return data


def process_streets(data):
    # Streets
    log(" - Streets")

    data["Street_Name"] = data["Street_Name"].astype(str)
    data["Street_Name"] = data["Street_Name"].str.strip()

    # exclude known non-streets
    invalid_streets_rows = data["Street_Name"].str.contains(invalid_streets_regex)

    streets = data[~invalid_streets_rows]
    streets = streets[["Street_Name", "Town"]].sort_values(by=["Street_Name", "Town"])
    streets = streets.drop_duplicates()
    streets = streets.rename(columns={"Street_Name": "Name"})
    streets.to_csv(data_dir + 'outputs/addressing/streets.csv', index=False, quoting=csv.QUOTE_ALL)

    log("    ", len(streets), "streets added")

    # handle issues
    issue_count = 0
    for index, row in data[invalid_streets_rows].iterrows():
        issue = row["Street_Name"] + " is an invalid street name"
        issues.append([row["Hash"], issue])
        row["Issue"] = issue
        issue_rows.append(row)
        issue_count = issue_count + 1

    log("    ", issue_count, "issues added")

    return data


def process_postcodes(data):
    # Postcodes
    log(" - Postcodes")

    data["Postcode"] = data["Postcode"].astype(str)
    data["Postcode"] = data["Postcode"].str.strip()

    # find valid postcodes
    valid_postcode_rows = data["Postcode"].str.contains(im_postcode_regex)

    postcodes = data[valid_postcode_rows]
    postcodes = postcodes[["Postcode"]].sort_values(by=["Postcode"])
    postcodes = postcodes.drop_duplicates()

    log("    ", len(postcodes), "postcodes added")

    postcodes_df = pd.DataFrame(postcodes)
    postcodes_df.to_csv(data_dir + 'outputs/addressing/postcodes.csv', index=False, quoting=csv.QUOTE_ALL)

    # handle issues
    issue_count = 0
    invalid_postcode_rows = data[~valid_postcode_rows]
    invalid_postcode_rows.dropna()
    for index, row in invalid_postcode_rows.iterrows():
        if row["Postcode"] != "":
            issue = row["Postcode"] + " is an invalid postcode"
            issues.append([row["Hash"], issue])
            row["Issue"] = issue
            issue_rows.append(row)
            issue_count = issue_count + 1

    log("    ", issue_count, "issues added")

    return data
