"""
EDHREC data fetching and local cache management.

EDHREC exposes an unofficial JSON API at json.edhrec.com that mirrors
the data backing their website. We use it read-only and cache results locally
to avoid hammering their servers on every app load.

Commander list: sourced from Scryfall (sorted by EDHREC rank) because
EDHREC's own list endpoint blocks non-browser clients.
Average decklists: fetched directly from EDHREC with browser-like headers.
"""

import json
import re
import time
import unicodedata
import requests
from pathlib import Path
from typing import Optional

CACHE_PATH = Path(__file__).parent.parent / "data" / "commanders_cache.json"
EDHREC_BASE = "https://json.edhrec.com"
SCRYFALL_BASE = "https://api.scryfall.com"
REQUEST_DELAY = 0.5  # seconds between EDHREC requests

# EDHREC blocks generic user agents; a browser UA is required.
EDHREC_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://edhrec.com/",
    "Accept-Language": "en-US,en;q=0.9",
}

BASIC_LANDS = {
    "Plains", "Island", "Swamp", "Mountain", "Forest", "Wastes",
    "Snow-Covered Plains", "Snow-Covered Island", "Snow-Covered Swamp",
    "Snow-Covered Mountain", "Snow-Covered Forest",
}


def to_slug(name: str) -> str:
    """Convert a commander name to the EDHREC URL slug format.

    Two tricky cases:
    - Double-faced cards ("Birgi // Harnfel"): EDHREC only uses the front face.
    - Accented characters ("Bartolomé"): NFD decomposition strips the accent mark
      cleanly so é → e rather than being dropped entirely.
    """
    # Double-faced cards: discard back-face name
    if " // " in name:
        name = name.split(" // ")[0]

    # Decompose accented characters (é → e + combining acute) then drop non-ASCII
    name = unicodedata.normalize("NFD", name)
    name = name.encode("ascii", "ignore").decode("ascii")

    name = name.lower()
    name = re.sub(r"[',.]", "", name)
    name = re.sub(r"[^a-z0-9\s-]", "", name)
    name = re.sub(r"\s+", "-", name.strip())
    return name


def _get(url: str, headers: dict, timeout: int = 15) -> Optional[dict]:
    try:
        resp = requests.get(url, timeout=timeout, headers=headers)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as e:
        print(f"  Request failed for {url}: {e}")
        return None


def fetch_commander_list(limit: int = 250) -> list[dict]:
    """
    Return the top `limit` commanders sorted by EDHREC popularity.

    Uses Scryfall's `is:commander&order=edhrec` search because EDHREC's
    own commander-list endpoint blocks non-browser automated requests.
    Scryfall assigns each card an EDHREC rank (1 = most popular globally);
    sorting ascending gives the most-played commanders first.
    """
    scryfall_headers = {"User-Agent": "mtg-deck-finder/1.0 contact:sorenstram@gmail.com"}
    url = f"{SCRYFALL_BASE}/cards/search?q=is:commander&order=edhrec&dir=asc&unique=cards"

    commanders = []
    while url and len(commanders) < limit:
        data = _get(url, headers=scryfall_headers)
        if not data:
            break

        for card in data.get("data", []):
            name = card.get("name", "")
            commanders.append({
                "name": name,
                "slug": to_slug(name),
                "color_id": card.get("color_identity", []),
                "num_decks": 0,  # populated later from EDHREC deck response
            })

        url = data.get("next_page") if data.get("has_more") else None
        time.sleep(0.1)  # Scryfall allows 10 req/s

    return commanders[:limit]


def fetch_average_deck(slug: str) -> tuple[list[str], int]:
    """
    Fetch the average decklist for a commander.

    Returns (card_names, num_decks_avg) where card_names excludes basic lands.
    Deck entries from EDHREC are strings like "1 Card Name".
    """
    data = _get(f"{EDHREC_BASE}/pages/average-decks/{slug}.json", headers=EDHREC_HEADERS)
    if not data:
        return [], 0

    num_decks = data.get("num_decks_avg", 0)
    cards = []

    if "deck" in data:
        for item in data["deck"]:
            if isinstance(item, str):
                # Format: "1 Card Name"
                parts = item.split(" ", 1)
                name = parts[1] if len(parts) == 2 else item
                if name and name not in BASIC_LANDS:
                    cards.append(name)
            elif isinstance(item, dict):
                name = item.get("name", "")
                if name and name not in BASIC_LANDS:
                    cards.append(name)

    return cards, num_decks


def load_cache() -> Optional[dict]:
    if not CACHE_PATH.exists():
        return None
    with open(CACHE_PATH) as f:
        return json.load(f)


def save_cache(data: dict):
    CACHE_PATH.parent.mkdir(exist_ok=True)
    with open(CACHE_PATH, "w") as f:
        json.dump(data, f, indent=2)
