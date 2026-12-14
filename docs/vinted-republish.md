# Step 21: Republish on Vinted (delete the old item, publish it again)

**Status:** built 2026-12-08 (21B-21F); live-verified by the user 2026-12-09 after the fixes in the live notes below (extension 0.5.5). See section 8 for deviations and numbers. Ask: user, 2026-12-08. Related: `vinted-sell-flow.md` (form, recipe, queue), `extension/README.md`, roadmap 6e, decisions.md "Republish on Vinted".

## 1. Ask and why

Next to **Update** (opens the stored item's edit page, changes price / text) the user wants **Republish**: remove the current Vinted publication and publish the same item again from the app's form, as if it were the first time.

Why: a new item lands on top of Vinted's "latest" lists. An update only notifies people who already liked the item (or have a matching saved search). The cost: favourites, views and the item id are lost. That is the user's call, per item.

Flow the user described (done by hand today, to be done by the extension):
1. Open the current publication (`https://www.vinted.nl/items/<id>-<slug>`).
2. Press **Delete** (red button at the bottom of the item actions).
3. Confirm in the modal "Delete item? By deleting this item, you confirm you have not sold it on Vinted." (Cancel / Delete).
4. Wait about 20-30 s, check the publication is gone.
5. Publish it again with the form's details (title, description, price, condition, parcel, photos).

## 2. Analysis

### What exists (verified in code 2026-12-08)
- Queue entry `mode` is `create` or `update`; set in `publish_queue.confirm()` (`"update" if link else "create"`), recomputed on every claim in `claim_next()` from the stored Vinted link (`open_url` = edit page or `/items/new`). `confirm_listing` (deck listings) and `confirm_mystery` do the same.
- `extension/content.js` runs steps `claim -> fill -> uploading -> readurl` (state in the service worker, survives page loads); `recipe.js` has `checkPage` (blocks login / CAPTCHA / 404 text / any open dialog), `fillForm` (create fills photos, condition, parcel; update only title / description / price), `findItemLink`, `checkItemTitle`.
- `remove_vinted()` already forgets one copy's Vinted publication in the app (history `removed`, Vinted listings leave the sale, a `listed` copy without listings becomes unpublished). It refuses while a queue entry is active.
- `ListingPackDrawer.tsx` shows **Confirm update on Vinted** when `p.vinted_url` is set, else **Confirm publish on Vinted**. Trade > Listings (Reprice) "Update on Vinted" opens the same drawer.
- Photos and text for a create come from the app at claim time, so a republish needs no extra data: the create path already does everything after the delete.

### What has to be solved
1. **Mode.** A third mode `republish`. It must survive `claim_next()` recomputing the mode from the link, and it must turn into a plain `create` once the old item is gone.
2. **Never two live items, never lose the item.** Delete first, publish only after the old item is verified gone. If anything fails after the Delete click, the app must not publish blindly and must not forget the item. Design: every failure before the new Upload **releases** the entry (back to `confirmed`, mode unchanged). The next run starts by opening the old link: a 404 / redirect means "already gone", so the step is idempotent and a retry just continues. After the new Upload the existing rules apply (failure marks `failed`, "after Upload: ..." hint, Mark as published).
3. **When is the app's record dropped?** Only after the extension verified the old item is gone: new endpoint `POST /api/publish/queue/{id}/deleted`. It drops that copy's Vinted listing (same logic as `remove_vinted`, minus the "active entry" refusal, the current entry is the active one), sets the entry to `create` with `url = null` and keeps `republished_from = <old url>`. From then on a failed / retried entry is an ordinary create: no second delete attempt, no stale link.
4. **Dialogs.** `checkPage` stops on any open dialog. The delete modal is expected: a dedicated recipe step finds the dialog, checks its text ("Delete item" and "you have not sold it"), clicks only its Delete button. Any other dialog still stops the run. A 404 on the old URL is expected in the verification step and when the item is already gone: `checkPage` gets an `allowNotFound` option for those steps only.
5. **Waiting.** After the confirmed delete Vinted redirects (profile or similar). Wait a random 20-30 s, open the old URL again: item page with the owner buttons = still online, wait 15 s and re-check, at most 2 more times (about 60 s in total), then Guard "item still online after delete" (release). Gone = 404 text, redirect away from `/items/<id>`, or no item page h1.
6. **Safety checks before clicking Delete.** The page is `/items/<id>...` with the id of the stored link; the owner actions are present (a Delete button and "Edit listing"); the copy is not sold (the app only offers Republish for copies that are `listed` with a Vinted link and no active entry; the modal says the user confirms it is not sold). The extension never clicks Delete from any other page.
7. **Dry run** (popup toggle, default on): open the old item, find the Delete button (and say so), do **not** click it, then open `/items/new`, fill and read back the form exactly like a create dry run, release. Result banner: "DRY RUN OK: would delete <title> (<old url>) then publish it anew". Leaves the live item untouched. The user's first real republish needs their OK in chat (same rule as the first Upload).
8. **Daily cap and gaps.** A republish is one upload: counts once (`bump` after the new item is reported), same 90-135 s gap and same cap. The 20-30 s wait is inside one item's run.
9. **Known ids.** The new item is found by the existing "highest unknown id on the profile" rule. The old id is lower, so it can never be picked; it stays in the published queue history as `removed` after `/deleted`.
10. **Terms and spam risk.** Repeated delete and repost of the same item may look like spam to Vinted. It is only per item and user-triggered (no automatic republish), under the existing cap. The drawer shows a soft warning when the item was published less than 24 h ago ("Republished too often can be flagged by Vinted"). No hard block.
11. **Which items.** Singles, slabs, sealed (cards through `confirm`), mystery products and deck listings (they share the queue and have a stored link). Cards: new field `republish: bool = false` on `PublishItemIn`. Mystery: same field on the confirmed row. Deck listing: optional query / body flag on `confirm_listing`. Without a stored link the flag is ignored (plain create).

### Rejected
- Clicking Vinted's "Bump" (paid / limited, not what the user asked).
- Deleting through Vinted's JSON API (403 without Vinted's own headers, see vinted-sell-flow.md).
- Publishing the new item first and deleting the old one after (briefly two listings of the same card; fails the user's flow).
- Auto-republish on a schedule (user decided per item, and terms risk).
- A new host script / Claude-in-Chrome recipe: extension only. The host publisher (`fetcher/fetcher/publisher/`) gets no republish; it must refuse `republish` entries with a clear message instead of treating them as create (grep `fetcher/fetcher/publisher/` for how it reads `mode` / `open_url`).

## 3. Design

### Backend (`app/`)
- `db/models.py`: `PublishItemIn.republish: bool = False`.
- `services/trade/publish_queue.py`:
  - `MODES = ("create", "update", "republish")`; `confirm()`, `confirm_listing()`, `confirm_mystery()`: `mode = "republish" if link and republish else "update" if link else "create"`.
  - `claim_next()`: `mode = "republish" if d["mode"] == "republish" and link else ("update" if link else "create")`; `open_url` for republish = the item page (the stored link, not `_edit_url`); `url` = the stored link; returned entry carries `republished_from` when present.
  - New `deleted(db, qid)`: entry must be `publishing` and `mode == "republish"` (else 409). Drops the Vinted listing of that copy (cards: `sale.set_sale` like `remove_vinted`; listing: `deck_listings.url = None`; mystery: `mystery_products.url = None`), marks the copy's earlier `published` / `failed` entries `removed`, sets this entry `mode = "create"`, `url = None`, `republished_from = old url`, bumps the valuation cache. Idempotent: a second call on a `create` entry with `republished_from` returns it unchanged (200), so a retried extension call is safe.
  - Extract the shared part of `remove_vinted` into a helper used by both.
- `api/publish.py`: `POST /api/publish/queue/{qid}/deleted`.
- `PublishItemIn` is also used by the mystery row: check `confirm_mystery(row=...)`.
- Fetcher publisher: refuse `mode == "republish"` (message "use the Chrome extension").

### Extension (`extension/`, version 0.3.0 -> 0.4.0, manifest + package.json)
- `recipe.js` (pure, tested with jsdom):
  - `findDeleteButton(doc)`: owner action button with exact visible text `Delete` that is not inside a dialog; Guard when missing ("not your item page / Delete button not found"). Prefer a `data-testid` once captured (see step 21A); fall back to visible text.
  - `confirmDeleteDialog(doc)`: finds the open dialog, requires text containing "delete item" and "not sold", returns its `Delete` button (never `Cancel`), Guard otherwise.
  - `isItemGone(doc, path, itemId)`: true for NOT_FOUND text, path no longer `/items/<id>`, or no item h1 after render; false while the owner buttons / h1 show.
  - `checkPage(env)`: new `env.allowNotFound` (skips only the NOT_FOUND_TEXT check).
  - `GONE_WAIT_S = [20, 30]`, `GONE_RECHECK_S = 15`, `GONE_MAX_RECHECKS = 2`.
- `content.js`: steps for `item.mode === "republish"` after `claim`, before the existing `fill`:
  1. `claim`: if mode republish and `location.pathname` differs from the item page, navigate there (existing code does this for `open_url`), step `delete`.
  2. `delete`: page ready (h1 shown) -> if gone (404 text / not the item): go to step `gone`. Else verify id + owner buttons; dry run: banner "would delete...", release into the create dry run (`step: "fill"` on `/items/new` with the entry forced to the create view, nothing saved to the app); real: click Delete, wait for the modal (`allowDialog` stays off, the step handles that one dialog), `confirmDeleteDialog`, click Delete, save `{step: "waitgone", goneAt: Date.now() + rand(20, 30) s}`.
  3. `waitgone`: sleep until `goneAt`, `location.href = old url`, step `verifygone`.
  4. `verifygone`: `allowNotFound`; item gone -> step `gone`; still online -> `gonetries++`, sleep 15 s, reload; after 2 re-checks Guard "item still online ~60 s after Delete" (release).
  5. `gone`: `POST /deleted` (non-200 -> Guard, release, nothing else happens), save `{item: <the response>, step: "fill"}`, `location.href = https://www.vinted.nl/items/new`, the normal create `fill` / `uploading` / `readurl` steps run unchanged.
- Failure rules (`guardStop`): steps `delete`, `waitgone`, `verifygone`, `gone` and any create step before Upload release the entry (idempotent as above); the message says "Delete was clicked: the old item may already be gone, the next run detects it" when the Delete was clicked. `uploading` / `readurl` keep "after Upload" handling.
- Banner texts: "REPUBLISH: deleting the old item", "waiting 24 s for Vinted to drop it", "verified gone, publishing anew".
- `background.js`: nothing new (the run state already carries arbitrary patch fields).
- Manifest / popup / banner version bump, README "Upgrading" line.

### Web (`web/src`)
- `lib/api/publish.ts`: `PublishRow.republish?: boolean`; `PublishEntry.mode` gets `"republish"`, `republished_from?: string | null`.
- `ListingPackDrawer.tsx`: when `p.vinted_url`: two buttons **Confirm update on Vinted** and **Confirm republish on Vinted**, hint "Republish deletes the Vinted item and publishes it again at the top of the latest items. Favourites and views of the old item are lost." Soft warning when the stored listing is younger than 24 h. Status text for an entry with mode republish: "Republish confirmed: the old Vinted item is deleted, then published again (about a minute)." `Confirm` mutation passes `republish`.
- `PublishQueue.tsx` (Trade > Vinted queue) and `SalePanel.tsx` (Publication block): mode badge text "Republish" and the same status wording; a failed republish row shows "Delete was clicked: the old item may be gone, check Vinted, then Retry (Retry detects it)".
- SellDecks / Mystery "Queue for Vinted" buttons: add **Republish** only when the item already has a Vinted link; same flag.
- Component sizes stay under the repo limits (Step 19/20 rules); no new dependency.

### Docs to update when built
`vinted-sell-flow.md` (new section "Republish", verified selectors), `extension/README.md` (steps, version, dry run), `docs/README.md` (Vinted usage), `roadmap.md` (row 2j, Step 21 section, progress log), `decisions.md` (built entry), `architecture.md` if it lists queue modes, `CLAUDE.md` doc list and test counts, this file (status, deviations, numbers).

## 4. Work plan

| Slice | What | Notes |
| --- | --- | --- |
| 21A | **Read-only DOM capture** of an own item page and the delete modal in the user's Chrome (Claude in Chrome, or ask the user for the HTML): `data-testid` of Delete, Edit listing, the modal and its two buttons; what the page shows right after confirming (redirect target) and a deleted item's URL (404 text, redirect). Press **Cancel** in the modal, never Delete. Record in `vinted-sell-flow.md` | needs the user's OK to open an item; do not delete anything |
| 21B | Backend: model field, three modes, `claim_next`, `deleted` endpoint + shared helper, fetcher refusal; tests | `tests/trade/test_publish_queue.py`, `test_mystery_publish.py`; cases in section 5 |
| 21C | Extension recipe functions + tests with jsdom fixtures built from 21A's real markup | `extension/test/recipe.test.js` |
| 21D | Extension content script steps, failure rules, version bump | thin; logic lives in `recipe.js` |
| 21E | Web: api types, drawer buttons / warning / status, queue + sale panel wording, decks / mystery buttons; tests | `ListingPackDrawer.test.tsx`, `PublishQueue.test.tsx`, `SalePanel.test.tsx`, `SellDecks.test.tsx` |
| 21F | Docs, full test run once, commit, push, summary. **Live dry run is the user's** (popup Dry run ticked) | first real republish only after the user's OK in chat |

## 5. Tests

- Backend: confirm with `republish` and a link -> mode `republish`; without a link -> `create`; without the flag -> `update` (unchanged). `claim_next` keeps `republish` while the link exists, `open_url` = item page, then `create` + `/items/new` after `deleted`. `deleted`: drops only that copy's Vinted listing and keeps other platforms and other copies; marks old entries `removed`; status `listed` without other listings becomes unpublished; refuses non-`publishing` (409) and non-republish entries; second call idempotent. Release before `deleted` keeps mode `republish`; retry after `deleted` is a plain create. Mystery and listing variants.
- Extension (vitest + jsdom): `findDeleteButton` (found, inside dialog ignored, missing), `confirmDeleteDialog` (right text, wrong dialog text, Cancel never returned), `isItemGone` (404 text, redirect, still online), `checkPage` `allowNotFound` only skips the 404 check (login / CAPTCHA / dialog still throw).
- Web: both buttons with a link, one without; republish sends the flag; young-listing warning; status and badge texts; blocked-tab hint still works after a republish confirm.
- No live network in tests; fixtures from 21A saved under `extension/test/`.

## 6. Verification after build (user)

1. Popup **Dry run** ticked: Republish one cheap card: the tab opens the old item, the banner says it found Delete and would delete it, then fills the new form and reads it back, releases. The live item is untouched.
2. Real, one card, with the user's OK: old item gone, new one at the top of the profile, app shows the new link, history shows the old entry `removed`.
3. Failure drills (dry data only): item already deleted by hand (run continues to the create), extension stopped mid-wait (entry released, next run continues).

## 7. Implementation prompt (copy into a fresh session)

```
Read CLAUDE.md, then docs/vinted-republish.md completely (spec for Step 21), docs/vinted-sell-flow.md, extension/README.md, app/services/trade/publish_queue.py, extension/content.js and extension/recipe.js.

Build Step 21 "Republish on Vinted" exactly as the spec describes: a third queue mode `republish`, where the Chrome extension opens the stored Vinted item, clicks Delete, confirms the modal, waits a random 20-30 s, verifies the old item is gone (re-checks up to 2 times 15 s apart), tells the backend (`POST /api/publish/queue/{id}/deleted`, which drops the copy's Vinted listing and turns the entry into a plain create) and then runs the existing create flow with the form's details. The drawer gets a "Confirm republish on Vinted" button next to "Confirm update on Vinted". Work directly on main in the slices 21A-21F, small verified commits (conventional messages), run only the affected tests while working (scripts/test.sh, scripts/test.sh fe, cd extension && npm test), wrap long runs in `timeout`, one test run at a time.

Rules: never delete anything on Vinted yourself, never click Delete in any live session (slice 21A is read-only: only open the modal and press Cancel, and only with the user's OK); the extension's live behaviour is verified by the user with Dry run. If 21A cannot get the real markup of the Delete button and modal, build the recipe on visible text and say so in the docs. Do not touch .env, temp/ or generated dirs. Money stays integer cents.

When everything is built: update all related docs (vinted-republish.md status + deviations + numbers, vinted-sell-flow.md, extension/README.md, docs/README.md, roadmap.md row 2j + Step 21 section + progress log, decisions.md, CLAUDE.md), run the full suites once (scripts/test.sh all, scripts/test.sh fe all, extension tests, tsc), commit, then push (the user asked for the push in this request: it deploys), and finish with a summary of the changes, the numbers and what the user still has to verify (the live dry run and the first real republish).
```

## 8. Built: deviations and numbers (2026-12-08)

**Deviations**
- **21A skipped**: no live DOM capture (it needs the user's OK to open an own item). The recipe matches by visible text: Delete = button with exact text `Delete` outside dialogs; owner page = `/items/<id>` of the stored link + an element containing `Edit listing`; modal = shown dialog containing `delete item` and `not sold`, its `Delete` button. Any mismatch throws a Guard and nothing is deleted. Tighten with real `data-testid`s after a capture. Test fixtures in `extension/test/recipe.test.js` are hand-written from the user's description, not captured markup.
- Extra pure helpers: `checkOwnerItemPage`, `itemSettled` (wait up to 15 s for h1 / 404 text / redirect), `itemPathId`.
- Dry run with the old item already gone continues to the create dry run ("old item already gone ... would publish it anew").
- `waitgone` skips the page check (it only sleeps on Vinted's redirect page).
- Flag transport: card / mystery rows carry `republish` in the confirm payload (not stored in `payload`); deck listing and mystery queue endpoints take `?republish=true`.
- Fetcher publisher releases a `republish` entry and stops ("use the Chrome extension").
- Young-listing warning uses the latest published queue entry time (< 24 h), else the listing's `listed_at` date equal to today.
- Decks > Sell shows Republish only for a draft listing with a Vinted link; mystery only for an editable product with a link.

**Numbers**: backend `scripts/test.sh all` 1578 passed, 4 skipped (53 s); FE `all` 512 passed (116 s); extension 61 passed; fetcher publisher tests 15 passed (run in `app-test` with a stubbed `playwright`); `tsc` clean. New tests: 7 backend, 1 fetcher, 12 extension, 9 FE.

**Still the user's**: live dry run (popup Dry run ticked) and the first real republish, only after OK in chat.

## Update all on Vinted (Trade > Listings, extension 0.5.0)

Button next to "Check now": queues every listing that was confirmed on the Listings page (`needs_platform_update`, platform Vinted, has a Vinted link) as an `update` entry (same data as the drawer: stored title / description, the saved asking price) after one inline confirm, then opens one Vinted tab unless a run is already publishing. The extension updates them one by one with a 10-13 s gap (uploads and republishes keep 90-135 s), updates are not counted in the daily cap and are not blocked by it, and the tab closes itself 3 s after the queue runs empty following an update. Not live-verified yet: reload the extension (0.5.0) and refresh Vinted tabs first; try it with the extension in dry mode.

## Live notes (2026-12-09, extension 0.5.2 - 0.5.5)

First real republish failed three ways; all fixed:
- **Delete click did nothing**: the item page is server-rendered, so the Delete button shows before the page's scripts are attached and an early click opens no modal. Now: wait 2 s, click Delete (looked up again each time), watch 4 s for the modal, up to 4 clicks (re-clicking only opens the confirm). The failure banner names the clicked element.
- **Modal markup** (captured live): `role=dialog`, `data-testid=item-delete-modal`, confirm button `item-delete-confirmation-button`, cancel `item-delete-cancelation-button`. `confirmDeleteDialog` matches these first, then the text ("delete item" + "not sold"); a role-less modal is found by text as a fallback.
- **404 after the delete**: `verifygone` hands over to `gone` without a reload, and the page check on `gone` rejected the 404 page (`allowNotFound` covered only `delete` and `verifygone`), so `/deleted` never ran and the old link stayed. `gone` now tolerates it.

