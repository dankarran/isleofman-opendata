import os
import pandas as pd
import geopandas
from shapely.geometry import shape
from shapely.geometry.polygon import Polygon
from shapely.geometry.point import Point
from shapely import get_x, get_y
import overpass
import geojson
import csv
import json
import re
import time
from datetime import datetime, timezone
from html import unescape
import requests
from src.helpers import log, prompt
from src import osm_pbf
from src import osm_relations
from src import osm_boundaries

"""
OpenStreetMap data processing

"""

data_dir = "data/openstreetmap/"
github_url = "https://github.com/dankarran/isleofman-opendata"
github_project = "dankarran/isleofman-opendata"
im_postcode_regex = '^IM[0-9] [0-9][A-Z]{2}$'
# Properties added to each feature of the tag query datasets, after its tags: when it was last edited and its version
meta_properties = {"timestamp": "osm_timestamp", "version": "osm_version"}

# where to download OpenStreetMap data from: "geofabrik" (daily .osm.pbf extract, queries run locally) or "overpass"
default_download_source = "geofabrik"
pbf_filepath = data_dir + "sources/geofabrik/isle-of-man-latest.osm.pbf"
# when the source data was taken, for the reports' "last updated" dates
timestamp_filepath = data_dir + "sources/timestamp.json"

# Overpass retry settings for transient server errors (e.g. 502 Bad Gateway)
overpass_retry_statuses = [429, 502, 503, 504]
overpass_retry_delays = [30, 60, 120]  # seconds to pause before each retry


class OverpassHTTPError(Exception):
    """Non-200 response from Overpass, keeping the status code and any message from the server"""

    def __init__(self, status_code, message=None):
        self.status_code = status_code
        self.message = message
        text = "Overpass returned status code " + str(status_code)
        if message:
            text += ": " + message
        super().__init__(text)


class OverpassAPI(overpass.API):
    """overpass.API that keeps the server's error message on non-200 responses (the library discards it)"""

    def _get_from_overpass(self, query):
        r = requests.post(
            self.endpoint,
            data={"data": query},
            timeout=self.timeout,
            proxies=self.proxies,
            headers=self.headers,
        )
        self._status = r.status_code

        if r.status_code != 200:
            raise OverpassHTTPError(r.status_code, overpass_error_message(r.text))

        r.encoding = "utf-8"
        return r


def overpass_error_message(response_text, max_length=300):
    """Extract a readable error message from an Overpass (or proxy) error response body"""
    message = overpass.API._extract_html_error_message(response_text or "")
    if not message:
        # fall back to the response text with any HTML stripped (e.g. nginx "502 Bad Gateway")
        message = re.sub(r"<head.*?</head>", " ", response_text or "", flags=re.IGNORECASE | re.DOTALL)
        message = re.sub(r"<[^>]+>", " ", message)
        message = re.sub(r"\s+", " ", unescape(message)).strip()
    message = message.lstrip(": ")
    if len(message) > max_length:
        message = message[:max_length] + "..."
    return message or None


def openstreetmap(interactive=True, download_source=default_download_source):
    log("# OpenStreetMap")

    with open(data_dir + "sources/sources.json") as fp:
        sources = json.load(fp)

    data = load_data(sources, interactive, download_source)
    data = process_data(sources, data)
    write_data(sources, data)
    osm_relations.write_outputs(sources.get("relations", []))
    osm_boundaries.write_outputs(area_sources(sources))


def area_sources(sources):
    """Datasets built as polygons by osm_boundaries: boundary relations, and other areas"""
    return sources.get("boundaries", []) + sources.get("areas", [])


def load_data(sources, interactive=True, download_source=default_download_source):
    log(" - Loading data")

    data = {
        "overpass": {}
    }

    if interactive:
        update_text = prompt("Download updated OpenStreetMap data? (y/N) ")
        if update_text == "y":
            update_files(sources, download_source)
    else:
        update_files(sources, download_source)

    for source in sources["overpass"]:
        filepath = data_dir + "sources/overpass/" + source["label"] + ".geojson"
        if os.path.isfile(filepath):
            with open(filepath) as fp:
                data["overpass"][source["label"]] = {
                    "geojson": json.load(fp)
                }

        else:
            log("    ", "WARN:", source["label"], "GeoJSON not found")

    return data


def update_files(sources, download_source=default_download_source):
    if download_source == "geofabrik":
        update_files_geofabrik(sources)
    elif download_source == "overpass":
        update_files_overpass(sources)
    else:
        raise ValueError("Unknown OpenStreetMap download source: " + str(download_source))


def update_files_geofabrik(sources):
    """Download the Geofabrik extract and run each source's Overpass query against it locally"""
    try:
        osm_pbf.download_pbf(pbf_filepath)
    except Exception as error:
        log("    ", "ERROR: downloading Geofabrik extract:", error)
        if not os.path.isfile(pbf_filepath):
            return
        log("    ", "Using previously downloaded extract", pbf_filepath)

    log("    ", "Extracting", len(sources["overpass"]), "datasets from", pbf_filepath)
    results = osm_pbf.extract(pbf_filepath, sources["overpass"])

    for source in sources["overpass"]:
        geojson_data = overpass_json_to_geojson(results[source["label"]])
        log("    ", "Extracted", source["label"], "-", len(geojson_data["features"]), "features")
        filepath = data_dir + "sources/overpass/" + source["label"] + ".geojson"
        open(filepath, "w").write(json.dumps(geojson_data, indent=2))

    relation_sources = sources.get("relations", [])
    if relation_sources:
        log("    ", "Extracting", len(relation_sources), "relation datasets from", pbf_filepath)
        results = osm_relations.extract_pbf(pbf_filepath, relation_sources)
        for source in relation_sources:
            if source["label"] in results:
                try:
                    osm_relations.save_source(source, results[source["label"]])
                except Exception as error:
                    log("    ", "ERROR:", source["label"], "-", error)

    boundary_sources = area_sources(sources)
    if boundary_sources:
        log("    ", "Extracting", len(boundary_sources), "area datasets from", pbf_filepath)
        try:
            results = osm_boundaries.extract_pbf(pbf_filepath, boundary_sources)
            for source in boundary_sources:
                osm_boundaries.save_source(source, results[source["label"]])
        except Exception as error:
            log("    ", "ERROR: areas -", error)

    write_timestamp("geofabrik", osm_pbf.pbf_timestamp(pbf_filepath))


def write_timestamp(source, timestamp):
    """Record when the OpenStreetMap data was taken (ISO 8601, UTC)."""
    if not timestamp:
        log("    ", "WARN: no timestamp for the", source, "data")
        return
    with open(timestamp_filepath, "w") as fp:
        json.dump({"source": source, "timestamp": timestamp}, fp, indent=2)
        fp.write("\n")
    log("    ", "Data timestamp", timestamp)


def update_files_overpass(sources):
    # Overpass serves (near) live data, so the time of the queries stands in for its timestamp
    write_timestamp("overpass", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    for source in sources["overpass"]:

        try:
            # TODO: debug why getting response_format from sources list breaks output
            response_format = "geojson"
            if "response_format" in source:
                response_format = source["response_format"]
            log("    ", "Downloading", source["label"], "in", response_format, "format")
            data = get_overpass(source["query"], response_format=response_format)
            open(data_dir + "sources/overpass/" + source["label"] + ".geojson", "w").write(json.dumps(data, indent=2))

        except Exception as error:
            log("    ", "ERROR:", error)

    for source in sources.get("relations", []):
        try:
            log("    ", "Downloading", source["label"], "(relation", str(source["relation_id"]) + ")")
            elements = get_overpass_raw(osm_relations.overpass_query(source))
            osm_relations.save_source(source, elements)

        except Exception as error:
            log("    ", "ERROR:", error)

    for source in area_sources(sources):
        try:
            log("    ", "Downloading", source["label"])
            elements = get_overpass_raw(osm_boundaries.overpass_query(source))
            osm_boundaries.save_source(source, osm_boundaries.from_overpass(source, elements))

        except Exception as error:
            log("    ", "ERROR:", error)


def get_overpass_raw(query):
    """Elements from a complete Overpass QL query (with its own settings and out statements), retrying as get_overpass"""
    log("    ", "Querying Overpass API for", query.replace("\n", " "))
    api = OverpassAPI(user_agent="Isle of Man Open Data", timeout=180)
    attempt = 0
    while True:
        try:
            response = api._get_from_overpass(query)
            return response.json()["elements"]

        except (OverpassHTTPError, requests.exceptions.Timeout, requests.exceptions.ConnectionError) as error:
            retryable = not isinstance(error, OverpassHTTPError) or error.status_code in overpass_retry_statuses
            if not retryable or attempt >= len(overpass_retry_delays):
                raise

            delay = overpass_retry_delays[attempt]
            attempt += 1
            log("    ", "WARN:", error, "- retrying in", delay, "seconds",
                "(attempt", attempt, "of", str(len(overpass_retry_delays)) + ")")
            time.sleep(delay)


def get_overpass(query, response_format="geojson", verbosity="meta geom"):
    log("    ", "Querying Overpass API for", query, "in", response_format, "format with verbosity", verbosity)
    api = OverpassAPI(user_agent="Isle of Man Open Data", timeout=180)

    attempt = 0
    while True:
        try:
            # overpass 0.8+ converts to GeoJSON with osm2geojson, which nests tags and ids inside
            # properties; fetch raw JSON instead and build GeoJSON in the format used previously
            result = api.get(
                query,
                responseformat="json" if response_format == "geojson" else response_format,
                verbosity=verbosity
            )
            break

        except (OverpassHTTPError, requests.exceptions.Timeout, requests.exceptions.ConnectionError) as error:
            retryable = not isinstance(error, OverpassHTTPError) or error.status_code in overpass_retry_statuses
            if not retryable or attempt >= len(overpass_retry_delays):
                raise

            delay = overpass_retry_delays[attempt]
            attempt += 1
            log("    ", "WARN:", error, "- retrying in", delay, "seconds",
                "(attempt", attempt, "of", str(len(overpass_retry_delays)) + ")")
            time.sleep(delay)

    if response_format == "geojson":
        result = overpass_json_to_geojson(result["elements"])

    return result


def overpass_json_to_geojson(elements):
    """
    Convert Overpass JSON elements to a GeoJSON FeatureCollection, matching the output of overpass 0.7
    (feature id is the OSM id, properties are the OSM tags, ways are LineStrings, relations are MultiPolygons,
    coordinates rounded to 6 decimal places), plus osm_timestamp and osm_version where the elements have them
    ("out meta", or the Geofabrik extract)
    """
    ids_already_seen = set()
    features = []

    for elem in elements:
        if elem["id"] in ids_already_seen:
            continue
        ids_already_seen.add(elem["id"])

        elem_type = elem.get("type")
        geometry = None

        if elem_type == "node":
            geometry = geojson.Point((elem.get("lon"), elem.get("lat")))

        elif elem_type == "way":
            geometry = geojson.LineString([(c["lon"], c["lat"]) for c in elem.get("geometry", [])])

        elif elem_type == "relation":
            polygons = []
            for member in elem.get("members", []):
                if member.get("role") == "outer":
                    points = [(c["lon"], c["lat"]) for c in member.get("geometry", [])]
                    if points and points[-1] == points[0]:
                        polygons.append([points])
            for member in elem.get("members", []):
                if member.get("role") == "inner":
                    points = [(c["lon"], c["lat"]) for c in member.get("geometry", [])]
                    if points and points[-1] == points[0]:
                        for poly in polygons:
                            if Polygon(poly[0]).contains(Point(points[0])):
                                poly.append(points)
                                break
            if polygons:
                geometry = geojson.MultiPolygon(polygons)

        if geometry:
            properties = dict(elem.get("tags", {}))
            properties.update({name: elem[key] for key, name in meta_properties.items() if key in elem})
            features.append(geojson.Feature(id=elem["id"], geometry=geometry, properties=properties))

    return geojson.FeatureCollection(features)


def process_data(sources, data):
    log(" - Processing OpenStreetMap data")

    for source in sources["overpass"]:
        if source["label"] in data["overpass"]:
            log("    ", "Processing", source["label"])

            rows = []
            features = data["overpass"][source["label"]]["geojson"]["features"]
            for feature in features:

                row = feature["properties"]
                row["osm_id"] = feature["id"]

                if feature["geometry"]["type"] == "Point":
                    row["lon"] = feature["geometry"]["coordinates"][0]
                    row["lat"] = feature["geometry"]["coordinates"][1]
                    row["osm_type"] = "node"
                elif feature["geometry"]["type"] in ["LineString", "Polygon"]:
                    # TODO: debug why nothing is coming through as a Polygon
                    polygon: Polygon = shape(feature["geometry"])
                    centroid: Point = polygon.centroid
                    row["lon"] = get_x(centroid)
                    row["lat"] = get_y(centroid)
                    row["osm_type"] = "way"
                else:
                    row["lon"] = None
                    row["lat"] = None
                    row["osm_type"] = None

                row["osm_url"] = "https://osm.org/" + row["osm_type"] + "/" + str(row["osm_id"])

                rows.append(row)

            data["overpass"][source["label"]]["df"] = pd.DataFrame(rows)

    return data


def write_data(sources, data):
    log(" - Writing OpenStreetMap data")

    for source in sources["overpass"]:
        if source["label"] in data["overpass"]:
            log("    ", "Writing", source["label"])
            filepath_base = data_dir + "outputs/" + source["label"] + "/"

            if not os.path.isdir(filepath_base):
                os.mkdir(filepath_base)

            if "geojson" in source["output_formats"]:
                filepath = filepath_base + source["label"] + ".geojson"

                geojson = data["overpass"][source["label"]]["geojson"]
                open(filepath, "w").write(json.dumps(geojson, indent=2))

            if "csv" in source["output_formats"]:
                filepath = filepath_base + source["label"] + ".csv"

                df = data["overpass"][source["label"]]["df"]
                df_out = df

                # limit columns in output
                if "csv_columns" in source:
                    csv_columns = ["osm_id", "osm_type", "osm_url", "lat", "lon"]
                    csv_columns.extend(name for name in meta_properties.values() if name in df.columns)
                    csv_columns.extend(source["csv_columns"].copy())

                    for csv_column in source["csv_columns"]:
                        if csv_column not in df.columns:
                            log("      ", "Removing", csv_column, "not in dataset")
                            csv_columns.remove(csv_column)

                    log("      ", "Writing columns", csv_columns)
                    df_out = df[csv_columns]

                # sort data in columns
                if "sort_columns" in source:
                    df_out = df_out.sort_values(by=source["sort_columns"])

                df_out.to_csv(filepath, index=False, quoting=csv.QUOTE_ALL)


def generate_postcode_boundaries(interactive=True):
    run_update = False
    if interactive:
        update_text = prompt("Regenerate postcode boundaries from OpenStreetMap data? (y/N) ")
        if update_text == "y":
            run_update = True
    else:
        run_update = True

    if not run_update:
        return

    gdf = None

    # addr:postcode entries (used in addresses)
    filepath = data_dir + "sources/overpass/postcodes.geojson"
    if os.path.isfile(filepath):
        postcodes_gdf = geopandas.read_file(filepath)

        postcodes_gdf["postcode"] = postcodes_gdf["addr:postcode"]

        # find valid postcodes (exclude IM99)
        valid_postcode_rows = postcodes_gdf["postcode"].str.contains(im_postcode_regex)
        postcodes_gdf = postcodes_gdf[valid_postcode_rows][["postcode", "geometry"]]

        # add to combined dataframe
        gdf = postcodes_gdf

    else:
        log("    ", "No postcodes.geojson found")
        return

    # postal_code entries (used in more general areas)
    filepath = data_dir + "sources/overpass/postal_codes.geojson"
    if os.path.isfile(filepath):
        postcodes_gdf = geopandas.read_file(filepath)

        postcodes_gdf["postcode"] = postcodes_gdf["postal_code"]

        # find valid postcodes (exclude IM99)
        valid_postcode_rows = postcodes_gdf["postcode"].str.contains(im_postcode_regex)
        postcodes_gdf = postcodes_gdf[valid_postcode_rows][["postcode", "geometry"]]

        # add to combined dataframe
        gdf = pd.concat([gdf, postcodes_gdf], ignore_index=True)

    else:
        log("    ", "No postal_codes.geojson found")

    # exclude non-geographic postcodes from corrections directory
    non_geographic = pd.read_csv(data_dir + "sources/corrections/non-geographic-postcodes.csv")
    gdf = gdf[~gdf['postcode'].isin(non_geographic["postcode"])]

    # calculate districts (e.g. IM1), sectors (e.g. IM1 1) and sectors plus alpha (e.g. IM1 1A)
    gdf["area"] = gdf["postcode"]
    gdf["district"] = gdf["postcode"].str.slice(start=0, stop=3)
    gdf["sector"] = gdf["postcode"].str.slice(start=0, stop=5)
    gdf["sector_alpha"] = gdf["postcode"].str.slice(start=0, stop=6)

    # write files
    for dataset in ["district", "sector", "sector_alpha", "area"]:
        plural = dataset + "s"

        convex_hull = gdf.dissolve(dataset).convex_hull
        dataset_filepath = data_dir + "outputs/postcodes/postcode_" + plural + ".geojson"
        convex_hull.to_file(dataset_filepath, driver="GeoJSON")

        log("    ", len(convex_hull), plural, "added")


def write_datasets_json(tag_sources, postcode_boundary_sources, other_sources):
    """
    Write datasets.json, the list of OpenStreetMap datasets on the GitHub Pages Datasets page
    (built by the publish-reports workflow, alongside the other providers' datasets.json files).
    The postcode boundaries share one tile, with a file for each level.
    """
    def dataset(source):
        dataset_dir = source.get("directory", source["label"])
        entry = {"slug": source["label"], "title": source["title"]}
        if source.get("group"):
            entry["group"] = source["group"]
        if source.get("summary"):
            entry["summary"] = source["summary"]
        if source.get("readme"):
            entry["readme"] = source["readme"]
        if source.get("reports"):
            entry["reports"] = source["reports"]
        if source.get("projects"):
            entry["projects"] = source["projects"]
        entry["files"] = [{"path": "outputs/" + dataset_dir + "/" + source["label"] + "." + fmt}
                          for fmt in ["csv", "geojson"] if fmt in source["output_formats"]]
        return entry

    datasets = [dataset(source) for source in tag_sources]
    datasets.append({
        "slug": "postcode-boundaries",
        "title": "Postcode boundaries",
        "group": "Addressing",
        "summary": "Approximate postcode areas, from districts (IM1) down to full postcodes (IM1 1AA), "
                   "each drawn around the mapped features with that postcode.",
        "files": [{"label": label, "path": "outputs/" + source["directory"] + "/" + source["label"] + ".geojson"}
                  for label, source in zip(["Districts", "Sectors", "Sectors plus alpha", "Full postcodes"],
                                           postcode_boundary_sources)],
        "reports": ["postcodes"],
    })
    datasets += [dataset(source) for source in other_sources]
    datasets.sort(key=lambda d: d["title"].lower())

    output = {
        "provider": {
            "key": "osm",
            "name": "OpenStreetMap",
            "url": "https://www.openstreetmap.org/#map=10/54.2283/-4.5792",
            "attribution": "Contains data from OpenStreetMap licensed under the "
                           "<a href=\"https://www.openstreetmap.org/copyright\">Open Database License</a>.",
        },
        "order": 2,
        "readme": "README.md",
        "datasets": datasets,
    }

    with open(data_dir + "datasets.json", "w") as fp:
        json.dump(output, fp, indent=2, ensure_ascii=False)
        fp.write("\n")

    log("    ", len(datasets), "datasets written to", data_dir + "datasets.json")


def print_datasets_markdown(interactive=True):
    run_update = False
    if interactive:
        update_text = prompt("Regenerate markdown links to OpenStreetMap datasets? (y/N) ")
        if update_text == "y":
            run_update = True
    else:
        run_update = True

    if not run_update:
        return

    with open(data_dir + "sources/sources.json") as fp:
        sources = json.load(fp)

    github_outputs_dir = "/blob/main/" + data_dir + "outputs/"

    additional_sources = [
        {
            "label": "postcode_districts",
            "directory": "postcodes",
            "title": "Postcode districts (e.g. IM1)",
            "group": "Addressing",
            "output_formats": ["geojson"],
        },
        {
            "label": "postcode_sectors",
            "directory": "postcodes",
            "title": "Postcode sectors (e.g. IM1 1)",
            "group": "Addressing",
            "output_formats": ["geojson"],
        },
        {
            "label": "postcode_sector_alphas",
            "directory": "postcodes",
            "title": "Postcode sectors plus alpha (e.g. IM1 1A)",
            "group": "Addressing",
            "output_formats": ["geojson"],
        },
        {
            "label": "postcode_areas",
            "directory": "postcodes",
            "title": "Postcode areas (e.g. IM1 1AA)",
            "group": "Addressing",
            "output_formats": ["geojson"],
        }
    ]

    combined_sources = (sources["overpass"] + additional_sources + sources.get("relations", [])
                        + area_sources(sources) + sources.get("notes", []))

    write_datasets_json(sources["overpass"], additional_sources,
                        sources.get("relations", []) + area_sources(sources) + sources.get("notes", []))

    groups = {}

    for source in combined_sources:
        group = "default"
        if "group" in source:
            group = source["group"]

        dataset_dir = source["label"]
        if "directory" in source:
            dataset_dir = source["directory"]

        item = source["title"]
        item = item + " :spiral_notepad:"
        if "csv" in source["output_formats"]:
            item = item + " [CSV](" + github_url + github_outputs_dir + dataset_dir + "/" + source["label"] + ".csv)"
        if "geojson" in source["output_formats"]:
            item = item + " [GeoJSON](" + github_url + github_outputs_dir + dataset_dir + "/" + source["label"] + ".geojson)"
            item = item + " :link:"
            item = item + " [view on geojson.io](https://geojson.io/#id=github:" + github_project + github_outputs_dir + dataset_dir + "/" + source["label"] + ".geojson)"

        if group not in groups:
            groups[group] = {"items": []}

        groups[group]["items"].append(item)

    # print output
    print("\n\n")

    for group in groups:
        prefix = "  * "

        # for non-default groups, print heading and indent items further
        if group != "default":
            print(prefix + group)
            prefix = "    * "

        for item in groups[group]["items"]:
            print(prefix + item)

    print("\n\n")
