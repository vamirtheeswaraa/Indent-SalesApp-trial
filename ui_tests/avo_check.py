"""Avo Monitoring end-to-end check (10 Dec): a dummy run of the whole process on a local copy (no Google sheet).

1. Creator signs in → Avo Access: adds a dummy PTP person (Ops, PIN) → Avo Monitoring → All logs: gives the
   day's input for PTP Bangalore.
2. Signs out. The dummy person signs in with "Sign in to: Avo Monitoring" → only Avo Monitoring in the menu →
   Log inputs: 5 temperatures + 5 photos → Submit → All logs: the reading is there, its 5 photos open,
   replies Followed → Sunday change: one chamber saved.
3. The data lands in data/avo/*.csv (checked at the end).

Run (from the repo root, app started on a local copy seeded with ui_tests/seed.py):
    python ui_tests/avo_check.py [base_url]
"""
from __future__ import annotations

import csv
import io
import re
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from seed import EMAIL, PIN  # noqa: E402
from core.avo import FIELDS  # noqa: E402

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8501").rstrip("/")
ROOT = Path(__file__).resolve().parent.parent
SHOTS = Path("ui_shots")
DUMMY, DUMMY_PIN = "avo-dummy@example.com", "1357"
problems: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("  ok    " if ok else "  FAIL  ") + what)
    if not ok:
        problems.append(what)


def settle(page: Page, extra: float = 1.0) -> None:
    page.wait_for_load_state("networkidle")
    try:
        page.wait_for_function("() => !document.querySelector('[data-testid=\"stStatusWidget\"]')", timeout=30000)
    except Exception:  # noqa: BLE001
        pass
    page.wait_for_timeout(int(extra * 1000))


def errors(page: Page) -> int:
    return page.locator('[data-testid="stException"]').count()


def shot(page: Page, name: str) -> None:
    SHOTS.mkdir(exist_ok=True)
    page.screenshot(path=str(SHOTS / f"avo_{name}.png"), full_page=True)


def part(page: Page, name: str) -> None:
    page.locator("[data-testid=stButtonGroup] button").filter(has_text=re.compile(rf"^{name}$")).first.click()
    settle(page, 1.5)


def add_photo(page: Page, where: str, n: int, pic: str) -> None:
    """The camera button (a small component in its own frame): a picked file is shrunk in the browser and saved."""
    page.frame_locator(f'{where} iframe').nth(n).locator("#cam").set_input_files(pic)
    settle(page, 2.5)


def sign_in(page: Page, email: str, pin: str, avo: bool = False) -> None:
    page.goto(BASE + "/")
    settle(page, 1.5)
    check(page.get_by_text("Sign in to", exact=True).count() == 0, "one sign-in, no MT Indent / Avo choice")
    page.get_by_label(re.compile(r"Work e-?mail")).fill(email)
    page.get_by_label(re.compile(r"^PIN")).fill(pin)
    page.get_by_role("button", name="Sign in").click()
    settle(page, 2.5)
    later = page.locator('[role="dialog"] button:has-text("Later")')
    if later.count():
        later.first.click()
        settle(page)


def sign_out(page: Page) -> None:
    out = page.get_by_role("button", name="Sign out").first
    if not out.is_visible():             # 31 Dec: under the person's name in the side menu
        page.locator(".st-key-sb_menu summary").first.click()
        settle(page, 1)
    out.click()
    settle(page, 2)


def photo() -> str:
    from PIL import Image
    p = Path("/tmp/avo_dummy.jpg")
    buf = io.BytesIO()
    Image.effect_noise((1600, 1200), 60).convert("RGB").save(buf, "JPEG", quality=90)
    p.write_bytes(buf.getvalue())
    return str(p)


def rows(tab: str) -> list[dict]:
    p = ROOT / "data" / "avo" / f"{tab}.csv"
    return list(csv.DictReader(p.open())) if p.exists() else []


def main() -> None:
    pic = photo()
    nf = len(FIELDS)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        page = b.new_page(viewport={"width": 1440, "height": 900})

        print("1 · Creator: Avo Access adds an Operations person")
        sign_in(page, EMAIL, PIN)
        page.goto(BASE + "/avo-access")
        settle(page, 2)
        check(errors(page) == 0, "Avo Access opens")
        page.get_by_label("Work e-mail").fill(DUMMY)
        page.get_by_label("Name", exact=True).fill("Avo Dummy")
        page.get_by_label(re.compile(r"^PIN")).fill(DUMMY_PIN)
        page.get_by_label(re.compile(r"^Warehouses")).click()
        page.get_by_role("option", name="PTP Bangalore · PTP Cheemachandra", exact=True).click()
        page.keyboard.press("Escape")
        page.get_by_role("button", name="Give access").click()
        settle(page, 2)
        check(any(r["Email"] == DUMMY and r["PIN_Hash"] and r["Avo Role"] == "Operations"
                  and r["Facilities"] == "PTP Cheemachandra" for r in rows("Avo_Access")),
              "Operations person saved with PIN and warehouse Cheemachandra")
        sign_out(page)

        print("2 · Operations: Log inputs with photo times")
        sign_in(page, DUMMY, DUMMY_PIN, avo=True)
        check(errors(page) == 0, "Avo sign-in: no error")
        nav = page.locator('[data-testid="stSidebarNav"]').inner_text()
        check("Log inputs" in nav and "Quality view" in nav and "Summary" in nav and "Access" not in nav
              and "Create indent" not in nav, f"Operations side menu: {' / '.join(nav.split())}")
        check(page.get_by_label("Date").count() > 0, "Date is at the top of Log inputs")
        y = {n: page.get_by_label(n, exact=True).first.bounding_box()["y"] for n in ("Date", "City", "Facility",
                                                                                     "Chamber", "Time slot")}
        check(abs(y["Date"] - y["City"]) < 5 and abs(y["Facility"] - y["Chamber"]) < 5
              and abs(y["Chamber"] - y["Time slot"]) < 5 and y["Facility"] > y["Date"] + 20,
              "Log inputs: Date + City in one row, Facility + Chamber + Time slot in the next")
        from core import avo as _avo
        slot_box = page.get_by_label("Time slot", exact=True).first
        check(slot_box.is_disabled() and slot_box.input_value() == _avo.nearest_slot()
              and page.get_by_label("Date", exact=True).first.is_disabled(),
              f"date and time slot are set by the clock and locked ({_avo.nearest_slot()})")
        boxes = page.locator('[class*="st-key-avrow"] input')
        check(boxes.count() == nf, f"{nf} readings incl. Pulp 4")
        for i in range(boxes.count()):
            boxes.nth(i).fill(f"{16 + i / 10:.1f}")
            boxes.nth(i).press("Tab")
        settle(page)
        for i in range(nf):
            add_photo(page, '[class*="st-key-avrow"]', i, pic)
        check(page.locator(".av-pt b").count() == nf, "each photo shows its time next to the camera")
        check(page.locator("img.av-thumb").count() == nf, "each photo shows as a small picture in its row")
        page.reload()
        settle(page, 3)
        check(page.locator("img.av-thumb").count() == nf and boxes.nth(0).input_value() == "16.0",
              "after a refresh the typed values and photos are still there (draft)")
        page.locator('[class*="st-key-avrm_"] button').first.click()
        settle(page, 2)
        check(page.locator("img.av-thumb").count() == nf - 1, "the x removes a photo before Submit")
        add_photo(page, '[class*="st-key-avrow"]', 0, pic)
        shot(page, "3_filled")
        page.get_by_role("button", name="Submit reading").click()
        settle(page, 4)
        check(errors(page) == 0, "Submit reading: no error")
        rd = rows("Avo_Readings")
        check(len(rd) == 1 and rd[0]["Logged By"] == DUMMY and rd[0]["Pulp Temp 4"], "reading saved with Pulp 4")
        ph = rows("Avo_Photos")
        check(len(ph) == nf and all(r["Taken At"] for r in ph), f"{nf} photos saved, each with its time")
        sign_out(page)

        print("3 · Owner: Quality view, Xavier's input per chamber")
        sign_in(page, EMAIL, PIN)
        nav = page.locator('[data-testid="stSidebarNav"]').inner_text()
        check(all(x in nav for x in ("Log inputs", "Quality view", "Summary", "Access")),
              "Owner side menu: Log inputs, Quality view, Summary, Access")
        page.goto(BASE + "/avo-quality")
        settle(page, 2)
        check(errors(page) == 0, "Quality view opens")
        check(page.locator("img.av-zoom").count() >= nf, "each reading has its photo in its own cell")
        check(page.locator("table.av-q2 .v i").count() >= nf, "each value shows its photo time under it")
        page.get_by_label("Xavier's input").first.fill("DUMMY TEST: lower set temp to 15, pulp rising")
        page.locator('[class*="st-key-avnbs_xavier"] button').first.click()
        settle(page, 2)
        check(any("pulp rising" in r["Input"] and r["Chamber"] == "Avocado Chamber 1"
                  for r in rows("Avo_Inputs")), "Xavier's input saved for Avocado Chamber 1")
        shot(page, "4_quality")
        img = page.locator("img.av-zoom").first
        img.click()
        page.wait_for_timeout(500)
        check(img.evaluate("e => getComputedStyle(e).position") == "fixed", "a photo opens full screen on tap")
        shot(page, "4b_zoom")
        page.mouse.click(720, 450)
        page.wait_for_timeout(500)
        check(img.evaluate("e => getComputedStyle(e).position") != "fixed", "tap again closes it")
        img.click()
        page.wait_for_timeout(500)
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)
        check(img.evaluate("e => getComputedStyle(e).position") != "fixed", "Esc closes a full-screen photo")
        check(page.get_by_label("Dhanush's input").count() > 0, "a Creator can type Dhanush's input too")
        page.goto(BASE + "/avo-access")
        settle(page, 2)
        page.get_by_label("Dhanush's e-mail").fill(EMAIL)
        page.locator('[class*="st-key-avx_dh_go"] button').click()
        settle(page, 2)
        page.goto(BASE + "/avo-quality")
        settle(page, 2)
        page.get_by_label("Dhanush's input").first.fill("DUMMY TEST: agree, check pulp at 8:30")
        page.locator('[class*="st-key-avnbs_dhanush"] button').first.click()
        settle(page, 2)
        check(any(r.get("Kind") == "dhanush" and "agree" in r["Input"] for r in rows("Avo_Inputs")),
              "Dhanush's input saved (only his e-mail may)")
        shot(page, "4c_quality_card")
        sign_out(page)

        print("4 · Operations: reply on Quality view")
        sign_in(page, DUMMY, DUMMY_PIN, avo=True)
        page.goto(BASE + "/avo-quality")
        settle(page, 2)
        check(page.get_by_text("pulp rising").count() > 0, "ops see Xavier's input")
        check(page.get_by_label("Xavier's input").count() == 0, "ops cannot type Xavier's input")
        check(page.get_by_label("Dhanush's input").count() == 0, "ops cannot type Dhanush's input")
        page.get_by_label("Ops input").first.fill("DUMMY TEST: set to 15C")
        page.locator('[class*="st-key-avnbs_ops"] button').first.click()
        settle(page, 2)
        check(any("set to 15C" in r["Note"] for r in rows("Avo_Responses")), "ops reply (plain text) saved with its time")
        page.get_by_label("Action output").first.fill("DUMMY TEST: ethylene dosed 2 h")
        page.locator('[class*="st-key-avnbs_act"] button').first.click()
        settle(page, 2)
        check(any("dosed 2 h" in r.get("Action", "") and "set to 15C" in r["Note"] for r in rows("Avo_Responses")),
              "action output saved after the reply (reply kept)")
        shot(page, "5_ops")

        page.goto(BASE + "/avo-monitoring")
        settle(page, 2)
        part(page, "Sunday change")
        for i in range(4):
            add_photo(page, '[class*="st-key-avfruit"]', i, pic)
        page.get_by_text("Avocado Chamber 1 · 4 of 4").first.wait_for(timeout=20000)
        settle(page, 1.5)
        page.get_by_role("button", name=re.compile(r"^Save Avocado Chamber 1")).click()
        settle(page, 3)
        sun = rows("Avo_Sunday")
        check(len(sun) == 1 and sun[0]["Chamber"] == "Avocado Chamber 1", "Sunday change saved (one joined picture)")
        sign_out(page)

        print("5 · Owner: Summary")
        sign_in(page, EMAIL, PIN)
        page.goto(BASE + "/avo-summary")
        settle(page, 2)
        check(errors(page) == 0 and page.locator(".av-tile").count() == 0, "Summary opens, no tiles")
        fr = page.frame_locator('iframe[title*="avo_sum"]')
        txt = fr.locator("table").inner_text()
        check("Followed" not in txt and "set to 15C" in txt and "dosed 2 h" in txt and "pulp rising" in txt,
              "Summary table: inputs, ops input and action output in their cells")
        stamps = [fr.locator(".ts").nth(i).inner_text() for i in range(fr.locator(".ts").count())]
        check(sum("avo-dummy" in t for t in stamps) == 1 and all("·" not in t for t in stamps if "avo-dummy" not in t),
              "time on top of each cell; only the ops input names who")
        fr.locator("td.nm").first.hover()
        page.wait_for_timeout(300)
        check(fr.locator("td.nm .tip").first.is_visible(), "hover on a facility shows its full name")
        empty = fr.locator("tbody tr").nth(1).locator("td.ed .tx").first
        empty.click()
        page.keyboard.type("GRID TEST: keep as is")
        page.keyboard.press("Enter")
        settle(page, 3)
        check(any("GRID TEST" in r["Input"] for r in rows("Avo_Inputs")),
              "typing in a cell + Enter saves it")
        check(page.get_by_text(re.compile("You can type in: Xavier's input, Dhanush's input, Ops input, Action output"))
              .count() == 1, "a Creator can type in every column")
        shot(page, "6_summary")
        sign_out(page)
        sign_in(page, DUMMY, DUMMY_PIN, avo=True)
        page.goto(BASE + "/avo-summary")
        settle(page, 2)
        check(page.get_by_text(re.compile("You can type in: Ops input, Action output")).count() == 1,
              "an ops person types only the ops input and action output")
        sign_out(page)
        sign_in(page, EMAIL, PIN)
        shot(page, "6_summary")

        print("6 · Phone size")
        pp = b.new_page(viewport={"width": 390, "height": 844})
        sign_in(pp, DUMMY, DUMMY_PIN, avo=True)
        cols = pp.locator('[class*="st-key-avrow_set"] [data-testid="stColumn"]')
        bx = [cols.nth(i).bounding_box() for i in range(cols.count())]
        ys = [r["y"] + r["height"] / 2 for r in bx]
        check(len(ys) == 5 and max(ys) - min(ys) < 40, "on a phone each reading stays one line (name, °C, camera, photo, x)")
        wide = pp.evaluate("() => { const m = document.querySelector('[data-testid=stMain]');"
                           " return [m.scrollWidth, m.clientWidth]; }")
        check(wide[0] <= wide[1] + 2, "nothing sticks out sideways on a phone")
        shot(pp, "7_phone_log")
        pp.goto(BASE + "/avo-quality")
        settle(pp, 2)
        wide = pp.evaluate("() => { const m = document.querySelector('[data-testid=stMain]');"
                           " return [m.scrollWidth, m.clientWidth]; }")
        check(wide[0] <= wide[1] + 2, "Quality view on a phone: the table scrolls inside its card only")
        shot(pp, "8_phone_quality")

        print("7 · Menus by role (11 Dec): Sales and Warehouse without Avo access")
        from seed import SALES, WAREHOUSE, OTHER_PIN
        ps = b.new_page(viewport={"width": 1440, "height": 900})
        sign_in(ps, SALES, OTHER_PIN)
        nav = ps.locator('[data-testid="stSidebarNav"]').inner_text()
        check("Create indent" in nav and "Upload PO" in nav and "Production sheet" not in nav
              and "Log inputs" not in nav and "transfer" not in nav.lower(), f"Sales menu: {' / '.join(nav.split())}")
        ps.goto(BASE + "/avo-quality")
        settle(ps, 2)
        check(ps.get_by_text("You don't have access to Avo Monitoring").count() > 0,
              "Sales opening an Avo address: no-access page")
        shot(ps, "9_sales_no_access")
        pw = b.new_page(viewport={"width": 1440, "height": 900})
        sign_in(pw, WAREHOUSE, OTHER_PIN)
        nav = pw.locator('[data-testid="stSidebarNav"]').inner_text()
        check("Production sheet" in nav and "Production Summary" in nav and "Create indent" not in nav
              and "Log inputs" not in nav and "transfer" not in nav.lower(), f"Warehouse menu: {' / '.join(nav.split())}")
        b.close()
    print(f"\n{len(problems)} problem(s)")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
