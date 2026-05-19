"""
postal_refilling.py

Takes a CSV containing 3-digit de-identified postal prefixes and fills in
the remaining 3 digits randomly, picking from real HDB/building blocks that
exist in the corresponding Singapore town/region. The region is determined
from the 2-digit postal-sector dictionary in postal_geocoder.py, and the
valid blocks are discovered via the OneMap API by probing the 1000-suffix
space for each 3-digit prefix.

This is a town-aware refill: each output row gets a full 6-digit postal
plus lat/lng/address/block that is genuinely located in the same town as
the original prefix indicates. It is the "refill" counterpart to
fill_missing_coords.py, which only borrows coordinates from sibling rows.

Usage:
    python postal_refilling.py
    python postal_refilling.py -i data/sheet.csv -o data/sheet_refilled.csv

Requires ONEMAP_EMAIL and ONEMAP_PASSWORD environment variables.
"""

import csv
import random
import logging
import argparse
from pathlib import Path
from typing import Optional

from postal_geocoder import (
    get_auth_token,
    find_valid_postals_for_prefix,
    region_for_prefix,
    _load_cache,
    _save_cache,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)

FILL_COLS = ["postal_full", "lat", "lng", "address_resolved", "block", "region"]
NA_VALUES = {"", "na", "nan", "none", "null", "n/a"}


def is_missing(value: str) -> bool:
    cleaned = str(value).strip().lower()
    if cleaned in NA_VALUES:
        return True
    try:
        return float(cleaned) == 0.0
    except ValueError:
        return False


def refill(
    input_path: str,
    output_path: str,
    postal_col: str = "postal_deidentified",
    delay: float = 0.15,
) -> None:
    with open(input_path, "r", newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, quoting=csv.QUOTE_MINIMAL)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    for col in FILL_COLS:
        if col not in fieldnames:
            fieldnames.append(col)

    log.info("Loaded %d rows from %s", len(rows), input_path)

    if postal_col not in (reader.fieldnames or []):
        log.error("Input is missing required column %r.", postal_col)
        return

    # Collect all 3-digit prefixes that need block lookups
    prefixes = sorted({
        str(row.get(postal_col, "")).strip().zfill(3)
        for row in rows
        if str(row.get(postal_col, "")).strip()
    })
    log.info("Unique 3-digit prefixes to expand: %d", len(prefixes))

    # OneMap-backed cache of valid 6-digit postals + blocks per prefix
    cache = _load_cache()
    token = get_auth_token(strict=True)

    to_fetch = [p for p in prefixes if p not in cache]
    log.info("Need to fetch %d new prefixes from OneMap", len(to_fetch))

    for i, prefix in enumerate(to_fetch, 1):
        cache[prefix] = find_valid_postals_for_prefix(prefix, token=token, delay=delay)
        log.info("Prefix %s (%s): %d blocks (%d/%d)",
                 prefix, region_for_prefix(prefix) or "unknown",
                 len(cache[prefix]), i, len(to_fetch))
        if i % 10 == 0:
            _save_cache(cache)
    _save_cache(cache)

    refilled = skipped = 0
    for row in rows:
        prefix = str(row.get(postal_col, "")).strip().zfill(3)
        if not prefix or prefix == "000":
            skipped += 1
            continue

        # Only fill rows missing the full postal — leave already-resolved rows alone
        if not is_missing(row.get("postal_full", "")):
            continue

        candidates = cache.get(prefix, [])
        if not candidates:
            log.debug("No OneMap blocks for prefix %s; leaving row blank.", prefix)
            skipped += 1
            continue

        pick = random.choice(candidates)
        row["postal_full"] = pick["postal"]
        row["lat"] = pick["lat"]
        row["lng"] = pick["lng"]
        row["address_resolved"] = pick["address"]
        row["block"] = pick["block"]
        row["region"] = region_for_prefix(prefix) or ""
        refilled += 1

    log.info("Refilled %d rows; skipped %d.", refilled, skipped)

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    log.info("Output written to %s", output_path)


def main():
    parser = argparse.ArgumentParser(
        description="Refill 3-digit postal prefixes into full 6-digit postals "
                    "using OneMap-discovered blocks for the same Singapore town.",
    )
    parser.add_argument("--input", "-i", default=None)
    parser.add_argument("--output", "-o", default=None)
    parser.add_argument("--postal-col", default="postal_deidentified")
    args = parser.parse_args()

    if not args.input:
        args.input = input("Enter input CSV file path: ").strip().strip("'\"")
    if not args.input or not Path(args.input).is_file():
        log.error("Input file not found: %s", args.input)
        return

    if not args.output:
        default = str(Path(args.input).with_stem(Path(args.input).stem + "_refilled"))
        args.output = input(
            f"Enter output CSV file path [{default}]: "
        ).strip().strip("'\"") or default

    refill(args.input, args.output, postal_col=args.postal_col)


if __name__ == "__main__":
    main()
