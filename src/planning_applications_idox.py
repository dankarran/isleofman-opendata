import os
import re
import csv
import time
from datetime import date, datetime, timedelta

import pandas as pd
import requests
from bs4 import BeautifulSoup

from src.helpers import log

"""
Planning Applications - weekly lists from the Idox Public Access system

The Planning and Building Control Directorate moved to Idox Public Access
(https://pbc.gov.im/online-applications/) in November 2024. Its weekly list
gives the applications validated in a week (weeks start on a Monday). The list
does not show the local authority, so for the latest weeks the parish is read
from each new application's Further Information tab. (The weekly list's own
parish filter misses some applications.) Older weeks fetched in a back-fill
skip that, to keep the load on the server down, and leave it blank.

Only text fields are kept: the map (geographic) data isn't covered by the
Open Government Licence.

"""

idox_url = "https://pbc.gov.im/online-applications/"
idox_dir = "data/gov.im/planning-applications/sources/weekly-idox/"
idox_columns = ["PA Ref", "Proposal", "Address", "Local Authority", "Received", "Validated", "Status", "Key Val"]
user_agent = "isleofman-opendata (https://github.com/dankarran/isleofman-opendata)"

# re-fetch the latest few weeks, as applications may still be added to them
recheck_weeks = 4


class IdoxSession:

    def __init__(self, pause):
        self.pause = pause
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent})
        self.csrf = None
        self.refresh()

    def get(self, path, **kwargs):
        time.sleep(self.pause)
        r = self.session.get(idox_url + path, timeout=60, **kwargs)
        r.raise_for_status()
        return r

    def post(self, path, data):
        time.sleep(self.pause)
        r = self.session.post(idox_url + path, data=data, timeout=60)
        r.raise_for_status()
        return r

    def refresh(self):
        """Load the weekly list form, for a session cookie and CSRF token"""
        soup = BeautifulSoup(self.get("search.do?action=weeklyList").text, "lxml")
        self.csrf = soup.find("input", {"name": "_csrf"})["value"]

    def weekly_list(self, week):
        """All applications validated in the week starting on the given Monday"""
        data = {
            "_csrf": self.csrf,
            "searchCriteria.parish": "",
            "week": week.strftime("%d %b %Y"),
            "dateType": "DC_Validated",
            "searchType": "Application",
        }
        soup = BeautifulSoup(self.post("weeklyListResults.do?action=firstPage", data).text, "lxml")
        rows = parse_results(soup)
        total = parse_total(soup, len(rows))

        # more than one page: fetch them again 100 at a time
        if total > len(rows):
            rows = []
            page = 1
            while len(rows) < total:
                soup = BeautifulSoup(self.get("pagedSearchResults.do", params={
                    "action": "page",
                    "searchCriteria.page": page,
                    "searchCriteria.resultsPerPage": 100,
                }).text, "lxml")
                page_rows = parse_results(soup)
                if not page_rows:
                    break
                rows.extend(page_rows)
                page = page + 1

            if len(rows) != total:
                raise RuntimeError(f"Expected {total} results for week of {week}, got {len(rows)}")

        return rows

    def parish(self, key_val):
        """The parish from an application's Further Information tab (only this field is kept: the tab also
        names the applicant and agent)"""
        soup = BeautifulSoup(self.get("applicationDetails.do", params={
            "activeTab": "details",
            "keyVal": key_val,
        }).text, "lxml")
        for tr in soup.select("table#applicationDetails tr"):
            th, td = tr.find("th"), tr.find("td")
            if th and td and th.get_text(strip=True) == "Parish":
                value = td.get_text(strip=True)
                return "" if value == "Not Available" else value
        return ""


def parse_total(soup, default):
    showing = soup.find("span", class_="showing")
    if showing:
        match = re.search(r"of\s+(\d+)", showing.get_text(" ", strip=True))
        if match:
            return int(match.group(1))
    return default


def parse_results(soup):
    rows = []
    for li in soup.select("li.searchresult"):
        link = li.find("a", class_="summaryLink")
        address = li.find("p", class_="address")
        meta = li.find("p", class_="metaInfo")
        meta_text = re.sub(r"\s+", " ", meta.get_text(" ", strip=True)) if meta else ""

        def meta_field(label):
            match = re.search(label + r":\s*(.*?)\s*(?:\||$)", meta_text)
            return match.group(1).strip() if match else ""

        key_val = re.search(r"keyVal=([A-Z0-9]+)", link["href"]) if link else None

        rows.append({
            "PA Ref": meta_field("Ref. No"),
            "Proposal": re.sub(r"\s+", " ", link.get_text(" ", strip=True)) if link else "",
            "Address": re.sub(r"\s+", " ", address.get_text(" ", strip=True)) if address else "",
            "Received": meta_field("Received"),
            "Validated": meta_field("Validated"),
            "Status": meta_field("Status"),
            "Key Val": key_val.group(1) if key_val else "",
        })
    return rows


def week_starts(start, end):
    """Mondays from the week containing start to the week containing end"""
    week = start - timedelta(days=start.weekday())
    while week <= end:
        yield week
        week = week + timedelta(days=7)


def week_filepath(week):
    return idox_dir + str(week.year) + "/" + week.isoformat() + "-planning-applications.csv"


def update_idox_weekly_files(source, backfill_pause=3.0, pause=1.5):
    """Fetch any weekly lists not yet saved, and re-fetch the latest few weeks"""
    start = date.fromisoformat(source["start"])
    today = date.today()
    weeks = list(week_starts(start, today))
    recent = set(weeks[-recheck_weeks:])

    to_fetch = [w for w in weeks if w in recent or not os.path.isfile(week_filepath(w))]
    if not to_fetch:
        log("    ", "Idox weekly lists up to date")
        return

    # be gentler on the server for a back-fill
    backfill = len([w for w in to_fetch if w not in recent]) > 0
    idox = IdoxSession(backfill_pause if backfill else pause)
    log("    ", "Fetching", len(to_fetch), "Idox weekly lists", "(back-fill)" if backfill else "")

    for week in to_fetch:
        rows = fetch_week(idox, week, lookup_authority=week in recent)

        filepath = week_filepath(week)
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        pd.DataFrame(rows, columns=idox_columns).to_csv(filepath, index=False, quoting=csv.QUOTE_ALL)
        log("    ", "Saved", len(rows), "applications for week of", week.isoformat())


def fetch_week(idox, week, lookup_authority=True):
    try:
        rows = idox.weekly_list(week)
    except (requests.RequestException, TypeError):
        # session may have expired: start again
        idox.refresh()
        rows = idox.weekly_list(week)

    # local authorities already fetched for this week, so a re-check only looks up new applications
    known = {}
    filepath = week_filepath(week)
    if os.path.isfile(filepath):
        saved = pd.read_csv(filepath, dtype=str, keep_default_na=False)
        known = dict(zip(saved["PA Ref"], saved["Local Authority"]))

    for row in rows:
        row["Local Authority"] = known.get(row["PA Ref"], "")
        if not row["Local Authority"] and lookup_authority:
            row["Local Authority"] = idox.parish(row["Key Val"])
        if not row["Local Authority"] and lookup_authority:
            log("      ", "WARNING: No local authority for", row["PA Ref"])

    return rows


def read_idox_weekly_files(source, existing_refs):
    """Weekly lists in the same shape as the earlier weekly lists from services.gov.im"""
    frames = []
    for week in week_starts(date.fromisoformat(source["start"]), date.today()):
        filepath = week_filepath(week)
        if not os.path.isfile(filepath):
            log("      ", "WARNING: Idox file missing for week of", week.isoformat())
            continue
        frames.append(pd.read_csv(filepath, dtype=str, keep_default_na=False).assign(**{"Pub Date": week.isoformat()}))

    if not frames:
        return pd.DataFrame()

    data = pd.concat(frames, ignore_index=True)
    log("    ", "Read", len(data), "rows from Idox weekly lists")

    # the first Idox weeks overlap the last services.gov.im lists
    overlap = data["PA Ref"].isin(existing_refs)
    if overlap.any():
        log("    ", "Dropping", int(overlap.sum()), "applications already in the earlier weekly lists")
        data = data[~overlap]

    # an application re-listed in a later week keeps its first listing
    data = data.drop_duplicates(subset=["PA Ref"], keep="first")

    return pd.DataFrame({
        "PA Ref": data["PA Ref"],
        "Details": (data["Proposal"] + " " + data["Address"]).str.strip(),
        "Local Authority": data["Local Authority"].str.upper(),
        "Date": data["Validated"].map(format_date),
        "Pub Date": data["Pub Date"],
        "URL": idox_url + "applicationDetails.do?activeTab=summary&keyVal=" + data["Key Val"],
    })


def format_date(value):
    """'Thu 07 Nov 2024' to '7 Nov 2024', as in the earlier weekly lists"""
    try:
        parsed = datetime.strptime(value, "%a %d %b %Y")
    except (TypeError, ValueError):
        return value
    return f"{parsed.day} {parsed.strftime('%b %Y')}"
