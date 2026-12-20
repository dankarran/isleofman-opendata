import csv
import json
import math
import os
import time
from datetime import date, datetime, timezone

import mapbox_vector_tile
import requests
from shapely.geometry import LineString, box, mapping, shape
from shapely.ops import linemerge, transform, unary_union

from src.helpers import log, prompt, setting


"""
Mapillary street-level imagery: the image sequences taken on the Isle of Man

One line per sequence (a run of photos taken one after another), with when it was taken, whether it is 360°
and the camera and resolution of its photos, but not the photos themselves. The lines come from Mapillary's
coverage vector tiles (mly1_public, zoom 14, the sequence layer), fetched for every tile over the island. The
tiles don't say which camera was used, so the details of one photo in each sequence (its sample image_id) are
fetched from the Graph API, once: sequences already in the output keep the details they have.

Mapillary gives the date photos were taken (captured_at), not when they were uploaded, so first_seen records
the date of the update that first found each sequence.

Needs a Mapillary client access token, from https://www.mapillary.com/dashboard/developers, in the
MAPILLARY_ACCESS_TOKEN environment variable or in .env in the repository root (which is not committed).
"""

data_dir = "data/mapillary/"
output_dir = f"{data_dir}outputs/sequences/"
geojson_file = f"{output_dir}sequences.geojson"
csv_file = f"{output_dir}sequences.csv"
admin_boundaries_file = "data/openstreetmap/outputs/admin-boundaries/admin-boundaries.geojson"

TILE_URL = "https://tiles.mapillary.com/maps/vtp/mly1_public/2/{z}/{x}/{y}"
IMAGE_URL = "https://graph.mapillary.com/{id}"
IMAGE_FIELDS = "camera_type,is_pano,width,height,make,model,creator"
ZOOM = 14  # the only zoom with the full sequence lines
APP_URL = "https://www.mapillary.com/app/?pKey={id}"

# Rough metres per degree at the island's latitude (about 54.2° N), for lengths
METRES_PER_DEGREE_LON = 111320 * math.cos(math.radians(54.2))
METRES_PER_DEGREE_LAT = 110570

COLUMNS = ["sequence_id", "captured_at", "first_seen", "is_pano", "on_foot", "camera_type", "make", "model",
           "width", "height", "megapixels", "quality_score", "creator", "image_count", "length_m", "lat", "lon",
           "image_id", "url"]


def mapillary(interactive=True):
    update_text = 'y'
    if interactive:
        update_text = prompt("Download updated Mapillary sequences? (y/N) ")
    if update_text != "y":
        return False

    token = setting("MAPILLARY_ACCESS_TOKEN")
    if not token:
        log("No Mapillary access token: set MAPILLARY_ACCESS_TOKEN or add it to .env")
        return False

    session = requests.Session()
    land = island_land()

    tiles = island_tiles(land)
    log(f"Fetching {len(tiles)} Mapillary coverage tiles...")
    sequences = fetch_sequences(session, token, tiles)
    sequences = {key: s for key, s in sequences.items() if s["geometry"].intersects(land)}
    log(f"Found {len(sequences)} sequences on the island")

    previous = load_previous()
    today = date.today().isoformat()
    new = [key for key in sequences if key not in previous]
    log(f"{len(new)} new sequences: fetching the details of one image in each...")
    details = {key: previous[key] for key in sequences if key in previous}
    for i, key in enumerate(new, 1):
        details[key] = fetch_image(session, token, sequences[key]["properties"]["image_id"])
        details[key]["first_seen"] = today
        if i % 100 == 0:
            log(f"  {i} of {len(new)}")

    features = [build_feature(key, sequences[key], details[key]) for key in sequences]
    features.sort(key=lambda f: (f["properties"]["captured_at"], f["properties"]["sequence_id"]))
    write_outputs(features)
    log(f"Wrote {len(features)} sequences to {output_dir}")
    return True


def island_land():
    """The island's land: the union of its parish, town and village boundaries (admin_level=8)."""
    with open(admin_boundaries_file) as fp:
        features = json.load(fp)["features"]
    return unary_union([shape(f["geometry"]) for f in features if f["properties"].get("admin_level") == "8"])


"""
Tiles
"""


def tile_x(lon):
    return int((lon + 180) / 360 * 2 ** ZOOM)


def tile_y(lat):
    return int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2 ** ZOOM)


def tile_lonlat(x, y, px, py, extent):
    """Longitude and latitude of a point in a tile, px across from the left and py up from the bottom."""
    n = 2 ** ZOOM
    lon = (x + px / extent) / n * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + 1 - py / extent) / n))))
    return lon, lat


def tile_bounds(x, y):
    west, south = tile_lonlat(x, y, 0, 0, 1)
    east, north = tile_lonlat(x, y, 1, 1, 1)
    return box(west, south, east, north)


def island_tiles(land):
    west, south, east, north = land.bounds
    return [(x, y)
            for x in range(tile_x(west), tile_x(east) + 1)
            for y in range(tile_y(north), tile_y(south) + 1)
            if tile_bounds(x, y).intersects(land)]


def get(session, url, params, attempts=4):
    for attempt in range(attempts):
        try:
            response = session.get(url, params=params, timeout=60)
            if response.status_code == 200:
                return response
            # 4xx other than rate limiting won't get better by trying again
            if 400 <= response.status_code < 500 and response.status_code != 429:
                response.raise_for_status()
        except requests.ConnectionError:
            pass
        time.sleep(2 ** attempt * 2)
    raise RuntimeError(f"Mapillary request failed after {attempts} attempts: {url}")


def fetch_sequences(session, token, tiles):
    """The sequence lines in the tiles, each sequence's pieces from different tiles joined into one, with the
    number of images in each from the tiles' image layer (a point for each image)."""
    parts, properties, image_counts = {}, {}, {}
    for x, y in tiles:
        response = get(session, TILE_URL.format(z=ZOOM, x=x, y=y), {"access_token": token})
        if not response.content:
            continue
        tile = mapbox_vector_tile.decode(response.content)
        for feature in tile.get("image", {}).get("features", []):
            key = feature["properties"].get("sequence_id")
            image_counts[key] = image_counts.get(key, 0) + 1
        layer = tile.get("sequence")
        if not layer:
            continue
        extent = layer.get("extent", 4096)
        for feature in layer["features"]:
            props = feature["properties"]
            key = props.get("sequence_id") or props["id"]
            geometry = feature["geometry"]
            lines = [geometry["coordinates"]] if geometry["type"] == "LineString" else geometry["coordinates"]
            for line in lines:
                if len(line) > 1:
                    parts.setdefault(key, []).append(
                        LineString([tile_lonlat(x, y, px, py, extent) for px, py in line]))
            properties[key] = props

    def join(lines):
        geometry = unary_union(lines)
        return linemerge(geometry) if geometry.geom_type == "MultiLineString" else geometry

    return {key: {"geometry": join(lines), "properties": {**properties[key], "image_count": image_counts.get(key, 0)}}
            for key, lines in parts.items()}


def fetch_image(session, token, image_id):
    image = get(session, IMAGE_URL.format(id=image_id), {"fields": IMAGE_FIELDS, "access_token": token}).json()
    width, height = image.get("width"), image.get("height")

    def clean(value):
        return "" if value in (None, "none") else str(value).strip()

    return {
        "camera_type": clean(image.get("camera_type")),
        "make": clean(image.get("make")),
        "model": clean(image.get("model")),
        "width": width,
        "height": height,
        "megapixels": round(width * height / 1e6, 1) if width and height else None,
        "creator": (image.get("creator") or {}).get("username", ""),
    }


"""
Outputs
"""


def load_previous():
    """The details of the sequences already in the output, so their images needn't be fetched again."""
    if not os.path.exists(geojson_file):
        return {}
    with open(geojson_file) as fp:
        features = json.load(fp)["features"]
    keep = ["camera_type", "make", "model", "width", "height", "megapixels", "creator", "first_seen"]
    return {f["properties"]["sequence_id"]: {k: f["properties"].get(k) for k in keep} for f in features}


def length_metres(geometry):
    return transform(lambda x, y: (x * METRES_PER_DEGREE_LON, y * METRES_PER_DEGREE_LAT), geometry).length


def rounded(geometry):
    return transform(lambda x, y: (round(x, 6), round(y, 6)), geometry)


def build_feature(key, sequence, details):
    props = sequence["properties"]
    geometry = sequence["geometry"]
    point = geometry.interpolate(0.5, normalized=True)
    captured = datetime.fromtimestamp(props["captured_at"] / 1000, timezone.utc)
    quality = props.get("quality_score")
    properties = {
        "sequence_id": key,
        "captured_at": captured.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "first_seen": details.get("first_seen"),
        "is_pano": bool(props.get("is_pano")),
        "on_foot": props.get("foot"),
        **{k: details.get(k) for k in ["camera_type", "make", "model", "width", "height", "megapixels", "creator"]},
        "quality_score": round(quality, 2) if quality is not None else None,
        "image_count": props["image_count"],
        "length_m": round(length_metres(geometry)),
        "lat": round(point.y, 6),
        "lon": round(point.x, 6),
        "image_id": str(props["image_id"]),
        "url": APP_URL.format(id=props["image_id"]),
    }
    return {"type": "Feature", "properties": properties, "geometry": mapping(rounded(geometry))}


def write_outputs(features):
    os.makedirs(output_dir, exist_ok=True)
    # one feature a line, so a diff shows which sequences were added, changed or removed
    with open(geojson_file, "w") as fp:
        fp.write('{"type":"FeatureCollection","features":[\n')
        fp.write(",\n".join(json.dumps(f, separators=(",", ":")) for f in features))
        fp.write("\n]}\n")
    with open(csv_file, "w", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        for feature in features:
            writer.writerow({k: feature["properties"].get(k) for k in COLUMNS})


if __name__ == "__main__":
    mapillary()
