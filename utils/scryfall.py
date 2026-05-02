"""
Scryfall bulk data for canonical card name normalization, USD pricing, and card images.

All three lookups are built from a single bulk download pass and cached separately
so each can be invalidated independently.
"""

import json
import requests
from pathlib import Path

NAMES_CACHE  = Path(__file__).parent.parent / "data" / "scryfall_names.json"
PRICES_CACHE = Path(__file__).parent.parent / "data" / "scryfall_prices.json"
IMAGES_CACHE = Path(__file__).parent.parent / "data" / "scryfall_images.json"
BULK_DATA_URL = "https://api.scryfall.com/bulk-data/oracle-cards"
HEADERS = {"User-Agent": "mtg-deck-finder/1.0"}


def _download_cards() -> list[dict]:
    print("Fetching Scryfall bulk data index...")
    meta = requests.get(BULK_DATA_URL, timeout=15, headers=HEADERS).json()
    print("Downloading oracle card list (~30MB)...")
    resp = requests.get(meta["download_uri"], timeout=120, headers=HEADERS)
    resp.raise_for_status()
    return resp.json()


def _build_lookups(
    cards: list[dict],
) -> tuple[dict[str, str], dict[str, float], dict[str, str]]:
    """Single-pass parse into (names, prices, images)."""
    names:  dict[str, str]   = {}
    prices: dict[str, float] = {}
    images: dict[str, str]   = {}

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

        # image_uris lives at the top level for most cards; inside card_faces[0] for
        # transform DFCs (e.g. Birgi // Harnfel). Try both.
        uris = card.get("image_uris") or {}
        if not uris and card.get("card_faces"):
            uris = card["card_faces"][0].get("image_uris") or {}
        img = uris.get("normal", "")
        if img:
            images[name] = img

    return names, prices, images


def _ensure_caches() -> tuple[dict[str, str], dict[str, float], dict[str, str]]:
    """Return all three lookups, downloading only when any cache is missing."""
    if NAMES_CACHE.exists() and PRICES_CACHE.exists() and IMAGES_CACHE.exists():
        with open(NAMES_CACHE)  as f: names  = json.load(f)
        with open(PRICES_CACHE) as f: prices = json.load(f)
        with open(IMAGES_CACHE) as f: images = json.load(f)
        return names, prices, images

    cards = _download_cards()
    names, prices, images = _build_lookups(cards)

    NAMES_CACHE.parent.mkdir(exist_ok=True)
    with open(NAMES_CACHE,  "w") as f: json.dump(names,  f)
    with open(PRICES_CACHE, "w") as f: json.dump(prices, f)
    with open(IMAGES_CACHE, "w") as f: json.dump(images, f)

    print(f"Indexed {len(names)} names · {len(prices)} prices · {len(images)} images.")
    return names, prices, images


def get_name_lookup() -> dict[str, str]:
    names, _, _ = _ensure_caches()
    return names


def get_price_lookup() -> dict[str, float]:
    _, prices, _ = _ensure_caches()
    return prices


def get_image_lookup() -> dict[str, str]:
    """Return {canonical_card_name: scryfall_normal_image_url}."""
    _, _, images = _ensure_caches()
    return images


def normalize(name: str, lookup: dict[str, str]) -> str:
    return lookup.get(name.strip().lower(), name.strip())
