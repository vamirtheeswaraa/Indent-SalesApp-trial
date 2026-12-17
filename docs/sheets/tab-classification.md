# Every tab, sorted for the migration (A / B / C / D)

| | |
|---|---|
| Audited | **17 December 2026, 17:00 IST**, read-only (Sheets API `spreadsheets.get` + `values.get` from a team member's account). No cell changed. |
| Code baseline | Commit `6a1977a` (live `main`, PR #18 merged) |
| Traffic | Live app's own Traffic_Log, 16 Dec 08:22 to 17 Dec 13:00 IST (about 29 hours) |
| Sheets in use | All 13 in `core/sheet_registry.py`; Traffic_Log shows requests to every one and **no** `unlisted:` sheet. Secret `sheet_id` confirmed equal to the main ID by the user, 17 Dec 16:40. |

**Access.** All 13 opened from the team member's account on 17 Dec, including the five closed on 15 Dec.

## The four kinds

| Kind | Meaning | Migration |
|---|---|---|
| **A** | App-only data. Nobody reads or types in the sheet. | Phase 1. Lowest risk. |
| **B** | The app's core data. People read the sheet, the app is the only writer. | Phase 2: backfill, double write, compare, switch reads per tab. The tab stays as a read-only copy for people. |
| **C** | Reports the app writes for other teams. People read them, and in the ops trackers people type in their own columns. | **Not migrated.** It stays a Google Sheet and is fed one way from Supabase. |
| **D** | Masters people type into; the app reads them (and sometimes appends). | Last. The app either keeps reading them from Sheets (cached) or gets its own edit screens first. No two-way sync. |
| **X** | Not used by the app. | Leave out of scope; the owners decide whether to delete them. |

Traffic is Google requests in the 29 hours (reads / writes), the tab's own requests only. On top of these come
"sheet info" lookups (finding the tab: main 192, mapping 522, each ops sheet ~315-470, each production sheet ~66-162)
and "changes" batch writes not tied to a tab name.

## Main database `1cxOtb4Q…UoTuA` (34 tabs)

| Tab | Rows | Cols | Kind | Reads / writes | Note |
|---|---|---|---|---|---|
| Indent_Lines | 5,654 | 22 | **B** | 1,354 / 138 | Busiest tab. One row per item per version; last version wins. |
| PO_Freeze | 651 | 13 | **B** | 385 / 90 | `po_qty_json` holds a JSON object per row. |
| Change_Log | 725 | 10 | **B** | 6 / 89 | Append-only history. |
| Production_Actual | 162 | 19 | **B** | 260 / 23 | |
| Processed_Table | 311 | 27 | **B** | 246 / 19 | |
| PO_Item_Map | 245 | 5 | **B** | 262 / 9 | Written by the app (name links). Check with the team whether anyone edits it by hand; if yes, it is D. |
| Delivery_Times | 17 | 6 | **B** | 69 / 4 | Edited on the app's Delivery times page. |
| Brand_Master | 27 | 7 | **B** | 56 / 3 | Added from Pre-Production Actual. |
| Grading_Executives | 5 | 4 | **B** | 58 / 0 | Added from Pre-Production Actual. |
| Drafts | 22 | 4 | **A** | 172 / 262 | Autosave. Most writes of any main tab after the views. |
| Mail_Log | 4,834 | 6 | **A** | 66 / 276 | Stops double hourly mails; also logs alerts. |
| Push_Subs | 34 | 7 | **A** | 281 / 3 | Device alert subscriptions. |
| Push_Keys | 1 | 3 | **A** | 14 / 0 | **Holds a private key** (alerts). Move to Supabase secrets, never a plain table. |
| Access | 43 | 10 | **A** | 171 / 4 | Users and **PIN hashes**. Edited only from the app. Needs row-level security in Supabase. |
| Mail_Recipients | 3 | 11 | **A** | 341 / 0 | Edited only from the app. |
| Preprod_Actual | 5 | 12 | **A** | 36 / 0 | Old trial page, out of the menu since 30 Nov; still read. Could be archived. |
| Preprod_Freeze | 1 | 6 | **A** | 36 / 0 | Same. |
| Indent_vs_PO | 2,278 | 13 | **C** | 0 / 334 | Rebuilt after every save; the app never reads it. |
| Indent_Changes | 320 | 10 | **C** | 0 / 334 | Same. |
| Batching_Sheet | 1,069 | 19 | **C** | 13 / 26 | Running table written from the Batching page. |
| Production_Tracking_2 | 156 | 25 | **C** | 0 / 80 | Rewritten whole. Its "Operations team Comments" column is the comment typed **in the app**, not in the sheet. |
| All Cux City | 726 | 5 | **D** | 2 / 2 | Team's SKU master; the app appends new SKUs. |
| New | 795 | 11 | **D** | 2 / 2 | Team fills specs by hand (yellow cells); the app appends. |
| Mapping Whole | 586 | 8 | **D** | — | Fallback spec master. |
| Customer List | 84 | 3 | **D** | — | Stores; the app appends new ones. |
| Apple Varity | 0 | 0 | **X** | — | Empty; the app falls back to its built-in list. |
| Live Inventory | 1,440 | 47 | **X** | — | External inventory feed; no code in the repo reads it. |
| Production_Sheet | 19 | 1 | **X** | — | Old snapshot from before 24 Nov. |
| Sheet3 | 63 | 3 | **X** | — | Not used by the app. |
| Swiggy | 1 | 6 | **X** | — | Not used by the app. |
| Backup_20261115_2238_* (4 tabs) | — | — | **X** | — | Start fresh backups of 15 Nov. Keep as an archive or delete. |

The master tabs are read through the app's 5-minute cache, which is why their counts are tiny.

**Declared in `schema.TABS` but not in the sheet** (they are created on first save and never were on live):
Batching_Master, Batching_Plan, City_Grading, Dispatch_Lines, Dispatch_Locks, Processed, Return_Grading,
Return_Lines, Return_Use, SKU_Map, Store_Aliases, Store_Map, Take_From, Transfer_Lines, Transfer_Receipts,
Varieties. A migration creates these tables empty or drops them; nothing to copy.

## Ops trackers: kind C, people type beside the app

| Sheet | App tab | Rows | App writes | People type | Rows with people's data (col O) | Reads / writes |
|---|---|---|---|---|---|---|
| 01aBLR FF Ops - Tracker | Auto03-BLR_MTDispatch-Live | 1,074 | A–N | O–AA | **833** | 397 / 24 |
| 02aMUM FF Ops - Tracker | Auto | 563 | A–M (no Facility) | N–Z | **506** | 375 / 24 |
| 03aCHN FF Ops - Tracker | Auto03-CHN_MTDispatch-Live | 195 | A–N | O–AA | 128 | 385 / 27 |
| 04aHYD FF Ops - Tracker | Auto03-HYD_MTDispatch-Live | 59 | A–N | O–AA | 35 | 389 / 18 |
| 05aDEL FF Ops - Tracker | Auto03-DEL_MTDispatch-Live | 86 | A–N | O–AA | **0** | 383 / 23 |

People's columns: Dispatched qty, returns (physical / sampled / missing), FF qty, POD checks, FF % and return %.
The other tabs in these workbooks (summaries, roster, pivots) are the ops team's own and read these columns.

**Constraint:** rows are matched by Date + Customer + Delivery point + SKU + Variety, never by row number, because
people may sort or insert rows. Most of the ~390 reads per tracker are that matching; a Supabase-fed sync can cut
them but must keep matching by key.

## Production masters: kind C, protected, app-only

| Sheet | App tab(s) | Rows | Reads / writes | Note |
|---|---|---|---|---|
| 01BLR_Production Actual Master | Auto New | 152 | 0 / 48 | Mumbai 43-column layout with formulas. |
| | Auto Production Summary (hidden) | 157 | 0 / 48 | Older 40-column writing under 43-column heads (kept on purpose, 11 Dec). Present; the 15 Dec note that it was missing is wrong. |
| | Auto Category Efficiency (hidden) | 114 | 0 / 48 | Present; same correction. |
| 02MUM_Production Actual Master | Auto | 2 | 0 / 48 | |
| 03CHN_Production Actual Master | Auto | 1 | 0 / ~48 | |
| 04HYD_Production Actual Master | Auto | 1 | 0 / ~47 | |

Other tabs in these workbooks ("Manual", pivots, "GT Stocks Visibility", "Leftover MT Stocks", "SKU WeightxPcs",
"Ground Rules", BLR's hidden "Auto", "Sheet1/2/4") are not written by the app. The "Operations team Comments" column
carries the comment typed in the app (Processed_Table `comment`). The tabs are rewritten from row 2 down, with
formulas, and the sheet-side colours and dropdown chips were set by hand: the feed must keep writing values and
formulas into the existing tab, never recreate it.

## New Mapping `1A2zerkNL…G54-nM`: another team's sheet, read only (kind D, not ours)

| Tab | Rows | Cols | Reads / writes |
|---|---|---|---|
| Combination 1 | 4,862 | 15 | 165 / 0 |
| Parent | 101 | 5 | 165 / 0 |

The other 21 tabs (fruit tabs, Customer, Combination, Review …) are not read by the app. This sheet stays where it
is; the app can keep a cached copy (or a nightly import into Supabase) and never writes it.

## Avo Monitoring Master `1UrUFxv4q…de0PVwk`: the app's own data (kind A)

| Tab | Rows | Reads / writes | Note |
|---|---|---|---|
| Avo_Access | 5 | 343 / 0 | PIN hashes. |
| Avo_Chambers | 12 | 38 / 0 | |
| Avo_Readings | 33 | 13 / 9 | |
| Avo_Photos | 198 | 25 / 9 | **Photos stored as text in cells.** In Supabase they belong in Storage, with a path in the table. |
| Avo_Inputs | 13 | 4 / 0 | |
| Avo_Responses | 5 | 4 / 0 | |
| Avo_Settings | 3 | 6 / 0 | |
| Avo_Sunday | 1 | — | |
| Sheet1 | 9 | — | Kind X: a hand-made table, not read by the app. |

Small and app-only: a good first migration after the main kind A tabs.

## Traffic Log `19vcCfjj…l3EpTxRC8`: monitoring (kind A)

Traffic_Log (12 / 165) and Page_Timing (3 / 48). "Copy of Page_Timing" is a hand copy (X). These can move to
Supabase with the rest, or stay as a sheet the team reads.

## What this means for the phases

1. **Phase 1, kind A** (main: Drafts, Mail_Log, Push_Subs, Access, Mail_Recipients; Avo; Traffic Log). Push_Keys to
   secrets. Drafts and Mail_Log alone are 538 writes in 29 hours.
2. **Phase 2, kind B** (Indent_Lines, PO_Freeze, Change_Log, Production_Actual, Processed_Table, PO_Item_Map,
   Delivery_Times, Brand_Master, Grading_Executives). Switching reads on Indent_Lines and PO_Freeze first gives the
   biggest relief: 1,739 of main's reads.
3. **Kind C is re-pointed, not migrated**: the ops trackers, production masters and the four report tabs in main are
   fed from Supabase instead of the main sheet. About 4,100 of the app's ~8,800 reads in 29 hours are these feeds
   and their "sheet info" lookups, so how they are fed matters as much as the migration itself.
4. **Kind D last**: All Cux City, New, Mapping Whole, Customer List, and New Mapping.

## Not verified

- Whether anyone edits PO_Item_Map, Delivery_Times or Brand_Master by hand in the sheet (decides B or D).
- Who uses the kind X tabs outside the app (Live Inventory especially: something writes 1,440 rows into it).
- Formulas, protections and data validation in the app's tabs were not read, only values.
- Traffic covers one working day and a half; a weekend or month-end may differ.
