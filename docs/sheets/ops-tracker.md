# BLR FF Ops Tracker — audit and write contract

| | |
|---|---|
| Sheet ID | `12Zc6-C19dHKxrrdI1XsHn0Hl8zt-mbhxyssb9m5eVTk` (secret `dispatch_sheet_id`) |
| Tab the app writes | `Auto03-BLR_MTDispatch-Live` (gid `339596934`, secret `dispatch_sheet_gid`) |
| Owner | The BLR FF Ops team — **not** this app's team |
| App access | Service account, Editor |
| Written by | `core/dispatch_sync.py`, after every save, PO and freeze, on every `?hourly=run`, and once per process start |
| Audited | **2 December 2026, 16:30 IST** |
| Method | Read-only: `/preview` render and `gviz/tq` queries. No edit view, no writes |
| Code baseline | Commit `e025edd`, 2 December 2026 |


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


## Constraints for the migration

**1. The A–N write is a contract with another team. Its column count and order
must not change.**

The ops team's formulas reference the app's columns *by letter*. Two of their
header names say so explicitly:

- `Custmer FF % [R / L]` — column R ÷ column L
- `NC FF % [R / M]` — column R ÷ column M

Column L is `Indent Qty`, M is `Cux PO Qty` — both written by the app. Column R
is `Physicaly Returned Qty`, typed by the ops team.

If a migration changes how many columns the app writes, or their order, those
formulas compute against the wrong columns. They do not error. They produce
wrong fill-rate percentages, which then flow into the `01 - Summary-Cux` and
`02 - Summary-Cat` reporting.

**2. This has already happened once.** `CLAUDE.md` records Facility being
inserted as column C on 27 Nov 2026, shifting every column right and forcing
`dispatch_sync` from A–M to A–N with a `has_facility` check. Any change of this
kind needs the ops team told in advance, not discovered afterwards.

**3. Row matching must stay stable.** `dispatch_sync` matches existing rows on
Date + Customer + Delivery point + SKU + Variety and only updates them; new lines
are appended below the last row used in A–N. Nothing is moved or deleted, and a
line that leaves the indent keeps its row with Indent Qty 0. That behaviour
protects the human-typed columns on the same row and must be preserved exactly —
a migration that re-sorts or re-keys rows would detach every POD entry from its
line.

**4. Cross-team sign-off is a prerequisite, not a courtesy.** Nobody on the ops
team has been asked about this migration. They should be, with the specific ask:
*"your fill-rate formulas point at columns L, M and R — we need to agree those
will not move."*

## Structure

### Tabs (13)

`01 - Summary-Cux` · `02 - Summary-Cat` · **`Auto03-BLR_MTDispatch-Live`** ·
`Daily Activity` · `Sheet12` · `03 - BLR_MTDispatch/OBSELETE` ·
`Buffer Stock Dispatched` · `Grading details` · `inventory Details` ·
`Assets & POC List` · `Roster` · `Inward & Outward` · `Stock Take Report`

This is the ops team's whole operations workbook — rostering, assets, inventory,
stock takes. The app writes one tab of it. `03 - BLR_MTDispatch/OBSELETE` is a
superseded version of the same integration, so this has been reworked at least
once before.

### `Auto03-BLR_MTDispatch-Live` — 27 columns

**A–N, written by the app:**

| Col | Header |
|---|---|
| A | Date |
| B | City |
| C | Facility |
| D | Customer |
| E | Delivery point |
| F | Parent SKU |
| G | Customer SKU Name |
| H | Variety |
| I | Lot |
| J | Lot Size |
| K | Spec |
| L | Indent Qty (Cux Lots) |
| M | Cux PO Qty (Cux Lots) |
| N | Diff in Indent and PO |

**O–AA, typed by the ops team:**

| Col | Header |
|---|---|
| O | Dispatched Qty (Cux Lots) |
| P | Total Returns Qty (Cux Lots) (A=B+C+D) |
| Q | Physicaly Returned Qty (Cux Lots) (B) |
| R | Sampled Qty (Cux Lots) (C) |
| S | Missing Qty (Cux Lots) (D) |
| T | FF Qty (Cux Lots) |
| U | FF Entry In POD copy Chk |
| V | Verification of POD in DC done |
| W | POD Cross checked with Invoice and corrected status (Owner Aditya) |
| X | Custmer FF % [R / L] |
| Y | NC FF % [R / M] |
| Z | NC Return % |
| AA | Custmer Return % |

Columns O to W are a proof-of-delivery reconciliation process with a named owner
(Aditya). This is controlled operational work, not scratch space.

## Observations

**The app's internal warnings leak into their tracker.** Column K (`Spec`)
contains values such as `not in New tab (2Pc - Kiwi)` — the app's own
"mapping not done" marker. It is currently sitting in another team's reporting
as if it were data.

**Dates are text, formatted `24-Nov-26`.** Not ISO. A conversion point on any
import, and a sorting hazard in the sheet today.

**Sample rows show large indent-versus-PO gaps.** On 24 Nov, Bigbasket Kiwi 2Pc
was indent 1000 against PO 500, and Kiwi 3Pc indent 3000 against PO 500. Whether
that is normal for this customer is a question for the business, not a defect.

## Not verified

- The actual formulas in columns X–AA. The `[R / L]` and `[R / M]` references
  come from the header text, not from reading the cells. The dependency is
  near-certain but the exact expressions were not inspected.
- Whether `02 - Summary-Cat` is a pivot table or a formula range. `01 - Summary-Cux`
  is now confirmed as a pivot (see below); `02` was not re-checked but has the same
  header style.
- Row counts for any tab.
- The other eleven tabs beyond their names.
- Whether the live `dispatch_sheet_id` and `dispatch_sheet_gid` secrets still
  point at this sheet and tab.

## Confirmed since the first pass (2 Dec 2026)

- **`01 - Summary-Cux` is a pivot table over `Auto03-BLR_MTDispatch-Live`**, the tab
  the app writes. Its field names are `AVERAGE of Custmer FF % [R / L]` and
  `SUM of Dispatched Qty (Cux Lots)`, and it carries pivot subtotal rows
  ("Firstclub Total"). So the ops team's reporting layer sits directly on the
  columns the app appends to.

  What this means in practice: the app can keep appending rows safely — pivots
  extend over new rows in their source range. What is *not* safe is changing the
  **column layout** of the tab the app writes, or writing a different value type
  into a column a pivot aggregates. A pivot over a renamed or reordered column
  silently drops the field or reports zero. Nobody downstream gets an error.

  This is the **only confirmed instance** of the pattern in the estate. The first
  pass of the main-database audit flagged `Production_Tracking_2` as a second one;
  that was wrong — it is written by `core/processed2.py` and its formula-looking
  headers are a hardcoded Python list. One real instance is still enough to make
  the rule worth following: before changing the column layout of any tab the app
  shares with another team, check what is reading it.

## Open questions

1. Who on the ops team owns this workbook, and have they been told the app
   writes into it?
2. Are columns X–AA formulas referencing L, M and R, as the headers imply?
3. `01 - Summary-Cux` is answered. For `02 - Summary-Cat`: same question, and does
   anyone outside the ops team read either of them?
4. Should the app stop writing `not in New tab (...)` into column K?
5. Is `03 - BLR_MTDispatch/OBSELETE` safe to ignore, or does anything still
   read it?
