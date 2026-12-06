# Official grading population: sources (Step 15A research)

**Status:** research done 2026-12-06 with the user's Chrome (Chrome tools) and the host fetcher; **CGC and PSA built** (Step 15B-E), BGS and ACE not built. Spec: `manual-update-and-official-pop.md`. Cert pages (per slab) are in `grading-cert-pages.md`; this file is about the **per-card pop report**.
No login was entered anywhere. Rate: a handful of page loads per grader, by hand.

## Verdicts

| Grader | Verdict | Why |
|---|---|---|
| **CGC** | **built** (fetcher, rendered DOM; `providers/pop/cgc.py`) | Public, no login, robots `Allow: /`. Hierarchy pages + a per-set page with one row per print and all grades. Needs a real browser: the HTML from a plain GET is an Angular template without data. |
| **PSA** | **built through the user's Chrome** (extension v0.3.0, `providers/pop/psa.py`, fixtures `psa_*.html`; in the session used for research the pop pages were public, no login or captcha was touched; the fetcher alone still hits the login wall) | Original finding: | `psacard.com/pop/tcg-cards` redirects to `app.collectors.com/signin` ("Sign in or create an account", email first). The cert pages are free, the pop report is not (any more). Fetcher answers `login_timeout: unattended: login required`. Not entered, not bypassed. |
| **BGS** | **feasible per card (query-URL result pages in the user's Chrome), not built** | `beckett.com/grading/pop-report` is public (Cloudflare check clears in ~8 s, no login) but is a search box ("Search for a card, player, character, or set") on a client-rendered page; I did not get a result table in the time box. Site is "back online, some updates in progress" (banner). |
| **ACE** | **feasible per card (query-URL result pages, Livewire), not built** | `acegrading.com/pop` is public after the Cloudflare check; Livewire page with search + brand / set name / language filters, 1,509,694 cards graded; results load from the filters (no table before searching). The old guess `/population-report` is a 404. |
| **SGC** | **no (for now)** | `gosgc.com/population-report` is a 404; the real pop URL was not found (earlier notes: sgccard.com 301 to gosgc.com, cert lookup behind a Cloudflare challenge). Link-only. |

## CGC (verified)

- Pages (all server-routed, content rendered client side):
  - `https://www.cgccards.com/population-report/tcg/` -> games (Pokémon id 2, 13.6 M graded; "Last Updated 12/6/26").
  - `.../tcg/pok%C3%A9mon/2/` -> series (Original Series ... Scarlet & Violet id 842, Mega Evolution, Promotional).
  - `.../pok%C3%A9mon/2/scarlet-and-violet/842/` -> sets, e.g. `Scarlet & Violet 151 - MEW EN - English` = `.../scarlet-and-violet-151-mew-en/19754/` (139,503 graded).
  - Set page `...?page=N`, **50 rows per page, sorted by card number**; 151 has 11+ pages (Mew ex 205 is on page 8, page 11 is empty).
- Addressing a set: game id, series id, set id, slug; set names carry the code and language (`MEW EN`, `PAF EN`, `SV1EN`). Match ours by set name + printed code (our `sets.ptcgo_code`).
- Rows: **one row per print / variant**, not per card: `205/165 Mew ex (2023) Hyper Rare Holo` and `205/165 Mew ex (2023) Gold Metal - Ultra-Premium Collection` are separate, plus "Reverse Holo", "Cosmos Holo" etc. Card number is `205/165` (number / printed total). Match: number, then name, then the rarity word in the variant text; the Gold Metal / promo variants must not be summed into the base print.
- Two tables in the DOM (`table.ccg-data-table`): left = number, name + variant, total; right = one row per left row, columns **Perfect 10, Pristine 10, Gem Mint 10, Mint+ 9.5, 9, 8.5, 8, ... 1, AU, AA** (a blank cell = 0). So CGC's "10" has three buckets (Perfect 10 and Pristine 10 are above Gem Mint 10).
- Real numbers for Mew ex 205 Hyper Rare Holo (2026-12-06): Pristine 10 = 172, Gem Mint 10 = 1,292, 9.5 = 476, 9 = 1,440, 8.5 = 501, 8 = 183 (total 4,165, includes AU 12). Fixture: `tests/fixtures/pop/cgc_151_page8.html` (rendered DOM reduced to the 3 Mew ex rows, with the note on top).
- Access: plain GET returns 200 and robots allows, but the data is not in that HTML (Angular template, no XHR seen in the network log either, so it is injected from inline state): **read it through the fetcher** (real Chrome, a new fetcher site `cgc` for `cgccards.com`, wait for `table.ccg-data-table tbody tr`). One page = one 50-row slice, so a set is 4-12 requests.
- Update frequency: "Last Updated" shown per list (daily on the hierarchy pages). ToS not read in full; robots allows all.
- Mapping to our `grade_pop.CGC` (1..10): `10` = Gem Mint 10 (+ Pristine 10 + Perfect 10 as one "10"? decision for you, see below), `9` = 9, `8` = 8; the half grades (9.5, 8.5) are not in the 1..10 integer array.

## PSA (blocked by login)

- URL pattern (from the cert notes and PSA's site): `https://www.psacard.com/pop/tcg-cards/<year>/<set id>` and per card pages; census is monthly. All of it now redirects to `https://app.collectors.com/signin?b=psa&r=...`.
- Nothing was read, so no fixture. Options for you: (a) log in once in the fetcher's Chrome profile (`~/.moc-fetcher/profile`) with your own account and let the fetcher reuse the session (the fetcher already supports "waiting for login" on manual runs), (b) accept PriceCharting as the only PSA source, (c) use PSA's public API with a token you create (per cert, not per card; rejected earlier).
- Step 13 spot check done through the user's Chrome: PSA 10 Mew ex 205 = 6,116 officially vs PriceCharting's earlier 5,563; array order ascending, last = 10.

## Step 13 spot check, as far as possible

PriceCharting's `pop_data` array order was checked only against its own chart. Cross-check with the official CGC page (different date, so numbers differ a little): our fixture has `cgc: [0,0,0,1,3,15,66,642,1363,1355]` (grades 1..10, 10 = 1355, 9 = 1363); CGC's own report today gives 9 = 1,440 and Gem Mint 10 = 1,292 (+172 Pristine). Same shape (9 > 10, 8 = 183 vs 642 is the one that differs: PriceCharting's 8 probably lumps 8 and 8.5, 9.5 into neighbours). Order **ascending, last = 10 confirmed for CGC**; PSA still unconfirmed against psacard.com.

## BGS and ACE (what is known)

- BGS: public page, Cloudflare check, a search field; the cert lookup already works through the fetcher (`beckett` site). A pop result probably shows per grade (BGS 10 Pristine / Black Label are separate in the report). Needs one more session (type a query in the real page, watch the result URL and the DOM) before a verdict.
- ACE: public page after the Cloudflare check, filters by brand, set name, language; the cert pages already carry a per-card pop block (`grading-cert-pages.md`), which is per cert only.

## Answers (user, 2026-12-06) and next

- PSA: the user signs in to PSA in their own Chrome; the pop is read in that session through the extension (`docs/variant-prices-and-pop-login.md` 2.1), fetcher-profile login as fallback.
- CGC / BGS: "10" = plain 10 only; Pristine / Black Label in the tooltip.
- BGS and ACE: research once more, in the user's Chrome (Step 15E).

## Open questions for you (answered above)

1. PSA: which option above (a / b / c)?
2. CGC "10": show Gem Mint 10 only, or Perfect + Pristine + Gem Mint summed? (Recommendation: Gem Mint only, matching how PriceCharting/PSA 10 is compared, plus Pristine shown in the tooltip.)
3. BGS and ACE: one more research session each (hours of fiddling, fragile), or skip them and build CGC (+ PSA if you pick a)?
