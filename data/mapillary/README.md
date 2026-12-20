# Mapillary

[Mapillary](https://www.mapillary.com) is a platform for street-level photos, taken and shared by its users. This dataset records where and when the photos of the Isle of Man were taken, and how good they're likely to be, one line for each sequence (a run of photos taken one after another), so that it can be used to find places where the photos could help to check or improve OpenStreetMap. It does not include the photos themselves: follow each sequence's `url` to see them on Mapillary.

## Datasets

  * Image sequences :spiral_notepad: [CSV](https://github.com/dankarran/isleofman-opendata/blob/main/data/mapillary/outputs/sequences/sequences.csv) [GeoJSON](https://github.com/dankarran/isleofman-opendata/blob/main/data/mapillary/outputs/sequences/sequences.geojson) :link: [view on geojson.io](https://geojson.io/#id=github:dankarran/isleofman-opendata/blob/main/data/mapillary/outputs/sequences/sequences.geojson)

The lines are from Mapillary's coverage vector tiles (`mly1_public`, zoom 14, `sequence` and `image` layers), for the tiles that cover the island's land (its parish, town and village boundaries in the OpenStreetMap admin boundaries dataset). The tiles' lines are simplified a little, so they follow the route of the photos closely but not exactly. The camera and resolution aren't in the tiles, so they are those of one photo in each sequence, from the Graph API. They are fetched once, when a sequence first appears.

| Field | Meaning |
| --- | --- |
| `sequence_id` | Mapillary's identifier for the sequence |
| `captured_at` | when the sequence's first photo was taken (UTC) |
| `first_seen` | the date of the update that first found the sequence. Mapillary doesn't say when photos were uploaded, so this shows when sequences were added from the first update (20 December 2026) on |
| `is_pano` | `True` for 360° photos |
| `on_foot` | `True` if taken on foot, `False` from a vehicle or bicycle, empty where Mapillary hasn't worked it out |
| `camera_type` | `perspective` (an ordinary photo), `fisheye`, `equirectangular` or `spherical` (360°) |
| `make`, `model` | the camera, where the photos record it |
| `width`, `height`, `megapixels` | the size of the photo, a guide to how much detail can be read in it (signs, house numbers) |
| `quality_score` | Mapillary's estimate of the photos' quality, from 0 to 1 |
| `creator` | the Mapillary username of whoever took the photos |
| `image_count` | the number of photos in the sequence, from the tiles' `image` layer (a point for each photo). With `length_m` it gives how far apart the photos are: every few metres on foot, often 10 to 25 m from a vehicle |
| `length_m` | the length of the sequence's line, in metres |
| `lat`, `lon` | a point halfway along the line |
| `image_id`, `url` | the photo the details are from, and a link to it on Mapillary |

## Updating

`python update.py --mapillary` needs a Mapillary client access token: register an application at [mapillary.com/dashboard/developers](https://www.mapillary.com/dashboard/developers) and copy its client token into `MAPILLARY_ACCESS_TOKEN`, either as an environment variable or in `.env` in the repository root (copy `.env.example`). The `.env` file is not committed.

## Open data provider

  * [Mapillary](https://www.mapillary.com)

## License

The photos and their details are shared by Mapillary's users and licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), under Mapillary's [Terms of Use](https://www.mapillary.com/terms), which also let them be used to improve OpenStreetMap. Anything showing data from this dataset should credit Mapillary, with a link to [mapillary.com](https://www.mapillary.com).
