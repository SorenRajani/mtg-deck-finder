#!/usr/bin/env python3
"""
One-time setup script: fetches the top 250 commanders from EDHREC and
caches their average decklists to data/commanders_cache.json.

Also pre-warms the Scryfall card name lookup cache.

Usage:
    python scripts/fetch_commanders.py

Re-run whenever you want to refresh EDHREC data (e.g. monthly).
"""

import sys
import time
from pathlib import Path

# Allow imports from project root
sys.path.insert(0, str(Path(__file__).parent.parent))

from utils.edhrec import fetch_commander_list, fetch_average_deck, save_cache, REQUEST_DELAY
from utils.scryfall import get_name_lookup

TOP_N = 250


def main():
    # Pre-warm Scryfall name lookup (downloads ~30MB on first run)
    print("=== Step 1/2: Scryfall card name index ===")
    get_name_lookup()
    print()

    # Fetch commander list
    print("=== Step 2/2: EDHREC commander decklists ===")
    print(f"Fetching top {TOP_N} commanders...")
    commanders = fetch_commander_list(TOP_N)
    print(f"Found {len(commanders)} commanders.\n")

    cache = {"commanders": []}
    failed = []

    for i, commander in enumerate(commanders, 1):
        name = commander["name"]
        slug = commander["slug"]
        num_decks = commander.get("num_decks", "?")
        print(f"[{i:3}/{len(commanders)}] {name} ({slug})", end=" ... ", flush=True)

        deck, num_decks_avg = fetch_average_deck(slug)

        if deck:
            cache["commanders"].append({**commander, "deck": deck, "num_decks": num_decks_avg})
            print(f"{len(deck)} cards  ({num_decks_avg:,} EDHREC decks)")
        else:
            failed.append(name)
            print("no deck found, skipping")

        time.sleep(REQUEST_DELAY)

    save_cache(cache)

    print(f"\nDone! Cached {len(cache['commanders'])} commanders → data/commanders_cache.json")
    if failed:
        print(f"Skipped {len(failed)} commanders (no average deck available): {', '.join(failed[:10])}")


if __name__ == "__main__":
    main()
