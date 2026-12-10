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
from seed import EMAIL, PIN  # noqa: E402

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


def add_photo(page: Page, button, pic: str) -> None:
    """Camera button → photo window → Choose from gallery → Use photo."""
    button.click()
    settle(page, 1.2)
    dlg = page.locator('[role="dialog"]')
    dlg.locator("[data-testid=stButtonGroup] button", has_text="Choose from gallery").first.click()
    settle(page, 1)
    dlg.locator("input[type=file]").set_input_files(pic)
    settle(page, 1.5)
    dlg.get_by_role("button", name="Use photo").click()
    settle(page, 1.5)


def sign_in(page: Page, email: str, pin: str, avo: bool = False) -> None:
    page.goto(BASE + "/")
    settle(page, 1.5)
    if avo:
        page.locator("[data-testid=stButtonGroup] button", has_text="Avo Monitoring").first.click()
        settle(page)
    page.get_by_label(re.compile(r"Work e-?mail")).fill(email)
    page.get_by_label(re.compile(r"^PIN")).fill(pin)
    page.get_by_role("button", name="Sign in").click()
    settle(page, 2.5)
    later = page.locator('[role="dialog"] button:has-text("Later")')
    if later.count():
        later.first.click()
        settle(page)


def sign_out(page: Page) -> None:
    page.get_by_role("button", name="Sign out").first.click()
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
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        page = b.new_page(viewport={"width": 1440, "height": 900})

        print("1 · Creator: Avo Access + daily input")
        sign_in(page, EMAIL, PIN)
        page.goto(BASE + "/avo-access")
        settle(page, 2)
        check(errors(page) == 0, "Avo Access opens")
        box = page.get_by_label("E-mail", exact=True)
        box.click()
        page.keyboard.type(DUMMY)
        page.keyboard.press("Enter")
        settle(page)
        page.get_by_label("Name", exact=True).fill("Avo Dummy")
        page.get_by_label(re.compile(r"^PIN")).fill(DUMMY_PIN)
        page.get_by_label(re.compile(r"^Warehouses")).click()
        page.get_by_role("option", name="PTP Bangalore · PTP Cheemachandra", exact=True).click()
        page.keyboard.press("Escape")
        page.get_by_role("button", name="Save person").click()
        settle(page, 2)
        shot(page, "1_access")
        check(any(r["Email"] == DUMMY and r["PIN_Hash"] and r["Facilities"] == "PTP Cheemachandra"
                  for r in rows("Avo_Access")), "dummy person saved with PIN and warehouse Cheemachandra")
        check(page.get_by_text(DUMMY).count() > 0, "dummy person listed under PTP")

        page.goto(BASE + "/avo-monitoring")
        settle(page, 2)
        part(page, "Logs")
        page.get_by_label("Xavier's input (one a day)").fill("DUMMY TEST: set Avocado Chamber 1 to 16C")
        page.get_by_role("button", name="Save input").click()
        settle(page, 2)
        check(any("DUMMY TEST" in r["Input"] for r in rows("Avo_Inputs")), "Xavier's input saved with its time")
        sign_out(page)

        print("2 · Avo-only person: log, view, reply, Sunday")
        sign_in(page, DUMMY, DUMMY_PIN, avo=True)
        check(errors(page) == 0, "Avo sign-in: no error")
        nav = page.locator('[data-testid="stSidebarNav"]').inner_text()
        check("Avo Monitoring" in nav and "Create indent" not in nav and "Home" not in nav,
              f"menu shows only Avo Monitoring ({' / '.join(nav.split())[:80]})")
        shot(page, "2_avo_login")
        check(page.get_by_label("City").count() == 0, "warehouse fixed from access: no City / Facility dropdowns")
        boxes = page.locator('[class*="st-key-avrow"] input')
        for i in range(boxes.count()):
            boxes.nth(i).fill(str(16 + i / 10))
            boxes.nth(i).press("Tab")
        settle(page)
        for i in range(5):
            add_photo(page, page.locator('[class*="st-key-avrow"] button:visible').nth(i), pic)
        shot(page, "3_filled")
        page.get_by_role("button", name="Submit reading").click()
        settle(page, 4)
        check(errors(page) == 0, "Submit reading: no error")
        rd = rows("Avo_Readings")
        check(len(rd) == 1 and rd[0]["Logged By"] == DUMMY and rd[0]["Department"] == "PTP" and bool(rd[0]["Logged At"]),
              "reading saved with its Logged At time (logged by the dummy, department PTP)")
        check(len(rows("Avo_Photos")) == 5, "5 photos saved")
        check(all(len(r["Data"]) <= 45000 for r in rows("Avo_Photos")), "each photo fits one sheet cell")
        check(page.get_by_text(re.compile(r"^Done ")).count() > 0, "the slot strip shows the chamber as Done")
        shot(page, "4_saved")

        part(page, "Logs")
        check(page.get_by_text("Captured at").count() > 0, "Logs shows the Captured at row")
        page.get_by_label("Ops response").click()
        page.get_by_role("option", name="Followed", exact=True).click()
        page.get_by_label("Note").fill("DUMMY TEST: done")
        page.get_by_role("button", name="Save response").click()
        settle(page, 2)
        check(any(r["Response"] == "Followed" for r in rows("Avo_Responses")), "ops response saved")
        check(page.locator(".av-ph img").count() >= 5, "the reading's 5 photos show in the app")
        shot(page, "5_logs")
        page.get_by_role("button", name="Open photos big").click()
        settle(page, 2)
        check(page.locator('[role="dialog"] img').count() == 1, "a photo opens big")
        page.locator('[role="dialog"]').get_by_role("button", name="Next").click()
        settle(page, 1.5)
        check(page.locator('[role="dialog"]').get_by_text("2 of 5").count() > 0, "Next moves to photo 2 of 5")
        page.keyboard.press("Escape")
        settle(page)

        part(page, "Sunday")
        for i in range(4):
            add_photo(page, page.locator('[class*="st-key-avfruit"] button:visible').nth(i), pic)
        shot(page, "6_sunday_four")
        page.get_by_role("button", name=re.compile(r"^Save Avocado Chamber 1")).click()
        settle(page, 3)
        sun = rows("Avo_Sunday")
        check(len(sun) == 1 and sun[0]["Chamber"] == "Avocado Chamber 1", "Sunday change saved (one joined picture)")
        ph = [r for r in rows("Avo_Photos") if r["Field"] == "sunday"]
        check(len(ph) == 1 and len(ph[0]["Data"]) <= 45000, "the 4 fruits are one photo that fits a cell")
        page.goto(BASE + "/indent")
        settle(page, 2)
        check(page.locator(".av-h").count() > 0 and page.get_by_text("Create indent").count() == 0,
              f"an indent address shows Avo Monitoring, not indents ({page.url.rsplit('/', 1)[-1]})")

        print("3 · Phone size: Log fits one screen")
        pp = b.new_page(viewport={"width": 390, "height": 844})
        sign_in(pp, DUMMY, DUMMY_PIN, avo=True)
        bb = pp.get_by_role("button", name=re.compile(r"^Submit")).bounding_box()
        check(bb is not None and bb["y"] + bb["height"] <= 844 + 120,
              f"Submit within about one phone screen (bottom at {int(bb['y'] + bb['height']) if bb else '?'} px)")
        cols = pp.locator('[class*="st-key-avrow_set"] [data-testid="stColumn"]')
        ys = [cols.nth(i).bounding_box()["y"] for i in range(cols.count())]
        check(len(ys) == 3 and max(ys) - min(ys) < 20, "on a phone each reading stays one line (name, °C, camera)")
        wide = pp.evaluate("() => { const m = document.querySelector('[data-testid=\"stMain\"]');"
                           " return [m.scrollWidth, m.clientWidth]; }")
        check(wide[0] <= wide[1] + 2, "nothing sticks out sideways on a phone")
        shot(pp, "7_phone_log")
        part(pp, "Logs")
        shot(pp, "8_phone_logs")
        part(pp, "Sunday")
        shot(pp, "9_phone_sunday")
        b.close()
    print(f"\n{len(problems)} problem(s)")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
