# Google Sheets monitoring

How the app measures its traffic to Google Sheets, and how to read the numbers.

This is **measurement only**. None of it changes what the app does, what users see, the hourly
e-mail, or anything written to a sheet.

## Why we measure this

We are deciding whether to move the app's data off Google Sheets (for example to Supabase). Before
that, nothing recorded how often Google refused or failed the app's requests, so there was no
evidence either way. These counters provide that evidence.

## Google's speed limit, in plain words

Google limits how often one app may read from or write to Google Sheets. The usual default is about
**60 requests per minute** for one app account (a service account). Opening a page, saving an indent
or uploading a PO each make a few requests. When too many land in the same minute, Google refuses
the extra ones with **HTTP 429 — "too many requests"**. That limit is the "quota".

Google can also answer **500, 502, 503 or 504 — "temporarily unavailable"** (a problem on Google's
side), and the network connection between the app and Google can **drop or time out**.

**Second account (17 Dec).** The limit is per service account. `core/accounts.py` sends the sheets listed in
the secret `account_2_sheets` (only `ops_*` and `prod_*`) through a second account (`gcp_service_account_json_2`),
always, never as a retry. Their requests are counted as `<name>@2` (e.g. `ops_del@2 40r/3w`) in the hourly
line and the Traffic_Log "Per sheet" / "Per tab" columns, and the hourly line ends with `account2=<names>`
(`account2=NO KEY (...)` when the key is missing: those sheets then use account 1). The 8 AM tab check reads
each sheet through the account that uses it, so a sheet not shared with account 2 shows there.

## The retry mechanism

Most of the app reaches Google through one function, `GoogleBackend._call()` in `core/sheets.py`
(called the **main** path below). For every request it:

1. Tries the request. If it works, done.
2. If Google says 429 or 500/502/503/504, or the connection drops or times out, it **waits and tries
   again**. The waits grow: **1, 2, 4, 8, 16 seconds**.
3. After **5 retries** (6 attempts, about 31 seconds of waiting) it **gives up** and the user sees:
   *"Google Sheets is busy (too many requests this minute). Nothing was lost; please try again in a
   minute."* (or the matching message for an outage / connection problem).

Errors where trying again cannot help are **not retried**: no permission (403), sheet not found
(404), bad request (400). They fail at once.

Two parts of the app reach Google **directly**, not through `_call()`:

| Part | File | Sheet | On a failure |
|---|---|---|---|
| **dispatch** | `core/dispatch_sync.py` | The city ops dispatch sheets (BLR, Mumbai, Chennai, Delhi) | **Retries like the main path** (15 Dec, `retried("dispatch", …)`): waits 1, 2, 4, 8, 16 s on 429 / 500-504 / a dropped connection. If it still fails, the sync reports `dispatch sheet: … error …` and the next save tries again. |
| **mapping** | `core/mapping_sheet.py` | New Mapping sheet | Fails at once (`counted("mapping", …)`). The app quietly uses the old masters (`mapping_fallback`). |

A mapping failure is a give-up after **1** attempt. A dispatch give-up comes after all 5 retries,
like the main path. Until 15 Dec the dispatch sync also gave up at once; from 12 to 15 Dec that was
where most give-ups landed, as the sync grew to four cities.

## Where the numbers appear

Every hourly run (`?hourly=run`, started by the GitHub Actions workflow *Hourly indent e-mail*) ends
its `HOURLY-RESULT` line with the counters, so they are in the **GitHub Actions run log**:

```
HOURLY-RESULT: sent … | dispatch sheet: ok: 3 updated, 0 added | quota_calls=332 quota_retry=6 quota_gaveup=1 quota_mapping_fallback=0 quota_calls_dispatch=14 quota_calls_mapping=6 quota_down_retry=0 quota_down_gaveup=0 quota_net_retry=0 quota_net_gaveup=0 quota_tabs=Indent_Lines:120r/18w;Indent_vs_PO:0r/36w;Map:Combination_1:3r/0w;Ops:PTP_Bangalore:4r/2w;(sheet_info):9r/0w
```

The line is built **after** the e-mail has been sent; it is never part of the e-mail.

## The fields

| Field | Counts | Notes |
|---|---|---|
| `quota_calls` | Requests on the **main** path. | Counted once per request, however many retries it needed. |
| `quota_retry` | **429** on the main path or the dispatch sync → the app waited and tried again. | One per retry. |
| `quota_gaveup` | **429** → the request did **not** happen. | Main path or dispatch after all retries, or mapping at once. |
| `quota_mapping_fallback` | The New Mapping sheet could not be read, **for any reason**, so the old masters were used. | A 429 there counts here **and** in `quota_gaveup`. |
| `quota_calls_dispatch` | Requests made by the dispatch sheet sync. | About 5–7 per sync; it runs after every save and on every hourly run. |
| `quota_calls_mapping` | Requests made reading the New Mapping sheet. | 3 per tab read (open the sheet, find the tab, read the values). Reads are cached. |
| `quota_down_retry` | **500 / 502 / 503 / 504** on the main path or the dispatch sync → waited and tried again. | Google's side, not our traffic. |
| `quota_down_gaveup` | **500 / 502 / 503 / 504** → the request did not happen. | Main path or dispatch after all retries, or mapping at once. |
| `quota_net_retry` | **Connection dropped or timed out** on the main path or the dispatch sync → waited and tried again. | Could be Streamlit's network, Google's, or in between. |
| `quota_net_gaveup` | **Connection dropped or timed out** → the request did not happen. | Main path or dispatch after all retries, or mapping at once. |

| `quota_tabs` | **Per tab** (9 Dec): requests to each tab, split into reads (`r`) and writes (`w`), busiest first. | See "Per-tab counts" below. |
| `quota_sheets` | **Per spreadsheet** (16 Dec): every request to each Google Sheet the app touches, reads (`r` = GET) and writes (`w`), busiest first, by the short names of `core/sheet_registry.py`. | See "Per-sheet counts" below. |

### Per-tab counts (`quota_tabs`)

`quota_tabs=Indent_Lines:120r/18w;Indent_vs_PO:0r/36w;…` lists every tab touched since the last
report, busiest first. Labels:

- Main sheet tabs by their own name (`Indent_Lines`, `Drafts`, `All_Cux_City` …).
- New Mapping tabs as `Map:<tab>` (`Map:Combination_1`, `Map:Parent`).
- The ops dispatch tabs as `Ops:<city>` (`Ops:PTP_Bangalore`, `Ops:PTP_Mumbai`): reads are the
  checks of what is already there, writes are the updates and colours.
- `(sheet_info)`: requests that belong to no one tab (opening a sheet, listing its tabs).
- Spaces in names become `_` so the field stays one word.

How to read it:

- A **write** is any request that changes a tab: append, cell update, full rewrite, delete,
  colour / format, a new tab or header. Rewriting a whole tab takes 2–4 requests.
- One **batched read** of several main-sheet tabs is one request to Google but counts one read for
  **each** tab in it, so the `r` numbers of the main sheet can add up to more than `quota_calls`.
- Same period and same reset as the other fields; nothing is written to any sheet.

Not counted anywhere (but still logged, see below): 403, 404, 400 and other errors that are never
retried.

### Retry vs gave up

- **Retry**: Google said no, the app waited a moment and asked again. If the next try works, nothing
  is lost and nobody notices.
- **Gave up**: the app stopped asking. That request **did not happen**. If a person was saving,
  they saw the "busy, try again" message and that click was not saved. If it was a background job,
  nobody saw anything and the next run tries again.

A request that gives up on the main path or in the dispatch sync has already used all 5 retries, so one `quota_gaveup` comes
with up to 5 `quota_retry`.

### Total requests to Google

```
total = quota_calls + quota_calls_dispatch + quota_calls_mapping
```

`quota_calls` keeps its original meaning (main path only) so that reports from before and after
these fields were added can be compared.

### Per-sheet counts (`quota_sheets`)

`quota_sheets=main:120r/30w;ops_blr:8r/4w;prod_mum:2r/3w;…` counts **every** request the app sent to
Google Sheets since the last report, per spreadsheet. It is counted at the one place all of them pass,
gspread's `HTTPClient.request` (`sheets._install_sheet_counter`), so the main path, the dispatch sync,
New Mapping, the production masters (`core/auto_sheet.py`) and Avo Monitoring (`core/avo.py`) are all in it,
including the last two, which no other counter sees. Each retry is its own request, as Google counts it. A
sheet that is not in the register shows as `unlisted:<first 6 of its ID>`; add it to the register.

### The 10-minute Traffic_Log (16 Dec)

The counters above live in the app's memory, so a reboot wipes them, and the hourly line only covers
8 AM-2 PM. So every request is also noted by `core/traffic_log.py` (from the same gspread hook), and every
10 minutes a background thread appends **one row** to the tab `Traffic_Log` of the sheet "MT Indent - Traffic
Log" (secret `traffic_log_sheet_id`; register name `traffic`; the trial copy writes nothing unless the secret
is set). A reboot loses at most the last 10 minutes.

The first columns are the **Run log of the "Google Sheets traffic log" doc**, so a row compares one to one
with an hourly run; the columns after them are new.

| Column | Meaning |
|---|---|
| Window start / end (IST) | The 10 minutes the row covers. Longer when an earlier row could not be written (its counts are carried, never lost). |
| App / App started | live or trial; when this server process started: a new value = a reboot or restart. |
| Main / Dispatch / Mapping requests, Total, 429 retries, 429 gave up, Mapping fallback, Outage and Network retry / gave up | As in the doc's Run log and the hourly line (`quota_calls`, `quota_calls_dispatch`, `quota_calls_mapping`, `quota_retry`, …), for these 10 minutes. Not wiped by the hourly reset. |
| All reads / All writes | Every request to every sheet (GET = read), retries included, as Google counts them: also the production masters and Avo, which the columns before do not see. |
| Refused by Google (429) | Requests Google answered "too many requests". |
| Peak minute, Requests in peak minute | The busiest minute of the window and its total. |
| Peak reads/min, Peak writes/min | The most reads (and writes) in any one minute: compare with Google's 60 a minute per account. |
| Per sheet / Per tab | `main 73r/20w; …` and `Indent_Lines · main 66r/0w; …`, busiest first (`(sheet info)` = tab list, `(changes)` = formatting / structure). |
| Active users (col. W, 17 Dec) | Different people who opened any page in the window (signed in; a count, no names). Blank on rows written before 17 Dec. |
| Memory (MB), Peak memory (MB) (col. X, Y, 17 Dec) | The app server's memory when the row is written, and the most it has used since it started (Linux `VmRSS` / `VmHWM`; no Google request). **Reading a restart:** a new *App started* right after rows where Peak memory climbed = the app ran out of memory on Streamlit Cloud; a restart with memory flat = a reboot by hand, a redeploy or the platform. Blank on older rows. |

Cost: ~144 appends a day (≈0.1 a minute) on the same service account; users never wait for it. Rows older than
30 days are trimmed once a day.

### Memory_Detail: what holds the app's memory (22 Dec)

One row every 10 minutes in the tab `Memory_Detail` of the same sheet (`core/memory_probe.py`, written by the
Traffic_Log writer; the tab is made on the first write). Counts and sizes only, no names. Measuring sends no
Google request; writing the row is one append (~144 a day). Streamlit Cloud's limit is 2.7 GB per app (22 Dec).

| Column | What a steady climb means |
|---|---|
| Memory (MB), Peak memory (MB) | As on Traffic_Log. |
| Sessions kept / connected | Kept far above connected, and climbing: closed browser sessions are not released. |
| Session data, all / Biggest session (MB) | Tables, texts and files held by sessions. At most 5,000 objects are looked at per session, and objects of other kinds count for their shell only: a lower bound. |
| Uploaded files (MB) | Files kept by the upload boxes. |
| cache_data (MB), entries, Biggest caches | st.cache_data by function name, `MB · entries`. |
| cache_resource entries | A count: Streamlit does not give its size cheaply. |
| Masters in memory (MB) | The master data kept for a fast sign-in. |
| Python objects (thousand), Threads | Objects or background threads that pile up. |
| malloc in use / free but held (MB) | "Free but held" climbing = memory the app is done with but the system did not get back (fragmentation), not our data. |
| Not measured | Figures that could not be read (e.g. changed in a new Streamlit version); the rest of the row is still right. |

### Page_Timing: how long each page takes (17 Dec)

`app.py` times every full run of a page (a menu click, a button, a refresh) from the top of `app.py` to the end of
the page (`core/page_timing.py`). During that run the time spent on Google requests, and the waits before a retry
after "too many requests", are added up for that run only (background jobs are not counted). Nothing is written
per click: the numbers are kept in memory and the Traffic_Log writer appends **one row per page opened** in those
10 minutes to the tab `Page_Timing` of the same sheet, in one append. A reboot loses at most the last 10 minutes.

| Column | Meaning |
|---|---|
| Page | Menu title · address. |
| Opens | Full runs of the page in the window (a fragment rerunning on its own is not counted). |
| Avg seconds / Slowest seconds / Slowest at | Server time for the run. The browser's own drawing time is not included. |
| Avg waiting for Google (s) | Requests + retry waits during the run. High = Google (or the 60-a-minute limit) is the cause. |
| Avg app work (s) | The rest: the app's own work (menu, calculations, building the page). High = the page itself is heavy. |
| Google requests per open | Requests sent by the run; near 0 = served from the app's memory. |
| Cut short | Runs ended early by a page switch or a rerun (their time still counts). |
| Users (col. M, 17 Dec) | Different people who opened the page in the window. A count only. |
| By role (opens · avg s) (col. N, 17 Dec) | Per role (Sales, Warehouse, Owner, Creator, Avo only): opens and their average seconds, slowest role first, e.g. `Owner 5 · 3.9 s; Sales 8 · 1.1 s`. A role with one person describes that person. |

Cost: about one extra append every 10 minutes; users never wait for it.

**New columns go at the end (17 Dec).** Users, By role (Page_Timing M, N) and Active users (Traffic_Log W) were
added to the right of the existing columns. On its first write after the deploy the app reads each tab's header
row and, only when it is the start of the expected header (nothing changed by hand), widens the tab and writes the
missing headings into the next empty cells (`traffic_log.ensure_head`). Rows already written are not touched: they
are blank under the new headings. No column moves, so filters, formats and formulas keep working. Add any future
column the same way: at the end of `HEAD`.

#### Reading the Page_Timing rows

- **The window starts at the first page opened**, not on the 10-minute mark: a row reading 21:09 → 21:10 means
  the first page after the last row (here, after a reboot) was opened at 21:09. It always ends on the 10-minute mark.
- **"Start"** is not a real page: it is the invisible landing step when someone opens the app's bare address
  (`/`), which only sends them on to their first page (Dashboard for most people). It is always **cut short = 1
  per open** (it ends by switching page), and it is quick. Opening the app costs **Start + the first page**.
  Other "cut short" runs are pages left by a page switch or a button that reruns the page: their time still counts.
- **Right after a reboot or a redeploy, pages are slower**: the app's memory is empty, so the first opens fetch
  everything from Google (indents are kept 1 minute, master data 5 minutes). Judge a page on normal-hour rows,
  not on the first rows after "App started" changes on Traffic_Log.
- **Use the split to find the cause:**
  - *Waiting for Google* high (and *Google requests per open* above 0): Google, or the 60-a-minute limit, is the
    cause. Check Traffic_Log's "Refused by Google (429)" for the same window.
  - *Waiting for Google* near 0 with *Google requests per open* near 0 but *App work* high: the page was served
    from memory and the page itself is heavy (its calculations or how much it draws). That is a code change.
  - *Slowest seconds* far above *Avg seconds*: one slow open (often a 429 retry wait); look at *Slowest at* and that
    minute on Traffic_Log.
- Few *Opens* (1-2) say little; compare the same page over several windows or a whole morning.
- **Users and By role**: *Opens* 20 with *Users* 1 is one person clicking; *Users* 20 is what everyone sees. A page
  slow for one role only (e.g. Owners, who see every city) is a different fix from a page slow for everyone. Read a
  slow window together with Traffic_Log's *Active users*: many people on at once share one server and one Google
  allowance, so every page slows down a little.
- The times are the server's: the browser needs a little longer to draw the page (about 0.1-0.5 s more).

**Worked example** (first rows on live, 16 Dec 2026, a minute after a reboot; before the Users / By role columns):

| Page | Opens | Avg s | Slowest s | Waiting for Google (s) | App work (s) | Google requests per open | Cut short |
|---|---|---|---|---|---|---|---|
| Dashboard · /dashboard | 2 | 2.31 | 2.73 | 0.92 | 1.39 | 1.5 | 0 |
| Start | 1 | 0.34 | 0.34 | 0.27 | 0.07 | 1 | 1 |

Reading: opening the app took about 2.6 s (Start 0.3 + Dashboard 2.3). Of the Dashboard's 2.3 s, about 40 % was
fetching from Google, which is expected right after a reboot (empty memory, 1-2 requests per open), and about 60 %
(1.4 s) was the Dashboard's own work (menu, sign-in check, boxes per customer). On normal-hour rows the Google part
should fall towards 0 on most opens; if the app work stays around 1.4 s, the Dashboard's own calculation is the
part to slim. Start being cut short is normal.

### The daily tab check (`tabs:`)

Once a day, at the first `?hourly=run` (30 Dec: about 11 AM; once per day per app process), the result line gets
`tabs: all present (12 sheets)` or `tabs: MISSING prod_hyd:"Auto" | cannot open ops_mum (403)`: the tabs the app
needs (`sheet_registry.NEEDS` + each city's dispatch / production tab from the settings; a dispatch tab counts
as present by its gid even after a rename) and the sheets it cannot open. It also adds
`NOT IN REGISTER: ops_pun 1AbCdE (setting); 1XyZab (used)` for a sheet that a **secret** adds or moves (no code
change, so the push check cannot see it) or that the app sent requests to without it being registered; such a
sheet is counted as `unlisted:<first 6>` in `quota_sheets` and the Traffic_Log until it is registered. Cost: one small metadata read per
sheet (tab names only), about 12 reads a day.

### The sheet register and the push check

`core/sheet_registry.py` lists every spreadsheet (short name, default ID, what it is). `tests/test_sheet_registry.py`
(GitHub App checks, every push and PR) fails when the code names a sheet ID that is not registered, a
registered sheet has no row in `docs/sheets/sheet-inventory.md`, or code calls the Sheets API around gspread.

## Which period a report covers

The counters live in the running app and **reset to 0 each time they are reported**. They also reset
when the app restarts, sleeps, wakes up or is redeployed. So one report covers the time since the
previous hourly run **or** since the app last started, whichever is later. It includes the sheet
requests made by the hourly run itself (the e-mail and the dispatch sync).

## The log lines (Streamlit server log)

Each retry and give-up also writes one line to the **Streamlit server log**: share.streamlit.io →
the app → **Manage app** → search for `[sheets]`. These lines are not in the Actions log.

```
[sheets] retry code=429 attempt=1 op=values_batch_get src=main
[sheets] gaveup code=429 attempts=6 op=append_rows src=main
[sheets] retry code=503 attempt=2 op=batch_update src=main
[sheets] gaveup code=None attempts=1 op=get src=dispatch
[sheets] mapping_fallback tab=Combination 1 err=APIError
```

| Part | Meaning |
|---|---|
| `retry` / `gaveup` / `mapping_fallback` | What happened. |
| `code=` | Google's answer: 429 = too many requests, 500–504 = temporarily unavailable, other numbers = not retried (403, 404 …), `None` = connection dropped or timed out. |
| `attempt=` / `attempts=` | Which retry this was / how many tries before giving up. |
| `op=` | The kind of request (for example `values_batch_get` = read, `append_rows` / `batch_update` = write, `get` / `get_all_values` = read). |
| `src=` | Which part of the app: `main`, `dispatch` or `mapping`. |
| `tab=` / `err=` | For `mapping_fallback`: the New Mapping tab and the kind of error. |

Successful requests are counted but not logged (that would be hundreds of lines an hour).

## Keeping the workflow green

`scripts/wake_and_send.py` marks a run as failed when the `HOURLY-RESULT` line contains `failed` or
` error `. The field names above avoid both words. A test checks this; keep it that way when adding
fields.

## Code

- `core/sheets.py`: `QUOTA_STATS`, `_log`, `_kind`, `_note`, `counted`, `quota_report`, and the
  counting inside `GoogleBackend._call`.
- `core/dispatch_sync.py`: each direct Google request goes through `retried("dispatch", …)`
  (counts once, retries like `_call()`, then passes the same error on).
- `core/mapping_sheet.py`: each direct Google request goes through `counted("mapping", …)`, which passes the result or the same error on
  unchanged.
- `app.py`: the `?hourly=run` handler adds `quota_report()` to the `HOURLY-RESULT` line.
- `core/sheets.py`: `SHEET_STATS`, `_count_sheet`, `_install_sheet_counter`, `sheet_report` (per sheet, 16 Dec).
- `core/traffic_log.py`: `note`, `tab_of`, `row`, `start` (the 10-minute writer); fed by `sheets._log_traffic`.
- `core/page_timing.py`: `begin` / `end` (called by `app.py`), `add_google` (fed by the same gspread hook and `sheets._wait`), `rows` (written by the Traffic_Log writer to `Page_Timing`), `take_active` (Active users on Traffic_Log). `traffic_log.ensure_head` adds new headings at the end of an existing tab.
- `core/sheet_registry.py`: `SHEETS`, `NEEDS`, `label`, `check_tabs`, `daily_tab_check`; `app.py` adds the
  `tabs:` part to the line at the first run of the day.
- Tests: `tests/test_google_backend.py` (the `quota` tests), `tests/test_sheet_registry.py` (register, push
  check, per-sheet counts, tab check).

**Sign-in timing (18 Dec).** The sign-in stops before a page runs, so Page_Timing never saw it. It now has rows
whose Page starts with `Sign-in ·`: `waiting for the browser` (the white "Signing in…" screen), `saved sign-in
checked` (checking the saved sign-in against Access and restoring the draft), `form shown`, `PIN checked`, and two
totals per person, `saved sign-in, until first page` and `after PIN, until first page` (typing time not counted).
A row ending `(just after restart)` comes from the first 3 minutes after the app started. Still not measured:
Streamlit Cloud waking a sleeping app before app.py runs, and the browser drawing the page.
