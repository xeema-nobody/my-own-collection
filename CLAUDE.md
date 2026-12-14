# CLAUDE.md

Guidance for Claude Code in this repo. Keep current when tooling or layout changes.

## What this is

**my-own-collection** — personal TCG collection manager (Pokémon first, schema generic). FastAPI + Motor (MongoDB 7) backend, Vite React TS SPA. Local only, single user, no auth. Docs: `docs/README.md` (overview/usage), `architecture.md`, `pricing.md`, `decisions.md`, `roadmap.md`, `mtg-deck-rules.md` (MTG Commander deck rules, spec for 9d), `grading-cert-pages.md` (cert page per grader; PSA/BGS only via the host fetcher), `grading-pop-sources.md` (Step 15: official pop per grader, verdicts; CGC + PSA built), `grading-upside.md` (Step 11: graded 8/9/10 columns on Singles, built), `grading-population.md` (Step 13: population per grade on those columns, built), `test-speed.md` (Step 12: faster tests, built, measurements), `performance-and-test-stability.md` (Step 17 built: test lock / image / RAM-aware workers, memory limits, valuation soft bump + prewarm, measurements), `variant-prices-and-pop-login.md` (Step 16 built: reverse / Poké Ball / Master Ball prices; Step 15 pop via the extension in the user's Chrome), `bundles.md` (Step 18 built: sell / buy several items as one bundle with proportional prices, worked examples, sections 12 and 14 = what was built), `ux-navigation-and-refactor.md` (Step 19 built 2026-12-07 except the items listed in its section 12: new navigation / sitemap and route table, Trade section with purchases, component duplications and abstractions, performance and test findings, work plan 19A-19H, implementation prompt), `ux-followup.md` (Step 20 built 2026-12-07: test speed + hook rule, Sold filters, `lib/api.ts` split, shared bundle / form / list components, page folders, breadcrumbs, real Add dialogs; numbers and deviations in section 7), `vinted-republish.md` (Step 21 built 2026-12-08, live verification pending: Republish on Vinted = delete the old item, verify gone, publish anew; queue mode `republish`, `POST /api/publish/queue/{id}/deleted`, extension 0.4.0; selectors by visible text; deviations and numbers in section 8), `copy-condition-and-bundle-add.md` (Step 22 built 2026-12-09: `copy_conditions` per stack, move paths fixed (22A), Own condition select `CopyConditions` (22B), CSV per condition (22C); "Buy a bundle" = `BundleBuy` dialog, add and price new cards in one bundle purchase, total or % of market, default Own (22D-22H); deviations in section 13), `investment-ledger.md` (Step 23 built 2026-12-13: `origins` on stacks / deck cards / exit rows link pulled and bundle copies to their opening or bundle through moves and sales, rule "copies without a record leave first"; Trade > Ledger, Overview > Portfolio, Trade > Overview linked vs unlinked; spec, decisions H1-H9, deviations and numbers in section 12), `resources-and-structure-review.md` (Step 24 planned 2026-12-14, not built: Mongo health checks / log noise / test mongo off when idle / stray test DBs, thin routers + `app/core` + services in domain packages + big-file splits + lint and size guards; spec, work plan 24A-24N, implementation prompt), `manual-update-and-official-pop.md` (Step 14 built: manual daily update + alert digest; Step 15 built: official grading population). Session context: `temp/follow_up.md` (gitignored).

## Layout

```
web/src (Steps 19-20): pages/{overview,collection,decks,catalog,trade,settings,scan}/ (tests beside pages), components/{stack (CopyConditions, CopyConditionSelect), bundle (BundleBuy, BundlePurchase, BundleSale)}/, lib/api.ts = re-export shell of lib/api/<domain>.ts (http core in lib/api/http.ts), app/ (sections.ts nav table + breadcrumbs, AppShell, PageHeader, AddMenu, JobsPill), hooks/ (useSelection, useJobs), lib/money.ts + queryKeys.ts + invalidate.ts, pages/trade/ (Overview, Sold, Bought, Ledger, Queue), pages/overview/ (Dashboard, Portfolio); routes: /, /collection/*, /decks(/cards), /trade(/sold|bought|ledger|listings|queue), /portfolio, /catalog(/sets), /cards/:id, /alerts, /settings, /scan; old URLs redirect (app/sections.ts LEGACY_REDIRECTS).

app/                 Python backend
  main.py            FastAPI app, lifespan (indexes, scheduler), CORS, /health, /health/ready
  config.py          pydantic-settings (.env)
  db/                mongo.py (client, init_indexes), models.py (request models)
  api/               routers per domain: trade (purchases, report), cards, collection, bundles, wishlist, dashboard, alerts, admin, places, mystery, mtg_decks
  services/          catalog_import, search, collection (valuation), grade_upside (Singles grading columns), places + placement (storage), mystery + mystery_pick (mystery boxes), bundles (sell / buy several stacks for one price), origins + ledger + portfolio (Step 23: link of copies to openings / bundles, Trade > Ledger, Overview > Portfolio), daily_update (manual "Run daily update"), reprice (listings digest), mtg_card + mtg_deck* + mtg_proposals + mtg_decks (Commander builder), wishlist, pricing, fx, snapshots, alerts, refresh, jobs
  providers/         catalog/ (CatalogProvider, pokemontcg), price/ (fx), ocr/ (tesseract)
  security.py        phone-mode gate (X-Moc-Gate allowlist), see architecture.md 'Phone scanning'
  jobs/scheduler.py  APScheduler, only if SCHEDULER_ENABLED
web/                 Vite React SPA (src/pages, src/components/ui = UI kit, src/lib/api.ts = single API client)
lan/  scripts/lan.sh   opt-in Caddy gate for phone scanning over Tailscale (lan/lan.env = secrets, gitignored)
tests/  docs/
```

## Commands

```bash
docker compose up -d --build          # mongo + api :8100 + web :5180 (vite dev)
docker compose restart app            # backend has no --reload; restart after edits
scripts/test.sh                       # BE tests of the files changed since HEAD (fast, serial for <= 4 files); runs in the `app-test` image (pytest tools baked in; rebuild: docker compose --profile test build app-test); ONE test run at a time (lock in .git/moc-test.lock, a second run waits, MOC_TEST_NOLOCK=1 skips); also: scripts/test.sh tests/test_x.py | all (~70 s, xdist workers chosen from free VM RAM: >= 1.5 GB 4, >= 0.8 GB 2, less serial; on the throwaway `mongo-test`) | full (+ slow accuracy test; cold ~4 min, warm ~10 s; env SCAN_ACCURACY_SAMPLE/WORKERS/NO_CACHE) | staged (hook, tests an export of the git index) | stop (remove `mongo-test`, it starts on demand and stays up) ; MOC_TEST_N=0|2|3 forces the worker count (MOC_FE_WORKERS for vitest); MOC_TEST_MONGO=shared uses moc-mongo (then <= 2 workers: 4+ restarted it)
scripts/test.sh fe [files|all]        # FE vitest: changed web files (vitest related), given files, or all (~80 s, 2 workers + 15 s timeouts in web/vitest.config.ts, no timeout flag needed)
scripts/setup-hooks.sh                # (hook rule: scripts/hook-web-tests.sh; a type-only lib/api diff runs only the tests mentioning the changed types) enable .githooks/pre-commit (staged backend tests + tsc + vitest related); skip once with git commit --no-verify
docker compose exec web npx tsc --noEmit   # FE typecheck
docker compose exec web npm test         # FE vitest (jsdom, fetch mocked)
scripts/lan.sh setup|up|down|status    # phone scanning gate (docs/README.md)
scripts/backup.sh                     # mongodump -> backups/ (docs/backup.md)
scripts/restore.sh <file> [--to-scratch]   # restore / verify a dump
```
**Tests: run only the affected files while working (`scripts/test.sh`). The whole suite (`all`) and `full` only when the user asks or once before reporting a big change; never in a polling loop.** Slow OCR / accuracy files are marked `slow` and skipped by default (`tests/conftest.py` SLOW_FILES).
Never `docker compose down -v` (deletes the mongo volume = all collection data).

## Workflow: trunk-based

Work directly on `main`. Do NOT create feature branches (no `git checkout -b`, no worktrees for features). Main is the rule: small verified commits straight to `main` (conventional message); if something breaks, fix it forward on `main` and reprioritise in `docs/roadmap.md`, never park work on a branch. Never push unless the user asks. Commits run `.githooks/pre-commit` (staged backend tests + `tsc` + vitest related; identical staged content already green is skipped, marker `.git/moc-hook-green`) once `scripts/setup-hooks.sh` was run; `--no-verify` only when the user agrees. Long test runs: always wrap in `timeout` (e.g. `timeout 600 scripts/test.sh ...`) and run in the background once. Never leave uncommitted work from an earlier task mixed with a new one: commit or ask first.

## Conventions

- Layered: routers thin -> `services/` -> `providers/` + `db/`. Only providers call httpx.
- Money = integer cents + currency, never floats. Missing price = `None`, never 0.
- Idempotent writes (upsert on natural key); re-running import/refresh/snapshot is safe.
- Config via `app/config.py`; FE calls only via `web/src/lib/api.ts`.
- FE: pages use `web/src/components/ui` and theme tokens (`bg-surface`, `text-muted`, `text-accent`...), never raw slate/indigo colours or native selects; default theme is dark.
- Long jobs run as asyncio tasks, state in `jobs` collection.
- No live network in tests; fixtures under `tests/fixtures/`.

## Don't touch

`.env` (secrets; never read/print/commit), `temp/`, generated dirs.

## Claude setup

`.claude/settings.json` enables caveman + trailofbits plugins; `.claude/skills` copied from make-me-rich (testing, security, review audits); `/feature` command.
