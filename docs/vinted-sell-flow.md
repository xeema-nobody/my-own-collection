# Vinted sell flow (researched 2026-11-11, vinted.nl, English UI, logged-in account)

Read-only walk of `https://www.vinted.nl/items/new` (nothing uploaded, nothing published). Used by roadmap Step 6e (assisted publish: Claude in Chrome fills the form, the user presses Publish; no credentials stored).

## Form fields (order on the page)

| Section | Field | Kind | Notes |
| --- | --- | --- | --- |
| Photos | Upload photos | button / file input | Up to **20 photos** per listing (Vinted Help Centre summary). Not tested live; first photo = cover. |
| About your item | Title | textbox "Tell buyers what you're selling" | 6c limit constant 100 not verified on the form. |
| About your item | Description | textbox "Tell buyers more about it" | 6c limit constant 2000 not verified on the form. |
| Item details | Category | searchable picker | Search "trading card": **Hobbies & collectables > Trading cards > Single trading cards** (others: Trading card lots, Card decks, Uncut card sheets). |
| Item details | Brand | searchable picker | Appears after the category. "Popular brands" list has **Pokémon**, Topps, Panini, Yu-Gi-Oh!. |
| Item details | Condition | picker | Appears after the category. Options: **New with tags, New without tags, Very good, Good, Satisfactory**. |
| Pricing | Price | textbox, placeholder "€0.00" | EUR. |
| Shipping | Parcel size | radio cards | **Small** (large-envelope size, "Recommended" for cards), Medium (shoebox), Large (moving box). Buyer always pays postage. |
| Footer | Save draft / Upload | buttons | "Upload" = publish. The assisted flow must stop before it. |

Dependent fields (Brand, Condition, Shipping) only exist after a category is chosen. Leaving the page with edits triggers a browser "Leave site?" dialog: the fill step must not navigate away mid-fill.

## Decided mapping (user, 2026-11-11)

- Category: **Single trading cards** for raw and graded (decks later use "Card decks").
- Brand: **Pokémon** (other TCGs later).
- Condition: raw -> **Very good**; graded (slab) -> **New without tags**. Editable per item in the confirm table.
- Parcel size: raw -> **Small**, slab -> **Medium**; editable per item.
- Title: card name, number, set, condition or grader + grade (user thinks the limit is ~200; verify on the form, the 6c constant is 100 until then).
- Description: short, natural card description (name, number, set, condition) plus a common service line ("shipping fast and with care").
- Price: EUR, from the per-item confirmation table (suggested price, user can edit).
- Publish: user confirms per item **in our app**; Claude then fills and uploads in the logged-in browser (user decision, amends the earlier "user presses Publish"). Update: the stored Vinted link opens that item's edit page. The item link is read from the Vinted page after publishing and saved on the stack's Vinted listing.

## Form hooks (from the pasted DOM)

Stable `data-testid`s: `add-photos-input` (hidden `input[type=file]`, accepts jpeg/gif/png/webp, multiple), `title--input`, `description--input`, `catalog-select-dropdown-input` (category), `brand-select-dropdown-input`, `category-condition-single-list-input`, `price-input--input`, `1|2|3-package-size--cell` (Small/Medium/Large), `upload-form-save-draft-button`, `upload-form-save-button` (Upload).

## Not verified / fragile

- Photo limit 20 comes from the Help Centre, not from the uploader.
- Title / description character limits (check by typing past the limit).
- Vinted may change labels or pickers; the fill recipe should address fields by visible label, not position.
- Other Vinted domains (.fr, .de) have other UI languages.

## Fill / upload recipe (Claude session with Chrome; slice 3, dry run first)

Queue API (backend, `http://localhost:8100`, no auth): `POST /api/publish/queue/next` claims the oldest confirmed item (state `publishing`, returns `payload`, `mode`, `open_url`, `files` = photo paths relative to the repo root, cover first) or `null`. Report with `POST /api/publish/queue/{id}/result` `{"state":"published","url":...}` or `{"state":"failed","error":...}`; `POST .../release` gives the item back untouched (use it when stopping). A published result saves the stack's Vinted listing (Listed + link) itself; no separate `PUT /sale` is needed. One item at a time: `next` refuses (409) while one is still `publishing`.

Per item, in the user's logged-in Chrome, one tab:

1. Claim: `next`. Empty = stop. Use `payload` exactly as confirmed; never edit text or price.
2. Open `open_url` (`/items/new`, or the edit page when `mode` is `update`; the edit-page path `/items/{id}/edit` is derived from the stored link and is unverified: if it 404s, release the item and tell the user).
3. Stop and tell the user on any login prompt, CAPTCHA, verification or unexpected dialog. Never solve or dismiss them blindly. Release the item.
4. Photos (create only; on update leave existing photos unless the user asks): the file tool must be given absolute paths (`<repo root>/` + `files[i]`), set on `[data-testid=add-photos-input]` in one call, cover first, max 20. Wait until all thumbnails show.
5. Fill by `data-testid` (re-check on the page; fall back to the visible label if one changed): `title--input`, `description--input` (type, do not paste via script), then category: `catalog-select-dropdown-input` -> search "trading card" -> Hobbies & collectables > Trading cards > Single trading cards; then brand `brand-select-dropdown-input` -> Pokémon; condition `category-condition-single-list-input` -> `payload.condition`; `price-input--input` -> price in euros with a comma or dot (`1500` cents = `15.00`); parcel `1|2|3-package-size--cell` = small|medium|large per `payload.parcel`.
6. Read every field back from the page and compare with the payload. Any mismatch: fix, or fail the item.
7. **Dry run**: stop here and show the user (screenshot). Do not click Upload / Save. Release the item (`release`) so it stays confirmed.
8. **Real run** (only after the user's OK for the first Upload): click `upload-form-save-button` (update: the save button of the edit form), wait for the redirect to the item page, read the item URL from the page address, report `published` with that url. If the click leads anywhere unexpected (error banner, bot check), report `failed` with the text and stop.
9. Do not navigate away mid-fill (Vinted raises a "Leave site?" dialog). Next item only after the previous one is reported.

Limits to verify on the form during the dry run (type past the limit, read the counter / error): title (user thinks ~200; app payload accepts up to 200, listing pack still cuts at 100), description (pack cuts at 2000).

## Verified in the first real runs (2026-11-11, 3 cards published)

- The file tool accepts the absolute `publish_tmp/<id>/NN.jpg` paths; `add-photos-input` takes both photos in one call, first = Main.
- Vinted fills **category (Single trading cards) and brand (Pokémon) itself** from the title; only check them. Condition and price stay to do. Category path on the item page: Hobbies & collectables > Trading cards > Single trading cards.
- Choosing **New without tags** opens a dialog "Item must be unused" offering "Very good": raw cards use Very good (the app default), so no dialog. Never click through it blindly.
- Click the fields by `find` ref, not by pixel coordinates (the layout shifts after the photos upload; one description typed into nothing). Typing works with emojis and newlines; read every field back by `data-testid` after typing. Vinted formats the price to "€7.00" on blur.
- **After Upload Vinted redirects to the member profile (`/member/<id>?promo_shown=true`) with an "Item listed" popup, not to the item page.** Find the new item there: the newest link `a[href*="/items/"]` whose title starts with the card title; open it and take the canonical URL (`/items/<id>-<slug>`). That is the url reported to the queue.
- **Title and description limits are not verifiable on the form**: no `maxlength`, no counter, no error on input or blur up to 300 / 5000 characters. They only show on submit. Payload caps stay 200 / 5000; the pack cuts at 100 / 2000.
- **Edit page verified 2026-11-11 (first real update, Spiritomb 4.00 -> 4.50):** `/items/{id}/edit` opens the filled form (photos, title, description, price `price-input--input`, Save button). Change only the price, read back, click Save: Vinted redirects to the member profile (item shows "Processing"), the item URL stays `/items/<id>-<slug>` unchanged; report that same url. Triple-click on the price field by pixel worked after the layout settled; a first attempt failed with "Cannot access a chrome-extension:// URL of different extension" (another extension's popup had focus); a fresh tab group fixed it.

## Chrome extension (primary, built 2026-11-12)

`extension/` runs the same recipe inside the user's own logged-in Vinted tab (see `extension/README.md`, decisions.md). `recipe.js` is the port of `recipe.py`: same data-testids, guards (login URL, CAPTCHA text, 404, open dialog, missing auto-fill, read-back mismatch) and update mode (title / description / price only). Photos come from the app as blobs and are set on `add-photos-input` via DataTransfer. Dry run = popup toggle (default on). Proven live 2026-11-12: update flow (dry run + real). Not yet proven live: create (photos, condition picker, parcel cell), slab dialog.

## Host publisher script (secondary, built 2026-11-12, no Claude)

`scripts/publish.sh [--dry-run] [--max N]` runs this recipe with Playwright in the fetcher Chrome profile (`fetcher/fetcher/publisher/`: `recipe.py` steps, `runner.py` queue loop, CLI `python -m fetcher.publisher`). On demand only, default 1 item per run, daily cap `FETCHER_PUBLISH_MAX_PER_DAY` (10), random pauses, `FETCHER_PUBLISH_MIN_GAP_S` between items. First time: `scripts/publish.sh --login` opens https://www.vinted.nl/ in that profile; log in by hand (never stored by the script). Update mode fills title, description and price only (verified flow); create mode also photos, condition and parcel, and only checks that category / brand were auto-filled. Any login, CAPTCHA text, open dialog (incl. 'Item must be unused'), 404, missing auto-fill or read-back mismatch releases the item and stops the run (screenshot in `~/.moc-fetcher/failures`). After Upload, a missing redirect or missing item on the profile marks the item `failed` (not re-queued, check Vinted). **Not yet proven live:** condition picker option click, parcel cell click, slab condition (dialog -> released). The old Claude recipe above stays the fallback.

## Selling decks (2026-11-14, unproven)
Deck listings (Decks > Sell decks) use the same queue and extension. Payload category `Card decks` (editable on the listing), condition `Good`, parcel `medium`, brand Pokémon, photos from the listing. The extension recipe now compares the auto-filled category with the payload's category (it used to be hard-coded to single cards). **Dry run needed first:** Vinted may not auto-fill "Card decks" from the title. Queue one listing with Dry run ticked; if the guard says `category not auto-filled as expected`, the category must be picked by hand in the recipe (or the label fixed in the listing). Do not Upload for real until the dry run passes and you OK it.

## Mystery products (2026-11-24, unproven)
Mystery boosters / boxes (Others > Mystery products) use the same queue with item id `mystery:<id>`: payload category `Trading card lots` (editable on the product), condition `Good`, parcel `medium`, brand Pokémon, photos = the 3 generic images plus your own. The extension only checks that Vinted auto-filled this category from the title (`Mystery booster - N cards`); not verified, a dry run is open. Text never reveals the contents.

## Sealed products (2026-11-12, unproven)
Sealed stacks go through the same queue. Pack defaults: title `<product> - sealed`, condition **New with tags**, parcel **medium**, payload category `Sealed trading card products`. Not verified on Vinted: which category Vinted picks from that title and whether it offers the same condition list. The extension recipe still requires the auto-filled category to contain `single trading cards`, so a sealed CREATE stops with `category not auto-filled as expected` and releases the item. Next: user dry run of one sealed stack, report the category Vinted shows, then loosen the recipe check per product kind.

## Removing the app's Vinted record (2026-11-13)
After withdrawing an item on Vinted, use "Remove Vinted record" in the collection drawer (Sale > Vinted). It only clears the app's side (queue history becomes `removed`, the Vinted listing leaves the sale); "Publish on Vinted" then creates a new listing.

## First real extension create (2026-11-13)
Proven live (Kleavor V). After Upload Vinted shows a success dialog ("Item listed ... uploading more items speeds up sales") over the profile page. The recipe's dialog guard treated it as unexpected and marked the item `failed` although the listing existed. Fix: in the `uploading` step `env.allowDialog = ["item listed"]` lets that one dialog pass (never dismissed); every other dialog still stops the run. The failed entry was repaired through `publish_queue.report` with the real item URL. If an item ever shows failed but is on Vinted: check the profile, then repair the same way (state publishing -> report).

## Bug 2026-12-04: "uploaded item not found on the profile page" although the listing exists (FIXED 2026-12-04)
**Fixed 2026-12-04** as planned below: `recipe.findItemLink(doc, knownIds)` (highest unknown id over `a[data-testid$='--overlay-link']`, fallback any `/items/` link; the `uploading` step reads known ids from `GET /api/publish/queue?state=published&state=failed` and polls up to ~15 s), `readurl` requires the item page h1 to equal the payload title (else Guard "item on profile is not the one uploaded") and reports `link[rel=canonical]`; backend `report()` accepts `published` from `failed` (url required, must be `https://www.vinted.nl/items/<id>...`, else 422; other states still 409); Settings > Data and the pack drawer show **Mark as published** on failed rows, Retry on a failed row warns first. Tests: `extension/test/recipe.test.js`, `tests/trade/test_publish_queue.py`, `PublishQueue.test.tsx`. Reload the extension in `chrome://extensions` after pulling.

Real run, 5 Singles queued, first one (Imposter Professor Oak, Celebrations: Classic Collection 73) was uploaded and live (`/items/11087385581-...`) but the queue entry went `failed` with "uploaded item not found on the profile page" (banner: "marked failed: check Vinted").

**Cause (verified live on the profile, 2026-12-04):** `findItemLink` looks for an `a[href*='/items/']` whose `title` attribute / text starts with the card title. On the member profile Vinted now renders every card link as an empty overlay: `<a data-testid="product-item-id-<id>--overlay-link" href="https://www.vinted.nl/items/<id>">` with **no title attribute, no aria-label, no text, and no slug in the href**. The card body only shows views, favourites and price (own profile). So the title is nowhere in the profile DOM and the match can never succeed (the first real create, Kleavor V on 2026-11-13, ran before this markup). Titles are fine (item page h1 equals the payload title exactly, colon included) and the cards were already rendered (11 item links after 2.5 s), so it is not a timing problem.

**Facts for the fix:**
- Newest listing is the first card in the grid and has the highest numeric id (`11087385581` vs `9242890736`); a just-uploaded item shows with "Bump" / "Processing".
- `GET /items/<bare id>` redirects to the canonical `/items/<id>-<slug>`; `<link rel="canonical">` on the item page carries the slug URL. The item page `h1` (and `document.title`) is the exact listing title.
- Dangerous consequence today: the upload happens before the failure, so every remaining queue item would also be uploaded and marked failed, and **Retry would create a duplicate listing**. A failed entry cannot be repaired via `/result` (the backend requires state `publishing`).

**Fix plan (built):**
1. `recipe.findItemLink(doc, knownIds)`: collect `a[data-testid$='--overlay-link']` (fallback `ITEM_HREF`), parse the numeric id from the href, ignore ids in `knownIds` (ids of all published / failed queue urls for the same user, passed by the content script from `GET /api/publish/queue`), return the href with the highest id. Poll up to ~15 s for the grid instead of one check after 2 s.
2. `readurl` step: after navigating to the candidate, the page h1 / title must equal the payload title (trimmed, case-insensitive) else Guard "item on profile is not the one uploaded" (still marked failed, no wrong URL ever reported). Report the canonical URL (`link[rel=canonical]`, else `location.href` without query / hash).
3. Backend: `report()` accepts `published` also from `failed` (repair), nothing else changes; Settings > Data failed rows get a **Mark as published** action (paste the item URL, validated as a `vinted.nl/items/<id>` URL) next to Retry, and Retry on a failed row whose error is the profile one warns "check Vinted first, Retry creates a second listing".
4. Safety: when a run hits any failure after Upload was clicked (`uploading` / `readurl`), the run stops (already so) and must not auto-continue; keep that.
5. Tests: recipe.test.js with the real overlay-link markup (no title, bare id href, several ids, known ids excluded, empty grid), the title check, backend report-from-failed, FE Mark as published.
6. One-off repair of the existing failed entry (Imposter Professor Oak) with the real URL via the new action, and the 4 waiting items stay waiting. **Do not press Publish waiting or Retry before the fix is in.**

## Upload blocked by a form validation error (2026-12-04)
Vinted rejects some titles on submit (e.g. too many capital letters, Zacian LV.X / SWSH135); the page then stays on the form and the run ended with "no redirect after Upload: <page header>". The extension now reports Vinted's own message (`recipe.formErrors`: aria-invalid fields + error texts) instead. The entry is marked failed (check Vinted: nothing was uploaded in this case); edit the title in the pack drawer, then Retry. Queue rows show the error text only while failed. The exact capitals rule is not known: no automatic title rewrite yet.

## Bug 2026-12-04b: id pick still reports "uploaded item not found on the profile page" (Cleffa copy 2) - analysis, plan, **fixed 2026-12-04 (extension 0.2.0)**
Real run after the first fix: Cleffa (copy 2) was uploaded and live (`/items/11087738719-cleffa-celebrations-classic-collection-20-near-mint`), the "Item listed" dialog was open on the profile, banner "uploaded item not found on the profile page (marked failed: check Vinted)". Repaired by hand with Mark as published (copy 2 listed).

**Verified live afterwards (read-only, Chrome):**
- Profile `/member/132135326` has 10 `a[data-testid$='--overlay-link']` cards, newest first, hrefs are **relative** (`/items/11087738719`), Cleffa is the highest id and not among the known ids (known = Oak `11087385581` and older). Item page h1 and `link[rel=canonical]` match the payload title / slug URL exactly. So the pick logic (highest unknown id) and the title check are right **for the settled page**; opening the card by id is what the user suggested ("click it to see the url"), and that is what `readurl` already does (navigates to the candidate, reads canonical).
- Vinted's JSON API (`/api/v2/wardrobe/<id>/items`) answers 403 to a plain same-origin fetch (needs Vinted's own CSRF / anon headers): not an option, and not worth fighting.

**Not proven (cannot be reproduced without uploading):** why the poll saw no new card for the whole window. Candidates, most likely first:
1. The page was still the old content script (extension not reloaded, or the Vinted tab predates the reload): the old code fails immediately with the same message. The message is identical in old and new code, so the failure cannot tell them apart. Fix: show the extension version in the banner and popup, and bump it (0.1.0 -> 0.2.0) so a stale build is obvious.
2. The grid renders only after the first paint of the profile / after the success dialog (card list lazy / hidden behind the dialog, "Processing" card without overlay link yet) and 15 s was not enough or the list needed a nudge.
3. Race on the queue read (known ids) - unlikely, the entry had no url.

**Plan (extension/content.js, recipe.js, manifest, popup, FE):**
1. Diagnostics: on "not found" the Guard message carries what was seen: `overlay=<n> items=<n> ids=[first 5] known=<n> waited=<s>s ext=<version>` (helper `recipe.describeProfile(doc, known)`), so the next failure explains itself.
2. More patient and sturdier search: poll up to 30 s, scrolling the page top / grid into view each few seconds (lazy render), then **one reload** of the profile (run state flag `reloaded`, so no loop) and another 20 s, then fail.
3. Extension version in the banner text and popup; bump manifest to 0.2.0; README step "reload the extension AND refresh the Vinted tab".
4. Failures after Upload are tagged "after Upload:" and the failed row (Settings > Data, pack drawer, stack Publication block) shows "Upload was clicked: probably live on Vinted, check your profile, then Mark as published (Retry creates a second listing)". The stack Publication block (Failed state) gets the same Mark as published action as the queue row (today only Remove Vinted record / Publish).
5. Tests: recipe.test.js (describeProfile with real overlay markup, relative hrefs, empty grid), FE tests for the hint and the Publication block action.
6. Docs: this section -> fixed, extension/README.md, roadmap 6e + changelog, decisions.md, docs/README.md.

**Built (2026-12-04):** `recipe.describeProfile`; `uploading` step polls 30 s (scroll nudge every ~3 s, the "Item listed" dialog is never dismissed), one reload of the profile (run flag `reloaded`, reset when `readurl` starts), 20 s more, then Guard "uploaded item not found on the profile page (overlay= items= ids=[..] known= waited=<s>s ext=<version>)"; every failure after Upload is prefixed "after Upload: " and still stops the run; manifest 0.2.0, `v<version>` in banner and popup; failed rows with "after Upload:" show the "probably live" hint (queue list in Settings > Data and pack drawer); the stack Publication block gets Mark as published for a failed entry. Tests: `extension/test/recipe.test.js`, `PublishQueue.test.tsx`, `SalePanel.test.tsx`. Reload = chrome://extensions reload AND refresh Vinted tabs.

## Auto-start on confirm (analysis + plan 2026-12-04, **built 2026-12-04**, extension 0.2.1)

### Problem (solved)
Publishing one card takes two manual stages: (1) Listing pack drawer > "Confirm publish on Vinted" only writes a `confirmed` entry into `publish_queue` ("Confirmed: waiting for the Claude session"); (2) the user then goes to Settings > Data > "Vinted publish queue" and presses **Publish waiting (n)**, which opens `https://www.vinted.nl/items/new#moc-publish` so the extension starts a run. Stage 2 is pure friction: the confirm click is already the user's approval (decisions.md "Assisted Vinted publish"), and nothing else is decided in stage 2.

### Goal
Confirming a row also starts the extension run right away. The queue stays the single source of truth and the fallback: nothing is removed, a confirm that does not start a run (extension missing, popup blocked, logged out, run failed) leaves the entry `confirmed` / `failed` exactly as today and "Publish waiting" still works.

### How the pieces work today (verified in code)
- `POST /api/publish/confirm` only queues. The app never drives the browser; only a human-opened tab with `#moc-publish` starts a run (`content.js main()`: no run in this tab + hash `#moc-publish` -> `bg start` -> step `claim`).
- The run claims with `POST /api/publish/queue/next` (atomic `confirmed -> publishing`, 409 while another entry is `publishing`), fills, uploads, reports, waits 90-135 s (cap 10 real uploads/day, `DEFAULTS` in `background.js`) and claims the next `confirmed` item; "queue empty" ends the run.
- `ListingPackDrawer.tsx` is the only caller of `api.publishConfirm`, and its queue query (`["publish-queue"]`, every 5 s while open) already holds the `publishing` entries.
- `VINTED_PUBLISH_URL` is exported from `PublishQueue.tsx`; "Publish waiting" is `window.open(VINTED_PUBLISH_URL, "_blank")`.

### Analysis: what has to be solved
1. **Start trigger.** The simplest correct trigger is the one that already exists: the app opens `VINTED_PUBLISH_URL` after the confirm call succeeded. No new permission, no `externally_connectable`, no native messaging; the extension contract does not change.
2. **Popup blocker.** `window.open` must run inside the click's user activation (Chrome keeps it ~5 s). The confirm call is a fast local request, so opening in `onSuccess` is fine; `window.open` may still return `null` (blocked): then keep the "waiting" status and show a hint, never an error. Do not open before the API answers (a failed confirm must not start anything).
3. **A run may already be active (real bug found while analysing).** `background.js` `start` blindly overwrites `run` with the new tab (`{ ...msg.run, tab }`) and `main()` only checks `state` for its own tab. A second `#moc-publish` tab therefore **hijacks the run state** and two tabs can upload at the same time (breaks the 90-135 s gap and the daily-cap accounting). Auto-open makes this likely (confirm several rows in a row), so the guard is part of this change, not optional.
   - App side (cheap, avoids tab churn): open a tab only when the queue shows no `publishing` entry. The running tab claims the new `confirmed` item after its gap by itself.
   - Extension side (safety, stale data / races): `start` refuses when a run exists whose tab is still open on vinted.nl (`chrome.tabs.get`). The extra tab shows a banner "A publish run is already working in another tab; this item stays queued and is taken next" and the service worker closes that tab after ~4 s (`chrome.tabs.remove(sender.tab.id)`, needs no extra permission). A run whose tab is gone (closed / crashed) is stale and is replaced (the previous behaviour).
4. **Race at run end.** If the active run is just finishing ("queue empty") when the new item is queued, the item stays `confirmed`. Acceptable: it is the existing fallback (Publish waiting); the status text says so.
5. **Dry run.** The popup toggle (default ON) is read by the extension, the app cannot know it. With dry run on, an auto-started run fills, releases the item (back to `confirmed`) and stops. Correct but surprising, so the drawer says: "The extension's Dry run option decides whether it really uploads." Not changed.
6. **Opt-out.** A checkbox in the drawer, "Start publishing right away", default ON, stored in `localStorage` (`moc.publish.autostart`), so batch-confirming without tabs is still possible. No backend setting needed.
7. **Which flows.** Anything confirming through the Listing pack drawer: Singles, slabs, sealed, Reprice "Update on Vinted" (same drawer). During implementation check `SellDecks` / mystery "Queue for Vinted": if they have their own confirm button that queues, reuse the same helper and checkbox; if not, leave them out and note it.
8. **Unchanged on purpose:** queue states and endpoints, Publish waiting, Cancel / Release / Retry / Mark as published, the guards after Upload (failure stops the run), stored-link updates, daily cap, gaps, per-row confirm as the only approval. No auto-retry of failed items.

### Changes
**Web (`web/src`)**
- `components/collection/PublishQueue.tsx`: add exported helper `startVintedRun(): boolean` (`window.open(VINTED_PUBLISH_URL, "_blank")`, true when a window came back); "Publish waiting" uses it too.
- `components/collection/ListingPackDrawer.tsx`: `startNow` state (localStorage, default true) + checkbox "Start publishing right away" next to the confirm button area; in the confirm mutation `onSuccess`, when at least one result is `ok`, `startNow` is on and no queue entry is `publishing`: `startVintedRun()`; `false` -> note "Your browser blocked the Vinted tab: use Settings > Data > Publish waiting". Status line for a confirmed entry: "Confirmed: publishing starts in the Vinted tab. If nothing happens, press Publish waiting in Settings > Data." (keep "Claude is publishing this now" for `publishing`). Dry-run hint text under the checkbox.
- `SalePanel.tsx`: its "Waiting for the Claude session" wording follows the same text.
- Tests: `ListingPackDrawer.test.tsx` (opens the URL after a successful confirm; not when a row is refused; not when the checkbox is off; not when an entry is `publishing`; blocked window shows the hint), `PublishQueue.test.tsx` (helper), `SalePanel.test.tsx` if the text changes.

**Extension (`extension/`, version 0.2.0 -> 0.2.1)**
- `background.js`: `start` returns `{ ok: false, busy: true }` when a live run exists in another open vinted.nl tab, else stores the run and returns `{ ok: true }`; new message `closeTab` (`chrome.tabs.remove(sender.tab.id)`).
- `content.js main()`: handle `busy` (banner, wait ~4 s, `closeTab`, do nothing else; never touches the queue). Banner / popup show 0.2.1.
- `manifest.json` / `package.json` version 0.2.1. Logic that can be pure goes into `recipe.js` (e.g. `isLiveRun(run, tabExists)`) so `extension/test/recipe.test.js` covers it with jsdom; the service-worker part stays thin.
- No new permission, no backend change.

**Backend:** none. (`/api/publish/queue/next` already refuses a second concurrent claim with 409.)

**Docs to update when built:** this section -> "built" with the date; `extension/README.md` (Start: confirm starts the run, the busy-tab behaviour, version 0.2.1, reload + refresh Vinted tabs); `docs/README.md` Vinted usage; `docs/roadmap.md` 6e line + changelog row; `docs/decisions.md` "Auto-start on confirm" entry; `docs/architecture.md` if it describes the Publish waiting step.

### Verification (after build)
1. Unit: vitest FE + extension (`cd extension && npm test`), `scripts/test.sh fe` on changed files, `tsc`.
2. Live, dry run first (popup Dry run ON): confirm one card -> a Vinted tab opens by itself, banner "DRY RUN OK", item back to `confirmed`. Confirm a second card while the first tab still runs -> no second tab (queue shows `publishing`); force the race by confirming with the checkbox off, then on in two quick clicks -> the second tab shows the busy banner and closes.
3. Real run only with the user's OK: one card confirm -> published without touching Settings.
4. Fallback checks: extension disabled / popup blocked -> entry stays `confirmed`, Publish waiting works.

### Risk
Unattended-looking start is still user-initiated: the click that confirms is the click that starts, the run only takes items the user confirmed, one at a time, with the same gaps and daily cap (decisions.md "Marketplace terms"). No credentials, no new automation surface.

### Built 2026-12-04
As planned. Deviation/extras: `isLiveRun(run, tab, askerTab)` lives in `recipe.js` (loaded into the service worker with `importScripts`); the helper `startVintedRun` plus `useAutoStart` / `AutoStartToggle` (shared checkbox) sit in `PublishQueue.tsx`. SellDecks and Mystery have their own "Queue for Vinted" buttons (other endpoints, no queue data in the component): they reuse the helper and checkbox but cannot check for a `publishing` entry; the extension's busy-tab guard covers that case. Live dry-run verification (list above) is up to the user.

## Bundle offers (2026-12-07)
**Which copy is sold:** for a stack with several copies the dialog pre-selects the copies that are published; click the copy chips to sell others (e.g. copies 1 and 3 of 3). The sold copy leaves the list with its listing, photos and queue entry; the other copies are renumbered and keep theirs. Nothing is updated on Vinted: remove the listing there yourself. Leave **fees and shipping empty** on Vinted (the buyer pays them): you receive the sold price. The history (Settings > Data and the stack's **Sold** list) shows the copy and that it was published on Vinted.

When a buyer picks several of your publications and you agree on one price (offer, counter, accepted), do not sell the items one by one. In the app: Collection (the kind page of the items), tick the stacks, **Sell as bundle**, type the agreed total (platform Vinted, add Vinted's fees and your shipping if you want the profit exact), put the offer in the note ("offer 10, counter 12") and confirm. Each item gets its share of the price in proportion to its listing price (so P/L per item stays right), the bundle is one sale in the Sales report, and the dialog lists other platforms that still show the items so you can delist them. Items on different pages (a card and a sealed box in one offer) cannot be bundled yet: sell the group of each page as its own bundle and split the total by hand (cross-kind bundles are item 18H of `docs/bundles.md`). Buying a lot: **Bundle purchase** on the same bar.

**Step 19 (2026-12-07):** the Vinted publish queue moved from Settings > Data to **Trade > Vinted queue** (`/trade/queue`); `/settings?tab=data#publish-queue` redirects there. Reprice is **Trade > Listings**.

## Republish (built 2026-12-08, extension 0.4.0, not yet proven live)
Delete the old item and publish it anew (Step 21, spec `docs/vinted-republish.md`). Queue mode `republish`; the extension runs `claim` (opens the stored item page) -> `delete` -> `waitgone` (random 20-30 s) -> `verifygone` (up to 2 re-checks, 15 s apart) -> `gone` (`POST /api/publish/queue/{id}/deleted`, entry becomes a plain create) -> the normal create steps on `/items/new`.

**Selectors are NOT captured** (slice 21A skipped: it needs the user's OK to open an item). Built on what the user's screenshots show, by visible text: the Delete button = a `button` / `[role=button]` with exact text `Delete` outside any dialog; owner page check = `/items/<id>` path of the stored link plus an element whose text contains `Edit listing`; the modal = a shown `[role=dialog]` / `alertdialog` whose text contains `delete item` and `not sold`, its button with exact text `Delete` (Cancel is never clicked). Gone = 404 text, path no longer `/items/<id>`, or no `h1`. If Vinted changes these texts the run stops with a Guard (nothing is deleted unless the page and modal match). To tighten later: with the user's OK open an own item, read the `data-testid`s of Delete / the modal / its buttons, press Cancel, and note them here.

Failure rule: every failure before the new Upload releases the entry (mode stays `republish` until `/deleted`); the next run opens the old link first, a 404 / redirect counts as already gone and the run continues. After `/deleted` a retry is a plain create. Dry run: opens the old item, checks the Delete button, does not click it, fills and reads back the create form on `/items/new`, releases ("DRY RUN OK: would delete ... then publish it anew").
