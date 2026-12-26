import os
import csv
import json
import osmium
from shapely.geometry import LineString, MultiPolygon, Polygon, mapping, shape
from shapely.ops import linemerge, polygonize, unary_union
from src.helpers import log
from src import osm_pbf

"""
OpenStreetMap area datasets: boundary relations and other areas as polygons

The tag queries (see "overpass" in sources.json) only output nodes and ways, with a closed way as a line, and an
administrative boundary is a relation whose outer and inner rings are made up of many ways. An area dataset instead
takes every relation (and, optionally, every closed way) with the given tags as polygons. Sources are listed under
"boundaries" and "areas" in sources.json:

    label           output file name and directory
    title, group    as for the other datasets (for the README list)
    tags            tags the areas must have, e.g. {"boundary": "administrative"} (a value of null: any value; a list:
                    any of those values)
    any_tags        instead of tags, in the same form: areas with at least one of them
    ways            true to include closed ways as well as multipolygon relations (default: relations only)
    skip_contained  true to leave out areas that are entirely within another one in the dataset
    bbox            [south, west, north, east]: areas with a point of their polygon outside this are left out
    output_formats  "geojson" and/or "csv"
    csv_columns     tags to include in the CSV
    sort_columns    tags to sort by, then the id (default: admin_level, then name)

Each feature's properties are the area's tags plus "@id" ("relation/123" or "way/123"), which is also the feature id,
and "@timestamp" (when the relation or way was last edited) and "@version".
Geometries are MultiPolygons.
"""

data_dir = "data/openstreetmap/"
sources_dir = data_dir + "sources/overpass/"
outputs_dir = data_dir + "outputs/"

PRECISION = 7


def tags_match(tags, wanted):
    return all(tags.get(k) is not None and (v is None or tags.get(k) in (v if isinstance(v, list) else [v]))
               for k, v in wanted.items())


def alternatives(source):
    """The sets of tags an area can have to be in the dataset, any one of them being enough"""
    return [{k: v} for k, v in source["any_tags"].items()] if "any_tags" in source else [source["tags"]]


def in_bbox(geometry, bbox):
    south, west, north, east = bbox
    point = geometry.representative_point()
    return south <= point.y <= north and west <= point.x <= east


def extract_pbf(pbf_filepath, sources):
    """Areas from the .osm.pbf extract, assembled into polygons by osmium: label -> GeoJSON"""
    # only assemble areas for relations with one of the tags asked for (each is checked in full below)
    keys = sorted({k for source in sources for wanted in alternatives(source) for k in wanted})
    processor = osmium.FileProcessor(pbf_filepath).with_areas(osmium.filter.KeyFilter(*keys))
    factory = osmium.geom.GeoJSONFactory()

    found = {source["label"]: [] for source in sources}
    for obj in processor:
        if not obj.is_area():
            continue
        element_type = "way" if obj.from_way() else "relation"
        tags = {tag.k: tag.v for tag in obj.tags}
        matching = [s for s in sources if any(tags_match(tags, wanted) for wanted in alternatives(s))
                    and (element_type == "relation" or s.get("ways"))]
        if not matching:
            continue
        try:
            geometry = shape(json.loads(factory.create_multipolygon(obj)))
        except RuntimeError as error:
            log("    ", "WARN: skipping", element_type, obj.orig_id(), "-", error)
            continue
        for source in matching:
            if in_bbox(geometry, source["bbox"]):
                found[source["label"]].append(feature(element_type, obj.orig_id(), tags, geometry,
                                                      osm_pbf.element_meta(obj)))

    return {s["label"]: feature_collection(found[s["label"]], s) for s in sources}


def overpass_query(source):
    south, west, north, east = source["bbox"]
    def tag_filter(k, v):
        if v is None:
            return f'["{k}"]'
        if isinstance(v, list):
            return f'["{k}"~"^({"|".join(v)})$"]'
        return f'["{k}"="{v}"]'
    bbox = f"({south},{west},{north},{east})"
    types = ["way", "relation"] if source.get("ways") else ["relation"]
    statements = [element_type + "".join(tag_filter(k, v) for k, v in wanted.items()) + bbox + ";"
                  for wanted in alternatives(source) for element_type in types]
    statements = f"({''.join(statements)});" if len(statements) > 1 else statements[0]
    return f"[out:json][timeout:180];{statements}out meta geom;"


def from_overpass(source, elements):
    """Areas from Overpass JSON ("out geom"): closed ways, and relations with their member ways joined into polygons"""
    features = []
    for element in elements:
        element_type = element.get("type")
        if element_type == "relation":
            geometry = relation_polygons(element)
        elif element_type == "way" and source.get("ways"):
            geometry = way_polygon(element)
        else:
            continue
        if geometry is None:
            log("    ", "WARN: no polygon for", element_type, element["id"])
            continue
        if in_bbox(geometry, source["bbox"]):
            features.append(feature(element_type, element["id"], element.get("tags", {}), geometry, element))
    return feature_collection(features, source)


def way_polygon(element):
    """A closed way as a polygon, or None if it isn't closed"""
    coords = [(c["lon"], c["lat"]) for c in element.get("geometry", [])]
    if len(coords) < 4 or coords[0] != coords[-1]:
        return None
    polygon = Polygon(coords)
    return polygon if polygon.is_valid else polygon.buffer(0)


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


def feature(element_type, osm_id, tags, geometry, meta=None):
    """meta: anything with the element's "timestamp" and "version" (an Overpass element, or element_meta)"""
    if isinstance(geometry, Polygon):
        geometry = MultiPolygon([geometry])
    element_id = f"{element_type}/{osm_id}"
    meta = {f"@{key}": meta[key] for key in ("timestamp", "version") if meta and key in meta}
    return {"type": "Feature", "id": element_id, "properties": {**tags, "@id": element_id, **meta},
            "geometry": rounded(mapping(geometry))}


def rounded(geometry):
    def rnd(coords):
        if isinstance(coords[0], (int, float)):
            return [round(coords[0], PRECISION), round(coords[1], PRECISION)]
        return [rnd(c) for c in coords]
    return {"type": geometry["type"], "coordinates": rnd(geometry["coordinates"])}


def sort_key(f, source):
    p = f["properties"]
    osm_type, osm_id = f["id"].split("/")
    if "sort_columns" in source:
        return tuple(p.get(c, "") for c in source["sort_columns"]) + (osm_type, int(osm_id))
    level = p.get("admin_level", "")
    return (int(level) if level.isdigit() else 99, p.get("name", ""), f["id"])


def without_contained(features):
    """Features whose areas aren't entirely within another's (of two the same, the first is kept)"""
    shapes = [shape(f["geometry"]) for f in features]
    order = sorted(range(len(features)), key=lambda i: -shapes[i].area)
    kept = []
    for i in order:
        if not any(shapes[k].covers(shapes[i]) for k in kept):
            kept.append(i)
    return [features[i] for i in sorted(kept)]


def feature_collection(features, source):
    if source.get("skip_contained"):
        features = without_contained(features)
    return {"type": "FeatureCollection", "features": sorted(features, key=lambda f: sort_key(f, source))}


def source_filepath(source):
    return sources_dir + source["label"] + ".geojson"


def save_source(source, data):
    log("    ", "Extracted", source["label"], "-", len(data["features"]), "areas")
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
                writer.writerow(["osm_id", "osm_type", "osm_url", "lat", "lon", "osm_timestamp", "osm_version"] + columns)
                for f in data["features"]:
                    p = f["properties"]
                    point = shape(f["geometry"]).representative_point()
                    osm_type, osm_id = f["id"].split("/")
                    writer.writerow([osm_id, osm_type, "https://osm.org/" + f["id"],
                                     round(point.y, 6), round(point.x, 6), p.get("@timestamp", ""),
                                     p.get("@version", "")] + [p.get(c, "") for c in columns])
