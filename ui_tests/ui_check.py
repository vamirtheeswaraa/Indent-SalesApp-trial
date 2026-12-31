"""UI check with Playwright (9 Dec): signs in to a local copy of the app (ui_tests/seed.py data) and checks
every menu page on a laptop and a phone screen. GitHub runs it on every push (.github/workflows/ui-check.yml).

What it checks:
- every page in the menu opens without a red error box and nothing sticks out sideways (no side-scrolling);
- Pre-Production Actual: Date + City black dropdowns on one row, fruit chips in one row, the executive x
  shown on a laptop and hidden on a phone;
- Production Detail Process: Date + City on one row, no "Confirm the day" button, an opened lot's boxes line
  up, Save + Submit side by side, the day table on a laptop / cards on a phone, the open lot fits a phone.
- Upload PO window (10 Dec, every city): yellow qty boxes, Add PO / Add and freeze / Cancel; the colour table
  shows on the first PO; a blank item stops Add and freeze; Esc drops what was typed (reopens empty).
- Create indent (27 Dec): typed quantities stay, Delete takes one item, a 0 stops Submit, Add item fills a waiting name.

Screenshots of every page go to ui_shots/ (kept with the run on GitHub).
Run: python ui_tests/ui_check.py [base_url]   (default http://localhost:8501)
Env UI_SIZES=laptop or phone checks one screen only (GitHub runs the two side by side, 16 Dec);
CHROME_PATH = a Chrome already on the machine (GitHub's runner has one), so no browser download."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from seed import EMAIL, PIN  # noqa: E402

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8501").rstrip("/")
SHOTS = Path("ui_shots")
SIZES = {"laptop": {"width": 1440, "height": 900}, "phone": {"width": 390, "height": 844}}
_ONLY = [x.strip() for x in os.environ.get("UI_SIZES", "").split(",") if x.strip()]
if _ONLY:
    SIZES = {k: v for k, v in SIZES.items() if k in _ONLY}
TOL = 3          # px: boxes on one row may differ this much
PHONE_LOT = 780  # px: an opened lot on Production Detail Process should fit about one phone screen

problems: list[str] = []
passed: list[str] = []


def check(ok: bool, what: str) -> None:
    (passed if ok else problems).append(what)
    print(("  ok    " if ok else "  FAIL  ") + what)


_STATE = "document.querySelector('[data-testid=\"stApp\"]')?.getAttribute('data-test-script-state')"
_has_state: list[bool] = []


def settle(page: Page, extra: float = 0.25) -> None:
    """Wait until Streamlit has finished running the page (16 Dec: no long fixed sleeps).
    Streamlit marks the app 'running' / 'notRunning' (data-test-script-state); a click is given up to 0.6 s
    to start its run, then we wait for the run to end. Older pages without the mark: the status widget."""
    page.wait_for_load_state("networkidle")
    if not _has_state:
        _has_state.append(bool(page.evaluate(f"() => !!{_STATE}")))
    try:
        if _has_state[0]:
            try:
                page.wait_for_function(f"() => {{ const s = {_STATE}; return s && s !== 'notRunning'; }}",
                                       timeout=600)
            except Exception:  # noqa: BLE001  (the run was quicker than we could see, or nothing reran)
                pass
            page.wait_for_function(f"() => {_STATE} === 'notRunning'", timeout=30000)
        else:
            page.wait_for_function("() => !document.querySelector('[data-testid=\"stStatusWidget\"]')",
                                   timeout=30000)
    except Exception:  # noqa: BLE001
        pass
    page.wait_for_timeout(int(extra * 1000))


def box(page: Page, selector: str):
    loc = page.locator(selector)
    return loc.first.bounding_box() if loc.count() else None


def sign_in(page: Page) -> None:
    page.goto(BASE + "/")
    settle(page, 0.5)
    page.get_by_label("Work email").fill(EMAIL)
    page.get_by_label("PIN").fill(PIN)
    page.get_by_role("button", name="Sign in").click()
    settle(page, 0.8)
    close_popups(page)


def close_popups(page: Page) -> None:
    """The 'Allow PO alerts' pop-up shows once after sign-in: press Later."""
    later = page.locator('[role="dialog"] button:has-text("Later")')
    if later.count():
        later.first.click()
        settle(page)


def no_error(page: Page, name: str, size: str) -> None:
    errs = page.locator('[data-testid="stException"]').count()
    check(errs == 0, f"{size} · {name}: no error box")
    text = page.evaluate("() => (document.querySelector('[data-testid=\"stMain\"]') || document.body).innerText")
    check("!important" not in text and "st-key-" not in text, f"{size} · {name}: no style code shown as text")
    wide = page.evaluate("() => { const m = document.querySelector('[data-testid=\"stMain\"]') || document.body;"
                         " return [m.scrollWidth, m.clientWidth]; }")
    check(wide[0] <= wide[1] + 2, f"{size} · {name}: nothing sticks out sideways ({wide[0]} vs {wide[1]} px)")


def choose(page: Page, label: str, option: str) -> None:
    page.get_by_label(label, exact=True).first.click()
    page.get_by_role("option", name=option, exact=True).first.click()
    settle(page)


def top_selects(page: Page, top: str, tag: str) -> None:
    """Date + City dropdowns side by side. The City box shows only when the user has more than one city;
    with one city (the sample data) the page picks it, so only the Date box is there."""
    sel = page.locator(f'.st-key-{top} [data-testid="stSelectbox"]')
    if sel.count() > 1:
        same_row([sel.nth(0).bounding_box(), sel.nth(1).bounding_box()], f"{tag}: Date + City")
    else:
        check(sel.count() == 1, f"{tag}: Date box shown, one city so no City box ({sel.count()} boxes)")


def same_row(boxes: list, what: str) -> None:
    tops = [round(b["y"]) for b in boxes if b]
    check(len(tops) == len(boxes) and max(tops) - min(tops) <= TOL, f"{what} on one line (tops {tops})")


def menu_pages(page: Page) -> list[tuple[str, str]]:
    links = page.locator('[data-testid="stSidebarNav"] a')
    out = []
    for i in range(links.count()):
        a = links.nth(i)
        href = a.get_attribute("href") or ""
        text = " ".join(w for w in (a.inner_text() or "").split() if any(ch.isalnum() for ch in w))
        if not a.is_visible() or text.lower().startswith("go "):   # hidden redirect addresses
            continue
        if href and text and (href, text) not in out:
            out.append((href, text))
    return out


def check_preprod(page: Page, size: str) -> None:
    tag = f"{size} · Pre-Production Actual"
    top_selects(page, "pa_top", tag)
    bg = page.evaluate("() => { const g = document.querySelector('.st-key-pa_top [data-testid=\"stSelectbox\"]"
                       " [role=\"group\"]'); return g ? getComputedStyle(g).backgroundColor : ''; }")
    check(bg in ("rgb(31, 35, 41)",), f"{tag}: dropdowns are black ({bg})")
    if page.locator('.st-key-pa_city input').count():   # several cities: the city is chosen, never assumed
        try:
            choose(page, "Dispatch City", "PTP Bangalore")
        except Exception as e:  # noqa: BLE001
            check(False, f"{tag}: could not choose the city ({type(e).__name__})")
            return
    chips = page.locator(".st-key-pa_fruits button")
    tops = {round(chips.nth(i).bounding_box()["y"]) for i in range(chips.count())
            if chips.nth(i).bounding_box()}
    check(chips.count() > 0 and len(tops) == 1, f"{tag}: fruit chips in one row ({chips.count()} chips)")
    if not chips.count():
        return
    chips.first.click()
    settle(page)
    x = page.locator('[class*="st-key-pa_exdel_"] button')
    shown = x.count() > 0 and x.first.is_visible()
    check(shown if size == "laptop" else not shown,
          f"{tag}: executive x {'shown on laptop' if size == 'laptop' else 'hidden on phone'}")
    no_error(page, "Pre-Production Actual (lot open)", size)
    page.screenshot(path=str(SHOTS / f"{size}_preprod_lot.png"), full_page=True)


def check_detail(page: Page, size: str) -> None:
    tag = f"{size} · Production Detail Process"
    top_selects(page, "p2_top", tag)
    check(page.get_by_text("Confirm and submit the day").count() == 0, f"{tag}: no 'Confirm the day' button")
    table = page.locator(".st-key-p2_dtbl")
    cards = page.locator(".p2-dcards")
    if size == "laptop":
        check(table.count() > 0 and table.first.is_visible(), f"{tag}: day table shown")
    else:
        check(cards.count() > 0 and cards.first.is_visible(), f"{tag}: day cards shown")
        check(table.count() == 0 or not table.first.is_visible(), f"{tag}: day table hidden")
    opener = page.locator('[class*="st-key-p2_tog_"] button')   # a lot's Open (the dropdowns have an "Open" button too)
    if not opener.count():
        check(False, f"{tag}: a lot to open (seed data missing?)")
        return
    opener.first.click()
    settle(page)
    mt = '[class*="st-key-p2mt_"]'
    same_row([box(page, f'{mt} [data-testid="stSelectbox"] [role="group"]') or box(page, f'{mt} [data-testid="stSelectbox"] input'),
              box(page, f"{mt} .p2-lock")] + ([box(page, f"{mt} .p2-k")] if size == "laptop" else []),
             f"{tag}: customer lot row boxes")   # phone: MT kg sits on its own line
    rows = page.locator('[class*="st-key-p2tb_"] [data-testid="stHorizontalBlock"]')
    for i in range(rows.count()):
        ins = rows.nth(i).locator('[data-testid="stNumberInputContainer"]')
        same_row([ins.nth(j).bounding_box() for j in range(ins.count())], f"{tag}: whole-table row {i + 1}")
    same_row([box(page, '[class*="st-key-p2i_"] button:has-text("Save")'),
              box(page, '[class*="st-key-p2sub_"] button')], f"{tag}: Save + Submit")
    if size == "phone":
        lot = box(page, '[class*="st-key-p2i_"]')
        check(bool(lot) and lot["height"] <= PHONE_LOT,
              f"{tag}: open lot fits a phone ({round(lot['height']) if lot else '?'} px, limit {PHONE_LOT})")
    no_error(page, "Production Detail Process (lot open)", size)
    page.screenshot(path=str(SHOTS / f"{size}_detail_lot.png"), full_page=True)


def check_po_window(page: Page, size: str) -> None:
    tag = f"{size} · Upload PO window"
    btn = page.locator('button:has-text("Upload PO")')
    if not btn.count():
        check(False, f"{tag}: an indent to open (seed IN-001)")
        return
    btn.last.scroll_into_view_if_needed()
    btn.last.click()
    settle(page, 0.5)
    d = page.locator('[role="dialog"]')
    qty = d.locator('[class*="st-key-poqty"] input')
    try:   # the window draws its boxes a moment after it opens: wait for them, not a fixed time
        qty.first.wait_for(timeout=15000)
    except Exception:  # noqa: BLE001
        pass
    check(qty.count() == 3, f"{tag}: one yellow qty box per item ({qty.count()})")
    for b in ("Add PO", "Add and freeze", "Cancel"):
        check(d.get_by_role("button", name=b).count() == 1, f"{tag}: '{b}' button")
    d.get_by_label("PO number").fill("CI-PO-1")
    qty.nth(0).fill("80")
    qty.nth(0).press("Tab")
    settle(page)
    check(d.get_by_text("Indent vs this PO").count() == 1, f"{tag}: colour table on the first PO")
    d.get_by_role("button", name="Add and freeze").click()
    settle(page)
    err = d.locator('[data-testid="stAlert"]').filter(has_text="Type 0 for an item that is not coming")
    check(err.count() == 1, f"{tag}: blanks stop the freeze")
    page.screenshot(path=str(SHOTS / f"{size}_upload_po_window.png"), full_page=True)
    page.keyboard.press("Escape")
    settle(page, 1.2)   # Esc clears the boxes in a rerun of its own: give it the old full wait
    check(page.locator('[role="dialog"]').count() == 0, f"{tag}: Esc closes it")
    btn = page.locator('button:has-text("Upload PO")').last
    btn.scroll_into_view_if_needed()
    btn.click()
    settle(page, 1.5)
    d = page.locator('[role="dialog"]')
    try:
        d.locator('[class*="st-key-poqty"] input').first.wait_for(timeout=15000)
    except Exception:  # noqa: BLE001
        pass
    vals = [d.locator('[class*="st-key-poqty"] input').nth(i).input_value() for i in range(3)]
    check(vals == ["", "", ""] and d.get_by_label("PO number").input_value() == "",
          f"{tag}: reopens empty after Esc")
    d.get_by_role("button", name="Cancel").click()
    settle(page)


def item_boxes(page: Page) -> list[tuple[str, str, str]]:
    """(qty, price, spec) of every item row on Create indent; an empty box shows its grey hint only."""
    n = page.locator('.st-key-it_rows input[type="number"]')
    t = page.locator('.st-key-it_rows input[type="text"]')
    return [(n.nth(2 * i).input_value(), n.nth(2 * i + 1).input_value(), t.nth(i).input_value())
            for i in range(t.count())]


def check_create_indent(page: Page, size: str) -> None:
    """27 Dec: what is typed on an item stays (on a phone an old hidden list put 0 back), Delete takes only that item,
    an item at 0 stops Submit, Add item fills a name that waits at 0."""
    tag = f"{size} · Create indent"

    def put(kind: str, i: int, text: str) -> None:
        box = page.locator(f'.st-key-it_rows input[type="{kind}"]').nth(i)
        box.click()
        page.wait_for_timeout(120)              # the tap marks the old number
        page.keyboard.type(text)
        page.keyboard.press("Tab")
        settle(page, 0.5)

    def choose(label: str, text: str) -> None:
        box = page.locator('.st-key-it_add [data-testid="stSelectbox"]').filter(has_text=label).first.locator("input")
        box.click()
        page.wait_for_timeout(300)
        if not page.locator('[role="option"]').count():
            box.press("ArrowDown")
        page.locator('[role="option"]').filter(has_text=text).first.click()
        settle(page, 0.5)

    page.locator('button[data-variant="segmented_control"]').nth(1).click()          # tomorrow: IN-001 is the last order
    settle(page, 0.4)
    for t in ("PTP Bangalore", "Zepto", "Yalachanayakanapura"):
        btn = page.locator(f'button[data-variant="pills"]:has-text("{t}")').first
        if btn.get_attribute("aria-checked") != "true":
            btn.click()
            settle(page, 0.5)
    check(item_boxes(page) == [("", "", "")] * 3, f"{tag}: the last order's items, empty ({item_boxes(page)})")
    put("number", 0, "200")
    put("number", 1, "85")
    put("text", 0, "24c")
    put("number", 2, "75")
    put("text", 1, "22c")
    check(item_boxes(page) == [("200", "85", "24c"), ("75", "", "22c"), ("", "", "")],
          f"{tag}: what is typed stays ({item_boxes(page)})")
    put("number", 0, "210")
    check(item_boxes(page)[0][0] == "210", f"{tag}: typing again replaces the number ({item_boxes(page)[0][0]})")
    sub = page.get_by_role("button", name="Submit indent")
    check(sub.is_disabled() and page.get_by_text("Type the quantity or delete").count() >= 1,
          f"{tag}: an item at 0 stops Submit")
    page.screenshot(path=str(SHOTS / f"{size}_create_indent_items.png"), full_page=True)
    page.locator('.st-key-it_rows button:has-text("Delete")').first.click()
    settle(page, 0.6)
    check(item_boxes(page) == [("75", "", "22c"), ("", "", "")], f"{tag}: Delete takes only that item ({item_boxes(page)})")
    choose("Parent SKU", "Avocado")
    choose("Customer SKU name", "Mini")
    page.locator('.st-key-it_add input[type="number"]').first.fill("40")
    page.locator('.st-key-it_add input[type="text"]').last.fill("26c")
    page.keyboard.press("Tab")
    settle(page, 0.5)
    page.get_by_role("button", name="Add to list").click()
    settle(page, 0.8)
    check(item_boxes(page) == [("75", "", "22c"), ("40", "", "26c")],
          f"{tag}: Add item fills the name that waited at 0 ({item_boxes(page)})")
    check(sub.is_enabled(), f"{tag}: Submit opens when every item has a quantity and a spec")
    page.get_by_role("button", name="Clear form").click()
    settle(page, 0.5)
    page.locator('[role="dialog"] button:has-text("Yes")').click()
    settle(page, 0.8)


def main() -> int:
    SHOTS.mkdir(exist_ok=True)
    exe = os.environ.get("CHROME_PATH") or None
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=exe)
        for size, view in SIZES.items():
            print(f"\n== {size} ({view['width']} x {view['height']}) ==")
            page = browser.new_context(viewport=view, device_scale_factor=1).new_page()
            sign_in(page)
            signed = page.get_by_label("Work email").count() == 0
            check(signed, f"{size}: signed in")
            if not signed:
                page.screenshot(path=str(SHOTS / f"{size}_signin.png"), full_page=True)
                continue
            if size == "phone":   # the side menu opens over the page on a phone; read the links, then close it
                page.goto(BASE + "/")
                settle(page)
            pages = menu_pages(page)
            if not pages:  # phone: the menu is folded; open it to read the links
                btn = page.locator('[data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapsedControl"] button')
                if btn.count():
                    btn.first.click()
                    page.wait_for_timeout(300)
                pages = menu_pages(page)
            check(len(pages) > 0, f"{size}: menu has pages ({len(pages)})")
            for href, name in pages:
                url = href if href.startswith("http") else BASE + "/" + href.lstrip("/")
                page.goto(url)
                settle(page, 0.3)
                close_popups(page)
                no_error(page, name, size)
                slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
                page.screenshot(path=str(SHOTS / f"{size}_{slug}.png"), full_page=True)
                if "(new)" in name.lower() or name.strip() in ("Inventory Taken (Pre Prod)", "Production Detail"):
                    # 25 Dec: the new trial pages have their own layout
                    continue
                if "pre-production actual" in name.lower():
                    check_preprod(page, size)
                elif "production detail" in name.lower():
                    check_detail(page, size)
                elif name.lower().strip() == "upload po":
                    check_po_window(page, size)
                elif name.lower().strip() == "create indent":
                    check_create_indent(page, size)
        browser.close()
    print(f"\n{len(passed)} passed, {len(problems)} failed.")
    for p_ in problems:
        print("FAIL:", p_)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
