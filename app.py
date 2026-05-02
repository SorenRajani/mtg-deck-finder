import streamlit as st
import streamlit.components.v1 as components
import pandas as pd

from utils.collection import parse_csv
from utils.edhrec import load_cache
from utils.scryfall import get_price_lookup, get_image_lookup
from utils.similarity import rank_commanders

# ── Page config ───────────────────────────────────────────────────────────────

st.set_page_config(page_title="MTG Deck Finder", page_icon="🃏", layout="wide")

st.title("🃏 MTG Deck Finder")
st.caption(
    "Upload your Magic: The Gathering collection to discover which "
    "EDH/Commander decks you're closest to completing."
)

# ── EDHREC cache check ────────────────────────────────────────────────────────

cache = load_cache()
if cache is None:
    st.error("EDHREC data cache not found. Run the one-time setup script first:")
    st.code("python scripts/fetch_commanders.py", language="bash")
    st.stop()

st.success(f"EDHREC data loaded — {len(cache.get('commanders', []))} commanders cached.")

# ── Scryfall lookups (prices + images) ───────────────────────────────────────

with st.spinner("Loading Scryfall price and image data…"):
    prices = get_price_lookup()
    images = get_image_lookup()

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

with st.spinner("Normalizing card names against Scryfall data…"):
    try:
        collection = parse_csv(uploaded)
    except ValueError as e:
        st.error(str(e))
        st.stop()

st.success(
    f"Collection loaded: **{sum(collection.values()):,}** cards total, "
    f"**{len(collection):,}** unique."
)

# ── Filters ───────────────────────────────────────────────────────────────────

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
    )

sort_by = "cost_score" if sort_mode == "% of cost owned" else "card_score"

# ── Scoring ───────────────────────────────────────────────────────────────────

st.divider()
st.subheader("3. Results")
st.caption("Click any row to open the Deck Inspector below.")

with st.spinner("Scoring all commanders…"):
    results = rank_commanders(collection, cache, prices=prices, sort_by=sort_by)
    if color_filter:
        required = set(color_filter)
        results = [r for r in results if required.issubset(set(r["color_id"]))]

if not results:
    st.warning("No commanders matched your filters.")
    st.stop()

shown = results[:top_n]

# ── Results table ─────────────────────────────────────────────────────────────

rows = []
for r in shown:
    row = {
        "Commander":     r["name"],
        "Colors":        "".join(r["color_id"]) or "C",
        "% Cards Owned": round(r["card_score"] * 100, 1),
        "Cards":         f"{r['owned']} / {r['total']}",
        "% Cost Owned":  round(r.get("cost_score", 0) * 100, 1),
        "You Own ($)":   f"${r.get('owned_cost', 0):.2f}",
        "Deck Cost ($)": f"${r.get('total_cost', 0):.2f}",
        "Missing":       r["total"] - r["owned"],
        "EDHREC Decks":  f"{r['num_decks']:,}",
    }
    rows.append(row)

df = pd.DataFrame(rows)

event = st.dataframe(
    df,
    use_container_width=True,
    hide_index=True,
    on_select="rerun",
    selection_mode="single-row",
    column_config={
        "% Cards Owned": st.column_config.ProgressColumn(
            "% Cards Owned", min_value=0, max_value=100, format="%.1f%%"
        ),
        "% Cost Owned": st.column_config.ProgressColumn(
            "% Cost Owned", min_value=0, max_value=100, format="%.1f%%"
        ),
    },
)

st.download_button(
    "Download results as CSV",
    data=df.to_csv(index=False),
    file_name="deck_matches.csv",
    mime="text/csv",
)

# ── Deck Inspector ────────────────────────────────────────────────────────────

selected_rows = event.selection.rows
if not selected_rows:
    st.stop()

result = shown[selected_rows[0]]

st.divider()
st.subheader(f"🔍 {result['name']}")

owned_cards   = result["owned_cards"]
missing_cards = result["missing"]

# Sort missing by price desc so the most expensive gaps appear first
missing_cards = sorted(missing_cards, key=lambda c: prices.get(c, 0.0), reverse=True)


def _chip(name: str, owned: bool) -> str:
    """Render a single card chip with hover image tooltip."""
    img  = images.get(name, "")
    price = prices.get(name, 0.0)
    price_html = f'<span class="price">${price:.2f}</span>' if price else ""
    img_attr   = f'data-img="{img}"' if img else ""
    cls = "owned" if owned else "missing"
    # Escape quotes in card name for HTML safety
    safe_name = name.replace('"', "&quot;").replace("'", "&#39;")
    return f'<span class="chip {cls}" {img_attr}>{safe_name} {price_html}</span>'


owned_html   = "\n".join(_chip(c, True)  for c in owned_cards)
missing_html = "\n".join(_chip(c, False) for c in missing_cards)

card_pct  = result["card_score"]  * 100
cost_pct  = result.get("cost_score", 0) * 100
own_cost  = result.get("owned_cost",  0)
tot_cost  = result.get("total_cost",  0)

html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
  background: transparent;
  padding: 4px 2px 16px;
  color: #e0e0e0;
}}

.stats {{
  display: flex;
  flex-wrap: wrap;
  gap: 20px;
  margin-bottom: 20px;
  font-size: 14px;
  color: #aaa;
}}
.stats strong {{ color: #fff; font-size: 15px; }}

.section {{
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.1em;
  margin: 18px 0 8px;
}}
.section.owned-label   {{ color: #66bb6a; }}
.section.missing-label {{ color: #ef5350; }}

.grid {{ display: flex; flex-wrap: wrap; gap: 5px; }}

.chip {{
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 11px;
  border-radius: 20px;
  font-size: 12.5px;
  cursor: default;
  white-space: nowrap;
  user-select: none;
}}
.chip.owned {{
  background: rgba(102,187,106,0.12);
  border: 1px solid rgba(102,187,106,0.28);
  color: #a5d6a7;
}}
.chip.missing {{
  background: rgba(239,83,80,0.12);
  border: 1px solid rgba(239,83,80,0.28);
  color: #ef9a9a;
}}
.price {{ font-size: 11px; opacity: 0.65; }}

#tip {{
  position: fixed;
  display: none;
  z-index: 9999;
  pointer-events: none;
  width: 200px;
  border-radius: 10px;
  overflow: hidden;
  box-shadow: 0 12px 40px rgba(0,0,0,0.85);
}}
#tip img {{ width: 100%; display: block; }}
</style>
</head>
<body>

<div class="stats">
  <span><strong>{result['owned']} / {result['total']}</strong> cards owned</span>
  <span><strong>{card_pct:.1f}%</strong> by card count</span>
  <span><strong>${own_cost:.2f} / ${tot_cost:.2f}</strong> deck value &nbsp;
    <strong>({cost_pct:.1f}%)</strong> by cost</span>
</div>

<div class="section owned-label">✓ Cards You Own ({len(owned_cards)})</div>
<div class="grid">{owned_html}</div>

<div class="section missing-label">✗ Cards You Need ({len(missing_cards)}) — sorted by price</div>
<div class="grid">{missing_html}</div>

<div id="tip"><img id="tip-img" src="" alt=""></div>

<script>
const tip    = document.getElementById('tip');
const tipImg = document.getElementById('tip-img');

document.querySelectorAll('.chip[data-img]').forEach(chip => {{
  chip.addEventListener('mouseenter', e => {{
    tipImg.src = chip.dataset.img;
    tip.style.display = 'block';
    position(e);
  }});
  chip.addEventListener('mousemove', position);
  chip.addEventListener('mouseleave', () => {{ tip.style.display = 'none'; }});
}});

function position(e) {{
  const W = 200, pad = 16;
  let x = e.clientX + pad;
  let y = e.clientY - 140;
  if (x + W > window.innerWidth)  x = e.clientX - W - pad;
  if (y < 4)                      y = 4;
  if (y + 280 > window.innerHeight) y = window.innerHeight - 284;
  tip.style.left = x + 'px';
  tip.style.top  = y + 'px';
}}
</script>
</body>
</html>"""

# Height estimate: stats(50) + owned section header(30) + owned rows + missing header(30) + missing rows + padding(40)
chips_per_row = 5
owned_rows   = max(1, -(-len(owned_cards)   // chips_per_row))  # ceiling div
missing_rows = max(1, -(-len(missing_cards) // chips_per_row))
height = 50 + 30 + owned_rows * 38 + 30 + missing_rows * 38 + 40
height = max(300, min(height, 1000))

components.html(html, height=height, scrolling=False)
