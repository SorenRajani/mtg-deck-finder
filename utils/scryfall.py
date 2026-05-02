"""
Scryfall bulk data for canonical card name normalization.

Different collection exporters spell card names slightly differently.
We download Scryfall's oracle card list once and use it to normalize
all names to a single canonical form before comparison.
"""

import json
import requests
from pathlib import Path
from typing import Optional

CACHE_PATH = Path(__file__).parent.parent / "data" / "scryfall_names.json"
BULK_DATA_URL = "https://api.scryfall.com/bulk-data/oracle-cards"


def build_name_lookup() -> dict[str, str]:
    """Download Scryfall oracle cards and return {lowercase_name: canonical_name}."""
    print("Fetching Scryfall bulk data index...")
    meta = requests.get(BULK_DATA_URL, timeout=15, headers={"User-Agent": "mtg-deck-finder/1.0"}).json()
    download_url = meta["download_uri"]

    print(f"Downloading oracle card list (~30MB)...")
    resp = requests.get(download_url, timeout=120, headers={"User-Agent": "mtg-deck-finder/1.0"})
    resp.raise_for_status()
    cards = resp.json()

    lookup: dict[str, str] = {}
    for card in cards:
        name = card.get("name", "")
        if not name:
            continue
        lookup[name.lower()] = name
        # For double-faced cards (e.g. "Grist // Hive"), also index the front face
        if "//" in name:
            front = name.split("//")[0].strip()
            lookup[front.lower()] = name

    print(f"Indexed {len(lookup)} card names.")
    return lookup


def get_name_lookup() -> dict[str, str]:
    """Return card name lookup, downloading and caching if necessary."""
    if CACHE_PATH.exists():
        with open(CACHE_PATH) as f:
            return json.load(f)

    lookup = build_name_lookup()
    CACHE_PATH.parent.mkdir(exist_ok=True)
    with open(CACHE_PATH, "w") as f:
        json.dump(lookup, f)
    return lookup


def normalize(name: str, lookup: dict[str, str]) -> str:
    """Return canonical Scryfall card name, or the original name if not found."""
    return lookup.get(name.strip().lower(), name.strip())
