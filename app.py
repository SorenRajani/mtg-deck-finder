import pandas as pd
import streamlit as st

from utils.collection import parse_csv
from utils.edhrec import load_cache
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

# ── Filters ───────────────────────────────────────────────────────────────────

st.divider()
st.subheader("2. Filters")

col_a, col_b = st.columns(2)

with col_a:
    color_filter = st.multiselect(
        "Color identity (leave blank for all)",
        options=["W", "U", "B", "R", "G"],
        default=[],
        help="Only show commanders whose color identity contains ALL selected colors.",
    )

with col_b:
    top_n = st.slider("Results to display", min_value=5, max_value=100, value=20, step=5)

# ── Analysis ──────────────────────────────────────────────────────────────────

st.divider()
st.subheader("3. Results")

with st.spinner("Scoring all commanders…"):
    results = rank_commanders(collection, cache)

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
    rows.append({
        "Commander":      r["name"],
        "Colors":         colors,
        "% Owned":        round(r["score"] * 100, 1),
        "Owned / Total":  f"{r['owned']} / {r['total']}",
        "Missing":        r["total"] - r["owned"],
        "EDHREC Decks":   f"{r['num_decks']:,}",
    })

df = pd.DataFrame(rows)

st.dataframe(
    df,
    use_container_width=True,
    hide_index=True,
    column_config={
        "% Owned": st.column_config.ProgressColumn(
            "% Owned",
            min_value=0,
            max_value=100,
            format="%.1f%%",
        ),
    },
)

# Download results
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
    pct   = r["score"] * 100
    label = f"**{r['name']}** — {pct:.1f}% owned ({r['total'] - r['owned']} missing)"

    with st.expander(label):
        missing = r["missing"]
        if not missing:
            st.success("You own every card in this deck!")
        else:
            cols = st.columns(3)
            for i, card in enumerate(missing):
                cols[i % 3].write(f"• {card}")
