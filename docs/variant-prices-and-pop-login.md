# Step 16 variant prices (reverse, Poké Ball, Master Ball) + Step 15 amendments (pop via your logged-in Chrome)

**Status:** planned 2026-12-06 from user feedback, nothing built. Builds on `manual-update-and-official-pop.md` (Steps 14-15) and `grading-pop-sources.md` (15A verdicts). Order, tests and docs rules: section 6.

## 1. Feedback (user, 2026-12-06)

1. PSA pop needs a login. Can we use the user's logged-in browser? "Fetch prices" on the card page opens a **new Chrome instance** (no login), while the **Open** link in Sources opens a **new tab of the user's current Chrome** (logged in). Wanted: the same for pop fetching.
2. CGC and BGS have two kinds of "10": a plain 10 (not every sub-grade is a 10) and Pristine / Black Label (CGC Pristine 10, BGS Black Label: all sub-grades 10, extremely rare). Use the plain 10 only.
3. Can ACE and BGS population also be fetched?
4. Reverse holo: how is its price obtained? Newer sets (White Flare, Black Bolt, ...) also have **Poké Ball** and **Master Ball** reverse patterns of base-set cards. Example Lampent, White Flare (`pokemon:rsv10pt5-17`):
   - PriceCharting: `lampent-17` (normal), `lampent-reverse-17`, `lampent-poke-ball-17`, `lampent-master-ball-17`.
   - Cardmarket: `White-Flare/Lampent-V1-WHT017` (normal, and reverse when the card has the reverse badge), `White-Flare-Additionals/Lampent-V1-xWHT017` (Poké Ball), `White-Flare-Additionals/Lampent-V2-xWHT017` (Master Ball).

## 2. Analysis

### 2.1 Logged-in browser for pop (feedback 1, 3)

How it works today (`fetcher/`): the host fetcher starts system Chrome with its **own profile** `~/.moc-fetcher/profile` and drives it over CDP (port `FETCHER_CDP_PORT`). That is a second Chrome instance, separate from the user's daily Chrome; **Open** links are plain `<a target=_blank>` handled by the user's own Chrome, hence the difference the user saw.

Why not attach to the daily Chrome: since Chrome 136 `--remote-debugging-port` is ignored for the default profile, so CDP cannot be pointed at the user's normal Chrome without a second profile (which again has no login). Not an option.

Options:

| Option | Logged in as the user | Works unattended (daily update) | Cost |
|---|---|---|---|
| A. Log in **once in the fetcher's Chrome** (profile persists cookies); the fetcher already stops at a login page on manual runs (`waiting_login:<site>`, tab to front) | yes, in the fetcher window | until the session expires; then `login_timeout`, shown as "log in again" | none: a site entry + parser |
| B. **Extension in the user's own Chrome** (the repo already has one for Vinted: MV3, pinned id, origin-gated backend endpoints): the app opens the pop tab in the user's Chrome, the content script reads the table in that logged-in tab and posts rows to the backend | yes, the real daily session | no: user clicks "Fetch population" and a tab opens (same flow as Vinted publish) | a pop recipe per grader in `extension/`, an ingest endpoint |
| C. PSA public API with a token | token | yes | per cert only, not per card: rejected |

**Decision (proposed, user to confirm in the first session message): B for PSA, and for BGS / ACE if their research shows Cloudflare / search flow is easier in a real Chrome; A as the fallback; CGC stays on the fetcher (public, no login).** B is exactly what the user described (a new tab in the current Chrome), the pop run is manual anyway (decision "official pop is a manual job", Step 15), and no credentials are read or stored. Both routes share one parser per grader (HTML fixture in, rows out), so a grader can move between A and B without rewriting it: parsers live in the backend (`providers/pop/<grader>.py`, take HTML, tested with fixtures); the extension sends the **page HTML / rendered table** and the backend parses it. Keeps the extension thin and the logic testable.

Flow for B: Settings > Prices "Fetch population" (grader picker) -> `pop_fetch` job creates a queue of page URLs (set pages of the sets that hold our cards) -> opens `https://www.psacard.com/pop/...#moc-pop` in a new tab of the user's Chrome -> content script (only on the grader hosts, only with the `#moc-pop` hash) asks the backend for the next URL, waits for the table, sends the HTML, navigates to the next, stops on login / captcha / unexpected page and reports it ("log in to PSA in this Chrome", the job ends `partial`). Throttled (>= 3 s between pages), one run at a time, a Stop button as in Vinted.

BGS and ACE (feedback 3): yes in principle. Both are public after a Cloudflare check but search-driven (15A: no table before a query). That needs one real research pass with the Chrome tools **in the user's Chrome**: type a set / card query, record the result URL and DOM, save a fixture, decide per grader (feasible / link-only). Same bar as 15A: no login entered, no captcha solved, a handful of page loads.

### 2.2 The "10" rule (feedback 2)

Population cells (and Step 13 upside columns) use the **plain 10**: CGC "Gem Mint 10", BGS "10" (not Pristine / Black Label), PSA 10, ACE 10. Perfect 10 / Pristine 10 / Black Label counts are stored separately (`grade_pop_meta.<grader>.top`: `{perfect, pristine}` or `{black}`) and only appear in the tooltip ("+172 Pristine 10"). They never add to the 10 cell. This also matches price grade keys (`BGS10Black`, `CGC10Pristine` are already separate from `BGS10` / `CGC10`).

### 2.3 How the reverse holo price is obtained today (feedback 4), and the bug

Verified on `pokemon:rsv10pt5-17` (`GET /api/cards/...`): `variants = [normal, reverseHolofoil]`, `latest_price = {tcgplayer: {market: {raw: [normal, reverseHolofoil]}}, cardmarket: {market: {raw: ["_"]}}}`.

- **Catalog variants** come from the pokemontcg.io TCGplayer price keys (`providers/catalog/pokemontcg.py`, `variants = list(tcgplayer.prices)`), TCGdex flags (`normal`, `reverse`, `holo`) otherwise. There is no Poké Ball / Master Ball variant anywhere in the catalog.
- **Only TCGplayer has a per-variant price.** It is the only source with `variant` set (`normal`, `reverseHolofoil`, `holofoil`).
- **Cardmarket (catalog trend), PriceCharting, Cardmarket web, alt.xyz all write `variant = None`** (slot `_`) and describe the **base print only**. PriceCharting matching even penalises `[Reverse Holo]` style candidates (`VARIANT_PENALTY`), so the base page is picked on purpose.
- **Bug (`services/pricing.py` `price_entry`)**: a copy with variant `reverseHolofoil` asks the source for that slot; if the source only has `_`, the `_` (base print) price is returned **and is not flagged estimated** ("source has one price for every variant"). So a reverse holo is valued at the normal card's PriceCharting/Cardmarket price, silently. For commons the reverse is usually 2-5x the normal price; for Poké Ball / Master Ball patterns far more. The headline preference puts PriceCharting first, so the TCGplayer reverse price is not even used for the headline.
- The Compare sources table on the card page has one Raw row per source, no variant dimension.

Source facts for the new patterns (from the user's links, to verify in 16A):

| Variant | PriceCharting | Cardmarket | TCGplayer (pokemontcg.io) |
|---|---|---|---|
| Normal | `<set>/<name>-<n>` | `<Set>/<Name>-V1-<CODE><nnn>` | `normal` |
| Reverse Holo | `<name>-reverse-<n>` (own product, own price) | **same product as normal** (reverse badge, no separate price guide) | `reverseHolofoil` |
| Poké Ball | `<name>-poke-ball-<n>` | `<Set>-Additionals/<Name>-V1-x<CODE><nnn>` | not present (check) |
| Master Ball | `<name>-master-ball-<n>` | `<Set>-Additionals/<Name>-V2-x<CODE><nnn>` | not present (check) |

So per-variant prices are available from PriceCharting for all four, from Cardmarket for normal / Poké Ball / Master Ball (reverse = normal product, no own price), from TCGplayer for normal / reverse only.

## 3. Changes to make

### 3.1 Step 16: variant prices

**16A Stop valuing a variant at the base price (fix first, small).**
- `price_entry` / `price_for`: exact variant slot wins. A `_` slot is valid for a copy only when the copy's variant is the base print (None, `normal`, `holofoil`, or a card with a single variant). For `reverseHolofoil` / `pokeBall` / `masterBall` with no exact slot in that source: return the base price **flagged estimated** (`variant_est = true`), and **prefer another source that has the exact slot** (TCGplayer reverse) when the headline source has none. Order: exact in preferred source, exact in any source (preference order), base price estimated. The estimate stays visible everywhere `variant_est` is shown today (collection value, drawer, Singles) with a tooltip "base print price, no price for this variant".
- Tests first: reverse copy with TCGplayer reverse + PriceCharting `_`, with only `_`, with neither; normal copy unchanged.

**16B Variant vocabulary and discovery.**
- Canonical keys: `normal`, `holofoil`, `reverseHolofoil`, `pokeBall`, `masterBall` (existing keys unchanged; labels in FE: Normal, Holo, Reverse Holo, Poké Ball, Master Ball). One map in the backend (`services/variants.py`) and one in `web/src/lib/` (labels), nothing hard-coded elsewhere.
- Poké Ball / Master Ball are **not in the catalog**, so they are discovered from the price sources: the PriceCharting search for a card already returns all prints of that set + number (`Lampent #17`, `Lampent [Reverse Holo] #17`, `[Poke Ball]`, `[Master Ball]`); the variant tag of a candidate with the same number + base name + set is recorded as a discovered variant of the card (`cards.variants_found = {pokeBall: {source, url}}`). Cardmarket: a `<Set>-Additionals` product with the same name and `x<CODE><nnn>` confirms them (V1 = Poké Ball, V2 = Master Ball, to verify). Picker / drawer variant list = catalog `variants` union `variants_found`, never shown for cards where nothing was found. ~~Do not invent a static per-set list.~~ **Changed 2026-12-08 (user):** a small static list `BALL_SETS` in `services/variants.py` (Prismatic Evolutions, White Flare, Black Bolt; PriceCharting-sampled, sv1-me6 and swsh1-swsh12pt5 checked) adds Poké Ball / Master Ball to every card of those sets that has a reverse print, so the pickers show them without a lookup. The per-card discovery stays for anything else; add a set to the list when a new one appears.
- Verify (16A research step, live, with the Chrome tools): Lampent plus 2 more cards from different sets with these patterns, and one without (Poké Ball only, no Master Ball), to learn the tag spelling and whether V1 / V2 is stable.

**16C Per-variant fetch.**
- `AdapterResult` / `PricePoint.variant` already exist; adapters set it.
- PriceCharting: `source_match.pricecharting` keeps `variants = {variant: url}` next to the main url (the main stays the base print). Fetch the base page always; fetch a variant page **only if that variant is owned or wishlisted for the card** (collection / wishlist items carry `variant`), to keep page loads flat. A variant page that 404s / does not match = that variant `not_found`, base unaffected. `match.py` change: candidates with a variant tag are classified by tag (reverse / poke / master) instead of only penalised; the base match still refuses tagged ones.
- Cardmarket web: same idea for the Additionals products (V1 / V2). Normal and reverse share one product: its price is stored under `_` only; reverse has no own price there, so 16A falls through to PriceCharting / TCGplayer.
- alt.xyz: graded sold tiles whose title contains `Poke Ball` / `Master Ball` / `Reverse` are dropped for the base print (they would pollute graded prices); no separate graded variant prices in this step.
- TCGplayer (catalog): unchanged. If pokemontcg.io ever lists the ball patterns as keys, they flow through the same slots.

**16D UI.**
- Card page Compare sources: a variant switcher (Normal / Reverse / Poké Ball / Master Ball, only the known variants) beside the grade tabs; each source column shows that variant's price or "no price for this variant".
- Collection drawer, scan add sheet, wishlist: variant select lists the union from 16B.
- Singles / Collection tables: show the variant label when not Normal.
- Sources panel: PriceCharting row lists the matched variant URLs (Open per variant), "Reset match" resets all.

**16E Docs and tests.** pricing.md (variant section: sources per variant, the 16A rule, variant discovery), architecture.md, decisions.md, README, roadmap.

### 3.2 Step 15 amendments

- Replace the PSA question in `grading-pop-sources.md` with the section 2.1 decision (B proposed, A fallback). The 15A verdicts for CGC stay.
- **15B-CGC** first: fetcher site `cgc`, `providers/pop/cgc.py` (parser on the existing fixture), `grade_pop_meta`, `grader_sets`, precedence. "10" = Gem Mint 10 only; Pristine / Perfect in `meta.top` (section 2.2).
- **15C** `pop_fetch` job + UI, **15D** tooltips / `~`, as in the spec; the job's source per grader is `fetcher` or `extension` (section 2.1).
- **15E** (new) PSA, then BGS and ACE: research with the Chrome tools in the user's logged-in Chrome, fixtures under `tests/fixtures/pop/`, parser, extension recipe + ingest endpoint + queue (patterned on the Vinted queue), verdict per grader written to `grading-pop-sources.md`. A grader that is not feasible stays link-only with the reason written down. Extension version bump + reload instructions in `extension/README.md`.
- Step 13 spot check (PSA 10 of Mew ex 205 vs our number) is done here once PSA is readable.

## 4. Risks

- PSA pop markup behind the login is unseen: the first 15E task is reading it in the user's Chrome (user must be signed in to PSA in that Chrome before the session starts). If its layout needs per-card clicks, the set-level pages are used and the card is matched by number + name.
- Chrome extension pages are the user's real session: rate limit, no parallel tabs, stop on any challenge, never read cookies / storage, never type credentials.
- Variant discovery depends on PriceCharting titles; a wrong tag spelling hides a variant, it never creates a wrong price (16A still falls back, flagged).
- More page loads: bounded by "only variants the user owns / wishlisted".
- Existing copies with `variant` in `reverseHolofoil` will change value after 16A (usually up). Intended; mention in the progress log with one before / after example.

## 5. Docs to update after the build

`docs/pricing.md` (variants), `architecture.md` (pop providers, extension ingest, variants service), `decisions.md` (section "Variant prices, pop via logged-in Chrome (Steps 15-16)"), `grading-pop-sources.md` (verdicts, fixtures), `grading-population.md` (official pop, plain-10 rule), `grading-cert-pages.md` (link), `README.md`, `CLAUDE.md` (docs list, extension note), `extension/README.md`, `fetcher/README.md` (site `cgc`), `roadmap.md` (tick, progress log).

## 6. Order and acceptance

Order: **16A** (fix, tests, commit) -> **15B CGC** -> **15C** -> **15D** -> **15E** (PSA, BGS, ACE research + build; stop and ask only if a login or captcha blocks) -> **16B** -> **16C** -> **16D** -> docs. Small commits straight to `main`, tests first. At the end: `scripts/test.sh all` once, FE `tsc` and vitest, then `git push origin main` (deploys), then the summary.

Acceptance:
- A reverse copy is never valued at the normal price without the estimated flag; with a TCGplayer reverse price it shows that price (test).
- Lampent `pokemon:rsv10pt5-17`: variants Normal, Reverse Holo, Poké Ball, Master Ball discovered; owning a Master Ball copy fetches the PriceCharting master-ball page and values the copy from it; the Compare table switches variant.
- CGC official pop replaces PriceCharting's for matched cards; "10" is Gem Mint only; tooltip shows source + date + Pristine count.
- PSA pop is read from the user's logged-in Chrome tab through the extension (or the verdict says why not); BGS and ACE have a written verdict, and a parser if feasible.
- No credential read or typed, no captcha solved, no live network in tests.
