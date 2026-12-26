"""23 Dec (user): one way to read item names and specs from every indent Excel (Zepto files of Chennai / Mumbai /
Delhi, the Bangalore Zepto template, Attach the order).

An item of the file is, in this order:
- same:  a saved link, or its name in our style ('Kiwi Green - 3 PIECE' -> '3PC - Kiwi Green') is in this city's list;
- check: only a close name is in the list: never used by itself (user 23 Dec 4 PM: no guessing). The SKU stays blank and
         someone picks '＋ New · <its own name>' or the SKU of ours it is; the close name is only shown as a hint;
- new:   nothing like it, and its fruit is known: our style name is used and added to All Cux City + the New tab when
         the indents are submitted;
- red:   its fruit is not known: never added by itself, someone picks our SKU.
The variety is never guessed for a new SKU: only a variety written in the name is filled, else it must be picked."""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

import pandas as pd

from core import master_add, po_reader
from core.masters import Masters

HOW = {"same": "✓ Same name", "check": "🟡 Choose: new or ours", "new": "🆕 New SKU · {parent}",
       "red": "🔴 New fruit · pick our SKU"}


NEW = "＋ New · "       # in front of a new name in the SKU dropdown


@dataclass
class Item:
    text: str            # as in the file
    code: str = ""
    sku: str = ""        # our SKU name ('' = to be picked)
    how: str = "red"
    own: str = ""        # the file's name in our style, when it can be added as a new SKU
    parent: str = ""     # the fruit of that new SKU
    variety: str = ""
    close: str = ""      # check: the closest SKU of ours, a hint only
    no: str = ""         # its number on the page ('#3', 'Zepto #3')

    @property
    def shown(self) -> str:
        """The SKU cell to start with ('' = to be chosen)."""
        return NEW + self.sku if self.how == "new" else self.sku

    @property
    def label(self) -> str:
        return HOW[self.how].format(parent=self.parent)


def picked(cell) -> str:
    """The SKU name of a dropdown choice, without the '＋ New · ' in front."""
    t = str(cell or "").strip()
    return t[len(NEW):].strip() if t.startswith(NEW) else t


def key(name) -> str:
    return " ".join(str(name or "").casefold().split())


def unit_word(name: str) -> str:
    """Zepto writes pieces as '1U' too: 'Avocado Hass Imported - 1U' -> '… - 1 pcs'."""
    return re.sub(r"(\d)\s*u(?:nits?)?\s*$", r"\1 pcs", str(name or "").strip(), flags=re.I)


def names_of(m: Masters, city: str, customer: str) -> list[str]:
    out: list[str] = []
    for p in m.parents(city, customer):
        out += m.sku_names(city, customer, p)
    return list(dict.fromkeys(out))


def all_parents(m: Masters, city: str) -> list[str]:
    """The fruits of this city first, then of every city."""
    df = m.sku
    here = df["City"].map(key) == key(city)
    return list(dict.fromkeys(p for p in list(df.loc[here, "Parent SKU"]) + list(df.loc[~here, "Parent SKU"]) if p))


def _elsewhere(m: Masters, customer: str, name: str) -> tuple[str, str]:
    """(name, fruit) of the same SKU of this customer in another city: same spelling everywhere."""
    df = m.sku
    df = df[(df["Customer"].map(key) == key(customer)) & (df["Customer SKU Name"].map(key) == key(name))]
    return (df["Customer SKU Name"].iloc[0], df["Parent SKU"].iloc[0]) if not df.empty else ("", "")


def read_items(m: Masters, city: str, customer: str, texts: list[str], codes: list[str],
               links: dict[str, str], hints: list[str] | None = None) -> list[Item]:
    """`hints` (26 Dec, VH WAYKAR): the file's own spec per item, which writes out the fruit and variety ('APPLE ROYAL GALA
    POLAND - 198C'): read from there before the name; a variety in the name still wins."""
    ours = names_of(m, city, customer)
    exact = {key(n): n for n in ours}
    links = {key(k): v for k, v in links.items()}
    parents = all_parents(m, city)
    out = []
    hints = hints or [""] * len(texts)
    for text, code, hint in zip(texts, codes, hints):
        name = unit_word(text)
        it = Item(text=text, code=code)
        own = master_add.new_sku_name(name)
        other, parent = _elsewhere(m, customer, own)
        parent = parent or (master_add.guess_parent(hint, parents) if hint else "") \
            or master_add.guess_parent(name, parents)
        if own and parent:
            it.own, it.parent = other or own, parent
        for k in (code, text, name, text.rsplit(" - ", 1)[0]):
            t = links.get(key(k)) if k else None
            if t and key(t) in exact:
                it.sku, it.how = exact[key(t)], "same"
                break
        if not it.sku and key(own) in exact:
            it.sku, it.how = exact[key(own)], "same"
        if not it.sku:
            close = po_reader.suggest(name, ours)
            if close:
                it.close, it.how = close, "check"
        if not it.sku and not it.close and it.own:
            it.sku, it.how = it.own, "new"
        it.variety = variety_for(m, city, customer, it.sku, it.parent)
        fruit = m.parent_of(city, customer, it.sku) or it.parent
        if hint and not it.variety and m.needs_variety(fruit):
            it.variety = m.variety_from_name(fruit, hint)
        out.append(it)
    return out


def variety_for(m: Masters, city: str, customer: str, sku: str, parent: str = "") -> str:
    if not sku:
        return ""
    if m.parent_of(city, customer, sku):
        return m.default_variety(city, customer, sku) or ""
    return m.variety_from_name(parent, sku) if m.needs_variety(parent) else ""


def options(m: Masters, city: str, customer: str, items: list[Item]) -> list[str]:
    """The SKU dropdown: the file's own names that would be new ('＋ New · …') first, then this city's list."""
    ours = names_of(m, city, customer)
    have = {key(n) for n in ours}
    new = [i.own for i in items if i.own and key(i.own) not in have]
    return [NEW + n for n in dict.fromkeys(new)] + ours


def new_row(m: Masters, city: str, customer: str, sku: str, item: Item, remark: str = "") -> dict | None:
    """What to add to the master for this pick; None when the SKU is in the list already. Only a variety written in
    the name is kept in the master, so 'Snacky Apple' is asked again next time. The spec typed for it goes to Spec-Size
    (still yellow: to be checked)."""
    if m.parent_of(city, customer, sku) or key(sku) != key(item.own):
        return None
    from core import preprod
    spec = preprod.spec_text(remark)
    return {"Parent SKU": item.parent, "Customer SKU Name": sku, "Lot": master_add.lot_of(sku),
            "Variety": m.variety_from_name(item.parent, sku) if m.needs_variety(item.parent) else "",
            "needs_variety": m.needs_variety(item.parent), **({"Spec": {"Spec-Size": spec}} if spec else {})}


def with_new(m: Masters, city: str, customer: str, rows: list[dict]) -> Masters:
    """A copy of the masters that already knows these SKUs, to check the indents before anything is written."""
    if not rows:
        return m
    add = pd.DataFrame([{"City": city, "Customer": customer, "Parent SKU": r["Parent SKU"],
                         "Customer SKU Name": r["Customer SKU Name"], "Variety": r["Variety"], "Lot": r["Lot"]}
                        for r in rows]).reindex(columns=m.sku.columns, fill_value="")
    return replace(m, sku=pd.concat([m.sku, add], ignore_index=True))


def add(backend, city: str, customer: str, rows: list[dict], user: str) -> list[str]:
    """Write the new SKUs (each once; one another user just added is skipped) and return their names."""
    if not rows:
        return []
    from core import masters
    masters.clear_cache()
    m = masters.load_masters()
    todo = {key(r["Customer SKU Name"]): r for r in rows
            if not m.parent_of(city, customer, r["Customer SKU Name"])}
    if todo:
        master_add.add_items(backend, city, customer, list(todo.values()), user)
        masters.clear_cache()
    return [r["Customer SKU Name"] for r in todo.values()]


# ------------------------------------------------------------------ the spec / remarks column of a file

def remark_columns(head: list[str]) -> list[int]:
    """Columns that carry the spec or a remark, spec first. `head`: the header cells, letters and digits only."""
    spec = [i for i, h in enumerate(head) if re.fullmatch(r"(cux|customer)?(expected)?(quality)?(variety)?spec(s|size|"
                                                          r"ification|ifications)?", h)]
    rem = [i for i, h in enumerate(head) if re.search(r"remarks?$", h) or h.startswith("cuxexpected")]
    return list(dict.fromkeys(spec + rem))


def remark_of(cells: list[str]) -> str:
    """'125C' + 'shiny' -> '125C / shiny'; the same text twice is kept once."""
    out: list[str] = []
    for c in cells:
        c = " ".join(str(c or "").split())
        if c and c.casefold() not in ("nan", "none", "nat", "-") and key(c) not in {key(x) for x in out}:
            out.append(c)
    return " / ".join(out)
