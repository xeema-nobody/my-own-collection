# my-own-collection — roadmap

**Created:** 2026-11-05 · **Last updated:** 2026-11-06
**How to use:** give this file to the project's Claude agent. Work one step at a time, in order. When a step is done (or changes), tick it, add a line to the **Progress log** at the bottom, and bring the update back to socio so this copy stays current.

Functional descriptions only — no technical design. The project agent decides _how_.

**Status legend:** `[ ]` not started · `[~]` in progress · `[x]` done

---

## Priority queue (single source for "what next"; reordered 2026-11-13, no new items without the user)

Work top to bottom. Items marked **you** need the user's hands or OK; the rest are builds. Everything else in this file is background for these.

| # | Item | Step | Who | Why here |
| - | ---- | ---- | --- | -------- |
| 1 | Pokémon deck builder 8a-8e is built (rules in `pokemon-deck-rules.md`); **you**: check on real data and do the extension dry run of the Vinted "Card decks" category (docs/vinted-sell-flow.md "Selling decks") | 8 | you | all sub-steps shipped 2026-11-14 |
| 1b | 8f C game selector is built (branch `feat/game-selector`, merged, not pushed); **you**: back up and run the real migration (docs/architecture.md "Games", steps in the 8f C note), then check the selector with a second game enabled | 8 | you | built 2026-11-15 |
| 1c | 8f D1 Trainer relevance is built (branch `feat/proposer-v4a`, merged, not pushed); **you**: check Decks > Propose on the real pool ("Not used and why"); D2 (archetype Trainer plans, draw quality, retreat tools, Trainer hints) is built on `feat/proposer-v4b` (merged, not pushed): check Decks > Propose again; D3 (Pokémon choice: attack effects, Ability roles, retreat, weakness, Prizes, synergy, junk Basics) is built on `feat/proposer-v4c` (merged, not pushed): check Decks > Propose a third time; D4 (Special Energy + acceleration) is built on `feat/proposer-v4d` (merged, not pushed): check Decks > Propose a fourth time (Special Energy in the list, why-list, "Not used and why"); E (line integrity: no evolving Basic alone, lines sized and complete; no dead Trainers, final guard) is built on `feat/proposer-v4e` (merged, not pushed): check Decks > Propose a fifth time (why-list "Line ..." / "Plain attackers", notes "candidate dropped"); F (conditional attacks, filler Basics, Basic-opening repair, Poffin targets, energy total) is built on `feat/proposer-v4f` (merged, not pushed): check Decks > Propose a sixth time (why-list "conditional" / "Basic opening N%", no Hop's Cramorant main line); G (repair keeps energy and trims lines, Repel, KO-threat main attack, weak filler Basics) is built on `feat/proposer-v4g` (merged, not pushed): check Decks > Propose a seventh time (no Cryogonal "30 for 1" main line, why-list "Weak Basics only for opening odds" / "Weak main attack", Basic opening notes on fewer decks); H (Repel print 2, Prize-search Trainers, own-Bench damage, "can't use", Energy to hand, odds note) is built on `feat/proposer-v4h` (merged, not pushed): check Decks > Propose an eighth time (no Repel / Hisuian Heavy Ball, no Diggersby Earthquake main line, Glastrier / Koraidon ex no longer rank on full damage); I (Regenerate keeps its quality, support-line floor, Backtrack Badge / Team Rocket's Factory / Sada fixes) is built on `feat/proposer-v4i` (merged, not pushed): check Decks > Propose a ninth time, also Regenerate (no Horsea / Skitty / Vulpix support lines, no Backtrack Badge, no Squawkabilly / Nosepass filler after Regenerate); J (exact Basic opening odds, a repair skip frees its slots) is built on `feat/proposer-v4j` (merged, not pushed): check Decks > Propose a tenth time (why-list "Basic opening" note gone on every deck, 16+ Basics); K (plain Basics by value: no Cryogonal / Sudowoodo while real Basics are free; the repair and a low Basic + energy opening are named) is built on `feat/proposer-v4k` (merged, not pushed): check Decks > Propose an eleventh time (why-list "Repaired for the Basic opening" / "Basic and energy in the opening"); L (copies count, good singles, orphan Basics weak, evolution decks need real lines, relevant Trainers only, real seed / power, colour odds named) is built on `feat/proposer-v4l` (merged, not pushed): check Decks > Propose a twelfth time, several levels / powers, Regenerate three times (different main lines and cards, no 1-copy main attacker, no Super Potion / Festival Grounds, why-list "Energy that pays the main attack") | 8 | you | built 2026-11-15 |
| 2 | Magic: The Gathering 9a-9e (planned 2026-11-14, see Step 9): start with 9a catalog (8f C is done) | 9 | build | user request 2026-11-13, big |
| 3 | Housekeeping: delete remote `feat/phase8-reviews` (default branch is main now), push when asked | git | you | trivial |

**Parked by the user 2026-11-13 (do not start unless the user asks):** deck-vs-deck battle simulation (2026-11-14: a crude race estimate from attack damage / energy curves, turns to take 6 Prizes; a full rules engine is not feasible offline; plan with the user before any code); sealed alert kinds + scanner hand-off for pulled cards (7 slice 5); scan accuracy leftovers (ACE dark label + 5 slab grade misses, IMG_3037/3039 cel25c, `test_scan_accuracy` OCR timeout); Cardmarket sealed search parser (blocked by Cloudflare, paste product urls meanwhile); Slowking / Mew metal card (upstream data gaps, user reports if it bites); real Cardmarket upload format (needs a sample); Vinted sealed category in the extension recipe (user does not sell sealed on Vinted for now).

---

## Why this order

1. **Phase 1 (steps 1–4)** fixes daily friction in what already exists. Cheap, high value, and everything later (scanning many cards, selling) makes it worse if the collection list and price refresh stay slow/manual.
2. **Phase 2 (step 5)** is the big intake unlock — scanning. Collection will grow fast after it.
3. **Phase 3 (step 6)** turns the collection into cash: photos + selling tracker.
4. **Phase 4 (step 7)** sealed products — new asset type, and the source of pulls.
5. **Phase 5 (step 8)** decks from deck-only cards — chosen as the next step by the user (2026-11-13).
6. **Phase 6 (step 9)** Magic: The Gathering, after the Pokémon deck builder.

---

# Phase 1 — Fix daily friction

## Step 1 — Bulk price refresh for the whole collection `[x]`

**Problem:** scraped prices only fetchable card by card from the card page.

**Wanted:**

- One button ("Fetch all prices") that fetches scraped prices for every card in the collection, from the Dashboard, Collection page and Settings → Prices.
- Runs in the background; user can leave the page. Visible progress: "42 / 120 done, 3 failed, ~6 min left".
- Can pause/cancel. Safe to re-run: resumes, doesn't redo what just succeeded.
- Prioritisation options: all / only never-fetched / only stale (older than N days) / only most valuable first / only selected stack.
- Politeness built in: spaced-out requests so the three sites don't block or ban. Slow is fine; blocked is not.
- Failures listed clearly (card, source, reason: "no match", "blocked", "layout changed") with one-click retry, and a link to the card's match picker for "no match".
- Finishes with a summary ("118 updated, 2 need attention") and a macOS notification, consistent with existing alerts.
- Feeds the existing data-quality card (how many cards have fresh prices).

**Done when:** one click refreshes the 16-stack collection (and a 500-stack one) without babysitting, and failures are understandable.

## Step 2 — Bulk price refresh for the wishlist `[x]`

**Wanted:**

- Same "Fetch all prices" behaviour, on the Wishlist page.
- Manual by default (button); also included as an option in the existing scheduler once that is switched on.
- Wishlist target-price alerts re-evaluate right after a refresh, so "below target" notifications fire without waiting.
- Option to refresh collection + wishlist together in a single run, with the collection first.

**Done when:** wishlist prices refresh in one click and target alerts fire from fresh data.

## Step 3 — Edit purchase value (and how it was acquired) `[x]`

**Problem:** cost can't be changed after adding a card; some cards were bought, some were just pulled.

**Wanted:**

- Edit cost on any stack/copy after creation.
- Acquisition type per stack/copy: **Purchased**, **Pulled** (cost 0, or optionally an allocated share of the sealed product — see step 7), **Traded**, **Gift**, **Other**.
- Fields: price paid, currency, date, where bought (free text, e.g. "Cardmarket", "local shop"), notes.
- Stack with mixed costs (e.g. 3 copies, bought at different prices): can record per-copy cost, or show an average — pick the simplest that keeps P/L correct.
- Bulk edit: select several stacks → set acquisition type / date / source at once.
- P/L and dashboard treat "Pulled" distinctly: show P/L both with and without pulled cards, so profit isn't flattering or misleading.
- Existing 16 stacks: easy way to fix their cost retroactively.
- Editing is logged (previous value kept) so a mistaken edit is recoverable.

**Done when:** every card in the collection has a correct, editable cost and acquisition type, and P/L reflects it.

## Step 4 — Collection list: pagination, filters, speed `[x]`

**Wanted:**

- **Pagination** (or infinite scroll) with page size choice. Must stay fast at 5,000+ stacks.
- **Filters:** set, rarity, type, language, condition, raw/graded, grader, grade, acquisition type, price range, P/L positive/negative, "needs price", "price stale", on-sale/listed (after step 6), has photos (after step 6).
- **Search** within the collection by name/number.
- **Sort:** value, cost, P/L, name, set, date added, last price update.
- **Views:** table and image grid; choice remembered.
- **Saved filter presets** ("graded only", "cheap bulk < €1", "needs attention").
- Filter state in the page address so back-button and bookmarks work.
- **Speed/caching:** returning to the collection is instant; the list doesn't refetch everything each visit; stale data refreshes quietly in the background. Totals (count, value, P/L) shown for the _filtered_ set.
- Same treatment for the Wishlist list (lighter).

**Done when:** a large synthetic collection (e.g. 5,000 stacks) pages, filters and sorts with no visible waiting.

### 4b. Bulk actions on selected stacks `[x]` built 2026-11-07 (user request same day; awaiting the user's test)

Row checkboxes and "Select all on this page" already exist, but the only bulk action is "Edit cost & type". Wanted on the same selection bar:
- **Fetch prices for the selected stacks only** (so a few new cards do not trigger a fetch of the whole collection). The fetch API already takes a `cards` list (`POST /api/admin/prices/fetch`), so this is mostly a UI action that reuses `usePriceFetchJob` / `BulkFetch` progress.
- **Remove the selected stacks** with a confirm that shows the count and total copies; goes through the same exit history as the single-stack "Sell / remove" (reason removed / gifted / sold, one reason for all), so nothing is silently deleted. A bulk endpoint with one transaction-like pass (per-stack result, partial failures reported).
- Same selection bar on the Wishlist page (fetch prices, remove).
- Select across pages ("select all N matching the filter"), with the count shown before any destructive action.

**Built:** selection bar on Collection and Wishlist has "Fetch prices" (`POST /api/admin/prices/fetch {cards}` with the distinct cards of the picked rows, disabled while a fetch runs; progress in the existing box) and "Remove" (drawer with count + total copies, one reason, per-entry result; `POST /api/collection/bulk-remove` writes one `collection_exits` row per stack, `POST /api/wishlist/bulk-remove` also deletes the entries' alerts; a bad id is reported and the rest still go through). Selection survives page changes on the Collection. Not built: "select all N matching the filter" across pages, sale price per stack in bulk (use Sell / remove).

**Done when:** pick 3 stacks, tap "Fetch prices" and only those 3 cards are fetched; pick 5, remove them with one confirm and see them in Settings > Data > exits.

---

# Phase 2 — Intake by camera

## Step 5 — Scan cards with the phone camera `[~]`

> **Decided 2026-11-10 order: (1) TCGdex-only extras import (DONE 2026-11-10), (2) slab leftovers (label grade, tiny-text fallback), (3) image-match fallback for unread number lines (DONE 2026-11-10), (4) Japanese Pokémon (D4) (BUILT 2026-11-10 incl. the "import this set" prompt on a miss, awaiting the user's import + check; see decisions.md 'Japanese Pokémon').** Earlier note: **Next up (re-prioritised 2026-11-09 after the slice 4 phone check): 5h price scope, 5g coverage audit and the TCGdex extras import are done, then slab slices 5 + 6 (done, see changelog), then the raw accuracy misses (item 4, pass 3 done 2026-11-10; the rest are OCR limits, see item 4).** 5f slices 1-4 are done (the phone result card works; slices 5-6 are polish). Backup schedule done 2026-11-10 (launchd, daily 05:30). 

**Goal:** add a card to the collection in a few seconds by pointing the phone at it. "Super easy" is the acceptance bar.

### 5a. Getting the phone connected

- On laptop/desktop browser, an "Add by scanning" button shows a **QR code**. Scanning it with the phone opens the scan screen on the phone, already linked to the user's own collection — no login, no typing.
- On the phone, the scan screen can also be added to the home screen and opened directly later.
- Laptop and phone stay in sync: card added on the phone appears on the laptop immediately (a small "added: Charizard, Base Set" confirmation).
- If the link/QR is no longer valid or the phone is on another network, the screen says what's wrong in plain words.
- **Decision needed first (see Decisions D1):** phone browsers only allow camera use on secure connections. This is the point where "does it ever leave localhost?" gets answered at least for the home network.

### 5b. Identify the card

Order of attempts, most forgiving first:

1. **Name** — read the card name from the photo.
2. **Number + set** — read the collector number (e.g. 4/102) and set symbol/code to narrow.
3. **Whole-card image match** as a helper when text is unreadable (glare, foil, other language).

- Live camera view with a framing guide; auto-captures when steady and in focus, or tap to capture.
- Works in poor light/foil glare as well as it can; tells the user "move closer / less glare" rather than failing silently.
- Manual fallback always one tap away: type the name, or pick from search.
- Languages: at least English and Dutch first; others later (ties to open question on other TCGs).

### 5c. Choose the exact version

- Never auto-add on a guess. After identifying, show **all plausible matches** side by side as images with set, number, rarity, year, language and current price — e.g. Charizard: Base Set, Base Set 1st Edition, Base Set Shadowless, Base Set 2, Evolutions, reprints/promos.
- Most likely match first, with a confidence hint; user taps the right one.
- Edition/variant markers (1st Edition stamp, Shadowless, reverse holo, holo, promo stamp) are highlighted in the comparison, because that's what separates a €5 card from a €5,000 one.
- "None of these" → refine search or add as a manual entry.

### 5d. Capture details

- After picking: set **condition** (NM / LP / MP / HP / DMG — with a short visual guide), **language**, **quantity**, and **acquisition** (purchased / pulled / cost — from step 3; remember the last choice).
- **Batch mode:** after adding, camera is immediately ready for the next card; session shows a running list ("12 added this session"), with undo on the last one and a review screen at the end.
- Duplicates: scanning a card already owned offers "add copy to existing stack" by default.
- Option to **take the intake photos at the same time** and keep them with the card (feeds step 6).

### 5e. Slabs (graded cards)

- Detect that the item is a slab and **read the label**: grader (**PSA, BGS, CGC, ACE**, others), grade and **cert number**.
- Pre-fill grader, grade, cert and the card identity from the label; user confirms.
- Unknown grader → **"Other slab"** option: pick "Other", type grader name + grade manually.
- Cert number kept for later verification and for selling listings.
- A slab whose price isn't known stays flagged "needs price" (existing rule), never valued at raw price.

### 5f. Slab identity from the cert, not from the photo `[x]` slices 1-6 done 2026-11-09 (user feedback after the live slab test, 2026-11-08; awaiting a phone check of the faster read)

Live test findings: slab scanning is slow (about 20 s per photo), it shows the *raw-card image match* first although the slab label already names the card, set, number and variant (holo, 1st edition), and the label is read badly enough that the list is often empty or wrong. The label is the identity; the card photo should not be searched at all in slab mode.

- **Read only what a slab needs:** grader (logo / layout) and cert number, plus the tier and grade. No raw-card OCR in slab mode (it is the slow part and shows the wrong list first). Target: read under 3 s, cert lookup under 2 s.
- **Cert lookup per grader:** the cert number opens that grader's public cert page, which gives the exact card (e.g. ACE 158690 = Radiant Charizard 011/078, Pokémon GO, 2022, Holo, grade 10 Gem Mint, subgrades 10/10/10/10, population). The page differs per company (ACE, PSA, Beckett/BGS, CGC, SGC), so a **grader registry** holds, per grader: cert URL template, cert format, how to read it (public page, JSON, API token, not machine-readable) and what fields it returns. Documented in `docs/grading-cert-pages.md`, coded in `providers/grading/`.
- **Always keep the link:** even when a page cannot be read by machine, the slab stores grader + cert, and the collection shows an "Open <grader> report" link built from the template. The fetched details (name, set, number, year, variant, language, grade, subgrades, fetched at) are cached on the slab so it works offline afterwards.
- **Match the catalog from the cert details** (name + number + printed total, set name or year as a bonus, same rule as raw scans) and show that card first, prefilled with grader, grade, cert and variant. Never auto-add. Japanese slabs and sets missing from the catalog show the cert details and let the user pick or type.
- **Fallbacks, in order:** cert read + lookup -> label text (name, number, set printed on the label) against the catalog, no network -> typed name / number -> raw card image match only on request.
- **Cert accuracy matters now:** a wrong cert is a wrong card, so the result screen shows what the cert page returned next to what the label said (grade and name must agree) and the user confirms.
- **Graders verified (slice 1 done 2026-11-09):** ACE plain httpx; PSA + Beckett through the host fetcher (Cloudflare blocks plain requests; pages free in a browser); CGC / SGC link-only until verified. Matching signals differ (ACE total; PSA number only; BGS name + set only). Fetcher sites come from `~/.moc-fetcher/sites.json` (no restart to add a grader); `/health` lists them and the app degrades to link-only with a restart hint. Other graders are added when a slab needs them; unsupported scans are counted.
- Plan: slices in 3d below. Decisions: decisions.md "Slab identity from the cert".

### 5g. Missing cards in the catalog / search `[x]` audit + fixes done 2026-11-09 (TCGdex-only extras imported 2026-11-10, see below)

**Findings 2026-11-09.** (1) Typed `number + set code` (e.g. `228` + `UNM`) returned 0: neither the stored sets nor the cards carried `ptcgo_code` (the upstream sends it for 152 of 177 sets). Fixed: `lookup` / `set_codes` read the code from the `sets` collection, `import_catalog` copies set fields onto the cards (`sync_set_fields`, idempotent, every set gets its code, import targets also name/totals); all 151 coded sets were synced. (2) **Upstream paging bug:** `orderBy=number` is not unique, pages overlap and drop cards (Delta Reign `me6`: 141 rows fetched, 100 unique). Now `orderBy=number,id`. (3) `me6` Delta Reign (released 2026-11-06) was the only set the source lists that we lacked; imported (141 cards). (4) Source totals match stored counts for all 176 older sets (6 sets hold more than the source total: secret rares / extras, normal). (5) Audit: `GET /api/admin/catalog/audit` (one live `list_sets`, no card download; tags `new_at_provider`, `empty`, `short`, `total_changed`, `code_missing`, `over_total`) + Settings > Catalog "Coverage audit" table with "Select gaps". (6) Garchomp & Giratina-GX 228 and Blastoise EX 142 are in the catalog and the typed name finds them; the scan miss was the set-code lookup. **Done 2026-11-10 (`services/catalog_extras.py`, +713 cards, catalog only):** svp +26, swshp +3, sve +8, ecard2 +17 (a/b + H cards TCGdex lists), det1 +1, new sets mep 112 (Sprigatito MEP 061 found by typed `61` + `MEP`), mee 16, mfb 34/48, McDonald's 2023/24, trainer kits (tk-*; tk-sm-l 18/30), fut2020, 30th-c. TCGdex returns no cards for `jumbo` and `rc` (empty set docs stored). Most new promos have no image upstream. Not imported: Pocket sets (A1..B2a, P-A), miscp, wp, sp, ex5.5, exu, xya, cel25c +3, zsv10pt5 +1. **Was open:** the pokemontcg.io source itself lacks cards TCGdex has (svp 200 vs 226, swshp 304 vs 307, sve 16 vs 24, ecard2 182 vs 186, det1 18 vs 19) and whole sets (MEP / MEE Mega Evolution promos + energy, My First Battle, McDonald's 2023/24, trainer kits, Jumbo, Futsal 2020). The "Mew 151 metal card" (UPC box) is in neither source. Decision with the user: which of these to import (schema is Pokémon-English only).

(original note:)

User could not find some cards, e.g. Blastoise EX #142 (XY, 2014). Checked 2026-11-08: the card IS in the catalog (`xy1`, Blastoise-EX 142/146) and the laptop search, the scan type-a-name search and the number lookup all return it on the first page, so it is not a plain data gap. Second report 2026-11-09: Garchomp & Giratina GX #228 (Unified Minds, tag team). Also in the catalog (`sm11-228` "Garchomp & Giratina-GX"; laptop search, scan search with "&" / "GX" / "-GX" and number + set name / id lookup all find it). So both reports are NOT plain data gaps: the failing path is unknown (ask for it). One real bug found: the lookup by printed set code (`number=228&set=UNM`) returns nothing, because the card's embedded `set` has no `ptcgo_code` (probably set-code matching is dead for every card; verify + fix + test). Needs the user's exact path (photo scan? typed name on the phone? which screen?). Then: (1) reproduce per path, (2) a **catalog coverage audit** comparing imported cards per set against the provider's set totals (missing sets, missing cards, promos), (3) fix or re-import, with a test per cause.

### 5h. Price scope: prices only for what the user tracks `[x]` built 2026-11-09 (awaiting user check; see pricing.md "Price scope")

Decided with the user 2026-11-09: untracked cards show "no price (not tracked)" + one-card "Fetch price"; existing untracked price rows are KEPT (no purge, no purge script). Built: `tracked_card_ids`, import writes no prices, refresh scopes tracked / collection / wishlist (daily scheduled run = tracked), fetch targets by set = tracked only, background fetch on add (`PRICE_ON_ADD`), `POST /api/cards/{id}/refresh-price`, UI wording + Fetch price, tests. Original brief follows.

The catalog import writes price rows for every card of every imported set (the pokemontcg.io payload carries them) and `refresh_prices` with scope `all` / `sets` does too, so almost every card in the app has prices and `price_observations` covers the whole catalog. Wanted: prices stored and fetched only for cards in the collection (when the user picks / fetches them) and for wishlist cards (these may refresh automatically about once a day). Everything else shows "no price (not tracked)" and may fetch one card on demand when opened. Slices: decide with the user (on-demand fetch on open; keep or purge existing untracked rows after `scripts/backup.sh`), one `tracked_card_ids` rule (collection + wishlist) used by import / refresh / snapshots / fetch jobs / movers / alerts, import stops writing prices, scheduler refreshes the wishlist daily, UI wording + "Fetch price", tests (import writes no price rows, untracked = `None` never 0, wishlist / collection make a card tracked), docs (pricing.md, decisions.md, architecture.md).

### Suggested slicing (ship in this order)

1. 5a + 5b-name + 5c + 5d (single card, raw) — usable end to end. **`[x]` built 2026-11-05; real-phone timing (< 15 s) and OCR accuracy on real photos still to be checked by the user.**
   - **1b. Real-photo OCR calibration `[x]` built 2026-11-07.** Cause confirmed: the old reader cropped the top 20 % of the *photo*, and in a real phone photo that is table (the card sits in the middle, about 45 % of the width). Measured on 15 real photos (5 cards x 3, `tests/private/scan_samples/`): **3/15 (20 %) before, 14/15 (93 %) after.** Fix: find the card (Otsu threshold on a thumbnail, box of the lit area), read its top band, then a tight name strip, then binarized crops (names over busy art), then the whole card, then the whole image, stopping at the first confident exact name; ignore "Evolves from X"; a matched base name also offers its ex/V forms (the ex glyph is rarely read). The live view already crops to the framing guide; the Photo button (phone camera app) is the case that needed detection. The type-a-few-letters search was already in the picker and on the camera step. Open: IMG_2994 (Chandelure, glare on the sleeve) still misses; the picker lets the user type.
   - **1c. Find the card as a rectangle, read name + number + set, match prints `[x]` built 2026-11-07, awaiting the user's phone test.** `providers/ocr/cardgeom.py` (OpenCV) finds the card as a 63:88 quadrilateral (edge + brightness contours, any tilt/size/table colour, rejects cut-off cards) and warps it flat to 630x880; the name stages run on the flat card first (then with a 5 % inset for sleeves, then the old brightness stages as fallback). Fixed regions of the flat card give the collector number (digits only, many reads vote), printed total, set code and HP. `services/scan.py` ranks every print by how many signals agree (name, number, printed total, set code) and the picker shows them ("name + number + printed total"); nothing is dropped and nothing is added without a tap. Measured on the 15 real photos: name 14/15 -> 15/15; number read 14/15; top print correct and alone on its signal count 14/15 (name-only gave 756 prints over 15 photos, 12-171 per photo). Miss: IMG_2994 (sleeve glare), falls back to the name list. Set code needs `ptcgo_code`, stored on new imports only (re-import a set to backfill).
2. 5b-number/set + batch mode. *(2026-11-07 calibration on 24 new photos of cards in Vault-X sleeves, many held sideways: the card quad was the whole sleeve and sideways cards came out upside down. Fix: read the inner card quad inside the flat sleeve, try each flat both ways up, run name and number reads in parallel. Names 24/39 -> 38/39, number read on sleeved cards 0/24 -> ~11/24 (wrong reads rank nothing, they just add no signal). Sleeved worst case 6-17 s (was instant-fail), bare card 2 s. Not handled: binder pages (many cards in one photo) and slabs, which belong to slice 3 / 5e.)* **`[x]` built 2026-11-07, awaiting the user's phone test.** Laptop "Start a scan" session (phone polls), typed number + set lookup, batch mode with running count, undo last (also on the single-card done screen) and review. Also: sell / gift / remove cards with history (outside Step 5, requested the same day). Open: slabs (slice 3); re-importing owned sets for `ptcgo_code` is optional (name + number + printed total is the main match, set symbol matching rejected, see decisions.md).
3. 5e slabs. **`[~]` built 2026-11-07 as an assisted flow; detection fix 2026-11-07, awaiting a live slab test on the laptop camera / phone.** First user test: slabs always came back as the raw card. Fix: Scan raw | Scan slab toggle (remembered), taller slab guide, label always read in slab mode, visible "Looks like a slab: switch to slab" prompt in raw mode (`detected`), see decisions.md "Slab mode toggle". Measured on the 24 private slab photos (2 Japanese): label 14 -> 17, grader 13 -> 14-15, grade 7 -> 6-8, cert 13 -> 12-14, name 16 -> 12 on the tight crop (full photo keeps 16), 32 s -> 15-23 s; the guide-crop theory was not confirmed on these photos. Grade and cert read stay weak. `providers/ocr/slab.py` + `slabfields.py` read the label in overlapping tiles (tier word MINT / GEM MINT marks it, cert digit run, grade glyph read again next to the tier word, grader guessed from cert length / subgrade words because labels print a logo). Phone: "This is a slab" switch before the photo, or auto when the card was not an exact hit; the add sheet has Raw | Slab, grader chips (PSA BGS CGC ACE SGC Other), grade (half steps), cert, and the grader name for Other. Same cert scanned twice = no change (`duplicate`). **Measured on the 24 private slab photos (8 slabs, ~7-10 s each): label found 13/24, cert 11/24, grade 5/24, grader 11/24; no CGC slab in the samples.** So the label read is a head start, the user confirms or types; improving it is open (a tight label crop from the phone would read far better).
3c. **Slab position reader `[x]` 2026-11-08, uncommitted until the user has seen it.** `slab.find_slab` boxes the slab against the dark table, the label zone is the top 34 % of it, grade read from tight crops by the tier word. 24 slab photos: label 17 -> 21, grader 14 -> 18, grade 6 -> 15, cert 12 -> 17, 22.7 s -> 7.8 s. Superseded as the main path by 5f (cert lookup); stays as the cert/grader reader. See decisions.md "Slab label read by position".
3d. **Slab cert lookup `[~]` TOP PRIORITY, see 5f.** Slices 1 (verify graders), 2 (fetcher sites + `providers/grading/`) and 3 (`services/slab.py`, `GET /api/scan/cert`, identify without raw OCR, `report_url` + `cert_info` on the grading doc) done 2026-11-09. First phone test: ACE + PSA ok; BGS "Gardevoir ex SIR" not matched (page name carries the rarity) and a misread cert (a baseball card) looked up silently. **3b (set-first token matching, rarity signal, `GET /api/scan/certs/recent`) and 3c (`warnings`: grade / tier vs label, non-Pokemon page, cert length) done 2026-11-09 (committed 84b4146). **4 phone result card done 2026-11-09 (`SlabResult`: page summary, warnings, edit grader / cert and look up again, then AddSheet; `Scan.slab.test.tsx`), awaiting the phone check.** **5 speed + 6 cert accuracy done 2026-11-09 as one piece (locate the label, read only it; grader 17 -> 21, cert 12 -> 20, grade 15 -> 12, calls 28.7 -> 18.1, 10.1 s -> 5.1 s; open: label grade and the ~5 tiny-text photos that still fall back to the slow tile read). Leftovers pass 2026-11-10: grade 12 -> 18/24, cert 21, grader 22, tilted labels leveled on retry, see decisions.md 'Slab leftovers'; still open: ACE dark label (white text), 5 grade misses.** 5g (missing cards) is done.
3b. **Raw / slab start buttons `[x]` built 2026-11-08, awaiting the user's live phone check (user request after the live test).** The laptop shows two buttons, "Scan raw cards" and "Scan slabs"; the session carries `mode` and the phone follows a new session id in memory (without overwriting its remembered default); the phone toggle still works mid-session. See decisions.md "Scan session mode". Slab OCR accuracy stays a separate open item.
4. **Scan accuracy pass `[~]` (user feedback 2026-11-07; first pass done 2026-11-07, more open).** *First pass result (42 raw photos, `tests/private/measure_accuracy.py`): right print top-1 14 -> 19, top-3 15 -> 21, in the list 35 -> 36, name in list 38 -> 39, number read 16 (14 right) -> 27 (20 right). Cause of the weak sleeved result: the inner-card quad is flaky inside a sleeve, so the number was read on 1 of 27 sleeved photos; a fixed sleeve crop (3 vertical shifts) now reads it on ~9 more. Ranking now weights signals (number 4, printed total 3, set 3, HP 1, name 1), HP is a new signal, a printed total no catalog card carries is dropped. Still open: sleeved cards where the card sits off the fixed box (Lugia, Charmeleon, Salamence, Celebi, Charizard x2), IMG_2994 glare, Typhlosion name read, Sneasel IMG_3033 name; Sprigatito MEP 061 is not in the catalog at all.)* *Pass 2 (2026-11-08, same 42 photos): top-1 19 -> 23, top-3 21 -> 26, in the list 36 -> 38, name 39 -> 41, number read 27 -> 31 (correct 20 -> 25). `cardgeom.locate_card` finds the card inside the flat sleeve (63:88 box scored by edge strength on its four sides, size prior toward the larger box) and is the first sleeve crop, the fixed boxes stay as fallback; "Ethan's"-style owner prefixes are variants of the bare name; a number read backed by one vote only cannot mark `exact` (set or HP can vouch for it). Every `exact` in the sample set is now the right print. Still open: tiny / glared number lines (Lugia e-card 149/147 which prints higher than the read regions, Charizard 4/102, Salamence 3048, Charmeleon 3043), promo numbers with letters (Celebi XY93), IMG_2994 glare (374 vs 137), IMG_3033 Sneasel name, Sprigatito MEP 061 (data gap: set missing from the catalog, not chased).)* *Pass 3 (2026-11-10, same 42 photos): top-1 23 -> 23, top-3 26 -> 27 (62 % -> 64 %), in the list 38, name 41, number read 31 (25 right), no change in number reads. New weak signal `number_tail` (weight 2, label "partial number"): OCR often drops the leading digit of the collector number ("4" for 94, "7" for 187); a print whose number ENDS with the read gets the signal, `trusted` keeps the printed total for such a read, and it can never make `exact`. Gain: Salamence 3047 rank 4 -> 2 (177 and 187 tie on a one-digit read, a real ambiguity). Tried and NOT kept (no code left): warping the number region straight from the photo instead of via the 630 px sleeve flat (1x / 1.5x), other tesseract page modes and fixed / adaptive thresholds, isolating glyph blobs (connected components) before OCR. The number line is legible to a human in the crops but tesseract fails on glare streaks, the star, copyright text and card edge around it, and a bigger flat does not help. Sneasel 3033 is read upside-down / mirrored on most stages and surfaces only as fragments ("easel"); fixing it needs looser name matching, which risks false hits catalog-wide, so it was not changed. **Open (OCR limits, only a different approach helps, e.g. the image-match fallback or a digit-shape model):** no number read on Charizard 3037 / 3039, Lugia 3040 / 3042, Charmeleon 3043, Salamence 3048, Celebi 3049-3051; IMG_2994 glare; IMG_3033 Sneasel; Sprigatito MEP 061 (data gap).)* Original note: Current raw baseline (42 photos): name read 35/42, number read 14/15; misses IMG_2994 (374 vs 137), IMG_3033 sneasel, IMG_3046-3048 salamence ex, IMG_3052-3054 Ethan's Typhlosion (sleeved, sideways). Raw scans work: the right print is in the candidate list, but not always first (example: a Snorlax whose print was somewhere down the list). Wanted: rank the right print higher (more signals, better number/total reads, owned sets first), then run the whole `tests/private/scan_samples` set (raw labels.json 39 photos, labels_slabs.json 24 photos) and fix the misses one by one, reporting hit rate and top-1 / top-3 rank, not only "in the list".
5. Image-match fallback (DONE 2026-11-10: artwork signal, top-1 23 -> 31, see decisions.md 'Artwork match'), extra languages. *(Japanese cards: 2 of the 8 private slabs are Japanese (Slowking 199, Charizard V 153, no printed total); the catalog is English only, so they cannot match yet. Later, with the language decision D4.)*

**Done when:** from a cold start, scanning and adding a raw card with condition takes < 15 seconds on the phone, and ambiguous cards (Base Set Charizard) always show the version choices.

---

# Phase 3 — Turn the collection into cash

## Step 6 — Photos, listings tracker and selling `[~]` HIGH PRIORITY chain (user 2026-11-11): 6a photos -> 6c listing pack -> 6e assisted Vinted publish -> 6d reprice + sold alerts

### 6a. Photos on my cards `[x]` built 2026-11-11, awaiting the user's check (decided: Mongo `photos` collection, compressed JPEG, photos belong to the stack; decisions.md 'Photos on stacks and assisted publish')

- **Built:** phone add sheet "Save photo with the card" (default on, remembered; saves the guide crop the OCR used, <= 1000 px), "Add more photos (back, corners)" after the add, drawer `PhotosPanel` (upload, cover, reorder, delete, full size), Collection filter "Photos", Settings > Data > Photos (count, MB), `backup.sh --no-photos`. Not built: guided capture is not offered in batch mode; no cover thumbnail in the grid view / card page; no photo in export/import JSON (backup only); photos are not kept after a stack is sold or removed.
- **Saved at scan time (user 2026-11-11):** when a card is scanned (raw or slab) the phone can keep that photo with the card ("Save photo", remembered, default on), and add more right after identification (guided back / corners) or later from the card drawer. Stored compressed (long side 1600 px, JPEG), in the app's own database, so listings can reuse them.

- Attach photos to any stack/copy: front, back, corners/surface close-ups, slab front/back. A guided capture flow from the phone ("front → back → corners") so listing photos are consistent.
- Photos belong to a _specific copy_ (a PSA 9 and a raw copy of the same card have different photos).
- Mark one as the cover photo; reorder; delete; replace.
- Photos stay on the user's own machine (no cloud) and are included in backup/export.

### 6b. Mark cards for sale and track their status `[x]` built 2026-11-10 (awaiting user check; decisions.md "Sale status and realised profit")

- Each copy has a sale status: **Not for sale → Ready to list → Listed → Sold** (also: Reserved, Withdrawn).
- "Listed" records **where**: Vinted, Cardmarket, eBay, Marktplaats, other — a copy can be listed in more than one place at once.
- Per listing: asking price, listing date, link, notes, shipping cost assumed.
- **Sold:** record sale price, date, platform, fees and shipping paid → app computes **realised profit** vs. cost. Sold copies leave the active collection value but stay in history (realised P/L, sales report).
- When a copy sells on one platform, it's flagged to delist from the others.
- Views: "Ready to list", "Listed (by platform)", "Sold" with totals — € listed, € sold, realised profit, average days to sell.
- Dashboard shows listed value separately from unlisted.

### 6c. Export for listing `[x]` built 2026-11-11, awaiting the user's check (decisions.md 'Listing pack')

- **Built:** Collection selection bar > "Listing pack" drawer: platform (Vinted / Cardmarket), price strategy (match market / under by N % / floor), editable title, description and price per stack, copy buttons, photos .zip (cover first), Cardmarket CSV sheet, "Mark as Listed" (saves listings via the sale endpoint, other platforms' listings kept). Not built: Vinted category / condition / brand mapping and the real Cardmarket upload format (idProduct), both belong to the 6e research; slabs are left out of the Cardmarket sheet.

Original brief:

- Select copies → export a **listing pack**: title, description text (card, set, number, language, condition, edition, cert for slabs), suggested price, photos, in a ready-to-paste form per platform. Platform formats differ (Vinted title/limits, Cardmarket bulk-upload sheet) — start with the 2 the founder uses most.
- Suggested price from market data with a choice of strategy (match market / slightly under / floor price), always editable.
- After export, offer to mark them "Listed" with the platform and date.

### 6e. Assisted publish on Vinted `[~]` **2026-11-12: Chrome extension (extension/) is now the primary publisher, built, dry run on a real card pending;** built and proven 2026-11-11: queue + API, Publish UI, UX fixes, 3 cards published by a Claude session in Chrome; first real update proven (Spiritomb 4.00 -> 4.50); browser-free publisher NOT possible via Vinted Pro API (private seller / cards not eligible, decisions.md); Chrome queue is the Vinted path

- **Research DONE 2026-11-11:** `docs/vinted-sell-flow.md` (fields, `data-testid`s, category, condition, parcel sizes, 20 photos, mapping decided by the user).
- **Decided flow (user 2026-11-11, amends the earlier "user presses Publish"):** the app has a **Publish table** (one row per selected stack: title, description, price, Vinted condition, parcel size, photos; prefilled from the 6c pack and the mapping, all editable). The user **confirms each item in the app** (that confirmation is the approval). Confirmed items go into a `publish_queue` (Mongo). A Claude session with Chrome (the backend cannot drive the browser) works the queue **one item at a time** in the user's logged-in browser: new item -> `/items/new`; item with a stored link -> its edit page (updates price / text). It fills by `data-testid`, uploads photos from a temp folder the app writes, clicks Upload / Save, reads the item URL from the page, saves it on the stack's Vinted listing (existing `PUT /{id}/sale`, marks Listed) and reports the result to the queue. No credentials stored; the user only confirms rows.
- **Built (slices 1-3):** `publish_queue` service + `/api/publish/*`, photos written to `publish_tmp/<id>/`, Publish rows in the Listing pack drawer (condition, parcel, per-row confirm, queue list with Cancel / Release / Retry), recipe in `docs/vinted-sell-flow.md`. **Built (UX fixes, 2026-11-11):** Publish / Update on Vinted button + state in the stack drawer Sale panel, price / text prefilled from what was last published (market price only a suggestion), queue view in Settings > Data. **Done 2026-11-11:** dry runs and 3 real uploads (Alcremie VMAX, Kleavor V, Spiritomb). **Done 2026-11-11:** first real update (edit page verified, URL unchanged); research of a browser-free publisher (decisions.md 'Browser-free Vinted publishing': official Pro API only, no request replay); queued card shows its queued payload. **Built 2026-11-12:** host Playwright publisher (`scripts/publish.sh`, fetcher tests green, not yet run live: dry run next, then first real Upload with the user's OK). **Pending:** (1) Vinted title / description limits only show on submit (unverified).
- **Built 2026-11-12 (extension):** MV3 extension in `extension/` (content script on vinted.nl + service worker + popup) works the queue in the user's own logged-in tab; Settings > Data > "Publish waiting" opens `https://www.vinted.nl/items/new#moc-publish`. Dry run is a popup toggle (default on). New backend: `GET /api/publish/queue/{id}/photo/{n}` + `photo_urls` on claim, pinned extension origin (`EXTENSION_ORIGINS`). Playwright script kept as secondary. **Proven live 2026-11-12:** dry run and first real UPDATE through the extension (Kleavor V, price + text, URL kept, queue + app state Published). The dialog guard was made visibility-aware after the first dry run. **Pending:** dry run of a CREATE (photos, condition picker, parcel cell), slab dialog; first real create only with the user's OK.
- Mapping: category Single trading cards (raw and graded), brand Pokemon, condition raw = Very good / slab = New without tags, parcel Small raw / Medium slab, all editable per row; decks later use "Card decks".
- Risk accepted: Claude presses Upload (account-ban / terms risk); the per-item confirmation is the only gate. First run is a dry run on one card that stops before Upload.
- Other platforms (Cardmarket sheet, eBay API, Marktplaats) follow the same pattern later.

### 6d. Price watch for listings `[x]` built 2026-11-11, awaiting the user's check (decisions.md 'Reprice table and sold-comps alert')
- **Built:** page `/reprice` (nav "Reprice"): one row per listing of every Listed stack with asking, market per copy, change %, **suggested = market + `REPRICE_MARKUP_PCT` (10 %)** (editable), last sold comp (raw comps flagged "condition unknown"), Confirm (saves the asking price in the app only, flags the listing "update on <platform>"; Vinted rows get "Update on Vinted", whose own confirm stays the approval; a published Vinted result clears the flag). `reprice.evaluate` runs after every snapshot (so after the daily refresh / fetch) and raises inbox events: market moved >= `REPRICE_THRESHOLD_PCT` (5 %) from the asking price (once per listing and day) and each new sold comp of the same card + grade since listing (`sold_comp`, once per comp, max 5 per stack and run). "Check now" button + `POST /api/reprice/evaluate`.
- **Not built:** pushing prices to any platform (never, D3); per-platform fee-aware suggestions; non-EUR listings only show no comparison; comps are not condition-matched for raw cards.

**Done when:** a card can go from scanned → photographed → exported → (published) → listed → sold with realised profit, entirely tracked in-app.

---

# Phase 4 — Sealed products

## Step 7 — Sealed products and openings `[~]` slice 1 reworked 2026-11-12 (awaiting the user's check; decisions.md 'Sealed products as catalog entries')

**Built (slice 1, reworked after the user's feedback):** a sealed product is a **catalog entry** (`cards` doc with `kind: "sealed"`, set picked from our sets, type, language, optional edition) and is owned as a **normal collection stack**, so scraped prices (PriceCharting found automatically; Cardmarket needs the product page url once), photos, sale status, listing pack / Vinted publish queue, reprice and alerts all work. UI: Collection has a **Cards | Sealed** switch + "Add sealed product" drawer (nav "Sealed" opens it). Sealed stacks are kept out of every card total; Collection sealed KPIs, Dashboard "Sealed value" and `sealed_value` on snapshots report them apart. Slice-1 `products` data migrates on boot (`migrate_sealed_v1`, old collection kept as `products_slice1_backup`). **Unproven:** the Vinted category / condition for sealed (needs a user dry run), Cardmarket sealed search (Cloudflare blocked the page capture; paste the product url instead), alt.xyz for sealed (not tried).
**Slice 2 built 2026-11-12 (awaiting the user's check):** Open product on a sealed stack (units, date, extras, note, pulled cards via search, more pulls later), history reason *Opened*, `openings` collection, pulls = acquisition Pulled (D8); stack / card alerts work on sealed stacks (decisions.md 'Opening a sealed product'). Scanner linking not built.
**Slice 2 follow-up 2026-11-12:** pull search defaults to the product's set (more sets addable, "Search all sets" opt-in); the Edition field is now "Variant / contents" (free text, part of the entry id, name and price match).
**Slice 3 built 2026-11-13 (awaiting the user's check):** `GET /api/openings/report` + Dashboard "Opening ROI" (cost vs pulls value, best hit, hit rate, opened vs kept vs sold sealed; decisions.md 'Opening result report + ROI').
**Remaining slices:** (4) Cardmarket sealed search parser once a page is captured; (5) sealed-specific alert kinds; (6) Vinted sealed category once proven.

**Wanted:**

- New section **Products** for sealed items: booster box, booster bundle, ETB, booster pack, tin, collection box, blister, etc. Fields: name, set, type, language, quantity, purchase price/date/where, photos, notes.
- Status per unit: **Sealed** (kept) / **Opened** / **Sold sealed**.
- Sealed items have a **market value** (fetched like card prices where a source exists, else manual) and count toward collection value, shown separately from cards.
- **Open a product:** one flow "I opened this" → mark opened (date) → register what came out:
  - add pulled cards using the scanner from step 5 (or search), each linked back to that product,
  - include promos / extras (promo card, coins, code card, sleeves, etc.) — non-card extras logged as notes/items without a value,
  - pulled cards default to acquisition = "Pulled" with an **optional cost allocation** (**decided 2026-11-10 (D8): no cost allocation**; pulled cards are excluded from P/L, which covers bought cards only, but count in collection value).
- **Opening result report** per product: cost vs. value of what was pulled, best hit, hit rate. Across products: "am I net positive opening sealed vs. keeping it sealed vs. selling it sealed?" — the real business question.
- Sealed products can also be tracked in the selling workflow (step 6): listed / sold sealed.
- Dashboard: sealed value, opened-product ROI.

**Done when:** a booster box can be bought, partly opened pack by pack, with pulls attached, and its ROI seen.

---

# Phase 5 — Decks (Pokémon first)

## Step 8 — Deck builder from deck-only cards `[ ]` NEXT (user 2026-11-13; definitions in decisions.md "Deck builder")

_Goal: turn cheap / unsellable cards (bulk, promos) into playable, labelled, priced decks that can be tried virtually and sold on Vinted. Decks are casual, not tournament level; "as good as possible" is enough. Each sub-step ships alone, in this order._

### 8a. Deck-cards inventory + scanning `[x]` built 2026-11-13, awaiting the user's phone test
- A **separate "Deck cards" inventory** with its own menu entry. Cards here are not part of the collection: no collection value, no P/L, no single-card selling; only a deck-pool value (shown so "I keep €37 of bulk for decks" is visible).
- **Scan mode "Deck cards"** (same phone scanner and identification as normal scanning, never auto-add) with a **copies field** and a fast bulk flow: scan, pick the print, set copies (remembered), next. Typed number + set lookup works too.
- Quantity per card (same print twice = one row, quantity 2). Move a stack between Collection and Deck cards both ways (e.g. a promo that turns out valuable goes back; a cheap card goes to decks), logged.
- Energy cards are **not inventoried**: the user adds basic energy per deck when needed (e.g. 12 Fire, 14 Water), see 8b.
- List with filters (set, type, rarity, supertype, owned copies, reserved / free) and the same price columns as the collection.

### 8a-2. Add deck cards from a set `[x]` built 2026-11-13 (requested by the user, before 8b)
- Deck cards page, next to "Add by scanning": **Add from set** opens a modal / drawer. Pick a set (e.g. Vivid Voltage), see its cards in number order (paged or loaded as you scroll), tick the ones you want and set the copies per card (e.g. first 4 cards, 3 copies each), then add them all at once to Deck cards (same stack merge as scanning, upsert on card + variant + language). Nothing is added before the final confirm. Laptop only (no phone route).

### 8b. Rules + deck editor `[x]` built 2026-11-13 (awaiting the user's check; needs the 8f deck-data backfill for evolution / energy-cost checks, a re-import does NOT fill them)
- `docs/pokemon-deck-rules.md`: the game rules the app enforces (written with the user before coding): 60 cards, max 4 copies by name (basic energy unlimited), at least one Basic Pokémon, evolution lines, Prize / hand basics (also used by 8c), casual by default (no rotation / regulation-mark check unless the user asks).
- Deck = name, **level** (beginner / intermediate / advanced, user set, app can suggest) and **power** (casual / mid / strong, user set, app can suggest), theme, notes, card list from the deck-cards inventory + **virtual energy counts per type**.
- **Reserved, not moved:** cards in a deck are locked to it (cannot sit in two decks) but stay in the inventory; dissolving a deck unlocks them.
- Live **cohesion report** (offline heuristics, no external API): rule violations, Pokémon / Trainer / Energy balance, evolution lines complete (missing Stage 1), energy types vs attack costs, dead cards, a plain verdict ("Playable, beginner-friendly, 3 weak slots, missing a Stage 1"). Shows what is missing and the cheapest way to fill it (wishlist link).
- Manual edit: add / swap cards, see the report update.

### 8f. Proposer v2 + game separation `[x]` built 2026-11-15 (A-C), planned 2026-11-14 with the user, before MTG
- **A. Deck-data backfill `[x]` built 2026-11-14 (real run waits for the user's OK):** why proposals had no evolutions (TCGdex mapper never stored `evolves_from` / attacks, known cards never rewritten), `catalog_enrich` job, Settings > Catalog "Deck data", `deck_fields` mapper on real fixtures. Tests: test_catalog_enrich.py (11), vitest +2.
- **B. Proposer v2 `[x]` built 2026-11-14 (awaiting the user's check on real decks):** evolution-line model (4-3-2 etc.), distinct archetypes (evolution engine / basic beatdown / balanced two-type), trainer roles (draw, search, switch, recovery, tool, stadium; 20-26 trainers, 2-4 copies, no useless one-offs), attack-text synergy and reachable costs, `why` bullets per candidate. Rules written with the user first (`pokemon-deck-rules.md` "Proposals v2").
- **B2. Proposer v3 `[x]` built 2026-11-15 (awaiting the user's check on real decks):** candidates spread over the top 3 types, two-type engine, variable Pokémon count, up to 3 evolution lines, seeded Regenerate, "See all cards" view (Pokémon / Trainer / Energy ×N, energy card images; ×N count as a black square badge after user feedback 2026-11-15). Rules: `pokemon-deck-rules.md` section 11.
- **D1. Trainer relevance (proposer v4a) `[x]` built 2026-11-15 on `feat/proposer-v4a`, awaiting the user's check on real decks:** Trainers parsed into requires / targets / effects (+ `trainer_rules.json` overrides), live targets against the deck's Pokémon, copies sized by targets, anti-synergy (Gravity Mountain etc.), ranking by usefulness, weak and no-text cards never admitted, `left_out` per candidate + "Not used and why" in Decks > Propose. Rules: `pokemon-deck-rules.md` section 12 (12.10 = as built). **D3 Pokémon choice `[x]` built 2026-11-15 on `feat/proposer-v4c` (rules 12.13 / 12.14).** **D4 Special Energy + acceleration `[x]` built 2026-11-15 on `feat/proposer-v4d` (rules 12.15 / 12.16).**
- **C. Game selector `[x]` built 2026-11-15 (the real DB migration waits for the user's OK):** header `X-Moc-Game` (default `pokemon`, `?game=` for download links) validated by `get_game` against the registry in `app/config.py` (`MTG_ENABLED`), `GET /api/games`; `game` on decks, deck_cards, deck_listings, deck_exits, deck_moves, publish_queue, wishlist, collection_exits, openings, alerts, alert_events, scan_sessions / scan_events, collection_snapshots (stacks and sealed follow their card's `tcg`). Backfill `migrate_game_v1` on boot + `POST /api/admin/migrate/game` (dry run by default). Nav selector hidden with one game; Decks / Deck cards hidden for a game without `decks`. Tests: test_game.py (21), test_migrate_game.py (4), vitest game.test.tsx (8).
  - **Real migration steps:** `scripts/backup.sh`; `curl -X POST localhost:8100/api/admin/migrate/game` (dry run, counts per collection); rehearsal: `scripts/restore.sh <dump> --to-scratch`, point a scratch app at it and compare counts; then `docker compose restart app` (boot runs the backfill and builds the `(game, ...)` unique indexes).

### 8c. Try the deck `[x]` built 2026-11-13 (awaiting the user's check)
- Virtual playtest: shuffle, draw an opening hand of 7, mulligan rule, set Prizes, draw turn by turn, see the board zones (hand, deck, discard, prizes); restart in one click.
- Simple statistics over many simulated openings (chance of a Basic in the opening hand, of drawing an energy by turn 2 ...) feeding the cohesion verdict.

### 8d. Propose decks `[x]` built 2026-11-14 (+ polish 8d-2 2026-11-14), awaiting the user's check on real data
- From the free cards of the inventory the app proposes candidate decks around a theme (type, evolution line, mechanic) and the chosen level / power, with energy counts, using the same heuristics as 8b. Several candidates can share the pool; clashes over a single copy are shown. Never changes anything until the user accepts.
- 8d-2: each candidate shows "Basic energy to add"; **Try this deck** plays an unsaved candidate with the 8c engine (`POST /api/decks/proposals/playtest/{start|act|stats}`, stateless, re-validated like accept); **Compare opening odds** runs 5000 sims per candidate side by side; a line beside Accept says cards stay reserved in Deck cards and Dissolve frees them.

### 8e. Sell decks on Vinted `[x]` built 2026-11-14, awaiting the user's check + the "Card decks" extension dry run
- When a deck is ready the user adds **photos** (same photo store as cards) and a **description** (characters, how it plays; app drafts it from the deck, user edits). Vinted category "Card decks" is unverified: needs a dry run in the extension, like the first single-card flow (docs/vinted-sell-flow.md).
- **Price:** suggestion = sum of the cards' values x a factor the user sets, floor by deck level (user defines beginner / mid / strong prices), the higher is suggested, the user adjusts.
- **Bundles of 2-3 decks** in one listing with a bundle discount, and **random / mystery deck** listings (generic listing fulfilled from decks the user marks as "random-eligible").
- Sold deck: its reserved cards leave the inventory (exit history with realised result, like step 6b); the Vinted publish queue and extension handle create / update as for cards.

- Built: Decks page > **Sell decks**: listings (one deck / bundle of 2-3 with a % discount / mystery from decks marked random-eligible), photos in the existing photo store, drafted + editable title and description, price = max(value x factor, floor of the level) rounded up to the euro (factor + floors editable, defaults 1.0 / 5 / 10 / 20 EUR), **Queue for Vinted** through the same queue + extension (category field `Card decks`, editable), **Mark sold** consumes the reserved cards and writes a `deck_exits` row (price, fees, shipping, realised; no cost basis). Details: decisions.md "Deck builder 8e".

**Done when:** a pile of scanned bulk becomes a validated, playtested, priced deck listed on Vinted, and the inventory reflects it.

---

# Phase 6 — Magic: The Gathering

## Step 9 — MTG: cards, sealed products, deck builder `[ ]` planned 2026-11-14 with the user, no code yet

Decisions: `docs/decisions.md` "MTG (Step 9)". Slices, one branch each, heavy jobs detached and one at a time:

- **9a Catalog**: `providers/catalog/scryfall.py` (`tcg="mtg"`, Scryfall `default_cards` bulk, English only, streamed, no per-card calls), per-tcg `get_catalog(tcg)` registry, `MTG_ENABLED`, import under `/api/admin/catalog` with `tcg`. Real import into a scratch DB first (needs the user's OK).
- **9b Collection / wishlist / prices**: `tcg` filter and switch everywhere; Scryfall embedded prices (usd / usd_foil / usd_etched / eur / eur_foil) stored as `tcgplayer` / `cardmarket` by finish; refresh = prices-only re-import; scraped sources stay Pokémon-only.
- **9c Scanner**: `services/scan.py` generalised by tcg (name OCR + collector number / set code, foil picked in the version list, never auto-add); measured on the user's photos.
- **9d Deck builder**: shares inventory, reservation, `decks`, odds, proposals skeleton and the 8e sell flow; new `mtg_deck_rules.py` for Commander (100 singleton + colour identity), 60-card casual, Limited 40; virtual basic lands; `docs/mtg-deck-rules.md` written with the user before coding.
- **9e Sealed**: `sealed.py` / openings with `tcg` as a parameter; MTG product types; prices manual or pasted url; openings feed the Limited pool.

Open before 9d: Commander colour-identity strictness, tokens / emblems, double-faced card names and images.
Parked: deck-vs-deck battle simulation, non-English MTG, Scryfall legality display, scraped MTG price sources.

---

# Decisions to take (blocking marked)

| #   | Decision                                                                 | Blocks                   | Notes                                                                                                                                                                     |
| --- | ------------------------------------------------------------------------ | ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| D1  | **ANSWERED 2026-11-05: Tailscale** (private tailnet, no LAN exposure, no CA install; see decisions.md). Was: home-network only, or reachable from anywhere? | Step 5                   | Camera needs a secure connection on the phone. Home-network-only keeps "no cloud, no auth worry"; anywhere triggers auth/hardening. Recommend: home network only for now. |
| D2  | **ANSWERED 2026-11-10: Vinted + Cardmarket** (Vinted title/description pack, Cardmarket bulk-upload sheet). | Step 6c | eBay and Marktplaats later. |
| D3  | **ANSWERED 2026-11-10: daily reprice table, confirm = app only.** See 6d. **Amended 2026-11-11:** Vinted gets assisted publish (6e, browser filled, user clicks Publish). | Step 6d / 6e | No API push to platforms (Vinted has no seller API, Cardmarket restricted); eBay API possible. |
| D4  | **ANSWERED 2026-11-10: Japanese Pokémon first** (TCGdex has Japanese data), other TCGs later. BUILT 2026-11-10: Settings > Catalog > Japanese sets (import on demand). | Step 5 languages/catalog | Fixes the 2 Japanese slabs (Slowking 199, Charizard V 153). |
| D5  | Switch on scheduler + backup schedule now?                               | Step 1–2                 | Backups matter more once photos and sales history exist. Backup schedule installed 2026-11-10; app scheduler still off.                                                                |
| D6  | **DONE 2026-11-10: default flipped to TCGdex** (rehearsed on a scratch copy; Cardmarket-led prices accepted). Image re-point RUN 2026-11-11 (18842 cards moved, 976 without TCGdex art keep the old URL; scratch DB dropped; decisions.md "Catalog default flipped to TCGdex"). | —                        | Rollback: `CATALOG_PROVIDER=pokemontcg`. |
| D7  | Scan accuracy bar: is "pick from candidates" acceptable for every scan?  | Step 5                   | Assumed yes (never auto-add).                                                                                                                                             |
| D8  | **ANSWERED 2026-11-10:** pulled cards carry no cost and are excluded from P/L (P/L only for bought cards); all cards, pulled and bought, count in collection value. | Step 7 | No cost allocation. |

# Risks

- **Scrapers break** when a site changes layout; bulk fetch (step 1) will surface this faster and louder. Show per-source health on the dashboard. Paid/official price API remains an open option.
- **Bulk scraping gets blocked** (Cloudflare/rate limits). Keep pacing conservative; slow completion is acceptable.
- **Scan misidentifies a variant** (1st edition vs. unlimited) → wrong value. Mitigated by never auto-adding and highlighting variant markers.
- **Marketplace terms.** Unattended automation of Vinted/Cardmarket may violate terms. Decided 2026-11-11: assisted publish only (the user is in the loop and presses Publish in their own browser, no stored credentials); no unattended posting unless an official route exists.
- **Photos grow backups and disk.** Plan storage/backup before step 6a.
- **Single user, no auth + phone access** = exposure if it leaves the home network (D1).

# Progress log

| Date       | Step | Update                                                 |
| ---------- | ---- | ------------------------------------------------------ |
| 2026-11-05 | —    | Roadmap created from founder request. Nothing started. |
| 2026-11-05 | 1    | Done: "Fetch all prices" (all / never / stale / most valuable / stack) on Dashboard, Collection, Settings -> Prices; ETA, pause/resume/cancel, resume-by-skip, failure table + retry + match link, summary + macOS notification, fresh-price counts on data-quality card. Pacing unchanged (sequential, per-site fetcher limits). |
| 2026-11-05 | 2    | Done: "Fetch all prices" on the Wishlist page via a scope picker (Collection / Wishlist / Both, collection first, deduped) in the shared BulkFetch; alerts re-evaluated right after a run (wishlist target alerts fire at once, wishlist-only run writes no snapshot); scheduler option `SCHEDULER_FETCH_WISHLIST`; wishlist freshness counts on the Wishlist page and data-quality card. Same sequential pacing. |
| 2026-11-05 | 3    | Done: acquisition type (Purchased/Pulled/Traded/Gift/Other) + price per copy/currency/date/where bought editable per stack (Collection details drawer, card page pencil, add form) and in bulk (row checkboxes); weighted average on merge; edit log with restore; P/L now only over stacks with a cost, plus P/L excl. pulled on Collection and Dashboard; filters Acquired how / No cost to fix the old stacks; export/import carry the type (CSV `acquired_type`). Per-copy lots not built (one type + average per stack). |
| 2026-11-05 | 4    | Done: server-side filter / sort / paging over a cached whole-collection valuation (warm list query 5-15 ms at 5,000 synthetic stacks, 10-34 ms at 10,000; cold build ~0.4-0.8 s once per change). New filters: set, rarity, card type, grader, grade, price per copy range, P/L positive/negative, price stale (plus existing); sorts: name, set, date added, last price update (plus value, cost, P/L, qty); totals for the filtered set; table | image grid (remembered); saved presets in Mongo + built-ins; URL state; quiet background refresh. Wishlist: search, sort, presets, grid. On-sale and has-photos filters wait for Step 6. |
| 2026-11-05 | 5 | Slice 1 built (5a + 5b-name + 5c + 5d): `/scan` phone page (live camera with guide or native camera capture), local Tesseract name reading, version picker with set/number/rarity/year/variants/price/owned and edition warning for 1st Edition / Shadowless sets, condition/language/copies/cost with remembered last choice, duplicate joins existing stack, laptop "Added: ..." toast + refresh, QR panel on Collection. Phone reaches the app over Tailscale through a Caddy gate that only passes 4 scan endpoints (D1). Not done: slices 2-4, undo, real-photo accuracy measurement, iPhone/Chrome/Add-to-Home-Screen checks. |
| 2026-11-07 | 5 | Sub-step 1c built: card found as a rectangle and warped flat (OpenCV headless added), number / printed total / set code / HP read from fixed regions, prints ranked by agreeing signals. Real photos: name 15/15, number 14/15, exactly-one-print 14/15. New photos (light table, tilt, glare, old cards, toploader) still to be added by the user. |
| 2026-11-07 | 5 | Sub-step 1b done: real-photo OCR measured (3/15 -> 14/15), card detection + staged crops, private accuracy test set (git-ignored). Valuation now treats a blank or 0 acquisition price as "no cost" (not a real cost), so P/L counts only stacks with cost above 0. |
| 2026-11-07 | 5 | Slice 2 built: laptop "Start a scan" session (phone polls `/api/scan/session`, laptop panel shows each card the phone adds), typed number + set lookup, batch mode (running count, undo last within 10 min, review), undo on the single-card screen. Phone gate allowlist +3 calls. Not yet: new real-photo calibration (waiting on the user's photos), phone test of slice 2. |
| 2026-11-07 | — | Sell / gift / remove: "Sell / remove" on a stack (reason, copies, optional sale price, note), history in `collection_exits` with the cost snapshot, list in Settings > Data. Old silent delete now logs too. Realized P/L report is Step 7. |
| 2026-11-06 | 5 | Phone setup done on the user's Mac and iPhone (Tailscale, `lan.sh setup/up`, `tailscale serve`); page opens and asks for camera. First real scan failed to read the name -> new sub-step 1b (real-photo OCR calibration), waiting on the user's sample photos. Slice 1 still uncommitted on `feat/scan-slice1`. The 14 no-cost stacks were filled in by the user (some set to Pulled with no cost; P/L counts only stacks with a cost above 0, by design). |
| 2026-11-07 | 5 | Slice 3 (5e slabs) built as an assisted flow: slab label OCR (`providers/ocr/slab.py`, `slabfields.py`), "This is a slab" switch, Raw / Slab add sheet with grader chips, grade, cert and Other grader name, duplicate cert guard, slab never valued at raw. Label read measured weak on 24 photos (label 13/24, cert 11/24, grade 5/24). **User test the same day: raw scans fine (right print in the list, ranking can improve), slabs not recognised from the laptop page (always the raw card).** Open: reproduce + fix slab detection, scan accuracy pass over all sample photos, Step 4b bulk actions. |
| 2026-11-07 | 4b | Bulk actions built: Collection and Wishlist selection bars get "Fetch prices" (selected stacks' cards only) and "Remove" (confirm with count + copies, one reason, `POST /api/collection/bulk-remove` = one exit row per stack, per-stack results; `POST /api/wishlist/bulk-remove` also drops alerts). Tests: 3 backend, 3 vitest. Slice 3 committed (b01ca34). Not yet done from the same brief: slab detection fix (baseline measure script `tests/private/measure_slab_modes.py`: full photo vs guide crop, switch off/on) and the scan accuracy pass. |
| 2026-11-08 | 5 | Planned item 3b: "Scan raw cards" / "Scan slabs" buttons on the laptop, session carries `mode`, phone follows it (user: the phone always found the raw card). Built later the same day. |
| 2026-11-08 | 5 | Built item 3b: laptop "Scan raw cards" / "Scan slabs" buttons, `mode` on `scan_sessions`, phone applies it on a new session id without saving it. Tests: 3 backend, 4 vitest. Live phone check pending. |
| 2026-11-08 | 5    | Re-prioritised after the live slab test: slab scan too slow (~20 s) and shows the raw-card match first. New top item 5f: identify a slab from grader + cert number via the grader's cert page (ACE, PSA, Beckett, CGC, SGC registry), keep a report link per slab, cache the details, match the catalog from them. 5g: missing cards (Blastoise-EX 142 exists in the catalog; needs the user's repro path + a coverage audit). Slab position reader built (label 17 -> 21 of 24, grade 6 -> 15, 7.8 s). |
| 2026-11-09 | 5    | 5f slice 1 done: graders verified with real requests. ACE plain httpx; PSA / Beckett free in a browser but Cloudflare-blocked for plain HTTP, so via the host fetcher (new sites, `sites.json` hot reload, `/health` sites, no restart to add graders); CGC / SGC link-only. Matching signals per grader differ. Pending work committed (position reader, gate no-cache). |
| 2026-11-09 | 5    | 5f slice 2 done: fetcher sites are data (`psa`, `beckett` built in, `sites.json` hot reload, `/health` sites, `scripts/fetcher.sh restart`); unattended fetches wait the Cloudflare challenge grace; `providers/grading/` (ACE httpx, PSA / BGS via fetcher, CGC / SGC link-only) with real captured fixtures. Live: ACE 0.5 s, PSA 2.4 s, BGS 3.6 s. |
| 2026-11-09 | 5    | 5f slice 3 done (aeb0376): `services/slab.py` (Mongo cert cache, catalog match by name + number + total with set / year bonus, PSA / BGS never exact), `GET /api/scan/cert`, slab identify = label + cert lookup only, `report_url` + `cert_info` on the grading doc. Phone test found noisy page names (BGS appends the rarity) and an unguarded cert misread: re-planned as 3b (set-first token matching, rarity signal) and 3c (label-vs-page warnings) before the phone result card. |
| 2026-11-09 | 5    | 5f slices 3b + 3c (full pytest green; phone check pending): set-first token matching (`resolve_sets`, name words inside the resolved sets, global fallback, NOISE list instead of TRAIL), `rarity` signal (bonus), `warnings` in the cert answer (grade / tier vs label, non-Pokemon page, cert length), laptop-only `GET /api/scan/certs/recent`. Tests from the real BGS / PSA / ACE captures and synthetic noise classes. |
| 2026-11-09 | 5    | 5f slice 4 done: phone slab result card (`SlabResult`: page summary, label-vs-page warnings, edit grader / cert and look up again, then AddSheet), user phone check: works well. Two new findings: (1) Garchomp & Giratina GX #228 "not found" although `sm11-228` is in the catalog (path unknown; set-code lookup `UNM` returns nothing: probable bug); (2) prices are stored for almost every catalog card, not just collection + wishlist. New order: 5h price scope, then 5g coverage audit + set-code fix, then slab slices 5-6. |
| 2026-11-09 | 5    | 5g + 5h done (b1f7a06). Slab slice 5 measured, no code kept: the read is 6.1 s/photo, all tesseract (~29 calls); psm / width tweaks lose grades without helping certs. Slices 5 + 6 merged into one "locate the label, read only it" piece (`temp/plan_slab_5_6.md`). |
| 2026-11-09 | 5    | 5f slices 5 + 6 done (one piece): `locate_label` + read only the label crop, per-grader cert rules (`CERT_SURE`), targeted cert corner reads, grader from cert length, unsure certs never looked up (second read retried, phone card hint), tile reader only as fallback. 24 slab photos: grader 17 -> 21, cert 12 -> 20, grade 15 -> 12, calls 28.7 -> 18.1, 10.1 s -> 5.1 s (host load ~5). Not met: grade >= 15 and <= 10 calls average (fast path is 7-10; ~5 hard photos fall back). decisions.md "Slab label: locate, then read only it". |
| 2026-11-10 | 5    | Artwork match fallback (`services/artmatch.py`, `providers/ocr/imagematch.py`, `providers/catalog/images.py`, `art_cache`): raw photos top-1 23 -> 31, top-3 30 -> ~39; hint only, never exact. See decisions.md 'Artwork match for unread number lines'. |
| 2026-11-10 | 5    | "Import this Japanese set" prompt on a scan / slab with no match (`JaImportPrompt`, `services/ja_suggest.py`, `/api/scan/ja/*`, phone gate +3 routes): suggest by printed set code / English name alias / search, one confirm, progress, match runs again; catalog only. The two ja slabs read from the photos: Charizard V = S9 #103 (sample label 153 was wrong), Slowking = Neo Genesis, not in TCGdex ja. |
| 2026-11-10 | D6   | Catalog default flipped to TCGdex: weekly import skips known cards (no per-card requests), Pocket / declined sets never listed, audit fixed for bare set docs, provider tests. Rehearsal on a scratch DB: 18 of 19 tracked cards priced, 11 headline prices moved >20 % (Cardmarket-only). Images still on images.pokemontcg.io (open). |
| 2026-11-10 | D6   | Image re-point built: `services/catalog_images.py`, admin routes `catalog/images/{status,repoint,restore}`, Settings > Catalog "Card images". Reversible (`images_legacy`), idempotent, one request per set. Real run waits for the user's OK (backup first). |
| 2026-11-10 | 6b   | Sale status built: `sale` on a stack (ready / listed with listings per platform / reserved / withdrawn), sold = exit with platform, fees, shipping, realised profit, days listed and delist hint; filters, presets, bulk status, Dashboard listed value, Settings > Data > Sales. Whole-stack granularity. |
| 2026-11-11 | 6a   | Photos built: `photos` collection (Pillow-compressed JPEG + thumb), API + phone `POST /api/scan/photo` (only for a just-scanned stack), save toggle + extra shots on the phone, `PhotosPanel` in the drawer, `has_photos` filter, Settings > Data > Photos, `backup.sh --no-photos`. Tests: test_photos.py, Scan.photo / PhotosPanel vitest. |
| 2026-11-11 | 6c   | Listing pack built: `services/listing_pack.py`, `POST /api/collection/listing-pack`, `listing-pack.csv`, `photos.zip`, `ListingPackDrawer` on the Collection selection bar. Tests: test_listing_pack.py (8), ListingPackDrawer vitest (2). |
| 2026-11-11 | 6e   | Vinted sell flow researched read-only in Chrome (`docs/vinted-sell-flow.md`); mapping and flow decided with the user: Publish table with per-item confirm in the app, `publish_queue`, Claude works it one by one (create or update via stored link), reads the item URL back. Build not started. |
| 2026-11-11 | 6    | Re-prioritised after the user's request: photos saved at scan + added later (6a, building), listing pack (6c), assisted Vinted publish (new 6e), daily reprice + sold-comps alerts (6d) all high priority, in that order. D3 amended. |
| 2026-11-12 | 7 | Slice 1 built, then reworked on the user's feedback: sealed product = catalog entry (`cards.kind=sealed`, set from our sets) + normal stack; Cards / Sealed switch on Collection, Add sealed drawer, PriceCharting sealed matching from a real page, Cardmarket via pasted product url, sealed listing text + Vinted defaults, sealed kept out of card totals (`valuate(kind=)`), migration of the first version. Tests: `tests/test_sealed.py` (14), `AddSealed.test.tsx`, Collection kind tests. |
| 2026-11-13 | 8, 9 | Re-planned with the user: first real Vinted create through the extension proven live (Kleavor V). Queue now: Pokémon deck builder (step 8 rewritten: 8a deck-cards inventory + scanning, 8b rules + editor, 8c try the deck, 8d propose, 8e sell on Vinted), then MTG (new step 9). Sealed alerts, scan accuracy and Cardmarket items parked. No code yet. |
| 2026-11-13 | 8a | Deck cards inventory built (prices on demand): `deck_cards` + `deck_moves`, `services/deck_cards.py`, `/api/deck-cards`, `POST /api/collection/{id}/move-to-deck`, phone scan mode `deck` (`POST /api/scan/add-deck`, phone gate + Caddyfile +1 route, copies stepper), nav `Deck cards` page with pool value, Collection drawer `Move to Deck cards`. Deck cards are priced on demand only ("Calculate prices", `refresh_prices("deck")`), not tracked. Tests: test_deck_cards.py (10), vitest +7 (252). Not done: reserved / free filter (8b). |
| 2026-11-13 | 8a-2 | "Add from set" built on the Deck cards page: drawer with set search, cards in number order loaded 20 at a time, per-card copies + "copies for all ticked", variant select, "in deck cards: N" badge, one `POST /api/deck-cards/bulk-add` (validated as a whole), `GET /api/deck-cards/set-counts`. Laptop only. Tests: test_deck_cards.py +4, vitest +1. |
| 2026-11-13 | 8b | Rules + deck editor built: `docs/pokemon-deck-rules.md` (written with the user), `decks` collection (`cards: [{stack_id, quantity}]` + virtual `energy`), reservation computed (`deck_cards.reserved_map`, copies split across decks, inventory cannot drop below reserved), `services/deck_rules.py` (pure report: 60 / 4-by-name / Basic / ACE SPEC / Radiant / Prism Star, cross-set evolution lines by `evolves_from`, type balance, energy vs attack costs, swap suggestions from free cards only, level + power suggestions), `services/decks.py`, `/api/decks` (laptop only), page `Decks` (editor + live report + price estimate), Deck cards page shows free / reserved + filter. Catalog `map_card` now stores `evolves_from`, `attacks` (costs), `abilities`, `regulation_mark`: existing cards need a re-import (user OK) before those checks run; the report says so until then. Tests: test_deck_rules (9), test_decks (9), vitest +4. |
| 2026-11-13 | 8c | Playtest built: `services/playtest.py` (pure, seeded: expand, start with official mulligans + 6 Prizes, act next_turn / draw / discard / take_prize, Monte-Carlo stats), stateless `POST /api/decks/{id}/playtest/start|act` + `GET .../stats` (409 unless ready), odds feed `deck_rules.analyse` (warnings + verdict clause, 500 seeded sims), `components/deck/Playtest.tsx` in the editor. Tests: test_playtest.py (12), vitest +3. |
| 2026-11-14 | 9 | Planned with the user, no code: Scryfall `default_cards` English only, Scryfall embedded prices only, formats Commander / 60-card casual / Limited 40, order catalog -> collection+prices -> scanner -> deck builder -> sealed (9a-9e). |
| 2026-11-14 | 8f | Real proposal check (Water / intermediate / mid): no card had `evolves_from`, 208 Pokémon dropped, 3 near-identical candidates, 32 trainers. Cause: TCGdex mapper never stored deck fields and a re-import skips known cards (the 8b "re-import sets" note was wrong). Slice A built: `services/catalog_enrich.py`, `deck_fields`, admin routes, Settings "Deck data"; backup taken `backups/moc-20261114-205256.archive.gz`. Next: user OK to run the real job, then B (proposer v2), C (game selector), MTG. |
| 2026-11-14 | 8f B | Proposer v2 built: `deck_proposals.py` rewritten (chains across sets, best print per name, mono type, three archetypes, odds gate) + `deck_trainers.py` (roles, dead-card filter), `why` + one-card-away hints with wishlist button in Decks > Propose. Real pool (Water / Fire / Grass, intermediate / mid): distinct decks, 20-26 Trainers, no Giovanni / Mela / Tulip / Fantina. Tests: test_deck_proposals +10, vitest +1. |
| 2026-11-15 | 8f D1 | Proposer v4a after the real-pool check (Rusted Shield with no Zamazenta V, Mega Signal with no Mega ex, same 26 Trainers everywhere): Trainer parser + `trainer_rules.json`, live targets, sizing by targets, anti-synergy, usefulness ranking, `left_out` + "Not used and why" panel. Tests: test_deck_trainers.py (golden + Hypothesis + rules validation), vitest +1. |
| 2026-11-15 | 8f D2 | Proposer v4b: archetype Trainer plans, Supporter caps, discard-hand penalty, retreat tools, Trainer hints (rules 12.11 / 12.12). Real pool: Supporters 10 / 8 / 9, three different lists, Amarys / Kamado / Kofu / Youngster / Surfer / Shauntal left out. Tests: test_deck_trainers +16, vitest +1. |
| 2026-11-15 | 8f D3 | Proposer v4c: Pokémon choice reads attack effects and Ability roles, retreat / weakness / Prize penalties, support-line synergy, per-archetype weights, junk Basics only for opening odds (rules 12.13 / 12.14). Real pool: three distinct decks, weakness note in the why-list. Tests: test_deck_pokemon.py (golden, Hypothesis). |
| 2026-11-15 | 8f D4 | Proposer v4d: owned Special Energy join candidates (parser + `energy_rules.json`, dead / harmful ones explained), accel Trainers need 8 Basic of their type and cut the energy count, per-archetype Special ceilings 4 / 6 / 8, "Use Special Energy" checkbox (rules 12.15 / 12.16). Real pool: Prism, Boomerang, Spiky, Rocky Fighting used. Tests: test_deck_energy.py, vitest +1. |
| 2026-11-16 | 8f E | Proposer v4e after the real-pool check (orphan Basics in 32 of 36 candidates, 4-1-1 lines, Area Zero without Tera, Dizzying Valley, Dawn without Stage 2): complete sized lines, plain attackers, all-or-nothing `_add_chain`, `_line_issues` guard, Trainer parser fixes (12.17 / 12.18). Real pool: usable-root orphans 39 -> 0, count mismatches 4 -> 0, Dawn without Stage 2 14 -> 0, Area Zero 12 -> 0. Tests: test_deck_lines.py, test_deck_trainers +4. |
| 2026-11-16 | 8f F | Proposer v4f after the real-pool check (Basic opening gate missed in 36 of 81, Hop's Cramorant "120 for 1 energy" that does nothing unless 3-4 Prizes are left as the beatdown main line, 1-copy filler Basics, Poffin with one target, 17 energy): conditional attacks discounted, filler Basics need a real attack, odds repair to 22 Pokémon with a why-list note, Poffin needs 3 targets, energy total <= 16 (12.19 / 12.20). Real pool: gate misses 36 -> 22 (named), Cramorant main line 27 -> 0, Poffin x1 15 -> 0, energy > 16 9 -> 0. Tests: test_deck_f.py. |
| 2026-11-16 | 8f G | Proposer v4g after the real-pool check (Basic opening gate missed in 22 of 81 because repair squeezed energy instead of Trainers, Repel counted as a switch in 81, Cryogonal 30-for-1 main line in 24, weak 2-4 copy filler Basics in 48): repair keeps energy 16, drops / shrinks lines, Repel is low-value disruption, KO-threat factor, weak Basics odds-only (12.21 / 12.22). Real pool: gate misses 22 -> 13 (lowest 0.88), Cryogonal main line 24 -> 0, 5+ weak filler cards 33 -> 10. Tests: test_deck_g.py. |
| 2026-11-16 | 8f H | Proposer v4h after the real-pool check (Repel in 81 of 81 because print 2 read as disruption 3.0, Hisuian Heavy Ball read as recover in 32, Diggersby / Centiskorch own-Bench damage ignored in 36 main lines, "can't use <attack>" full value in 19, Volcanion Energy-to-hand free in 8): parser and attack-value fixes, odds note rounds down (12.23 / 12.24). Real pool: Repel 81 -> 0, Heavy Ball 32 -> 0, Earthquake main line 18 -> 0, "can't use" main lines 19 -> 6, Energy-to-hand main lines 8 -> 0, gate misses 13 -> 9. Tests: test_deck_h.py. |
| 2026-11-17 | 8f I | Proposer v4i after the real-pool check (Regenerate decks worse than the plain one: average best damage 90 -> 76 / 78, weak plain Basics 18 -> 104 / 101, weak support lines 3 -> 6 / 9; Backtrack Badge dead in 21 decks, Team Rocket's Factory dead in 15, Sada x3 with 2 Ancient in 12): seed noise only within a +-8 band, synergy in points, support-line floor 60, Badge / Factory / Sada fixes (12.25 / 12.26). Real pool: weak support lines 18 -> 0, seed 1 / 2 average best damage 76 / 78 -> 92 / 89, Basic opening gate misses 9 -> 12 (named, lowest 0.876). Tests: test_deck_i.py. |
| 2026-11-17 | 8f J | Proposer v4j after the real-pool check (Basic opening gate missed in 12 of 81 as reported, 21 by exact odds: the 500-sim number has +-1.5 points, 9 decks with 15 Basics passed on noise; a repair skip was refilled by another support line so no slot was freed): `p_basic_opening` exact (hypergeometric) everywhere, `_build(only=)` so a skipped line goes to plain Basics, note names the Basic count (12.27 / 12.28). Real pool: exact misses 21 -> 0, Basics per deck 14-18 -> 16-18, average best damage 91 / 92 / 89 -> 94 / 93 / 91, weak plain Basic copies (capped, odds-only) 18 / 24 / 24 -> 21 / 30 / 30. Tests: test_deck_j.py. |
| 2026-11-17 | 8f K | Proposer v4k after the real-pool check (Cryogonal x2 / Sudowoodo x2 as plain Basics in 17 of 81 decks, 34 copies, while 21-37 free copies of real Basics existed: the 40 filler floor + per-energy order): solid plain Basics need an attack worth 60+, 40-59 ones are capped odds-only, the repair and P(Basic and energy) < 80% are named (12.29 / 12.30). Real pool: weak plain Basic copies 34 -> 0, average best damage 83.1 / 83.0 / 81.6 -> 83.4 / 83.8 / 82.5, Basic opening minimum 0.9008. Tests: test_deck_k.py. |
| 2026-11-18 | 8f L | Proposer v4l after the user's check of K ("still a pretty bad selection", Regenerate gives the same decks): the 81 candidates were 36 unique decks, 1-copy main line in 36 of 36 beatdown decks, evolution deck always Finizen > Palafin 2-2 (5 evolved cards), orphan plain Basics in 20 of 36 decks, marginal Trainers from the 20 / 22 floor, colour-blind odds. Copy factor 0.6 / 0.85 / 0.95 / 1.0, good singles (ex / V or 1.25x) max 2, orphan Basics weak, evolution / dual deck needs 9 line cards, 5 evolved, 3 in the main line, plans by score (arch penalty 25 %), seed +-15 % on plans / types / Trainers / Special Energy, power as a score share, Trainer floor 14 with score floor 1.5 and Pokémon-search cap 8, colour odds line (12.31 / 12.32). Real pool: 1-copy main lines 42 -> 2 of 81, seed overlap 0.88 -> 0.47, marginal Trainers 4.4 -> 2.0 per deck, Basic opening minimum 0.9008. Tests: test_deck_l.py. |
| 2026-11-15 | 8f B2 | Proposer v3 after the user's real-pool check (always one colour, same deck, few evolutions): per-candidate type, two-type engine, count by archetype, seed + Regenerate, all-cards view, energy images (`decks.energy_images`). Tests: test_deck_proposals +9, vitest +1. |
