# CLAUDE.md: MT Indent app (project context for Claude sessions)

Last updated: 21 Nov 2026. Owner of this work: MT Direct Sales team, Ninjacart (PTP Bangalore).

Read automatically by Claude Code. Keep it current when rules change.
The live user list and e-mail lists are NOT kept here (this repo is public); see the app's Access tab.

> **No secrets in this file, the repo or chat.** The service-account key, PINs, `pin_pepper`
> and the SMTP App password live **only** in Streamlit Cloud → app → Settings → Secrets.
> Never paste them into chat, commit them, or type them into forms for the user.

> **Before planning any change to how the app stores data — above all a migration
> plan — read `docs/sheets/`.** Those files record what is *actually* in the three
> live Google Sheets, audited read-only, as opposed to what `core/schema.py`
> declares. They are not the same thing. `docs/sheets/README.md` is the index; in
> each file the **Constraints for the migration** section comes first and lists the
> facts an implementation has to respect, and the **Not verified** section says what
> the audit did not establish.
>
> **These audits expire.** Every file carries the date, time and commit it was
> checked against — currently **2 December 2026, 16:30 IST, commit `e025edd`**. The sheets are edited
> daily by people outside this repo, and this app ships several times a week, so a
> plan written against a stale audit is worse than one written against none: it
> looks verified and is not. **Before writing or reviewing a migration plan,
> re-run the audits** (method in `docs/sheets/README.md`, read-only, about twenty
> minutes). If you cannot, say so in the plan and mark every schema claim as
> unconfirmed rather than presenting a stale tab list as a checked one.

> **Adding a Google Sheet to the code? Register it in the same change.** Every spreadsheet the app
> opens must be listed in **`core/sheet_registry.py`** (`SHEETS`: a short name such as `ops_pun`, its ID,
> what it is; plus any tabs the app needs in `NEEDS`) **and** have a row in
> **`docs/sheets/sheet-inventory.md`** (the row must show the start of the ID). If you forget,
> `python -m pytest -q` fails with *"A Google Sheet in the code is not in the sheet register"* and names
> the ID and file: add those two lines and run the tests again. Run the tests **before** pushing: GitHub
> runs the same check after a push to `main` (red ✗ + e-mail), but by then the code is already on `main`.
> Every request to a registered sheet is counted in the hourly line (`quota_sheets=`), and the 8 AM run
> reports missing tabs (`tabs:`). See `docs/sheets-monitoring.md`.

---

## 1. What the app is

The **MT Indent** app is a Streamlit web app for the Modern Trade (MT) Direct Sales team:

- Sales staff place **indents** (orders) for each customer store and delivery date.
- The team uploads the customer's **PO** against each indent.
- The warehouse uses the **Production** and **Batching** sheets to produce and dispatch.
- E-mails go out hourly (production report) and on every PO (SO/PO mail).

Customers: Zepto, Swiggy, Zomato, Firstclub, Namdhari, Flipkart, More, and others.

Main city: **PTP Bangalore**.

Products include Apple (with varieties), Avocado, Blueberry, Kiwi, Mandarin/Orange, Grapes,
Longan/Litchi and Grapefruit.

## 2. Systems and connections

| Piece | Where | Notes |
|---|---|---|
| **Code (GitHub)** | `vamirtheeswaraa/Indent-SalesApp`, branch `main` | Commit/push only to `main` of this repo. |
| **Hosting** | Streamlit Community Cloud: https://indent-salesapp.streamlit.app | Redeploys automatically on push to `main`, in about 1 minute. The direct app path (no iframe) is `https://indent-salesapp.streamlit.app/~/+/<page>`. |
| **Database** | Google Sheet `1cxOtb4Q4CQsgkYzdnCgetsQsibKFlpmzsKeV6yUoTuA` | Reached through a Google service account using `gspread`. The service account's `client_email` must have **Editor** on the sheet. |
| **E-mail sending** | Gmail SMTP, the team sender account with a Google **App password** | Port 587 STARTTLS, falling back to 465 SSL. The values `smtp_user`/`smtp_password` are kept in Streamlit Secrets. An unused older App password named "MT Indent" should be revoked; the one in use is "MT Indent mail". |
| **Mail schedule** | cron-job.org (exact, every hour 7:54-13:54 IST → workflow_dispatch) + GitHub Actions `.github/workflows/hourly-indent-mail.yml`, cron `30 2-8 * * *` UTC as backup | **Needs no GitHub secrets.** It runs `scripts/wake_and_send.py`, which uses Playwright to open `https://indent-salesapp.streamlit.app/?hourly=run` and wakes the sleeping app if needed. The app then sends that hour's e-mail with its own secrets. The app sends the production e-mail only at the send hours (default 8 AM), once (deduplicated via `Mail_Log`); other runs do nothing. Tested OK on 16 Nov 00:45: the app answered "outside the 8 AM-2 PM window". |
| **PO PDFs in Drive** | Optional `po_drive_folder_id` (a Shared-drive folder) | When it is not set, only the file name is recorded. |

### Streamlit secrets: key names only (the values stay in Streamlit)

Keys:

- `sheet_id`, `owner_email`, `owner_initial_pin`, `pin_pepper`, `master_refresh_minutes`
- `gcp_service_account_json` (the full JSON key, between triple quotes)
- `smtp_user`, `smtp_password`, `po_mail_to`

Optional keys:

- `edit_cutoff_days` (default 0), `edit_cutoff_hour` (23; was 14 until 18 Nov)
- `session_hours` (24), `delivery_days_ahead` (1)
- `delivery_from`/`delivery_to` (10:00/20:00)
- `hourly_mail_days` ([0]), `hourly_mail_from` (8), `hourly_mail_to` (14)
- `show_spec`, `variety_parents` (["Apple"]), `po_drive_folder_id`

The template is in `.streamlit/secrets.toml.example`. Never commit `.streamlit/secrets.toml`.

Simple `name = value` lines must come **before** any `[section]`. Duplicate keys break the TOML: this happened once with old smtp lines and was fixed.

### Tooling notes for Claude

- **15 Dec 6 PM (user): TRIAL FIRST, live on command.** Changes from the "Trial" chat are built and pushed to this
  trial (`sheet-logic-rebuild`) and the trial app is rebooted; they go to live `main` **only when the user says so**
  (later the same day): then cherry-pick the trial commits onto live, run the tests, push, reboot both apps. This
  replaces the 10-15 Dec "live first, then trial" flow below. Since 15 Dec 4:20 PM the trial code = live, and the
  trial sheet is overwritten with all live data every hour (`core/trial_mirror.py`, workflow "Trial data copy"),
  so test entries typed in the trial disappear at the next copy.

- **Live and trial stay in step (user, 11 Dec 2026).** Every change pushed to `main` here must also go into the
  trial: repo `vamirtheeswaraa/Indent-SalesApp-trial`, branch `sheet-logic-rebuild`
  (https://indent-salesapp-trial.streamlit.app), in the same session: cherry-pick the commit(s) (`git cherry-pick -x`),
  keep the trial's own look / pages and its safety switches (no mails, no dispatch-sheet sync, no alerts), run the
  tests, push, and reboot the trial app (share.streamlit.io → indent-salesapp-trial ⋮ → Reboot). Master data added
  to the live sheet (All Cux City, New, Mapping Whole, Customer List, Apple Varity, PO_Item_Map, Delivery_Times,
  Brand_Master, Grading_Executives) is copied to the trial sheet `1FJ2KZZLNRpJR6kepDfwKGuGxzk7EVCwv0L8dNoCBDFM` too
  (11 Dec: those tabs were copied whole; the trial's earlier ones are kept as `Old11Dec_<tab>`). Indents, POs and
  other day data are NOT copied: the trial keeps its own test entries.

- **Auto-redeploy stopped on 23 Nov** (pushes reach GitHub but the app keeps the old code). After every push,
  **reboot from Chrome**: share.streamlit.io (signed in as GitHub user Kathiramirtheeswaraa, user-approved
  24 Nov) → workspace menu top-left → **vamirtheeswaraa** → indent-salesapp ⋮ → Reboot → Reboot.
  The app is back in ~1 min (first load may show an error page; reload). No data is touched.

- The GitHub API for Actions and secrets is blocked from the Claude cloud proxy, so use Chrome (Claude in Chrome) for anything in the GitHub web UI.
- File uploads into Chrome from the user's computer need the user to pick the file. Use the **paste box** on the Import indents tab instead.
- In Chrome, the app runs in a same-origin iframe. Open `/~/+/<page>` to work on it directly.
- Glide data-editor cells: click, Enter, type, Enter.

## 3. People, roles and e-mail lists (live, 16 Nov 2026)

Sign-in is **e-mail + PIN** (4–6 digits, hashed with `pin_pepper`). A sign-in lasts 24 h. It is kept in localStorage plus a one-time `?s=` token, so a refresh keeps the user signed in.

| Role (sheet value → shown as) | Can do |
|---|---|
Shown in this order in the pickers (21 Nov): **Warehouse, Sales, Owner, Creator** (sheet values unchanged).

| Role (sheet value → shown as) | Can do |
|---|---|
| `warehouse` → Warehouse | Production sheet, Batching sheet and Hourly tracker only (for their cities; empty = all). Cannot make indents. |
| `sales` → Sales | Create/edit indents and upload POs, limited to their **cities** (empty = only their own indents). **No** production, batching or tracker pages. |
| `owner` → **Owner** | Everything **except** Import indents, Start fresh and the E-mails tab, **only in his cities** (City column; empty / "All cities" = all). The **Access page only if Admin_Page = yes** (Access tab column; set by the Creator, default no). On Access he sees/adds/edits only Warehouse and Sales users in his cities and can never give Owner or Creator. |
| `owner_full` → **Creator** | Everything, all cities. Only the Creator gives Owner/Creator, sets an Owner's cities and Access page, and sees the **E-mails** tab. The `owner_email` in secrets is always the Creator. |

- City picker on Access: an **All cities** tick + the city list (Owner: empty = all; Sales/Warehouse: every city listed).
- A user mapped to one city has no City filter on production.
- The `owner_email` in secrets can always sign in (as Creator).

## 4. Google Sheet: tabs and columns (the "database")

The app reads columns **by header name**, ignoring case, spaces, `-` and `_`. Column order does not matter.

> This section is the *intended* shape, and it lags the code. For the *observed*
> shape see `docs/sheets/main-database.md` (audited 2 Dec 2026): 34 tabs against 30
> declared in `schema.TABS`, five app-written tabs that `TABS` does not list, an
> external inventory feed no code in this repo references, and the columns as they
> really stand. Two known gaps in the list below: `Indent_Lines` also has `facility`
> and `remarks`, and the tabs added after 21 Nov (`Production_Actual`,
> `Processed_Table`, `Brand_Master`, `Grading_Executives`) are not described here.

### Input/master tabs (maintained by the team; the app reads them every 5 minutes, cached)

- **All Cux City**: the master list of customer SKU names. Columns: City, Customer, Parent SKU, Classification, Customer SKU Name.
  - Classification = the variety for Apple; when it equals the parent, there is no fixed variety.
  - Optional columns: `Lot`/`UOM`; `<Parent> Variety` (e.g. "Apple Variety") listing the varieties.
  - The live sheet now holds every SKU used in the 16 Nov indents (131 SKU names).
- **Mapping Whole**: the spec per origin. Columns: City, Customer, Parent SKU, Customer SKU Name, Spec-Origin, Spec-Size.
  - Optional columns: Active (Y), Grade (Spec-Grade), Box Kgs (Box-Kg), Lot/UOM.
  - Default active origins: Avocado Tanzania, Blueberry Peru, Mandarin RSA.
- **Customer List**: the stores. Columns: `Customer List` (customer), `Store names`, optional `City` (no city = every city).
  - Stores include Zepto - Yalachanayakanapura, Swiggy WH1, Swiggy WH2, Flipkart, FIRST CLUB PTP BLR, More_BLR EKRAJPURA, and Namdhari (store not given). The last was added 16 Nov; rename it when the real store is known.
- **Apple Varity / Apple Variety** tab (optional): the list of Apple varieties. The default list is used when there is none.
- **SKU_Map / Store_Map / Varieties**: legacy fallbacks, used only when All Cux City / Customer List are absent.
- **Access**: columns Email, Name, Role, Status (active/revoked), PIN_Hash, Updated_At, Updated_By, City (comma list), Stores (unused), Admin_Page (yes/no, Owners only; added 21 Nov). It is edited only from the app.

### Output tabs (written by the app, append-only)

- **Indent_Lines**: one row per item per version. Columns:
  - indent_id, version, status (Submitted / Locked / Frozen / Cancelled), submitted_at, submitted_by
  - delivery_date, city, customer, store, expected_time
  - parent_sku, customer_sku_name, variety, lot, lot_size, qty, price, amount
  - change_note
- **Change_Log**: changed_at, indent_id, from_version, to_version, changed_by, change_type (header_changed / line_added / line_removed / qty…), customer_sku_name, field, old_value, new_value.
- **PO_Freeze**: indent_id, version, po_file_name, po_customer, po_store, confirmed_by, confirmed_at, po_file_link, po_number, po_total_qty, po_lines, kind (po / end = End of POs), po_qty_json (this PO's qty per SKU).
- **Drafts**: draft_id, user_email, updated_at, payload_json. Autosaved drafts; the "draft restored" message was removed.
- **Mail_Recipients**: Email, Name, Team (Ground/Central), Hourly_Indent, SO_PO, Cities, Customers, Stores, Active, Updated_At, Updated_By. Customers and Stores are ignored now.
- **Mail_Log**: sent_at, kind (hourly / so / sample / test), slot, to, status, detail.
- **Production_Sheet / Batching_Sheet**: snapshots published by the owner from the Production/Batching pages.
- **Backup_YYYYmmdd_HHMM_<tab>**: made by Start fresh. The 15 Nov ~22:38 reset backed up Indent_Lines (36 rows), Change_Log (21), PO_Freeze (3) and Drafts (4).

## 5. Business rules (all agreed with the user)

### Indents

- Indent numbers are unique and running: **IN-001, IN-002…**. Only `IN-` ids are counted, and they restart after Start fresh.
- Delivery date is **today or tomorrow** (`delivery_days_ahead` = 1). New indents and edits are allowed until **11:00 PM IST on the delivery day** (the cutoff; was 2 PM until 18 Nov, user moved it to 11 PM).
- There is one indent per city + customer + store + delivery date. A duplicate is refused and the user is pointed to the existing indent.
- An expected delivery time is required: a 30-minute slot from 10 AM to 8 PM, or typed in.
- **Lot** is detected from the SKU name: Kg; gm/g/pack → Pack; pc/pcs → Pcs; box → Box; tray → Tray. A Lot/UOM column in the master overrides it.
- Qty must be a whole number. The price must be above 0.
- **Apple needs a variety.** 21 Nov: **the name wins** when it names one (Royal Gala → Gala, Granny / **Green** → Granny Smith, Queen → Queen, Red Delicious → RD; `masters.name_variety`), else the New tab, else All Cux City, else the user picks. The list = the sheet's Apple Varity list **plus** the full built-in list (the sheet had only Gala, Envy, so Granny Smith / Queen could not be found).
- **Attach the order (18 Nov)** — pictures switched OFF for now (secret `read_pictures`, default false; Excel
  and PDF only) — on Create / edit indent (above the unchanged Add item form; `pages_src/attach.py`,
  `core/order_reader.py`): a **picture** (free OCR: Tesseract, `packages.txt` tesseract-ocr; weak on angled phone
  photos — 18 Nov test: ~7 of 22 lines; better on screenshots), an **Excel** (Zepto format → the column of the
  chosen store, or any sheet with item + qty columns) or a **PDF** (po_reader). Lines are matched (po_reader.match,
  incl. a fuzzy letters-only fallback for OCR text) and put in the item list: 🟡 check (best guess / low OCR
  confidence), 🆕 new item (Parent SKU exists, e.g. Apple Fuji, Garlic once in the master), **red** = not readable
  or a **new Parent SKU (e.g. Mango) → never added automatically, needs real attention**: pick the SKU + qty or
  remove; Submit waits for red lines. File total vs read total is checked. Nothing is saved before Submit.
  **Exact names only (18 Nov, user):** a file line maps to our SKU only when its name in our style
  ("Kiwi Sungold - 2 PIECE" → "2PC - Kiwi Sungold") is exactly in the master (case/spaces ignored); no fuzzy
  matching on attach. Anything else → 🆕 new SKU (added on Submit) or red (new parent). A **"File vs item list"**
  table shows every file line, our SKU name and the change (✓ exact / 🆕 new, blue / 🔴 needs you). On edit,
  saved items not in the file are listed (set them to 0 if the file replaces them).
- **New items → master (anyone, on Submit/Update)**: `core/master_add.py` appends them to All Cux City and the New
  tab; in the New tab Spec-Repacking / Spec-Size / Spec-Origin (+ variety when Apple has none) are coloured
  **yellow** (highlight only; no Status text, user 18 Nov). Production shows such SKUs as
  **"mapping not done (name)"** (qty kept, own line, listed in the warning) until Spec-Size or Spec-Repacking is
  filled. Variety for an indent line also comes from the New tab's variety column now.
- **Item list (18 Nov)**: one table (data_editor): Parent SKU, Customer SKU name, Variety (choose for Apple when not
  fixed; also a picker under the table), Lot, Lot size, Qty, Price, 🗑 (Line total + order value hidden while every
  price is 1; secret `show_amounts` to show them later); saved items cannot be removed (qty 0).
- **Editing a saved indent:**
  - City, customer, store and delivery date are locked.
  - Saved items cannot be removed, only set to **qty 0**; only qty and price are editable.
  - New items can be added.
  - Every save is a new version, recorded with a Change_Log entry.
- **Deleting:** nobody deletes items or indents, **except an owner**, who can delete (cancel) an indent until **T-2**, even after the cutoff. Deleted indents are kept as Cancelled.
- The "Edit qty / price" action is on All indents.
- **All indents cards (19 Nov)**: the table is replaced by one card per indent (max 40) listing every line item
  (qty > 0) with **Edit** and **Delete** per line (Delete = qty 0, history kept; anyone who can edit the indent,
  before the cutoff and before a PO/lock), **Add item** (dialog: Parent SKU → this customer's SKUs not on the
  indent, variety for Apple, qty, price), Upload PO and **Open** (full detail: versions, change log, PO, lock,
  change date, delete indent). The customer pill shows only that customer's cards.
- **All indents filters (18 Nov)**: buttons on top like Create indent: Delivery date (Yesterday / Today (default) /
  Tomorrow / All dates), City (only when >1 city), Customer (with counts); then Search + Status.

### PO upload

- Upload PO is on Home, on All indents and as its own page. It has cards, filters (Show / Delivery date / City / Search / Customer) and 3 tiles.
- PO number is optional. The user enters the PO qty per item.
- **A PO that differs from the indent is still uploaded (17 Nov)** and the difference is **flagged**: qty
  differences, indent items not on the PO (blank = not on it), PO-only items (entered in the dialog). Shown on the
  indent's PO tab, in the SO/PO mail (PO qty + Diff columns) and in the tracker's **Indent vs PO** view.
- Most customers: one PO → indent **Frozen** and the **SO/PO e-mail** goes out at once (PDF + Excel).
- **Multi-PO customers** (secret `multi_po_customers`, default ["Swiggy"] = WH1/WH2): any number of POs, each
  e-mailed; the indent stays open until **End of POs** is pressed, which freezes it and shows the differences
  (all POs summed).
- **PO reader (17 Nov)**: `core/po_reader.py` (pdfplumber) reads the item table of a text PDF exactly (qty, code,
  unit cost, value), fills the PO number, checks qty × cost = value and lines = PO total, and matches lines to our
  SKUs: 1) **PO_Item_Map** tab (Customer, PO Item Code, PO Item Name, Customer SKU Name; filled automatically when a
  user picks/confirms a SKU), 2) same words + same pack ("2PC - X" = "X - 2 pcs (…)"), 3) close name ("? check").
  **PO lines are matched to the indent's own items first** (same words; pack may be written differently, e.g.
  "Kiwi Sungold - 2 pcs" = "1Pack - Kiwi Sungold"), then to the master (the live master has look-alike names
  that made matches ambiguous on 17 Nov: IN-001's PO was read right but 7 items didn't match). The check is
  only: same Customer SKU Name (spaces/case ignored) → same qty? An item not on the PO shows a **blank** PO qty
  ("Not on PO"), never 0. **Owner: Replace PO** on a frozen indent (one-PO customers): only the latest PO counts;
  e-mail again is optional (off). The user reviews "Our SKU" per line, then uploads. Scans/photos give no lines → type quantities by hand.
  Swiggy: PO number M… = WH1, B… = WH2 (secret `po_store_prefixes`); a mismatch with the indent's store is shown.
  Tested on the 4 sample POs: Zepto 22/22 lines read, totals ✓, 20 matched by name.
- **Lock** (manual freeze, "processing started"): status **Locked**: no edits, still waiting for its PO; a later
  PO upload still freezes it and sends the SO/PO mail.
- **Zepto cutoff = 11 PM like everyone** (18 Nov; was 1 AM). Per-customer override still possible via secret `customer_cutoff_hours` (default {} now).

### Production, batching and tracker (owner + warehouse only)

- **Production sheet** (16 Nov, third version): its base is the **New** tab of the Google Sheet, filled by hand,
  one row per SKU name: City, Customer, Parent SKU, Customer SKU Name, variety, Spec-Repacking, Spec-Size,
  Spec-Origin (matched to indent lines by City + Customer + Customer SKU Name, ignoring case/spaces; a row with
  no City matches every city). All customers together. Columns:
  City, Parent SKU, Variety, Repacking, Spec-Size, Lot Size, Qty, **Total**, then **Boxes @ count 1..n**.
  Spec-Origin is **not** shown and not used to split rows.
  - One row per City + Parent SKU + Variety + Repacking + Spec-Size + Lot Size; Qty is the sum.
  - **Variety only for Apple** (`variety_parents`); every other parent shows no variety.
  - **Total** clubs every customer for the same City + Parent SKU + Repacking + Spec-Size + Lot Size:
    Kg packs ("1 Kg", plain Kg lot) → total **kilos** ("700 Kg"), never repacking units (box kg not known yet;
    the team converts by hand). Others → repacking units, no conversion: 10 + 20 two-piece packs = "30 Punnet".
  - **Boxes @ count N**: one column per count in Spec-Size (22C, 24C → 2 columns; Snacky apple has 4). Only for
    piece lots (1 Pcs, 2 Pcs): boxes = club pieces ÷ count, rounded up, shown as "22C: 20". Blank for kg, gm,
    pack or box lots and for sizes that are not counts (16mm, Blue, RSA 2,3: counts must be ≥ 10).
  - Lot Size comes from the SKU name (e.g. "2 Pcs", "1 Kg"), else the lot.
  - A SKU name missing from New shows Spec-Size "not in New tab (name)", is never clubbed, and is listed in a
    warning on the page.
  - Tiles: only Indents, Delivery points, Customers (no per-unit tiles).
  - **No** customer names, Customer SKU Name or customer-specific logic.
  - The page has **two views** (tabs): **By spec size** (the table above) and **Make-ready list**.
- **Make-ready list** (production page, 2nd view; for the ground team): all customers **and all sizes** together,
  one row per City + Parent SKU + Variety (Apple only) + Repacking + Pack. Columns:
  (City only when several cities) Parent SKU, Variety, Repacking, Pack, Make ready, Fruit needed.
  - Pack = lot size from the SKU name (1 Pcs, 2 Pcs, 200 gm, 1 Kg, 1 Box).
  - Unit packs (Punnet, Pack): Make ready = number of packs ("50 Punnet"); Fruit needed = pieces for piece
    packs (10 × 2 Pcs = "20 pcs"), kilos for kg packs, **blank for gram packs** (the packet count is the answer).
  - **Loose**: Repacking Tray/Box/Crate with a piece or kg pack → the fruit goes in loose: "7 pcs loose"
    (More's 7 avocados into trays, NOT 7 trays), "700 kg loose".
  - **Spec Size** (17 Nov 3 AM, ONE last column, approved): a count = fruit per box/tray. Piece packs → boxes at
    each count of the New-tab spec, rounded up: 900 pcs at "90, 100" → "90C: 10 Box | 100C: 9 Box". Avocado and
    Blueberry say **Tray** (`tray_parents`). **Blueberry is always "Punnet"** (Pack column too, whatever the gram
    size) and 12 punnets = 1 tray (`punnets_per_tray` {Blueberry = 12}): 119 punnets, 16mm → "16mm: 10 Tray".
    Kg packs "18C: 70 kg"; gram/box packs → the spec only. SKUs in one row with different specs → one part each.
    Later: 10 kg box for 56/60-count trays.
  - The pack itself a container ("1 Box", Namdhari green apple) → "10 Box", Fruit needed blank. **Known gap**
    (user asked to be reminded): box packs have no kg/pieces yet; fix later.
  - Mapping Whole / spec labels are only a fallback for the Batching sheet when there is no New tab. A permanent
    master for production is to be fixed later (user: "take it from New for now").
- **By customer** (19 Nov, user-approved; 3rd tab on the Production page): one section per customer + city, **all its
  stores clubbed** (Swiggy WH1 + WH2 = "Swiggy · WH1 + WH2"), **cold-room stores apart** ("Swiggy Cold Room").
  **One row per exact Customer SKU Name** (only case/spaces ignored; Snacky Avocado and Avocado never clubbed).
  Columns: Parent SKU, Customer SKU Name, Variety (only when any), Repacking, Spec-Size (that line's own New-tab
  spec, e.g. "22C, 24C"; "to fill" / "not in New tab"), one qty column per store, Total, **At spec** (boxes/trays
  at each count for piece packs, kg for kg packs, Blueberry 12 punnets a tray); Total row. **No Origin.**
  PDF = one customer per page, Excel = one sheet per customer. `production_calc.make_ready_by_customer`,
  `customer_group`, `_spec_cells`. Also mailed every hour as a **second PDF** (`Production_by_customer_*.pdf`).
- **D+1 customers** (17 Nov 2:30 AM; secret `next_day_customers`, default {Zepto = ["Bangalore"]}, a word of the
  city; per customer/city, more later): their rows are **left out of the main production tables** for the selected
  date and shown in their own section at the bottom: **Today's order** (delivery = selected date) above, **Next-day
  order (process today)** (delivery = date + 1) below; each with Make-ready list / By spec size + CSV/PDF.
  The production e-mail is unchanged (all customers).
- **Batching sheet:** **one table** with columns City, Customer, Delivery point, Parent SKU, **Customer SKU Name**, Variety, Lot, Lot Size, Spec, Qty, Indent. Downloads: PDF/Excel/CSV.
  - **Temporary (16 Nov)**: when the New tab exists, Spec = New tab Spec-Size, Variety = Apple only (New tab first),
    Lot Size as on production, so batching matches the production sheet; missing SKUs show "not in New tab (name)"
    and are listed in a warning. Without a New tab it falls back to Mapping Whole. The user will decide the
    permanent master (where production and batching pull from) later.
- **Hourly tracker (19 Nov v3, user-approved; `core/tracking.grid`, `pages_src/tracker.py`)**: ONE view. Filters:
  delivery date, city (>1), customer pills with counts, "Only changed items" toggle (off = every SKU). Customer
  (A-Z) → store/indent header (entered, edited times, PO time, items, qty, changes) → every item. Columns every 30
  min from 8 AM (+ Now) and a last **PO vs indent** column (No PO yet / "PO n · Match" green / "PO n · −3" red).
  Cell = qty; **only in the half hour it changed** the change in brackets: green (+46), red (−50), yellow (±) =
  changed and back. After that the qty stays **yellow** (went up) or **red** (went down) **until the PO**; from the
  PO (status Frozen) on, plain. An item entered and changed in the same half hour is compared with what was first
  entered; an item added to an existing indent shows (+qty). PDF (one customer per page) + Excel downloads.
  Old tabs (By customer / By store / Indent vs PO) removed. **Not in the mail yet** (user will decide later).
  **26 Nov (from the trial branch, user)**: columns every 30 min from 8 AM **till 7 PM** (secret `tracker_until`,
  default 19; mail hours unchanged) and a **future delivery day is tracked on today's clock** (tomorrow's
  orders entered today show up as they come in) (`tracking.until_hour`, `points`).
  **26 Nov 6 PM (user): a PO is tracked like an edit**: from the half hour a PO is uploaded (PO_Freeze
  confirmed_at) the cell shows the **PO qty** with **(PO +940)** / **(PO −50)** in that half hour, then stays
  yellow / red; a PO equal to the indent turns the item plain; **—** = not on the PO; PO-only items show from
  their PO. Swiggy (multi-PO): an item takes the PO total once it is on a PO; items on no PO keep the indent qty
  until End of POs. A frozen indent whose PO has no item qty stays plain as before (`tracking._po_events`).
  **26 Nov 6:15 PM**: items on a PO that are not on the indent show for **every** customer, Swiggy included
  while more POs are coming (name in red, "Not on indent · PO n", cells from their PO with (PO +n)).
- **Production e-mail content (21 Nov)**: **Production by customer only** (see 21 Nov night).
- The City/SKU report was removed.

### Home page

- Fits one screen on laptop and phone.
- One row holds: the title + scope, a Today/Tomorrow switch, Create indent, and Upload PO · n.
- City pills appear when there is more than one city.
- 3 tiles plus a green/yellow bar.
- One compact line per customer: green "PO uploaded" or yellow "Waiting for PO · n".
- No Amount/Edits tiles and no yesterday.

### E-mails (formats must stay consistent)

- **Production e-mail** (list "Production e-mails", Team = Ground; was called "Indent e-mails"): **every hour
  8 AM-2 PM IST, exactly on the hour** (secret `production_mail_hours`, default = hourly_mail_from..to = 8..14;
  16 Nov: briefly 8 & 9 only, so 10 AM was missed; user wants every hour, no gaps). Exact timing: **cron-job.org**
  starts the GitHub workflow (workflow_dispatch, via a token kept only in cron-job.org) every hour 7:54-13:54 IST
  (cron-job.org account kathiramirthees@gmail.com, job "MT Indent production mail (hourly 8 AM-2 PM IST)", crontab
  `24 2-8 * * *` UTC, POST .../actions/workflows/hourly-indent-mail.yml/dispatches body {"ref":"main"}, classic
  token "MT Indent exact mail trigger (cron-job.org)" of GitHub user Kathiramirtheeswaraa, repo scope, no expiry;
  test run 16 Nov 08:39 → 204 OK); the
  job wakes the app, waits until hh:00:00 and opens `?hourly=run`. Backup: GitHub's hourly schedule (often 10-60
  min late; on 16 Nov it never fired at all, so cron-job.org is the real trigger). The app accepts a run from 5 min before a send hour to 3 h after (later slot wins) and sends each slot
  once via Mail_Log. 16 Nov: GitHub's scheduled 8 AM run never came; the mail was sent by a manual run at 8:11. Content: **both tables**: 1) Make-ready list, 2) By spec size, in the body and as PDF
  (two sections) + Excel (two sheets), per recipient, scoped by their cities. No customer-level section, no
  batching. Recipients are added by the user in Access → E-mails.
- **SO/PO**: sent on every PO upload to the PO list. **Attachments (17 Nov): only the PO as PDF (the customer's
  uploaded file) + the PO as Excel** (`PO_<indent>_<po no>.xlsx`: items, indent qty, PO qty, Diff). No SO PDF.

### Owner tools

- **Bulk download** (REMOVED 28 Dec, user: nobody uses it; was owners only) on All indents and Upload PO: tick "Select all" or pick indents. It downloads one Excel with two sheets: **Indents** (one row each, including the PO number) and **Lines** (every item).
- **Add SKUs** (Access tab, owners; 18 Nov): paste SKU names (order style or ours) for a city + customer →
  preview table (editable Parent SKU / our name; ✓ already in master by exact name / 🆕 will be added / 🔴 pick an
  existing Parent SKU) → "Add to the sheet" writes
  them to All Cux City + New tab (yellow spec cells only, no status text) via `master_add.add_items`. `pages_src/add_skus.py`.
  19 Nov: an **Origin** column (country from the name, else the parent's most used origin in New; editable;
  "Tanzania, Kenya" = one New-tab row per origin, first = in use — production reads the first row). When "Our SKU
  name" differs from the pasted name, the pair is saved to PO_Item_Map, and **Attach the order** uses that exact
  saved name first (e.g. Zomato "BH-Valencia Navel Orange Imported, (350) g" → "3PC - BH-Valencia Navel Orange
  Imported"). Zomato style names: "BH - Green Kiwi, 3 pieces" → "3PC - BH - Green Kiwi".
- **Fill empty New-tab rows from Mapping Whole** (Access → Add SKUs, expander; 19 Nov; `core/fill_new.py`): every
  New-tab row with no Spec-Size and no Spec-Origin gets the closest Mapping Whole SKU (same name, else same parent
  + most alike name, same pack preferred): its Active (else first) origin + size fill the row, repacking from the
  reference's New row; other origins → extra New rows. Editable preview, then "Write".
- **Add a store** (Access → Add SKUs, expander): City + Customer + Store → Customer List (how a new city starts).
  18 Nov: PTP Hyderabad and PTP Mumbai added with Swiggy, Zepto, Zomato (placeholder stores "<Customer> - <City>").
- **Import indents** (Access tab; **Creator only**):
  - Input is an Excel upload or rows pasted as text (tab, `|` or comma separated, header first).
  - Columns: Delivery date, City, Customer, Store, Parent SKU, Item / Customer SKU Name, Qty, and optional Price/Rate.
  - Options: one city for all rows, one price for all rows (default **1**) or the file's price, and the expected time.
  - Each customer + store + date becomes one indent.
  - If the store isn't found and the customer has **one** store in the master, that store is used.
  - Missing SKUs/stores can be added to All Cux City / Customer List first. Creating indents is blocked until they are added.
- **Zepto Excel upload** — **page removed 18 Nov** (Attach the order on Create indent handles Excel/PDF for every
  customer); `core/zepto_import.py` is kept for the reader. Old notes: (17 Nov; Zepto in the
  Bangalore city only): Zepto's indent Excel (Product Name, UOM, EAN, Pack Date, one qty column per warehouse
  "… Final", Summation). Each warehouse column with qty → one indent; store picked per column (guess: HSK →
  Yalachanayakanapura, NLM → Nelamangala). **Delivery date is picked on the page** (default = the file's Pack Date;
  yesterday/today/tomorrow; owners may pick a closed day = retro order, `submit_new(retro=True)`; 17 Nov: an
  order meant for 17 was created for 18, hence this);
  price for every line (default 1); expected time. Products matched like PO lines (PO_Item_Map by EAN/name, name +
  pack, close); **creating is blocked until every product is mapped or skipped** (if a SKU is missing, add it to
  All Cux City and press Refresh master). Picks are saved to PO_Item_Map. Duplicates point to the existing indent.
  `core/zepto_import.py`, `pages_src/zepto_upload.py`. Tested on the 17 Nov file: 22 products, 3,397 qty.
- **Swiggy Bangalore** POs/GRNs come from Moksh (procurement_blr@mokshepl.com, files MOKS-1N60000590-*): PO numbers
  MBFPO (BLR FNV1 / WH1), BLRPO (Bangalore FNV2 / WH2), BLNPO (Bangalore, "Bulk PP" items). Swiggy names look like
  "Longan 100.0 g" → our style "100gm - Longan" (`master_add.new_sku_name`).
- **Swiggy Hyderabad**: Cloudkart (procurement@cloudkart.co, files CVPL-1N60000590-*), PO numbers HDFPO. Others seen:
  Cloudstore (Panvel/Mumbai, CMPPO), Jupiterkart (Chennai, CHNPO), PJTJ (NCR: NCRPO/GGMPO).
- **Change date** (owner, All indents → an indent): move an indent to another delivery day (2 days back to
  tomorrow), ignoring the cutoff; same status, new version + Change_Log (`indents.move_date`).
- **Start fresh** (Owner only): type CLEAR. It backs up the indent tabs to Backup_ tabs and then empties them.

### 19 Nov afternoon (user-approved)

- **Name links with owner approval**: a PO / order name that is not exactly ours gets a suggestion
  (`po_reader.suggest` / `_soft`: every word of our SKU in the name, small spelling slips allowed, markers agree;
  'Avocada Jumbo (PCS) - FK - Grade A' → '1Pc - Avocado Jumbo - FK'). Upload PO: an **Approve** column (owners
  only) saves the link to PO_Item_Map; others' picks count for that PO only. Attach the order: a **"look like items
  we have"** box: Owner **Approve** (use ours + save link) / others **Use ours** (this order only) / **Keep as new**.
- **PO vs indent uses PO_Item_Map** (`indents.po_vs_indent(..., item_map | customer=)`), so linked names match.
- **Hourly tracker**: PO-only items (on the PO, not on the indent) show last in their indent, name in red,
  "Not on indent · PO n".
- **Sheet tabs Indent_vs_PO and Indent_Changes** (`core/sheet_views.py`): rebuilt after every save (indents.*
  write functions wrapped by `_with_views`, background thread on Google) and once after a redeploy. Indent_vs_PO:
  one row per item, Result Match / Differs / Not on PO / Not on indent (red rows) / No PO yet / More POs coming.
  Indent_Changes: item changes only (qty/price, added, removed, delivery moved), newest first. The app never reads them.
- Mail_Log stays (stops double hourly mails). The 4 Backup_20261115_2238 tabs: user to decide.

### 19 Nov night (user-approved)

- **Attach the order, editing a saved indent**: "File vs saved indent" table: In the file, Our SKU name, **Saved**,
  **File**, Change (🟡 +n up, 🔻 −n down, 🆕 new/added, ✓ same, 🔴 not in file); changed lines first, "Only
  changed lines" toggle; saved items missing from the file get **Set 0 / Keep** buttons; a file equal to the saved
  indent → green "Same as the saved indent … Nothing to update." File qty still replaces (never adds to) saved qty.
- **Customer check on attach**: `order_reader.whose` finds customer names in the file (text, file name, Zepto
  format) using `config.customer_aliases()` (secret `customer_aliases`; More only by "more retail"/"more_blr"/…,
  never the plain word); if the file names only other customers, nothing is added ("looks like a X order").
  A file naming nobody is allowed.
- **No-PO customers** (secret `no_po_customers`, default ["More"]): Upload PO takes a **screenshot** (PNG/JPG/WEBP)
  or PDF; PO number optional; PO qty starts from the indent qty. SO/PO mail attaches the screenshot as is
  (`mailer.file_mime`). To be refined as we go.

- **New customers without SKU names (19 Nov, user: "collect data and start things")**: Create indent no longer
  stops at "Mapping pending": Attach the order still shows; every line becomes a 🆕 new item (Parent SKU guessed
  from all cities' parents, `PARENT_HINTS` e.g. Baby Orange → Mandarin; a new parent stays red) and is added to
  All Cux City + New on Submit; the file name (and its code) → our name is saved to PO_Item_Map
  (`attach.links_to_save`), so each order teaches the next one.
- **Name style for pack inside the name** (`master_add._mid_pack`, Bigbasket): 'Fresho Kiwi - Green 3 pcs ( 240 Gms *)'
  → '3PC - Fresho Kiwi - Green (240 Gms)', 'Fresho Baby Orange 1 kg ( Imported)' → '1Kg - Fresho Baby Orange (Imported)'.
- **Excel reader**: name heads include "Sku Description"; code column (Sku Code / EAN) kept; when no qty header,
  the first mostly-numeric column right of the names is the qty (Bigbasket puts the store name there); a '-'
  name row is the total.
- 19 Nov: PTP Hyderabad · Bigbasket added with placeholder store "Bigbasket - PTP Hyderabad" (rename later).


### 20 Nov morning (user-approved)

- **Pictures removed** (user: "we don't want pictures"): no Gemini / OCR.space / Read order picture page;
  `read_pictures` off. More's screenshot can still be attached as its PO (not read). The secrets
  `gemini_api_key` / `ocrspace_api_key` are unused now.
- **Bulk indents page** (Indents → Bulk indents, `pages_src/bulk_indents.py`, `core/bulk_tabs.py`; sales in
  their cities + owners): one Excel per city, **one tab per store** (tab name = store; Template button), columns
  Customer SKU name | UOM | Qty. Tab → store: remembered tab name (Store_Aliases) → exact store name → customer
  with one store → one close name → else type customer + store (new ones are created). Per tab: 🆕 new indent /
  🟡 update IN-0xx (only if a qty changed or an item is new; saved items not in the tab stay) / ✓ same, skipped /
  🔴 needs you (no time, new fruit, PO done/locked). Same SKU twice in a tab is added up. On save: new stores →
  Customer List, new SKUs → All Cux City + New (yellow), name links → PO_Item_Map, times → Delivery_Times,
  tab names → Store_Aliases.
- **Delivery times page** (Admin → Delivery times, `pages_src/delivery_times.py`, tab **Delivery_Times**: City,
  Customer, Store, Time): the usual time per store; Create indent and Bulk indents start from it; a new store's
  time is typed once and saved.
- **Create indent**: the "Mapping pending" stop is gone (a customer without SKUs can attach its order);
  **＋ New customer / store** (popover; added to the Customer List + its time to Delivery_Times on Submit);
  **Customer SKU name is a dropdown on every line** (rename = qty moves to the new name; a saved name stays at 0);
  **↻ Refresh SKUs** next to "Items for …".
- Attach: the same SKU twice in one file is **added up** ("➕ combined 370 + 49"), no longer red.
- Names: Zepto UOM "1 Pack" → **"1Pack - …"** (was 1PC), matching the master.
- Apple variety: the **New tab variety wins** (`Masters.new_tab_variety`, `default_variety`), and it is fixed on
  the line when set.
- **Access → Duplicate names** (`bulk_tabs.duplicate_names`): per city + customer, one name on several rows or
  several names with the same words (e.g. 1Pack ×3 / 2PC - Kiwi Sungold / 2PC - Sungold Kiwi).
- Not done (waiting on user's yes): IN-023 data fix (Kiwi Sungold 2PC → 1Pack; Apple varieties Gala → Granny Smith / Queen).

### 21 Nov night (user-approved)

- **Create indent starts from the store's last order** (`items._prefill`, `indents.last_order`): picking the
  store of a new indent loads the items of that store's latest indent before the delivery date (current version,
  qty > 0, exact names) at **qty 0, price 1** (variety from the name). Lines left at 0 are **not saved**
  (`items.to_save`); all zero → "Enter a quantity for at least one item." Lines can be removed / added. No
  indent number shown. Only when the list is empty (or only zeros). Price stays a plain number, default 1:
  **no ₹ and no amounts/totals** anywhere on Create indent (add form, phone cards, edit dialog, review).
- **Roles** renamed / Owner city-scoped / Access page flag / E-mails Creator only (section 3).
- **Access → Duplicate names → Apple variety vs name** (`core/variety_fix.py`): lists New / All Cux City /
  Mapping Whole Apple rows whose variety column disagrees with the name; "Fix n row(s)" writes the name's variety.
- **No "Page not found"**: Streamlit serves the default page only at "/", so `/signin` was unknown. The sign-in
  gate's default is `login`, and `signin` + every old/role-missing address (GATE_PATHS) is its own page; signed
  in, those addresses are hidden menu pages that `st.switch_page` to Home (Production for warehouse)
  (`common.hide_nav_links`, `st.navigation(expanded=True)`).
- **Bulk indents page removed from the menu** (user, 21 Nov 2 AM); `/bulk-indents` redirects to Home. Code
  (`pages_src/bulk_indents.py`, `core/bulk_tabs.py`) kept. Redirect pages are made for every address not used by
  *this user's menu* (a page built but not in the menu does not reserve its address).
- **Item numbers (#) everywhere items are listed** (user, 21 Nov 2:15 AM; `common.numbered` adds a "#" first
  column, 'Total' rows get none): Create indent item table + phone cards + review, All indents cards and the
  Open detail, Upload PO items, Production (By spec size, Make-ready, By customer, D+1 tables), Batching sheet,
  Hourly tracker (per indent, also its Excel/PDF), Upload PO dialogs (read-from-PDF and qty tables, differences),
  Attach "File vs item list", SO/PO mail items (`reports.so_df`). Cards show a small muted number (`.mt-num`,
  `common.num_label`); tables a narrow "#" column. Page downloads include it.
- **Hourly production e-mail = Production by customer ONLY** (user, 21 Nov 2:18 AM; replaces the 19 Nov format):
  body = one numbered table per customer (`reports.by_customer_view`), attachment = one PDF
  `Production_by_customer_<date>_<hh>.pdf` (one customer per page). No make-ready / spec-size tables, no Excel.
  Same hourly trigger and Mail_Log.
  **Look (user, 21 Nov 8 AM):** centred; ONE very light blue (#E4F0FB) only for the header band and table
  headers, everything else white, **all text black**, thin grey-blue lines, bold Total row (no fills, no amber,
  no green). Palette in `reports.MAIL` / `pdf_report.PDFC`. PDF = `pdf_report.customers_pdf`: customers one
  after another, as many per page as fit; a customer that does not fit the space left starts on a fresh page;
  one longer than a page continues with "(continued)" + column header, numbers carrying on; never a page with
  only the Total row.
- Not done yet: the visible refresh when switching pages (user item 5).

### 22 Nov (user-approved; OWNERS ONLY while being tried — nothing changes for sales / warehouse)

- New menu section **"Pre-production (owners, trial)"** with two pages (`pages_src/preprod_actual.py`,
  logic `core/preprod.py`, tests `tests/test_preprod.py`). Production sheet / Batching sheet are unchanged
  (the user will merge later; the Production sheet is to be called "Pre-production estimate" then).
- **Pre-production actual** (`/preprod-actual`): per delivery date + city + customer (stores clubbed, cold
  rooms apart, like By customer). Per SKU: need (qty × pieces per pack, or kg), **Country** (gives the counts /
  sizes and box kg; fixed after the first take-out), suggested boxes, then **boxes taken out at each count**.
  **Save take-out · round n** records one trip (reason: First take-out / More for grading loss / Short in
  first take-out / Other); trips add up; history table. Status 🟢 Enough / 🟡 Not enough / 🔴 Not started.
  **Freeze** (lock, last step, needs no unsaved boxes) closes the customer; owner can Unfreeze.
- **Batching plan** (`/batching-plan`): frozen customers only. One row per SKU + count with the boxes taken
  (read only) and **Used** (good pcs / kg) to enter; per item: needed, max (+`batching_extra_pct`, default
  10 %), used, extra/short, **left in boxes** (auto), status Covered / Short / Pending / Over limit. Saving is
  blocked when over the limit or when used > what the boxes hold.
- Tabs (created on first save, append-only, last row wins): `Preprod_Actual`, `Preprod_Freeze`,
  `Batching_Plan`. Country master: **`Batching_Master`** (City, Customer, Customer SKU Name, Parent SKU,
  Country, Spec "90, 100, 110", Unit Box/Tray, Box Kg) — the user will fill it; until a SKU is there the New
  tab (Spec-Origin + Spec-Size) and then Mapping Whole (Spec-Origin, Spec-Size, Box Kgs) are used.
- **New Mapping sheet** (22 Nov evening; `core/mapping_sheet.py`, secret `mapping_sheet_id`, default
  `1A2zerkNL46XIlJwaBH2kL5TcaT04b_nfk4TVKG54-nM`; service account has **Viewer**): the team's master.
  Tabs: Parent (Parent SKU, Variety/grade, Origin, Spec, Origin Lot = box kg, built from the fruit tabs),
  Customer (City "PTP …", warehouse-style customer, SKU Code, Parent SKU, customer SKU Name, Packaging),
  Combination (customer variety / spec / country, as typed), **Combination 1** (one row per SKU × country ×
  grade: Country, Variety (Parent tab), Country Spec, Origin Lot, Note; unmatched rows light red), Review.
  **Pre-production pages read Combination 1 first**: match only inside the same city + customer
  ("Zepto (KWPL)" = Zepto, Hyperpure = Zomato, Swiggy - X = Swiggy, Metro = Metro), by our-style name
  (`our_name`: '2PC - …', '200GM - …', '1KG - …', case ignored) or one clear close name with the same pack;
  else the Parent tab for the parent (+ variety); else the old masters. Option label "Country · Grade"
  (+ "· lot" when the same grade has two box weights); the page shows "From: …". Production / Batching
  sheet still use the old sheet. Old sheet's Customer List got 29 yellow rows (new cities / FCs) on 22 Nov.
  22 Nov night: Customer + Combination tabs got a **Customer SKU Name** column (col F, our style; the old
  sheet's exact name when the same city + customer has it) and 120 old-sheet-only SKUs appended (yellow;
  Combination rows with no spec/country light red). Combination 1 rebuilt (4,862 rows, cols A–O, Note in O:
  red = not in Parent tab, yellow = from old sheet). The app matches on that column first.

### 23 Nov (user-approved; trial — "go back to old format" = secret `master_source = "old"`)

- **Master switch** `mapping_sheet.use_new()` (secret `master_source`, default "new"). "old" puts Create indent
  and the pre-production countries back exactly as before 23 Nov. The old sheet is never changed by the app for
  this; its yellow rows (All Cux City 201–501, New 99–538, added 22 Nov) stay.
- **Create indent SKU list**: old SKU map + every Combination 1 Customer SKU Name it lacks (same city + customer;
  only cities that already have stores/SKUs in the old sheet), each name once (`mapping_sheet.sku_rows`,
  `masters._new_mapping_sku`). No country / box asked at indent time. Stores still from the old Customer List.
- **Counts allowed = customer spec ∩ country spec** (`mapping_sheet.allowed`, Combination 1 "Customer Spec"):
  Flipkart Avocado 18/20/22 → Tanzania 18C–22C, Kenya not offered if it has none of them; if no country fits,
  each country's own spec is shown. Applies to **every fruit** (user 23 Nov 00:44); "14mm+" = "14mm", plain "27" = "27mm" (Kiwi);
  the country's own label is shown. Checked 23 Nov: 524 SKUs, 436 match, 87 have no customer spec (all
  country sizes), 1 (Swiggy Bulk PP Royal Gala large, "30c") matches no country.
  Secret `full_spec_parents` (default []) can exempt a fruit.
- **Production sheet → "Estimate (new sheet)" tab (owners only)**: per customer: Need (pcs / kg, firm),
  Countries, Counts allowed, Box kg, **≈ Boxes** = range over every allowed country + count
  (`preprod.box_range`, `estimate_rows`). **Every Blueberry is a punnet on the estimate** (12 a tray, any size;
  `box_range`). Pre-production actual / Batching plan: Blueberry in **punnets**, 1 tray = 12 punnets at
  any size (user 23 Nov 12:36), boxes still entered per size; In boxes / Left over = trays × 12.
  Exact boxes on Pre-production actual.
  The other production tabs, mails and Batching sheet are unchanged (old sheet).

- **Batching plan look (23 Nov, user-approved preview)**: step 1 = one row per SKU + count, grey read-only
  columns and ONE yellow **Used** box per row (number_input in a `st-key-bpin*` container, CSS `BP_CSS`);
  step 2 **Per item** = tiles (Items / Covered / Short / Still to enter) + one bordered card per item: Needed
  (max), Used, Extra/short, **Left over** (taken out − used), yellow **GT Qty** and **Dump** to type, **Back to
  box** = left over − GT − Dump (auto; save blocked when negative), status chip. GT/Dump saved in Batching_Plan
  as a row with spec `_item` (cols `gt_qty`, `dump`; `preprod.item_saved`, `back_to_box`).

- **Pre-production counts look (23 Nov, user-approved preview)**: each count box labelled only "90C" (no
  "· 0 taken"), 5 per row (wraps), no +/- buttons, green when a number is typed (`st-key-pacnt_has*`), a small
  green "N taken" under a count only when something is saved there (`PA_CSS`). Suggested reads
  "90C 6 · 100C 5 Box".

### 23 Nov evening: Dispatch → Returns → Invoice (user-approved preview; OWNERS ONLY, trial)

- Menu **"Dispatch (owners, trial)"**: Dispatch (`/dispatch`), Returns (`/returns`), Dispatch check
  (`/dispatch-check`); `pages_src/dispatch.py`, logic `core/dispatch.py`, tests `tests/test_dispatch.py`.
- **Dispatch**: indents whose customer is frozen in Pre-production. One row per item: Indent, Batched (Batching
  plan used ÷ pieces per lot, minus what other stores of the same customer already dispatched), yellow
  **Dispatch qty** (starts from batching), vs indent (Same / short / +extra / over the 10 % limit) and vs batching
  (Matches / over / under). Over limit or over batching needs a reason. Vehicle, driver, time →
  **Delivery Order** `DO-IN046-1` (proforma PDF; a re-dispatch makes -2 and replaces it). Tab `Dispatch_Lines`.
- **Returns**: dispatched indents; yellow Returned + reason (Damaged / Quality / Over PO qty / Short shelf life /
  Other); Billed = dispatched − returned → **final invoice** `INV-IN046` (PDF, rate = indent price, GST from secret
  `gst_pct` {parent: %}, HSN from `hsn_codes`). Tab `Return_Lines`. Seller details: secrets `company_name`,
  `company_address`, `company_gstin` (until set the PDFs show [NAME] etc.).
- **Dispatch check**: tiles + one row per indent with dots Indent / PO / Pre-production / Batching / Dispatch /
  Returns / Invoice and a note; item-by-item trail (Indent, PO, Taken out, Batched, Dispatched, Returned, Billed).
- **Required (indent) qty shown till the end** (user 23 Nov 8 PM): Batching plan step 1 has a **Required** column (once per item), per-item cards say Required, Dispatch / Returns / Dispatch check trail all have a **Required** column.
- **Batching plan per item** also has **MT Grade** (typed); Back to box = left over − MT Grade − GT Qty − Dump;
  each card = name + status on top, 8 equal columns under it.

### 23 Nov night: Return grading + MT stock (user-approved video/preview; OWNERS ONLY, trial)

- **Return grading** (`/return-grading`, Dispatch menu; `pages_src/dispatch.render_grading`, logic `core/regrade.py`,
  tests `tests/test_regrade.py`): pick the delivery date whose returns came back; one row per returned item (in pcs /
  kg / punnets = returned packs × per pack), Count (the counts taken out for it, else Any), yellow **MT / GT / Dump**;
  status Graded / n left / Not graded / Over (save blocked when more than returned). Tab `Return_Grading`.
- **MT stock pool** for Pre-production of day D = MT graded from the returns of D − 1 + Batching plan **MT Grade**
  of D − 1, by city + parent + variety (Apple only) + unit, **not by customer**. Not used on D → goes to GT (just not
  counted later). GT / Dump / Sample are only recorded for now.
- **Pre-production actual**: per SKU a yellow **Use from returns · n available** (available = pool − what other
  SKUs/customers used that day); From boxes = required − use; suggestion and status use it; saved with the take-out
  (tab `Return_Use`, last row per day + group + SKU). Never blocks: 0 available → take boxes as usual.
- **Batching plan**: returns used count as stock in hand (Used "incl. n returns"); per item now 9 columns with
  **Sample**; Back to box = left over − MT − GT − Dump − Sample; item rows also save parent_sku / variety (pool).
- **Returns**: **Customer sample** column (kept by the customer, not billed): Billed = dispatched − returned − sample.
- **Dispatch check**: new **Graded** dot; Batched on Dispatch includes returns used.

### 24 Nov: variety before Submit (user-approved)

- **Create indent / attach**: Submit and Update are off until every Apple line with a qty has a variety
  (`items.variety_missing`; red banner over the item list + "🔴 Choose the variety for n item(s) first").
- Variety order: name → **New Mapping Combination** "Customer Variety" when it names exactly one
  (`masters.combo_varieties`, `Masters.combo_variety_for`) → New tab → All Cux City → the user picks.
  Snacky / Daily / Everyday / Bulk apples list all 11 in Combination, so they are always asked.
- **Mandarin and Orange ask too** (secret `ask_variety_parents`, default Apple, Mandarin, Orange): their list
  is the New Mapping **Parent** tab (Mandarin: Xinyu, Wogan, Afourer, Honey Murcott, Nova, Nadorcott, RHM,
  Murcott, Tango; Orange: Valencia, Midknight Valencia, Navel; `masters.parent_varieties`). Avocado, Blueberry,
  Kiwi, Grapes are not asked. Production tables still show variety for `variety_parents` (Apple) only.
- **Estimate uses the indent's variety**: Combination 1 rows of the SKU are narrowed to that variety's grades
  (`mapping_sheet.options`; Snacky Apple + Gala → only Gala countries/counts); all rows if none match.
- IN-049 (Firstclub, 23 Nov) "FirstClub Special Apple - King Size" was saved with variety **Envy** by hand; no
  mapping says Envy, so its estimate showed Envy only.
- Aliases: "red del" → RD, honeycrisp, cripps pink → Pink Lady; Honey Crisp + Cosmic Crisp in the list.
- **Production sheet → "Estimate (consolidated)" tab (owners only, 24 Nov)**: every customer clubbed, no names;
  one table per city + fruit, one row per variety (grade) · country · box: Need, SKUs · customers, **Boxes at each
  count** ("90C · 6 | 100C · 5"), Total; tiles Boxes from primary / Fruits · rows / Variety not chosen
  (`preprod.consolidated`). A SKU uses its first country option; its pieces are shared **evenly** over its allowed
  counts; boxes rounded up per count after clubbing. Kg lines → kg ÷ box kg; Blueberry → punnets ÷ 12. Lines with no
  variety (Apple / Mandarin / Orange) stay in a "Variety not chosen" row. Both estimate tabs use
  `preprod.demand(by_variety=True)`: the same SKU with two varieties → two rows (pre-production pages unchanged).
- **Washington = USA (country), not a variety** (user 24 Nov): `mapping_sheet.name_country` (washington/usa → USA,
  shimla/kashmir/himachal → India) narrows a SKU's Combination 1 rows to that country when it has any; the
  variety is still asked. **Shimla** added to the Apple list. The 5 near-duplicate names are the same products
  (user 24 Nov); they are clubbed on the consolidated estimate; the sheet rows are left as they are.
- **Production / Batching sheet filters (24 Nov)**: Delivery date = buttons ("Today · Tue 24 Nov (2)", every date
  with indents, All dates), City = pills; the Batching sheet has no tiles; blank (not "None") PO qty / Difference.
- **Batching sheet (24 Nov)**: columns Delivery date, City, Customer, Delivery point, Parent SKU, Customer SKU
  Name, Variety, Lot, Lot Size, Spec, **Indent qty, PO qty, Difference (PO − indent), Status**; **no Indent
  column** (screen, PDF, Excel, CSV). Status + row colour: Match / **PO lower** and **Not on PO** = red (PO qty
  blank, never 0) / **PO higher** = yellow / **Not on indent** = orange (PO-only items, own rows) / No PO yet.
  Swiggy POs are summed, PO_Item_Map links used (`production_calc.with_po`, `STATUS_COLOURS`,
  `pages_src.production._po_quantities`); Excel rows carry the same colours (`reports.xlsx(row_fill=)`).
  The **Batching_Sheet** tab of the Google Sheet is a running table with the same columns + Updated at (newest
  date first), written automatically when the page shows one delivery date and the numbers changed (that date +
  those cities replaced, other days kept; `merge_sheet`). The old snapshot button is gone from this page.
- **Freeze instead of a PO** (24 Nov; secret `no_po_customers`, default **Amazon, Bigbasket, Reliance, Trent,
  More, Metro, Namdhari, Firstclub** (user 24 Nov 1:46 / 1:49 PM; the user will send more);
  matched on the customer's first word, `config.can_freeze`; **Amazon, Namdhari, Firstclub start on Upload PO**, Freeze still
  offered, secret `po_first_customers`): their PO dialog starts with a **PO** dropdown: **Freeze** (default; no file, quantities
  start from the indent, edited or not they are saved as the PO and the indent is frozen) or **Upload PO** (file
  needed, PDF or screenshot, as for other customers).
- **Items on a PO that are not on the indent** (24 Nov): Batching sheet row with **Indent qty 0**, the PO qty and
  Status "Not on indent" (orange). On save the item is named in our style and, when its fruit is known, added to
  All Cux City + New (`indent_actions._name_new_items`); the indent itself is not changed.
- Swiggy (multi-PO): a later PO may carry an item that is not on the indent ("Items on the PO that are not in
  this indent" / read from the PDF) → shown as Not on indent; after **End of POs** nothing more is added.
- **24 Nov 10 AM**: **Zepto like everyone** (D+1 section off: `config.next_day_customers()` returns {} unless
  secret `next_day_on = true`); today's Zepto orders under today, tomorrow's under tomorrow.
  **Estimate (consolidated)**: ≈ Boxes is a **range** (all at the biggest allowed count … all at the smallest),
  column Counts instead of per-count boxes; tile ≈ lo–hi. Both estimate tabs: **city is its own header**
  ("### PTP Bangalore"), then one table per fruit (consolidated) / per customer (new sheet), no city in the
  table titles.
- **24 Nov 10:20 AM (user)**: **only Apple asks for a variety** (`ask_variety_parents` default ["Apple"]; Mandarin /
  Orange no longer asked). **No spec in the New tab → the customer's spec from New Mapping Combination**
  ("Customer Spec", country ignored; `Masters.prod_info` falls back to `combo_spec`, built in the cached
  `_variety_maps`; '18, 20, 22' → '18C, 20C, 22C', Kiwi '33, 36' → '33mm, 36mm', '16mm+' → '16mm'). So Production
  (By spec size / Make-ready / By customer), Batching sheet and the "not mapped" warning use it.
- **PO as Excel / CSV (24 Nov 12:45)**: Upload PO takes .xlsx / .xls / .csv too (every customer); item + qty
  columns are read like an attached order (`order_reader._excel` / `sheet_lines`, incl. the Zepto format) and
  then matched / checked exactly like a PDF PO (`indent_actions.read_sheet`); unreadable → type qty by hand.
  The file is attached to the SO/PO mail with its own type (`mailer.file_mime`).
- **Earlier POs in the PO window (24 Nov 1 PM)**: when an indent already has a PO (Swiggy's several, or a Replace PO),
  an open box "Earlier POs · n uploaded · m item(s) still pending" lists each PO (number, time, by) and one row per
  item: Indent, qty on each earlier PO, This PO, Pending, Status (Done green / Pending red / Extra yellow / Not on
  indent orange) (`indent_actions._earlier_pos`, `indents.po_list`, `indents.po_progress`).
- **BLR dispatch sheet sync (24 Nov 4:41 PM, user-approved)** (`core/dispatch_sync.py`, tests
  `tests/test_dispatch_sync.py`): the ops sheet "BLR FF Ops - Tracker" (secret `dispatch_sheet_id`, default
  `12Zc6-C19dHKxrrdI1XsHn0Hl8zt-mbhxyssb9m5eVTk`), tab id `dispatch_sheet_gid` (default 339596934; renamed "Auto 03 - BLR_MTDispatch" on 24 Nov, name `dispatch_sheet_tab` is the fallback),
  cities `dispatch_sheet_cities` (default PTP Bangalore), days = today − `dispatch_sync_days_back` (2) … tomorrow,
  never before `dispatch_sync_from` (default 2026-11-24, user 24 Nov 4:50 PM).
  The app writes **only A–M** (Date … Diff in Indent and PO = PO − indent); **N onwards is typed by people, never
  touched**. Rows are matched by Date + Customer + Delivery point + SKU + Variety and only updated; new lines are
  written under the last row used in A–M; nothing is moved or deleted; an item that left the indent keeps its row
  with Indent Qty 0. Colours as the Batching sheet. Runs on the server after every save / PO / freeze (with
  `sheet_views.refresh_soon`), after a redeploy and on every `?hourly=run`. Needs the service account as **Editor**.
  **15 Dec**: every request of the sync waits and retries on "too many requests" (429), 500-504 or a dropped
  connection (1, 2, 4, 8, 16 s; `sheets.retried`), like the rest of the app; before, it gave up at once.
- **Pre-production actual = city level (24 Nov 6:45 PM, user-approved; owners, trial)** (`core/preprod_city.py`,
  `pages_src/preprod_city.py`, tests `tests/test_preprod_city.py`; replaces the per-customer page, whose code stays in
  `preprod_actual.py`): date + city (Bangalore first); every customer clubbed, one row per fruit + unit, **Apple per
  variety**, **every Blueberry = punnets** (12 a tray). Need = PO qty when the indent has a PO (not on PO = 0,
  PO-only items count), else indent qty, × pcs/kg per pack. "Asked" = need split by the customers' spec; notes for
  POs much lower than the indent. Option dropdown "Country · Grade · Count · Box kg" from the New Mapping **Parent**
  tab (Apple: grades of its variety); boxes typed per option (rows can be added); rounds add up in Preprod_Actual
  with group **"All customers"**; Freeze the city. **Look (25 Nov, user-approved preview)**: one calm card per row
  (title · need + status chip, info line with Suggested in blue, ✓ saved take-outs), entry lines = dropdown
  "Choose…" + same-size Boxes/Trays box (thin amber outline, `st-key-pcnum*`, `PC_CSS`) + "= n pcs", "＋ Add another
  count" / ✕, thin progress bar. Round 1 is always "First take-out" (no reason asked); from round 2 the reason
  dropdown (grading loss / short / other). **Freeze 🔒** only after the first take-out is saved, with an "are you
  sure" step. **25 Nov 10:25**: each card also shows **By customer** (need per customer when more than one) and
  purple **customer needs** notes: built-in "More · Avocado: green colour" + optional tab **Customer_Notes** (City,
  Customer, Parent SKU, Note; blank City = every city) the team can fill later (`preprod_city.customer_notes`).
  **Production sheet → "Pre-production actual" tab (was "Estimate actual"), Creator only**: need,
  estimate, taken, fruit in boxes, extra/short per city. Batching plan / Dispatch still expect per-customer freezes
  (next step: move them to the city freeze).
- **Same-fruit PO match with a check (25 Nov 10 AM, user)**: only **Swiggy Bangalore** (secret `fruit_match`
  {customer: [city word]}, default {Swiggy = ["Bangalore"]}): a PO line not matched by saved link / exact name to an
  indent item, whose name contains a fruit of the indent ("Bulk Semiripe Imported Avocado", "Unripe Avocado"), is
  put on that fruit's indent line (most shared words, then biggest qty; `indent_actions.same_fruit`), shown
  "🟡 same fruit · confirm" with a **Vs indent** column ("136 ≤ 186 ✓" / "⚠ 200 > 186") and a **Check** dropdown:
  **Confirm** (used, and the PO name is saved to PO_Item_Map so the same name matches by itself next time) or
  **Cancel** (kept as "not on indent"); the upload waits until every 🟡 line is checked. Any fruit of the indent
  (Avocado, Blueberry "Bulk PP Blueberry" → "1Box - Imported Blueberry", …). Other customers: names as before.
  **25 Nov 11:30**: the PO line may name only the variety ("Fuji 1 Pc") → the indent line of that variety; ties
  go to the same variety, then shared words, then the **qty closest to the PO qty** (`same_fruit(..., po_qty)`).
  Master 25 Nov: PTP Bangalore Swiggy "1Pc - Apple Fuji" (Fuji) and Trent "1Kg - Apple Red Delicious" (RD) added to
  All Cux City + New (filled, not yellow); IN-064 / IN-065 got Fuji 232 / 174 and IN-066 Apple RD 1000 kg (v2).
- **Batching plan + Actual dispatch = city level (25 Nov 11:30, user-approved preview; owners, trial)**
  (`core/batch_city.py`, `pages_src/batch_city.py`, tests `tests/test_batch_city.py`; the per-customer pages' code
  stays in `preprod_actual.render_plan` / `dispatch.render_dispatch`). **Batching plan** (`/batching-plan`): same date
  + city clubbing as Pre-production actual; per fruit row, one line per take-out option (boxes + fruit in them read
  only) with amber **MT / GT / Dump** boxes; Left = fruit − MT − GT − Dump; Save grading per row (blocked when Left
  < 0); editable any time, last row wins (tab **City_Grading**). Tiles + **End of day check** table (fruit taken =
  MT + GT + Dump + not graded; MT = dispatched + MT left; red when it doesn't balance or more was sent than MT).
  **Actual dispatch** (`/dispatch`, menu "Actual dispatch"): MT pool chips per fruit; pills per customer · delivery
  point · indent; one line per item: Asked (PO qty, else indent; not-on-PO left out, PO-only added), yellow
  Dispatch in the SKU's unit ("packs of 2 pcs", kg, punnets), = from MT, status Same / short / +extra. More than
  asked needs the **Send extra** tick, up to `dispatch_extra_pct` (default 10, number or {customer: pct,
  default}); at least +1 pack always allowed. More than the MT left is allowed but warned and red at day end.
  **Dispatch · lock** (are-you-sure popover) writes Dispatch_Lines (new cols club_key, per, from_mt, unit; Returns /
  invoice unchanged) and locks; **Unlock** (owner, reason) → tab **Dispatch_Locks**; the unlocked doc still counts
  until a new dispatch replaces it. Delivery Order PDF on the locked card. Returns from the day before
  (Return_Use) are not in the MT pool yet.
- **Mumbai start (25 Nov 8:46 PM, user-approved preview)**: on Create indent, cities in secret
  `typed_store_cities` (default ["PTP Mumbai"]) show only the customers in `typed_store_customers`
  ({"PTP Mumbai": ["Zepto", "Swiggy", "Zomato"]}) and a **Store / delivery point** box the user types into
  (selectbox with new options; stores typed before are offered, the "<Customer> - Mumbai" placeholders never).
  A new name goes through `NEW_PARTY` → added to the Customer List (+ its time to Delivery_Times) on Submit
  (`delivery.typed_store`, `_typed_store_box`, `_on_typed_store`, `_placeholder`). SKUs from the existing
  Mumbai mapping.
- SKU list check (24 Nov): All Cux City holds 470 names; every Combination 1 name is already in it
  (0 extra). 5 near-duplicate pairs (Zepto BLR avocado / kiwi ×2 / snacky apple; Swiggy Mumbai pink lady)
  wait for the user.

### 26 Nov: hourly mail = Batching sheet; PO alerts on devices (user-approved previews)

- **Hourly e-mail = Batching sheet only** (replaces Production by customer; same list, hours, Mail_Log):
  tiles Lines / PO matched / Short or not on PO / No PO yet / Spec missing, one table per customer · delivery
  point (attention rows first) with Customer SKU Name, Spec ("spec missing"), Indent, PO, Diff, Status (status
  cell coloured as the page); attachment `Batching_<date>_<hh>.xlsx` (`reports.batching_view /
  batching_mail_html / batching_mail_files`; `reports.po_quantities` shared with the Batching page).
- **PO alerts on devices** (`core/alerts.py`, tests `tests/test_alerts.py`): to active **Warehouse / Owner /
  Creator** of the indent's city (no cities = all), addressed by **login e-mail**. Alerts show **only the Customer
  SKU name + the difference**: **PO difference** (one-PO customers on upload; Swiggy at End of POs; |diff| ≥
  `alert_min_units` 20 or ≥ `alert_min_pct` 10 %), **New SKU in PO** (every PO), **Spec not mapped** (PO items
  without Spec-Size; warehouse and owners). Background, never blocks a PO; logged in Mail_Log (kind alert).
- **Browser push, no app / account (user 26 Nov 12:51: "no ntfy step")** (`core/webpush.py`, tests
  `tests/test_webpush.py` incl. the RFC 8291 vector): the user taps **Allow alerts on this device** (component
  `pages_src/push/index.html`, served by the app; service worker `pages_src/push/sw.js`), the browser asks once,
  the subscription is saved per login e-mail in tab **Push_Subs** (last row per endpoint; Status off when the push
  service says 404/410). Keys: secret `vapid_private_key` (PEM) else made once in tab **Push_Keys** (base64 DER).
  Sending = own Web Push code (VAPID ES256 + aes128gcm) with `cryptography`, no pywebpush. iPhone needs Add to Home
  Screen first. `pages_src/push_ui.py`: hidden check per device (sidebar), **sign-in dialog** for Warehouse / Owner /
  Creator when this device has no alerts yet (once per sign-in; why + how; Allow / Send test alert / Later), and
  the sidebar box **🔔 PO alerts on this device**.

### 27 Nov: Facility (user-approved, live)

- **Facility** on Create indent after City (pills; only cities in secret `facilities`, default
  {Bangalore: PTP_Cheemchandra, PTP_Spar, PTP_Fusion_Huskur}; the first is the default and what old indents with a
  blank facility count as). `config.facilities / facility_of / is_direct_facility`, `IndentHeader.facility`,
  Indent_Lines column **facility** (last column).
- **Direct facilities** (secret `direct_facilities`, default PTP_Spar, PTP_Fusion_Huskur): facility → customer →
  items, no store step; the store / delivery point saved = the facility name (one indent per customer + facility +
  day). No ＋ New customer / store there.
- **All indents**: Facility pills under City (one city shown); each facility's indents listed apart.
- **BLR dispatch sheet**: **Facility** column after City (column C); the app now writes **A–N**, people type from
  O on. `dispatch_sync` reads the header: no Facility column in C → old A–M layout (`has_facility`, `widen`).
  The tab is now named "Auto03-BLR_MTDispatch-Live" (found by gid).
- **Batching sheet (27 Nov 12:13)**: still every indent of the city, with a **Facility** column after City
  (screen, Excel, CSV; `production_calc.add_facility`). The Batching_Sheet tab has Facility as its **last** column
  (older columns keep their place; an older tab keeps its rows). PDF and the hourly mail unchanged.
- **Rule (user 27 Nov 12:24): a new column goes everywhere that content is written.** Facility is also in the
  hourly Batching mail (block title "Facility · Customer · point" + the Excel), the Batching PDF section titles,
  and the Indent_vs_PO / Indent_Changes tabs (after City).
- Master 27 Nov: PTP Bangalore customer **GT Sale**, store "Royal Fruits", SKUs "1Box - <fruit>" (Apple, Avocado,
  Blueberry, Kiwi, Mandarin, Orange, Grapes, Grapefruit, Litchi); Namdhari "1Box - Apple / Mandarin / Orange / Grapes".
- **Namdhari PO dialog starts on Freeze** (user 27 Nov 3:22 PM; Upload PO still offered): `po_first_customers`
  default is now Amazon, Firstclub.
- **GitHub / Fork buttons (Streamlit's top bar) only for Creators** (user 27 Nov 3:23 PM): hidden by CSS for
  everyone else and on the sign-in page (`common._NO_GITHUB` / `_GITHUB_OK`). The user also wants the repo
  **private** (only Creators review the code) — not done yet, see the reply of 27 Nov (needs the repo owner).
- Production / Home / Upload PO are NOT split by facility yet (all facilities together).
- Master 27 Nov (12:30): PTP Bangalore **Namdhari** got "1Box - Apple / Mandarin / Orange (72C) / Grapes"; new customer
  **GT Sale** (store **Royal Fruits**; more GT buyers = more stores) with "1Box - <fruit>" for Apple, Avocado,
  Blueberry, Grapefruit, Grapes, Kiwi, Litchi, Mandarin, Orange (New tab: Box, no spec yet). Variety is picked on
  the indent for Apple only (other fruits: not asked; a per-customer rule would be a code change).
  Indents: IN-084 Reliance Huskur, IN-085 Namdhari, IN-086 GT Sale · Royal Fruits (Blueberry 50 Box).
- Master 27 Nov: PTP Bangalore Reliance "1Box - Royal Gala" (Gala; New tab: Box, 90C, 100C, 110C, Poland).

- **Box = Tray (27 Nov 4:56 PM, user)**: **Blueberry: 1 Box = 1 Tray = 12 punnets, every customer**
  (`lots.detect_lot` / `lot_size` read a Blueberry "Box" as "Tray", e.g. "1Box - Imported Blueberry" → lot Tray,
  "1 Tray"; names kept so PO links still match). `preprod.need_unit` → ("punnets", 12 × trays), so
  pre-production / batching / dispatch count 50 trays as 600 punnets (before: 50 punnets). Make-ready: Blueberry
  tray lines are their own "1 Tray" row ("19 Tray", Fruit needed "228 punnets"); dispatch unit "trays of 12 punnets".
  **GT Sale (Royal Fruits): every Box is a Tray**: master renamed "1Box - X" → "1Tray - X" (All Cux City 498–515,
  New 547–564, repacking Tray) and IN-086 → "1Tray - Blueberry", Tray, "1 Tray". `lots.tray_lot` + secret
  `tray_customers` (default ["GT Sale"]) turn any Box lot of those customers into Tray on read (`indents.prepare`).

## 6. Code map (repo root)

- `app.py`: entry point.
  - **Stale-module purge**: Streamlit Cloud keeps old modules after a redeploy, so on start the app drops core/pages_src modules if any file changed. It iterates over `list(sys.modules)`, which fixes the "dictionary changed size" crash of 16 Nov.
  - Handles the `?hourly=run` trigger.
  - Sign-in gate pages for every path.
  - Navigation by role.
- `core/`:
  - `schema.py`: tabs, columns and roles; `role_name()` gives the names shown on screen.
  - `auth.py`: User, PINs, sessions, `resolve_user`.
  - `config.py`: secrets/settings.
  - `sheets.py`: GoogleBackend (gspread) and LocalBackend (CSV in `data/`, seeded from `data/seed`).
    Google Sheets traffic counters (`quota_*` in the hourly result line, `[sheets]` server log lines):
    see `docs/sheets-monitoring.md`; update it when a counter or a direct Google request is added.
  - `masters.py`: master lookups, cached.
  - `importer.py`: builds the SKU/store maps from All Cux City, Mapping Whole and Customer List.
  - `indents.py`: submit/update/freeze/cancel, versions, the IN-### numbering, `backup_and_clear`.
  - `models.py`, `lots.py`, `boxes.py` (only `per_lot`: what one lot is in pcs / kg).
  - `production_calc.py`: production, batching, unmapped and the spec list.
  - `reports.py`: e-mail/report frames, xlsx, PDFs via `pdf_report.py`.
  - `hourly.py`, `mailer.py`, `recipients.py`.
  - `bulk_import.py`: the Excel/paste import.
  - `changelog.py`, `drafts.py`.
- `pages_src/`:
  - `home`, `indent` (with `delivery`, `items`, `state`, `indent_actions`), `my_indents` (All indents), `po_upload`
  - `production` (production + batching), `tracker`
  - `access` (with `mail_admin`, `import_indents`), `bulk_download`
  - `login`, `common` (CSS, sidebar, session).
- `scripts/wake_and_send.py`: the hourly trigger. `scripts/hourly_mail.py` is the manual run for a machine that has secrets.
- `tests/`: pytest, **341 tests passing** (9 Dec 2026). Run `python -m pytest -q` and `python -m pyflakes core pages_src app.py ui_tests`. GitHub also runs these plus the Playwright UI check (`ui_tests/`) on every push and PR ("App checks").
- `MT_INDENT_BUILD_SPEC.md` is the original build spec. `README.md` is the setup guide.
- Requirements: streamlit>=1.67, gspread, google-auth, pandas, tzdata, fpdf2, openpyxl, pdfplumber; packages.txt: tesseract-ocr.

**Commit message trailer used in this project:**

```
Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
```

- **Files produced earlier** (outside the repo):
  - `Indents_16-Nov-2026_customer_x_store.xlsx`, with sheets: All indents, Customer x Store, Notes.
  - `Missing_SKUs_vs_master.xlsx`: 28 missing, 24 rows to add, 10 matched. This is now resolved, because the live master has all of them.
  - A dummy PO PDF, `TEST_PO_IND-20261114-PTP-0001.pdf`, used for testing.

## 8. Open items and next steps

0. PO reader built; needs a More PO sample to confirm its layout.
1. Add the **Production e-mails** recipients (Access → E-mails). The user will do this later. Until then the 8 AM run reports "no active recipients".
7. **Remind the user**: box packs ("1 Box", e.g. Namdhari green apple) show only "N Box" on the make-ready list;
   box kg / pieces per box are not known yet. Also box counts for kg and gram packs need box weights.
2. Namdhari: confirm the real store name (rename it in the Customer List) and confirm whether rates are per tray/box or total.
3. More: decide whether the Hubli and Mangalore supply need their own stores (and separate indents).
4. Master data clean-up: the duplicate "2PC - Snacky Kiwi", and whether Orange Imported sits under the Orange or Mandarin parent.
5. Revoke the unused Gmail App password "MT Indent".
6. Upgrade the GitHub Actions versions later; GitHub warns about the Node 20 deprecation, but it is harmless for now.

## 7. Speed rules (16 Nov night: "make it light and fast")

- **24 Nov 9:50 AM (user: every click refreshed the whole page)**: the Create indent item area (attach, add form,
  item table, Submit / Update, dialogs) is ONE fragment `items._items_area`; adding an item reruns only it
  (`st.rerun(scope="fragment")`); it autosaves at its end. The New Mapping variety maps are cached
  (`masters._variety_maps`), not rebuilt from 4,862 Combination 1 rows on every rerun.

- Item form (Create indent), Home, All indents and Upload PO bodies are `st.fragment`s: their toggles and filters
  rerun only that part. Adding an item reruns the whole app once (to refresh the table).
- Downloads (PDF / Excel / CSV) are built only when clicked (`data=lambda: ...`, `on_click="ignore"`).
- Draft autosave writes to the Drafts tab at most once a minute (`state.THROTTLE_SECONDS = 60`); adding or
  removing an item does not force a write. An edit draft whose edit time has closed (and is not a PO fix) is
  cleared instead of reopening (`state.drop_closed_edit`), so Create indent never gets stuck on it.
- Indent_Lines is cached 60 s, already prepared (`indents._cached_lines`); every save clears the cache at once.
- Dialog buttons set `pending_*` and the dialog opens in the same run (no extra `st.rerun()`).
- Removed dead code: Box_Conversion / box conversion, spec mapping list, Mapping Whole "Repacking" column,
  the old hourly indent mail (overall / customer level), send_po_mail, unused helpers.

## 9. Working style the user expects

- Keep replies short: what changed and what the user must do. The user finds long, back-and-forth messages heavy.

- Short, plain-language replies. Do the work end to end (including in Chrome when asked). Ask only when the choice really matters.
- On-screen labels stay short, with no explanations inside dropdowns (e.g. roles show as "Warehouse", "Sales", "Owner", "Creator").
- Keep the e-mail formats stable once agreed.
- Test before pushing: run pytest and pyflakes; check the live app after the redeploy.


### 30 Nov (user): Zepto and Zomato send several POs

- `multi_po_customers` default is now **Swiggy, Zepto, Zomato**: any number of POs per indent, summed; **End of POs**
  freezes it. (A Streamlit secret `multi_po_customers`, if set, still wins.)
- **A frozen indent of a multi-PO customer takes more POs** when it was frozen by a PO and End of POs was never
  pressed (`indents.can_add_po`; `freeze` appends the PO, the indent stays Frozen) — so the Zepto / Zomato indents
  of the days before the change (any delivery date) can get their missing POs: Upload PO → **PO done** → **Add
  another PO**; All indents card / Open → **Add PO**. After End of POs nothing more is added.
- Such frozen indents show their real differences (not "more POs coming") in the tracker and the Indent_vs_PO tab.
- Checked on 30 Nov: no Zepto / Zomato indent had two PO rows, so summing changes no old figure.

### 30 Nov afternoon (user): the three pre-production pages are LIVE; the old trial pages are out of the menu

- Live menu section **"Pre-production"** (owners + warehouse; not sales): **Pre-Production Actual**
  (`/preprod-actual`), **Production Detail Process** (`/production-detail`), **Production Summary**
  (`/production-summary`). Code brought over from the trial branch `sheet-logic-rebuild` as it stood on 30 Nov:
  `core/prod_actual.py`, `core/processed.py` (shared maths), `core/processed2.py`, `pages_src/prod_actual.py`,
  `pages_src/processed2.py`, `common.day_input`, tests `test_prod_actual / test_processed / test_processed2`.
  Rules are the trial's (see its CLAUDE.md, 27 Nov sections): executive per table, gram / box customer lots, whole
  pieces, sum check up to 102 %, submit needs 95 % (comment below 100 %), lotting loss on Category efficiency.
- **Old look kept**: only the pages came over, not the trial's Material theme (`common._THEME_CSS`, config.toml).
- Sheet tabs (created on first save, start empty on live): `Production_Actual`, `Processed_Table`,
  `Grading_Executives`, `Brand_Master`, report tab `Production_Tracking_2`.
- **Removed from the menu** (user): "Pre-production (owners, trial)" (Pre-production actual, Batching plan) and
  "Dispatch (owners, trial)" (Actual dispatch, Returns, Return grading, Dispatch check). Their code
  (`preprod_city`, `batch_city`, `dispatch`, `regrade` …) and sheet tabs stay untouched; their addresses go to the
  landing page. The Production sheet's Creator-only "Pre-production actual" tab still reads the old data.
- Not brought to live: the trial's Dispatch / Returns (Option 2) pages and the older "Processed" / "Production
  Tracking" (option 1) pages.

### 30 Nov evening (user-approved preview): Remarks per item

- **Remarks** (optional, one line, max 200 characters) on every indent line: `IndentLine.remarks`, Indent_Lines
  column **remarks** (last column; `models.clean_remark`). Typed on Create indent (box right after Price in the Add item row, the
  **Remarks** column of the item table, the phone edit dialog) and on All indents (Edit / Add item dialogs); shown
  under the item name on the cards and in Open. A changed remark is a new version + Change_Log (field `remarks`).
  The store's last order does not carry remarks into a new indent.
- **Batching**: `production_calc.batching` clubs the remarks of the lines in a row (`join_remarks`, each once,
  " | " between); **Remarks** is the last column of the Batching page, PDF (only when any), Excel, CSV, the
  Batching_Sheet tab (after Facility; older tabs keep their rows) and the **hourly Batching mail** (table column
  only when a line has one; always in the Excel). Not in the BLR dispatch sheet and not in the SO/PO mail (user
  was asked; left out until he says).

### 5 Dec (user-approved previews, live for everyone): inter-city indents (Mumbai → Ahmedabad / Pune)

- **Customer city** on Create indent, after the store, only in cities of secret `customer_cities`
  (default {Mumbai: [PTP Mumbai, PTP Ahmedabad, PTP Pune]}); default = the indent's city. Indent_Lines column
  **customer_city** (last; blank = same city). Sales never pick a stock facility. One indent per city + customer +
  store + date **+ customer city** (`find_duplicate`), so Zepto Mumbai and Zepto Ahmedabad can share a facility.
  The Batching sheet shows such a point as "<store> → PTP Ahmedabad" (`transfers.point`).
- **Take from** (warehouse): stock facilities per city, secret `stock_facilities` (default {Mumbai: [R Cold, Unit 5,
  Hiravati]}; first = hub). These are the physical warehouses, not the Create-indent facilities
  (PTP_Nishigandha / PTP_Satyaraj). Batching sheet: columns **Customer city, Take from** after Delivery point
  (screen, PDF, Excel, CSV, hourly mail, Batching_Sheet tab as its last two columns) and a **Take from · warehouse**
  editor (Save facilities) → tab **Take_From** (last row per date + city + customer + point + SKU + variety wins).
- **Pre-Production Actual**: in Mumbai, step 1 starts with **Taken from facility** (required; default = the fruit's
  most used Take from for this day / next day) and **Lot / container no.** (optional) → Production_Actual columns
  `taken_from`, `lot_no`.
- Menu **Transfers** (owners + warehouse): **Inter-city transfer** (`/transfer`): from city → delivery date → to city;
  lines without Take from block (link to the Batching sheet); "One vehicle per facility" or "Move all to <hub>, one
  vehicle"; per facility: Send qty (starts at the indent), vehicle, driver, leaves at; Send extra tick when above the
  indent; **Send · lock** → tab **Transfer_Lines** `TR-MUM-001`; transfer note PDF; owner **Cancel** (status rows,
  last save wins). **Receive transfer** (`/receive-transfer`): Received / Damaged per item → tab
  **Transfer_Receipts**; status Match / Short n / Extra n. Code `core/transfers.py`, `pages_src/transfers.py`,
  tests `tests/test_transfers.py`.
- Not done yet: the PO / dispatch / returns of an inter-city indent still sit under its own city (Mumbai); no push
  alert on a short receipt; Ahmedabad users need "PTP Ahmedabad" in their Access cities to see Receive transfer.

### 7 Dec night (user, live): Bangalore remark = spec, like Mumbai

- **A typed remark is that line's spec in Bangalore too** (it already was on the Batching sheet): the estimates use
  the count typed on the line for kg and punnet lines as well (`preprod.typed_city` is now true for every city;
  secret `remark_optional_cities`, default none, can leave a city out). Nothing typed → the mapped spec.
- **Bangalore must type it from the indents of Wed 9 Dec** (delivery date): `preprod.remark_must(city, date)`,
  secret `remark_required_from` ({city word: 'YYYY-MM-DD'}, default Bangalore 2026-12-09). Earlier Bangalore
  dates stay optional; other cities are a must as before. The label is the same in every city
  ("Cux expected quality / variety / spec").
- `preprod.typed_counts` no longer reads a quantity as a count ("125 Counts . 240 Box" → 125 only).
- Master 7 Dec: PTP Bangalore Trent "1Kg - Mandarin Orange Imported"; Swiggy "1Box - Bulk PP Royal Gala Apple"
  (Gala, Box). IN-172 line 2 was corrected in the sheet to that box SKU (lot Box, 240), still version 1.

### 8 Dec (user, live): store name in every city and facility

- **＋ Add store location** and the **Cux Delivery Point** pills now show at the direct facilities too (PTP_Spar,
  PTP_Fusion_Huskur). There the facility itself is the first pill and stays the default delivery point; the
  customer's store names follow, and a new one can be typed (saved to the Customer List on Submit, as elsewhere).
  `delivery._my_stores`, `delivery.render`. Other cities / facilities are unchanged (they already had it).

### 9 Dec (user, live): the remark is not a must in Bangalore

- The 9 Dec start of the required remark in Bangalore is **off**: `preprod.remark_must` is false for the cities of
  secret `remark_not_required_cities` (default Bangalore). A remark typed there is still that line's spec
  (Batching sheet and estimates). Other cities: a must, as before.

### 9 Dec (user, live): the same SKU once per variety on one indent

- Submit no longer stops with "'X' is added more than once" when the lines differ in variety (fruit that asks
  for a variety, i.e. Apple): `indents.validate` checks name + variety there; the same name + same variety is
  still refused. (The Add item form allowed it since 6 Dec; only Submit blocked.) `changelog.diff` follows such
  lines per variety.
- **Known gap**: PO qty is still kept per SKU name, so a PO line for that name lands on the first variety's line
  and the other shows "Not on PO" (`indents.po_vs_indent`, PO_Freeze `po_qty_json`).

### 10 Dec (user, live): Bangalore types "spec / remark"; Swiggy blueberry punnet

- **Spec first, then '/' and the remark** (Bangalore; secret `remark_spec_first_cities`): "30 count / shiny",
  "24 C /26C - 160 g". `preprod.spec_part / spec_text / typed_counts(spec_first=True)`: the leading '/' parts that
  are a count or size are the spec ("count", "counts", "C", "mm" all read); nothing after it is read as a count.
  Estimates use it (`with_remark(..., spec_first)`), and the **Batching sheet Spec** shows it our way ("30C",
  "24C, 26C", "16mm") with the whole remark still in Remarks. A remark that does not start with a spec
  ("Apple 150 Counts") works as before (numbers anywhere; Spec shown as typed). Other cities unchanged.
- **Punnet** is a lot word now (`lots`: "1Punnet - X" -> lot Pack, lot size "1 Punnet"), so Swiggy Bangalore's
  "1Punnet - Imported Blueberry" can be picked on Create indent. Swiggy's "Imported Blueberry 1 Box" is ONE
  punnet (user 10 Dec), but "1Box - Imported Blueberry" is still read as a tray of 12 (27 Nov rule): the team must
  pick the Punnet name. IN-227 / IN-228 (10 Dec) and IN-206 (9 Dec, with its two POs in PO_Freeze) were renamed
  to the Punnet SKU in the sheet (lot Pack), no new version.

### 10 Dec (user-approved preview, live): one Upload PO window for every city and customer

- The Mumbai PO window (7 Dec) is now **common to every city** (`config.po_window`, secret `po_window_cities`,
  default ["*"]) for delivery dates from **10 Dec** (`config.po_window_from(city)`: Mumbai keeps 7 Dec via
  `po_window_from`; every other city `po_window_from_all`, default 2026-12-10). Older indents keep the old rules
  (first PO freezes / End of POs), so no earlier figure changes. Every customer: upload a PDF / Excel / CSV **or**
  type the PO qty, then **Add PO** (indent stays open), **Add and freeze** or **Cancel**. No End of POs button and no
  Freeze dropdown inside the window any more; Replace / Remove a PO after the freeze (owners) works everywhere.
- **PO number a must** for Swiggy, Zepto, Zomato, Amazon, Flipkart **in every city** (secret `po_number_required`,
  default {"*": [...]}; a city's own entry wins over "*"). Others may leave it blank; a typed number is kept.
- **Add PO** takes a partial entry (at least one qty). **Add and freeze** needs a qty on every indent item across
  all POs, **0 typed** for an item not coming; when the PO came from a file, items missing from it become 0
  by themselves (`indent_actions.po_errors`). Earlier POs already covering everything + nothing new typed → it
  only freezes.
- **Cancel, Esc, the X and going back / to another page (phone back) all drop what was typed**: nothing saved, the
  next Upload PO opens empty (`indent_actions.cancel_po`, dialog `on_dismiss`, `left_page` called from app.py with
  the page; boxes keyed per open via `po_opened`).
- **Colour view on the first PO too** ("Indent vs this PO": Done green / Pending red / Extra yellow / Not on indent
  orange), the same table as for later POs (`_earlier_pos(first=True)`).
- UI check (`ui_tests/ui_check.py`) now opens the PO window on laptop and phone (seed indent IN-001, Zepto).

### 11 Dec (user, live): Bangalore Zepto template upload; facility is never a delivery point

- **Zepto indent file box** on Create indent (Bangalore · Zepto only, new indents; secret `zepto_template_cities`;
  `core/zepto_blr.py`, `pages_src/zepto_blr.py`, tests `tests/test_zepto_blr.py` with the two templates in
  `tests/data/`). Template: top row = date | PO | "ZEPTO INDENT ( CHEEMASANDRA )" / "( FUSION )"; heads
  CUSTOMER SKU NAME / PRODUCT NAME | CHOLAPPANAHALLI | YALACHANAYAKANAPURA | STOCK AVAILABILITY | PACKED | BUFFER |
  UOM | GRAMS | packsize | Bloom Sticker | SPEC | Foam. **One indent per store column with a qty** (columns right
  after the name, matched to the Zepto stores, small spelling slips allowed). **Facility = the top row when
  readable** (FUSION → PTP_Fusion_Huskur, CHEEMASANDRA → PTP_Cheemchandra; a notice when it differs from the pills),
  else the facility chosen. Our SKU = name + packsize + UOM ("Kiwi Green", 3, PIECE → "3PC - Kiwi Green"; saved
  links, then close name, else picked). **Spec** = the SPEC column; blank → must be typed before Submit. GRAMS /
  Bloom Sticker / Foam prefill the **Remark**; saved as "spec / remark" (10 Dec style). Rows with 0 everywhere and
  the total row are left out. File date ≠ delivery date chosen → a tick is needed. Time = the store's usual time
  (Delivery times), else the one picked. All stores are checked before any is saved.
- **One indent per city + customer + store + date + facility in Bangalore** (`config.facility_split`, secret
  `facility_split_cities`; `indents.find_duplicate`), so Yalachanayakanapura can have a Cheemasandra and a Fusion
  indent the same day. The store pills' "placed / PO done" mark counts only the chosen facility's indents. Batching
  sheet / BLR dispatch sheet take a row's Facility by SKU first (`add_facility`, `dispatch_sync`); the same SKU for
  the same store from two facilities on one day is still one row (not seen: the two files carry different fruit).
- **A facility name is never a Cux delivery point** (user; undoes the facility pill of 8 Dec): at PTP_Spar /
  PTP_Fusion_Huskur only the customer's stores are offered (＋ Add store location for a new one) and nothing is
  picked by default. Old indents saved with the facility as the store (e.g. Zepto IN-215, IN-234; Reliance IN-246)
  still open for edit; their data was not changed.

### 11 Dec evening (user, live): production tab in the Mumbai layout ("Auto New" Bangalore, "Auto" Mumbai)

- The Bangalore tab "Auto Production Summary" had its header changed to the Mumbai 43-column layout while the app
  still writes the older 40-column order (values under the wrong heads). User: **leave that tab and its writing as
  they are for now**; build the corrected one beside it and compare.
- `auto_sheet.publish_new` (runs with every `publish`, and once after a restart via `app._views_once`): per city
  (`NEW_TARGETS`, secret `auto_new_sheets`) rewrites row 2 down of **"Auto New"** in BLR_Production Actual Master
  (Bangalore lots) and **"Auto"** in MUM_Production Actual Master `1v-NrHYAeGMsNDVeby-lPE5l251KsBuaRX7U7zrQcjak`
  (Mumbai lots; its "Manual" tab is never touched). The tab is made with the Mumbai heads (`NEW_HEAD`, A..AQ) when
  missing. Needs the service account as Editor on each file; a city without access is skipped, the other still writes.
- Columns as Mumbai: Production Facility (`taken_from`; Mumbai names as the sheet: R Cold -> "R Cold NG PH",
  Hiravati -> "Heeravati", secret `auto_facility_names`), Delivery Date = production date (none stored per lot),
  Prod-Exec name, Table #, B1 boxes; **Cux Lot = number + unit** ("2PC" -> 2 / Pcs, "250gm" -> 0.25 / KG,
  **"1Box" -> the box weight / KG**, user); variety blank -> "-"; dates as real dates (d-m-yy); H..Sum check are
  the Mumbai formulas (K sums an item's customer-lot rows when it has several). Tests `tests/test_auto_new.py`.
- **Look and dropdowns as "Manual" (11 Dec 5 PM, user)**: both tabs carry Manual's header colours, the Category
  Efficiency % colour rule, centred cells, number / date formats, column widths and the **dropdowns** (Production
  Facility, Parent SKU, Origin, Variety, Brand, Classification, Cux Lot Unit). Mumbai "Auto" = Manual's own lists;
  Bangalore "Auto New" = Manual's lists + Bangalore's own values (facilities PTP_Cheemchandra / PTP_Spar /
  PTP_Fusion_Huskur), not strict, so a new name shows a small warning mark instead of being refused. These were
  applied once on the sheets (not by the code): a tab the app has to recreate comes back without them.
  Fruit names follow Manual's dropdown (`auto_sheet.sheet_name`, secret `auto_names`: Avocado -> "Avocados").
- **Only the app writes these two tabs** (user): each is a protected sheet; editors = the app's service account
  and vamirtheeswaraa@ninjacart.com (Google does not let the person who sets the lock leave himself out).
- **11 Dec 5:20 PM (user: "same to same")**: Bangalore's **"Auto New" is now a copy of the Mumbai "Manual" sheet
  itself** (copied across files, so fonts, borders, header height and the coloured dropdown chips came with it;
  its Mumbai rows were cleared and the app's rows put in). The first app-made tab is kept as "Auto New (plain)"
  (not written any more; can be deleted). **11 Dec night (user)**: its dropdowns now hold **Bangalore's own values** with their own chip colours
  (Facility, Parent SKU, Origin, Variety, Brand; set by hand in the sheet, Display style Chip). A new name the app
  writes shows a warning mark until it is added to the list **in the sheet** (Data -> Data validation): the API
  cannot set chip colours, and re-setting a list by API loses them. "Auto New (plain)" was deleted by the user.

### 11 Dec 5:45 PM (user-approved preview, live): Avo Monitoring on the live app; one sign-in

- **Avo Monitoring is brought over from the trial app exactly** (`core/avo.py`, `pages_src/avo.py`,
  `pages_src/avocam/`, tests `tests/test_avo.py`, check `ui_tests/avo_check.py`; requirement `pillow`). Own Google
  Sheet "Avo Monitoring Master" (secret `avo_sheet_id`, default `1UrUFxv4qrQfmTs3U7l9NQeWhFlVdG-PV1sBQde0PVwk`; the
  service account needs **Editor**); the app writes only `Avo_` tabs. See the trial's CLAUDE.md (10–11 Dec) for the
  pages: Log inputs, Quality view (Xavier's / Dhanush's / Ops input + Action output), Summary, Access.
- **One sign-in**: the MT Indent PIN first; if it fails and the e-mail is on Avo Access, the Avo PIN
  (`login._do_avo_login`). An Avo PIN of someone who also has MT Indent access signs them in as their MT user.
  People only on Avo Access see only Avo Monitoring (`avo.is_avo_only`, own side menu).
- **Avo Monitoring in the menu only with Avo access**: an Avo Access row, or MT **Owner / Creator** (always,
  `avo.is_owner_level`; they also get its Access page). Others opening an Avo address get "You don't have access to
  Avo Monitoring" (`avo_page.render_no_access`). Summary for everyone with Avo access.
- Sales: Indents only; Warehouse: Production + Pre-production; Inter-city transfer / Receive transfer stay out of the
  menu (8 Dec).
- `ui_tests/seed.py` adds a Sales and a Warehouse tester (CSV only); `avo_check.py` 0 problems, `ui_check.py` 118
  passed (11 Dec 17:45).

### 11 Dec 6 PM (user, live + trial): who types the inputs

- **Xavier's input only Xavier, Dhanush's input only Dhanush, Creators both; Owners (MT or Avo) neither**
  (`avo.can_give`). Logins per input on Avo Access → "Who gives the inputs" (Avo_Settings `xavier_emails`, default
  xavier@ninjacart.com; `dhanush_emails` = dhanushchandra@ninjacart.com, set 11 Dec). Others see "Only X can type here".
- **Xavier and Dhanush on Avo Access only for Creators** (11 Dec 6:20 PM, user): their rows are hidden from everyone
  else (Avo Owners included) and only a Creator can change them (`avo.protected_emails`, `may_change`); the "Who gives
  the inputs" box is Creators only.

- **Ops input / Action output: never Xavier or Dhanush** (11 Dec 6:30 PM, user): `avo.can_give(user, "ops")` is false for their
  e-mails ("Only the ops team can type here."); Creators and everyone else with Avo access can.
- **Esc closes a full-screen photo** (11 Dec 7:15 PM, user): `avo_page._esc_closes_photo` (a keydown listener on the page,
  replaced on every run).

### 11 Dec (user, live): Kiwi lot without Pcs/box gave MT kg 0

- A Kiwi lot (size in mm, so no count) saved on Pre-Production Actual without **Pcs/box** could not turn MT packs
  (3PC × 170) into kg: MT kg 0, sum check 7 %, Submit blocked. Now: **Pcs/box is required for Kiwi** on
  Pre-Production Actual (`prod_actual.entry_errors`, fruits in `processed.PIECE_ONLY`), and on **Production Detail
  Process** a lot of a piece fruit (or with a PC customer lot) that has no Pcs/box shows a yellow box "Pieces per
  box missing" + **Save Pcs/box**, written onto the saved lot rows (`pages_src.processed2._pcs_fix`,
  `prod_actual.update_entries`; `processed2.items` carries `entry_ids`). Until then MT kg reads "Needs Pcs/box".
- **Kiwi box = 100 pcs by default** (11 Dec 8 PM, user): `processed.default_pcs` (secret `default_pcs_per_box`,
  default {Kiwi: 100}) fills Pcs/box on Pre-Production Actual (can be changed) and is used on Production Detail
  Process for any Kiwi lot saved without it (`processed2.items`). Table 5 Kiwi of 11 Dec got 100 saved on the lot.

### 11 Dec 11 PM (user-approved preview, live + trial): open lots first; City + Facility dropdowns

- **Production Detail Process**: the lots are listed **Open** first (Not started, then In process) and **Submitted**
  below, table order kept inside each part (`processed2._body`, `_rank`). The per-executive header strips are gone;
  with "All" chosen each card names its executive; the Executive pills still filter.
- **Production sheet and Batching sheet**: **Dispatch City** and **Facility** are dropdowns side by side
  (`production._filtered`; Facility only for a city that has facilities, default "All facilities"). A facility shows
  only the indents placed at it (`config.facility_of`); the label of the downloads carries it. On the Batching
  sheet the filter is applied to the rows of the page and its downloads (`bs_facility`); the **Batching_Sheet tab is
  still written with every facility**, and the hourly mail and the BLR dispatch sheet are unchanged.
- Not done (user: "let's not change the sheet"): column P of "Auto New" stays a number.
- **12 Dec (user-approved previews): slot by the clock, Excel-like Summary, who types where, safer photos.**
  Log inputs: Date = today and Time slot set by the clock, both locked (`avo.nearest_slot`: each gap split at its
  middle; 4:30-10:30 AM = 8:30 AM, 10:30 AM-2:30 PM = 12:30 PM, 2:30-6:30 PM = 4:30 PM, 6:30-10:30 PM = 8:30 PM,
  10:30 PM-4:30 AM = 12:30 AM); the slot is taken again at Submit; a draft is kept per chamber and moves to the next
  slot with a notice, an earlier day's draft is cleared (`_carry_draft`). Summary = one `st.data_editor` grid
  (Facility, Chamber, each input + its "at" time); type + Enter saves with its stamp (`_summary_saved`); grey columns
  are locked; earlier days read only. `avo.can_give(user, kind, city, facility)`: Xavier / Dhanush their own column,
  Creators all, ops input + action output = Owners (every city) and Operations only in their Avo Access cities /
  warehouses (none set = every city), never Xavier or Dhanush; Quality view uses the same rule. Camera (`avocam`):
  the shrunk photo stays in the phone's localStorage until the app has it and is sent again every 4 s (a phone that
  drops the connection while the camera is open no longer loses it); the file box is not rebuilt while the camera is
  open; no time limit on a photo (an old one is only amber).
- **12 Dec 12:30 PM (user-approved preview): Summary = the earlier table, typing inside the cell** (component
  `pages_src/avosum/index.html`, `avo_page._summary` / `_summary_save`): Facility 12 %, Chamber 10 %, four inputs 19.5 %
  each, full facility / chamber name on hover; time on top of each cell, **only the ops input names who**; click your
  cell, type, Enter saves (Shift+Enter new line, Esc cancels); cells you cannot type in are plain; Action output only
  after an Ops input; earlier days read only. **Facility filter** (All / one facility). The "at" columns are gone.

### 12 Dec (user, live + trial): PTP Nashik and PTP Trichy removed

- `masters.Masters.cities` leaves out the cities in secret `hidden_cities` (default PTP Nashik, PTP Trichy), so they
  are offered nowhere (Create indent, Access, production pages, add SKUs, import ...). Their rows in All Cux City /
  Customer List stay in the sheet; take a city out of the list to bring it back.

### 12 Dec 5:36 PM (user-approved preview, live): Dashboard page first; Home stays

- **Dashboard** (`/dashboard`, `pages_src/dashboard.py`, numbers `core/dashboard.py`, tests `tests/test_dashboard.py`;
  same code as the trial) is the first page of the Indents menu and the **landing page** for everyone who makes
  indents (Sales, Owners, Creators; each sees their own cities, `indents.visible_to`). **Home stays in the menu**
  (Dashboard, Home, Create indent, All indents, Upload PO). Warehouse unchanged (Production first).
- One row: **Today / Last 7 days** (yesterday and the 6 days before; default) + **From – to** delivery dates +
  **City** + green **Create indent** (5:45 PM, user: From and To are two date boxes, not one range box). Dark box: Total Indents + Total POs, city table (columns BLR, MUM, CHN, HYD, DEL,
  PUN, AMD, CBE in that order + Total; rows Indents, Cux delivery points); right: Uploaded POs + Awaiting For PO (same
  height as the big box). One box per customer: POs · n, Pending PO · n / All POs in, row per city: Indents, Boxes
  (ordered qty added up), Categories (unique Parent SKUs). Own scoped CSS (`st-key-dash_bar`, `db-*`).

### 12 Dec evening (user-approved previews, live + trial): Pre-Production Actual returns, brands, origins

- **Step 3 order: Stock, Executive name, Table number, Number of boxes.** When Stock = **Returns** (and the lot has a
  Pcs/box) a **+ Loose pieces** box sits after the boxes: boxes, pieces or both (`n_box + pcs / pcs_per_box` is
  saved in `boxes_moved`, the pieces typed in Production_Actual column **loose_pcs**, `prod_actual.pcs_to_boxes`).
  Kg, Production Detail Process and the sum check work as before. Saved-lines table: Boxes ✎ = whole boxes,
  "Loose pcs" column when any. Production sheet ("Auto New" / "Auto"): N = whole boxes, **O (Cux lots, B2) = loose
  pieces**, AF = `N*I + O*I/J` (`processed2.items` `loose_pcs` / `full_boxes`).
- **Origin and Variety only from the New Mapping Parent tab** when it has the fruit (`prod_actual.mapped_only`;
  Avocado: Kenya, Tanzania · Hass). Old lots / seed rows with other origins or varieties are left out.
- **A brand belongs to its fruit + origin, any variety / size** (`prod_actual.brands`); never shown for another fruit.
- Brand name / Executive name: placeholder "Pick, or type a new …"; a typed new name shows a small green
  **✓ New brand · saved with this lot** / **✓ New name · added to <city>** under the box (`_NEW_TICK`).
- **12 Dec 7:15 PM (user): PO alerts = PO difference (increase / decrease) and New SKU in PO only; "Spec not mapped" is off** (`alerts.alert_kinds`, secret `alert_kinds`, default ["diff", "new"]).
- **12 Dec 7 PM (user-approved preview): "＋ New" for Brand name and Executive name.** The dropdowns only list
  existing names (no typing a new one into them). **＋ New** (green, right of the box) turns the box into a text box
  with a green **✓** (add) and **✕** (cancel) (`prod_actual._type_new`, `_brand_box`, `_exec_box`). A new brand is
  chosen at once, shows "✓ New brand · added for <fruit · origin> · saved with this lot" and goes to Brand_Master
  with the lot; a new executive is saved for the city at once ("✓ New name · added to <city>"). Phone: these two
  rows are full width (`pa_nwrow_*` CSS); the × remove-name button stays laptop only.

### 12 Dec 7:20 PM (user, live + trial): Chennai indents need the spec

- **PTP Chennai: the "Cux expected quality / variety / spec" box is a must on every item** of a new indent (Submit
  waits for it), whatever the other remark settings say (`preprod.remark_must`, secret `remark_required_cities`,
  default ["Chennai"]). Bangalore stays optional; other cities were already a must.

### 14 Dec (user, live + trial): Auto tabs use the Mumbai Manual's H formula

- Mumbai "Manual" (and Chennai "Manual") changed column **AF (H, NW taken to tables)** to
  `=IF(N=0, IF(Q="pcs", O*R, O*P*S), N*I)`. The app's "Auto" (Mumbai, Chennai) and "Auto New" (Bangalore) now write
  the same formula (`auto_sheet._new_formulas`); AG..AP were already the same.
- N / O are filled the way that formula reads them (`auto_sheet._moved`): boxes only → N; returns in loose pieces only
  → N blank, O = pieces (Pcs lot) or the pieces' kg ÷ the lot's kg (kg lot, e.g. 50 pcs of 0.1 kg as 250 g lots = 20);
  boxes + loose pieces → N = every box incl. the part box (kg right), O = the pieces (shown only; Manual ignores O
  when N is filled).
- **Formulas on every lot** (14 Dec, user: "show the formula when a cell is selected"): R, T and AF..AP are written
  on lots not yet processed too (they show 0 until processed); an item's 2nd+ customer-lot rows keep only R / T
  (its totals are on its first row).

### 14 Dec (user-approved previews, live + trial): Dashboard boxes are real boxes; indents on hover

- **Boxes** on the Dashboard is no longer the ordered qty added up (KPN 4000 packs of 5 showed 4000).
  `dashboard.line_boxes`, per line: piece packs = qty x pcs per pack / count (**two or more counts = their
  average**), kg and gram packs = kilos / box kg, Blueberry = punnets / 12, a box / tray SKU = its qty. The count
  = the one typed on the line (spec-first remark; a weight range like "200-250 g" is not a count), else the mapping
  as the estimate tabs read it (`_opts`: Combination 1, then the fruit's Parent-tab box, then the old masters).
  A part box is a whole box: each line is rounded up, then lines are added. A line with nothing to work from is
  left out and the card says "+n no spec" ("—" when no line could be worked out).
- **Customer cards = one component** (`pages_src/dashcards/index.html`, `dashboard._cards`): cursor (phone: tap) on
  the customer name -> a list of its indents for the chosen dates / city (store, facility, time, Boxes,
  Categories, PO tag, Total row); it stays while the cursor is on it and opens upwards near the page end. Click
  an indent -> that indent big, on the Dashboard itself (items, lot size, qty, spec used, boxes). Esc / click
  outside / X closes it back to the list; filters are untouched (no rerun).
- **14 Dec 4 PM (user)**: Dashboard: the mapping lookups are kept 10 minutes (`dashboard._map_store`; Last 7 days
  took ~20 s on every run). **Kiwi: a box is 100 pcs whatever the size** (`processed.default_pcs`), so a typed
  "36C" that matches the mapping's "36mm" still gives boxes (Chennai Zepto showed "+6 no spec"); a name with
  "(Pack of 3)" and lot Pack counts as 3 pcs a pack (Flipkart Chennai kiwi).
- **14 Dec 4 PM (user): the "Allow PO alerts" prompt comes at most twice a day on one device**, every day until
  alerts are allowed (`push_ui.ASKS_A_DAY`; the count is kept in the browser, localStorage `mt_alert_asked`, by
  the push component: `tally` on the dialog's button, `asked` returned by the check). Before, every refresh
  asked again. Its text no longer lists "no spec mapped" (that alert is off since 12 Dec).
- **14 Dec 4:15 PM (user), Production sheet / Batching sheet**: the **Production estimate PDF is left aligned** (title,
  section heads, tables, cells; `production._estimate_pdf`); the **Dispatch City / Facility dropdowns are dark like
  the Delivery date bar** (`_FILTER_CSS`, container key `<prefix>_filters`); each customer table of the estimate
  shows **Placed / Updated <date, time>** next to its heading (screen chip + PDF section title): the latest time one
  of that customer's indents was placed or edited, a PO / freeze / lock not counted (`production._block_stamps`).
- **14 Dec 4:25 PM (user)**: Dashboard indent view: a box / tray SKU shows its **spec** in "Spec used" (the one typed
  on the line, else the mapped counts), not just "box"; "box" only when there is no spec at all. Boxes = the qty as before.
- **14 Dec 4:40 PM (user-approved preview)**: Dashboard: the indent popup opens **at the cursor** (just below-right of it;
  340 px wide; shifts left / opens above near the edges; does not follow the cursor), not under the whole card
  (`dashcards/index.html` `showPop(ci, el, ev)`; keyboard Enter = under the name).

### 14 Dec 10 PM (user-approved previews, live): "Upload PO new" page — PO names matched to the indent

- New menu page **Upload PO new** (`/upload-po-new`, Indents section, after Upload PO): the same page
  (`po_upload.render(user, new=True)`); only its PO window differs (`indent_actions.new_window`: the page of the run
  is `upload-po-new`, or secret `po_new_everywhere = true`). **Upload PO and the PO window opened from every other
  page are unchanged.** Tried on the trial first (14 Dec 8 PM); the user will use it for a few days.
- In that window (common PO window only): **Upload File | Type by hand** switch (by hand drops a chosen file). After
  a file is read (`_match_table`, `match_lines`; tests `tests/test_po_match.py`) the indent's items keep their
  names; each row has **Name in the PO** = a list of the PO's lines of that fruit (Parent SKU, or the variety when
  the PO names only that), closest first, + "Not on this PO", then the yellow PO qty box (editable). Sure = saved
  link / same name (plain box); a guess is a **yellow** box. A PO line sits on one indent item only; two sure lines
  of one item are added up. A guess is put on an item only when the lot agrees (pcs with pcs, kg with kg) and the
  item is **not already complete from the earlier POs**; otherwise it starts below and is still offered.
- **Items on the PO that are not in this indent**: PO name, **Saved as** (our style, editable), PO qty, "Or put it
  on an indent item" (any free item). "Not on this PO" on a row sends its PO line here as a new line item (indent 0).
- On save: names matched to an indent item go to PO_Item_Map (remembered); **no indent item is renamed** there.
- **14 Dec 10:20 PM (user): the new window IS Upload PO now.** The separate "Upload PO new" page is gone from the
  menu (its address goes to the landing page); the one **Upload PO** page, and the PO window opened from Home /
  All indents / anywhere, use the matched-names window (`indent_actions.new_window`: secret `po_new_everywhere`,
  default **true**; set it false to bring the old window back).

### 14 Dec 10:45 PM (user, live + trial): Delhi facility

- **PTP Delhi** has one facility, **DS Cold Packhouse** (`config.facilities` default; with a store step like Chennai,
  not a direct facility). A `facilities` secret, if set, wins over this default and needs Delhi added by hand.

### 15 Dec 1:30 AM (user, live + trial): delivery time slots for the whole day

- **Expected delivery time: 12:00 AM to 11:30 PM in 30-minute slots, every city** (was 10 AM-8 PM;
  `config.delivery_window` default 00:00-23:59, so a typed 23:45 is fine too). Secrets `delivery_from` /
  `delivery_to`, if set, still win.

### 15 Dec 4 PM (user, live + trial): Dashboard for everyone; one PO number / file once

- **Dashboard for every user except Avo-only ones**: Warehouse gets it first in their menu (Production section) and
  lands on it; it stays read only. The **Create indent** button on it shows only for Sales / Owner / Creator.
- **The same PO number or the same PO file cannot be added twice** (`indents.po_duplicate`, tests
  `tests/test_po_duplicate.py`): checked on Add PO / Add and freeze / Replace against every PO still counted (this
  indent or another; removed POs do not count; a one-PO customer's re-upload and the PO being replaced are skipped).
  The error names the indent, time and who added it. Only 0s typed to close the indent are still allowed: they are
  kept without repeating the number. Seen 15 Dec: IN-353 got BLNPO08236 three times (the first typed PO put the
  Mandarin under a PO-only name, so the indent item still showed 0 earlier) and IN-345 got P6611922 twice.

### 15 Dec evening (user-approved preview): no sign-in flash on a refresh

- Streamlit Cloud does not pass the sign-in cookie, so a refresh used to draw the sign-in form and then reload the
  whole page with the stored sign-in. Now a tiny component (`pages_src/signin/index.html`) hands the sign-in kept in
  the browser (localStorage) to the app **in the same page, no reload** (`common.browser_sign_in`, called by `app.py`
  before the sign-in gate). Until it answers the page is plain white with the **Ninjacart logo** (`signin/logo.png`,
  67 px) over **"Signing in…"**; nothing else is drawn, so the form never shows underneath. No stored sign-in → the
  form at once. After 8 s a "Taking long? Sign in with your PIN" link appears (`?pin=1` skips the check).
  A short plain white moment before this screen is Streamlit's own page start and cannot be changed on Cloud.

### 15 Dec 6:15 PM (user, live + trial): Zomato Hyperpure PO read

- Zomato's PO (Hyperpure, same layout in every city) is now read: item table heads "Product Number / Product Name /
  Qty. Ord. / Price Per Unit / Total" (`po_reader._table_lines`), PO number = the full one under "Purchase Order
  Number" (e.g. **CPCTG27-PO-4892024**, starts with CPCT; before only "PO-4892024"), PO total from "INR 16745".
- `POReadResult.delivery_date` (from "Expected Delivery Date"); the PO window shows a yellow note when it is not the
  indent's delivery date (`indent_actions._date_note`). Test `tests/test_po_zomato.py` with the sample PDF.

### 15 Dec 6:20 PM (user, live + trial): Hyderabad ops sheet and production sheet

- **Hyderabad dispatch sync** like Chennai / Delhi: ops sheet "04aHYD FF Ops - Tracker"
  `1zkGzZh5JDm-nlg0E7l7YSYg4wUSTMyQRVMpzuia4dY4`, tab gid 339596934 (renamed "Auto03-HYD_MTDispatch-Live"; it came
  over named CHN), PTP Hyderabad only, every entry from **15 Dec** (`all_days`; the 19-23 Nov Hyderabad rows were
  tests). Secrets `dispatch_sheet_*_hyderabad`, `dispatch_sync_from_hyderabad`.
- **Hyderabad production tab**: `auto_sheet.NEW_TARGETS["Hyderabad"]` = "Auto" of 04HYD_Production Actual Master
  `1zz1Bsr-Yje4i2MZT2NrlMr2SZIO9rfd7Y9vrN6K1v7M` (its "Manual" tab is never touched; the copied Mumbai row in Auto is
  cleared by the first write). Needs the service account as Editor on both files.
### 15 Dec 6:30 PM (user-approved preview, TRIAL first): Dashboard day buttons; every page sized for 100 % zoom

- **Dashboard filters, one row on a laptop**: day buttons **T-3 / T-2 / T-1 / Today / Tomorrow** (date under each;
  a click sets From = To = that day; `dashboard.DAYS`, `day_of`, `label_of`) replace "Last 7 days"; **From / To**
  stay for a range (then no button is picked); City; Create indent. **Opens on Today** and **PTP Bangalore**
  (`default_city`: Bangalore when the user has it, else the first city; "All cities" still in the list). A page left
  open past midnight moves its picked button with the clock. The phone wraps the row. Tests `tests/test_dashboard_days.py`.
- **Every page is sized for a laptop at 100 % browser zoom** (1366-1440 px; was used at 67 %): `common._CSS` sets
  `html { font-size: 14px }` (Streamlit's sizes are rem, so all pages follow) and a 220 px sidebar. UI check 122/122.

### 15 Dec 8:45 PM (user, live + trial): Add store location = a window that closes

- **＋ Add store location** opens a window (`delivery._new_party_dialog`), no longer a popover that stayed open after
  Use. Only once a customer is picked; the **customer is shown, not typed** (a new customer cannot be typed here
  any more). Type the delivery point name → preview (City, Dispatch facility, Customer, Delivery point; "already a
  delivery point" when it exists) → **Create** closes it, picks the point and shows "Delivery point X created for Y.
  Add the items below and submit the indent." The new point goes to the Customer List on Submit, as before.

### 15 Dec 10 PM (user, live + trial): Hyderabad facilities

- **PTP Hyderabad** facilities **Packhouse** (default), **DP World**, **Bulk Facility**, **SL Veggies** (`config.facilities` default;
  with a store step like Chennai / Delhi, not direct facilities). A `facilities` secret, if set, wins over this default.
### 16 Dec (user-approved plan): sheet register, traffic per sheet, 8 AM tab check

- **Every Google Sheet the app touches is in `core/sheet_registry.py`** (`SHEETS`: short name, default ID, what it
  is; 12 on 16 Dec, incl. the Hyderabad ops + production sheets added 15 Dec). **Adding a sheet = a line there + a
  row in `docs/sheets/sheet-inventory.md`**: `tests/test_sheet_registry.py` (GitHub App checks) fails otherwise.
- **Traffic per sheet**: every Sheets request is counted at gspread's `HTTPClient.request` (`sheets._install_sheet_counter`),
  so the hourly result line ends with `quota_sheets=main:…r/…w;ops_blr:…` (incl. the production masters and Avo,
  which no other counter saw). Measurement only: same request, same answer.
- **8 AM run, once a day**: `tabs: all present (12 sheets)` or `tabs: MISSING <sheet>:"<tab>" | cannot open …`
  (`sheet_registry.daily_tab_check`; tabs in `NEEDS` + each city's dispatch / production tab). ~12 small reads a day.

### 16 Dec evening (user): Traffic_Log every 10 minutes, in its own sheet

- The in-memory counters were wiped by every reboot (7-8 on 16 Dec) and the hourly line covers only 8 AM-2 PM. Now
  `core/traffic_log.py` notes every Sheets request (same gspread hook) and a background thread appends ONE row every
  10 minutes to tab `Traffic_Log` of **"MT Indent - Traffic Log"** `19vcCfjjKEFCRKfPsS8rDWHZVJabVjkLz2Tl3EpTxRC8`
  (owned by the user, service account Editor; secret `traffic_log_sheet_id`; register `traffic`; trial: off unless
  the secret is set). Columns: window, app, app started (a reboot shows), reads, writes, refused (429), peak minute,
  peak reads/min, peak writes/min, per sheet, per tab. ~144 writes a day; never blocks a user; a failed write is
  carried to the next row; 30 days kept. See `docs/sheets-monitoring.md`.
- Google's limit is per **service account** (60 reads + 60 writes a minute), shared by every sheet; the project allows
  300. A second service account (same project) would add 60 more: decide from what Traffic_Log shows.


### 17 Dec (user): Page_Timing, how long each page takes

- `core/page_timing.py`: `app.py` times every full page run (`_pt.begin()` at the top, `_run_timed(nav)` at the
  end); Google requests and retry waits during that run are added up (thread-local, so background jobs never
  count). Every 10 minutes the Traffic_Log writer appends one row per page opened to tab **Page_Timing** of the same
  "MT Indent - Traffic Log" sheet (one append): opens, avg / slowest seconds, waiting for Google, app work, Google
  requests per open, cut short. Survives reboots like Traffic_Log (at most 10 minutes lost). Measurement only.
  See `docs/sheets-monitoring.md`.
- **17 Dec (user): Users, By role, Active users**, added at the END of each tab (Page_Timing M "Users", N "By role
  (opens · avg s)"; Traffic_Log W "Active users"); counts only, never a name or e-mail. The writer adds missing
  headings to an existing tab once (`traffic_log.ensure_head`; only when row 1 is the start of `HEAD`); older rows
  stay blank there. New log columns always go at the end of `HEAD`.

### 16 Dec (user-approved preview, live + trial): Delete indent on the card; Chennai one indent per facility

- **Delete indent** button on every All indents card, next to Open (it was only inside Open): for everyone who may
  delete (`user.can_delete_indent`: Owners, Creators, Sales) while `indents.owner_can_delete` holds (until 2 days
  after the delivery date, also after a PO). Same confirm dialog (`indent_actions.ask("delete")`).
- **Chennai: one indent per city + customer + store + date + facility** (`config.facility_split` default is now
  Bangalore, Chennai), so the same customer can have a PTP_Kern and a PTP_Packhouse indent on one day.

### 16 Dec night (user): faster "App checks" UI check

- `.github/workflows/ui-check.yml`: the UI check uses the runner's own Chrome (`CHROME_PATH`; Chromium is downloaded
  only when the runner has none), runs **laptop and phone as two jobs side by side** (matrix `size`, env
  `UI_SIZES`; screenshots `ui-screenshots-laptop` / `-phone`), and the whole workflow is **skipped when only
  `*.md` / `docs/` change** (`paths-ignore`). `ui_tests/ui_check.py` `settle()` waits for Streamlit's own
  "run finished" mark (`data-test-script-state = notRunning`) instead of fixed 0.8-2 s sleeps. Was about 3 min.

### 17 Dec (user-approved): fewer Google requests at busy times (traffic log 17 Dec 10:40-11:00, 123 req/min)

- **Cached reads follow writes, per tab** (`core/sheets.py` `tab_version` / `bump`: every backend raw write,
  incl. direct `_append_raw` callers, raises that tab's version; `indents._cached_tab` / `_cached_lines` are keyed
  by it). A save shows to every user at once and **no longer throws away every cached tab for everyone**:
  `indents.clear_cache()` is now a no-op kept for the ~30 callers; the Refresh button uses `indents.refresh_all()`.
  Edits typed straight into the Google Sheet still show within 60 s, as before.
- **Production tabs: background, at most once a minute, only the cities saved** (`core/later.py` `Job`,
  `processed2.publish_soon(backend, cities)`): Production_Tracking_2 (was rewritten while the user waited, on
  every save) + Bangalore's "Auto Production Summary" (only when Bangalore saved) + each city's "Auto" / "Auto New"
  (`auto_sheet.publish(..., cities)`, `_wanted`). The manual "Update sheet tab" button still writes at once.
  `prod_actual.update_entries` / `delete_entries` called a module that does not exist (`tracking_sheet`), so
  corrected / deleted lines reached the production tabs only with the next save: now `processed2.publish_soon`.
- **PO uploads**: alerts write their Mail_Log lines in one append (`recipients.log_many`; was one write per person
  per alert); the e-mail list (`recipients.read_all`) and the alert devices (`webpush.subscriptions`, also read by
  every page's alert check) come from the cached copy.
- `core/handles.py` prints `[handles] kept handle failed …` with the error when a kept sheet handle fails (17 Dec:
  the Chennai / Hyderabad production sheets were looked up afresh on every write; cause not known yet).
- Tests `tests/test_traffic_fixes.py`.

### 17 Dec evening (user): second service account for the feeds, pilot Delhi

- `core/accounts.py`: the sheets named in secret **`account_2_sheets`** (short names from `core/sheet_registry.py`;
  only `ops_*` and `prod_*`, anything else is ignored) go through a **second service account**, secret
  **`gcp_service_account_json_2`** (same form as the first key). Fixed routing: a listed sheet always uses account
  2, a failed request is retried on the same account, never re-sent through account 1. Only fallback: no usable
  second key -> account 1 (server log `[accounts] ...` once). Used by `dispatch_sync.sync`, `auto_sheet.publish` /
  `publish_new` and the 8 AM `daily_tab_check`. Traffic counted as `<name>@2`; hourly line ends `account2=...`.
- Pilot (user 17 Dec): **05aDEL FF Ops - Tracker** (`ops_del`, no ops data typed yet), shared with the new account
  as Editor. Then the other 4 trackers; the 4 production masters also need the new e-mail on their protected
  Auto / Auto New tabs. Tests `tests/test_accounts.py`.

### 18 Dec (user): sign-in timing in Page_Timing

- The sign-in path (signed out: browser hand-over, saved sign-in check, form, PIN) stopped before `_run_timed`, so
  it was never measured. `app.py` now ends each sign-in run as a `Sign-in · <step>` row
  (`page_timing.signin_step`) and records one total per person until their first page
  (`signin_arrived` / `signin_pin_ok` / `signin_first_page`); "(just after restart)" = within 3 min of the process
  start. Measurement only. Tests `tests/test_signin_timing.py`.


### 18 Dec evening (user): sign-in no longer waits on Google

- **Masters = stale-while-revalidate** (`core/masters.py` `_bundle`, `_STORE`): kept in memory; past
  `master_refresh_minutes` the old copy is served at once and ONE background thread reads them again
  (`_start_bg`; a failed read keeps the old copy and is retried after 30 s). Read while the user waits only on the
  first load of a process, after `masters.clear_cache()` (an app change to masters: next read is fresh, as before)
  or when the copy is older than `STALE_LIMIT` (6) x the refresh time. `app._masters_warm_once` reads them in the
  background when the process starts. Access changes (revoke / new user typed in the sheet) still show within one
  refresh time + one click.
- **The saved draft is fetched when the indent form is first used** (`state.restore_later`, `_restore_pending` in
  `state.get()`), not during sign-in; `start_new` / `open_for_edit` / `clear_after_submit` drop a pending restore.
- Tests `tests/test_fast_signin.py`.

### 20 Dec (user, live + trial): dispatch sheet rows get the team's formulas

- `dispatch_sync.write` → `_carry_formulas`: rows the app adds to an ops tab also get the team's formulas (Total
  Returns, FF Qty) from the rows above, row moved (`shift_formula`, `carried`); typed values never copied. The trial
  still does not sync the dispatch sheets (`trial_copy`), so this only keeps the code in step with live.

### 22 Dec (user-approved preview, live + trial): calendar inside the "All dates" pill

- **Upload PO** and **All indents**: the last Delivery date pill, **All dates**, opens a calendar under it (month / year
  pickers, any day, **Show all dates**). The day picked is written on that pill ("Sat 19 Dec", blue) and filters the page;
  a day that has its own pill lights that pill. Esc / a click outside closes it. `common.day_pills` (both pages),
  `pages_src/datepill.py` (an `st.components.v2` component, not isolated so the app's pill CSS applies).
  Tests `tests/test_datepill.py`.
- **22 Dec 1 PM (user-approved previews): the same calendar on Production sheet, Batching sheet and Hourly tracker.**
  Production / Batching: "All dates" is the last segment of the dark date bar (`day_pills(bar=True)`) and replaces the
  "Older date" dropdown; the day picked shows its indent count. Tracker: a **Pick a date** pill (`every=False`: one day at
  a time, no all-dates view; a past day shows 8 AM-7 PM). On these three a green dot marks days with indents (`marks`).
  Clicking the lit day keeps it (`keep=True`).

### 22 Dec (user): Memory_Detail, what holds the app's memory

- Memory climbed ~60 MB a day from 18 to 22 Dec (limit 2.7 GB). `core/memory_probe.py` measures what holds it; the
  Traffic_Log writer appends one row every 10 minutes to tab **Memory_Detail** of "MT Indent - Traffic Log" (sessions,
  session data, caches, masters, threads, malloc). Measurement only, no Google read, never a name. Streamlit's own
  stats are counts, not bytes, for sessions and cache_resource: do not show them as MB. See
  `docs/sheets-monitoring.md`. Tests `tests/test_memory_probe.py`.

### 23 Dec (user-approved preview, TRIAL only): Lot summary on the Production estimate, Chennai

- **Production sheet -> Production estimate**: below everything else, **Lot summary · <city>** for the cities of
  secret `lot_summary_cities` (default ["Chennai"]; to be extended later). One row per fruit + variety + customer lot
  (1PC / 2PC / 1Kg / 200-250gm / Punnet) + spec typed on the line (`preprod.typed_counts`; Kiwi / Blueberry in mm,
  others C; none = red "not typed"), packs per customer, Total packs, Need (pcs / kg / packs); bold total row per
  fruit. Indent qty, all facilities of the filter. Screen only (not in the PDF / Excel yet).
  `core/lot_summary.py`, `production._lot_summary`, tests `tests/test_lot_summary.py`.

### 23 Dec (user, live + trial): hourly e-mail stopped for now

- **The hourly Batching e-mail is off** until the user asks for it again: `hourly.mail_on()`, secret `hourly_mail_on`
  (default **false**; set `true`, or change the default, to start it). The recipients list is kept; Access -> E-mails shows
  "switched off". **The hourly run itself still runs** (dispatch sheet sync, 8 AM tab check, traffic line): do not
  switch off cron-job.org or the GitHub workflow. PO e-mails and "Send sample" are unchanged.

### 23 Dec 1:30 PM (user, live + trial): PO e-mail stopped for now too

- **No e-mail on a PO upload** until the user asks for it again: `mailer.po_mail_on()`, secret `po_mail_on` (default
  **false**). Nothing is sent or logged; the PO window / Upload PO texts about the e-mail and "Re-send the PO e-mail" are
  hidden; Access -> E-mails -> PO e-mails says "switched off" (list kept, sample and test still work). **PO alerts on
  devices still go out.** The PO file itself is only kept when `po_drive_folder_id` is set (else file name + numbers).

### 23 Dec (user, TRIAL only, Creators only): Pricing area

- Menu section **Pricing** (`pages_src/pricing.py`, numbers `core/pricing.py`, tests `tests/test_pricing.py`): **Price
  tracker** (`/pricing`: price per item by delivery day, change vs the PO day before, Rs per piece / kg by customer),
  **Demand** (`/pricing-demand`: indent and PO qty per day, chart of qty and price), **PO prices** (`/pricing-pos`: add many PO
  PDFs at once, POs still without prices, type prices of a PO that had no file). Customers: secret `pricing_customers`,
  default Zepto, Swiggy, Zomato, Flipkart.
- **Only Creators** (`pricing.can_see`): Owners, Sales and Warehouse get no menu entry, no page, and its addresses are not
  registered for them (deliberately NOT in `GATE_PATHS`, only in the signed-out gate). Do not open it to Owners unasked.
- **Switch**: `pricing.on()` = the trial copy, or secret `pricing_on = true`. Cherry-picked to live it stays off (no page
  and no price saved) until that secret is set.
- Tab **PO_Prices** (append-only, made on the first save; newest save of a PO wins, a removed PO does not count). Written
  by the Upload PO window for every user (`pricing.after_po`, background, never blocks the PO), by files added on PO prices, or typed.
  Before 23 Dec no price was kept and PO files are not stored (no Drive folder), so past prices come only from adding the PDFs.
- **Hourly live copy**: PO_Prices exists only in the trial sheet, so the copy leaves it alone. **Before Pricing goes live, copy
  the trial's PO_Prices rows into the live sheet first**: once live has that tab, the copy overwrites the trial's.
- The menu hides Pricing in the app only: anyone who can open the trial Google Sheet can still read the PO_Prices tab.
- Next (not built): purchase price / landed cost, market price, floor-target-ceiling per product.
### 23 Dec 3:45 PM (user-approved preview, live + trial): one process for new SKUs and the spec in every indent Excel

- `core/new_skus.py`, used by the Zepto multi-store file (`pages_src/zepto_multi.py`: Chennai / Mumbai / Delhi) and the
  Bangalore Zepto template (`zepto_blr.py`). Each file item, column **Match**: **✓ Same name** (saved link or our-style
  name in the city's list; "1U" / "2U" = pieces) / **🟡 Check** (only a close name; its own name is in the dropdown =
  new SKU) / **🆕 New SKU · fruit** (our-style name, another city's spelling when that customer has it; added to All Cux
  City + New on Submit, after every store passed the checks) / **🔴 New fruit** (pick our SKU; never added by itself).
- **Spec** = the file's spec / remarks column (`remark_columns`, `remark_of`; both = "125C / shiny"), editable; for a new
  SKU also written to New -> Spec-Size (cell still yellow). No such column = typed as before. Attach the order takes the
  column as the line's remark too (a remark already on the line is kept).
- **Variety**: every Apple line needs one before Submit. The master keeps a new SKU's variety only when its NAME says it
  (Attach the order too), so a name like "Snacky Apple" is asked every time.
- A SKU of ours picked by hand for a file name is saved to PO_Item_Map. Tests `tests/test_new_skus.py`.

### 23 Dec 4 PM (user): a name we do not have is never guessed

- In the Zepto files (Chennai / Mumbai / Delhi, Bangalore template) an item with only a **close** name is no longer put on
  it: **Our SKU name stays blank** (yellow, "Choose: new or ours") and Submit waits until someone picks **＋ New · <its name>**
  (first in the dropdown; added as a new SKU on Submit) or the SKU of ours it is (saved to PO_Item_Map). The closest name
  is only a hint in the yellow box (`new_skus.Item.close / shown`, `NEW`, `picked`). Nothing close = 🆕 as before.

### 24 Dec (user-approved preview, live + trial): who created / edited / uploaded the PO / edited the PO

- **Indent_Lines got 8 columns at the end**: created_by, created_at, edited_by, edited_at, po_by, po_at,
  po_edited_by, po_edited_at (names, not e-mails: Access name, else made from the e-mail; time "YYYY-MM-DD HH:MM"
  IST). Same rows as the indent, no separate tab (user). `core/who.py`, tests `tests/test_who.py`.
- **Only a real change is an edit** (user): "Edited by" / "Date moved by" versions (items added / removed, qty,
  price, remarks, details). A PO upload, End of POs, lock or delete is not. **PO edited** = a PO removed or
  corrected (Change_Log po_removed / po_corrected), or replaced.
- Every new version carries the values (`indents.build_rows(who_values=)`); a PO step that writes no version puts
  them on the latest version's rows in place (`who.touch_soon`, background). Older versions keep what was true then.
- Shown on: All indents cards + Open (names instead of e-mails in versions / PO tables), Upload PO cards and PO
  list, the PO window, Home, Hourly tracker header ("entered 9:40 AM by X · edited … (last by Y) · PO … by Z"),
  Production estimate chip ("Updated … by X"), Bulk download Excel (8 columns). Not yet: Batching sheet, hourly
  mail, ops dispatch sheets.
- **Past data**: `who.backfill(backend, since=)` fills them from the sheet's own history (one block write).
  `?who=fill` (last 7 delivery days, live and trial; only the 8 columns are written) and, on the trial, after every
  trial copy (the copy clears the tab). Live filled on 24 Dec for delivery dates from 17 Dec.

### 24 Dec (user-approved preview, live + trial): Lot summary in every city, ≈ Boxes / Trays, in the PDF / Excel

- **Every city** (`lot_summary.cities`, secret `lot_summary_cities`, default ["*"]; a word list narrows it).
- New last column **≈ Boxes / Trays** ("≈ 4 Box", "≈ 22 Tray"; no spec in the cell, user): the row's total worked
  out like the Dashboard (`dashboard.line_boxes` on the row total, SKU options from `production._sku_opts`): pcs ÷
  typed count (average of several), else mapped counts; kg ÷ box kg; gram packs by weight; Blueberry ÷ 12; Kiwi 100
  pcs; box / tray SKU = qty; rounded up. Tray for `tray_parents` (Avocado, Blueberry). Nothing to work from = red
  "no spec", left out of the fruit's total ("≈ 131 Box + 1 no spec").
- **In the Production estimate PDF** (after the customer pages) **and Excel** (sheet "Lots <city>").
- **Weight ranges are never counts** (`preprod.typed_counts`, `_WEIGHT_SPAN`): "280-330 g", "280 - 330 GRMS" were read
  as 280C on the lot summary / estimates; "grms" / "kgs" are weight words too.
- **Gram packs that are really pieces** (24 Dec, user): Mandarin **200-250gm** (Zomato BH-Mini Orange) = **3 pcs a pack**
  (secret `pack_pieces` {fruit: {pack: pcs}}, default {Mandarin: {"200-250gm": 3}}): the Customer lot still reads
  "200-250gm", Need and ≈ Boxes are worked out in pieces (520 packs = 1,560 pcs). Lot summary only.

### 24 Dec (user-approved preview, live + trial): the spec box is read by the unit

- `core/spec_read.py`: in "Cux expected quality / variety / spec", 100c / counts = count, 16mm = size, g / gm / gms / grms / kg
  = weight, pcs / box / tray / brix = neither, other words = note. A range takes the unit written after it ("200 to 250gms").
  **A number with no unit is a count only when that fruit has it in the New Mapping Parent tab** ("21" for Avocado = "not
  clear, not used"); a count typed with "c" is used even when it is not mapped, with a note. **Nothing is guessed, suggested,
  changed or blocked** (user). A fruit with no mapping: every plain number is a count, as before.
- `preprod.typed_counts(..., parent=)` uses it: Production estimate, Dashboard boxes, Lot summary. Bangalore's leading "spec /
  remark" rule is unchanged. The counts per fruit come from the mapping copy already in memory (no Google read).
- `items.read_back`: one small line under the box with what was understood (Create indent, item edit window, All indents Edit /
  Add item); Zepto files list only the specs that are not clear or not mapped (`zepto_multi.spec_notes`).
- Mapping 24 Dec: Parent tab, Apple Gala Poland 18 kg got **88c**. Orange 105 and Mandarin 72 are real counts, but the user
  said not to map them for now. Tests `tests/test_spec_read.py`.
### 24 Dec 4:15 PM (user-approved preview, live + trial): Lot summary first, Facility + Country columns

- **Production estimate**: the old **Summary** (Box · Need · SKUs · Counts, `preprod.consolidated`) is **gone** from the
  screen, PDF and Excel; the **Lot summary comes first** (Excel sheet "Lot summary" / "Lots <city>"), then the
  customer tables as before.
- Lot summary columns: **No., Facility** (`config.facility_of`; with "All facilities" each row says where it is
  needed, rows of a fruit sorted by facility, fruit total last; no column in a city without facilities), Parent SKU,
  Variety, Customer lot, Spec, **Country** (`lot_summary.country_of`: a country named in the remark or SKU name wins,
  `COUNTRY_WORDS` e.g. POLAND, Trky → Turkey, Tnz → Tanzania; else the mapped countries of its SKUs), customers…
  **Country is fixed width** (120 px, cut with "…", hover shows all; PDF cut at 22 characters). Same header colours
  as the other tables; Customer lot stays blue.

### 24 Dec 5:30 PM (user, live + trial): Production sheet = Production estimate only

- The **Pre-production actual** tab of the Production sheet is gone; the page shows only the Production estimate
  (no tabs). Its code stays (`preprod_city.render_estimate_actual`).

### 24 Dec 6 PM (user, live + trial): the spec box is a must in every city, Bangalore too

- "Cux expected quality / variety / spec" is required on every item of a new indent in **every city** (`preprod.REMARK_FREE`
  is empty; secret `remark_not_required_cities` can still free a city). This ends the 9 Dec exception for Bangalore.
- All indents -> **Add item** needs it too (it was optional there in every city); **Edit** cannot empty a typed one. An older
  saved line without a spec can still be edited (qty, price) without typing it.

### 24 Dec 6:45 PM (user, TRIAL only): red highlight for a wrong spec; Add a spec by country

- **Highlight, never blocks** (`spec_read.to_check`, `items.spec_check_box`): on Create indent the spec box turns red and a red box
  above Submit lists the item, with our specs for that fruit, when only grams are typed, no count is typed, or the count is
  not in the New Mapping Parent tab. Not for fruits without counts there, nor Grapes (secret `spec_check_skip`).
- **＋ Add 72C to our specs** (Owners / Creators) opens **Add a spec** (`items._add_spec`): Parent SKU + Spec fixed; Country,
  Variety, Box weight all required; "Another country / variety" for more rows; shows Spec now / after. The count goes into the
  Parent-tab row with the same fruit + variety + origin + box weight, else a new row at the end (`mapping_sheet.add_spec`);
  who / when in tab **Spec_Added**. It also feeds the Pre-Production Actual size list.
- **The trial never writes to the team's mapping sheet**: its added specs stay in the trial sheet's Spec_Added tab and are put
  on top of the Parent tab when read (`mapping_sheet.raw_parent`). On live the app's service account needs **Editor** on the
  mapping sheet (Viewer until then) before this is brought over.

### 25 Dec (user, TRIAL only): Pre-Production Actual + Production Detail Process as a NEW trial (old pages untouched)

- The v3 test page of 21 Dec built as two NEW pages in a menu section **"Pre-production · new trial"**:
  **Pre-Production Actual (new)** (`/preprod-new`) and **Production Detail Process (new)** (`/production-detail-new`);
  `core/prod_v3.py`, `pages_src/prod_v3.py`, tests `tests/test_prod_v3.py`. **User: "a new trial, don't change the old"**:
  the pages in use (`prod_actual`, `processed2`), their tabs, the production / Auto tabs and Production Summary are
  not changed and never see these entries. Own tabs **PreProd_V3** (lines; last row per entry_id, `deleted = yes`
  takes a line out) and **Process_V3** (one snapshot per save, newest per entry_id wins; `detail` = JSON).
  Trial-only tabs: the hourly live copy leaves them alone. Switch: secret `prod_v3_on` (default = `trial_copy`), so
  cherry-picked to live the pages stay hidden.
- **Entry**: Date · City (dark, top), then **Dispatch Facility** pills above "1 · Type" (like Create indent; required when the city has facilities; 25 Dec 6 PM, user). **Type** = Returns /
  MT Ready Leftover / Unused Vendor Lot ("· ✓ n" = lines added), then Fruit. Returns / Leftover ask only the
  **customer pack** (the city's SKU lots for that fruit, boxes left out) and how many: packs, or for a kg pack
  **Customer Packs** / **Vendor Lots** (lots × lot kg); executive + table. Vendor lot: boxes, origin, variety, spec,
  brand, box kg, pcs/box (as the old page). Saved table: **Returned full boxes ✎** on vendor lots (net = taken −
  returned; kg and the sum check use the net) and **Delete** tick, then Save changes. Returned boxes only come off
  the production count (not back into inventory: open question 1); returns are typed in packs, shown in pieces
  (open question 2).
- **Process** (one card per line, open first, ordered by what is saved): Returns = **Back to MT · same pack** (auto =
  what is left, or "Type it myself"), **Converted to another pack** (any rows; a Box asks pcs / kg per box), GT, Dump;
  MT Leftover = same pack, GT, Dump; Vendor lot = MT by customer pack (kg), **Back to vendor lot** (boxes + loose kg,
  "sheet column W"), GT kg/pcs, Dump kg/pcs. Sum check in the line's unit (pcs / kg / punnets / packs; vendor = kg):
  never over 102 %, Submit needs 95 % and a comment below 100 %; a vendor lot whose boxes all went back can be
  submitted with nothing typed.
- Not done yet: these lines are not written to the production "Auto" tabs or Production Summary; no "None today" mark.
- **25 Dec 6 PM (user): names**: the two new trial pages are **Inventory Taken (Pre Prod)** and **Production Detail**
  (addresses unchanged: `/preprod-new`, `/production-detail-new`); the pages in use and Production Summary keep their names.

### 25 Dec 6 PM (user, TRIAL only): Cux City on Create indent in every city

- **Cux City pills in every city** (`delivery._customer_city_box(hdr, m)`): a city in secret `customer_cities` keeps its
  list (Mumbai: Mumbai, Ahmedabad, Pune); every other city shows its own city first (the default) and then the other
  cities. Another city makes the indent inter-city as in Mumbai (Batching sheet "<store> → <city>", Take from).

### 25 Dec night (user, TRIAL): the new pre-production pages replace the old two; their data reaches the summary

- Trial menu **Pre-production** = Inventory Taken (Pre Prod) (`/preprod-new`), Production Detail
  (`/production-detail-new`), Production Summary. Pre-Production Actual / Production Detail Process are out of the menu
  (code + tabs Production_Actual / Processed_Table untouched; old addresses go to the landing page). Switch `prod_v3_on`.
- **Vendor lots of the new pages feed everything the old ones fed** (`prod_v3.as_old`: PreProd_V3 vendor lines -> rows
  shaped like Production_Actual, net boxes as B, Dispatch Facility as `taken_from`; newest Process_V3 save -> a
  Processed_Table-like snapshot): Production Summary (page), Production_Tracking_2, Bangalore "Auto Production Summary",
  every city's "Auto" / "Auto New" (`auto_sheet.publish` / `publish_new`). The trial never writes the teams' production
  sheets (`trial_copy`), so the Auto tabs fill only on live. A save on the new pages calls `processed2.publish_soon`.
- **Returns + MT Ready Leftover** do not go to "Auto": they go to a new tab **"Auto Returns"** in the same city
  production file (`prod_v3.RETURNS_HEAD`, `returns_rows`, `auto_sheet.publish_returns`; made on first write, only when
  the city has such lines).
- Inventory Taken: Type order Unused Vendor Lot / MT Ready Leftover / Returns (green highlight); customer packs per
  fruit from the production sheets (`prod_v3.CUSTOMER_LOTS`, secret `customer_lots`); Blueberry 1 Punnet / 1 Tray
  (12 punnets); 1Box / 1Tray as a customer pack (kg per box; Avocado tray in pcs); no Count by switch; Garlic hidden
  (`preprod_hidden_fruits`). Production Detail: same look as Production Detail Process; nothing filled by itself.
- Same day, trial: Upload PO only on the Upload PO page; Batching sheet one block per delivery point (Production-sheet
  look, Facility column, no Take-from editor); mapping warnings Creators only; Cux City = own city (+ Vijayawada for
  Hyderabad); PTP Pune (Waykar; Swiggy, Zomato, Zepto, Reliance); Coimbatore Sulur; SL Veggies (only its customer;
  SL Veggies / Ratnadeep points). **All of today's trial changes go to live only on the user's go-ahead.**

### 26 Dec (user-approved preview, live + trial): "Auto Returns" in the Mumbai look; the pattern for every new tab

- **Pattern (user: "any new sheet given to you, this is the pattern needed")**: every NEW tab the app writes for the teams is
  a list of `Col` given to `core/auto_style.py` `apply()`: Mumbai "Auto" font / head colours / borders / d-m-yy dates,
  coloured dropdown chips, efficiency colours, the whole tab **locked** (editors = the app's account + `owner_email`
  only), and the last four columns **Entered at / Entered by / Last updated at / Last updated by** (names, not e-mails).
- **Auto Returns** (`prod_v3.returns_cols`, `returns_rows`; 23 columns A-W; every city's production file) uses it. The look
  and lock are put on by the app when the tab's heads are not today's, so new cities need no setting up. Values are
  written RAW (dates / times as numbers). A line **deleted** in the app stays, Status "Deleted", struck through, with who
  and when. PreProd_V3 got **changed_at, changed_by** (last columns). The trial never writes these files.
- Google always lets the file's owner edit a locked tab. Dropdowns are not strict (an unlisted name = small warning mark).
- **Inventory Taken (Pre Prod)**: labels on one line, every box / button 40 px high, "boxs" -> "boxes", phone spacing.
  Old CSS and new CSS must be joined with a line break, else the second `<style>` is read as text.
- **26 Dec 8:50 AM (user): Production Detail showed style code as text on live** (the same join mistake there). Every
  `<style>` now starts its own line (`"\n".join(...)`); `ui_check.py` fails when style code shows on a page. The "new
  trial" titles and yellow notes are gone from Inventory Taken and Production Detail (they are the pages in use).

### 26 Dec (user, trial first): Pune ops sheet

- **Pune dispatch sync** like Chennai / Delhi / Hyderabad: ops sheet "06aPUN FF Ops - Tracker"
  `1V1CzECUTN10QIvjZPd0nMf5skUD0SLIhS9kzv2CPk5A`, tab gid 339596934 (renamed "Auto03-PUN_MTDispatch-Live"; it came
  over as a copy of Bangalore's with Bangalore rows, cleared 26 Dec), PTP Pune only, every entry from **26 Dec**
  (`all_days`). Secrets `dispatch_sheet_*_pune`, `dispatch_sync_from_pune`. Register name `ops_pun`.
- The tab's own columns (Total Returns P, FF Qty T, the three % columns X-Z) hold **one plain formula per row** on every
  row (blank until the row has a date), NOT array formulas: the sync copies the formulas of the row above onto new
  rows (`_carry_formulas`, 20 Dec), which would break an ARRAYFORMULA. Needs the service account as Editor.
- The file's other tabs (Returns Utilization Tracker, summaries, rosters ...) still hold Bangalore's copy; not touched.

### 26 Dec 9:30 AM (user, live + trial): the earlier pages' entries show on the new pre-production pages

- The new pages went live on 25 Dec night; the day's 31 Bangalore lots had been saved on the old pages
  (Production_Actual / Processed_Table), which the new pages do not read, so 25 Dec looked empty there.
- **Inventory Taken (Pre Prod)**: under the day's own list, "<date> - Earlier entries · n" = the lots saved on the old
  Pre-Production Actual for that day + city (`prod_v3` page `earlier_taken` -> `pa.view`). **Production Detail**:
  the same heading with one row per item on a table and what the old Production Detail Process holds (Cux lot, MT,
  left over, GT, dump, used kg, efficiency, sum check, status, comment; `earlier_process` -> `p2.track_rows`).
  Both are **read only** (nothing is written, no conversion into the new tabs); nothing shows on days without old lots.

### 26 Dec 10 AM (user, live + trial): Pune facility "Pune Virtual"

- **PTP Pune** facilities: **Waykar** (default) and **Pune Virtual** (`config.facilities` default; with a store step,
  not a direct facility). A `facilities` secret, if set, wins over this default.

### 26 Dec (user, live + trial): a new indent cannot be backdated

- **Delivery date of a new indent = today (until its 11 PM cutoff) .. D+2; yesterday is no longer offered or accepted**
  (`indents.delivery_bounds`: secret `delivery_days_back` default **0**, was 1 since 6 Dec). Editing an indent
  already saved for a past day keeps its date (`keep`); the owner's **Change date** is unchanged.

### 26 Dec 1 PM (user, live + trial): who / when on every city's production tab

- "Auto New" (Bangalore) and "Auto" (Mumbai, Chennai, Hyderabad) got **Entered at / Entered by / Last updated at / Last
  updated by** in **AR-AU**, after the team's 43 columns (nothing moved; `auto_sheet.who_cells`, `_who_tab`,
  `auto_style.add_who`). Entered = the lot's first entry; updated = the newest of a Production Detail save, a correction
  on Inventory Taken, and boxes added later to the same lot; blank when never updated. The app adds the columns itself.
  "Manual" tabs and the hidden "Auto Production Summary" are not touched. A deleted vendor lot still leaves these tabs.

### 26 Dec 1:30 PM (user, live + trial): from 8 PM a new indent opens on tomorrow's date

- **Create indent's Delivery date starts on tomorrow from 8 PM** (`indents.default_day`, secret `next_day_from_hour`,
  default 20; user may move it to 19). **Today can still be picked until 11 PM** (cutoff unchanged); then an amber line
  says the indent is for today. A day nobody clicked (a saved draft's too) moves on with the clock until a store is
  picked; a clicked day, or an indent already being filled, keeps its day (`delivery.DAY_PICKED`). Tests `tests/test_next_day.py`.
- **Chennai and Hyderabad "Auto" are NOT written yet** (found 26 Dec): those files were copied from Mumbai's and the copied
  lock on "Auto" does not include the app's account (nor the user), so the tab still holds a copied Mumbai row of 9 Dec.
  The file's owner has to add both as editors of that protected sheet; then the app fills it by itself.

### 26 Dec 3:30 PM (user, live + trial): two customer packs added to the pre-production pages

- `prod_v3.CUSTOMER_LOTS`: **Avocado 2PC** and **Mandarin 1PC** (Inventory Taken + Production Detail, every city).
  Also ordered in December but not in the list (user asked, not added yet): Mandarin 1Kg / 200gm / 5PC, Orange 3PC / 1Kg,
  Grapes 1Kg, Pear 1PC, Longan 100gm.

### 26 Dec 3:40 PM (user): the Pune ops sheet is synced on LIVE

- The Pune dispatch sync (`ops_pun`, "06aPUN FF Ops - Tracker" `1V1CzECUTN10QIvjZPd0nMf5skUD0SLIhS9kzv2CPk5A`, tab
  "Auto03-PUN_MTDispatch-Live", gid 339596934, PTP Pune, every entry from 26 Dec) had been pushed to the trial only
  (which never writes the teams' sheets), so nothing arrived; now it is on live. The tab's own columns hold one plain
  formula per row. Pune's production sheet: the user will send the link; Coimbatore and Ahmedabad come later.

### 26 Dec 4:15 PM (user, live + trial): customer VH WAYKAR (Pune)

- **VH WAYKAR** (spelled so by the user) is a customer of PTP Pune (`config.city_customers`), placed at facility Waykar; its
  delivery points are added by the team with ＋ Add store location.
- **Its indent file is read** (user 26 Dec; "1. NINJA INDENT.xlsx", tab INDENT: LOCATION | COMPANY NAME | PRODUCT NAME |
  SPECIFICATIONS / ORIGIN | (SPEC) | UOM | INDENT QTY): upload on Create indent makes **one indent per COMPANY NAME, the
  company = the delivery point** (Swiggy, Blinkit, Zepto, Amazon ...; a new one is added to the Customer List on Submit).
  `zepto_multi.read_company`, `config.company_file_customer` (secret `company_file_customers`), tests
  `tests/test_vh_waykar.py`. The spec comes from the specification / spec column, fruit and Apple variety from the name, else
  that text; only lines with a qty and of this city; price 1 (the file's RATE is not used). C1 is `=TODAY()`, so the
  delivery date is the one picked on the page.

### 26 Dec 5 PM (user-approved preview, live + trial): uploaded indent files look like Create indent, every city

- `pages_src/file_rows.py` draws the items of VH WAYKAR's file, the Zepto files (Mumbai / Chennai / Delhi) and the Bangalore
  Zepto template in the look of manual entry: yellow Customer SKU name, Variety, Qty (one box per store), Price and spec
  (Bangalore: Spec + Remark) boxes, the "what was understood" line under the spec, Delete per row. One table per company in a
  company file. It replaces the grid (`st.data_editor`). Rules unchanged: a name we do not have stays blank until picked;
  each row offers only its own ＋ New name + our SKUs; every store is checked before any is saved. Qty can now be changed; an
  item deleted or at 0 is left out, a store with none left gets no indent. Phone: one card per item with labels. Attach the
  order (all other customers) already filled the manual item list. Tests `tests/test_file_rows.py`.

### 26 Dec 5:20 PM (user, live + trial): Coimbatore facility, Cux Cities, customers

- **PTP Coimbatore** facilities: **Sulur** (default) and **CBE Bulk**. Cux City: PTP Coimbatore (default), **PTP Kochi**,
  **PTP Trichy** (`config.customer_cities`; PTP Trichy stays hidden as a dispatch city). A secret, if set, wins.
- Customers **Reliance** and **Swiggy** added to the Customer List tab with placeholder delivery points "Reliance -
  Coimbatore" / "Swiggy - Coimbatore"; no SKU names yet. Flipkart: 2Pc apples (RD, Gala) and 250gm mandarin added.

### 26 Dec 5:15 PM (user, live + trial): Chennai starts on Packhouse

- Create indent in **PTP Chennai** opens with **PTP_Packhouse** picked (`config.default_facility`, secret
  `default_facility` {city word: name}; other cities = their first facility). The pill order (Kern, Packhouse) and
  what an old row with a blank facility counts as (`facility_of` = Kern) are unchanged.

### 26 Dec 6 PM (user): production tabs colourful in every city; "Auto Returns" look repaired

- **A name the app writes that is not in a column's dropdown yet gets a coloured chip of its own** (user: "now it's
  looking plain"): Bangalore "Auto New" had ~130 rows with a brand outside the hand-made list (Good farmer, Fruitceo ...),
  shown plain with a warning mark. After every write `auto_style.grow_chips` adds the missing names to the dropdowns of
  Production Facility, Parent SKU, Origin, Variety, Brand, Classification and Cux Lot Unit (`auto_sheet.CHIP_COLS`) on
  "Auto New" / "Auto" of every city, and to the chip columns of "Auto Returns". Colours already there are kept as
  they are; a new name's colour comes from its name (`chip_of`, `PALETTE` = the Mumbai colours), so it is the same in
  every city. The lists are read once per restart; a request goes out only when a name is new.
- **"Auto Returns" was half styled in Chennai** (no chips: a 429 in the middle) and lines not processed yet lost the
  percent / time format of their cells (a blank written RAW as ""; later 0.5 / 46382.7 showed). Now: the look is
  stamped (note of A1, `auto_style.STAMP`) only when all of it went through and is put on again otherwise; its
  requests wait on a 429; blanks are left out (None) and the number formats are put back with every write.
- **Chennai and Hyderabad "Auto" still cannot be written**: the lock copied from Mumbai's file has neither the app's
  account nor the user's (server log: "protected cell or object"). Only the file's owner can add them (Data -> Protect
  sheets and ranges -> Auto). Until then the tab keeps the copied Mumbai row (9 Dec, R Cold NG PH, Jitendra).

### 26 Dec 6 PM (user, live + trial): Coimbatore ops sheet; every new city follows Mumbai

- **Rule (user): every new city replicates Mumbai** (sheets, layout, formulas).
- **Coimbatore dispatch sync** like the other cities: ops sheet "07aCBE FF Ops - Tracker"
  `1fSiBEFa-TsdovX4lMik4yM3WChwxe1jyfOu1HoNl2HA`, tab gid 339596934 (renamed "Auto03-CBE_MTDispatch-Live"; it came over
  as a copy of Chennai's, cleared 26 Dec), PTP Coimbatore only, every entry from **26 Dec** (`all_days`). Secrets
  `dispatch_sheet_*_coimbatore`, `dispatch_sync_from_coimbatore`. Register name `ops_cbe`. Needs the service account as Editor.
- The tab is Mumbai's look + the Facility column (C; Sulur / CBE Bulk). Its own columns hold Mumbai's formulas, one plain
  formula per row (blank until the row has a date), never an ARRAYFORMULA (`_carry_formulas` would break it). The trial never writes it.

### 26 Dec 6:30 PM (user): Chennai and Hyderabad production rows go to "Auto New"

- The lock on "Auto" in 03CHN / 04HYD_Production Actual Master (copied from Mumbai's file) kept refusing the app even
  after the user said access was given (server log: "protected cell or object"; the user's own login was refused too).
  So in both files **"Auto" was duplicated as "Auto New"** (same look and dropdown chips; a copy carries no lock), its
  copied Mumbai row cleared, and the new tab locked to the app's account + vamirtheeswaraa@ninjacart.com.
  `auto_sheet.NEW_TARGETS`: Chennai and Hyderabad now write **"Auto New"** (as Bangalore does). The old "Auto" tab in
  those two files is no longer written (it still holds the copied Mumbai row of 9 Dec; the owner can delete it).
- **Not connected yet**: Delhi (6 vendor lots on 26 Dec), Pune, Coimbatore and Ahmedabad have no production file in
  `NEW_TARGETS`, so their lots stay in the app only. Returns / MT Ready Leftover are not on the Production Summary page
  (only in each city's "Auto Returns" tab).

### 26 Dec 7 PM (user, live + trial): ONE standard for every city's production file

- **Two app tabs per city file: "Auto New" (vendor lots) and "Auto Returns" (Returns / MT Ready Leftover), in every city,
  both in the look and chip colours of Mumbai** (user, 26 Dec 6:42 PM: "Auto New" is the name everywhere, the unused "Auto"
  is hidden). A new city needs only its file link in `auto_sheet.NEW_TARGETS` (+ the sheet register): the app makes both tabs
  itself, styled, with dropdowns and locked (`auto_cols`, `_new_tab`, `auto_style.apply`).
- Mumbai's working "Auto" is renamed "Auto New" by the app (rows and look kept). Bangalore's old "Auto" (typed by hand) is
  hidden. Chennai / Hyderabad's old "Auto" is a copy with Mumbai's lock: neither the app nor the user's login may hide or
  delete it, only the file's owner (Sharath).
- "Auto Returns" in Chennai was marked as styled but had no dropdowns: the app now asks the sheet whether the dropdowns are
  really there (`auto_style.has_chips`) and puts them on again when not.

### 26 Dec 7:15 PM (user: "Needs Pcs/box" on a Bangalore Mandarin, live + trial)

- A vendor lot sized in mm (Mandarin 55 / 60 / 65mm) had no place to type Pcs/box: Inventory Taken said "Kg only", then
  Production Detail could not turn 1PC / 2PC / 3PC packs into kg. Now **Inventory Taken** asks "Pcs/box (needed for PC packs)",
  optional, for fruit that has PC packs (`prod_v3.sold_in_pieces`), and **Production Detail** shows a yellow box "How many
  pieces are in one box" as soon as a PC pack is chosen on a lot without it (`_pcs_fix`; saved on the lot). Grapes, Longan ...
  stay "Kg only". No default count: the user has not given one per size.

### 26 Dec 7:15 PM later (user): China Mandarin box = 100 pcs

- **Mandarin from China = 100 pieces a box, every mm size and city** (`prod_v3.origin_pcs`, secret `origin_pcs_per_box`
  {fruit: {origin: n}}): filled in on Inventory Taken (can be changed) and used for lots saved without Pcs/box
  (`_fill_pcs`, on read; the sheet rows are not changed). Other origins are typed by hand until the user gives numbers.

### 26 Dec 8:40 PM (user: "let's work on the trial for now"): less processor use (live since 27 Dec 4 AM)

- Streamlit throttled the live app on 26 Dec for **processor** use (not memory). Measured with the live data: after every
  indent / PO save (at most once a minute) the background rebuild of Indent_vs_PO + the ops trackers took ~13 s of
  processor time, because every indent and every SKU scanned whole tables again.
- `core/rowindex.py`: rows found by key (index kept with that very DataFrame, weak reference). Used by `Masters` look-ups,
  `mapping_sheet.match_rows`, `indents.snapshot / po_info / po_parts`, `tracking._po_events`, `sheet_views.vs_rows`. **Read the
  kept tables, never change them in place.** `indents.po_window` / `po_item_links` are kept per tab version (60 s).
- `dispatch_sync.build_kept`: a city's ops rows are worked out again only when its indents, POs, name links or the masters
  changed; the ops tab is still read and compared on every sync.
- After a server start the sheet copies wait 90 s (`sheet_views.after_start`), so they don't slow the first sign-ins. Access no
  longer reads every indent from Google on each click (`_start_fresh` shows the cached count; clearing still reads afresh).
- Checked on the live data (11,711 rows): 15 outputs identical before / after. Rebuild 5.4 -> 0.4 s; Access 3.2 -> 0.6 s;
  Production, Batching, Tracker about half. Tests `tests/test_speed_26_dec.py`. No screen or number changes.

### 27 Dec (user-approved previews, live + trial since 4 AM): Production Summary look, dates, Returns tab; Lot summary per delivery point

- **Production Summary** (`pages_src/processed2.py`): tabs **Category efficiency (first), Production tracker, Returns & MT
  Leftover** (new: the city's `prod_v3.returns_rows` for the chosen dates, deleted lines left out). Tables drawn by
  `_sheet_html`: the Production sheet's font / borders, head colours and chips of `core/auto_style.py`, sticky heads.
- **Its filters = one row of dark boxes** (container `t2_filters`, `_TOP_CSS`): quick picks **Today / Yesterday / Last 7 days
  (today included) / This month** (`quick_range`), **From**, **To** (always shown; the Date range switch is gone), **Dispatch
  City** dropdown. To follows From while one day is shown; a range keeps its other end; never crossed (`moved`). Only a single
  day is handed to the entry pages (`o2_day`), a range never moves them.
- **Lot summary** (Production sheet, PDF, Excel): one column per **customer + delivery point** ("Swiggy" over "WH1",
  `lot_summary.point_col`, equal widths) and **Remarks** last (`note_of`: the words after the spec, each once).
- Longan customer packs **100gm, 110gm** (`prod_v3.CUSTOMER_LOTS`).
- **27 Dec 3:45 AM (user, live + trial): Production estimate PDF, Lot summary** (`core/lot_pdf.py`, tests `tests/test_lot_pdf.py`; the PAGE
  and the Excel are not changed). **Always ONE table** (user, 27 Dec 3:50 AM: "multiple tables
  don't work", smaller text is fine): 8 pt text shrinks only as far as the page width needs, and a little more (not under 5.5 pt)
  when that puts all rows on one page; long specs / remarks / totals wrap. One-line heads: `short_point` ("SW1", "Zep-Cho", "Zom-BLR7"; a point that says nothing = the customer's name;
  never two alike, `_unique`), `short_facility` ("Cheem", "Fusion"), "Lot"; Country on one line ("Brazil, Chile +8", RSA, NZ).
  The customer tables follow on the next page, as before.
  What the short names mean is written under the title. A new customer's code: `CODES`. Page numbers on the PDF.
- **Production sheet and Batching sheet: Delivery date, Dispatch City, Facility in one row** (`production._filtered`; wraps on a phone).
- **27 Dec 1:20 PM (user-approved preview, live since 27 Dec evening)**: Production
  estimate, the tables after the Lot summary: **one per customer + delivery point**, never clubbed ("Amazon · LHG1 · PTP Delhi",
  "Amazon · LHG2 · PTP Delhi"); page, PDF and Excel (`preprod.demand(by_point=True)`). Boxes are rounded up per point.


### 27 Dec afternoon (user-approved clickable preview, live + trial since 27 Dec evening): Create indent item list

- **Bug fixed**: on a phone the item list was drawn twice (cards + a hidden laptop table); after Edit / Delete the hidden boxes
  put the old numbers back: a typed qty and spec went to 0 / blank, and Delete moved quantities onto the next item. Seen as "Rajan's
  orders lose items" (Delhi: 13 of 100 new orders had items added again within 20 min; all other cities 3 of 544).
- **One list for laptop and phone** (`items._lines_rows`; on a phone each row is a card by CSS): Qty, Price, variety and spec are
  typed on the item itself; no Edit window, Delete at once. `state.set_lines(structural=True)` always makes new boxes (`it_rev`),
  so file reads, "Set 0", PO fix and deleting a saved item can't be overwritten by an old box either. Only typing in a box passes False.
- **Every item needs a quantity or is deleted (user: "reality check every day")**: a new indent opens with the last order's items at 0
  as before; Submit stays off while one is at 0 (`items.qty_missing`). A deleted item is not in the next day's list; Add item brings it back.
- **0 in an Excel = not ordered**: it never comes in, and last-order items the attached file does not have leave the list.
- **Empty boxes**: qty 0 and price 1 are only the grey hint, so the number is typed straight in; a tap on a filled box marks
  the number (`items._select_on_tap`). Price has no .00.
- **Add item** also offers names that wait at 0 ("All added" no longer blocks them) and fills that line.
- Tests `tests/test_indent_qty.py`; `ui_check.py` `check_create_indent` (laptop + phone). A button with `help` has a hidden twin in the page.
- **27 Dec 1:46 PM (user)**: Chrome showed "Xavier" (its own saved entry) under Qty: `items._TAP_JS` also switches the browser's
  suggestions off on every item box (`autocomplete=off`; Streamlit gives number boxes none and reuses box ids).

### 27 Dec 7:45 PM (user): Apple customer pack 750gm

- `prod_v3.CUSTOMER_LOTS`: **Apple 750gm** (Inventory Taken: MT Ready Leftover, Returns; Production Detail: MT / converted packs), every city.

### 28 Dec (user, live + trial since 28 Dec night): Bulk download removed

- The "Bulk download (owner)" box is gone from **All indents** and **Upload PO** (nobody used it); `pages_src/bulk_download.py`
  and its test are deleted. Nothing else on the two pages changes.

### 28 Dec (user-approved preview, live + trial since 28 Dec night): Inventory Taken list in the Production sheet look

- **Inventory Taken (Pre Prod)**, the day's list (`prod_v3._saved`, `SAVED_CSS`): no more `st.data_editor`; one row of cells per line with the
  Production sheet's green head. The only box to type in is yellow (**Returned full boxes**, vendor lots only, never more than taken);
  net boxes and kg follow at once, **Save changes** writes them. **Delete** = a red button per row, asked once (Yes, delete / Keep)
  because the line is already saved. Phone: one card per line. What is written to PreProd_V3 is unchanged (`v3.change_lines`).
- **28 Dec 2 PM**: its Save button has its own key `v3_save` (it shared `v3_add` with an open fruit's Add button: error, no Save).

### 28 Dec (user-approved phone preview, live + trial since 28 Dec night): customer name on Returns

- **Inventory Taken, Returns: step 3 "Customer name"** (`prod_v3._customer_box`), required (`v3.errors`): a dropdown that can be typed in to
  search, with the city's customers as on Create indent (`m.customers`, `facility_customers`). **No new customer can be typed there**
  (user): one added to the city's Customer List shows by itself. The choice stays for the next fruit. Not asked for MT Ready Leftover.
- PreProd_V3 column **customer** (last). Shown: day's list column **Customer** ("–" unless a return; on a phone only on returns),
  Production Detail card title, Production Summary Returns tab, and **Customer Name** in every city's "Auto Returns" (column T, after
  the comments, so A-S do not move; the app restyles the tab itself). Lines saved before have none.
- Previews for this user: the real app page (a test copy), for a phone as a clickable page; build only after the go-ahead.

### 28 Dec 4 PM (user, live + trial since 28 Dec night): Production Detail: box + kg + pcs, whole lot back, day's table

- **Vendor lot**: Back to vendor lot and GT Stock are each typed as **boxes, loose kg, loose pcs** (`left_pcs`, `gt_box` are new in the saved
  detail; they fill the sheet columns E3 / F1 that already exist). Dump stays kg / pcs (the sheet has no box column for it).
- **The whole lot may go back** (1 box taken, 1 box back): saved / submitted, "nothing used", no efficiency (`calc_vendor` `back` = all / over);
  the error is only for MORE than taken. "Auto New": the four % cells of such a lot are blank (else #DIV/0!); other rows keep Mumbai's formulas.
- **Table under the cards** (`_process_table`, `table_row`): what is saved on every line of the day, Production-sheet look; phone = one card per line.

### 28 Dec 5 PM (user-approved clickable preview, live + trial since 28 Dec night): Production Summary look; who on each entry page

- **Production Summary, all three tabs** (`processed2._sheet_html`): Production-sheet green head, Excel-like cells (lines on every side, 32 px rows, grey
  row numbers), names in the same chip colours, the % as a coloured pill, "(K / J)" small under the head. Tracker / Returns: first columns frozen
  (`freeze`). **PAGE ONLY: the Google Sheets keep their colours and columns.**
- **Category efficiency**: Kg used / MT kg / GT kg / Dump kg are off the table (kept in the CSV and the tiles); phone = one card per row.
- **Who**: no names / times on Production Summary. **Inventory Taken** list: "Entered by" = who added the line (+ "Edited: ..." from changed_by);
  **Production Detail** table: "Entered by" = who saved it first (+ "Edited: ..." = the last save; `v3.process_who`, `stamp_text`).
  The Comment column shows only on a day that has a comment. Sheets still get Entered / Last updated.
- `border-collapse: separate` needs `!important`: Streamlit's own table CSS sets collapse, and then frozen cells lose their borders.
- **Phone**: the three types on Inventory Taken (Unused Vendor Lot / MT Ready Leftover / Returns) sit in ONE row, as on a laptop (28 Dec 4:40 PM, user).
- **28 Dec 5 PM (user): "Back to vendor lot" is called "MT Left over"** on Production Detail (entry card, messages, table, phone card): it is the sheet's "Left
  over MT Ready" E1 / E2 / E3 (`left_box`, `left_kg`, `left_pcs`; names in the code and the sheets unchanged). Not the same as the TYPE "MT Ready Leftover".
- **28 Dec 5:15 PM (user)**: the Efficiency column of Production Detail's table (and its phone cards) has the % colours of Production Summary
  (`processed2._pct_band`, `PILL_FG`). Page only.

### 28 Dec 10:35 PM (user-approved clickable preview, live + trial since 28 Dec night): delivery point on Returns; Production Summary per type

- **Inventory Taken, Returns, step 3 = Customer + Customer delivery point** (`prod_v3._customer_box`, `_points`): the customer's stores of the Customer
  List + a facility's own; other facilities' names left out, stand-in names ("Swiggy - Mumbai") too unless it is all the customer has; nothing new can be typed. A must when the
  customer has any (`v3.errors(..., points)`); **a customer with only one gets it by itself** (box filled and locked; 10:33 PM, user). PreProd_V3 column **customer_point** (last); "Auto Returns" column **Customer Delivery Point** (U, before
  the four who / when columns). Shown as `v3.cust_label` on Production Detail.
- **"Returned full boxes" and "Net boxes" are gone from the day's list** (user): full boxes that go back are MT Left over on Production Detail. Lines saved
  before with returned_boxes keep them in the maths ("10 − 2 returned"). There is no Save changes on that list any more (only Delete).
- **Production Summary tabs: Category efficiency** (three overall tables: Unused Vendor Lots, MT Leftover, Returns; `v3.pack_category`: one row per fruit +
  unit, pieces and kilos never added, lines not started not in the %), **Unused Vendor Lots** (was Production tracker), **MT Leftover**, **Returns**.
- **Returns tab, Customer level** (`v3.customer_returns`, `processed2._by_customer`): one table per customer, a row per delivery point + fruit + pack: came
  back, graded (MT + GT + Dump), graded %, MT % of graded. Page only.
- NOT added (user: "leave it for now"): Apple customer pack 250gm.
- **Create indent too (10:34 PM, user)**: a customer with only one delivery point gets it by itself (`delivery.render`); several are picked by hand, as before.
  Not for a company-file customer (VH WAYKAR) nor on a saved indent. ＋ Add store location still adds another.

### 29 Dec (user-approved preview, live + trial): "Auto Returns" columns; Pune and Coimbatore production files

- **"Auto Returns", every city, 31 columns** (`prod_v3.returns_cols` / `RETURNS_HEAD`): Customer Name + Customer Delivery Point moved to E / F
  (after the classification); new: **Kg / Pcs per Box or Lot** ("18 kg"), **Qty (Vendor Lots)** (then Qty (Cux lots) is blank), **MT Ready (Cux
  Lots)**, **Converted into (pack x qty)** ("2PC x 30, 1PC x 10"), **GT %**, **Dump %**. All of it was already recorded; nothing new to type.
  Head of **MT Efficiency % is green** (`auto_style.GREEN`). Code that reads a row uses `R_FRUIT`, `R_STATUS` ..., never a bare number.
  Production Summary's Returns / MT Leftover lists look as before (the new columns are in the CSV). "Auto New" and "Manual" are not changed.
- The app restyles each tab itself at the first write after a restart; a dropdown left on a moved column is taken off (`dropdowns`). A city
  without returns gets the tab with its heads too (Hyderabad), once per restart (`_HEADS_READY`).
- **Pune** `06PUN_Production Actual Master` (`prod_pun`) and **Coimbatore** `07CBE_Production Actual Master` (`prod_cbe`) are in `NEW_TARGETS`:
  copies of Mumbai's file, Mumbai's rows cleared by hand on 29 Dec (Manual: formulas on rows 2-991, blank until the row has a date; facility
  dropdowns = the city's own). The app writes every past day it has. Both must be shared with the app's account as Editor.
  Not connected yet: Delhi, Ahmedabad. "Leftover MT Stocks" and "GT Stocks Visibility" are pivots of **Manual**, not of "Auto New".
- **29 Dec 1 PM**: six cities after a restart are more than Google's minute allowance; the last ones were skipped silently. `auto_sheet._patient`
  waits 35 s / 65 s on a 429 and asks again; a city that still fails is printed in the server log ("[auto_sheet] <city>: not written").

### 29 Dec afternoon (user-approved preview, live + trial since 30 Dec 1 PM): GT Stock tab

- **Production Summary, 5th tab "GT Stock"** (`prod_v3.gt_boxes`, `processed2._gt_stock`): ONE table (user): fruit + variety + origin + count,
  what 1 box holds, GT stock, **full GT boxes**, loose left; Total row always in view; CSV; phone = cards. Vendor lots in kg by box kg (old pages'
  lots too); Returns / MT leftover packed as 1Box / 1Tray by their box size ("No count"); other packs stay loose, never guessed (the
  user was asked for a standard pcs per box per fruit). GT sold is not recorded anywhere: this is GT made, not GT in hand. Page only, no sheet.
- **Known bug, not fixed (user told 29 Dec)**: two vendor lots of the same item (executive, table, fruit, variety, size, origin, brand) on one day are
  one item in `as_old`: boxes add up but only the LAST save's MT / GT / dump counts (Production Summary, Production_Tracking_2, "Auto New").

### 29 Dec 5 PM (user): Delhi production file connected

- **Delhi** `05DEL_Production Actual Master` (`prod_del`) is in `NEW_TARGETS`: the app makes "Auto New" and "Auto Returns" itself and fills every
  Delhi entry since 26 Dec. The file must be shared with the app's account as Editor. Its old "Auto" (a copy with Mumbai's lock and one Mumbai
  row of 9 Dec) is not used. Not connected yet: Ahmedabad (only two test lots of 9 Dec).
- **29 Dec 6:15 PM (user: "in the next restart can that be fixed")**: "Auto New": a lot packed as **1Tray** is the box weight in KG, like 1Box
  (Mumbai showed #VALUE!); a pack with no weight of its own (1 Punnet) gets weight 0, its kg are in column V (`cux_lot`, `new_rows`).
  Headings emptied in the sheet (Bangalore W1:Y1) are written back at the next write; a heading that says anything is never changed (`blank_heads`).

### 30 Dec (user-approved preview, live + trial since 31 Dec 12:30 PM): GT Stock = two tables; MT Ready on the MT Leftover tab

- **Production Summary -> GT Stock** (`processed2._gt_two`): **1 · GT from Unused Vendor Lots** (count by count, in boxes, as before) and
  **2 · GT from Returns** (one row per fruit in total kg; **GT that came out of MT Leftover is counted here**, user). Returns have no count, so
  no boxes there. Pieces are weighed with the average piece of the city's vendor lots of the last 7 days (`prod_v3.piece_kg`; every
  city's when it had none; punnets = tray kg / 12), shown "≈"; what has no known weight is named ("+ 6 pcs"), never 0 kg (`gt_returns`).
  Tested on 27 old-flow returns with a real count: totals per fruit within 3 % (one return can be further off; Mandarin not tested).
- **MT Leftover tab**: on top **MT Ready from MT Leftover** (`_mt_ready`, `prod_v3.leftover_ready`): per fruit + pack Left over, Moved to GT, Dump,
  (Not graded yet), MT Ready, packs; below it "Every entry" = the list that was there. MT Ready = what was typed, not stock in hand.
- One number format on these tables (`_amt`): kg with one decimal, pieces whole. Page only, no sheet changes.

### 30 Dec 4 PM (user: "once a day like at 11 am for all the data"): GitHub jobs once a day

- All GitHub jobs of the live repo stopped on **21 Dec 11 AM**: it is private and GitHub answered "account payments have failed or your spending
  limit needs to be increased" (most likely the free monthly minutes were used up; the hourly job took 6-8 min a run).
- **Trial data copy** moved to the PUBLIC trial repo: `Indent-SalesApp-trial`, branch **main**, `.github/workflows/trial-mirror.yml` (schedules run only
  from the default branch; it uses the script of `sheet-logic-rebuild`). Once a day about **11 AM IST**: several tries, because GitHub skips
  many scheduled runs; after the first good one the others do nothing. By hand: Actions -> Trial data copy -> Run workflow.
- **Live** `hourly-indent-mail.yml` = "Daily app run", about 11 AM (a second time about 12:20): ops sheets + missing-tabs check (now at the first run of the
  day, any hour). cron-job.org's hourly starts are skipped unless `run_now` is ticked. **Before the hourly e-mail is switched on again, bring its
  hourly schedule back.** The ops sheets are still updated at every save.

### 30 Dec 5 PM (user-approved preview, live + trial since 31 Dec 12:30 PM): Upload PO -> Edit PO, one box per PO

- The window (`po_upload._po_edit`) worked on the LATEST PO unless a dropdown was changed, and its "PO number" box only renamed it, so wrong POs were
  removed (IN-963, 30 Dec). Now: **Find the PO number** (any part of it; an unknown one lists the indent's POs) and one box per PO.
- **Uploaded file: only Remove** (a changed PO comes with a new number: remove it, upload the new one). **Typed by hand / frozen without a file
  (`_typed`): Edit + Remove.** Edit = a yellow qty per item (PO items + indent items; empty = not on this PO), PO number (another PO's number is
  refused, `indents.po_duplicate`), reason. Remove names the PO and what stays; reason needed. "Replace" is gone from this window.
- Who may remove (`user.can_fix_po`), the date limit (`indents.po_window`) and what is saved are unchanged. Tests `tests/test_po_change_window.py`.

### 31 Dec (user-approved preview, TRIAL only until the user says live): Access -> Users & PINs, new look; the table for Creators only

- Two cards (`access._add_user`, `_manage_user`, CSS `U_CSS`): **Add a user**, **Manage a user**. The **User box starts blank** (type a name or e-mail)
  and is blank again after every save (`mu_rev`). A picked person: name, role, status, cities, then Save changes / Reset PIN / **Stop access** (was
  "Revoke access"; the sheet still says revoked) or Give access back.
- **All users table under them: Creators only** (`_user_table`: search, role pills with counts; phone = one card per user). An Owner with Access page =
  yes has the two cards only; his Sales / Warehouse users are in the User box. Who may change whom is unchanged. Tests `tests/test_access_table.py`.

### 31 Dec 2:50 PM (user-approved clickable preview, TRIAL only until the user says live): bottom of the side menu = two rows

- **Refresh data** and **the person's name** (`common.sidebar`, `SB_CSS`, `_my_name`: an e-mail typed as the name shows as a name). Under the name: role (e-mail on
  hover), Google Sheet (Owners / Creators), PO alerts (Owners, Creators, Warehouse), Change my PIN, Sign out. No boxes, no repeated e-mail, no "refreshes every 5 min" line (it
  is the hint on Refresh data) and no "Draft autosaved" time; "Draft not saved" still shows. With the initial PIN the name and Change my PIN are already open.
- Avo-only sign-ins keep their own side menu. Tests `tests/test_side_menu.py`.
