"""Open the TRIAL app with ?mirror=run so it copies the live data into the trial sheet (core/trial_mirror.py).

Run by GitHub Actions once a day (trial-mirror.yml on this repo's main branch). Needs no secrets: the trial app uses its
own Streamlit secrets. Wakes the app first if Streamlit Cloud put it to sleep.

    python scripts/wake_mirror.py [trial_app_url]
"""
import sys
import time

from playwright.sync_api import sync_playwright

URL = (sys.argv[1] if len(sys.argv) > 1 else "https://indent-salesapp-trial.streamlit.app").rstrip("/")
MARK = "MIRROR-RESULT:"
WAKE = "get this app back up"


def _texts(page):
    for frame in page.frames:
        try:
            yield frame, frame.inner_text("body", timeout=2_000)
        except Exception:  # noqa: BLE001 - frame still loading
            continue


def main() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"{URL}/?mirror=run", wait_until="domcontentloaded", timeout=120_000)
        end, woke = time.time() + 420, False
        while time.time() < end:
            for frame, text in _texts(page):
                if MARK in text:
                    line = next(ln for ln in text.splitlines() if MARK in ln)
                    print(line)
                    browser.close()
                    return 0 if ": ok" in line else 1
                if not woke and WAKE in text.lower():
                    frame.get_by_role("button").filter(has_text="back up").first.click()
                    print("Trial app was asleep: waking it up")
                    woke = True
            time.sleep(3)
        print("No answer from the trial app within 7 minutes")
        browser.close()
        return 1


if __name__ == "__main__":
    sys.exit(main())
