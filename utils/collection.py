"""
CSV collection parser.

Handles exports from Moxfield, Archidekt, TCGPlayer, Delver Lens,
and any plain CSV that has at minimum a card name column.
"""

import io
import pandas as pd
from typing import Union
from utils.scryfall import get_name_lookup, normalize

# Column name candidates, checked case-insensitively
NAME_COLUMNS = ["name", "card name", "card_name", "card", "title"]
QTY_COLUMNS  = ["quantity", "count", "qty", "amount", "tradelist count"]


def _find_column(df: pd.DataFrame, candidates: list[str]) -> str | None:
    col_lower = {col.lower(): col for col in df.columns}
    for candidate in candidates:
        if candidate in col_lower:
            return col_lower[candidate]
    return None


def parse_csv(file: Union[io.BytesIO, str]) -> dict[str, int]:
    """
    Parse a collection CSV and return {canonical_card_name: quantity}.

    Raises ValueError with a descriptive message if the file can't be parsed.
    """
    try:
        df = pd.read_csv(file)
    except Exception as e:
        raise ValueError(f"Could not read CSV file: {e}") from e

    if df.empty:
        raise ValueError("The uploaded CSV file is empty.")

    name_col = _find_column(df, NAME_COLUMNS)
    if name_col is None:
        raise ValueError(
            f"Could not find a card name column. "
            f"Columns in your file: {list(df.columns)}. "
            f"Expected one of: {NAME_COLUMNS}"
        )

    qty_col = _find_column(df, QTY_COLUMNS)

    lookup = get_name_lookup()
    collection: dict[str, int] = {}

    for _, row in df.iterrows():
        raw_name = str(row[name_col]).strip()
        if not raw_name or raw_name.lower() == "nan":
            continue

        canonical = normalize(raw_name, lookup)

        try:
            qty = int(row[qty_col]) if qty_col and pd.notna(row[qty_col]) else 1
        except (ValueError, TypeError):
            qty = 1

        collection[canonical] = collection.get(canonical, 0) + qty

    if not collection:
        raise ValueError("No cards found in the CSV after parsing.")

    return collection
