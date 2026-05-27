"""
postal_geocoder.py

Given a 3-digit de-identified postal prefix (e.g. "760"), returns the
Singapore region/town it belongs to (derived from the first 2 digits,
the "postal sector"), plus a representative lat/lng obtained from
the OneMap API.

The mapping from 2-digit sector to general area follows Singapore Post's
published postal-district list (https://www.ura.gov.sg/realEstateIIWeb/resources/misc/list_of_postal_districts.htm).

Usage:
    python postal_geocoder.py

Requires ONEMAP_EMAIL and ONEMAP_PASSWORD environment variables
(free registration at https://www.onemap.gov.sg/apidocs/register).
"""

import os
import csv
import json
import time
import random
import logging
from pathlib import Path
from typing import Optional

import requests
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)

CACHE_FILE    = Path("onemap_prefix_cache.json")
SNAPSHOT_FILE = Path("sector_snapshot.json")

ONEMAP_SEARCH_URL = "https://www.onemap.gov.sg/api/common/elastic/search"
ONEMAP_AUTH_URL = "https://www.onemap.gov.sg/api/auth/post/getToken"


# ---------------------------------------------------------------------------
# 2-digit postal sector -> region/town
# ---------------------------------------------------------------------------
SECTOR_TO_REGION: dict[str, str] = {
    "01": "Boat Quay / Raffles Place / Marina / Cecil / People's Park",
    "02": "Boat Quay / Raffles Place / Marina / Cecil / People's Park",
    "03": "Boat Quay / Raffles Place / Marina / Cecil / People's Park",
    "04": "Boat Quay / Raffles Place / Marina / Cecil / People's Park",
    "05": "Boat Quay / Raffles Place / Marina / Cecil / People's Park",
    "06": "Boat Quay / Raffles Place / Marina / Cecil / People's Park",
    "07": "Chinatown / Tanjong Pagar / Anson",
    "08": "Chinatown / Tanjong Pagar / Anson",
    "09": "Harbourfront / Telok Blangah",
    "10": "Harbourfront / Telok Blangah",
    "11": "Buona Vista / West Coast / Pasir Panjang / Hong Leong Garden / Clementi New Town",
    "12": "Buona Vista / West Coast / Pasir Panjang / Hong Leong Garden / Clementi New Town",
    "13": "Buona Vista / West Coast / Pasir Panjang / Hong Leong Garden / Clementi New Town",
    "14": "Alexandra / Commonwealth / Queenstown / Tiong Bahru",
    "15": "Alexandra / Commonwealth / Queenstown / Tiong Bahru",
    "16": "Alexandra / Commonwealth / Queenstown / Tiong Bahru",
    "17": "City Hall / Clarke Quay / High Street",
    "18": "Beach Road / Bugis / Rochor / Middle Road / Golden Mile",
    "19": "Beach Road / Bugis / Rochor / Middle Road / Golden Mile",
    "20": "Farrer Park / Serangoon Road / Little India",
    "21": "Farrer Park / Serangoon Road / Little India",
    "22": "Orchard / Cairnhill / River Valley",
    "23": "Orchard / Cairnhill / River Valley",
    "24": "Ardmore / Bukit Timah / Holland Road / Tanglin",
    "25": "Ardmore / Bukit Timah / Holland Road / Tanglin",
    "26": "Ardmore / Bukit Timah / Holland Road / Tanglin",
    "27": "Ardmore / Bukit Timah / Holland Road / Tanglin",
    "28": "Newton / Novena / Watten Estate / Thomson",
    "29": "Newton / Novena / Watten Estate / Thomson",
    "30": "Newton / Novena / Watten Estate / Thomson",
    "31": "Balestier / Toa Payoh / Serangoon",
    "32": "Balestier / Toa Payoh / Serangoon",
    "33": "Balestier / Toa Payoh / Serangoon",
    "34": "Macpherson / Potong Pasir / Braddell",
    "35": "Macpherson / Potong Pasir / Braddell",
    "36": "Macpherson / Potong Pasir / Braddell",
    "37": "Macpherson / Potong Pasir / Braddell",
    "38": "Kembangan / Eunos / Paya Lebar / Geylang",
    "39": "Kembangan / Eunos / Paya Lebar / Geylang",
    "40": "Kembangan / Eunos / Paya Lebar / Geylang",
    "41": "Kembangan / Eunos / Paya Lebar / Geylang",
    "42": "East Coast / Marine Parade / Katong / Joo Chiat / Amber Road",
    "43": "East Coast / Marine Parade / Katong / Joo Chiat / Amber Road",
    "44": "East Coast / Marine Parade / Katong / Joo Chiat / Amber Road",
    "45": "East Coast / Marine Parade / Katong / Joo Chiat / Amber Road",
    "46": "Bedok / Upper East Coast / Eastwood / Kew Drive",
    "47": "Bedok / Upper East Coast / Eastwood / Kew Drive",
    "48": "Bedok / Upper East Coast / Eastwood / Kew Drive",
    "49": "Changi Airport / Changi Village / Loyang",
    "50": "Changi Airport / Changi Village / Loyang",
    "81": "Changi Airport / Changi Village / Loyang",
    "51": "Tampines / Pasir Ris",
    "52": "Tampines / Pasir Ris",
    "53": "Serangoon Gardens / Hougang / Punggol / Sengkang",
    "54": "Serangoon Gardens / Hougang / Punggol / Sengkang",
    "55": "Serangoon Gardens / Hougang / Punggol / Sengkang",
    "82": "Serangoon Gardens / Hougang / Punggol / Sengkang",
    "56": "Ang Mo Kio / Bishan / Thomson",
    "57": "Bishan / Ang Mo Kio / Thomson",
    "58": "Upper Bukit Timah / Clementi Park / Ulu Pandan",
    "59": "Upper Bukit Timah / Clementi Park / Ulu Pandan",
    "60": "Boon Lay / Jurong / Tuas",
    "61": "Boon Lay / Jurong / Tuas",
    "62": "Boon Lay / Jurong / Tuas",
    "63": "Boon Lay / Jurong / Tuas",
    "64": "Boon Lay / Jurong / Tuas",
    "65": "Hillview / Dairy Farm / Bukit Panjang / Choa Chu Kang",
    "66": "Hillview / Dairy Farm / Bukit Panjang / Choa Chu Kang",
    "67": "Hillview / Dairy Farm / Bukit Panjang / Choa Chu Kang",
    "68": "Hillview / Dairy Farm / Bukit Panjang / Choa Chu Kang",
    "69": "Lim Chu Kang / Tengah",
    "70": "Lim Chu Kang / Tengah",
    "71": "Lim Chu Kang / Tengah",
    "72": "Admiralty / Woodlands / Kranji / Woodgrove",
    "73": "Admiralty / Woodlands / Kranji / Woodgrove",
    "77": "Mandai / Upper Thomson / Springleaf",
    "78": "Mandai / Upper Thomson / Springleaf",
    "75": "Yishun / Sembawang",
    "76": "Yishun / Sembawang",
    "79": "Seletar / Yio Chu Kang",
    "80": "Seletar / Yio Chu Kang",
}


def region_for_prefix(prefix: str) -> Optional[str]:
    """Return the region/town name for a 3-digit postal prefix, or None."""
    p = str(prefix).strip().zfill(3)
    if len(p) < 2:
        return None
    return SECTOR_TO_REGION.get(p[:2])


# ---------------------------------------------------------------------------
# OneMap helpers (used to attach a representative coordinate per prefix)
# ---------------------------------------------------------------------------
def get_auth_token(strict: bool = True) -> Optional[str]:
    email = os.environ.get("ONEMAP_EMAIL")
    password = os.environ.get("ONEMAP_PASSWORD")
    if not email or not password:
        msg = "ONEMAP_EMAIL / ONEMAP_PASSWORD env vars not set."
        if strict:
            raise RuntimeError(msg + " Register at onemap.gov.sg/apidocs/register")
        log.warning(msg)
        return None

    resp = requests.post(
        ONEMAP_AUTH_URL,
        json={"email": email, "password": password},
        timeout=10,
    )
    resp.raise_for_status()
    token = resp.json().get("access_token")
    if not token:
        raise RuntimeError(f"No access_token in auth response: {resp.json()}")
    log.info("Authenticated with OneMap.")
    return token


def search_onemap(query: str, token: str, page: int = 1) -> dict:
    resp = requests.get(
        ONEMAP_SEARCH_URL,
        params={
            "searchVal": query,
            "returnGeom": "Y",
            "getAddrDetails": "Y",
            "pageNum": page,
        },
        headers={"Authorization": f"Bearer {token}"},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


def _load_cache() -> dict:
    if CACHE_FILE.exists():
        return json.loads(CACHE_FILE.read_text())
    return {}


def _save_cache(cache: dict) -> None:
    CACHE_FILE.write_text(json.dumps(cache, indent=2))


def _load_sector_snapshot() -> dict[str, str]:
    if SNAPSHOT_FILE.exists():
        return json.loads(SNAPSHOT_FILE.read_text())
    return {}


def _save_sector_snapshot() -> None:
    SNAPSHOT_FILE.write_text(json.dumps(SECTOR_TO_REGION, indent=2))


def _evict_changed_prefixes(cache: dict, old_snapshot: dict[str, str]) -> int:
    """Delete cache entries whose sector was added, removed, or remapped."""
    changed_sectors = {
        sector
        for sector in set(old_snapshot) | set(SECTOR_TO_REGION)
        if old_snapshot.get(sector) != SECTOR_TO_REGION.get(sector)
    }
    if not changed_sectors:
        return 0
    evicted = 0
    for sector in changed_sectors:
        for digit in "0123456789":
            prefix = f"{sector}{digit}"
            if prefix in cache:
                del cache[prefix]
                evicted += 1
    return evicted


def find_valid_postals_for_prefix(
    prefix: str,
    token: str,
    target_count: int = 10,
    max_probes: int = 100,
    delay: float = 0.15,
) -> list[dict]:
    """Probe the 1000-suffix space for a 3-digit prefix via OneMap."""
    prefix = str(prefix).strip().zfill(3)
    results: list[dict] = []
    seen: set[str] = set()

    stride_probes = list(range(5, 1000, 10))
    fill_probes = [s for s in range(1000) if s not in set(stride_probes)]
    random.shuffle(fill_probes)
    probe_order = stride_probes + fill_probes

    for suffix in probe_order[:max_probes]:
        candidate = f"{prefix}{suffix:03d}"
        try:
            data = search_onemap(candidate, token=token, page=1)
        except requests.RequestException as e:
            log.debug("Probe %s failed: %s", candidate, e)
            time.sleep(delay)
            continue

        for r in data.get("results", []):
            postal = r.get("POSTAL", "")
            if postal == candidate and postal not in seen:
                try:
                    lat = float(r.get("LATITUDE", 0))
                    lng = float(r.get("LONGITUDE", 0))
                except (TypeError, ValueError):
                    continue
                if lat > 0 and lng > 0:
                    seen.add(postal)
                    results.append({
                        "postal": postal,
                        "lat": lat,
                        "lng": lng,
                        "address": r.get("ADDRESS", ""),
                        "building": r.get("BUILDING", ""),
                        "block": r.get("BLK_NO", ""),
                        "road": r.get("ROAD_NAME", ""),
                    })
                    break

        time.sleep(delay)
        if len(results) >= target_count:
            break

    return results


# ---------------------------------------------------------------------------
# CSV pipeline: for each row's 3-digit prefix, write the region (+ optional
# representative lat/lng from OneMap).
# ---------------------------------------------------------------------------
def process_csv(
    input_path: str,
    output_path: str,
    postal_col: str = "postal_deidentified",
    attach_coords: bool = True,
    delay: float = 0.15,
) -> None:
    with open(input_path, "r", newline="", encoding="utf-8-sig") as fin:
        reader = csv.DictReader(fin)
        fieldnames = list(reader.fieldnames or [])
        for col in ["region", "lat", "lng"]:
            if col not in fieldnames:
                fieldnames.append(col)
        rows = list(reader)

    log.info("Loaded %d rows from %s", len(rows), input_path)

    cache: dict = {}
    token: Optional[str] = None
    if attach_coords:
        token = get_auth_token(strict=True)
        cache = _load_cache()
        log.info("Loaded %d cached prefixes from disk", len(cache))

    prefixes = {
        str(row.get(postal_col, "")).strip().zfill(3)
        for row in rows
        if str(row.get(postal_col, "")).strip()
    }
    log.info("Found %d unique postal prefixes", len(prefixes))

    if attach_coords and token:
        to_fetch = sorted(p for p in prefixes if p not in cache)
        for i, prefix in enumerate(to_fetch, 1):
            cache[prefix] = find_valid_postals_for_prefix(prefix, token=token, delay=delay)
            log.info("Prefix %s: %d candidates (%d/%d)",
                     prefix, len(cache[prefix]), i, len(to_fetch))
            if i % 10 == 0:
                _save_cache(cache)
        _save_cache(cache)

    resolved = unknown = 0
    for row in rows:
        prefix = str(row.get(postal_col, "")).strip().zfill(3)
        region = region_for_prefix(prefix)
        row["region"] = region or ""
        if region:
            resolved += 1
        else:
            unknown += 1

        if attach_coords:
            candidates = cache.get(prefix, [])
            pick = random.choice(candidates) if candidates else None
            row["lat"] = pick["lat"] if pick else ""
            row["lng"] = pick["lng"] if pick else ""

    log.info("Region resolved: %d, unknown: %d", resolved, unknown)

    with open(output_path, "w", newline="", encoding="utf-8") as fout:
        writer = csv.DictWriter(fout, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    log.info("Output written to %s", output_path)


def build_region_atlas(
    csv_path: str = "region_postal_pairings.csv",
    map_path: str = "region_postal_map.html",
    delay: float = 0.15,
) -> None:
    """Enumerate every 3-digit prefix under each known 2-digit sector,
    look up a representative coordinate via OneMap, and emit:
      - a CSV of (prefix, region) pairs with lat/lng
      - an interactive Folium map colored by region
    """
    import colorsys
    import folium

    token = get_auth_token(strict=True)
    cache = _load_cache()

    old_snapshot = _load_sector_snapshot()
    evicted = _evict_changed_prefixes(cache, old_snapshot)
    if evicted:
        log.info("Sector map changed: evicted %d stale cache entries.", evicted)
        _save_cache(cache)

    # Every 3-digit prefix that lives under a known sector
    prefixes = [
        f"{sector}{d}"
        for sector in SECTOR_TO_REGION
        for d in "0123456789"
    ]

    to_fetch = [p for p in prefixes if p not in cache]
    log.info("Building atlas: %d prefixes total, %d to fetch",
             len(prefixes), len(to_fetch))

    for i, prefix in enumerate(to_fetch, 1):
        cache[prefix] = find_valid_postals_for_prefix(prefix, token=token, delay=delay)
        if i % 10 == 0:
            _save_cache(cache)
            log.info("Atlas progress: %d/%d", i, len(to_fetch))
    _save_cache(cache)
    _save_sector_snapshot()

    # Write the CSV of town<->postal pairings
    rows: list[dict] = []
    for prefix in prefixes:
        region = region_for_prefix(prefix) or ""
        picks = cache.get(prefix, [])
        pick = random.choice(picks) if picks else None
        rows.append({
            "postal_prefix": prefix,
            "region": region,
            "lat": pick["lat"] if pick else "",
            "lng": pick["lng"] if pick else "",
            "n_blocks_found": len(picks),
        })

    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["postal_prefix", "region", "lat", "lng", "n_blocks_found"],
        )
        writer.writeheader()
        writer.writerows(rows)
    log.info("Wrote pairings CSV: %s", csv_path)

    # Assign a distinct color per region
    unique_regions = sorted({r["region"] for r in rows if r["region"]})
    colors: dict[str, str] = {}
    for i, region in enumerate(unique_regions):
        h = i / max(1, len(unique_regions))
        r, g, b = colorsys.hsv_to_rgb(h, 0.65, 0.9)
        colors[region] = f"#{int(r*255):02x}{int(g*255):02x}{int(b*255):02x}"

    fmap = folium.Map(location=[1.3521, 103.8198], zoom_start=11, tiles="cartodbpositron")
    for row in rows:
        if not row["lat"] or not row["lng"]:
            continue
        color = colors.get(row["region"], "#888888")
        folium.CircleMarker(
            location=[row["lat"], row["lng"]],
            radius=6,
            color=color,
            fill=True,
            fill_color=color,
            fill_opacity=0.85,
            popup=folium.Popup(
                f"<b>{row['postal_prefix']}xxx</b><br>{row['region']}",
                max_width=250,
            ),
            tooltip=f"{row['postal_prefix']} — {row['region']}",
        ).add_to(fmap)

    # Simple legend
    legend_rows = "".join(
        f'<div><span style="display:inline-block;width:10px;height:10px;'
        f'background:{c};margin-right:6px;"></span>{r}</div>'
        for r, c in colors.items()
    )
    legend_html = (
        '<div style="position:fixed;bottom:20px;left:20px;z-index:9999;'
        'background:white;padding:8px 12px;border:1px solid #999;'
        'font:12px sans-serif;max-height:60vh;overflow:auto;">'
        f'<b>Regions</b>{legend_rows}</div>'
    )
    fmap.get_root().html.add_child(folium.Element(legend_html))
    fmap.save(map_path)
    log.info("Wrote map: %s", map_path)


if __name__ == "__main__":
    build_region_atlas()
