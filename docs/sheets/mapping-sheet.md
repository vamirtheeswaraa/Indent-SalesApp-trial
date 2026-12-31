# New Mapping sheet

| | |
|---|---|
| Sheet ID | `1A2zerkNL46XIlJwaBH2kL5TcaT04b_nfk4TVKG54-nM` |
| Title | "New Mapping" |
| Role | The team's country / variety / spec / box-kg master. **Read-only to the app** — the service account has Viewer. |
| Audited | **2 December 2026, 16:30 IST**, read-only (`/preview` + `gviz/tq` GETs). No cell changed. |
| Code baseline | Commit `e025edd`, 2 December 2026 |
| Tabs | 23 present; the app reads **2** |
| Read by | `core/mapping_sheet.py` (default ID hardcoded there, overridable by the `mapping_sheet_id` secret) |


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

### 1. This sheet is not the app's to migrate

Another team owns it and edits it daily. The app has Viewer and reads two tabs.
Moving the app's own tabs to Postgres does not move this one.

So **"no more Google Sheets dependency" is not an outcome this migration can
deliver** as currently scoped. After cutover the app still needs the Sheets API,
still needs the service account, and still carries the 429 risk — for its single
largest read. Either that is accepted explicitly, or this master is imported too,
and importing it means taking on the job of keeping it in step with a sheet another
team changes without telling anyone.

Settle this before approval, because it changes what the project is for.

### 2. The app reads 2 of 23 tabs, and two of them are named almost the same thing

```
Parent · Parent Count-wise · Customer · New SKU Request · Zepto · Sheet16
Combination · Combination 1 · Review · Sheet1
Apple · Mandarin · Kiwi · Blueberry · Grapes · Avocado · Dragon Fruit
Grapefruit · Lemon · Longan · Orange · Pear · Plum
```

`core/mapping_sheet.py:24` reads exactly two: `Combination 1` and `Parent`.

There is a `Combination` tab **and** a `Combination 1` tab, and a `Parent` tab next
to a `Parent Count-wise`. Anyone tidying up, renaming or consolidating those pairs
takes a feature down. The other 21 tabs are the team's working area; thirteen are
per-fruit tabs that look like the source material the two read tabs are assembled
from.

### 3. The fallback is counted, but the user still sees nothing

`core/mapping_sheet.py`, around line 139:

```python
    ws = client.open_by_key(sheet_id()).worksheet(tab)
    vals = ws.get_all_values()
except Exception:  # (not shared / renamed / quota): pages fall back to the old masters
    return pd.DataFrame()
```

This path bypasses `_call()`, so there is no retry and no `_friendly()` message. It
catches everything. The empty DataFrame is then cached by
`@st.cache_data(ttl=config.master_cache_seconds())` — 300 seconds by default.

**Partly addressed already.** The monitoring shipped in `7f81edc` counts this as
`quota_mapping_fallback` and logs `tab=` and `err=`, and `docs/sheets-monitoring.md`
documents it. So it is no longer invisible to whoever reads the logs. Credit where
due — that closes the detection half.

What remains: "the tab was renamed", "the service account lost Viewer", "we hit
429" and "there is genuinely no data" still produce the *same behaviour*. The
pre-production and batching pages fall back to the old masters, for five minutes at
a time, with nothing on screen to say so. A counter in a log is not a message to
the person looking at a wrong number.

Worth a small PR of its own, independent of the migration: route through `_call()`
so a 429 gets its retry and its message, distinguish permission and not-found from
empty, and do not cache a failure as though it were a result. Combined with
constraint 2 — a sheet the app does not own, 21 tabs other people edit, two pairs
of near-identical tab names — this remains the most likely quiet failure in the
system.

### 4. `Combination 1` is the largest dataset the app reads

**4,862 rows x 15 columns**, read whole via `get_all_values()` and cached for 300
seconds. Larger than every tab in the app's own database put together.

`docs/sheets-monitoring.md` notes this costs 3 requests per tab read. The cost is
not the call count; it is that the app's heaviest read is against data it does not
own and cannot validate.

### 5. Matching is fuzzy, and it is business logic

The sheet writes customers the warehouse way — `Zepto (KWPL)`,
`Swiggy - Moksh Enterprises (MOKS)`, `Hyperpure CC-PACK-HUSKUR1` — and SKU names
the customer's way (`Apple Queen Imported - 2 pcs`). The app has `Zepto`, `Swiggy`,
`Zomato` and its own names (`2PC - Apple Queen Imported`).

`mapping_sheet.py` bridges that with a regex table for customers and a two-pass SKU
match: first the same name with case and spaces ignored, then the same pack and the
same words with `BH` / `Imported` / `Pcs` and similar stop-words dropped, taking one
clear best. Matching is scoped to city + customer and never crosses customers.

**This is business logic, not plumbing.** It must survive the migration unchanged,
and it needs tests pinning current behaviour before anyone touches the storage
underneath it. If the master is imported to Postgres, the temptation will be to
clean up the names on the way in — which would quietly change which SKU maps to
which.

### 6. Multi-value and wildcard cells throughout

| Column | Example value |
|---|---|
| `Customer Spec` | `110, 113, 120, 125` |
| `Country Spec` | `100c, 113c, 125c, 138c` |
| `Customer Country` | `Any country` |

Comma-joined lists in single cells, plus a wildcard sentinel. A text column
preserves all three; a normalised schema has to decide what each means, and
`Any country` has to keep behaving as a wildcard rather than becoming a country
called "Any country".

### 7. A column header documents a join in prose

`Combination 1` has a column headed **`Variety (Parent tab)`** — the header
explains its own relationship to the other tab, and that is the only documentation
of that relationship anywhere.

---

## Structure

### `Combination 1` — 4,862 rows, 15 columns

```
City · Customer · Code · Parent SKU · SKU Name · Customer SKU Name · Packaging
Customer Variety · Customer Spec · Customer Country · Country
Variety (Parent tab) · Country Spec · Origin Lot · Note
```

One row per customer SKU x country x variety/grade. Example: PTP Ahmedabad /
Zepto (KWPL) / 175415 / Apple / "Apple Green Imported (Granny Smith) - 2 pcs" /
"2Pc - Apple Green Imported (Granny Smith)" / "2 pcs (280 - 330 g)" / Granny Smith /
"110, 113, 120, 125" / Any country / Italy / Granny Smith /
"100c, 113c, 125c, 138c" / 18 kg.

| Column | Populated |
|---|---|
| `City` | 4,862 |
| `Country` | 4,862 |
| `Code` | 3,082 — **1,780 blank** |
| `Note` | 1,250 |

The 1,780 blank `Code` values are the thing to ask about. If `Code` is the
customer's item code, a third of the master has none.

### `Parent` — 103 rows, 5 columns

```
Parent SKU · Variety · Origin · Spec · Origin Lot
```

| Column | Populated |
|---|---|
| `Parent SKU`, `Variety`, `Origin` | 103 |
| `Spec` | 101 |
| `Origin Lot` | 100 |

The fallback when a customer SKU is not yet in `Combination 1`. Two to three rows
are incomplete.

---

## Observations

The app reads this sheet on the pre-production and batching paths, taking
countries, grades, counts and box kg from `Combination 1` and falling back to
`Parent`. `core/preprod.py:164` adds a third fallback to `Mapping Whole` in the
main database — so spec resolution spans **two spreadsheets and three tabs**, with
a defined precedence order. That chain is the part of the system most likely to
produce a wrong answer rather than an error, and it deserves a diagram of its own.

---

## Data integrity (checked 2 Dec 2026, 16:45 IST)

### `Combination 1` has no natural key

This is the finding that should shape any import of this master.

| Grouping | Maximum rows sharing one key |
|---|---|
| City + Customer + Customer SKU Name + Country | **20** |
| …plus Variety (Parent tab) + Country Spec | **6** |

Twenty rows for `PTP Bangalore / Reliance / 17.5Kg Box - Apple Gala Exf M Nz /
NewZealand` is expected — one per variety and grade, which is what the sheet is
for. **Six rows identical on all six business columns is not.** For example
`PTP Bangalore / Zepto (KWPL) / 250gm - Bloom Grapes Red globe / China / Red Globe
/ "22mm+, 24mm+, 26mm+, 28mm+"` appears six times, differing only in columns that
do not identify the row.

Three consequences:

1. **No composite primary key drawn from the business columns will hold.** An
   import that declares one fails; an import that uses `ON CONFLICT DO NOTHING`
   silently drops rows and nobody notices which.
2. **The fuzzy matcher is choosing among genuine duplicates on the normal path**,
   not in a rare edge case. `mapping_sheet.py` narrows to city + customer and then
   takes "one clear best"; in this data that means picking one of up to twenty
   candidates, several of which may be indistinguishable. Whatever order
   `get_all_values()` returns is currently part of the answer.
3. **Row order is load-bearing here too**, for the same reason as `All Cux City` in
   the main sheet. An import that reorders rows can change which spec the app
   resolves, without any error.

If this master is imported, it needs a surrogate key plus an explicit, tested
tie-break rule — and the current behaviour should be pinned by tests *before* the
storage underneath it changes, so a behaviour change is visible rather than
inferred.

### Column fill

`City` and `Country` on all 4,862 rows. `Code` on 3,082 — **1,780 blank**, roughly
a third of the master. `Note` on 1,250. None of these can be `NOT NULL`.

---

## Not verified

- **The 21 tabs the app does not read**, beyond their names.
- **Whether the 13 fruit tabs feed `Combination 1` by formula.** The structure
  suggests it; `gviz` returns values, and the edit view was not opened.
- **Whether the live `mapping_sheet_id` secret still points here.** The ID above is
  the hardcoded default in `core/mapping_sheet.py:23`.
- **Whether the duplicate rows differ in the columns not grouped on** (`Code`,
  `Packaging`, `Customer Variety`, `Customer Spec`, `Origin Lot`, `Note`), or are
  exact copies. The duplication itself is confirmed — see Data integrity above —
  but not what, if anything, distinguishes the copies.
- **`Parent` tab duplicate keys.** Not checked.
- **Whether the service account still has Viewer.** Not testable read-only from a
  human account.
- **How often this sheet changes.** No modification history was read.

---

## Open questions

1. Who owns this sheet, and do they know an application reads `Combination 1` and
   `Parent` by exact name?
2. Can those two tabs be renamed or reorganised safely — and if not, who needs to be
   told?
3. Are the 1,780 blank `Code` values expected, or a gap in the master?
4. **Are the duplicate `Combination 1` rows intentional?** If two rows are identical
   on city, customer, SKU, country, variety and spec, which one is correct — and
   does the team know the app is picking between them?
5. Does the migration intend to import this master into Supabase, or keep reading it
   from Sheets? The answer changes the scope of the project.
6. What is the difference between `Combination` and `Combination 1`, and between
   `Parent` and `Parent Count-wise`?
