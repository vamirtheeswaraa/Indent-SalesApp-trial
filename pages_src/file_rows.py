"""26 Dec (user-approved preview): the items of an uploaded indent file (VH WAYKAR, the Zepto files of every city) in the
look of Create indent: one row of boxes per item, everything that can be typed in light yellow, Delete per row. A
company file has one table per company, a file with several stores one table with a qty box per store."""
from __future__ import annotations

from html import escape

import streamlit as st

from core import new_skus
from core.lots import lot_size
from core.masters import Masters
from core.models import IndentHeader

_CSS = """<style>
.st-key-fr_rows [data-testid='stNumberInput'] input,.st-key-fr_rows [data-testid='stTextInput'] input,
.st-key-fr_rows [data-testid='stSelectbox'] [role='group'],.st-key-fr_rows [data-testid='stSelectbox'] input{
background:#FFF8DC!important}
.st-key-fr_rows [class*='st-key-fr_del_'] button{background:#FDECEC!important;border-color:#E8A0A0!important;
color:#A32D2D!important;padding-left:.3rem;padding-right:.3rem}
.fr-ask{font-size:.82rem;color:#b3261e;font-weight:600;margin:-.55rem 0 0;line-height:1.3}
@media (max-width:640px){.st-key-fr_rows [class*='st-key-fr_head_']{display:none}
.st-key-fr_rows [class*='st-key-fr_row_']{border:1px solid #d9e2dd;border-radius:.6rem;padding:.7rem}
.st-key-fr_rows [class*='st-key-fr_row_'] label[data-testid='stWidgetLabel']{display:flex!important;visibility:visible!important;
height:auto!important}}
</style>"""


def _whole(q: float):
    """Whole numbers as such; a part number stays as in the file (Submit then says it must be whole)."""
    return int(q) if float(q).is_integer() else float(q)


def groups_of(qty: dict[str, list[float]], used: list[str], per_company: bool) -> list[tuple[str, list[str], list[int]]]:
    """[(company name or '', qty columns, item positions)], only items with a qty."""
    n = max((len(v) for v in qty.values()), default=0)
    return [(name, cols, idx) for name, cols in ([(c, [c]) for c in used] if per_company else [("", used)])
            if (idx := [i for i in range(n) if any(float(qty[c][i] or 0) > 0 for c in cols)])]


def number(items: list[new_skus.Item], qty: dict[str, list[float]], used: list[str], per_company: bool) -> None:
    """The number each item carries on the page, so a message can name it ('Zepto #3')."""
    for name, _, idx in groups_of(qty, used, per_company):
        for n, i in enumerate(idx, 1):
            items[i].no = f"{name} #{n}".strip()


def render(m: Masters, hdr: IndentHeader, items: list[new_skus.Item], qty: dict[str, list[float]], used: list[str],
           specs: list[str], got: dict, per_company: bool = False, notes: list[str] | None = None) -> list[dict | None]:
    """Draw the rows; per item what is typed now, None = deleted or no qty left. `got` = the session entry of this file."""
    from pages_src.items import REMARK_LABEL, read_back
    gone: set = got.setdefault("gone", set())
    rk = str(got["hash"])[:8]
    ours = new_skus.names_of(m, hdr.city, hdr.customer)
    have = {new_skus.key(x) for x in ours}
    out: list[dict | None] = [None] * len(items)
    st.markdown(_CSS, unsafe_allow_html=True)
    with st.container(key="fr_rows"):
        for g, (name, cols, idx) in enumerate(groups_of(qty, used, per_company)):
            left = [(n, i) for n, i in enumerate(idx, 1) if i not in gone]
            if not left:
                continue
            if name:
                total = sum(qty[name][i] for _, i in left)
                st.markdown(f"#### {escape(name)} <span class='mt-muted' style='font-size:.95rem;font-weight:400'>· "
                            f"{len(left)} item{'s' if len(left) != 1 else ''} · qty {total:g} in the file</span>",
                            unsafe_allow_html=True)
            w = [0.35, 1.0, 2.8, 1.15, 0.8] + [1.0] * len(cols) + [0.9] + ([1.3, 1.6] if notes is not None else [2.7]) + [1.0]
            q_heads = ["Qty"] if per_company or len(cols) == 1 else [c.title() if len(c) > 5 else c for c in cols]
            heads = ["#", "Parent SKU", "Customer SKU name ✏️", "Variety", "Lot size"] + [h + " ✏️" for h in q_heads] + \
                ["Price ✏️"] + (["Spec ✏️ (required)", "Remark ✏️"] if notes is not None
                               else [REMARK_LABEL + " (required)"]) + ["Delete"]
            with st.container(key=f"fr_head_{g}"):
                for col, h in zip(st.columns(w), heads):
                    col.caption(f"**{h}**")
            for n, i in left:
                it, k = items[i], f"{rk}_{i}"
                opts = ([new_skus.NEW + it.own] if it.own and new_skus.key(it.own) not in have else []) + ours
                with st.container(key=f"fr_row_{k}"):
                    c = st.columns(w, vertical_alignment="center")
                    c[0].markdown(str(n))
                    sku = c[2].selectbox("Customer SKU name", opts, index=opts.index(it.shown) if it.shown in opts else None,
                                         key=f"fr_s_{k}", placeholder="Choose: new or ours",
                                         label_visibility="collapsed") or ""
                    real = new_skus.picked(sku)
                    parent = m.parent_of(hdr.city, hdr.customer, real) or (it.parent if real else "")
                    if not sku:
                        c[2].markdown(f"<div class='fr-ask'>{escape(it.text)}: "
                                      + (f"choose ＋ New or ours · closest: {escape(it.close)}" if it.close else "pick our SKU")
                                      + "</div>", unsafe_allow_html=True)
                    c[1].markdown(escape(parent) or "—")
                    var = ""
                    if parent and m.needs_variety(parent):
                        vo = list(m.varieties_for(parent))
                        v0 = (it.variety if real in (it.sku, it.own) else "") or \
                            new_skus.variety_for(m, hdr.city, hdr.customer, real, parent)
                        var = c[3].selectbox("Variety", vo, index=vo.index(v0) if v0 in vo else None, placeholder="Choose",
                                             key=f"fr_v_{k}_{real}", label_visibility="collapsed") or ""
                    else:
                        c[3].markdown("—")
                    c[4].markdown(lot_size(real or it.text) or "—")
                    qs = {}
                    for j, q in enumerate(cols):
                        v = _whole(qty[q][i] or 0)
                        qs[q] = c[5 + j].number_input(q_heads[j], min_value=0 if isinstance(v, int) else 0.0, value=v,
                                                      step=1 if isinstance(v, int) else 1.0,
                                                      format="%d" if isinstance(v, int) else "%g",
                                                      key=f"fr_q_{k}_{q}", label_visibility="collapsed") or 0
                    j = 5 + len(cols)
                    price = c[j].number_input("Price", min_value=0.0, value=1.0, step=1.0, format="%.2f", key=f"fr_p_{k}",
                                              label_visibility="collapsed")
                    spec = c[j + 1].text_input("Spec" if notes is not None else REMARK_LABEL, value=specs[i] if specs else "",
                                               max_chars=60 if notes is not None else 200, placeholder="Required",
                                               key=f"fr_r_{k}", label_visibility="collapsed")
                    read_back(c[j + 1], spec, parent)
                    note = c[j + 2].text_input("Remark", value=notes[i], max_chars=130, placeholder="Optional",
                                               key=f"fr_n_{k}", label_visibility="collapsed") if notes is not None else ""
                    if c[-1].button("🗑 Delete", key=f"fr_del_{k}", width="stretch"):
                        gone.add(i)
                        st.rerun(scope="fragment")
                if any(float(v) > 0 for v in qs.values()):
                    out[i] = {"sku": real, "variety": var, "spec": spec, "note": note, "price": float(price or 1.0), "qty": qs}
    return out
