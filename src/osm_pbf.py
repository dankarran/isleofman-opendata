import os
import re
import requests
import osmium
from src.helpers import log

"""
Extract OpenStreetMap data from a Geofabrik .osm.pbf extract, as an alternative to querying the Overpass API

The Overpass QL queries in sources.json are parsed into simple tag filters and run against the extract in a single
pass, producing elements in the same shape as Overpass JSON output ("out geom"), so they can be converted to GeoJSON
in exactly the same way.

Supported query syntax: one or more statements separated by ";", each of the form
    <type>[filter][filter]...(south,west,north,east)
where <type> is node, way or nw, and each filter is one of
    ['key']  ['key'='value']  ['key'!='value']  ['key'~'regex']  ['key'!~'regex']  [!'key']
Statements can be combined with a union: (statement;statement;);
As in Overpass, only the last top-level statement's results are output.

Elements carry their "timestamp" (when last edited, ISO 8601 UTC) and "version", as with Overpass "out meta".
"""

pbf_url = "https://download.geofabrik.de/europe/isle-of-man/isle-of-man-latest.osm.pbf"

statement_regex = re.compile(r"^(node|way|nw)((?:\[[^\]]*\])+)(?:\(([-0-9.,\s]+)\))?$")
filter_regex = re.compile(r"\[\s*(!?)\s*(['\"])(.*?)\2\s*(?:(!?[=~])\s*(['\"])(.*?)\5)?\s*\]")

element_types = {
    "node": ("node",),
    "way": ("way",),
    "nw": ("node", "way"),
}


def download_pbf(filepath, url=pbf_url):
    log("    ", "Downloading", url)

    directory = os.path.dirname(filepath)
    if directory and not os.path.isdir(directory):
        os.makedirs(directory)

    tmp_filepath = filepath + ".download"
    with requests.get(url, stream=True, timeout=120, headers={"User-Agent": "Isle of Man Open Data"}) as r:
        r.raise_for_status()
        with open(tmp_filepath, "wb") as fp:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                fp.write(chunk)
    os.replace(tmp_filepath, filepath)

    log("    ", "Downloaded", os.path.getsize(filepath), "bytes, last modified", r.headers.get("Last-Modified"))


def pbf_timestamp(filepath):
    """When the extract was taken (ISO 8601, UTC), from its header, or None."""
    reader = osmium.io.Reader(filepath, osmium.osm.osm_entity_bits.NOTHING)
    try:
        header = reader.header()
        return header.get("osmosis_replication_timestamp") or header.get("timestamp") or None
    finally:
        reader.close()


def split_statements(query):
    """Split an Overpass query on top-level ';', ignoring any inside quotes or parentheses"""
    statements = []
    current = ""
    quote = None
    depth = 0
    for char in query:
        if quote:
            if char == quote:
                quote = None
        elif char in ("'", '"'):
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == ";" and depth == 0:
            if current.strip():
                statements.append(current.strip())
            current = ""
            continue
        current += char
    if current.strip():
        statements.append(current.strip())
    return statements


def parse_query(query):
    """
    Parse an Overpass QL query into the list of statements whose results are output: {types, filters, bbox}

    As in Overpass, each top-level statement replaces the default set, so only the last one is output; wrap
    statements in a union, e.g. (node['a'];way['b'];);, to output all of them.
    """
    statements = split_statements(query)
    if not statements:
        raise ValueError("Empty Overpass query")

    last = statements[-1]
    if last.startswith("(") and last.endswith(")"):
        return [parse_statement(text) for text in split_statements(last[1:-1])]

    for text in statements:
        parse_statement(text)  # validate earlier statements too, so unsupported syntax isn't silently ignored

    return [parse_statement(last)]


def parse_statement(text):
    match = statement_regex.match(text.replace(" ", ""))
    if not match:
        raise ValueError("Unsupported Overpass query statement: " + text)

    types, filters_text, bbox_text = match.groups()

    filters = []
    position = 0
    for filter_match in filter_regex.finditer(filters_text):
        if filter_match.start() != position:
            raise ValueError("Unsupported Overpass filter in: " + text)
        position = filter_match.end()

        negate_key, _, key, operator, _, value = filter_match.groups()
        if negate_key:
            if operator:
                raise ValueError("Unsupported Overpass filter in: " + text)
            filters.append((key, "absent", None))
        elif not operator:
            filters.append((key, "present", None))
        elif operator in ("~", "!~"):
            filters.append((key, operator, re.compile(value)))
        else:
            filters.append((key, operator, value))

    if position != len(filters_text):
        raise ValueError("Unsupported Overpass filter in: " + text)

    bbox = None
    if bbox_text:
        bbox = tuple(float(x) for x in bbox_text.split(","))
        if len(bbox) != 4:
            raise ValueError("Unsupported Overpass bounding box in: " + text)

    return {"types": element_types[types], "filters": filters, "bbox": bbox}


def tags_match(tags, filters):
    for key, operator, value in filters:
        tag_value = tags.get(key)
        if operator == "present":
            if tag_value is None:
                return False
        elif operator == "absent":
            if tag_value is not None:
                return False
        elif operator == "=":
            if tag_value != value:
                return False
        elif operator == "!=":
            if tag_value == value:
                return False
        elif operator == "~":
            if tag_value is None or not value.search(tag_value):
                return False
        elif operator == "!~":
            if tag_value is not None and value.search(tag_value):
                return False
    return True


def element_meta(obj):
    """When an element was last edited and its version, as in Overpass JSON with "out meta" (empty if the extract
    leaves them out)"""
    meta = {}
    if obj.timestamp and obj.timestamp.year > 1970:
        meta["timestamp"] = obj.timestamp.strftime("%Y-%m-%dT%H:%M:%SZ")
    if obj.version:
        meta["version"] = obj.version
    return meta


def in_bbox(lat, lon, bbox):
    south, west, north, east = bbox
    return south <= lat <= north and west <= lon <= east


def extract(pbf_filepath, sources):
    """
    Run each source's Overpass query against the .osm.pbf extract in a single pass

    Returns a dict of label -> list of Overpass-style JSON elements (nodes, then ways, each sorted by id)
    """
    queries = {source["label"]: parse_query(source["query"]) for source in sources}
    results = {label: {"node": {}, "way": {}} for label in queries}

    processor = osmium.FileProcessor(pbf_filepath, osmium.osm.NODE | osmium.osm.WAY).with_locations()

    for obj in processor:
        if not obj.tags:
            continue

        element_type = "node" if obj.is_node() else "way"
        tags = None
        geometry = None  # computed on first match; [] if the object has no usable location

        for label, statements in queries.items():
            for statement in statements:
                if element_type not in statement["types"]:
                    continue

                if tags is None:
                    tags = {tag.k: tag.v for tag in obj.tags}
                if not tags_match(tags, statement["filters"]):
                    continue

                if geometry is None:
                    geometry = element_geometry(obj, element_type)
                if not geometry:
                    break

                bbox = statement["bbox"]
                if bbox and not any(in_bbox(point["lat"], point["lon"], bbox) for point in geometry):
                    continue

                if element_type == "node":
                    element = {"type": "node", "id": obj.id, "lat": geometry[0]["lat"], "lon": geometry[0]["lon"],
                               "tags": tags, **element_meta(obj)}
                else:
                    element = {"type": "way", "id": obj.id, "geometry": geometry, "tags": tags, **element_meta(obj)}

                results[label][element_type][obj.id] = element
                break

    output = {}
    for label, elements in results.items():
        nodes, ways = elements["node"], elements["way"]
        output[label] = [nodes[i] for i in sorted(nodes)] + [ways[i] for i in sorted(ways)]

    return output


def element_geometry(obj, element_type):
    """List of {lat, lon} points for a node or way, or [] if any location is missing"""
    if element_type == "node":
        if not obj.location.valid():
            return []
        return [{"lat": obj.location.lat, "lon": obj.location.lon}]

    geometry = [{"lat": n.location.lat, "lon": n.location.lon} for n in obj.nodes if n.location.valid()]
    if len(geometry) != len(obj.nodes):
        log("    ", "WARN: skipping way", obj.id, "with missing node locations")
        return []
    return geometry
