"""
Similarity scoring between a card collection and EDHREC commander decklists.

Two scoring modes:
  card_score  — fraction of distinct deck cards you own (card count based)
  cost_score  — fraction of deck USD value you own (price based)

Basic lands are excluded at cache-build time so owning 30 Forests doesn't
inflate green deck scores.
"""

from typing import Optional


def score_deck(
    collection: dict[str, int],
    deck_cards: list[str],
    prices: Optional[dict[str, float]] = None,
) -> dict:
    """
    Score a single deck against a collection.

    Always computes card_score. Also computes cost_score when `prices` is given.

    Keys always present:
        card_score   float 0-1
        owned        int
        total        int
        missing      list[str]

    Keys present when prices is provided:
        cost_score   float 0-1
        owned_cost   float  (USD value of cards you own)
        total_cost   float  (USD value of full deck)
    """
    deck_set  = set(deck_cards)
    owned_set = deck_set & set(collection.keys())
    missing   = sorted(deck_set - owned_set)

    total = len(deck_set)
    owned = len(owned_set)

    result = {
        "card_score":   owned / total if total > 0 else 0.0,
        "owned":        owned,
        "total":        total,
        "missing":      missing,
        "owned_cards":  sorted(owned_set),
    }

    if prices is not None:
        total_cost = sum(prices.get(c, 0.0) for c in deck_set)
        owned_cost = sum(prices.get(c, 0.0) for c in owned_set)
        result["cost_score"]  = owned_cost / total_cost if total_cost > 0 else 0.0
        result["owned_cost"]  = owned_cost
        result["total_cost"]  = total_cost

    return result


def rank_commanders(
    collection: dict[str, int],
    cache: dict,
    prices: Optional[dict[str, float]] = None,
    sort_by: str = "card_score",
) -> list[dict]:
    """
    Score every cached commander and return them sorted best-first.

    sort_by: "card_score" or "cost_score" (cost_score requires prices).
    """
    results = []
    for commander in cache.get("commanders", []):
        deck_cards = commander.get("deck", [])
        if not deck_cards:
            continue

        result = score_deck(collection, deck_cards, prices=prices)
        result["name"]      = commander["name"]
        result["slug"]      = commander.get("slug", "")
        result["color_id"]  = commander.get("color_id", [])
        result["num_decks"] = commander.get("num_decks", 0)
        results.append(result)

    results.sort(key=lambda x: x.get(sort_by, 0.0), reverse=True)
    return results
