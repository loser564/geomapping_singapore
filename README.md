# geomapping_singapore

Utilities for mapping Singapore de-identified postal codes (first 3 digits
only) back to a usable region/town and, when needed, a plausible full
6-digit postal code with coordinates.

The toolkit is built around two facts about Singapore postal codes:

1. The **first 2 digits** identify a *postal sector*, which maps to a
   named region (e.g. `76` → Yishun / Sembawang). The mapping comes from
   the URA / SingPost published district list and lives in
   `sector_snapshot.json`, which `postal_geocoder.py` loads at import time
   as the `SECTOR_TO_REGION` dictionary. Edit the JSON to add or change
   sectors; the Python file never needs to change.
2. The **full 6-digit** postal identifies a specific building/block. Real
   blocks for a given 3-digit prefix are discovered by probing the
   [OneMap API](https://www.onemap.gov.sg/apidocs/) across the 1000-suffix
   space and caching the hits.

## Setup

```bash
pip install -r requirements.txt
```

Create a `.env` file with OneMap credentials (free registration at
https://www.onemap.gov.sg/apidocs/register):

```
ONEMAP_EMAIL=you@example.com
ONEMAP_PASSWORD=...
```

## Scripts

### `postal_geocoder.py` — region atlas + library

Run directly to build a Singapore-wide *region atlas*. It enumerates
every 3-digit prefix under each known 2-digit sector, asks OneMap for a
representative block per prefix, and writes two artifacts:

| Output | What it is |
| --- | --- |
| `region_postal_pairings.csv` | One row per 3-digit prefix: `postal_prefix, region, lat, lng, n_blocks_found` |
| `region_postal_map.html` | Interactive Folium map of Singapore — one colored dot per prefix, colored by region, with a legend |

```bash
python postal_geocoder.py
```

First run hits OneMap roughly 830 times (~2 minutes at the default 0.15s
delay) and persists the results to `onemap_prefix_cache.json`. Subsequent
runs are free.

The module also exposes:

- `region_for_prefix("760")` → `"Yishun / Sembawang"` (pure dict lookup,
  no network call).
- `process_csv(input, output, postal_col=..., attach_coords=True)` to
  attach `region` (+ optional sample lat/lng) onto an existing CSV.
- `find_valid_postals_for_prefix(prefix, token)` for direct OneMap
  probing.

### `postal_refilling.py` — town-aware full-postal refill

Takes a sheet whose `postal_deidentified` column holds 3-digit prefixes
and fills in the remaining 3 digits *randomly but town-aware*: each
output row gets a real 6-digit postal that genuinely exists inside the
corresponding sector, along with its block, address, lat/lng, and
region name.

```bash
python postal_refilling.py -i data/sheet.csv -o data/sheet_refilled.csv
```

Flags:
- `-i / --input` — input CSV (prompted if omitted).
- `-o / --output` — output CSV (defaults to `<input>_refilled.csv`).
- `--postal-col` — column holding the 3-digit prefix (default
  `postal_deidentified`).

Reuses the same `onemap_prefix_cache.json` populated by
`postal_geocoder.py`, so running the atlas first means the refill never
hits OneMap.

### `fill_missing_coords.py` — last-resort filler

For rows where coordinates are still missing after geocoding/refilling,
copies a coordinate set from a random complete row in the same file. No
network calls.

```bash
python fill_missing_coords.py -i data/geocoded.csv -o data/geocoded_filled.csv
```

## Typical pipeline

```
raw de-identified CSV (3-digit postal)
        │
        ▼   postal_geocoder.py        → attach region (+ representative coords)
        │
        ▼   postal_refilling.py       → expand 3-digit → full 6-digit (town-aware)
        │
        ▼   fill_missing_coords.py    → last-resort fill from sibling rows
        │
        ▼
final geocoded CSV
```

## Visualisation

Two standalone HTML files visualise the atlas. Both require no server —
open them directly in a browser.

### `region_postal_map.html` — Folium map (generated)

Produced by `postal_geocoder.py`. Renders a full-page Leaflet map with one
coloured circle per 3-digit prefix, colour-coded by region. A fixed legend
in the bottom-left lists every region and its colour. Hover/click a dot for
its prefix and region name.

### `region_postal_map_react.html` — React + Leaflet explorer

A richer, self-contained single-file app. Features:

- **Sidebar** — scrollable region list; click a region to highlight its dots
  on the map and dim all others.
- **Search** — filters the region list in real time.
- **Select all / clear** buttons — toggle all regions at once.
- **Stats bar** — shows how many regions / prefixes are currently visible.

Load `region_postal_pairings.csv` via the in-page file picker (or edit the
`DATA_URL` constant at the top of the `<script>` block to point at a hosted
copy).

## Files at a glance

| File | Purpose |
| --- | --- |
| `sector_snapshot.json` | Authoritative sector→region mapping (edit here to update regions) |
| `postal_geocoder.py` | Loads sector map, OneMap helpers, atlas builder |
| `postal_refilling.py` | 3-digit → full 6-digit refill, town-aware |
| `fill_missing_coords.py` | Borrow coords from sibling rows |
| `requirements.txt` | Python dependencies |
| `onemap_prefix_cache.json` | Generated OneMap cache (gitignored) |
| `region_postal_pairings.csv` | Generated atlas CSV |
| `region_postal_map.html` | Generated Folium map — one dot per prefix, coloured by region |
| `region_postal_map_react.html` | Interactive React + Leaflet explorer with sidebar and search |

## Notes

- OneMap probes are cached in `onemap_prefix_cache.json`; subsequent runs
  for the same prefix are free. Delete the file to force a refresh.
- `data/` and `*.csv` are gitignored — inputs typically contain
  de-identified PHI and should not be committed.
- The sector mapping covers the standard residential / commercial sectors.
  A handful of seldom-used sectors (e.g. `74`) are intentionally omitted;
  `region_for_prefix` returns `None` for those. To add or remap a sector,
  edit `sector_snapshot.json` and delete any stale entries from
  `onemap_prefix_cache.json` for the affected prefixes.
