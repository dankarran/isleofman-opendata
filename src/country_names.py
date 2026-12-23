import csv
import os
import re
import time

import requests

from src.helpers import log, prompt


"""
Names of the world's countries and territories in Manx, from Wikidata

One line per current ISO 3166-1 code, whether or not Wikidata has a Manx name for it yet, so the gaps show.
Names, codes, coordinates and Wikipedia links are from Wikidata. The boundary relation for each country, and its
names there, are from OpenStreetMap, looked up with the Overpass API.
"""

output_dir = "data/wikidata/outputs/country-names/"
csv_file = f"{output_dir}country-names.csv"

SPARQL_URL = "https://query.wikidata.org/sparql"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
HEADERS = {"User-Agent": "isleofman-opendata/1.0 (https://github.com/dankarran/isleofman-opendata)"}

# Codes on Wikidata that ISO 3166-1 only reserves, for parts of countries that have a code of their own or for
# organisations: Ascension, Clipperton, Sark, Diego Garcia, Ceuta and Melilla, the EU, the eurozone,
# the Canary Islands, Tristan da Cunha and the UN. XK (Kosovo) isn't in ISO 3166-1 either, but is widely used and
# has no other code, so it's kept.
RESERVED_CODES = {"AC", "CP", "CQ", "DG", "EA", "EU", "EZ", "IC", "TA", "UN"}

# Items to use for a code instead of the one Wikidata gives it: NL is on the Kingdom of the Netherlands there, which
# includes Aruba, Curaçao and Sint Maarten, rather than the country
ITEM_OVERRIDES = {"NL": "Q55"}

# Country and sovereign state: preferred where two items have the same code (Cyprus, the country and the island)
COUNTRY_TYPES = "wd:Q6256 wd:Q3624078"

# Fewer than this means the query has gone wrong (there are 249 codes, and XK)
MIN_COUNTRIES = 245

COLUMNS = ["iso_code", "name_en", "name_gv", "wikidata_id", "wikidata_url", "wikipedia_en_url", "wikipedia_gv_url",
           "osm_relation_id", "osm_relation_url", "osm_name", "osm_name_en", "osm_name_gv", "lat", "lon"]

# Labels fall back to "mul", Wikidata's label for all languages, for English only: in Manx it would hide a missing name
QUERY = """
SELECT ?item ?iso ?en ?mul ?gv ?coord ?relation ?country ?enwiki ?gvwiki WHERE {
  {
    ?item p:P297 ?statement .
    ?statement a wikibase:BestRank ; ps:P297 ?iso .
    FILTER NOT EXISTS { ?statement pq:P582 ?codeEnded }
    FILTER NOT EXISTS { ?item wdt:P576 ?dissolved }
  } UNION {
    VALUES (?iso ?item) { %(overrides)s }
  }
  OPTIONAL { ?item rdfs:label ?en FILTER(LANG(?en) = "en") }
  OPTIONAL { ?item rdfs:label ?mul FILTER(LANG(?mul) = "mul") }
  OPTIONAL { ?item rdfs:label ?gv FILTER(LANG(?gv) = "gv") }
  OPTIONAL { ?item wdt:P625 ?coord }
  OPTIONAL { ?item wdt:P402 ?relation }
  OPTIONAL { ?enwiki schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> }
  OPTIONAL { ?gvwiki schema:about ?item ; schema:isPartOf <https://gv.wikipedia.org/> }
  BIND(EXISTS { VALUES ?type { %(types)s } ?item wdt:P31 ?type } AS ?country)
}
"""


def country_names(interactive=True):
    update_text = 'y'
    if interactive:
        update_text = prompt("Download updated country names from Wikidata? (y/N) ")
    if update_text != "y":
        return False

    countries = fetch_countries()
    if len(countries) < MIN_COUNTRIES:
        raise RuntimeError(f"Only {len(countries)} countries from Wikidata, so {csv_file} was not updated")
    relations = fetch_relations({r for c in countries for r in c["relations"]})
    rows = [build_row(c, choose_relation(c, relations)) for c in countries]

    os.makedirs(output_dir, exist_ok=True)
    with open(csv_file, "w", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    named = sum(1 for r in rows if r["name_gv"])
    log(f"Wrote {len(rows)} countries to {csv_file}, {named} with a Manx name")
    return True


def fetch(method, url, attempts=5, **kwargs):
    """JSON from a public query service, trying again if it's busy."""
    for attempt in range(attempts):
        if attempt:
            time.sleep(2 ** attempt * 2)
        try:
            response = requests.request(method, url, headers=HEADERS, timeout=90, **kwargs)
        except (requests.ConnectionError, requests.Timeout) as e:
            log(f"  {url}: {e}")
            continue
        if response.status_code == 200:
            return response.json()
        # 4xx other than rate limiting won't get better by trying again
        if response.status_code < 500 and response.status_code != 429:
            response.raise_for_status()
        log(f"  {url}: status {response.status_code}")
    raise RuntimeError(f"Request failed after {attempts} attempts: {url}")


def fetch_countries():
    """The Wikidata item for each code, in order of code."""
    log("Fetching countries from Wikidata...")
    query = QUERY % {
        "overrides": " ".join(f'("{iso}" wd:{qid})' for iso, qid in ITEM_OVERRIDES.items()),
        "types": COUNTRY_TYPES,
    }
    result = fetch("GET", SPARQL_URL, params={"query": query, "format": "json"})

    # an item has a line for each combination of its values, such as when it has more than one relation
    items = {}
    for binding in result["results"]["bindings"]:
        line = {key: value["value"] for key, value in binding.items()}
        iso, qid = line["iso"], line["item"].rsplit("/", 1)[1]
        if iso in RESERVED_CODES or ITEM_OVERRIDES.get(iso, qid) != qid:
            continue
        item = items.setdefault((iso, qid), {
            "iso": iso, "qid": qid, "en": line.get("en") or line.get("mul", ""), "gv": line.get("gv", ""),
            "enwiki": line.get("enwiki", ""), "gvwiki": line.get("gvwiki", ""),
            "country": line["country"] in ("true", "1"), "relations": set(), "coords": set()})
        if "relation" in line:
            item["relations"].add(int(line["relation"]))
        if "coord" in line:
            item["coords"].add(line["coord"])

    by_code = {}
    for item in items.values():
        by_code.setdefault(item["iso"], []).append(item)
    countries = []
    for iso, candidates in sorted(by_code.items()):
        candidates.sort(key=lambda c: (not c["country"], int(c["qid"][1:])))
        if len(candidates) > 1:
            log(f"  {iso}: using {candidates[0]['qid']}, not {', '.join(c['qid'] for c in candidates[1:])}")
        countries.append(candidates[0])
    return countries


def fetch_relations(ids):
    """OpenStreetMap relations with an ISO 3166-1 code, and those that the Wikidata items link to."""
    log("Fetching country relations from OpenStreetMap...")
    query = f"""[out:json][timeout:60];
(relation["ISO3166-1:alpha2"];relation(id:{",".join(str(i) for i in sorted(ids))}););
out tags;"""
    result = fetch("POST", OVERPASS_URL, data={"data": query})
    # Overpass reports running out of time or memory in a remark, with whatever it had found so far
    if result.get("remark"):
        raise RuntimeError(f"Overpass: {result['remark']}")
    return result["elements"]


def choose_relation(country, relations):
    """The relation for a country, or None: its administrative boundary if it has one, else what there is, such as
    for Antarctica and Palestine.

    Wikidata links some countries to more than one relation, or to one for their land area or an old boundary, and
    some have several boundaries in OpenStreetMap, as France's overseas departments are also regions. The one that
    links back to the Wikidata item is best, then one Wikidata links to, then the highest level (lowest number).
    """
    candidates = [
        r for r in relations
        if r["tags"].get("ISO3166-1:alpha2") == country["iso"] or r["id"] in country["relations"]
    ]

    def level(relation):
        value = relation["tags"].get("admin_level", "")
        return int(value) if value.isdigit() else 99

    return min(candidates, default=None, key=lambda r: (
        r["tags"].get("boundary") != "administrative",
        r["tags"].get("wikidata") != country["qid"], r["id"] not in country["relations"], level(r), r["id"]))


def build_row(country, relation):
    lat = lon = ""
    if country["coords"]:
        # Point(lon lat)
        lon, lat = (round(float(n), 6) for n in re.findall(r"-?\d+(?:\.\d+)?(?:[eE]-?\d+)?", min(country["coords"])))
    tags = relation["tags"] if relation else {}
    return {
        "iso_code": country["iso"],
        "name_en": country["en"],
        "name_gv": country["gv"],
        "wikidata_id": country["qid"],
        "wikidata_url": f"https://www.wikidata.org/wiki/{country['qid']}",
        "wikipedia_en_url": country["enwiki"],
        "wikipedia_gv_url": country["gvwiki"],
        "osm_relation_id": relation["id"] if relation else "",
        "osm_relation_url": f"https://www.openstreetmap.org/relation/{relation['id']}" if relation else "",
        "osm_name": tags.get("name", ""),
        "osm_name_en": tags.get("name:en", ""),
        "osm_name_gv": tags.get("name:gv", ""),
        "lat": lat,
        "lon": lon,
    }


if __name__ == "__main__":
    country_names()
