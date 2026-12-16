import os
import csv
import json
import osmium
from shapely.geometry import LineString, MultiPolygon, Polygon, mapping, shape
from shapely.ops import linemerge, polygonize, unary_union
from src.helpers import log

"""
OpenStreetMap boundary datasets: boundary relations as polygons

The tag queries (see "overpass" in sources.json) only output nodes and ways, and an administrative boundary is a
relation whose outer and inner rings are made up of many ways. A boundary dataset instead takes every relation with
the given tags and joins its ways into polygons. Sources are listed under "boundaries" in sources.json:

    label           output file name and directory
    title, group    as for the other datasets (for the README list)
    tags            tags the relations must have, e.g. {"boundary": "administrative"} (a value of null: any value)
    bbox            [south, west, north, east]: relations with a point of their polygon outside this are left out
    output_formats  "geojson" and/or "csv"
    csv_columns     tags to include in the CSV

Each feature's properties are the relation's tags plus "@id" ("relation/123"), which is also the feature id.
Geometries are MultiPolygons, sorted by admin_level then name.
"""

data_dir = "data/openstreetmap/"
sources_dir = data_dir + "sources/overpass/"
outputs_dir = data_dir + "outputs/"

PRECISION = 7


def tags_match(tags, wanted):
    return all(tags.get(k) is not None and (v is None or tags.get(k) == v) for k, v in wanted.items())


def in_bbox(geometry, bbox):
    south, west, north, east = bbox
    point = geometry.representative_point()
    return south <= point.y <= north and west <= point.x <= east


def extract_pbf(pbf_filepath, sources):
    """Boundary relations from the .osm.pbf extract, assembled into polygons by osmium: label -> GeoJSON"""
    # only assemble areas for relations with one of the tags asked for (each is checked in full below)
    keys = sorted({k for source in sources for k in source["tags"]})
    processor = osmium.FileProcessor(pbf_filepath).with_areas(osmium.filter.KeyFilter(*keys))
    factory = osmium.geom.GeoJSONFactory()

    found = {source["label"]: [] for source in sources}
    for obj in processor:
        if not obj.is_area() or obj.from_way():
            continue
        tags = {tag.k: tag.v for tag in obj.tags}
        matching = [s for s in sources if tags_match(tags, s["tags"])]
        if not matching:
            continue
        try:
            geometry = shape(json.loads(factory.create_multipolygon(obj)))
        except RuntimeError as error:
            log("    ", "WARN: skipping relation", obj.orig_id(), "-", error)
            continue
        for source in matching:
            if in_bbox(geometry, source["bbox"]):
                found[source["label"]].append(feature(obj.orig_id(), tags, geometry))

    return {label: feature_collection(features) for label, features in found.items()}


def overpass_query(source):
    south, west, north, east = source["bbox"]
    filters = "".join(f'["{k}"]' if v is None else f'["{k}"="{v}"]' for k, v in source["tags"].items())
    return f"[out:json][timeout:120];relation{filters}({south},{west},{north},{east});out geom;"


def from_overpass(source, elements):
    """Boundary relations from Overpass JSON ("out geom"), with their member ways joined into polygons"""
    features = []
    for element in elements:
        if element.get("type") != "relation":
            continue
        geometry = relation_polygons(element)
        if geometry is None:
            log("    ", "WARN: no polygon for relation", element["id"])
            continue
        if in_bbox(geometry, source["bbox"]):
            features.append(feature(element["id"], element.get("tags", {}), geometry))
    return feature_collection(features)


def relation_polygons(element):
    """The outer rings of a relation, less its inner rings, from its member ways"""
    def rings(role):
        lines = [LineString([(c["lon"], c["lat"]) for c in m["geometry"]])
                 for m in element.get("members", [])
                 if m.get("type") == "way" and m.get("role") == role and len(m.get("geometry", [])) > 1]
        return list(polygonize(linemerge(lines))) if lines else []

    outer = unary_union(rings("outer"))
    if outer.is_empty:
        return None
    inner = rings("inner")
    if inner:
        outer = outer.difference(unary_union(inner))
    return outer


def feature(relation_id, tags, geometry):
    if isinstance(geometry, Polygon):
        geometry = MultiPolygon([geometry])
    element_id = f"relation/{relation_id}"
    return {"type": "Feature", "id": element_id, "properties": {**tags, "@id": element_id},
            "geometry": rounded(mapping(geometry))}


def rounded(geometry):
    def rnd(coords):
        if isinstance(coords[0], (int, float)):
            return [round(coords[0], PRECISION), round(coords[1], PRECISION)]
        return [rnd(c) for c in coords]
    return {"type": geometry["type"], "coordinates": rnd(geometry["coordinates"])}


def sort_key(f):
    p = f["properties"]
    level = p.get("admin_level", "")
    return (int(level) if level.isdigit() else 99, p.get("name", ""), f["id"])


def feature_collection(features):
    return {"type": "FeatureCollection", "features": sorted(features, key=sort_key)}


def source_filepath(source):
    return sources_dir + source["label"] + ".geojson"


def save_source(source, data):
    log("    ", "Extracted", source["label"], "-", len(data["features"]), "boundaries")
    with open(source_filepath(source), "w") as fp:
        fp.write(json.dumps(data, indent=2, ensure_ascii=False))


def write_outputs(sources):
    for source in sources:
        filepath = source_filepath(source)
        if not os.path.isfile(filepath):
            log("    ", "WARN:", source["label"], "GeoJSON not found")
            continue
        log("    ", "Writing", source["label"])
        with open(filepath) as fp:
            data = json.load(fp)

        output_dir = outputs_dir + source["label"] + "/"
        os.makedirs(output_dir, exist_ok=True)

        if "geojson" in source["output_formats"]:
            with open(output_dir + source["label"] + ".geojson", "w") as fp:
                fp.write(json.dumps(data, indent=2, ensure_ascii=False))

        if "csv" in source["output_formats"]:
            columns = source.get("csv_columns", [])
            with open(output_dir + source["label"] + ".csv", "w", newline="") as fp:
                writer = csv.writer(fp, quoting=csv.QUOTE_ALL, lineterminator="\n")
                writer.writerow(["osm_id", "osm_type", "osm_url", "lat", "lon"] + columns)
                for f in data["features"]:
                    p = f["properties"]
                    point = shape(f["geometry"]).representative_point()
                    osm_type, osm_id = f["id"].split("/")
                    writer.writerow([osm_id, osm_type, "https://osm.org/" + f["id"],
                                     round(point.y, 6), round(point.x, 6)] + [p.get(c, "") for c in columns])
