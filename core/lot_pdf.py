"""27 Dec (user): the Lot summary in the Production estimate PDF at a comfortable size, however many delivery points.

The text is never shrunk to make the table fit (8 pt). Heads are one line: short names for the delivery points ("SW1",
"Zep-Cho", `short_point`) and facilities ("Cheem", `short_facility`), written out under the title of each part; Lot;
Country cut to what fits ("Brazil, Chile +7"; the page and the Excel have all of them). The page itself is not changed.
Few points: one table. More: part 1 = what to make (Facility ... Country, Total packs, Need, Boxes / Trays, Remarks; user:
these are needed first), the next part(s) = packs per customer (No., Facility, Parent SKU, Variety, Lot, Spec, the
delivery points, Total packs). How many customer parts is worked out from the widths (`split`), a customer's points
stay together when they can, and the pages of every part break at the same rows."""
from __future__ import annotations

import re

SIZE = 8.0                     # pt, body and heads
LINE = 3.7                     # mm, one line of text
PAD = 1.3                      # mm, left / right in a cell
HEAD_PAD = 0.7                 # the same for the customer names
POINT_MIN, POINT_MAX = 14.0, 21.0      # mm, a delivery-point column (all the same width in a part)
KEYS = ["No.", "Facility", "Parent SKU", "Variety", "Lot", "Spec", "Country"]
ENDS = ["Total packs", "Need", "≈ Boxes / Trays", "Remarks"]
WRAP = {"Spec": 26.0, "Need": 33.0, "≈ Boxes / Trays": 26.0, "Remarks": 52.0}      # widest before a second line, mm
COUNTRY = 27.0                 # mm, one line
GREEN, HEAD, HEAD_TEXT = (28, 107, 73), (234, 243, 222), (39, 80, 10)
LINES, INK, BLUE, BLUE_TEXT = (190, 200, 180), (30, 30, 30), (230, 241, 251), (12, 68, 124)
TOTAL, RED = (240, 243, 236), (180, 35, 24)


# the customers' short names (user: "Swiggy WH1 is SW1, Zep-Cho"); others: the name itself, cut when it is long
CODES = {"swiggy": "SW", "zepto": "Zep", "zomato": "Zom", "bigbasket": "BB", "flipkart": "FK", "amazon": "AMZ",
         "firstclub": "FC", "reliance": "Rel"}
NAMES = {"South Africa": "RSA", "NewZealand": "NZ", "New Zealand": "NZ", "Any country": "Any"}
_PLAIN = {"ptp", "blr", "hyd", "chn", "mum", "del", "first", "club", "fc", "fk", "cpc", "wh"}      # say nothing on their own


def short_point(col: str, city: str = "") -> str:
    """"Swiggy\\nWH1" -> "SW1", "Zepto\\nCholappanahalli" -> "Zep-Cho", "Metro\\nBLR" -> "Metro" (its city says nothing)."""
    cust, _, point = str(col).partition("\n")
    key = "".join(cust.split()).casefold()
    skip = _PLAIN | {w.casefold() for w in city.split()} | {w.casefold() for w in cust.split()}
    words = [w for w in re.split(r"[^A-Za-z0-9]+", point) if w and w.casefold() not in skip]
    code = CODES.get(key) or (cust if len(cust) <= 5 else "".join(w[0] for w in cust.split()) if " " in cust else cust[:3])
    if not words:
        return cust if len(cust) <= 10 else code
    w = words[0]
    if key == "swiggy" and re.fullmatch(r"WH\d+", w, re.I):
        return code + w[2:]
    return f"{code}-{w if len(w) <= 4 or any(ch.isdigit() for ch in w) else w[:3].capitalize()}"


def short_facility(name: str) -> str:
    """"PTP_Cheemchandra" -> "Cheem", "PTP_Fusion_Huskur" -> "Fusion", "DS Cold Packhouse" -> "DS Cold"."""
    words = [w for w in re.split(r"[_\s]+", str(name)) if w and w.upper() != "PTP"]
    if not words:
        return str(name)
    out = words[0]
    if len(out) <= 3 and len(words) > 1:
        out = f"{out} {words[1]}"
    return out if len(out) <= 10 else out[:5]


def _unique(names: list[str], short) -> dict[str, str]:
    """{name: short name}; two that would read the same get more letters of their own, else a number."""
    out = {n: short(n) for n in names}
    for s in {v for v in out.values() if list(out.values()).count(v) > 1}:
        same = [n for n in names if out[n] == s]
        tails = [re.sub(r"[^A-Za-z0-9]+", " ", n).split() for n in same]
        for k, (n, t) in enumerate(zip(same, tails)):
            others = {w.casefold() for j, o in enumerate(tails) if j != k for w in o}
            own = [w for w in t if w.casefold() not in others]
            out[n] = f"{s} {own[0][:3]}" if own else s if k == 0 else f"{s} {k + 1}"
    if len(set(out.values())) < len(out):
        out = {n: f"{v} {i + 1}" for i, (n, v) in enumerate(out.items())}
    return out


def shorten(df, city: str = ""):
    """(the table with short heads, facilities and country names; {short: full name}). The original is not changed."""
    ends = {"No.", "Facility", "Parent SKU", "Variety", "Customer lot", "Spec", "Country", *ENDS}
    pts = _unique([c for c in df.columns if c not in ends], lambda c: short_point(c, city))
    out = df.rename(columns={**pts, "Customer lot": "Lot"})
    full = {v: k.replace("\n", " ") for k, v in pts.items()}
    owner = {v: k.split("\n")[0] for k, v in pts.items()}
    if "Facility" in out.columns:
        facs = _unique([f for f in dict.fromkeys(out["Facility"]) if f and f != "–"], short_facility)
        out["Facility"] = out["Facility"].map(lambda f: facs.get(f, f))
        full.update({v: k for k, v in facs.items()})
    if "Country" in out.columns:
        out["Country"] = out["Country"].map(lambda v: ", ".join(NAMES.get(x.strip(), x.strip()) for x in str(v).split(",")))
    return out, full, owner


def fit(pdf, text: str, width: float) -> str:
    """A list ("Brazil, Chile, Italy") cut to one line: "Brazil, Chile +1"."""
    items = [x for x in str(text).split(", ") if x]
    for n in range(len(items), 0, -1):
        s = ", ".join(items[:n]) + (f" +{len(items) - n}" if n < len(items) else "")
        if pdf.get_string_width(s) <= width:
            return s
    return str(text)


def split(customers: list[str], room_one: float, room_first: float, room_mid: float, room_last: float,
          col: float) -> list[int]:
    """How many delivery points go in each part, for columns `col` mm wide and the room each kind of part has for
    them. One part when all fit; else the fewest parts, as even as possible, not cutting a customer in two when
    another way is as short. `customers` = the customer of each point, in order."""
    n = len(customers)
    if n * col <= room_one + 1e-6:
        return [n]
    cap = lambda k, parts: max(1, int(((room_first if k == 0 else room_last if k == parts - 1 else room_mid)  # noqa: E731
                                       + 1e-6) // col))
    parts = 2
    while sum(cap(k, parts) for k in range(parts)) < n:
        parts += 1
    best = {(0, 0): (0.0, [])}
    for k in range(parts):
        for i in range(n + 1):
            if (k, i) not in best:
                continue
            cost, sizes = best[(k, i)]
            c = cap(k, parts)
            for take in range(1, min(c, n - i) + 1):
                j = i + take
                cut = 1.0 if j < n and customers[j - 1] == customers[j] else 0.0
                new = cost + (take / c) ** 2 + 2 * cut
                if (k + 1, j) not in best or new < best[(k + 1, j)][0] - 1e-9:
                    best[(k + 1, j)] = (new, sizes + [take])
    return best[(parts, n)][1]


def _words(text: str) -> list[str]:
    """The pieces a line may break between: words, and after a '_' ('RoomWF_PTP')."""
    return str(text).replace("_", "_ ").split()


def wrap(pdf, text: str, width: float) -> list[str]:
    """`text` in lines not wider than `width` (the font already set). Line breaks are kept; a word too long for a
    line is broken with a hyphen."""
    out = []
    for para in str(text).split("\n"):
        line, glued = "", False
        for word in _words(para):
            while pdf.get_string_width(word) > width and len(word) > 3:
                k = len(word) - 1
                while k > 2 and pdf.get_string_width(word[:k] + "-") > width:
                    k -= 1
                if pdf.get_string_width(word) < 1.9 * width:       # two about equal pieces, not "Cholappanaha-lli"
                    k = min(k, len(word) // 2 + 1)
                if line:
                    out.append(line)
                    line = ""
                out.append(word[:k] + "-")
                word = word[k:]
            trial = (line + word) if glued else f"{line} {word}".strip()
            glued = word.endswith("_")
            if line and pdf.get_string_width(trial) > width:
                out.append(line)
                line = word
            else:
                line = trial
        out.append(line)
    return out


def _parts(pdf, df, t, full: float, names: dict) -> list[list[tuple[str, float]]]:
    """[[(column, width mm)]]: the columns of each part."""
    cols = list(df.columns)
    keys = [c for c in KEYS if c in cols]
    ends = [c for c in ENDS if c in cols]
    pts = [c for c in cols if c not in keys and c not in ends]

    def width(c, values, most=None):
        pdf.set_font("Helvetica", "B", SIZE)
        head = max(pdf.get_string_width(x) for x in [t(c)])
        body = max((pdf.get_string_width(t(v)) for v in values), default=0)
        word = max((pdf.get_string_width(x) for v in values for x in t(v).split()), default=0)
        w = max(head, body if most is None else min(body, max(word if word < most else 0, most)))
        return w + 2 * PAD + 0.6
    # a fruit's total ("Total Dragon Fruit") may run into the empty Variety cell, so it does not widen Parent SKU
    own = df[~df["Parent SKU"].astype(str).str.startswith("Total ")]
    w = {c: width(c, own[c] if c == "Parent SKU" else df[c], WRAP.get(c)) for c in keys + ends}
    if "Country" in w:
        w["Country"] = min(w["Country"], COUNTRY)
    pdf.set_font("Helvetica", "B", SIZE)
    longest = max((pdf.get_string_width(x) for c in pts for x in _words(t(c))), default=0) + 2 * HEAD_PAD + 0.6
    values = max((pdf.get_string_width(t(v)) for c in pts for v in df[c]), default=0) + 2 * PAD + 0.6
    col = max(POINT_MIN, min(POINT_MAX, longest), values)
    k_all, e_all = sum(w[c] for c in keys), sum(w[c] for c in ends)
    give = max(0.0, w.get("Remarks", 0) - 38.0)               # the remarks may take a second line to stay in one table
    if k_all + e_all + len(pts) * col <= full + give:
        w["Remarks"] = w.get("Remarks", 0) - max(0.0, k_all + e_all + len(pts) * col - full)
        return [_spread([(c, w[c]) for c in keys] + [(c, col) for c in pts] + [(c, w[c]) for c in ends], set(pts), full)]
    owner = [names.get(c, c) for c in pts]
    rep = [c for c in keys if c != "Country"]
    tail = [c for c in ends if c == "Total packs"]

    def sized(cols):
        room = full - sum(w[c] for c in cols)
        return split(owner, room, room, room, room, col)
    sizes = sized(rep + tail)
    # Facility, then Total packs, are left out here when that saves a whole part (both are in part 1)
    lean = [c for c in rep if c != "Facility"]
    for r_, t_ in ((lean, tail), (lean, [])):
        if len(sized(r_ + t_)) < len(sizes):
            rep, tail, sizes = r_, t_, sized(r_ + t_)
    out, i = [_spread([(c, w[c]) for c in keys + ends], set(), full)], 0
    for n in sizes:
        out.append(_spread([(c, w[c]) for c in rep] + [(c, col) for c in pts[i:i + n]] + [(c, w[c]) for c in tail],
                           set(pts), full))
        i += n
    return out


def _spread(part: list, pts: set, full: float) -> list:
    """The room left over widens the delivery points (all alike, up to POINT_MAX), then the remarks."""
    left = full - sum(x for _, x in part)
    n = sum(c in pts for c, _ in part)
    if left > 0 and n:
        more = max(0.0, min(left / n, POINT_MAX - max(x for c, x in part if c in pts)))
        part = [(c, x + more if c in pts else x) for c, x in part]
        left -= n * more
    if left > 0 and any(c == "Remarks" for c, _ in part):
        part = [(c, x + left if c == "Remarks" else x) for c, x in part]
    return part


def _lines_of(pdf, items: list[str], width: float) -> list[str]:
    """The items with a gap between, in lines not wider than `width`; an item is never broken."""
    out: list[str] = []
    for x in items:
        if out and pdf.get_string_width(out[-1] + "    " + x) <= width:
            out[-1] += "    " + x
        else:
            out.append(x)
    return out


def draw(pdf, t, head: str, sub: str, df, city: str = "") -> None:
    """Draw one city's lot summary. `t` makes text safe for the PDF's font."""
    df, full_name, owner = shorten(df, city)
    full, bottom, x0 = pdf.w - pdf.l_margin - pdf.r_margin, pdf.h - 11, pdf.l_margin
    parts = _parts(pdf, df, t, full, owner)
    recs = df.to_dict("records")
    pts = {c for c in df.columns if c not in KEYS and c not in ENDS}
    total = [str(r["Parent SKU"]).startswith("Total ") for r in recs]

    def cell_lines(r, c, x, tot):
        pdf.set_font("Helvetica", "B" if tot else "", SIZE)
        if tot and c == "Parent SKU":
            return [t(r[c])]
        if c == "Country":
            return [fit(pdf, t(r[c]), x - 2 * PAD)]
        return wrap(pdf, t(r[c]), x - 2 * PAD) or [""]
    grid = [[{c: cell_lines(r, c, x, tot) for c, x in part} for part in parts] for r, tot in zip(recs, total)]
    high = [max(len(v) for cells in row for v in cells.values()) * LINE + 1.5 for row in grid]
    pdf.set_font("Helvetica", "B", SIZE)
    heads = [{c: [s for x_ in str(c).split("\n") for s in
                  wrap(pdf, t(x_), x - 2 * (HEAD_PAD if c in pts else PAD))] for c, x in part}
             for part in parts]
    head_h = max(len(v) for h in heads for v in h.values()) * LINE + 2.2

    pdf.set_font("Helvetica", "", 8)                 # what the short names stand for, under the title of every part
    notes = []
    for part in parts:
        used = [c for c, _ in part if c in pts]
        if "Facility" in dict(part):
            used += [f for f in dict.fromkeys(df["Facility"]) if f in full_name]
        said = [f"{t(c)} = {t(full_name[c])}" for c in used
                if full_name[c] != c and owner.get(c) != c]          # "Metro = Metro BLR" says nothing
        notes.append(_lines_of(pdf, said, full))
    title_h = 1.5 + 5 + 3.7 * max(1, *(len(n) for n in notes)) + 1.2

    if pdf.get_y() + 14 + head_h + sum(high[:3]) > bottom:
        pdf.add_page()
    top = pdf.get_y()                              # the first part starts here; the other parts on a fresh page
    pages, page, y = [], [], top + title_h + head_h
    i = 0
    while i < len(recs):                           # a fruit starts on a fresh page only when little room is left
        j = i
        while j < len(recs) - 1 and not total[j]:
            j += 1
        block = list(range(i, j + 1))
        if page and y + sum(high[b] for b in block) > bottom and (
                bottom - y < 38 or y + sum(high[b] for b in block[:2]) > bottom):    # else it starts here and goes on
            pages.append(page)
            page, y = [], pdf.t_margin + title_h + head_h
        for b in block:
            if page and y + high[b] + (high[b + 1] if b + 1 < len(recs) and total[b + 1] else 0) > bottom:
                pages.append(page)
                page, y = [], pdf.t_margin + title_h + head_h
            page.append(b)
            y += high[b]
        i = j + 1
    pages.append(page)

    for k, part in enumerate(parts):
        for p, rows in enumerate(pages):
            if k or p:
                pdf.add_page()
            pdf.set_font("Helvetica", "B", 10.5)
            pdf.set_text_color(*GREEN)
            title = head + (f"  -  part {k + 1} of {len(parts)}: " + ("packs per customer" if k else "what to make")
                            if len(parts) > 1 else "") + \
                (" (continued)" if p else "")
            pdf.ln(1.5)
            pdf.cell(0, 5, t(title), new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 8)
            pdf.set_text_color(90, 90, 90)
            for n in notes[k] or [t(sub)]:
                pdf.cell(0, 3.7, n, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1.2)
            y = pdf.get_y()

            def box(x, y_, w_, h_, lines, *, fill=None, colour=INK, bold=False, centre=False):
                pdf.set_draw_color(*LINES)
                if fill:
                    pdf.set_fill_color(*fill)
                pdf.rect(x, y_, w_, h_, style="DF" if fill else "D")
                pdf.set_font("Helvetica", "B" if bold else "", SIZE)
                pdf.set_text_color(*colour)
                yy = y_ + (h_ - LINE * len(lines)) / 2
                for s in lines:
                    tx = x + (w_ - pdf.get_string_width(s)) / 2 if centre else x + PAD
                    pdf.text(tx, yy + LINE * 0.76, s)
                    yy += LINE
            x = x0
            for c, w_ in part:
                box(x, y, w_, head_h, heads[k][c], fill=HEAD, colour=HEAD_TEXT, bold=True, centre=c in pts)
                x += w_
            y += head_h
            for b in rows:
                x, tot = x0, total[b]
                skip = 0.0
                for n, (c, w_) in enumerate(part):
                    lines, span = grid[b][k][c], w_
                    if skip:                       # taken by the fruit's total, which runs into the empty Variety cell
                        skip = 0.0
                        continue
                    if tot and c == "Parent SKU" and n + 1 < len(part) and part[n + 1][0] == "Variety":
                        span = w_ + part[n + 1][1]
                        skip = 1.0
                    red = (c == "Spec" and lines == ["not typed"]) or (c == ENDS[2] and "no spec" in " ".join(lines))
                    fill = TOTAL if tot else BLUE if c == "Lot" else None
                    colour = RED if red else BLUE_TEXT if c == "Lot" and not tot else INK
                    box(x, y, span, high[b], lines, fill=fill, colour=colour, bold=tot, centre=c in pts)
                    x += span
                y += high[b]
            pdf.set_y(y)
