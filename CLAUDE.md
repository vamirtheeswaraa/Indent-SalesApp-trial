# CLAUDE.md: MT Indent app (project context for Claude sessions)

Last updated: 21 Nov 2026. Owner of this work: MT Direct Sales team, Ninjacart (PTP Bangalore).

Read automatically by Claude Code. Keep it current when rules change.
The live user list and e-mail lists are NOT kept here (this repo is public); see the app's Access tab.

> **No secrets in this file, the repo or chat.** The service-account key, PINs, `pin_pepper`
> and the SMTP App password live **only** in Streamlit Cloud → app → Settings → Secrets.
> Never paste them into chat, commit them, or type them into forms for the user.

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
| **Code (GitHub)** | `naveenkumarrangasamy-collab/Indent-SalesApp`, branch `main` | Commit/push only to `main` of this repo. |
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
  24 Nov) → workspace menu top-left → **naveenkumarrangasamy-collab** → indent-salesapp ⋮ → Reboot → Reboot.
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

- **Bulk download** (owners only) on All indents and Upload PO: tick "Select all" or pick indents. It downloads one Excel with two sheets: **Indents** (one row each, including the PO number) and **Lines** (every item).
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

### 27 Nov night: "G - Material, mail-style" look (TRIAL only for now; user picked it from mockups)

- **Styling only**: `.streamlit/config.toml` theme colours (blue #0b57d0, white, text #1f1f1f), `common.ACCENT`,
  and one extra CSS block `common._THEME_CSS` added after `_CSS` in `inject_css()`: grey-blue ground #f0f4f9 with
  the page content on one white rounded sheet, side menu on the ground colour with the current page as a pale
  blue pill, pill buttons (blue filled / pale blue tonal), outlined 8 px chips and an outlined day switch (pale
  blue when chosen), flat tonal tiles, list-style rows, outlined cards, **Google Sans** (user 27 Nov 11:24 PM; from
  Google Fonts, Roboto as fallback). No page logic changed.
  To go back: drop `_THEME_CSS` and restore the theme colours.
- History the same night, all on the trial: Ocean Glass mix (gradients uneven, text hard to read) → plain
  Ocean → **G Material "exactly as the mock"** (user 11:16 PM). Do not alter the mock's colours or shapes.
- **Tables in the mail-list style** (user 27 Nov 11:29 PM: copy Gmail wherever we can): `config.toml` gives the
  grid tables Google Sans, a very pale blue header (#f2f6fc, replaces #DCEBFA) and faint lines; the hourly
  tracker and `st.table` get taller rows that light up under the pointer (`_THEME_CSS`). Grid tables
  (`st.dataframe` / `data_editor`) cannot be restyled further by CSS; real mail-style rows there = page work.
- Not done (needs more than styling): the mock's search bar on top, the big Create indent button in the menu,
  customer initials, progress bars and rows that open. Page-local CSS and the e-mail colours are unchanged.
- Mockups: canvas "MT Indent — UI design directions" (row "G"). Branch `ui-ocean-glass` (from main) is out of date.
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


### 30 Nov: Glass redesign (TRIAL branch only; user: "build it exactly like the preview")

- Built from the preview canvas section "Glass redesign" (T-* boards). **Revert point: branch
  `trial-before-glass-redesign`** (the user may ask to go back).
- Look: `common._THEME_CSS` (soft colour wash, floating frosted side menu, white glass cards, blue pills, Inter),
  `.streamlit/config.toml`. Building blocks in `common`: `page_head` (search pill + big title), `search`
  (store / indent / item → opens it on All indents), `card(key)` (class `st-key-glc_*`), `chip`, `kv`, `li`,
  `ring`, `steps`, `pipe`, `split_bar`. Side menu: brand + Create indent on top, compact footer.
- Pages: Home (needs-you card + customers list + "at a glance"), Create indent (3 steps; delivery folds into one
  line with Change; item rows with − / + qty; Edit = variety, price, another SKU name; summary panel with
  Review & submit), All indents (inbox list + opened indent with stages, items, actions, history, PO), Upload PO
  (queue + the PO window shown in place via `_po_dialog.__wrapped__`), Production sheet (view switch + one card
  per fruit), Batching sheet (status chips + one card per delivery point), Hourly tracker (time chips per item;
  the old grid behind the "Half-hour grid" switch). Other pages got the Glass top only. No logic changed.

### 27 Nov evening (TRIAL branch only): Option 2 end of day + balance cases

- Option 2 menu: Pre-Production Actual, Production Detail Process, **Production Summary** (tracker + Category
  efficiency), **Dispatch** (`/dispatch-2`) and **Returns** (`/returns-2`); `core/day_dispatch.py`,
  `pages_src/day_dispatch.py`, tabs `Day_Dispatch` / `Day_Returns` (create only, rounds add up). PO qty is final
  (indent qty until the PO); extra stock may be sent; billed never above the PO.
- The date picked on one Option 2 page is the date the next one opens on (`common.day_input`, session key
  `o2_day`). The Production tracker has an **Executive** column after Table #.
- **Balance cases from the 27 Nov end-to-end test** (user: "show me this list when I ask for the balance cases"):
  2. MT stock matched too loosely: every 1-piece avocado SKU shares one stock, every Gala 2PC SKU one stock
     (count / size ignored).
  3. (done 27 Nov night) gram packs are their own MT stock, in packs.
  4. Dispatch tile says "PO qty" even when the indent qty is used (no PO).
  5. A fully sent (locked) dispatch card hides what was sent (only inside "Send more" / Returns).
  7. Dispatch / Returns entry boxes are not amber as in the preview.
  8. A confirmed day does not stop dispatch or new lots; dispatch does not wait for the day to be confirmed.
  9. Returned stock is only recorded; it does not go back to MT / GT stock.
  Also open: test entries of 26 Nov Bangalore (Executive A / B, Brand A, IN-071 dispatch + returns) still on the
  trial sheet; no invoice PDF; box SKUs have no MT figure.

### 27 Nov night (TRIAL branch only; user voice note)

- **Blueberry**: goes by **brand name** (Brand name is required on Pre-Production Actual; country not needed); a
  tray is always **12 punnets = 1.5 kg** (`prod_actual.TRAY`; the master says "12 pcs tray"). Pcs/box shows 12.
- **Customer lots for fruit sold by weight** (no pieces per box, or Grapes / Blueberry / Litchi / Longan;
  `processed.lot_choices`, `GRAM_PACKS`): 100gm, 200gm, 250gm, 500gm, 750gm (+ 125gm punnet for Blueberry) and 1Kg;
  **no piece lots**. A gram pack is typed in **packs** (like the team's sheet: "0.250 kg" lot, D1 = packs);
  `pack_kg` unit 'Pack'; the label is "250gm" (old rows saved as "0.250 kg" still read). Dispatch: gram packs are
  their own MT stock in packs (`day_dispatch.pool_of`).
- **Pieces and packs are whole numbers** on Production Detail Process (MT packs, loose pcs of left-over / GT / dump).
- **Sum check limit is 102 %** (was 101 %; `processed.MAX_SUM`): up to 102 % saves, to be questioned later.
- **Lotting loss** on Production Summary → Category efficiency: kg and % of J, = J − (K + L + M) as the team's
  sheet column "Lotting gain vs loss" (+ loss, − gain); also a tile.
- Spec sizes are listed in count order (NZ Gala HG 110C was first in the list, not missing).
- **Orange** also has a **250gm** customer lot (with its piece lots; `processed.PIECE_GRAM`), typed in packs.
- **Box customer lot (27 Nov 10:20 PM, user)**: every item has a **1Box** customer lot = one box of that item's
  own box weight (dropdown shows "1Box · 9 kg"; `processed.pack_kg(..., box_kg)`, `is_box`), typed in **boxes**;
  for fruit graded and repacked as a box and sold as a box. GT / dump in pieces stay for piece fruit (not grapes).
  Dispatch: box SKUs ("1Box - …") draw from their own MT stock in boxes (`day_dispatch.pool_of`).
- **Submit rule (27 Nov 10:25 PM, user)** on Production Detail Process (`processed2.submit_block`): nothing below
  **95 %** of the kg used can be submitted; below **100 %** (even 98 %) a **comment** is required. Save (draft) is
  not held back. The day can't be confirmed while a saved item fails this. Items submitted before the rule stay.
### 30 Nov (user): Zepto and Zomato send several POs

- `multi_po_customers` default is now **Swiggy, Zepto, Zomato**: any number of POs per indent, summed; **End of POs**
  freezes it. (A Streamlit secret `multi_po_customers`, if set, still wins.)
- **A frozen indent of a multi-PO customer takes more POs** when it was frozen by a PO and End of POs was never
  pressed (`indents.can_add_po`; `freeze` appends the PO, the indent stays Frozen) — so the Zepto / Zomato indents
  of the days before the change (any delivery date) can get their missing POs: Upload PO → **PO done** → **Add
  another PO**; All indents card / Open → **Add PO**. After End of POs nothing more is added.
- Such frozen indents show their real differences (not "more POs coming") in the tracker and the Indent_vs_PO tab.
- Checked on 30 Nov: no Zepto / Zomato indent had two PO rows, so summing changes no old figure.

### 30 Nov evening (user): trial menu

- The older option 1 pages **Pre-Production Actual / Processed / Production Tracking** are out of the trial menu
  (code and sheet tabs kept; their addresses go to the landing page). The section "Option 2" is now called
  **"Pre Production"** (Pre-Production Actual, Production Detail Process, Production Summary, Dispatch, Returns).

### 30 Nov evening (user-approved preview): Remarks per item; Parent SKU box back

- **Remarks** (optional, one line, max 200 characters) per indent line, as on live: `IndentLine.remarks`,
  Indent_Lines column **remarks** (last), typed in the Add item row, in each item row (box between the name and
  the qty) and in the Edit dialog; All indents Edit / Add item dialogs; shown under the item name. Batching sheet:
  **Remarks** last column (screen / PDF only when any; Excel, CSV, Batching_Sheet tab always). The trial sends no
  mails; live's hourly Batching mail has the column.
- **Parent SKU box is back on Create indent** (user: it was missing after the Glass redesign): first box of the
  Add item row; it narrows the SKU search box, and picking a name without it fills it.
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

### 30 Nov night (TRIAL branch; user-approved previews): live merged in, plain white, Create indent like live

- **`main` (live, up to 396bc7f) is merged into this branch**: Facility, Mumbai typed store, Box = Tray, hourly
  tracker PO tracking, Batching-sheet hourly mail, PO alerts, Namdhari on Freeze, GitHub buttons Creator-only,
  Remarks. **Trial safety**: no mails (`mailer`), no dispatch-sheet sync (`dispatch_sync`), **no PO alerts and no
  "allow alerts" prompt** (`alerts.send`, `push_ui.for_alerts` return early when `trial_copy`). The old owner-trial
  pages (`batch_city`, `preprod_city`, `dispatch`, `regrade`) stay deleted here.
- **Plain white page** (user: no colours behind): the wash is gone from `common._THEME_CSS` (`.stApp` white,
  `config.toml` backgroundColor white); cards / pills / side menu keep their shape with a thin grey edge
  (`--gl-b`). Applies to every page.
- **Create indent = live's page in the trial look**: `pages_src/items.py` and `delivery.py` are live's files
  (Parent SKU → SKU → Variety, Lot, Lot size, Qty, Price, **Remarks after Price**; the editable item table;
  Submit / Update as on live). No steps bar, **no Indent summary panel**. Only the page top (`common.page_head`)
  and the Add item card (`glc_additem`) are trial styling.
- **Home**: Create indent + **Upload PO · n** side by side next to the title (`home_top_btns`), as before.

### 1 Dec (TRIAL; user-approved designs "C" laptop + "B" phone): Pre-Production Actual new-lot form

- **Add inside the dropdowns**: the separate "+ Add brand name" / "+ Add name" boxes are gone. **Brand name** and
  **Executive name** are one box each ("Choose or type new", `accept_new_options`): a typed brand joins the SKU's
  brand list on Save as before; a typed executive name is saved for the city at once (`prod_actual._new_name`).
- **Look** (`prod_actual.CSS`): laptop = one white card, title "New lot on table" + the fruit, caps section heads
  ("1 · FRUIT PICKED FROM INVENTORY"), labels on the left, thin grey boxes. Phone (≤640 px) = one card per step
  with a "Step n" chip, **two boxes a row** (`st-key-pa_step_n`), footer card. Footer on both: "n of 5 filled" +
  progress line + what is still to fill, **Add another lot**, **Save and proceed for production** (blue).
  No dark lot ticket (the user picked the phone view without it). Rules and saving are unchanged.

- **1 Dec (user-approved preview), side menu**: no visible scrollbar (it still scrolls); the brand sits on its own
  line with clear space before the Create indent button (`.st-key-sb_top` in `common._THEME_CSS`).
- **1 Dec (user), Home day switch**: Yesterday / Today / Tomorrow; Today is chosen after every sign-in.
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

### 10 Dec (TRIAL branch): live 6–10 Dec merged in

- `main` (live, up to the 10 Dec common PO window) is merged into this branch with a three-way merge from the
  5 Dec live commit 943cb65: inter-city indents (Customer city, Take from, Transfers code), labels, remark = spec,
  delete line while editing, same SKU per variety, Bangalore spec-first remarks, Punnet lot, quota counters, the
  ops-sheet sync for Mumbai (still skipped here: `trial_copy`), and the **common Upload PO window** (shown in place
  on the trial's Upload PO panel).
- **Kept as the trial's own**: the Glass pages (Home, All indents filters, Upload PO list + panel, Production sheet
  views, Batching sheet chips), the trial's Pre Production menu and its Pre-Production Actual page (live's 8–9 Dec
  Pre-Production Actual / Production Detail Process layout changes are **not** in the trial), no mails / sync / alerts.
- The UI check runs here too (`python ui_tests/ui_check.py`); its Pre-Production Actual layout checks fail on the
  trial's own design (expected).

### 10 Dec (TRIAL branch; user): Avo Monitoring, own sheet, Creators only

- Menu section **"Avo Monitoring"** → one page `/avo-monitoring` (`pages_src/avo.py`, logic `core/avo.py`, tests
  `tests/test_avo.py`). Shown only to **Creators** for now (secret `avo_creators_only`, default true; false = also
  the active people on the Avo_Access tab). Its **own access list** (Avo_Access: Email, Name, Avo Role Ops /
  Reviewer, Department PTP / PHT, Cities, Status), edited on the page's Setup part, separate from the app's Access.
- **Own Google Sheet** "Avo Monitoring Master" (secret `avo_sheet_id`, default `1UrUFxv4qrQfmTs3U7l9NQeWhFlVdG-PV1sBQde0PVwk`;
  the service account needs **Editor**). The app writes ONLY tabs starting with `Avo_` (`avo._guard`), created on
  first use; **Sheet1 is never read or edited**; nothing goes to the main sheet. Tabs: Avo_Chambers (seeded with the
  Hyderabad placeholders), Avo_Access, Avo_Readings (team layout: Date, Time, Chamber, Set Temp + photo, Air Temperature
  + photo, Pulp Temp 1 top tray / 2 middle tray / 3 + outside photos, then City, Facility, Logged At/By, Department,
  Reading ID), Avo_Photos (photo as base64 JPEG ≤ 45,000 characters = one cell; ~30 KB, 900 px; only ids are read
  until a photo is opened), Avo_Inputs, Avo_Responses, Avo_Sunday. Local mode: CSV in data/avo/.
- Reading times = the team's sheet: 8:30 AM, 12:30 PM, 4:30 PM, 8:30 PM, 12:30 AM (before 4:30 AM = the day before);
  default = the nearest slot; Logged At is the save time. Every temperature needs its photo; a re-log of the same
  slot replaces it. Parts (segmented control, only the chosen one runs): Log inputs · All logs (tiles readings
  filled / Xavier's input / ops response; one input a day per city with its time; Followed / Not followed + note;
  Readings grid per facility → chamber, or Photos: a reading's 5 photos inline with taken / uploaded time and an
  "older than 30 min" mark) · Sunday change (per chamber: tick + photo) · Setup (Creator: chambers, Avo access).

### 10 Dec evening (TRIAL; user): Avo Access, Avo-only sign-in, Bangalore + Mumbai facilities

- **Avo Access** page (`/avo-access`, Creators only, `pages_src/avo.render_access`): its own list (Avo_Access +
  **PIN_Hash**), grouped by department **PTP / PHD** (tiles + one table per department); add / edit a person by
  e-mail (name, department, role Ops / Reviewer, cities, status, PIN; empty PIN keeps the old one). The app's
  Access page is untouched. `avo_creators_only` now defaults to **false**.
- **Sign-in page: "Sign in to: MT Indent | Avo Monitoring"**. Avo = the person's own Avo_Access row + PIN
  (`avo.authenticate`; Creators may also use their main PIN) → role `avo`: the menu has **only Avo Monitoring**
  (every other address goes there), own side menu (`avo_page.sidebar`). Stored sign-in works the same way
  (`avo.make_token` / `user_from_token`, `common.flush_cookie`, `_from_cookie`, `current_user`).
- Chambers (Avo_Chambers, written 10 Dec): PTP Bangalore · PTP Cheemachandra (Avocado Chamber 1, 2), PTP Spar,
  PTP Huskur; PTP Mumbai · PTP R Cold, PTP Unit 5, PTP Hiravati (Avocado Chamber 1 each, placeholders); the
  Hyderabad placeholders kept. Setup part renamed **Chambers**.
- **Dummy end-to-end test**: `python ui_tests/avo_check.py [url]` on a local copy (seed.py): Creator adds a dummy
  PTP person + daily input → the person signs in to Avo Monitoring only → reading with 5 photos → All logs + photos →
  Followed → Sunday change. 15 checks, all ok on 10 Dec.

### 10 Dec night (TRIAL; user-approved previews): Avo phone + laptop layout, no timer

- **Log**: Chamber + Time dropdowns, 5 rows (name · amber °C box · camera button) that stay on one line on phones
  (`st-key-avrow*`); the photo button opens a dialog: **Take photo** (camera) or **Choose from gallery**. Submit
  shows "n photos left". **No timer and no blocker**: the slot is chosen by hand (default nearest); the save time
  goes to its own column (Logged At). Slot strip under the form: Done (time; green inside 15 min before … 30 min
  after the slot, else amber), Missed, Open, —. Only shown, never blocks.
- **Logs**: tiles Filled / Input / Reply, Xavier's input + ops response, status grid per facility, a chamber's
  table with a **Captured at** row (green / amber) and **By**, then its photos (open big, Previous / Next).
- **Sunday change**: 4 photos per chamber (Fruit 1–4) joined into one 2×2 picture (`avo.merge_four`) and saved
  as one photo.
- **People tied to warehouses**: Avo Access form has **Warehouses** ("City · Facility"; Avo_Access column
  Facilities). A person with warehouses only logs for those (no City / Facility pickers).
- Check: `python ui_tests/avo_check.py` (laptop + phone 390×844), 23 checks ok on 10 Dec.

### 10 Dec late night (TRIAL; user): Avo Access = Owner / Operations, typed e-mail, department Both

- Roles `avo.ROLES` = **Owner** (everything: Javier's input, Chambers, Avo Access, both departments when set) and
  **Operations** (log, Sunday change, ops reply; Javier's input is read-only). Old values read as: Reviewer → Owner,
  Ops → Operations. Avo Owners manage Avo Access like Creators (`avo.is_admin`), may give Owner too.
- Department PTP / PHD / **Both** (`avo.dept_choice`, `departments_of`); a Both person picks "Working for" on the page.
- Avo Access page: typed **Work e-mail** (no list), one row per person with **Edit** (form filled, e-mail locked,
  empty PIN = keep, Status active / revoked). The test people (Xavier, Sharath) were removed 10 Dec 22:04 (user will add).

### 10 Dec night (TRIAL; Javier's review call, user: "build on the latest agreed")

- Avo menu: Owners **Log inputs · Quality view · Ops response · Summary · Sunday · Chambers**; Operations **Log
  inputs · Ops response · Sunday**.
- **Log inputs**: 6 readings (Set, Air, **Pulp 1–4**; Avo_Readings columns Pulp Temp 4 / Outside Photo 4 at the end),
  photo time right next to each camera (camera's own time, else when added; green, amber when older than 30 min or a
  gallery photo without its time; saved as Taken At). No "last updated" strip, no Javier card; no tooltip on the
  camera button (one tap on phones).
- **Quality view** (Javier): Date · City · Facility (All); tiles Total inputs / Chambers / Replies; inputs vs replies
  per chamber; per facility one card per chamber: readings table + photos (open big) left, **Javier's input** right
  (`avo.INPUT_OPTIONS` Lower set temp by 1°C / Raise set temp by 1°C / Keep as is / Move to ripening / Other + note;
  Other needs the note) + Save. Avo_Inputs got Facility, Chamber, Option, Note (one per chamber; last row wins).
- **Ops response**: same filters; tiles Readings / Javier's inputs / Replied / Waiting; per chamber with an input
  (waiting first): Javier's input, readings + photos, Reply **Implemented / Not implemented** (comment needed for Not
  implemented) + time. Avo_Responses got Facility, Chamber.
- **Summary** (manager): City + Date; per facility + chamber Javier's input, input time, Ops reply, **Followed** Yes /
  No / No reply, reason; no temperatures or photos (`avo.summary`).
- Old city-level inputs / replies (no chamber) are not shown any more.
- `python ui_tests/avo_check.py` = the whole flow (Operations log → Owner input → Operations reply → Summary, phone):
  23 checks ok on 10 Dec 22:25.

### 10 Dec 11 PM (TRIAL; user-approved previews): Avo pages in the side menu, Xavier's input = free text

- Side menu section **Avo Monitoring** = pages **Log inputs** (`/avo-monitoring`), **Quality view** (`/avo-quality`),
  and for Owners **Summary** (`/avo-summary`) and **Access** (`/avo-access`) (`avo_page.avo_pages`). Operations: Log
  inputs + Quality view. Avo-only sign-ins get a hidden start page (default) so `/avo-monitoring` is found.
- **Log inputs**: Date on top (today / yesterday), then **Readings | Sunday change**.
- **Quality view**: per chamber card; table: each slot = a **value cell** (value + photo time in brackets) and its
  **own photo cell** (tap = full screen by CSS `img.av-zoom:focus`, tap again = close; amber outline = photo older
  than 30 min); Captured at + By rows. Right side: **Xavier's input** = one free-text box + Save (Owners; Operations
  read it), then **Ops reply** Implemented / Not implemented + comment + Submit (everyone). "Javier" is "Xavier" again;
  `INPUT_OPTIONS` removed.
- **Access**: People | Chambers.
- `python ui_tests/avo_check.py`: 25 checks ok on 10 Dec 23:00.

### 10 Dec 11:45 PM (TRIAL; user): faster photos, remove, draft until Submit

- Photo window: the photo is **saved as soon as it is taken / picked** (no "Use photo" tap), made small at once
  (`avo.shrink`, ~30 KB) so Submit is quick; the window shows the current photo with **Remove photo**.
- Each Log inputs row: name · °C · camera · **small photo (tap = full screen) + time** · **✕** (remove before Submit).
- **Draft until Submit**: typed values and photos are kept per person on the server (`avo_page._drafts`,
  st.cache_resource, keyed by e-mail + date + facility + chamber + slot), so a refresh or leaving the page keeps
  them; clearing a box removes it; Submit empties that draft. Lost only on an app restart / reboot.
- `ui_tests/avo_check.py`: 31 checks (incl. refresh keeps the draft, ✕ removes a photo), all ok 10 Dec 23:45.

### 11 Dec 1 AM (TRIAL; user-approved previews): back camera, Dhanush's input, plain ops reply, cleaner card

- **Camera button = own component** `pages_src/avocam/index.html` (`avo_page._cam`): tap opens the phone's **back
  camera** directly (`capture=environment`), a small **gallery** link under it; the photo is **shrunk on the phone**
  (900 px JPEG, ≤ 60 KB) and only that is sent, saved at once (no window). Photo time: camera = now, gallery = file
  time. Used on Log inputs rows and Sunday change fruits. The old photo dialog is gone.
- Full-screen photo: tap opens; a dark cover (`.av-veil`) behind it; tap anywhere (photo too) closes.
- **Quality view card** (user-approved v6): chips (last reading · Xavier · Dhanush · Ops), one clean table across the
  card (value + photo time under it + photo per slot; last row Captured time · by / Missed), then three boxes side by
  side: **Xavier's input** (Creators + Avo Owners), **Dhanush's input** (only the e-mails saved on Access →
  "Dhanush's input", Avo_Settings key `dhanush_emails`; `avo.can_give`), **Ops reply** = plain text + Send (anyone,
  once there is an input). Avo_Inputs column **Kind** (xavier / dhanush; blank = xavier); Avo_Responses Response =
  "Replied", Note = the text.
- **Summary** = the older table + new columns: Facility, Chamber, Xavier's input, Input at, Dhanush's input, Ops reply
  (time), Responded by, Followed (Yes once replied / No reply), Reason / comment (= the reply text) (`avo.SUMMARY_COLS`).
- `ui_tests/avo_check.py`: 31 checks ok 11 Dec 01:00 (incl. Dhanush locked until his e-mail is set).

### 11 Dec 2 AM (TRIAL; user-approved previews): Avo layout tidy, Action output, Summary as one table

- **Log inputs**: row 1 Working for (PTP / PHD, only for Both) + Readings | Sunday change; row 2 Date + City;
  row 3 Facility + Chamber + Time slot (Sunday change: Facility + Sunday). `_log` / `_sunday` get the place from
  `render_log`; `_place` removed; `_top(picker=False)`.
- **Quality card**: smaller rows and photos (30×24, value and photo time on one line). Boxes tinted (Xavier blue,
  Dhanush purple, Ops green), one line to type + a small Save / Send (`_entry`; the box opens empty after a save).
  Stamps "11 Dec · 12:14 AM" (`avo.nice_stamp`); only the ops reply names who.
- **Action output**: after the ops reply, a second line in the Ops box (`avo.save_action`; Avo_Responses columns
  Action, Action At, Action By; a changed reply keeps the action).
- **Summary**: no tiles; HTML table (`table.av-sum`) Facility (12 %) · Chamber (10 %) · Xavier's · Dhanush's ·
  Ops reply · Action output (19.5 % each); each cell = date · time stamp above the wrapped text; long facility /
  chamber names cut with "…" and shown whole on hover / tap. No Followed / reason / time columns
  (`avo.SUMMARY_COLS`, `STAMP_COLS`).
- `ui_tests/avo_check.py`: 37 checks ok 11 Dec 02:05.

### 11 Dec 1:30 PM (TRIAL; user-approved preview): neat input cards, Ops input open any time

- Quality card boxes = white rounded cards (`st-key-avbox_*`), coloured dot + title, stamp right, the text, then a
  soft grey field (`st-key-avfld_*`) with a small tick (Save) / send icon inside its right end (`_entry`). No "—"
  in an empty box. Dhanush locked: "Set Dhanush's e-mail on Access to enable."
- **Ops reply is now "Ops input"**: open any time, also before Xavier / Dhanush (`avo.save_response` no longer needs
  an input). Action output under it after a thin line. Summary column "Ops input" (`avo.SUMMARY_COLS`).
- `ui_tests/avo_check.py`: 37 checks ok 11 Dec 13:25.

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


### 11 Dec 5:30 PM (TRIAL, then LIVE; user-approved preview): one sign-in, Avo by access, transfers out of the menu

- **One sign-in** (no "MT Indent / Avo Monitoring" choice): the MT Indent PIN first; if it fails and the e-mail is on
  Avo Access, the Avo PIN (`login._do_avo_login`). An Avo PIN of someone who also has MT Indent access signs them in as
  their MT user (menu shows both); Avo-only people see only Avo Monitoring.
- **Avo Monitoring in the menu only with Avo access**: Avo Access row, or MT **Owner / Creator** (always,
  `avo.is_owner_level`; Owners are Avo "Owner": Access page too). Others opening an Avo address get "You don't have
  access to Avo Monitoring" (`avo_page.render_no_access`, `AVO_PATHS`). **Summary** for everyone with Avo access.
- **Inter-city transfer / Receive transfer out of the menu** (code and tabs kept).
- `ui_tests/seed.py` adds a Sales and a Warehouse tester (CSV only); `avo_check.py` step 7 checks their menus and the
  no-access page. 0 problems 11 Dec 17:35.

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

### 12 Dec (TRIAL; user-approved preview "Dashboard page preview" v8): Dashboard page, Home out of the menu

- **Dashboard** (`/dashboard`, `pages_src/dashboard.py`, numbers `core/dashboard.py`, tests `tests/test_dashboard.py`) is
  the first page of the Indents menu and the landing page for everyone who makes indents. **Home is out of the menu**
  (code kept; `/home` goes to the landing page).
- One row: **Today / Last 7 days** (yesterday and the 6 days before; today left out; default) + **From – to** dates
  (typing dates un-picks the buttons) + **City** (All cities; only when >1 city) + green **Create indent**.
  Dates = delivery dates.
- Dark box: **Total Indents** and **Total POs** on one line, then a city table: columns = cities in the team's order
  BLR, MUM, CHN, HYD, DEL, PUN, AMD, CBE (others after, A-Z; `dashboard.ORDER / SHORT`) + Total; rows **Indents**,
  **Cux delivery points** (distinct customer + store). Right: **Uploaded POs** (every PO row, End of POs rows left
  out; a freeze counts) and **Awaiting For PO** (indents Submitted / Locked). Then one box per customer (most indents
  first, open on load): POs · n chip + **Pending PO · n** (yellow) or **All POs in** (green); row per city: Indents,
  Boxes (ordered qty added up, any unit), Categories (unique Parent SKUs); Total row when >1 city.
- Its own colours (preview's green + dark tiles), scoped CSS `st-key-dash_bar` / `db-*`, whatever the trial theme.
  Checked on laptop 1440 px and phone 390 px (no sideways scroll). 12 Dec 5:15 PM (user): Uploaded POs + Awaiting For PO
  together fill the big box height, numbers as big as Total Indents (phone: side by side).
- **12 Dec 5:10 PM (user: "replicate the live data in trial")**: the trial sheet's Indent_Lines, PO_Freeze and
  Change_Log are now copies of live's (whole tabs copied); the trial's own earlier entries are kept as
  `Old12Dec_Indent_Lines` / `Old12Dec_PO_Freeze` / `Old12Dec_Change_Log`. (The 11 Dec rule "indents are not
  copied" was set aside for this one copy, on the user's request.)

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

### 14 Dec 8 PM (TRIAL only, to be tried on real POs; user-approved previews): PO names matched to the indent

- **Upload PO page = live's page** (`pages_src/po_upload.py` is live's file; the trial's Glass list + in-place panel
  is gone, the PO window is the dialog again). Colours / fonts stay the trial theme (it is app-wide).
- **Upload File | Type by hand** switch in the PO window (`WAY_FILE / WAY_HAND`; by hand drops a chosen file).
- **After Upload File** (common PO window only, `_match_table`, `match_lines`; tests `tests/test_po_match.py`): the
  indent's items keep their names; each row has **Name in the PO** = a list of the PO's lines of that fruit (Parent
  SKU, or the variety when the PO names only that), closest first, + "Not on this PO", then the yellow PO qty box
  (editable). Sure = saved link / same name (plain box); a guess is a **yellow** box. A PO line sits on one indent
  item only (a used line is not offered on another row); two sure lines of one item are added up. A guess is put on
  an item only when the lot agrees (pcs with pcs, kg with kg); otherwise it starts below and is still offered.
- **Items on the PO that are not in this indent**: PO name, **Saved as** (our style, editable), PO qty, and "Or put
  it on an indent item" (any free item: the way out when the fruit was read wrong). "Not on this PO" on a row sends
  its PO line here as a new line item (indent 0).
- On save: names matched to an indent item go to PO_Item_Map (remembered); **no indent item is renamed** (the old
  "Indent item" rename of 4 Dec is not used in this window; `_read_table` still serves the older windows).
- Not on live yet (user tests real POs on the trial first).

- **14 Dec 8:15 PM (user: "get the data for indents entered in live app of today")**: the trial sheet's Indent_Lines,
  PO_Freeze and Change_Log are copies of live's again (whole tabs); the trial's own are kept as `Old14Dec_<tab>`.
  So that real POs can be tried, the **40 indents with delivery 14 / 15 Dec (IN-284 … IN-338) are open in the
  trial**: their Frozen / Locked rows were set back to Submitted and their 61 PO rows left out. Live is untouched.
- **14 Dec 10 PM (user: "push this to the live app as Upload PO new")**: live got a menu page **Upload PO new**
  (`/upload-po-new`) with this window; live's own Upload PO is unchanged. The trial has the same page, and here the
  new window is used on **every** page (`indent_actions.new_window`: `po_new_everywhere` defaults to `trial_copy`).
  Also new: an indent item already complete from the earlier POs gets no guess (`match_lines(done=)`).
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
