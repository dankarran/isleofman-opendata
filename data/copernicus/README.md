# Copernicus elevation data

The height of the Isle of Man's surface, and hill shading made from it, from the [Copernicus DEM](https://registry.opendata.aws/copernicus-dem/) (GLO-30), a worldwide elevation model measured by radar satellites between 2010 and 2015.

It is a surface model, so heights include buildings and trees. With a point about every 30 m, it shows hills and valleys well but not small features, and sharp summits come out a few metres low: its highest point is 618 m, where Snaefell is 621 m.

## Datasets

  * Elevation :spiral_notepad: [GeoTIFF](https://github.com/dankarran/isleofman-opendata/blob/main/data/copernicus/outputs/elevation/elevation.tif)
  * Hill shading :spiral_notepad: [GeoTIFF](https://github.com/dankarran/isleofman-opendata/blob/main/data/copernicus/outputs/hillshade/hillshade.tif) [PMTiles](https://github.com/dankarran/isleofman-opendata/blob/main/data/copernicus/outputs/hillshade/hillshade.pmtiles)

| File | Contents |
| --- | --- |
| `elevation.tif` | height in metres above the EGM2008 geoid (roughly sea level), rounded to 10 cm. In latitude and longitude (EPSG:4326), on the original's grid |
| `hillshade.tif` | how brightly the ground is lit from the north-west, from 1 (dark) to 255 (light), on the same grid. Level ground and the sea are 181 |
| `hillshade.pmtiles` | the shadows alone, as see-through black map tiles to go over the land on a web map, for zooms 7 to 12 (512 pixel WebP). Level ground, slopes facing the light and the sea are left clear. Cut to the [coastline](../openstreetmap/outputs/coastline/) from OpenStreetMap |

## Using the map tiles

[PMTiles](https://docs.protomaps.com/pmtiles/) is a single file of map tiles that a web page can read from any server that supports range requests. Copy it to your own site, then in [MapLibre](https://maplibre.org):

```js
maplibregl.addProtocol("pmtiles", new pmtiles.Protocol().tile);

map.addSource("hillshade", { type: "raster", url: "pmtiles://https://example.com/hillshade.pmtiles", tileSize: 512 });
map.addLayer({ id: "hillshade", type: "raster", source: "hillshade", paint: { "raster-opacity": 0.35 } });
```

Put the layer above the land and below the roads and names, and change `raster-opacity` for lighter or darker shading. Show the credit below on or beside the map.

## Updating

`python update.py --elevation` downloads the elevation data and makes all three files. It only needs running again for a new version of the Copernicus DEM, a changed coastline, or to change the shading (see the settings at the top of `src/elevation.py`).

## Open data provider

  * [Copernicus](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM), from the copy in the [Registry of Open Data on AWS](https://registry.opendata.aws/copernicus-dem/)

## License

Free to use, change and share under the [licence for Copernicus WorldDEM-30](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM/resources/license/License-COPDEM-30.pdf). Anyone sharing these files, or something made with them, must include this notice:

> produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved

and pass on this one, along with these conditions:

> The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30.

The map tiles are also cut to a coastline © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), under the Open Database License.
