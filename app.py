import pandas as pd
import streamlit as st

from utils.collection import parse_csv
from utils.edhrec import load_cache
from utils.scryfall import get_price_lookup
from utils.similarity import rank_commanders

# ── Page config ──────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="MTG Deck Finder",
    page_icon="🃏",
    layout="wide",
)

# ── Header ────────────────────────────────────────────────────────────────────

st.title("🃏 MTG Deck Finder")
st.caption(
    "Upload your Magic: The Gathering collection to discover which "
    "EDH/Commander decks you're closest to completing."
)

# ── Cache check ───────────────────────────────────────────────────────────────

cache = load_cache()

if cache is None:
    st.error("EDHREC data cache not found. Run the one-time setup script first:")
    st.code("python scripts/fetch_commanders.py", language="bash")
    st.info(
        "This downloads the top 250 commanders and their average decklists from EDHREC (~3 min). "
        "Re-run it any time you want fresher data."
    )
    st.stop()

num_cached = len(cache.get("commanders", []))
st.success(f"EDHREC data loaded — {num_cached} commanders cached.")

# ── Collection upload ─────────────────────────────────────────────────────────

st.divider()
st.subheader("1. Upload Your Collection")
st.markdown(
    "Export your collection as CSV from **Moxfield**, **Archidekt**, **TCGPlayer**, or **Delver Lens**. "
    "Any CSV with at minimum a `Name` column works."
)

uploaded = st.file_uploader("Choose a CSV file", type=["csv"])

if not uploaded:
    st.stop()

# ── Parse collection ──────────────────────────────────────────────────────────

with st.spinner("Normalizing card names against Scryfall data…"):
    try:
        collection = parse_csv(uploaded)
    except ValueError as e:
        st.error(str(e))
        st.stop()

total_cards  = sum(collection.values())
unique_cards = len(collection)
st.success(f"Collection loaded: **{total_cards:,}** cards total, **{unique_cards:,}** unique.")

# ── Filters & sort ────────────────────────────────────────────────────────────

st.divider()
st.subheader("2. Filters")

col_a, col_b, col_c = st.columns(3)

with col_a:
    color_filter = st.multiselect(
        "Color identity (leave blank for all)",
        options=["W", "U", "B", "R", "G"],
        default=[],
        help="Only show commanders whose color identity contains ALL selected colors.",
    )

with col_b:
    top_n = st.slider("Results to display", min_value=5, max_value=100, value=20, step=5)

with col_c:
    sort_mode = st.radio(
        "Rank by",
        options=["% of cards owned", "% of cost owned"],
        help=(
            "Cards: fraction of distinct deck cards you own.\n"
            "Cost: fraction of the deck's total USD value you own."
        ),
    )

sort_by = "cost_score" if sort_mode == "% of cost owned" else "card_score"

# ── Load prices (only needed for cost ranking) ────────────────────────────────

prices = None
if sort_by == "cost_score":
    with st.spinner("Loading Scryfall price data…"):
        prices = get_price_lookup()

# ── Analysis ──────────────────────────────────────────────────────────────────

st.divider()
st.subheader("3. Results")

with st.spinner("Scoring all commanders…"):
    results = rank_commanders(collection, cache, prices=prices, sort_by=sort_by)

    if color_filter:
        required = set(color_filter)
        results = [r for r in results if required.issubset(set(r["color_id"]))]

if not results:
    st.warning("No commanders matched your filters.")
    st.stop()

shown = results[:top_n]

# Build display dataframe
rows = []
for r in shown:
    colors = "".join(r["color_id"]) if r["color_id"] else "C"
    row = {
        "Commander":     r["name"],
        "Colors":        colors,
        "% Cards Owned": round(r["card_score"] * 100, 1),
        "Cards":         f"{r['owned']} / {r['total']}",
        "Missing":       r["total"] - r["owned"],
        "EDHREC Decks":  f"{r['num_decks']:,}",
    }
    if prices is not None:
        row["% Cost Owned"] = round(r.get("cost_score", 0) * 100, 1)
        row["You Own ($)"]  = f"${r.get('owned_cost', 0):.2f}"
        row["Deck Cost ($)"] = f"${r.get('total_cost', 0):.2f}"
    rows.append(row)

df = pd.DataFrame(rows)

# Build column config — progress bar for whichever metric is active
col_config = {
    "% Cards Owned": st.column_config.ProgressColumn(
        "% Cards Owned", min_value=0, max_value=100, format="%.1f%%"
    ),
}
if prices is not None:
    col_config["% Cost Owned"] = st.column_config.ProgressColumn(
        "% Cost Owned", min_value=0, max_value=100, format="%.1f%%"
    )

st.dataframe(df, use_container_width=True, hide_index=True, column_config=col_config)

st.download_button(
    label="Download results as CSV",
    data=df.to_csv(index=False),
    file_name="deck_matches.csv",
    mime="text/csv",
)

# ── Missing card details ──────────────────────────────────────────────────────

st.divider()
st.subheader("Missing Cards by Commander")
st.caption("Expand any commander to see exactly which cards you need to complete their average deck.")

for r in shown[:10]:
    card_pct = r["card_score"] * 100
    label = f"**{r['name']}** — {card_pct:.1f}% cards owned ({r['total'] - r['owned']} missing)"
    if prices is not None:
        cost_pct = r.get("cost_score", 0) * 100
        label += f" · {cost_pct:.1f}% cost owned"

    with st.expander(label):
        missing = r["missing"]
        if not missing:
            st.success("You own every card in this deck!")
        elif prices is not None:
            # Sort missing cards by price descending so the most expensive gaps are first
            missing_with_price = [(c, prices.get(c, 0.0)) for c in missing]
            missing_with_price.sort(key=lambda x: x[1], reverse=True)
            cols = st.columns(3)
            for i, (card, price) in enumerate(missing_with_price):
                price_str = f"  ${price:.2f}" if price else ""
                cols[i % 3].write(f"• {card}{price_str}")
        else:
            cols = st.columns(3)
            for i, card in enumerate(missing):
                cols[i % 3].write(f"• {card}")
