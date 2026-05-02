"""
Scryfall bulk data for canonical card name normalization and USD pricing.

Different collection exporters spell card names slightly differently.
We download Scryfall's oracle card list once and use it to normalize
all names to a single canonical form before comparison.

The same download also builds a price lookup (canonical_name → USD float)
so the app can score decks by cost coverage as well as card count.
"""

import json
import requests
from pathlib import Path

NAMES_CACHE  = Path(__file__).parent.parent / "data" / "scryfall_names.json"
PRICES_CACHE = Path(__file__).parent.parent / "data" / "scryfall_prices.json"
BULK_DATA_URL = "https://api.scryfall.com/bulk-data/oracle-cards"
HEADERS = {"User-Agent": "mtg-deck-finder/1.0"}


def _download_cards() -> list[dict]:
    """Fetch the Scryfall oracle-cards bulk file and return the parsed list."""
    print("Fetching Scryfall bulk data index...")
    meta = requests.get(BULK_DATA_URL, timeout=15, headers=HEADERS).json()
    print("Downloading oracle card list (~30MB)...")
    resp = requests.get(meta["download_uri"], timeout=120, headers=HEADERS)
    resp.raise_for_status()
    return resp.json()


def _build_lookups(cards: list[dict]) -> tuple[dict[str, str], dict[str, float]]:
    """Parse card list into (name_lookup, price_lookup) in one pass."""
    names: dict[str, str] = {}
    prices: dict[str, float] = {}

    for card in cards:
        name = card.get("name", "")
        if not name:
            continue

        names[name.lower()] = name
        if "//" in name:
            front = name.split("//")[0].strip()
            names[front.lower()] = name

        price_str = card.get("prices", {}).get("usd")
        if price_str:
            prices[name] = float(price_str)

    return names, prices


def _ensure_caches() -> tuple[dict[str, str], dict[str, float]]:
    """Return both lookups, downloading bulk data only if either cache is missing."""
    if NAMES_CACHE.exists() and PRICES_CACHE.exists():
        with open(NAMES_CACHE) as f:
            names = json.load(f)
        with open(PRICES_CACHE) as f:
            prices = json.load(f)
        return names, prices

    cards = _download_cards()
    names, prices = _build_lookups(cards)

    NAMES_CACHE.parent.mkdir(exist_ok=True)
    with open(NAMES_CACHE, "w") as f:
        json.dump(names, f)
    with open(PRICES_CACHE, "w") as f:
        json.dump(prices, f)

    print(f"Indexed {len(names)} card names and {len(prices)} prices.")
    return names, prices


def get_name_lookup() -> dict[str, str]:
    names, _ = _ensure_caches()
    return names


def get_price_lookup() -> dict[str, float]:
    """Return {canonical_card_name: usd_price}. Cards with no listed price are absent."""
    _, prices = _ensure_caches()
    return prices


def normalize(name: str, lookup: dict[str, str]) -> str:
    """Return canonical Scryfall card name, or the original name if not found."""
    return lookup.get(name.strip().lower(), name.strip())
