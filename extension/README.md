# Vinted publisher + PSA population extension

Chrome MV3 extension that works the app's publish queue in your own logged-in Vinted tab. It stores no credentials and never solves a CAPTCHA, login or dialog: on anything unexpected it releases the item and stops.

## Install (once)
1. Open `chrome://extensions`, switch on **Developer mode** (top right).
2. **Load unpacked**, pick the `extension/` folder of this repo.
3. The extension ID must be `bimomfclaapdbjclnekkhegdlpjcnnkb` (pinned by the manifest key; the backend allows only this origin). Pin the extension icon to the toolbar.
4. Be logged in to https://www.vinted.nl in this Chrome.

After editing extension files: click the reload icon on its card in `chrome://extensions` **and refresh every open Vinted tab** (the old content script stays in tabs opened before the reload). Check the version: the banner on Vinted and the popup show `v<version>` (now 0.5.1); an old or missing version means a stale tab.

Failures after Upload was clicked are reported as `after Upload: ...` and stop the run: the item is probably live, check the profile, then Mark as published in the app (Retry creates a second listing). "uploaded item not found" carries what the page held (`overlay= items= ids=[..] known= waited= ext=`); the search polls 30 s (scrolling), reloads the profile once, polls 20 s more.

Upgrading to 0.2.2 (daily upload limit editable in the popup, empty = no limit; default 10): reload the extension in `chrome://extensions` and refresh every open Vinted tab.

## Dry run on one queued card
1. App: confirm one card with "Publish on Vinted" (collection drawer). Leave `docker compose up` running (API on :8100).
2. Extension popup: **Dry run** ticked (default).
3. App: **Confirm publish on Vinted** in the Listing pack drawer now also opens a Vinted tab on `/items/new#moc-publish` by itself (checkbox "Start publishing right away", default on). If the browser blocked the tab or the checkbox is off: Settings > Data > "Vinted publish queue" > **Publish waiting** does the same.
   - Busy tab (0.2.1): if a run is already working in another open vinted.nl tab, the new tab shows "A publish run is already working in another tab; this item stays queued and is taken next", closes itself after ~4 s and touches nothing. A run whose tab is gone is stale and is replaced.
4. A banner at the top shows the steps. It fills photos, title, description, condition, parcel, price, reads everything back, then shows "DRY RUN OK", releases the item (back to Waiting) and stops. Nothing is uploaded.
5. Report what the banner said (or the error) and what the form looks like.

A real run (Dry run unticked) clicks Upload, reads the item URL from your profile, reports it, waits 90-135 s and takes the next waiting item (daily limit 10 by default; change or clear it in the popup, empty = no limit). Do the first real Upload only after saying OK in chat.

## After Upload
The extension reads the known listing ids from the app's queue, waits up to ~15 s on your profile for a card with a new (not yet known) id, takes the highest one, opens it and only accepts it when the item page title equals the uploaded title. The canonical item URL is reported. Any failure after Upload stops the run and marks the item failed ("check Vinted"): the run never continues by itself. If the listing is live, use **Mark as published** on the failed row in Settings > Data (paste the item URL); Retry creates a second listing and warns first.

## Republish (v0.4.0, Step 21)
"Confirm republish on Vinted" (drawer; Decks > Sell and mystery products have "Republish on Vinted") queues the item with mode `republish`. The run opens the stored item page, checks it is yours (Edit listing + Delete present), clicks Delete, confirms the "Delete item?" modal, waits a random 20-30 s, re-opens the old link and checks it is gone (up to 2 re-checks 15 s apart), tells the app (`/deleted`) and then publishes the item again with the normal create steps. Dry run (popup, default on): opens the old item, reports that it found Delete without clicking, fills the new form, reads it back and releases. Any failure before the new Upload releases the item; the next run notices the old item is already gone and continues. The Delete button and modal are matched by visible text (markup not captured). Upgrade: reload the extension in `chrome://extensions` and refresh every Vinted tab. The host publisher script cannot republish (it releases such entries).

## Stop
Banner **Stop** button or popup **Stop run**: releases the claimed item and ends the run.

## Tests
`cd extension && npm install && npm test` (vitest + jsdom, recipe only).

## PSA population reader (v0.3.0, Step 15E)
Settings > Prices > Fetch population > PSA opens `psacard.com` set pop pages in new tabs of your own Chrome (`#moc-pop`); the content script (`pop.js`) claims a queued page, posts the table HTML to the backend, which parses it. No credentials are read or typed, no captcha is solved: on a login wall or challenge the item is released and the run stops. After upgrading to 0.3.0: reload the extension in `chrome://extensions`, then use the button again. Recipe test: `npm test`.

## Update runs (v0.5.0)

An update (the queue entry has a Vinted link and mode `update`) edits the item in place. It is not an upload: the gap to the next item is 10-13 s (uploads and republishes keep 90-135 s) and it does not count in the daily cap, and the cap no longer blocks updates (an upload or republish still stops at the cap, its claimed entry is released). When the queue runs empty after an update, the tab closes by itself after 3 s. Used by "Update all on Vinted" on Trade > Listings.

## Rating modal (v0.5.1)

Vinted sometimes shows a feedback modal (`data-testid="feedback-modal"`, "What do you think of our upload process?") after an Upload. `checkPage` now sends one click on its backdrop (then Escape) and no longer treats it as an unexpected dialog; every other unknown dialog still stops the run. If the modal ever stays open it is clicked only once and the run goes on.
