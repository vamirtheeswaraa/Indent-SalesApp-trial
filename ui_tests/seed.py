"""Sample data for the UI check (9 Dec): a local copy of the app with made-up lots, no Google sheet.

Writes .streamlit/secrets.toml (throw-away CI sign-in, local mode, no mails) and today's lots into data/.
Run from the repo root: python ui_tests/seed.py"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EMAIL, PIN = "ci-tester@example.com", "2468"   # only for this throw-away copy (CSV data, no real users)
CITY = "PTP Bangalore"
SALES, WAREHOUSE, OTHER_PIN = "ci-sales@example.com", "ci-wh@example.com", "1357"   # 11 Dec: menus by role

SECRETS = f'''owner_email = "{EMAIL}"
owner_initial_pin = "{PIN}"
pin_pepper = "ci-only-pepper"
master_source = "old"
'''

LOT_HEAD = ["entry_id", "saved_at", "saved_by", "production_date", "city", "parent_sku", "origin", "variety",
            "brand", "size", "box_kg", "pcs_per_box", "table_no", "boxes_moved", "stock_type", "executive",
            "taken_from", "lot_no"]


def main() -> None:
    now = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    day, at = now.date().isoformat(), now.isoformat(timespec="seconds")
    st_dir = ROOT / ".streamlit"
    st_dir.mkdir(exist_ok=True)
    (st_dir / "secrets.toml").write_text(SECRETS)
    data = ROOT / "data" / "seed"   # local mode copies data/seed into data/ on every start
    data.mkdir(parents=True, exist_ok=True)
    lots = [
        ["ci000001", at, EMAIL, day, CITY, "Apple", "NZ", "Fuji", "", "110C", "17.5", "110", "1", "15",
         "Unused Vendor Lot", "CI Tester", "", ""],
        ["ci000002", at, EMAIL, day, CITY, "Avocado", "Tanzania", "Hass", "", "22C", "4", "22", "4", "20",
         "Unused Vendor Lot", "CI Tester", "", ""],
        ["ci000003", at, EMAIL, day, CITY, "Grapes", "China", "Red Globe", "", "22mm+", "6.5", "", "2", "8",
         "Unused Vendor Lot", "Second Person", "", ""],
    ]
    with open(data / "Production_Actual.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(LOT_HEAD)
        w.writerows(lots)
    with open(data / "Grading_Executives.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["City", "Name", "Added by", "Added at"])
        w.writerow([CITY, "CI Tester", EMAIL, at])
        w.writerow([CITY, "Second Person", EMAIL, at])
    # 10 Dec: one open indent (Zepto, 3 items, delivery today) for the Upload PO window check
    head = (data / "Indent_Lines.csv").read_text().splitlines()[0].split(",")
    items = [("Avocado", "1PC - Snacky Avocado Imported", "Pcs", 100), ("Avocado", "1PC - Hass Avocado Imported", "Pcs", 60),
             ("Avocado", "2PC - Mini Avocado Imported", "Pcs", 40)]
    with open(data / "Indent_Lines.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=head)
        w.writeheader()
        for parent, name, lot, qty in items:
            w.writerow({"indent_id": "IN-001", "version": 1, "status": "Submitted", "submitted_at": at,
                        "submitted_by": EMAIL, "delivery_date": day, "city": CITY, "customer": "Zepto",
                        "store": "Zepto - Yalachanayakanapura", "expected_time": "10:30", "parent_sku": parent,
                        "customer_sku_name": name, "variety": "", "lot": lot, "qty": qty, "price": 1,
                        "amount": qty})
    import sys
    sys.path.insert(0, str(ROOT))
    from core.auth import hash_pin
    with open(data / "Access.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Email", "Name", "Role", "Status", "PIN_Hash", "Updated_At", "Updated_By", "City"])
        for who, role in ((SALES, "sales"), (WAREHOUSE, "warehouse")):
            w.writerow([who, role.title() + " Tester", role, "active", hash_pin(OTHER_PIN, "ci-only-pepper"), at,
                        EMAIL, CITY])
    import shutil
    for name in ("Indent_Lines.csv", "PO_Freeze.csv", "Access.csv"):      # output tabs are kept between starts: reset them
        shutil.copy(data / name, ROOT / "data" / name)
    print(f"Seeded {len(lots)} lots and 1 indent for {day} in {CITY}.")


if __name__ == "__main__":
    main()
