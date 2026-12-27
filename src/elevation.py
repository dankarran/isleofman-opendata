import io
import json
import math
import os

import numpy as np
import rasterio
import requests
from PIL import Image
from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import write as pmtiles_writer
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.transform import from_bounds
from rasterio.warp import reproject, transform_geom
from rasterio.windows import from_bounds as window_from_bounds

from src.helpers import log, prompt


"""
Elevation and hill shading, from the Copernicus DEM

The height of the Island's surface every 30 m or so, cropped from the one tile of the Copernicus DEM (GLO-30) that
covers it, and hill shading made from that: as a GeoTIFF for GIS software, and as see-through map tiles in a PMTiles
file to lay over a web map. The tiles are cut to the coastline from the OpenStreetMap coastline dataset.
"""

data_dir = "data/copernicus/"
elevation_file = f"{data_dir}outputs/elevation/elevation.tif"
hillshade_file = f"{data_dir}outputs/hillshade/hillshade.tif"
tiles_file = f"{data_dir}outputs/hillshade/hillshade.pmtiles"
coastline_file = "data/openstreetmap/outputs/coastline/coastline.geojson"

DEM_NAME = "Copernicus_DSM_COG_10_N54_00_W005_00_DEM"
DEM_URL = f"https://copernicus-dem-30m.s3.amazonaws.com/{DEM_NAME}/{DEM_NAME}.tif"
NOTICE = ("produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 "
          "provided under COPERNICUS by the European Union and ESA; all rights reserved")
TILES_NOTICE = f'{NOTICE}. Coastline © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'

MARGIN = 0.01  # degrees of sea to keep around the Island
METRES_PER_DEGREE = 111320  # of latitude, and of longitude at the equator

# Where the light comes from, in degrees: the north-west, as is usual on maps, and halfway up the sky
LIGHT_DIRECTION = 315
LIGHT_HEIGHT = 45
FLAT = math.sin(math.radians(LIGHT_HEIGHT))  # how bright level ground is, from 0 to 1

TILE_ZOOMS = (7, 12)  # the last is about 11 m to a pixel, finer than the data so that it stays smooth when enlarged
TILE_SIZE = 512
SHADE_STEP = 4  # shades (of 255) are rounded to this, for smaller files
WEB_MERCATOR_EDGE = 20037508.342789244


def elevation(interactive=True):
    update_text = 'y'
    if interactive:
        update_text = prompt("Download the Copernicus elevation data and make the hill shading? (y/N) ")
    if update_text != "y":
        return False

    with open(coastline_file) as fp:
        coastline = [f["geometry"] for f in json.load(fp)["features"]]

    log("Downloading elevation data...")
    response = requests.get(DEM_URL, timeout=120)
    response.raise_for_status()
    heights, transform = crop_to_island(response.content, coastline)
    write_geotiff(elevation_file, heights, transform, "Height in metres above the EGM2008 geoid", predictor=3)
    log(f"Highest point: {heights.max():.0f} m")

    light = hillshade(heights, transform)
    # 0 is left for "no data", as other software does
    write_geotiff(hillshade_file, (1 + light * 254).round().astype("uint8"), transform,
                  "Hill shading, from 1 (dark) to 255 (light)", nodata=0, predictor=2)

    log("Making hill shading tiles...")
    write_tiles(light, transform, coastline)
    for path in (elevation_file, hillshade_file, tiles_file):
        log(f"{path}: {os.path.getsize(path) / 1e6:.1f} MB")


def crop_to_island(dem, coastline):
    """The heights around the Island, to the nearest 10 cm, and their position"""
    points = np.array([p[:2] for geometry in coastline for ring in rings(geometry) for p in ring])
    west, south = points.min(axis=0) - MARGIN
    east, north = points.max(axis=0) + MARGIN
    with rasterio.MemoryFile(dem) as file, file.open() as source:
        window = window_from_bounds(west, south, east, north, source.transform).round_offsets().round_lengths()
        heights = source.read(1, window=window)
        if heights.shape != (window.height, window.width):
            raise SystemExit("The Island goes past the edge of the elevation tile, so the files were not changed")
        return heights.round(1), source.window_transform(window)


def rings(geometry):
    polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
    return [ring for polygon in polygons for ring in polygon]


def hillshade(heights, transform):
    """How brightly each point is lit, from 0 to 1"""
    rows = np.arange(heights.shape[0]) + 0.5
    latitudes = np.radians(transform.f + rows * transform.e)
    # the slopes towards the east and north. The points are closer together the further north they are.
    south, east = np.gradient(heights.astype("float64"))
    east /= (transform.a * METRES_PER_DEGREE * np.cos(latitudes))[:, None]
    north = -south / (-transform.e * METRES_PER_DEGREE)
    direction, height = math.radians(LIGHT_DIRECTION), math.radians(LIGHT_HEIGHT)
    towards_light = east * math.sin(direction) + north * math.cos(direction)
    light = (math.sin(height) - math.cos(height) * towards_light) / np.sqrt(1 + east ** 2 + north ** 2)
    return light.clip(0, 1).astype("float32")


def write_geotiff(path, data, transform, description, **options):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with rasterio.open(path, "w", driver="GTiff", width=data.shape[1], height=data.shape[0], count=1, dtype=data.dtype,
                       crs="EPSG:4326", transform=transform, compress="deflate", zlevel=9, tiled=True, **options) as out:
        out.write(data, 1)
        out.set_band_description(1, description)
        out.update_tags(TIFFTAG_COPYRIGHT=NOTICE)


def write_tiles(light, transform, coastline):
    """Black tiles that are more see-through the brighter the ground, and completely so where it's level or in the sea"""
    shade = ((FLAT - light) / FLAT).clip(0, 1)
    land = [transform_geom("EPSG:4326", "EPSG:3857", geometry) for geometry in coastline]
    points = np.array([p for geometry in land for ring in rings(geometry) for p in ring])
    west, south = points.min(axis=0)
    east, north = points.max(axis=0)

    tiles = {}
    for zoom in range(TILE_ZOOMS[0], TILE_ZOOMS[1] + 1):
        size = 2 * WEB_MERCATOR_EDGE / 2 ** zoom
        left, right = (int((x + WEB_MERCATOR_EDGE) // size) for x in (west, east))
        top, bottom = (int((WEB_MERCATOR_EDGE - y) // size) for y in (north, south))
        columns, rows = right - left + 1, bottom - top + 1
        bounds = (left * size - WEB_MERCATOR_EDGE, WEB_MERCATOR_EDGE - (bottom + 1) * size,
                  (right + 1) * size - WEB_MERCATOR_EDGE, WEB_MERCATOR_EDGE - top * size)
        width, height = columns * TILE_SIZE, rows * TILE_SIZE

        picture = np.zeros((height, width), "float32")
        finer = size / TILE_SIZE * math.cos(math.radians(54.2)) < 30
        reproject(shade, picture, src_transform=transform, src_crs="EPSG:4326",
                  dst_transform=from_bounds(*bounds, width, height), dst_crs="EPSG:3857",
                  resampling=Resampling.cubic_spline if finer else Resampling.average)
        # how much of each pixel is land, so that the coast has a smooth edge
        mask = rasterize(land, (height * 2, width * 2), transform=from_bounds(*bounds, width * 2, height * 2), dtype="uint8")
        picture *= mask.reshape(height, 2, width, 2).mean(axis=(1, 3))
        alpha = ((picture * 255 / SHADE_STEP).round() * SHADE_STEP).clip(0, 255).astype("uint8")

        for row in range(rows):
            for column in range(columns):
                part = alpha[row * TILE_SIZE:(row + 1) * TILE_SIZE, column * TILE_SIZE:(column + 1) * TILE_SIZE]
                if not part.any():
                    continue
                image = np.zeros((TILE_SIZE, TILE_SIZE, 4), "uint8")
                image[..., 3] = part
                file = io.BytesIO()
                Image.fromarray(image).save(file, "WEBP", lossless=True, method=4)
                tiles[zxy_to_tileid(zoom, left + column, top + row)] = file.getvalue()

    lon_lat = np.array([p[:2] for geometry in coastline for ring in rings(geometry) for p in ring])
    (west, south), (east, north) = lon_lat.min(axis=0), lon_lat.max(axis=0)
    with pmtiles_writer(tiles_file) as writer:
        for tile_id in sorted(tiles):
            writer.write_tile(tile_id, tiles[tile_id])
        writer.finalize({
            "tile_type": TileType.WEBP, "tile_compression": Compression.NONE,
            "min_zoom": TILE_ZOOMS[0], "max_zoom": TILE_ZOOMS[1],
            "min_lon_e7": int(west * 1e7), "min_lat_e7": int(south * 1e7),
            "max_lon_e7": int(east * 1e7), "max_lat_e7": int(north * 1e7),
            "center_zoom": 9, "center_lon_e7": int((west + east) / 2 * 1e7), "center_lat_e7": int((south + north) / 2 * 1e7),
        }, {"name": "Isle of Man hill shading", "attribution": TILES_NOTICE, "tileSize": TILE_SIZE})


if __name__ == "__main__":
    elevation(interactive=False)
