# Every spreadsheet the app touches

| | |
|---|---|
| Audited | **15 December 2026, 16:42 IST** — code half only, read from the repo |
| Code baseline | Commit `fd96541` |
| Live sheets | Checked 15 December 2026, 16:54 IST, as far as access allowed — see Access below |

The other audits in this folder cover **three** spreadsheets. The code now names **ten**, across
four cities. This file is the map; it does not replace those audits, it shows how little of the
estate they cover.

---

## The ten

| # | Spreadsheet ID | What it is | App access | Written by |
|---|---|---|---|---|
| 1 | `1cxOtb4Q…UoTuA` | **Main database** — the app's own data | Read + write (Editor) | `core/sheets.py` |
| 2 | `1A2zerkNL…G54-nM` | **New Mapping** — another team's master | **Read only** (Viewer) | — |
| 3 | `12Zc6-C19…m5eVTk` | **BLR FF Ops - Tracker** | Write one tab | `core/dispatch_sync.py:38` |
| 4 | `11KalaFGUHUPX…g81QM` | **Mumbai dispatch sheet** (tab "Auto") | Write one tab | `core/dispatch_sync.py:63` |
| 5 | `1VsNX9K8Jt…Zk4j4` | **03CHN FF Ops - Tracker** (Chennai) | Write one tab | `core/dispatch_sync.py:70` |
| 6 | `1cI5VH3Tbes…0_vMERI` | **05aDEL FF Ops - Tracker** (Delhi) | Write one tab | `core/dispatch_sync.py:78` |
| 7 | `1NEkMpu_wjo3…2U-Y9E` | **BLR_Production Actual Master** (tabs "Auto Production Summary", "Auto New", "Auto Category Efficiency") | Write, **with formulas** | `core/auto_sheet.py` |
| 8 | `1v-NrHYAeGMs…zrQcjak` | **Mumbai Production Actual Master** (tab "Auto New") | Write, **with formulas** | `core/auto_sheet.py` |
| 9 | `1u5E_fKgQSJY…siibo_Q` | **03CHN_Production Actual Master** (tab "Auto New") | Write, **with formulas** | `core/auto_sheet.py` |
| 10 | `1UrUFxv4qrQ…de0PVwk` | **Avo Monitoring Master** — its own data, incl. photos | Read + write (Editor), `Avo_*` tabs only | `core/avo.py` |
| 11 | `1zkGzZh5…uia4dY4` | **04aHYD FF Ops - Tracker** (Hyderabad; added to the code 15 Dec) | Write one tab | `core/dispatch_sync.py` |
| 12 | `1zz1Bsr-…rN6K1v7M` | **04HYD_Production Actual Master** (tab "Auto New"; added to the code 15 Dec) | Write, **with formulas** | `core/auto_sheet.py` |
| 13 | `19vcCfjj…l3EpTxRC8` | **MT Indent - Traffic Log** (16 Dec; owned by the MT Direct Sales lead, not the team Drive) | Write one tab, `Traffic_Log`, one row every 10 min | `core/traffic_log.py` |
| 14 | `1V1CzECU…kzv2CPk5A` | **06aPUN FF Ops - Tracker** (Pune; added to the code 26 Dec) | Write one tab | `core/dispatch_sync.py` |
| 15 | `1fSiBEFa…HoNl2HA` | **07aCBE FF Ops - Tracker** (Coimbatore; added to the code 26 Dec) | Write one tab | `core/dispatch_sync.py` |
| 16 | `1tdhUIKm…Cj3IMZs` | **06PUN_Production Actual Master** (tabs "Auto New", "Auto Returns"; added to the code 29 Dec) | Write, **with formulas** | `core/auto_sheet.py` |
| 17 | `1VXtEqGY…pj9IIc` | **07CBE_Production Actual Master** (tabs "Auto New", "Auto Returns"; added to the code 29 Dec) | Write, **with formulas** | `core/auto_sheet.py` |
| 18 | `1KdQywsE…CFdUw` | **05DEL_Production Actual Master** (tabs "Auto New", "Auto Returns"; added to the code 29 Dec evening) | Write, **with formulas** | `core/auto_sheet.py` |

**The register (16 Dec).** Every sheet above is also listed in `core/sheet_registry.py` with a short name
(`main`, `mapping`, `ops_blr` … `ops_hyd`, `prod_blr` … `prod_hyd`, `avo`). GitHub's App checks fail when the
code names a sheet that is not in the register, or a registered sheet that has no row in this table — so a new
sheet must be added in both places before it can go live. The hourly result line counts reads and writes per
short name (`quota_sheets=`), and the 8 AM run reports any tab the app needs that has gone missing (`tabs:`).
See `docs/sheets-monitoring.md`.

An eleventh exists in effect: the **trial sheet**, a copy of the live data written hourly when the
secret `trial_copy` is on (`core/config.py:31`).

Every ID above is a *default* in code and can be overridden by a secret
(`dispatch_sheet_id_mumbai`, `auto_new_sheets`, `avo_sheet_id` and so on), so the running app may
point somewhere else. None of the live values were checked.

## Access: five of the ten are closed to us

Checked 15 December 2026, 16:54 IST from a team member's Google account, read-only.

| Sheet | Can we open it? |
|---|---|
| 1. Main database | Yes |
| 2. New Mapping | Yes (audited 2 Dec) |
| 3. BLR FF Ops - Tracker | Yes (audited 2 Dec) |
| 4. Mumbai dispatch | **No — access denied** |
| 5. 03CHN FF Ops - Tracker | **No — access denied** |
| 6. 05aDEL FF Ops - Tracker | **No — access denied** |
| 7. 01BLR_Production Actual Master | Yes |
| 8. Mumbai Production Actual Master | **No — access denied** |
| 9. 03CHN_Production Actual Master | **No — access denied** |
| 10. Avo Monitoring Master | Yes |

The app's service account has its own access, which is not the same thing — these five can be
written by the app and still be invisible to us. Viewer on each is needed before this estate can be
audited properly.

## What the reachable sheets showed

**01BLR_Production Actual Master** has three tabs: `BLR_ProdTracking`, `Auto New` and
**`Pivot Table 2`**. So a pivot sits on top of the tab the app generates — the third confirmed
instance of that pattern, after the ops tracker and the one `ops-tracker.md` recorded.

`Auto New` holds **128 rows**, production dates 1 to 15 December. The app rewrites this tab from
row 2 on every save on Pre-Production Actual or Production Detail Process: 43 columns x ~128 rows,
roughly 5,500 cells, formulas included, repeatedly, in another team's workbook.

**Two tabs the code targets are missing.** `core/auto_sheet.py` also writes
`"Auto Production Summary"` (gid 1624037786, the `auto_sheet_id` default) and
`"Auto Category Efficiency"`. Neither appears in the sheet. Either the ops team removed them, or
the live secrets point somewhere else. Worth resolving — a write to a tab that no longer exists
either fails or silently recreates something the team deleted on purpose.

**Avo Monitoring Master** is reachable and `Avo_Photos` holds **145 photos**, uploaded between
10 December 20:54 and now — roughly 29 a day. See `media-files.md` for what that means.

## Three kinds, and only one is migratable

**App-owned (1 of 10).** Only the main database holds data the app owns and could move anywhere.

**Someone else's source (1 of 10).** New Mapping is maintained by another team; the app has Viewer
and reads two of its 23 tabs. It cannot be migrated without taking on the job of maintaining it.

**Someone else's destination (8 of 10).** The four dispatch/ops trackers, the three production
masters, and the Avo sheet are workbooks other people open, read and build reports on. These
cannot move to Postgres at all — the humans downstream need a spreadsheet. The most a migration can
do is change where the app reads the numbers *from* before it writes them *there*.

**So the Google Sheets dependency does not end with a migration.** After moving the main database,
the app still needs the Sheets API, the service account and the quota headroom for nine
spreadsheets. Any plan claiming otherwise is wrong.

## The production masters are a tighter coupling than anything previously recorded

`core/auto_sheet.py` does something the earlier audits did not know about. Per its own header:

> "After every save on Pre-Production Actual / Production Detail Process the tab is rewritten from
> row 2 (header kept): one row per customer lot, the typed numbers as values **and the team's own
> formulas (H, I, J, K, L, M, lotting, %s, sum) in their columns**."

Three things follow.

**It writes formulas, not values.** `_formulas()` at line 56 emits strings such as
`=IFERROR(AF{r}/AE{r},"")`, pushed with `value_input_option="USER_ENTERED"` so Sheets evaluates
them. The app is generating another team's spreadsheet logic, up to column AQ (43 columns).

**It is a full-tab rewrite on every save**, not an append. That is a large repeated write against a
workbook the app does not own.

**The column layout is the contract.** The header list in `auto_sheet.py` reproduces the ops team's
own labels, newlines and formula notation (`"NW of Product\ntaken to tables in Kgs\n \n(H = A x B)"`).
If that team reorders a column, the app writes formulas into the wrong places.

`ops-tracker.md` recorded that a pivot sits on columns the app appends to, and called that the
pattern to watch. This is a step beyond it, undocumented until now, and it exists three times over.

## What the earlier audits now miss

- `ops-tracker.md` covers sheet 3 of 10. Sheets 4, 5 and 6 are the same arrangement for Mumbai,
  Chennai and Delhi and have never been looked at. Run #179 in the traffic log recorded a real
  failure against Mumbai ("no permission, once").
- Nothing covers sheets 7, 8, 9 or 10 at all.
- `main-database.md` is stamped against commit `e025edd`. Since then `core/schema.py` has gained
  `Take_From`, `Transfer_Lines` and `Transfer_Receipts`; `Indent_Lines` gained `customer_city`
  (22 columns, not 21); `Preprod_Actual` gained `taken_from`, `lot_no` and `loose_pcs`.
  `TABS` now declares **33** tabs, not 30.

## Not verified

Everything about the live sheets: which tabs exist, their real headers, row counts, and whether the
service account still has the access each one needs. This file is the code's account of the estate,
which is exactly the half that the audits exist to diff *against*.
