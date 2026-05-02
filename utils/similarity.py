"""
Similarity scoring between a card collection and EDHREC commander decklists.

Score = (cards you own that are in the deck) / (total non-land cards in the deck)

This intentionally excludes basic lands (stripped at cache-build time) so that
owning 30 basic forests doesn't artificially inflate a green deck's score.
"""


def score_deck(collection: dict[str, int], deck_cards: list[str]) -> dict:
    """
    Returns a score dict for a single commander deck.

    Keys:
        score    float 0-1, fraction of deck cards owned
        owned    int, number of distinct deck cards in collection
        total    int, total distinct cards in deck
        missing  list[str], deck cards not in collection (sorted)
    """
    deck_set = set(deck_cards)
    owned_set = deck_set & set(collection.keys())
    missing = sorted(deck_set - owned_set)

    total = len(deck_set)
    owned = len(owned_set)

    return {
        "score": owned / total if total > 0 else 0.0,
        "owned": owned,
        "total": total,
        "missing": missing,
    }


def rank_commanders(collection: dict[str, int], cache: dict) -> list[dict]:
    """
    Score every cached commander and return them sorted best-first.

    Each result dict merges score_deck output with commander metadata
    (name, slug, color_id, num_decks).
    """
    results = []
    for commander in cache.get("commanders", []):
        deck_cards = commander.get("deck", [])
        if not deck_cards:
            continue

        result = score_deck(collection, deck_cards)
        result["name"]      = commander["name"]
        result["slug"]      = commander.get("slug", "")
        result["color_id"]  = commander.get("color_id", [])
        result["num_decks"] = commander.get("num_decks", 0)
        results.append(result)

    results.sort(key=lambda x: x["score"], reverse=True)
    return results
