# Main database sheet

| | |
|---|---|
| Sheet ID | `1cxOtb4Q4CQsgkYzdnCgetsQsibKFlpmzsKeV6yUoTuA` |
| Title | "Category X City X Customer X UOM X Mapping" |
| Role | The app's database. Read and written through a Google service account with **Editor**. |
| Audited | **2 December 2026, 16:30 IST**, read-only (`/preview` + `gviz/tq` GETs). No cell changed. |
| Code baseline | Commit `e025edd`, 2 December 2026 |
| Tabs | 34 present; `core/schema.py` declares 30 |

`PIN_Hash` (Access), `payload_json` (Drafts), `Push_Keys.Value` and
`Push_Subs.Endpoint/P256dh/Auth` were deliberately excluded from every query.
They are credentials.

> **Correction, 2 Dec.** The first pass of this audit ran against commit `88786b0`
> (27 Nov), 28 commits behind `main`, and three of its findings were wrong as a
> result: it reported `Brand_Master`, `Grading_Executives`, `Processed_Table` and
> `Production_Actual` as undeclared, `Indent_Lines.remarks` as an undocumented
> human column, and `Production_Tracking_2` as a hand-built formula report. All
> four tabs are declared, `remarks` is a shipped feature, and
> `Production_Tracking_2` is written by the app. Corrected below. The lesson is
> kept rather than tidied away: **an audit is only as current as its checkout**,
> and this one must be re-run before cutover.


> ### Freshness rule
>
> **Audited 2 December 2026, 16:30 IST against commit `e025edd`.**
>
> This audit is a photograph, not a contract. The sheets are edited daily by people
> who do not read this repo, and the app ships several times a week. A migration
> plan built on a stale audit is worse than one built on no audit, because it
> carries false confidence into a cutover.
>
> **If you are writing or reviewing a migration plan: re-run this audit first.**
> If the stamp above is not from today, or the commit is not the current `HEAD`,
> treat every tab list, column list and row count below as unconfirmed and say so
> in the plan. The method is in `README.md` under "Re-running an audit" — it is
> read-only and takes about twenty minutes.

---

## Constraints for the migration

### 1. `Live Inventory` is an external feed, and it is the biggest thing in the file

1,383 rows x 47 columns: `FacilityId`, `FacilityName`, `skuinventoryid`, `GRNId`,
`PO_ID`, `ACA_Price`, `AgeingDays`, `AgeingBucket`, `VendorName`,
`InventoryQuantityinKGs` — warehouse and purchase-order data in Ninjacart's own
vocabulary, not the app's.

Every one of the 1,383 rows carries the same `Updated_TS`: `2026-12-02 14:58:40`
(min and max identical). One timestamp across all rows is the signature of a full
wipe-and-rewrite, not incremental appends. **Nothing in the repo references the tab
at commit `e025edd`** — this was re-checked against current `main`, not inferred
from a stale checkout.

Two consequences:

- It is almost certainly the largest write operation against this spreadsheet, and
  it is not the app's. `docs/sheets-monitoring.md` instruments every call the app
  makes — main path, dispatch sync and New Mapping — but by construction it cannot
  see traffic from a writer outside the app. **If this file has a quota problem,
  this feed is a stronger candidate than the app.**
- Migrating the app's tabs to Postgres does not move this. Either the feed keeps
  writing into a workbook nothing reads any more, or something downstream of it
  breaks. Find the owner before a cutover date is set.

This is the one finding here that should change what happens next.

### 2. Three places where spreadsheet structure carries meaning a table does not have

| Where | Mechanism | Code |
|---|---|---|
| Tab name | A tab called `<Parent> Variety` / `Varity` / `Varieties` becomes that parent's variety list. `Apple Varity` exists today. Adding a fruit is adding a tab — no code change. | `core/importer.py:165` `variety_tab_parent()`, consumed at `core/masters.py:343,372` |
| Column header | Same rule for columns *inside* `All Cux City` whose header ends `Variety` / `Varieties`. | `core/importer.py` `_variety_columns()` |
| Row order and blank rows | `build_varieties()` carries `last_parent` down the rows: a row with a blank `Parent SKU` inherits the parent from the row above, and a **fully blank row resets the chain**. | `core/importer.py` `build_varieties()` |

Live scale of the third: 520 rows have a City, 519 have a Parent SKU — so exactly
one row depends on inheritance today (PTP Hyderabad / Bigbasket). That is small,
and worth saying plainly rather than inflating. The risk is not the single row; it
is that a loader which sorts rows, or strips blank rows as noise, **changes what
the data means without failing**. `count()` cannot see blank rows, so this audit
can confirm the mechanism is live but not how many separator rows exist.

### 3. Thirteen declared tabs do not exist yet

`Batching_Master`, `Batching_Plan`, `City_Grading`, `Dispatch_Lines`,
`Dispatch_Locks`, `Processed`, `Return_Grading`, `Return_Lines`, `Return_Use`,
`SKU_Map`, `Store_Aliases`, `Store_Map`, `Varieties`.

Most are features that have never been exercised against real storage. In Sheets
that self-heals: the backend calls `_create_tab` + `_set_header` on first write.
**Postgres will not create a table at runtime**, and the app should not be given
DDL rights so that it can. Every declared tab needs a table at cutover, not only
the ones with rows in them — otherwise the first person to open the Batching page
after migration gets an error rather than an empty page.

Three of the thirteen are absent **by design**: `SKU_Map`, `Store_Map` and
`Varieties` are used only when the sheet has no `All Cux City` tab, and it has one
(`core/importer.py`). Do not report those as drift.

### 4. `Indent_Lines` column order differs from `schema.py`

Live order ends `… qty, price, amount, lot_size, change_note, facility, remarks`.
`schema.py` declares `… lot, lot_size, qty, price, amount, change_note, facility,
remarks`. Same 21 columns; `lot_size` sits in a different place.

This is harmless — the app matches columns by normalised header name
(`schema.norm_header`), as the module docstring says. It is recorded because **that
tolerance is load-bearing**: any replacement backend must match by name too, or
column order silently becomes a correctness issue where it is currently a non-issue.

`remarks` is the newest column, shipped in `d430518` ("Remarks per indent item").
Populated on 4 of 635 rows — a new feature in light use, not drift.

### 5. Four backup tabs, made by the app

`Backup_20261115_2238_{Indent_Lines,Change_Log,PO_Freeze,Drafts}`.

Not a hand-rolled snapshot, as an earlier draft of this file said: `CLAUDE.md`
records these as the work of the **Start fresh** feature, which backs a tab up
before clearing it. The 15 Nov 22:38 reset copied Indent_Lines (36 rows),
Change_Log (21), PO_Freeze (3) and Drafts (4).

That matters for the "keep a week of Sheets data" rollback plan in two ways. The
good news is that there is already a backup mechanism rather than a manual
practice. The catch is what it is: **tab duplication inside the same spreadsheet**,
with no verification that the copy is complete and no way to restore from it except
by hand. It is a reset aid, not a rollback plan, and it should not be mistaken for
one during the migration.

### 6. Multi-value cells

`New.Spec-Size` holds `22C, 24C` in one cell. A text column preserves it; a
normalised size column does not. The same pattern runs through the New Mapping
sheet — see `mapping-sheet.md`.

---

## Structure

### Declared in `schema.TABS` and present (17)

`Indent_Lines` · `Change_Log` · `PO_Freeze` · `Drafts` · `Access` ·
`Mail_Recipients` · `Mail_Log` · `PO_Item_Map` · `Delivery_Times` ·
`Preprod_Actual` · `Preprod_Freeze` · `Push_Keys` · `Push_Subs` ·
`Production_Actual` · `Grading_Executives` · `Brand_Master` · `Processed_Table`

Every one matches its declared header, with the single exception of
`Indent_Lines` column order (constraint 4). For the four tabs where columns were
skipped as credentials, the remaining columns matched. **The schema is in good
shape** — better than the 34-vs-30 tab count suggests on its own.

### App-written, named in code but not in `schema.TABS` (5)

| Tab | Written by |
|---|---|
| `Indent_vs_PO` | `core/sheet_views.py` |
| `Indent_Changes` | `core/sheet_views.py` |
| `Production_Sheet` | `pages_src/production.py` |
| `Batching_Sheet` | `pages_src/production.py` |
| `Production_Tracking_2` | `core/processed2.py` |

These need tables too, and they are easy to miss because `schema.TABS` does not
list them. **A migration that derives its table list from `TABS` alone will be
five tables short.** That is the practical version of the tab-count gap.

`Production_Tracking_2` deserves a note, because the first pass got it wrong. Its
headers read like spreadsheet formulas — `Actual NW used for Production Kgs
(J = H - I)`, `Category Efficiency% (K / J)`, `Sum check (K+L+M) / J` — but they
are a hardcoded Python list, `TRACK_HEAD` at `core/processed2.py:26`. The letters
are documentation for the reader, written into the column names. The percentages
are computed in Python and written as values. There are no in-cell formulas and no
human maintainer. It migrates like any other output tab.

### Masters the app reads (5)

| Tab | Header |
|---|---|
| `All Cux City` | City, Customer, Parent SKU, Classification, Customer SKU Name |
| `New` | City, Customer, Parent SKU, Customer SKU Name, variety, Spec-Repacking, Spec-Size, Spec-Origin, Status, brand, Customer Weight Spec |
| `Mapping Whole` | City, Customer, Parent SKU, Customer SKU Name, Spec-Origin, Spec-Size, Box Kgs, variety |
| `Customer List` | City, Customer List, Store names |
| `Apple Varity` | Matched by naming convention, not by name (constraint 2) |

`core/importer.py` calls the first four `LEGACY_TABS` (`ALL_CUX_CITY`,
`MAPPING_WHOLE`, `CUSTOMER_LIST`, `PROD_BASE="New"`).

### Not the app's (7)

`Live Inventory` (external feed, constraint 1) · four `Backup_20261115_2238_*`
tabs · `Sheet3` (empty) · `Swiggy` (see Not verified)

---

## Observations

**Row counts.** `Indent_Lines` 635 · `Mapping Whole` 587 · `All Cux City` 520 ·
`Live Inventory` 1,383 · `Processed_Table` 6.

The app's own data is small: roughly 1,750 rows across its three largest tabs,
which matches the figure measured independently in `STEP0_QUOTA_ANALYSIS`. The
largest dataset in this workbook belongs to someone else's feed, and the largest
dataset the app *reads* is in a different spreadsheet entirely (`Combination 1`,
4,862 rows — see `mapping-sheet.md`).

**Volume is not an argument for this migration.** If the case is to be made, it has
to rest on schema discipline, concurrency, or the structural fragility in
constraint 2 — not on size.

**The sheet is live.** `Indent_Lines` row 2 is IN-001 from 15 November submitted by
`<operator e-mail>`, a real Zepto PO with 21 line items. At least three
distinct operator accounts appear across the tabs.

---

## Data integrity (checked 2 Dec 2026, 16:45 IST)

Read-only `group by` queries over the live tabs. These are the checks that decide
whether an import succeeds, because Postgres enforces what Sheets does not.

### Safe to rely on

- **The line key is unique.** `(indent_id, version, customer_sku_name)` has no
  duplicates across all 654 rows. A composite primary key on those three columns is
  safe. This matters because `_append_verified` in `core/indents.py` assumes it and
  nothing in Sheets enforces it.
- **No blank values in the core columns.** `indent_id`, `version`, `status`,
  `submitted_by`, `store`, `customer_sku_name` and `qty` are populated on all 654
  rows.

### Must be handled before import

- **13 orphan `PO_Freeze` rows.** A PO has been confirmed against an indent that
  does not exist in `Indent_Lines`:

  `IN-022 · IN-040 · IN-041 · IN-044 · IN-047 · IN-048 · IN-049 · IN-055 · IN-056 ·
  IN-057 · IN-060 · IN-061 · IN-069`

  A foreign key `PO_Freeze.indent_id → Indent_Lines.indent_id` **would reject all
  thirteen at load time.** Decide deliberately: drop them, keep them with the FK
  omitted, or restore the missing indents. Do not discover this during the cutover
  window. The cause is not established — the 15 Nov Start fresh reset only cleared
  36 indent rows, so most of these post-date it.

- **`facility` is empty on 45% of rows** (358 of 654 populated) and `remarks` on
  all but 4. Neither can be `NOT NULL`.

- **`indent_id` is not a dense sequence.** 75 distinct indents spanning IN-001 to
  IN-117; **42 IDs are absent**, 29 of them from both `Indent_Lines` and
  `PO_Freeze`. Nothing may assume contiguity, and the ID generator's high-water
  mark must carry across the migration — a new sequence starting at 1 would collide
  with live IDs.

- **Two declared statuses are unused.** `Submitted` (372) and `Frozen` (282) are the
  only values present. `Locked` and `Cancelled` are declared in `schema.py` and have
  zero rows, so a `CHECK` constraint or enum built from observed data alone would
  reject them the first time someone cancels an indent. Build it from `schema.py`,
  not from the data.

- **15 indents have no `PO_Freeze` row.** Expected — they are awaiting a PO — but
  the PO relationship is optional and must be modelled as such.

### Versions are shallow

342 rows at version 1, 297 at version 2, 11 at version 3, 4 at version 4. Maximum
observed version is 4.

### The sheet moved while this audit ran

`Indent_Lines` was 635 rows at 16:00 IST and 654 at 16:35 — **19 rows appended
inside one audit session**, roughly 3% growth in 35 minutes on an ordinary
Wednesday afternoon. Concrete evidence for the freshness rule above: any count in
this file is a reading, not a constant.

---

## Not verified

- **Any formula.** `gviz` returns computed values, not expressions, and the edit
  view was deliberately not opened. No cell in this workbook was read as a formula.
- **Whether `Live Inventory` is refreshed on a schedule, by what, and how often.**
  One identical timestamp across all rows establishes a bulk rewrite; it establishes
  neither the cadence nor the writer.
- **The `Swiggy` tab.** Its header was not queried. Every code match for "Swiggy" is
  the customer name as a string — in `core/config.py`, `core/mapping_sheet.py`,
  `core/schema.py`, `pages_src/indent_actions.py`, `pages_src/add_skus.py` — and
  none is a tab reference, so the app almost certainly does not read it. Still an
  inference, not a check.
- **Row counts for roughly twenty tabs**, including all four backups.
- **`Sheet3`** returns no content today. Empty now; may be used later.
- **The live `sheet_id` secret.** It is a Streamlit secret with no default; this ID
  comes from `CLAUDE.md` and `secrets.toml.example`. Confirm the running app points
  here before relying on this audit.
- **`Change_Log` continuity.** Whether every `from_version` → `to_version` chain is
  gapless was not checked. Uniqueness and `PO_Freeze` referential integrity were
  checked — see Data integrity above.

---

## Open questions

1. **What produced the 13 orphan `PO_Freeze` rows, and should they be kept?** This
   needs an answer before a table schema is written, not during the cutover.
2. Who owns the `Live Inventory` feed, what writes it, and what reads it? Answer
   this before a cutover date is set.
3. Were the 15 November backup tabs a one-off, or is hand-copying tabs the standing
   rollback practice?
4. Does the migration plan cover the five app-written tabs that are not in
   `schema.TABS`?
5. `CLAUDE.md` still names `naveenkumarrangasamy-collab` as the repo owner. Worth
   correcting while someone is in there.
