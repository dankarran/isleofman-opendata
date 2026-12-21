import math
from shapely.geometry import Point

# Degrees to metres, near enough on the Isle of Man
LAT_METRES = 111320
LON_METRES = LAT_METRES * math.cos(math.radians(54.25))


def metres(x, y):
    """Longitude and latitude to metres (for distances only)"""
    return x * LON_METRES, y * LAT_METRES


def to_metres(lon, lat):
    return Point(metres(lon, lat))
