"""Shared UI helpers: styling, flash messages, signed-in user, sidebar."""
from __future__ import annotations

import streamlit as st

from core import auth, config, indents, masters
from core.sheets import SheetError, get_backend
from core.schema import role_name

ACCENT = "#0b63d6"   # 30 Nov: Glass look (was #0b57d0 Material, green #1c6b49 before)

# Filled in by app.py so pages can call st.switch_page(PAGES["indent"]).
PAGES: dict[str, object] = {}

_CSS = f"""
<style>
  /* Tabular numbers everywhere numbers line up */
  [data-testid="stMetricValue"], [data-testid="stDataFrame"], [data-testid="stTable"],
  .num {{ font-variant-numeric: tabular-nums; }}
  .block-container, [data-testid="stMainBlockContainer"] {{ padding-top: 3.6rem; padding-bottom: 3rem; }}
  .mt-strip {{ display:flex; flex-wrap:wrap; gap:.4rem 1.4rem; padding:.55rem .8rem;
      border:1px solid rgba(28,107,73,.25); border-radius:.5rem; background:rgba(28,107,73,.05);
      font-size:.92rem; }}
  .mt-strip b {{ color:{ACCENT}; font-weight:600; margin-right:.25rem; }}
  .mt-badge {{ display:inline-block; padding:.05rem .5rem; border-radius:1rem; font-size:.78rem;
      font-weight:600; border:1px solid currentColor; }}
  .mt-badge.sub {{ color:{ACCENT}; }}
  .mt-badge.frz {{ color:#8a5a00; }}
  .mt-badge.cnl {{ color:#b42318; }}
  .mt-muted {{ color: rgba(49,51,63,.6); font-size:.85rem; }}
  .mt-num {{ color: rgba(49,51,63,.45); font-size:.72rem; margin-right:.45rem; font-variant-numeric: tabular-nums; }}

  /* ---- Pill buttons (customers, stores, cities): dark "hovering" boxes ----
     Streamlit marks them data-variant="pills"; the chosen one has aria-checked="true". */
  button[data-variant="pills"] {{
      border-radius: 999px !important; padding: .42rem 1.05rem !important; min-height: 2.3rem;
      font-weight: 600 !important; letter-spacing: .1px;
      background: #1f2328 !important; color: #f1f4f7 !important; border: 1px solid #343a42 !important;
      box-shadow: 0 2px 6px rgba(15,23,42,.18); transition: transform .12s ease, box-shadow .12s ease;
  }}
  button[data-variant="pills"]:hover:not([aria-disabled="true"]):not(:disabled) {{
      transform: translateY(-2px); box-shadow: 0 8px 18px rgba(15,23,42,.28); border-color: #2f81f7 !important; }}
  button[data-variant="pills"][aria-checked="true"] {{
      background: #0d2c4f !important; color: #6cb6ff !important; border: 1px solid #2f81f7 !important;
      box-shadow: 0 0 0 2px rgba(47,129,247,.25), 0 4px 12px rgba(15,23,42,.25); }}
  button[data-variant="pills"] p, button[data-variant="pills"] span {{ color: inherit !important; }}
  button[data-variant="pills"]:disabled, button[data-variant="pills"][aria-disabled="true"] {{ opacity: .45; }}
  [role="radiogroup"]:has(> button[data-variant="pills"]) {{ gap: .55rem !important; flex-wrap: wrap; }}

  /* ---- Segmented control (delivery day): dark bar, lighter chosen segment ---- */
  [role="radiogroup"]:has(> button[data-variant="segmented_control"]) {{
      background: #1f2328; border-radius: 12px; padding: 4px; display: inline-flex; gap: 2px;
      box-shadow: 0 2px 8px rgba(15,23,42,.2); width: fit-content; }}
  button[data-variant="segmented_control"] {{
      border: none !important; border-radius: 9px !important; padding: .45rem 1.1rem !important;
      font-weight: 600 !important; background: transparent !important; color: #d0d7de !important; }}
  button[data-variant="segmented_control"]:hover {{ background: #2d333b !important; color: #fff !important; }}
  button[data-variant="segmented_control"][aria-checked="true"] {{ background: #5b636e !important; color: #fff !important; }}
  button[data-variant="segmented_control"] p, button[data-variant="segmented_control"] span {{ color: inherit !important; }}

  .mt-id {{ font-size:.82rem; white-space:nowrap; font-variant-numeric: tabular-nums; }}
  /* Upload PO button on Home: blue, next to the green Create indent */
  .st-key-home_po_btn button {{ background:#0d2c4f !important; border-color:#2f81f7 !important; color:#fff !important; }}
  .st-key-home_po_btn button:hover {{ background:#164a80 !important; }}

  /* delivery card */
  .st-key-mt_delivery_card {{ background: linear-gradient(180deg, rgba(28,107,73,.04), rgba(28,107,73,0));
      border-radius: 14px; }}

  /* ---- Home dashboard tiles ---- */
  .mt-tiles {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(118px, 1fr)); gap:10px; margin:.4rem 0 1rem; }}
  .mt-tile {{ background:#1f2328; color:#f1f4f7; border-radius:14px; padding:.8rem 1rem;
      box-shadow:0 2px 8px rgba(15,23,42,.18); }}
  .mt-tile .lbl {{ font-size:.8rem; color:#c9d1d9; font-weight:600; }}
  .mt-tile .val {{ font-size:1.55rem; font-weight:700; font-variant-numeric: tabular-nums; line-height:1.2; }}
  .mt-tile .sub {{ font-size:.78rem; color:#9da7b1; }}
  .mt-tile.good .val {{ color:#3fb950; }} .mt-tile.warn .val {{ color:#e3b341; }}
  .mt-tile.bad .val {{ color:#f85149; }} .mt-tile.info .val {{ color:#6cb6ff; }}
  .mt-cust {{ border:1px solid #e3e8e5; border-radius:14px; padding:.7rem .9rem; margin-bottom:.8rem;
      background:#fff; box-shadow:0 1px 4px rgba(15,23,42,.06); }}
  .mt-cust h4 {{ margin:0 0 .35rem 0; font-size:1rem; }}
  .mt-chip {{ display:inline-block; border-radius:999px; padding:.2rem .65rem; margin:.15rem .25rem .15rem 0;
      font-size:.8rem; font-weight:600; border:1px solid transparent; }}
  .mt-chip.none {{ background:#f2f4f7; color:#57606a; border-color:#d0d7de; }}
  .mt-chip.open {{ background:#fff8c5; color:#7d4e00; border-color:#e3b341; }}
  .mt-chip.done {{ background:#dafbe1; color:#116329; border-color:#4ac26b; }}
  .mt-chip.cnl  {{ background:#ffebe9; color:#a40e26; border-color:#ff8182; text-decoration: line-through; }}
  .mt-bar {{ height:8px; border-radius:6px; background:#e9edf0; overflow:hidden; display:flex; }}
  .mt-bar span {{ display:block; height:100%; }}
  /* ---- Home: one compact row per customer ---- */
  .mt-crow {{ display:flex; align-items:center; gap:.8rem; flex-wrap:wrap; padding:.5rem .8rem;
             border:1px solid #e3e8e5; border-left:5px solid #e3b341; border-radius:10px; margin:.35rem 0;
             background:#fff; }}
  .mt-crow.done {{ border-left-color:#2da44e; }}
  .mt-crow .who {{ min-width:190px; }}
  .mt-crow .cnt {{ font-size:.85rem; color:#57606a; min-width:120px; }}
  .mt-crow .cnt .g {{ color:#1a7f37; font-weight:600; }} .mt-crow .cnt .y {{ color:#9a6700; font-weight:600; }}
  .mt-crow .chips {{ flex:1; }}
  .mt-legend {{ margin:.2rem 0 .1rem; }}

  /* ---- Home: one line per customer ---- */
  .mt-line {{ display:flex; align-items:center; gap:.6rem; padding:.45rem .7rem; margin:0 0 .35rem;
             border:1px solid #e3e8e5; border-left:5px solid #e3b341; border-radius:10px; background:#fff;
             white-space:nowrap; min-height:38px; }}
  .mt-line.done {{ border-left-color:#2da44e; }}
  .mt-line .nm {{ flex:1; min-width:0; overflow:hidden; text-overflow:ellipsis; }}
  .mt-line .ct {{ color:#6e7781; font-size:.85rem; }}
  .mt-line .cnt {{ color:#57606a; font-size:.82rem; font-variant-numeric:tabular-nums; }}
  .mt-line .st {{ border-radius:999px; padding:.15rem .6rem; font-size:.8rem; font-weight:600; }}
  .mt-line .st.done {{ background:#dafbe1; color:#116329; border:1px solid #4ac26b; }}
  .mt-line .st.open {{ background:#fff8c5; color:#7d4e00; border:1px solid #d4a72c; }}
  .mt-tiles.k3 {{ grid-template-columns: repeat(3, minmax(0, 1fr)); margin-bottom:.5rem; }}
  .mt-h {{ font-size:1.4rem; font-weight:700; line-height:1.15; white-space:nowrap; }}
  .mt-h span {{ display:block; font-size:.78rem; font-weight:400; color:#6e7781; margin-top:2px; }}
  .st-key-mtbar_home {{ margin-bottom:.35rem; }}
  .st-key-mtbar_home [data-testid="stButtonGroup"] {{ margin:0; }}
  .st-key-mtbar_home [role="radiogroup"]:has(> button[data-variant="segmented_control"]) {{ overflow:visible; }}
  .st-key-mtbar_home button[data-variant="segmented_control"] {{ white-space:nowrap; padding:.42rem .8rem !important; }}
  .st-key-mtbar_home .stButton button {{ min-height:2.6rem; }}
  .mt-bar {{ margin:.1rem 0 .7rem !important; }}

  /* ---- cards (Home "Indents to act on", Upload PO, items on phone) ---- */
  [class*="st-key-mtcard"] {{ border-radius:14px !important; }}
  .mt-card-head {{ font-size:1rem; line-height:1.4; margin-bottom:.15rem; }}
  .mt-card-head .mt-badge, .mt-card-head span[class*="badge"] {{ margin-left:.3rem; }}
  [class*="st-key-mtcard"] [data-testid="stHorizontalBlock"] {{ flex-wrap:nowrap !important; gap:.5rem; }}
  [class*="st-key-mtcard"] [data-testid="stColumn"] {{ min-width:0 !important; flex:1 1 0 !important; width:auto !important; }}
  [class*="st-key-mtmob"] {{ display:none !important; }}

  /* ---- phones ---- */
  @media (max-width: 640px) {{
    .block-container, [data-testid="stMainBlockContainer"] {{ padding:3.4rem .7rem 3rem !important; }}
    h3 {{ font-size:1.35rem !important; }}
    .mt-tiles {{ grid-template-columns: repeat(2, minmax(0, 1fr)); gap:8px; }}
    .mt-tile {{ padding:.6rem .75rem; border-radius:12px; }}
    .mt-tile .val {{ font-size:1.3rem; }}
    .mt-tile .sub {{ font-size:.72rem; }}
    .mt-tile:last-child:nth-child(odd) {{ grid-column: span 2; }}
    .mt-tiles.k3 {{ grid-template-columns: repeat(3, minmax(0, 1fr)); gap:6px; }}
    .mt-tiles.k3 .mt-tile {{ grid-column:auto; padding:.45rem .55rem; }}
    .mt-tiles.k3 .mt-tile .lbl {{ font-size:.72rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
    .mt-tiles.k3 .mt-tile .val {{ font-size:1.2rem; }}
    .mt-tiles.k3 .mt-tile .sub {{ display:none; }}
    /* Home title row: title on its own line, the two buttons side by side under it */
    .st-key-mtbar_home [data-testid="stHorizontalBlock"] {{ flex-wrap:wrap !important; gap:.4rem !important; }}
    .st-key-mtbar_home [data-testid="stColumn"]:nth-child(-n+2) {{ flex:1 1 100% !important; min-width:100% !important; }}
    .st-key-mtbar_home [data-testid="stColumn"]:first-child {{ padding-bottom:.6rem; }}
    .st-key-mtbar_home {{ margin-bottom:0; }}
    .mt-h {{ font-size:1.3rem; display:block; margin-bottom:.15rem; }}
    .mt-h span {{ display:inline; margin-left:.35rem; }}
    .st-key-mtbar_home [data-testid="stColumn"]:nth-child(n+3) {{ flex:1 1 0 !important; min-width:0 !important; width:auto !important; }}
    .mt-line {{ padding:.4rem .55rem; gap:.4rem; }}
    .mt-line .cnt {{ display:none; }}
    button[data-variant="pills"] {{ padding:.35rem .8rem !important; min-height:2.1rem; font-size:.9rem; }}
    [role="radiogroup"]:has(> button[data-variant="segmented_control"]) {{ max-width:100%; overflow-x:auto; }}
    button[data-variant="segmented_control"] {{ padding:.4rem .75rem !important; white-space:nowrap; }}
    .mt-cust {{ padding:.6rem .7rem; }}
    .mt-chip {{ font-size:.78rem; }}
    [class*="st-key-mtdesk"] {{ display:none !important; }}
    [class*="st-key-mtmob"] {{ display:block !important; }}
    [data-testid="stTabs"] button[role="tab"] {{ padding:.4rem .5rem; font-size:.9rem; }}
  }}
</style>
"""


# 30 Nov (user): the "Glass" redesign (preview canvas section "Glass redesign"). Styling of every page:
# soft colour wash behind, floating frosted menu, white glass cards, blue pill buttons. Revert point on
# GitHub: branch trial-before-glass-redesign.
_THEME_CSS = """
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
  :root { --gl-on:#0e1726; --gl-ov:#485468; --gl-out:#9aa7ba; --gl-olv:#d5dde8; --gl-p:#0b63d6;
      --gl-line:rgba(14,23,38,.08); --gl-hov:rgba(11,99,214,.06); --gl-tn:#ffffff;
      --gl-b:#e3e8f0; --gl-card:#ffffff; --gl-sh:0 10px 30px rgba(40,60,100,.1);
      --gl-blur:blur(22px) saturate(1.8); --gl-font:-apple-system,BlinkMacSystemFont,'SF Pro Text','Inter','Segoe UI',system-ui,sans-serif; }

  /* ---- page: plain white (30 Nov evening, user: no colours behind, like the old live app) ---- */
  .stApp { background: #ffffff !important; color: var(--gl-on); }
  @media (min-width: 641px) { .st-key-home_top_btns { margin-top: -3.9rem; margin-bottom: .6rem; } }
  [data-testid="stAppViewContainer"], [data-testid="stHeader"], [data-testid="stMain"], [data-testid="stBottom"] > div { background: transparent !important; }
  .block-container, [data-testid="stMainBlockContainer"] { background: transparent; padding-top: 2.2rem; max-width: 1400px; }
  .stApp, .stApp button, .stApp input, .stApp textarea, [data-testid="stMarkdownContainer"],
  [data-testid="stWidgetLabel"] p, .stApp h1, .stApp h2, .stApp h3, .stApp h4 { font-family: var(--gl-font); }
  .stApp h1 { font-size: 2rem !important; font-weight: 600 !important; letter-spacing: -.01em; line-height: 1.15; padding: 0 !important; }
  .stApp h3 { font-weight: 600 !important; letter-spacing: -.01em; }
  .stApp h4 { font-weight: 600 !important; }
  .mt-muted, [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] * { color: var(--gl-ov) !important; opacity: 1 !important; }
  a { color: var(--gl-p); }

  /* ---- side menu: one floating frosted panel ---- */
  section[data-testid="stSidebar"] { background: transparent !important; border-right: 0 !important; }
  section[data-testid="stSidebar"] > div { background: transparent !important; }
  [data-testid="stSidebarContent"] { position: relative; margin: 12px; border-radius: 28px; height: calc(100% - 24px);
      background: #ffffff !important; border: 1px solid var(--gl-b);
      -webkit-backdrop-filter: var(--gl-blur); backdrop-filter: var(--gl-blur);
      box-shadow: 0 10px 30px rgba(40,60,100,.14), inset 0 1px 0 rgba(255,255,255,.95); }
  [data-testid="stSidebarNav"] { margin-top: 5rem; }
  [data-testid="stSidebarNav"] a { border-radius: 999px; padding-left: .75rem; }
  [data-testid="stSidebarNav"] a:hover { background: var(--gl-hov) !important; }
  [data-testid="stSidebarNav"] a[aria-current="page"] { background: rgba(255,255,255,.92) !important;
      box-shadow: 0 2px 10px rgba(40,60,100,.14), inset 0 1px 0 #fff; }
  [data-testid="stSidebarNav"] a[aria-current="page"] span { color: var(--gl-on) !important; font-weight: 600; }
  [data-testid="stNavSectionHeader"], [data-testid="stNavSectionHeader"] * { color: var(--gl-ov) !important; font-weight: 600 !important; }
  /* 1 Dec (user): the brand on its own line, clear space before the Create indent button; no visible scrollbar */
  .st-key-sb_top { position: absolute; top: 1.05rem; left: 1rem; width: calc(100% - 2rem) !important; z-index: 3;
      display: flex !important; flex-direction: column; gap: .9rem !important; }
  .st-key-sb_top > div { margin: 0 !important; }
  .st-key-sb_top .gl-brand { min-height: 36px; padding-left: 2px; margin-bottom: .8rem; }
  section[data-testid="stSidebar"], section[data-testid="stSidebar"] > div, [data-testid="stSidebarContent"],
  [data-testid="stSidebarContent"] > div { scrollbar-width: none !important; -ms-overflow-style: none; }
  section[data-testid="stSidebar"]::-webkit-scrollbar, section[data-testid="stSidebar"] > div::-webkit-scrollbar,
  [data-testid="stSidebarContent"]::-webkit-scrollbar, [data-testid="stSidebarContent"] > div::-webkit-scrollbar {
      display: none !important; width: 0 !important; height: 0 !important; }
  .st-key-sb_top .stButton, .st-key-sb_top .stButton button { width: 100% !important; max-width: 100%; box-sizing: border-box; }
  [data-testid="stSidebarHeader"] { justify-content: flex-end; }
  .gl-brand { display: flex; align-items: center; gap: 10px; font-size: 19px; font-weight: 700; color: var(--gl-on); }
  .gl-brand i { width: 32px; height: 32px; border-radius: 30%; background: var(--gl-p); display: flex; align-items: center;
      justify-content: center; font-style: normal; font-size: 16px; }
  .gl-me { display: flex; align-items: center; gap: 10px; border-top: 1px solid var(--gl-line); padding-top: 12px; }
  .gl-me b { font-weight: 600; } .gl-me span.r { display: block; font-size: 12.5px; color: var(--gl-ov); }
  .gl-av { flex: 0 0 36px; width: 36px; height: 36px; border-radius: 50%; background: #d3e3fd; color: #041e49;
      display: inline-flex; align-items: center; justify-content: center; font-weight: 600; }
  [data-testid="stSidebarUserContent"] .stButton button, [data-testid="stSidebarUserContent"] [data-testid="stLinkButton"] a {
      min-height: 2.1rem; padding: .2rem .7rem; font-size: .86rem; }

  /* ---- buttons: pills, blue filled for the main action, white glass for the rest ---- */
  .stButton button, .stDownloadButton button, .stFormSubmitButton button, [data-testid="stLinkButton"] a,
  [data-testid="stPopover"] button {
      border-radius: 999px !important; font-weight: 600 !important; min-height: 2.5rem;
      transition: transform .4s cubic-bezier(.34,1.56,.64,1), box-shadow .2s ease, background .2s ease; }
  .stButton button:disabled, .stDownloadButton button:disabled, .stFormSubmitButton button:disabled {
      opacity: .45; box-shadow: none !important; cursor: not-allowed; }
  .gl-steps { margin: .1rem 0 .5rem; }
  .stButton button:active, .stDownloadButton button:active, .stFormSubmitButton button:active { transform: scale(.95); }
  [data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {
      background: var(--gl-p) !important; border-color: var(--gl-p) !important; color: #fff !important;
      box-shadow: 0 6px 16px rgba(11,99,214,.25); }
  [data-testid="stBaseButton-primary"] *, [data-testid="stBaseButton-primaryFormSubmit"] * { color: #fff !important; }
  [data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-secondaryFormSubmit"], [data-testid="stPopover"] button,
  .stDownloadButton button, [data-testid="stLinkButton"] a {
      background: rgba(255,255,255,.85) !important; border: 1px solid var(--gl-olv) !important; color: var(--gl-on) !important; }
  [data-testid="stBaseButton-secondary"] *, .stDownloadButton button *, [data-testid="stLinkButton"] a * { color: var(--gl-on) !important; }
  [data-testid="stBaseButton-secondary"]:hover, .stDownloadButton button:hover { border-color: var(--gl-out) !important;
      box-shadow: 0 4px 14px rgba(40,60,100,.12); }
  [data-testid="stBaseButton-tertiary"], [data-testid="stBaseButton-tertiary"] * { color: var(--gl-p) !important; font-weight: 600 !important; }
  .st-key-home_po_btn button { background: rgba(255,255,255,.85) !important; border: 1px solid var(--gl-olv) !important; }
  .st-key-home_po_btn button, .st-key-home_po_btn button * { color: var(--gl-on) !important; }

  /* ---- chips (customers, stores, cities, filters): glass pills, blue when chosen ---- */
  button[data-variant="pills"] { background: var(--gl-tn) !important; color: var(--gl-on) !important;
      border: 1px solid var(--gl-b) !important; border-radius: 999px !important; font-weight: 500 !important;
      -webkit-backdrop-filter: var(--gl-blur); backdrop-filter: var(--gl-blur);
      box-shadow: 0 4px 14px rgba(40,60,100,.1), inset 0 1px 0 rgba(255,255,255,.9) !important; min-height: 2.15rem; }
  button[data-variant="pills"]:hover:not([aria-disabled="true"]):not(:disabled):not([aria-checked="true"]) { transform: translateY(-1px);
      border-color: var(--gl-b) !important; background: rgba(255,255,255,.8) !important; }
  button[data-variant="pills"][aria-checked="true"] { background: var(--gl-p) !important; color: #fff !important;
      border-color: var(--gl-p) !important; box-shadow: 0 6px 16px rgba(11,99,214,.25) !important; }

  /* ---- switches (day, view): glass track, white chosen part ---- */
  [role="radiogroup"]:has(> button[data-variant="segmented_control"]) { background: var(--gl-tn); border: 1px solid var(--gl-b);
      border-radius: 22px; padding: 3px; gap: 2px; -webkit-backdrop-filter: var(--gl-blur); backdrop-filter: var(--gl-blur);
      box-shadow: 0 4px 14px rgba(40,60,100,.1), inset 0 1px 0 rgba(255,255,255,.9); flex-wrap: wrap; }
  button[data-variant="segmented_control"] { border-radius: 999px !important; color: var(--gl-ov) !important; font-weight: 500 !important;
      background: transparent !important; border: 0 !important; }
  button[data-variant="segmented_control"]:hover { background: rgba(255,255,255,.5) !important; color: var(--gl-on) !important; }
  button[data-variant="segmented_control"][aria-checked="true"] { background: #fff !important; color: var(--gl-on) !important;
      box-shadow: 0 2px 10px rgba(40,60,100,.14); }

  /* ---- tiles: frosted, tinted by meaning ---- */
  .mt-tile, .mt-tile.info, .mt-tile.good, .mt-tile.warn, .mt-tile.bad { border-radius: 16px; padding: 14px 18px;
      background: rgba(255,255,255,.55); color: var(--gl-on); border: 1px solid var(--gl-b);
      -webkit-backdrop-filter: var(--gl-blur); backdrop-filter: var(--gl-blur);
      box-shadow: 0 4px 14px rgba(40,60,100,.1), inset 0 1px 0 rgba(255,255,255,.9); }
  .mt-tile.info { background: rgba(221,233,251,.72); color: #123a80; } .mt-tile.good { background: rgba(220,243,229,.72); color: #0b5a3c; }
  .mt-tile.warn { background: rgba(253,235,203,.72); color: #7a4400; } .mt-tile.bad { background: rgba(253,226,225,.75); color: #8a1c1c; }
  .mt-tile .lbl, .mt-tile .sub { color: inherit !important; opacity: .9; font-weight: 600; }
  .mt-tile .val, .mt-tile.good .val, .mt-tile.warn .val, .mt-tile.bad .val, .mt-tile.info .val { color: inherit !important;
      font-size: 2rem; font-weight: 700; letter-spacing: -.02em; }

  /* ---- cards: white glass with a soft shadow (common.card and the old card boxes) ---- */
  [class*="st-key-glc_"], [class*="st-key-mtcard"], [class*="st-key-mi_card_"], .st-key-mt_delivery_card, .mt-cust,
  [data-testid="stForm"], [data-testid="stExpander"] details {
      background: var(--gl-card) !important; border: 1px solid var(--gl-b) !important; border-radius: 22px !important;
      box-shadow: var(--gl-sh) !important; }
  [class*="st-key-glc_"] { padding: 18px 20px !important; gap: .7rem; }
  [class*="st-key-glc_"] [class*="st-key-glc_"] { box-shadow: none !important; border-color: var(--gl-line) !important; background: #fff !important; }
  [class*="st-key-mi_card_"], [class*="st-key-mtcard"] { padding: 4px 6px; }
  [class*="st-key-glc_"] [data-testid="stForm"], [class*="st-key-glc_"] [data-testid="stExpander"] details {
      background: transparent !important; box-shadow: none !important; border: 0 !important; padding: 0 !important; }
  [data-testid="stSidebar"] [data-testid="stForm"], [data-testid="stSidebar"] [data-testid="stExpander"] details {
      background: transparent !important; box-shadow: none !important; border-color: var(--gl-line) !important; border-radius: 14px !important; }

  /* ---- list rows, chips and small labels ---- */
  .gl-list { display: flex; flex-direction: column; }
  .gl-li { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; min-height: 54px; padding: 8px 4px;
      border-bottom: 1px solid var(--gl-line); }
  .gl-li:last-child { border-bottom: 0; }
  .gl-li .who { flex: 1 1 200px; min-width: 0; } .gl-li .who b { font-weight: 600; }
  .gl-li .d, .gl-d { font-size: 13.5px; color: var(--gl-ov); }
  .gl-li .meta { font-size: 13.5px; color: var(--gl-ov); white-space: nowrap; font-variant-numeric: tabular-nums; }
  .gl-chip, .mt-line .st, .mt-chip { display: inline-block; padding: 3px 10px; border-radius: 8px; font-size: 12.5px; font-weight: 600;
      white-space: nowrap; border: 0 !important; }
  .gl-chip.ok, .mt-line .st.done, .mt-chip.done { background: #c4eed0; color: #072711; }
  .gl-chip.wt, .mt-line .st.open, .mt-chip.open { background: #ffdf99; color: #3d2e00; }
  .gl-chip.nt, .mt-chip.none { background: #e9eef6; color: #444746; }
  .gl-chip.bad, .mt-chip.cnl { background: #f9dedc; color: #601410; }
  .gl-chip.org { background: #ffe1c2; color: #5a2e00; } .gl-chip.info { background: #e8f0fe; color: #174ea6; }
  .gl-sum { font-size: 12.5px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; color: var(--gl-ov); }
  .gl-kv { display: flex; justify-content: space-between; gap: 12px; font-size: 14.5px; padding: 8px 0; border-bottom: 1px solid var(--gl-line); }
  .gl-kv:last-child { border-bottom: 0; } .gl-kv span:first-child { color: var(--gl-ov); } .gl-kv span:last-child { text-align: right; }
  .gl-big { font-size: 2.4rem; font-weight: 700; letter-spacing: -.02em; line-height: 1.05; }
  .gl-ring { flex: 0 0 84px; width: 84px; height: 84px; border-radius: 50%; display: flex; align-items: center; justify-content: center; }
  .gl-ring div { width: 64px; height: 64px; border-radius: 50%; background: #fff; display: flex; align-items: center;
      justify-content: center; font-weight: 700; font-size: 18px; }
  .gl-row { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 18px; }
  .gl-bar { height: 6px; border-radius: 3px; background: var(--gl-line); overflow: hidden; } .gl-bar div { height: 6px; }
  .gl-split { display: flex; height: 12px; border-radius: 6px; overflow: hidden; background: var(--gl-line); } .gl-split div { height: 12px; }
  .gl-leg { display: flex; flex-wrap: wrap; gap: 12px; font-size: 13px; color: var(--gl-ov); }
  .gl-leg i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 5px; vertical-align: -1px; }
  .gl-tl { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; font-size: 13px; }
  .gl-tl span { padding: 3px 9px; border-radius: 999px; background: #eef2f8; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .gl-tl .u { background: #e6f4ea; color: #137333; font-weight: 700; } .gl-tl .d { background: #fce8e6; color: #c5221f; font-weight: 700; }
  .gl-tl .y { background: #fff3cd; color: #7a5200; font-weight: 700; } .gl-tl .p { background: #e8f0fe; color: #174ea6; font-weight: 700; }
  .gl-pipe { display: flex; align-items: flex-start; overflow-x: auto; padding: 2px 0; }
  .gl-pp { display: flex; flex-direction: column; align-items: center; gap: 4px; min-width: 70px; font-size: 11.5px; color: var(--gl-ov); text-align: center; }
  .gl-pp i { width: 22px; height: 22px; border-radius: 50%; border: 2px solid #c9d2df; box-sizing: border-box; display: flex;
      align-items: center; justify-content: center; font-style: normal; font-size: 12px; background: #fff; }
  .gl-pp.y i { background: #1a8f5a; border-color: #1a8f5a; color: #fff; } .gl-pp.n i { border-color: #e0a63a; background: #fff6e0; }
  .gl-pl { flex: 1 1 auto; height: 2px; min-width: 14px; background: #c9d2df; margin-top: 10px; } .gl-pl.y { background: #1a8f5a; }
  .gl-steps { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .gl-st { display: inline-flex; align-items: center; gap: 8px; height: 36px; padding: 0 14px 0 6px; border-radius: 999px; font-size: 14px;
      font-weight: 600; background: var(--gl-tn); border: 1px solid var(--gl-b); color: var(--gl-ov); }
  .gl-st b { width: 24px; height: 24px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center;
      font-size: 12.5px; background: rgba(14,23,38,.08); color: var(--gl-on); }
  .gl-st.done b { background: #1a8f5a; color: #fff; } .gl-st.on { background: var(--gl-p); border-color: var(--gl-p); color: #fff; }
  .gl-st.on b { background: #fff; color: var(--gl-p); }
  .gl-sep { width: 22px; height: 2px; background: var(--gl-olv); border-radius: 1px; }
  .gl-name b { font-weight: 600; } .gl-name .d { font-size: 13px; color: var(--gl-ov); }

  /* All indents / Upload PO lists: the opened row */
  [class*="st-key-mirow_"], [class*="st-key-porow_"] { border-bottom: 1px solid var(--gl-line); padding: 6px 8px; border-radius: 12px; }
  [class*="st-key-mirow_on_"], [class*="st-key-porow_on_"] { background: rgba(11,99,214,.08); box-shadow: inset 3px 0 0 var(--gl-p); }

  /* old home / card bits in the new colours */
  .mt-line, .mt-crow { border: 0; border-bottom: 1px solid var(--gl-line); border-radius: 0; background: transparent; box-shadow: none; }
  .mt-strip { border: 1px solid var(--gl-line); background: rgba(255,255,255,.6); border-radius: 14px; }
  .mt-strip b { color: var(--gl-ov); font-weight: 600; }
  .mt-bar { background: var(--gl-line); }
  .mt-badge { border-radius: 8px; border: 0; padding: 3px 10px; font-size: 12.5px; }
  .mt-badge.sub { background: #ffdf99; color: #3d2e00; } .mt-badge.frz { background: #c4eed0; color: #072711; }
  .mt-badge.cnl { background: #f9dedc; color: #601410; }

  /* ---- search on top of every page ---- */
  .st-key-gl_search [data-testid="stTextInputRootElement"], .st-key-gl_search [data-baseweb="base-input"] { border-radius: 999px !important; }
  .st-key-gl_search [data-baseweb="input"] { border-radius: 999px !important; height: 46px; background: var(--gl-tn) !important;
      border: 1px solid var(--gl-b) !important; -webkit-backdrop-filter: var(--gl-blur); backdrop-filter: var(--gl-blur);
      box-shadow: 0 4px 14px rgba(40,60,100,.1), inset 0 1px 0 rgba(255,255,255,.9); padding-left: .6rem; }
  .st-key-gl_search [data-baseweb="input"] > div, .st-key-gl_search input { background: transparent !important; }

  /* ---- Streamlit's own boxes ---- */
  [data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"], [data-testid="stNumberInputContainer"] {
      border-radius: 12px !important; border-color: var(--gl-olv) !important; background: #fff; }
  [data-testid="stDataFrame"], [data-testid="stTable"] { border-radius: 12px; overflow: hidden; background: #fff; }
  [data-testid="stAlert"] { border-radius: 14px; }
  [data-testid="stFileUploaderDropzone"] { border-radius: 14px; background: #f5f7fa; border: 1px dashed var(--gl-out); }
  [data-testid="stDialog"] div[role="dialog"] { border-radius: 28px; }
  [data-testid="stTabs"] button[role="tab"][aria-selected="true"] p { color: var(--gl-p); font-weight: 600; }
  [data-testid="stTabs"] [data-baseweb="tab-highlight"] { background: var(--gl-p); }

  /* tables the app draws itself (hourly tracker, st.table) */
  .stApp table.tk, .stApp [data-testid="stTable"] table { font-size: 14px; border-collapse: collapse; background: #fff; }
  .stApp table.tk th, .stApp [data-testid="stTable"] th { font-weight: 600; color: var(--gl-ov); background: #fff;
      padding: 9px 10px; border: 0; border-bottom: 1px solid var(--gl-line); }
  .stApp table.tk td, .stApp [data-testid="stTable"] td { padding: 9px 10px; border: 0; border-bottom: 1px solid var(--gl-line); }
  .stApp table.tk tr:hover td, .stApp [data-testid="stTable"] tr:hover td { background: var(--gl-hov); }

  @media (max-width: 640px) {
    [data-testid="stSidebarContent"] { margin: 8px; }
    .block-container, [data-testid="stMainBlockContainer"] { padding-top: 3.2rem !important; }
    .stApp h1 { font-size: 1.6rem !important; }
  }
  @media (prefers-reduced-motion: reduce) { .stButton button, button[data-variant="pills"] { transition: none !important; } }
</style>
"""


# 27 Nov (user): the GitHub / Fork buttons Streamlit shows on top are for Creators only.
_NO_GITHUB = ("<style>[data-testid='stToolbarActions'], [data-testid='stToolbarActionButton'], "
              ".stToolbarActions, .stAppToolbar a[href*='github.com'] {display: none !important;}</style>")
_GITHUB_OK = ("<style>[data-testid='stToolbarActions'], .stToolbarActions {display: flex !important;} "
              "[data-testid='stToolbarActionButton'], .stAppToolbar a[href*='github.com'] "
              "{display: inline-flex !important;}</style>")


def inject_css() -> None:
    st.markdown(_CSS + _THEME_CSS + _NO_GITHUB, unsafe_allow_html=True)


def numbered(df):
    """An item number (#) as the first column (core.production_calc.numbered)."""
    from core.production_calc import numbered as _n
    return _n(df)


def num_label(n: int, text: str) -> str:
    """Small muted item number before a name: '1  Apple'."""
    from html import escape
    return f"<span class='mt-num'>{n}</span>{escape(str(text))}"


def hide_nav_links(paths: list[str]) -> None:
    """Hide the sidebar entries of the redirect-only pages (old addresses, /signin)."""
    if not paths:
        return
    sel = ", ".join(f'[data-testid="stSidebarNav"] li:has(a[href$="/{p}"])' for p in paths)
    st.html(f"<style>{sel} {{display: none !important;}}</style>")


def connection_banner() -> None:
    """Loud warning on every page when the app is not using the Google Sheet."""
    if get_backend().mode == "gsheets":
        return
    from core.sheets import CONNECT_ERROR

    reason = CONNECT_ERROR["reason"] or config.google_status()[1]
    names = config.secret_names()
    found = ("Secrets the app can see: " + ", ".join(f"`{n}`" for n in names) + "."
             if names else "The app sees **no secrets at all** (the Secrets box is empty or not saved).")
    st.error("**Not connected to the Google Sheet.** The app is showing built-in test data and "
             "nothing is saved to your sheet. " + (reason or "")
             + " Fix it in Streamlit Cloud → Manage app → Settings → Secrets, then Reboot app.\n\n"
             + found, icon="⚠️")


def badge(status: str) -> str:
    cls = {"Frozen": "frz", "Locked": "frz", "Cancelled": "cnl"}.get(status, "sub")
    return f'<span class="mt-badge {cls}">{status}</span>'


# ---------------------------------------------------------------- flash

def flash(kind: str, text: str) -> None:
    """Queue a message shown at the top of the next page render."""
    st.session_state.setdefault("_flash", []).append((kind, text))


def day_input(box, key: str, label: str = "Date"):
    """Date picker of the Option 2 pages. 27 Nov (user): the date chosen on one page is the date the next
    page opens on (Pre-Production Actual -> Production Detail Process -> Summary -> Dispatch -> Returns),
    so back-dated entry does not fall back to today. A new sign-in starts on today."""
    from core import config
    if key not in st.session_state:
        st.session_state[key] = st.session_state.get("o2_day") or config.now_ist().date()
    day = box.date_input(label, key=key, format="DD/MM/YYYY")
    st.session_state["o2_day"] = day
    return day


def show_flash() -> None:
    for kind, text in st.session_state.pop("_flash", []):
        getattr(st, kind, st.info)(text)


# ---------------------------------------------------------------- user

COOKIE = "mt_indent_session"


LS_KEY = "mt_indent_session"
QP = "s"   # one-time query parameter used to hand the stored sign-in to the server


def _set_cookie(value: str, max_age: int) -> None:
    """Remember (or forget, with max_age=0) the sign-in in this browser: a
    cookie, plus localStorage because some hosts (Streamlit Cloud) do not pass
    browser cookies through to the app."""
    import json
    st.html(
        "<script>(function(){"
        f"const v={json.dumps(value)}, age={int(max_age)};"
        f"document.cookie={json.dumps(COOKIE + '=')}+v+'; path=/; max-age='+age+'; SameSite=Lax'"
        "+(location.protocol==='https:'?'; Secure':'');"
        f"try{{ if(v && age>0) localStorage.setItem({json.dumps(LS_KEY)}, JSON.stringify({{t:v, exp:Date.now()+age*1000}}));"
        f" else localStorage.removeItem({json.dumps(LS_KEY)}); }}catch(e){{}}"
        "})();</script>",
        unsafe_allow_javascript=True, width=1)


def restore_login_script() -> None:
    """On the sign-in page: if this browser holds a stored sign-in, reload once
    with it in the URL so the server can sign the user back in."""
    if st.session_state.get("_cookie_rejected"):
        return
    import json
    st.html(
        "<script>(function(){try{"
        f"const raw=localStorage.getItem({json.dumps(LS_KEY)}); if(!raw) return;"
        "const o=JSON.parse(raw); if(!o.t || !o.exp || o.exp < Date.now()){"
        f"localStorage.removeItem({json.dumps(LS_KEY)}); return;}}"
        f"const u=new URL(window.location.href); if(u.searchParams.has({json.dumps(QP)})) return;"
        f"u.searchParams.set({json.dumps(QP)}, o.t); window.location.replace(u.toString());"
        "}catch(e){}})();</script>",
        unsafe_allow_javascript=True, width=1)


def remember_login(user: auth.User) -> None:
    """Called once after sign-in: keep the browser signed in."""
    st.session_state["_set_cookie"] = True


def flush_cookie() -> None:
    """Write / clear the stored sign-in on this run if asked (needs a rendered page)."""
    s = st.session_state
    if s.pop("_clear_cookie", False):
        _set_cookie("", 0)
    if s.pop("_set_cookie", False) and s.get("user"):
        try:
            if str(s["user"].get("role", "")).lower() == "avo":     # Avo Monitoring-only sign-in
                from core import avo
                token = avo.make_token(s["user"]["email"])
            else:
                token = auth.make_session_token(masters.load_masters().access, s["user"]["email"])
        except Exception:  # noqa: BLE001
            return
        _set_cookie(token, max(1, auth.session_token_expiry(token) - int(__import__("time").time())))


def _query_token() -> str | None:
    try:
        tok = st.query_params.get(QP)
        if tok:
            del st.query_params[QP]   # never leave the token in the address bar
        return tok or None
    except Exception:
        return None


def _cookie_token() -> str | None:
    try:
        return st.context.cookies.get(COOKIE)
    except Exception:
        return None


def _from_cookie() -> auth.User | None:
    qtok = _query_token()
    token = qtok or _cookie_token()
    if not token or (st.session_state.get("_cookie_rejected") and not qtok):
        return None
    try:
        user = auth.user_from_session_token(masters.load_masters().access, token)
    except SheetError:
        return None
    if user is None:     # 10 Dec: an Avo Monitoring-only sign-in
        try:
            from core import avo
            user = avo.user_from_token(token)
        except Exception:  # noqa: BLE001
            user = None
    if user is None:
        st.session_state["_cookie_rejected"] = True
        st.session_state["_clear_cookie"] = True
        return None
    from pages_src import state
    sign_in(user)
    # the stored sign-in keeps its original expiry: the PIN is asked again after session_hours
    state.restore_from_sheet(user.email)   # the draft is back on Create indent; no banner
    return user


def current_user() -> auth.User | None:
    """The signed-in user, re-checked against the (cached) Access tab so a
    revoked user is signed out within a few minutes. After a refresh or a
    closed tab the browser's sign-in cookie signs the user back in."""
    u = st.session_state.get("user")
    if not u:
        restored = _from_cookie()
        if restored is None:
            return None
        u = st.session_state["user"]
    if str(u.get("role", "")).lower() == "avo":     # 10 Dec: Avo Monitoring-only sign-in (own list)
        from core import avo
        try:
            user = avo.avo_user(u["email"])
        except Exception:  # noqa: BLE001
            return auth.User.from_dict(u)
        if user is None:
            sign_out(message=f"Avo Monitoring access for {u['email']} has been removed.")
        return user
    try:
        m = masters.load_masters()
    except SheetError:
        return auth.User.from_dict(u)  # sheet briefly unavailable: keep the session
    user = auth.resolve_user(m.access, u["email"])
    if user is None:
        sign_out(message=f"Access for {u['email']} has been removed.")
        return None
    return user


def sign_in(user: auth.User) -> None:
    st.session_state.user = user.to_dict()


def sign_out(message: str | None = None) -> None:
    from pages_src import state

    try:
        state.autosave(force=True)
    except Exception:
        pass
    for k in list(st.session_state.keys()):
        del st.session_state[k]
    st.session_state["_clear_cookie"] = True       # forget this browser
    st.session_state["_cookie_rejected"] = True    # don't sign straight back in
    if message:
        flash("warning", message)


def refresh_data() -> None:
    masters.clear_cache()
    indents.clear_cache()


def sheet_error(e: Exception, what: str = "") -> None:
    st.error((what + " " if what else "") + str(e))


# ---------------------------------------------------------------- Glass building blocks (30 Nov)

def esc(x) -> str:
    from html import escape
    return escape(str(x if x is not None else ""))


def card(key: str):
    """A white glass card (CSS: [class*="st-key-glc_"])."""
    return st.container(key=f"glc_{key}")


def chip(text: str, tone: str = "nt") -> str:
    """tone: ok (green) / wt (amber) / bad (red) / nt (grey) / org / info."""
    return f"<span class='gl-chip {tone}'>{esc(text)}</span>"


def kv(label: str, value: str) -> str:
    return f"<div class='gl-kv'><span>{esc(label)}</span><span>{value}</span></div>"


def li(name: str, sub: str = "", right: str = "", avatar: str | None = None) -> str:
    """One list row: optional round initial, name + grey line, anything on the right (HTML)."""
    av = f"<span class='gl-av'>{esc(avatar[:1].upper())}</span>" if avatar else ""
    return (f"<div class='gl-li'>{av}<div class='who'><b>{esc(name)}</b>"
            + (f"<div class='d'>{esc(sub)}</div>" if sub else "") + f"</div>{right}</div>")


def name_sub(name: str, sub: str = "") -> str:
    return f"<div class='gl-name'><b>{esc(name)}</b>" + (f"<div class='d'>{esc(sub)}</div>" if sub else "") + "</div>"


def ring(pct: float, colour: str = "#1a8f5a") -> str:
    p = max(0.0, min(100.0, pct))
    return (f"<div class='gl-ring' style='background:conic-gradient({colour} 0 {p:.1f}%,#e8edf4 0)'>"
            f"<div>{p:.0f}%</div></div>")


def steps(names: list[str], on: int) -> str:
    out = []
    for i, t in enumerate(names):
        k = "done" if i < on else ("on" if i == on else "")
        out.append(f"<span class='gl-st {k}'><b>{'✓' if i < on else i + 1}</b>{esc(t)}</span>")
    return "<div class='gl-steps'>" + "<span class='gl-sep'></span>".join(out) + "</div>"


def pipe(states: list[str], labels: list[str]) -> str:
    """Stage line: states 'y' (done) / 'n' (now) / '' (not yet)."""
    out = []
    for i, (s_, lb) in enumerate(zip(states, labels)):
        if i:
            out.append(f"<span class='gl-pl {'y' if s_ == 'y' else ''}'></span>")
        out.append(f"<div class='gl-pp {s_}'><i>{'✓' if s_ == 'y' else ''}</i>{esc(lb)}</div>")
    return "<div class='gl-pipe'>" + "".join(out) + "</div>"


def split_bar(parts: list[tuple[float, str]]) -> str:
    tot = sum(max(0.0, v) for v, _ in parts) or 1.0
    return "<div class='gl-split'>" + "".join(
        f"<div style='width:{max(0.0, v) * 100 / tot:.2f}%;background:{c}'></div>" for v, c in parts) + "</div>"


def html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def page_head(title: str, sub: str = "", user: auth.User | None = None, actions: int = 0,
              widths: list[float] | None = None):
    """Top of a page as in the Glass redesign: search pill on the left, room for `actions` buttons on the
    right, then the big title and a grey line. Returns the list of action columns."""
    if widths:
        cols = st.columns([5] + widths, vertical_alignment="center")
    else:
        cols = st.columns([5] + [1.25] * actions if actions else [1], vertical_alignment="center")
    with cols[0]:
        if user is not None and "my_indents" in PAGES and str(getattr(user, "role", "")).lower() != "warehouse":
            search(user)
    html(f"<h1>{esc(title)}</h1>" + (f"<div class='gl-d' style='font-size:14.5px;margin:.2rem 0 .6rem'>"
                                      f"{esc(sub)}</div>" if sub else ""))
    return cols[1:]


def search(user: auth.User) -> None:
    """Search store, indent or item (every page). Matches open an indent on All indents."""
    if st.session_state.pop("_gl_go", False):
        st.switch_page(PAGES["my_indents"])
    with st.container(key="gl_search"):
        q = st.text_input("Search", placeholder="Search store, indent or item", key="gl_q",
                          label_visibility="collapsed", icon=":material/search:")
    q = (q or "").strip().lower()
    if len(q) < 2:
        return
    try:
        df = indents.read_lines()
        summ = indents.visible_to(indents.summary(df), user)
    except SheetError as e:
        sheet_error(e, "Search failed.")
        return
    if summ.empty:
        st.caption("No indents to search.")
        return
    cur = df.sort_values("version").groupby("indent_id").tail(10_000)
    item_hit = set(cur[cur["customer_sku_name"].astype(str).str.lower().str.contains(q, regex=False)]["indent_id"])
    txt = (summ["indent_id"].astype(str) + " " + summ["customer"].astype(str) + " " + summ["store"].astype(str)
           + " " + summ["city"].astype(str)).str.lower()
    hits = summ[txt.str.contains(q, regex=False) | summ["indent_id"].isin(item_hit)]
    hits = hits.sort_values("delivery_date", ascending=False).head(8)
    with card("search_res"):
        if hits.empty:
            st.caption(f"Nothing found for “{q}”.")
            return
        st.caption(f"{len(hits)} match(es)" + (" · newest first" if len(hits) > 1 else ""))
        for r in hits.itertuples():
            c = st.columns([5, 1.4, 1], vertical_alignment="center")
            c[0].markdown(name_sub(f"{r.indent_id} · {r.customer} · {r.store}",
                                   f"{r.city} · delivery {r.delivery_date} · {r.lines} item(s)"),
                          unsafe_allow_html=True)
            c[1].markdown(chip(r.status, STATUS_TONE.get(r.status, "nt")), unsafe_allow_html=True)
            c[2].button("Open", key=f"gl_open_{r.indent_id}", width="stretch", on_click=_open_hit,
                        args=(r.indent_id,))


def _open_hit(indent_id: str) -> None:
    st.session_state["mi_open"] = indent_id
    st.session_state["gl_q"] = ""
    st.session_state["_gl_go"] = True


STATUS_TONE = {"Submitted": "wt", "Locked": "nt", "Frozen": "ok", "Cancelled": "bad"}


# ---------------------------------------------------------------- sidebar

def sidebar(user: auth.User) -> None:
    if user.is_full_owner:
        st.markdown(_GITHUB_OK, unsafe_allow_html=True)
    with st.sidebar:
        with st.container(key="sb_top"):
            html("<div class='gl-brand'><i>🍎</i>MT Indent</div>")
            if "indent" in PAGES and str(getattr(user, "role", "")).lower() != "warehouse":
                if st.button("Create indent", icon=":material/add:", type="primary", width="stretch", key="sb_create"):
                    st.switch_page(PAGES["indent"])
        if str(getattr(user, "role", "")).lower() == "warehouse":
            html("<style>[data-testid='stSidebarNav']{margin-top:1rem}</style>")
        html(f"<div class='gl-me'><span class='gl-av'>{esc((user.label or user.email)[:1].upper())}</span>"
             f"<div style='min-width:0;overflow:hidden;text-overflow:ellipsis'><b>{esc(user.label)}</b><span class='r'>{esc(role_name(user.role))} · "
             f"{esc(', '.join(user.cities) if getattr(user, 'cities', None) else 'All cities')}</span></div></div>")
        backend = get_backend()
        if st.session_state.get("must_change_pin"):
            st.warning("You signed in with the initial PIN. Please set your own PIN below.")
        c = st.columns(3)
        if backend.mode == "gsheets" and user.is_owner:
            c[0].link_button("Sheet", backend.sheet_url(), width="stretch", icon=":material/description:",
                             help="Open the Google Sheet (Indent_Lines, Change_Log …)")
        if c[1].button("Refresh", icon=":material/refresh:", width="stretch",
                       help="Reload SKU, store and indent data from the sheet now"):
            refresh_data()
            st.toast("Data refreshed from the sheet")
        if c[2].button("Sign out", width="stretch", key="sb_out"):
            sign_out()
            st.rerun()
        from pages_src import push_ui
        if push_ui.for_alerts(user):
            push_ui.check(user)
            push_ui.sidebar_box(user)
        with st.expander("Change my PIN", expanded=bool(st.session_state.get("must_change_pin"))):
            with st.form("change_pin", clear_on_submit=True):
                cur = st.text_input("Current PIN", type="password", max_chars=6)
                new = st.text_input("New PIN (4–6 digits)", type="password", max_chars=6)
                new2 = st.text_input("Repeat new PIN", type="password", max_chars=6)
                if st.form_submit_button("Save PIN"):
                    _change_pin(user, cur, new, new2)
        saved = st.session_state.get("draft_saved_at")
        if saved:
            st.caption(f"Draft autosaved {saved[11:19]}")
        err = st.session_state.get("draft_error")
        if err:
            st.caption(f"⚠️ Draft not saved to the sheet yet: {err}")
        st.caption(f"Sheet data refreshes every {config.master_cache_seconds() // 60} min")


def _change_pin(user: auth.User, cur: str, new: str, new2: str) -> None:
    m = masters.load_masters()
    res = auth.authenticate(m.access, user.email, cur)
    if res.user is None:
        st.error("Current PIN is not correct.")
        return
    if not auth.valid_pin(new):
        st.error("New PIN must be 4 to 6 digits.")
        return
    if new != new2:
        st.error("The new PINs do not match.")
        return
    try:
        auth.upsert_access(user.email, by=user.email, pin=new,
                           **({"role": user.role, "status": auth.ACCESS_ACTIVE, "name": user.name}
                              if auth.access_row(m.access, user.email) is None else {}))
    except SheetError as e:
        sheet_error(e, "PIN not saved.")
        return
    masters.clear_cache()
    st.session_state.pop("must_change_pin", None)
    st.session_state["_set_cookie"] = True  # old sign-in tokens end with the old PIN
    st.success("PIN updated.")
