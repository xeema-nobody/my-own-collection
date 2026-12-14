# Step 14 manual daily update + alert digest, Step 15 official grading population

**Status:** Step 14 built 2026-12-06 (14A-14D, verified by tests; see decisions.md for deviations). Step 15 not started (15A research next). Decisions: `decisions.md` "Manual daily update, alert digest, official pop (Steps 14-15)".
**Order:** 14 first (small, it is today's pain), then 15A (research, report to the user), then 15B-15D (build). Each sub-step is its own commit on `main`.

## 1. Feedback (user, 2026-12-06)

1. "About the population of the graded cards, I think we're doing it wrong. Where are we getting the data from? We should somehow get it from PSA, ACE, BGS, etc."
2. "I got too many alerts today (67). How does this work? Is there a process in the background? I think it's better to have something manual for it, to avoid using too many processes for something like this, and the price checks can be once per day or something like that."

## 2. Analysis

### 2.1 Alerts: why 67 at once

Findings from the code (2026-12-06):

- `SCHEDULER_ENABLED` defaults to `false` (`app/config.py`). Unless the user set it in `.env` (not read, secret), **no background process is running**. The 67 events came from a run the user triggered (a "Fetch all prices" / refresh / snapshot, about 2 h before the screenshot). If the scheduler is on, the daily 04:00 / 04:30 / 06:00 tasks do the same.
- Every price fetch, refresh and snapshot ends with an alert evaluation (`snapshots.py:62-65`, `price_fetch.py:296`). That evaluation includes `reprice.evaluate`, which writes **one inbox event per item**:
  - `sold_comp`: one per new sold comp of the same card and grade since listing, up to `COMPS_PER_STACK = 5` per listed stack, dedupe key `sold:<item>:<comp id>`. With N listed stacks the first run after listing a batch gives up to 5N events.
  - `reprice` (market >= `REPRICE_THRESHOLD_PCT` = 5 % away from the asking price): one per stack, platform and **day** (`reprice:<item>:<platform>:<day>`), so the same stack alerts again every day while the gap exists.
  - Screenshot: 5 `sold elsewhere` + many `market X % below your asking`, 67 unread, no rules defined. All 67 are reprice / sold_comp events, not user rules.
- User rules (`alerts.evaluate`) are not the problem: they fire once per crossing and re-arm.
- Cost of "background": the scheduler itself is cheap, the fetch (Chrome through the host fetcher) is the heavy part. The user wants it manual.

Root cause: per-item events, evaluated after every fetch, repeated daily. The inbox is the wrong place for a list; the Reprice page already is that list.

### 2.2 Population: PriceCharting is a copy, not the source

Step 13 reads `VGPC.pop_data` from the PriceCharting page. Limits already documented: third-party copy, per print not per variant, BGS key never seen (one fixture), array order checked only against PriceCharting's own chart, never against psacard.com/pop. The user wants the graders' own numbers.

What is known per grader (details `grading-cert-pages.md`):

| Grader | Official pop report | Reachable how | Notes |
| ------ | ------------------- | ------------- | ----- |
| PSA | `psacard.com/pop/tcg-cards/<year>/<set>/<id>` (one page per set, a row per card with grades 1-10 columns); census updated monthly | Cloudflare: **host fetcher (real Chrome) only**, never httpx. Public API needs a token, is per cert (not a per-card pop) | Priority 1. Also the one the user cares about |
| BGS (Beckett) | `beckett.com/grading/pop-report` | Cloudflare 403 for plain requests: fetcher only; Next.js client-rendered, wait for content | Priority 2. Per-card pop with Pristine / Black Label split possible |
| CGC | `cgccards.com/population-report` | unknown: **check** if a plain GET works (CGC pages are usually server-rendered) | Priority 3 |
| ACE | `acegrading.com` (cert page has a pop block, server-rendered, no wall) | cert page only known; a per-card pop report page is **unknown** | Research only |
| SGC | `gosgc.com/population-report` | unknown | Research only |

No grader exposes a clean public per-card pop API. The practical route is: one set report page per grader and set, read through the fetcher, matched to our cards by card number + name. It is manual, slow, fragile when a site changes. Therefore the official pop is an **override** of the PriceCharting number, never a requirement.

## 3. Changes to make

### 3.1 Step 14: manual daily update + alert digest

**14A One "Daily update" action replaces the background work**
- New job type `daily_update` (`services/system/daily_update.py`) running in order: tracked price refresh (API), scraped fetch of the stalest owned / wishlisted cards (same cap as `SCHEDULER_FETCH_CAP`, fetcher required; if it is down, run the rest and say "fetch skipped"), snapshot, alert evaluation (user rules + digest). One job record, one progress line per phase, 409 if running. Reuse the existing functions, no duplicated logic.
- UI: a **"Run daily update"** button on Dashboard and Settings > Automation, with "last run <time>, <result>" and a quiet "due" hint when the last success is older than 24 h (no popup, no badge in the nav). Pressing it again within 24 h asks "already ran 3 h ago, run again?" (the fetch already skips cards fetched in the last 24 h, so it is cheap).
- `API`: `POST /api/admin/daily-update`, `GET /api/admin/daily-update/current` (shape like the other jobs).
- Scheduler: stays in the code, **off by default** and documented as optional (`SCHEDULER_ENABLED`). Settings > Automation says "Off: update is manual" and shows the button. Do not delete the scheduler: the backup schedule and catch-up logic are tested and someone may turn it on.

**14B Evaluation only at deliberate moments**
- `reprice.evaluate` is removed from `take_snapshot` and from the end of every fetch / refresh. It runs only from: `daily_update`, the Alerts "Check now" button, and a "Refresh" button on the Reprice page.
- User-rule evaluation (`alerts.evaluate`) keeps running after a fetch / refresh / snapshot (few events, once per crossing, wishlist target alerts must not wait). No change there.

**14C Digest instead of a list of events**
- `reprice.evaluate` stops creating per-item events. It creates (or updates) **one inbox event per game and day**: type `digest`, key `digest:<game>:<yyyy-mm-dd>`, text like `Listings: 12 stacks moved 5 %+ from your ask, 9 new sold comps` + `link: /reprice`, counts in fields (`moved`, `sold`, optional `top` = the 3 biggest gaps as short text).
- "New" means new since the previous digest run, not since listing: a stack alerts when it **crosses** the threshold, and again only after it cleared or moved another threshold step (store per listing the last notified gap, e.g. `sale.listings[i].last_alert_pct`; implementer picks the exact field, test it). New sold comps = comps with `sold_at` / created after the last digest run time (store it in `meta` or the job record), capped per stack as today.
- If the same-day digest is updated with larger counts, set it unread again; if counts are zero, create nothing.
- The Reprice page is the detail view: make sure its table shows the newest sold comp per stack (it already has `_rows_for(r, comp)`; confirm what is shown) and sorts by gap. The digest is a pointer, the table is the answer.
- Legacy: keep `reprice` / `sold_comp` event types readable (old rows). One-off cleanup: Alerts inbox gets "Mark all read" (exists); optionally delete read legacy reprice / sold_comp events in `prune_events`.
- macOS notification (`fetcher/notify.py`): unchanged, it already summarises; with a digest it is one line.

**14D Tests + docs.** Tests: `test_reprice*` (digest created once, idempotent same-day, no per-item events, threshold crossing re-arm, no repeat next day while the gap is unchanged, sold comps only newer than last run), `test_daily_update.py` (order, fetcher down, 409, skip on fresh), snapshot / fetch no longer call `reprice.evaluate`, FE vitest for the button and the digest row. Docs: section 5.

### 3.2 Step 15: official population

**15A Research (no app code, report back before building)**
- For PSA, BGS, CGC (then ACE, SGC): open the real pop report with the user's Chrome (host fetcher or the Chrome tools), record in a new `docs/grading-pop-sources.md`: URL pattern, how a set is addressed, how a card row looks (number? name? variant?), per grade columns and what "10" / Pristine / Black Label mean, reachable by plain HTTP or fetcher only, update frequency, rate limits / ToS notes, a **saved fixture** per grader under `tests/fixtures/pop/` (stripped), and a verdict: feasible / feasible-but-fragile / no. Also close the Step 13 open point: PSA 10 of Mew ex 205 (about 5.5k) against our PriceCharting number, and confirm the array order.
- Stop and report to the user after 15A with the verdicts. Build only the graders marked feasible, PSA first. Ask before scraping anything the table above marks unknown and the research finds non-trivial (login, captcha).

**15B Model + provider (per feasible grader)**
- `providers/grading/pop_<grader>.py` (provider layer, parsers are pure functions on saved HTML; the fetch goes through the existing `FetcherClient`, like the cert providers). Parser output: `{"set": ..., "rows": [{"number": "205", "name": "Mew ex", "pop": {"1": n, ... "10": n}}]}`; never raises.
- Storage: keep `grade_pop.<COMPANY>` as the number the UI reads and replace the single `grade_pop_source` / `grade_pop_at` by **per grader** `grade_pop_meta.<COMPANY> = {source: "psa" | "pricecharting" | ..., at, url}` (migrate: existing `grade_pop_source` / `grade_pop_at` -> meta for the graders present; idempotent, tested; no data lost).
- **Precedence**: official beats PriceCharting. `store_grade_pop` from PriceCharting must not overwrite a grader whose meta source is official (test: official stored, then a normal price fetch, official stays; official again later replaces). `grade_upside.pop` returns `source` and `as_of` per grader so the UI can say it.
- Set mapping: our `sets` doc -> the grader's set id/page, in a small `grader_sets` collection (`{grader, set_id, grader_set_key, url, confirmed}`), found by name + year, **confirmed by the user once** when ambiguous (like the price source matches). Card match inside a set page: card number first (normalise `205` / `205/165`), then name; no match = skip that row, listed in the job result, never guessed.

**15C Manual action**
- Job type `pop_fetch` (one at a time, fetcher required, paced, pausable like the price fetch): Settings > Prices > **"Fetch population"**: pick grader (PSA / BGS / CGC), pick scope (sets of the cards I own / selected sets / one card's set), run. Result: "PSA: 14 sets, 612 cards updated, 38 not matched". Never scheduled, not part of `daily_update` (the census changes monthly).
- Card page / Singles drawer: "Refresh population" for that card's set.

**15D UI + docs**
- The `pop` line in the grade cells and drawer keeps working. The tooltip says the source and date: "PSA pop report, 2026-12-10" vs "PriceCharting estimate, 2026-12-04". PriceCharting-sourced numbers get a subtle `~` marker so the user can see which are official.
- Docs: section 5.

## 4. Order, size, risks

| Step | What | Size | Risk |
| ---- | ---- | ---- | ---- |
| 14A | Daily update job + buttons | M | low: reuses existing functions |
| 14B | Evaluation only on demand | S | low: tests that `snapshot` / `fetch` no longer evaluate reprice |
| 14C | Digest event + new-since-last-run state | M | medium: state per listing, idempotency, same-day update |
| 14D | Tests, docs | S | |
| 15A | Research + fixtures + report | M | the unknown: ACE / SGC / CGC may be infeasible; report honestly |
| 15B | Pop providers + storage + precedence + set map | L | fragile parsers, set/card mapping |
| 15C | `pop_fetch` job + UI action | M | fetcher pacing / Cloudflare |
| 15D | Source labels, docs | S | |

Out of scope (ask first): scheduling the pop fetch, pop history / trend, per-variant pop, population-based sort or filter, a notification channel other than the inbox, deleting the scheduler.

## 5. Docs to update after the build

`docs/README.md` (Alerts: digest, evaluation moments; Scheduler: manual by default + "Run daily update"; Singles pop line: source and the Fetch population action), `docs/architecture.md` (`daily_update` job, `reprice.evaluate` call sites, `digest` event type + key, `grade_pop_meta`, `grader_sets`, `pop_fetch` job, new endpoints), `docs/pricing.md` (pop sources and precedence), `docs/grading-population.md` (status line: superseded in part by Step 15, the PriceCharting limits now are the fallback), `docs/grading-cert-pages.md` (link to the pop sources), `docs/grading-pop-sources.md` (new, 15A), `docs/decisions.md` (fill the planned section with what was verified and deviations), `docs/roadmap.md` (tick, queue row, progress log), `CLAUDE.md` (docs list, commands if any), this file (status + verified).

## 6. Acceptance

- Doing nothing for a day produces no alerts and no background fetches. Pressing "Run daily update" gives at most **one** new reprice digest line, however many stacks are listed.
- The same unchanged gap does not alert again the next day.
- Reprice page shows the detail the digest points to.
- A grader's official pop shown in the cell with its source and date; a normal price fetch never overwrites it.
- `scripts/test.sh all` green before the push; FE `tsc` + vitest green.
