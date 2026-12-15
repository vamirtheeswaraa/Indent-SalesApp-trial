# Sheet audits

What is actually *in* the Google Sheets the app depends on, as opposed to what
`core/schema.py` declares. Written for the Sheets-to-Supabase decision, but useful
independently: the app's behaviour depends on these sheets matching the code's
expectations, and nothing checks that today.

**Read the Constraints section of each file before changing anything that touches
that sheet.** Those are the facts an implementation has to respect.

## The three sheets

| Sheet | ID | Role | Audit |
|---|---|---|---|
| Main database | `1cxOtb4Q…UoTuA` | The app's database — reads and writes. 34 tabs; `schema.TABS` declares 30 | `main-database.md` — 2 Dec 2026 |
| New Mapping | `1A2zerkNL…G54-nM` | Master data, **read-only** to the app. 23 tabs; the app reads 2 | `mapping-sheet.md` — 2 Dec 2026 |
| BLR FF Ops Tracker | `12Zc6-C19…m5eVTk` | **Another team's workbook.** The app writes columns A–N of one tab | `ops-tracker.md` — 2 Dec 2026 |

These sit alongside `docs/sheets-monitoring.md`, which documents the quota
counters and log lines. That file explains what the app *does*; these explain what
the sheets *are*.

The main sheet's ID comes from `.streamlit/secrets.toml.example` and `CLAUDE.md`,
not from code — the live `sheet_id` is a Streamlit secret with no default, so
confirm it matches before relying on it. The other two are hardcoded defaults in
`core/mapping_sheet.py` and `core/dispatch_sync.py` and can also be overridden by
secrets.

## Freshness: read this before using these files

**All three audits were run on 2 December 2026, 16:30 IST, against commit `e025edd`.**

Each file repeats that stamp in its own header. Check it before you rely on
anything in it.

These sheets are edited every day by people who never see this repo, and the app
ships several times a week. An audit is a photograph. A migration plan built on a
stale photograph is **worse than one built on no audit at all**, because it carries
false confidence into a cutover — the tab list looks authoritative, the column list
looks checked, and nobody thinks to re-ask.

**The rule, for anyone planning or reviewing a migration:**

1. Compare each file's stamp against today, and its commit against
   `git rev-parse --short HEAD`.
2. If either has moved, **re-run the audit before the plan is written** — not
   afterwards, and not "we'll verify during implementation". The method is below
   under "Re-running an audit": read-only, about twenty minutes for all three
   sheets.
3. If you cannot re-run it, say so explicitly in the plan and mark every schema
   claim as unconfirmed. Do not present a stale tab list as a verified one.

This is not hypothetical. The first pass of these audits ran against a checkout 28
commits behind `main`, and three of its findings were wrong as a direct result: it
reported four declared tabs as undeclared, a shipped column as undocumented drift,
and an app-written tab as a hand-built formula report. Those corrections are
recorded in `main-database.md` rather than quietly removed, as a worked example of
this exact failure.

## The findings that cross all three sheets

1. **Volume is not the argument.** Measured, not estimated: the app's own data is
   roughly 1,750 rows across its three largest tabs. `Combination 1` — which the app
   only reads, in a sheet it does not own — is 4,862 rows. The `Live Inventory`
   feed, which the app does not touch at all, is 1,383 rows x 47 columns. If the
   migration is to be justified, it has to rest on schema discipline, concurrency,
   or the structural fragility below.

2. **Migration as scoped does not remove the Sheets dependency.** The app's largest
   read is in a sheet another team owns, which this migration does not touch
   (`mapping-sheet.md`, constraint 1). The largest *write* against the main sheet
   appears to be an external inventory feed that is not the app's at all
   (`main-database.md`, constraint 1). Both need an explicit decision rather than an
   assumption.

3. **Spreadsheet structure carries meaning that a table does not have.** Tab names,
   column headers, row order and blank rows all act as data in the variety logic
   (`main-database.md`, constraint 2). Multi-value cells and wildcard sentinels run
   through both master sheets. A loader that normalises on the way in changes
   meaning without failing.

4. **Someone else's reporting layer can sit on the columns the app writes.** One
   confirmed instance: `01 - Summary-Cux` is a pivot over the ops tracker tab the
   app appends to. Appending rows is safe; changing column layout is not, and the
   failure is silent. Check before reshaping any shared tab — but note this was
   confirmed once, not twice, and the second suspected case turned out to be the
   app's own output.

5. **Two integrity problems will stop an import, and both are fixable now.**
   `PO_Freeze` has 13 rows pointing at indents that no longer exist, so a foreign
   key rejects them at load time. `Combination 1` has no natural key — the same six
   business columns repeat up to six times — so any composite primary key drawn
   from them either fails or silently drops rows. Each sheet's **Data integrity**
   section has the detail. Decide what to do about both before a schema is written,
   not during the cutover window.

## Access

As of 2 Dec 2026 all three sheets are readable from
`<auditor e-mail>`. Viewer is sufficient for an audit.

The service account the app uses has **Editor** on the main sheet and the ops
tracker, and **Viewer** on the New Mapping sheet.

## File shape

Each audit follows the same structure so they stay comparable:

1. **Header** — sheet ID, who audited it, when, by what method, against which commit
2. **Constraints for the migration** — the actionable findings, first
3. **Structure** — tabs and columns as they actually are
4. **Observations** — data quality, oddities, things that will break an import
5. **Not verified** — what this audit did *not* establish
6. **Open questions** — what needs a human answer

Section 5 is not optional. An audit that does not say what it missed invites the
reader to assume it covered everything. In particular, none of these audits read a
single formula: `gviz` returns computed values, and the edit view was deliberately
not opened.

## Re-running an audit

Point-in-time. Re-audit when the sheet's structure changes, when `schema.py`
changes, and before any cutover. Update the file in place and change the date and
commit in its header rather than adding a second file.

Read-only methods only. `/preview` renders a workbook without an edit toolbar, and
the `gviz/tq` query endpoint returns data over a plain GET:

```
https://docs.google.com/spreadsheets/u/<n>/d/<id>/preview
https://docs.google.com/spreadsheets/u/<n>/d/<id>/gviz/tq?tqx=out:html&sheet=<tab>&tq=select+*+limit+1
https://docs.google.com/spreadsheets/u/<n>/d/<id>/gviz/tq?tqx=out:html&sheet=<tab>&tq=select+count(A)
```

Neither endpoint can modify the sheet. Avoid the edit view.

Three practical notes:

- Exclude `PIN_Hash` (Access), `payload_json` (Drafts), `Push_Keys.Value` and
  `Push_Subs.Endpoint/P256dh/Auth` by selecting columns explicitly. Those are
  credentials.
- `select count(A)` counts non-empty cells, so it cannot see blank rows. Where
  blank rows are meaningful — as they are in `All Cux City` — this method cannot
  measure them.
- `limit 0` returns a table with no readable text. Use `limit 1` for headers.
