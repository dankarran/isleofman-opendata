import os
import re
import csv
import json
import math
import geojson
import osmium
from pyproj import Transformer
from shapely.geometry import LineString, Point, shape
from shapely.ops import substring, transform
from src.helpers import log
from src import osm_pbf

"""
OpenStreetMap datasets built from a single relation, such as a route

Most OpenStreetMap datasets are a tag query (see "overpass" in sources.json). A relation dataset instead takes one
relation and outputs its members in order, with the ways that make up a route joined into a single line, so it
covers things a tag query can't: which roads make up the TT course, in what order, and how far along it each
feature is. Sources are listed under "relations" in sources.json:

    label           output file name and directory
    title, group    as for the other datasets (for the README list)
    relation_id     the OpenStreetMap relation
    output_formats  "geojson" and/or "csv"
    start_node      optional: for a circular route, the node it starts from (such as a start line); the route line
                    starts at the nearest point on it and distances along the route are measured from there
    nearby          optional: other elements to include that aren't members of the relation, as a list of
                    {"query": "<Overpass statement, as for the other datasets>", "metres": <distance from the route>}
    csv_columns     tags to include in the CSV

The GeoJSON holds, in this order:
    - the route: one LineString (a MultiLineString if it has gaps) with the relation's tags
    - each member of the relation, in member order: route ways as LineStrings, other ways as LineStrings or
      Polygons (closed ways that aren't highways), nodes as Points
    - elements matched by "nearby" that aren't members
Feature properties are the OpenStreetMap tags plus these, prefixed with "@" so they can't clash with a tag:
    @type, @id          OpenStreetMap element type and id (also the feature id, e.g. "way/123")
    @part               "route" (the whole route), "road" (a way that is part of the route) or "feature"
    @member             whether the element is a member of the relation
    @sequence, @role    member position (from 1) and role in the relation; absent for non-members
    @distance_km, @distance_miles
                        distance along the route (for a road, to its midpoint); for the route, its length
    @offset_m           distance from the route line, for features
    @timestamp, @version
                        when the element was last edited, and its version
"""

data_dir = "data/openstreetmap/"
sources_dir = data_dir + "sources/overpass/"
outputs_dir = data_dir + "outputs/"

METRES_PER_MILE = 1609.344
PRECISION = 7

# Member roles that are part of the route line itself (PTv2 routes use these; most other routes have no roles)
ROUTE_ROLES = ("", "forward", "backward", "main", "alternative")


"""
Extracting relations
"""


def extract_pbf(pbf_filepath, sources):
    """
    Pull each source's relation, its members and any "nearby" candidates out of the .osm.pbf extract

    Returns a dict of label -> list of Overpass-style JSON elements ("out meta geom": ways have nodes and geometry)
    """
    wanted = {source["relation_id"]: source["label"] for source in sources}
    relations = {}
    for obj in osmium.FileProcessor(pbf_filepath, osmium.osm.RELATION):
        if obj.id in wanted:
            relations[wanted[obj.id]] = {
                "type": "relation",
                "id": obj.id,
                "tags": {tag.k: tag.v for tag in obj.tags},
                **osm_pbf.element_meta(obj),
                "members": [{"type": {"n": "node", "w": "way", "r": "relation"}[m.type], "ref": m.ref, "role": m.role}
                            for m in obj.members],
            }

    members = {}  # (type, id) -> labels
    nearby = {}  # label -> parsed statements
    for source in sources:
        label = source["label"]
        if label not in relations:
            log("    ", "WARN: relation", source["relation_id"], "not found in", pbf_filepath)
            continue
        for member in relations[label]["members"]:
            if member["type"] == "relation":
                log("    ", "WARN: ignoring relation", member["ref"], "in relation", source["relation_id"])
                continue
            members.setdefault((member["type"], member["ref"]), set()).add(label)
        nearby[label] = [statement for n in source.get("nearby", []) for statement in osm_pbf.parse_query(n["query"])]

    elements = {label: {} for label in relations}
    processor = osmium.FileProcessor(pbf_filepath, osmium.osm.NODE | osmium.osm.WAY).with_locations()
    for obj in processor:
        element_type = "node" if obj.is_node() else "way"
        labels = set(members.get((element_type, obj.id), ()))

        if obj.tags:
            tags = {tag.k: tag.v for tag in obj.tags}
            for label, statements in nearby.items():
                if label not in labels and any(element_type in s["types"] and osm_pbf.tags_match(tags, s["filters"])
                                               for s in statements):
                    labels.add(label)
        if not labels:
            continue

        element = pbf_element(obj, element_type)
        if element:
            for label in labels:
                elements[label][(element_type, obj.id)] = element

    return {label: [relations[label]] + list(elements[label].values()) for label in relations}


def pbf_element(obj, element_type):
    tags = {tag.k: tag.v for tag in obj.tags}
    if element_type == "node":
        if not obj.location.valid():
            return None
        return {"type": "node", "id": obj.id, "lat": obj.location.lat, "lon": obj.location.lon, "tags": tags,
                **osm_pbf.element_meta(obj)}

    if not all(n.location.valid() for n in obj.nodes):
        log("    ", "WARN: skipping way", obj.id, "with missing node locations")
        return None
    return {"type": "way", "id": obj.id, "tags": tags, "nodes": [n.ref for n in obj.nodes],
            "geometry": [{"lat": n.location.lat, "lon": n.location.lon} for n in obj.nodes], **osm_pbf.element_meta(obj)}


def overpass_query(source):
    """Overpass QL for a relation, its members (with node ids and geometry) and any nearby candidates"""
    lines = [
        "[out:json][timeout:180];",
        f"rel({source['relation_id']})->.relation;",
        ".relation out meta;",
        "(node(r.relation);way(r.relation);)->.members;",
        ".members out meta geom;",
    ]
    nearby = []
    for n in source.get("nearby", []):
        for statement in nearby_statements(n["query"]):
            nearby.append(re.sub(r"^(node|way|nw)", r"\1(around.route:" + str(n["metres"]) + ")", statement))
    if nearby:
        lines += ["way(r.relation)->.route;", "(" + "".join(s + ";" for s in nearby) + ");", "out meta geom;"]
    return "\n".join(lines)


def nearby_statements(query):
    """The statements of a nearby query (unwrapping a union), validated with the .osm.pbf parser"""
    osm_pbf.parse_query(query)
    statements = osm_pbf.split_statements(query)
    last = statements[-1]
    if last.startswith("(") and last.endswith(")"):
        return osm_pbf.split_statements(last[1:-1])
    return [last]


"""
Building the dataset
"""


def relation_geojson(source, elements):
    """GeoJSON FeatureCollection for a relation source from its Overpass-style elements"""
    relation = next((e for e in elements if e["type"] == "relation" and e["id"] == source["relation_id"]), None)
    if not relation:
        raise ValueError(f"Relation {source['relation_id']} not in the data for {source['label']}")

    by_key = {(e["type"], e["id"]): e for e in elements if e["type"] in ("node", "way")}
    members = [m for m in relation["members"] if (m["type"], m["ref"]) in by_key]
    missing = [m for m in relation["members"] if m["type"] != "relation" and (m["type"], m["ref"]) not in by_key]
    if missing:
        log("    ", "WARN:", len(missing), "members of relation", relation["id"], "not found:",
            ", ".join(f"{m['type']}/{m['ref']}" for m in missing[:10]))

    route_ways = [by_key[("way", m["ref"])] for m in members
                  if m["type"] == "way" and m["role"] in ROUTE_ROLES and "highway" in by_key[("way", m["ref"])]["tags"]]
    route_ids = {w["id"] for w in route_ways}

    to_metres, to_degrees = projections(route_ways or [e for e in by_key.values()])
    lines, gaps = route_lines(route_ways)
    lines = [transform(to_metres, line) for line in lines]
    # measure along the route as a single line, bridging any gaps (each part continues from the end of the last)
    route = LineString([c for line in lines for c in line.coords]) if lines else None
    breaks = {(a.coords[-1], b.coords[0]) for a, b in zip(lines, lines[1:])}
    for gap, a, b in zip(gaps, lines, lines[1:]):
        gap["metres"] = round(Point(a.coords[-1]).distance(Point(b.coords[0])), 1)
        gap["from_point"] = rounded(to_degrees(*a.coords[-1]))
        gap["to_point"] = rounded(to_degrees(*b.coords[0]))
        log("    ", "WARN: gap in the route between way", gap["from"], "and way", gap["to"], "-", gap["metres"], "m")

    if route and source.get("start_node"):
        start = by_key.get(("node", source["start_node"]))
        if not start:
            log("    ", "WARN: start node", source["start_node"], "not in the data for", source["label"])
        elif not route.is_closed:
            log("    ", "WARN: route", source["label"], "isn't circular, so can't start it at node", source["start_node"])
        else:
            route = rotate_ring(route, transform(to_metres, Point(start["lon"], start["lat"])))
    length = route.length if route else 0

    # the route's geometry: the measured line, split again at the gaps
    parts = [[]]
    for c in (route.coords if route else []):
        if parts[-1] and (parts[-1][-1], c) in breaks:
            parts.append([])
        parts[-1].append(c)
    route_geometry = [[rounded(to_degrees(*c)) for c in part] for part in parts if len(part) > 1]

    features = [geojson.Feature(
        id=f"relation/{relation['id']}",
        geometry=(geojson.LineString(route_geometry[0]) if len(route_geometry) == 1
                  else geojson.MultiLineString(route_geometry)),
        properties={**relation["tags"], "@type": "relation", "@id": relation["id"], "@part": "route",
                    **distances(length), "@gaps": gaps, **meta(relation)},
    )]

    def feature(element, part, extra):
        geometry = element_geometry(element)
        props = {**element["tags"], "@type": element["type"], "@id": element["id"], "@part": part, **extra,
                 **meta(element)}
        if route:
            shape = transform(to_metres, geometry_shape(element))
            point = shape.interpolate(0.5, normalized=True) if part == "road" else shape.representative_point()
            props.update(distances(route.project(point)))
            if part == "feature":
                props["@offset_m"] = round(route.distance(shape), 1)
        return geojson.Feature(id=f"{element['type']}/{element['id']}", geometry=geometry, properties=props)

    seen = set()
    for sequence, member in enumerate(relation["members"], start=1):
        key = (member["type"], member["ref"])
        if key not in by_key or key in seen:
            continue
        seen.add(key)
        element = by_key[key]
        part = "road" if element["type"] == "way" and element["id"] in route_ids else "feature"
        features.append(feature(element, part, {"@member": True, "@sequence": sequence, "@role": member["role"]}))

    nearby_metres = max((n["metres"] for n in source.get("nearby", [])), default=None)
    if nearby_metres is not None and route:
        for key, element in sorted(by_key.items(), key=lambda kv: (kv[0][0], kv[0][1])):
            if key in seen:
                continue
            f = feature(element, "feature", {"@member": False})
            if f["properties"]["@offset_m"] <= nearby_metres:
                features.append(f)

    return geojson.FeatureCollection(features)


def projections(ways):
    """Transformers between WGS84 and the UTM zone around the data, for measuring in metres"""
    lons = [p["lon"] for w in ways for p in (w.get("geometry") or [w])]
    lats = [p["lat"] for w in ways for p in (w.get("geometry") or [w])]
    lon = sum(lons) / len(lons) if lons else 0
    lat = sum(lats) / len(lats) if lats else 0
    zone = int((lon + 180) // 6) + 1
    epsg = (32600 if lat >= 0 else 32700) + zone
    return (Transformer.from_crs(4326, epsg, always_xy=True).transform,
            Transformer.from_crs(epsg, 4326, always_xy=True).transform)


def route_lines(ways):
    """
    Join a route's ways, in member order, into lines of [lon, lat]

    Each way contributes the stretch between the node it shares with the way before it and the node it shares with
    the way after it, so a route can join a way part way along, and only the part of a roundabout (a closed way,
    followed in its drawn direction) between where the route enters and leaves it is used. If the last way joins the
    first, the route is circular and the first way's entry is taken from the last way. Where consecutive ways don't
    share a node there is a gap, and a new line starts.

    Returns (lines, gaps), lines being shapely LineStrings in lon/lat and gaps a list of {from, to} way ids.
    """
    if not ways:
        return [], []

    coords = {}
    for way in ways:
        for node, point in zip(way["nodes"], way["geometry"]):
            coords[node] = (point["lon"], point["lat"])

    circular = len(ways) > 2 and shared_node(ways[-1], ways[0]) is not None

    runs = []
    for i, way in enumerate(ways):
        before = ways[i - 1] if i > 0 or circular else None
        after = ways[i + 1] if i < len(ways) - 1 else (ways[0] if circular else None)
        entry = shared_node(way, before) if before else None
        exit_ = shared_node(way, after) if after else None
        runs.append(way_run(way["nodes"], entry, exit_))

    lines, gaps = [[]], []
    for i, run in enumerate(runs):
        line = lines[-1]
        if line and line[-1] != run[0]:
            gaps.append({"from": ways[i - 1]["id"], "to": ways[i]["id"]})
            line = []
            lines.append(line)
        line.extend(run[1:] if line else run)

    return [LineString([coords[n] for n in line]) for line in lines if len(line) > 1], gaps


def shared_node(way, other):
    """A node the two ways share, preferring the ends of either way (where ways usually join), or None"""
    nodes = set(other["nodes"])
    shared = [n for n in way["nodes"] if n in nodes]
    if not shared:
        return None
    ends = {way["nodes"][0], way["nodes"][-1], other["nodes"][0], other["nodes"][-1]}
    return next((n for n in shared if n in ends), shared[0])


def way_run(nodes, entry, exit_):
    """The nodes of a way from entry to exit (either may be None, meaning the far end from the other)"""
    if nodes[0] == nodes[-1] and len(nodes) > 2:
        # closed way: follow it in its drawn direction from entry round to exit
        ring = nodes[:-1]
        start = ring.index(entry) if entry in ring else (ring.index(exit_) + 1 if exit_ in ring else 0) % len(ring)
        ordered = ring[start:] + ring[:start]
        end = ordered.index(exit_, 1) if exit_ in ordered[1:] else len(ordered) - 1
        return ordered[:end + 1] + ([ordered[0]] if exit_ == ordered[0] else [])

    i = nodes.index(entry) if entry in nodes else None
    j = nodes.index(exit_) if exit_ in nodes else None
    if i is None and j is None:
        i, j = 0, len(nodes) - 1
    elif i is None:
        i = len(nodes) - 1 if j < len(nodes) / 2 else 0
    elif j is None:
        j = len(nodes) - 1 if i < len(nodes) / 2 else 0
    return nodes[i:j + 1] if i <= j else nodes[j:i + 1][::-1]


def rotate_ring(line, start):
    """A closed line rotated to begin at the point on it nearest to start"""
    d = line.project(start)
    if d <= 0 or d >= line.length:
        return line
    first, second = substring(line, d, line.length), substring(line, 0, d)
    return LineString(list(first.coords) + list(second.coords)[1:])


def element_geometry(element):
    if element["type"] == "node":
        return geojson.Point(rounded((element["lon"], element["lat"])))
    points = [rounded((p["lon"], p["lat"])) for p in element["geometry"]]
    if len(points) > 3 and points[0] == points[-1] and "highway" not in element["tags"]:
        return geojson.Polygon([points])
    return geojson.LineString(points)


def geometry_shape(element):
    if element["type"] == "node":
        return Point(element["lon"], element["lat"])
    points = [(p["lon"], p["lat"]) for p in element["geometry"]]
    return LineString(points) if len(points) > 1 else Point(points[0])


def rounded(coord):
    return [round(coord[0], PRECISION), round(coord[1], PRECISION)]


def distances(metres):
    return {"@distance_km": round(metres / 1000, 3), "@distance_miles": round(metres / METRES_PER_MILE, 3)}


"""
Writing
"""


def meta(element):
    """@timestamp and @version properties, where the element has them"""
    return {f"@{key}": element[key] for key in ("timestamp", "version") if key in element}


def source_filepath(source):
    return sources_dir + source["label"] + ".geojson"


def save_source(source, elements):
    data = relation_geojson(source, elements)
    route = data["features"][0]["properties"]
    log("    ", "Extracted", source["label"], "-", len(data["features"]), "features,",
        route["@distance_km"], "km route", f"({len(route['@gaps'])} gaps)" if route["@gaps"] else "")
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
            write_csv(source, data, output_dir + source["label"] + ".csv")


def write_csv(source, data, filepath):
    """One row per member and nearby feature (not the route itself), in order along the route"""
    columns = ["part", "member", "sequence", "role", "distance_miles", "distance_km", "offset_m",
               "osm_type", "osm_id", "osm_url", "lat", "lon", "osm_timestamp", "osm_version"] + source.get("csv_columns", [])
    rows = []
    for f in data["features"][1:]:
        p = f["properties"]
        lon, lat = representative_point(f["geometry"])
        row = {
            "part": p["@part"], "member": "yes" if p["@member"] else "no",
            "sequence": p.get("@sequence", ""), "role": p.get("@role", ""),
            "distance_miles": p.get("@distance_miles", ""), "distance_km": p.get("@distance_km", ""),
            "offset_m": p.get("@offset_m", ""),
            "osm_type": p["@type"], "osm_id": p["@id"], "osm_url": f"https://osm.org/{p['@type']}/{p['@id']}",
            "lat": lat, "lon": lon, "osm_timestamp": p.get("@timestamp", ""), "osm_version": p.get("@version", ""),
        }
        row.update({c: p.get(c, "") for c in source.get("csv_columns", [])})
        rows.append(row)

    rows.sort(key=lambda r: (r["distance_km"] if r["distance_km"] != "" else math.inf,
                             r["sequence"] if r["sequence"] != "" else math.inf))
    with open(filepath, "w", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=columns, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(rows)


def representative_point(geometry):
    point = shape(geometry).representative_point() if geometry["type"] != "Point" else Point(geometry["coordinates"])
    return round(point.x, PRECISION), round(point.y, PRECISION)
