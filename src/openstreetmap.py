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
from src.helpers import log, prompt

"""
OpenStreetMap data processing

"""

data_dir = "data/openstreetmap/"
github_url = "https://github.com/dankarran/isleofman-opendata"
github_project = "dankarran/isleofman-opendata"
im_postcode_regex = '^IM[0-9] [0-9][A-Z]{2}$'


def openstreetmap(interactive=True):
    log("# OpenStreetMap")

    with open(data_dir + "sources/sources.json") as fp:
        sources = json.load(fp)

    data = load_data(sources, interactive)
    data = process_data(sources, data)
    write_data(sources, data)


def load_data(sources, interactive=True):
    log(" - Loading data")

    data = {
        "overpass": {}
    }

    if interactive:
        update_text = prompt("Download updated OpenStreetMap data? (y/N) ")
        if update_text == "y":
            update_files(sources)
    else:
        update_files(sources)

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


def update_files(sources):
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


def get_overpass(query, response_format="geojson", verbosity="geom"):
    log("    ", "Querying Overpass API for", query, "in", response_format, "format with verbosity", verbosity)
    api = overpass.API(user_agent="Isle of Man Open Data", timeout=180)

    # overpass 0.8+ converts to GeoJSON with osm2geojson, which nests tags and ids inside
    # properties; fetch raw JSON instead and build GeoJSON in the format used previously
    result = api.get(
        query,
        responseformat="json" if response_format == "geojson" else response_format,
        verbosity=verbosity
    )

    if response_format == "geojson":
        result = overpass_json_to_geojson(result["elements"])

    return result


def overpass_json_to_geojson(elements):
    """
    Convert Overpass JSON elements to a GeoJSON FeatureCollection, matching the output of overpass 0.7
    (feature id is the OSM id, properties are the OSM tags, ways are LineStrings, relations are MultiPolygons,
    coordinates rounded to 6 decimal places)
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
            features.append(geojson.Feature(id=elem["id"], geometry=geometry, properties=elem.get("tags", {})))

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

    combined_sources = sources["overpass"] + additional_sources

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
