# TheWudlands — Agent Context

# Behavioral Guidelines
- Do not automatically agree with my proposed architecture, code changes, or assumptions.
- Act as a skeptical senior engineer. If my approach has edge cases, performance bottlenecks, security flaws, or better alternatives, push back and explain why before writing code.
- If a prompt is ambiguous or lacks context, ask clarifying questions instead of guessing.

## The project

The Wudlands brings writers and players together. Writers make interactive stories in our Twine editor and get 80% of what players pay for them; players create characters, craft, and send them on adventures whose stories change them. Quests (the tutorials) bring new writers and contributors in by doing, and the platform brings web2 players to web3: a free login first, a wallet later for trading, submitting stories and payments.

- **Built:** the website, character creation, crafting, storage, the trade market, the story editor with its check and review, Quests 1-23 and the sky of souls.
- **Not built yet:** the control layer that drives adventures (until then only admins can start one), payments and the blockchain. Firestore stays the record and the place for fast queries; revenue and player progress will be copied to the Polkadot ledger from time to time.
- **Foraging moves into adventures:** its page and routes are gone (2026-12-17), its rules wait in `backend/foraging.py`. Don't build on the old trips.

## Tech Stack

### Frontend
- **Next.js** — App framework (React-based, SSR/SSG)
- **React** — UI component library
- **TypeScript** — Typed JavaScript throughout
- **CSS Modules** — Styling (pixel-art / ASCII-friendly game UI)
- **Polkadot wallet connection** — Browser-side wallet integration layer

### Backend
- **FastAPI** (Python) with **Motor**, on **Google Firestore with MongoDB compatibility** (not MongoDB: see the backend rules)
- **Google Cloud Run** for the site, the backend and the two story engines; **Cloud Storage** for story pictures
- **Story engine** — Node + jsdom running the real SugarCube 2.37.3 (in the submodule)

## Development

### Backend (FastAPI) — terminal 1
```bash
source .venv/bin/activate
uvicorn backend.main:app --reload   # http://localhost:8000
```

### Frontend (Next.js) — terminal 2
```bash
npm install   # first time only
npm run dev   # http://localhost:3000
```

### Other useful commands
```bash
npm run build       # production build (ends with scripts/next-build/check-chunks.mjs: every browser script must parse)
npm run start       # serve the production build
npm run lint        # ESLint
npm run type-check  # TypeScript check without emitting
```

### Tests
```bash
source .venv/bin/activate && python -m pytest tests -q   # backend, against the database in .env (about 40 minutes)
node --test scripts/make-key.test.mjs                    # the login key format
cd twinejs-integrated/engine && npm test                 # the story engine
cd twinejs-integrated && npx jest                        # the editor (its npm test starts watch mode)
```

## Where things are written down

| Doc | What |
|---|---|
| `docs/DEVELOPERS.md` | start here: status, code layout, database rules and collections, login and key accounts, a story's way from editor to live, the story check, adventures and engines, tests |
| `ARCHITECTURE.md` | the services, the control layer and adventures (planned), the sky of souls and its gifts (built), adventure weeks, open decisions, the order of work |
| `docs/GAME-SYSTEMS.md` | characters, items, storage and equipment, crafting, food, foraging, Legend, the market: as built, with their code and data files |
| `docs/WEBSITE.md` | the website's look and voice, and each page's layout decisions |
| `docs/QUESTS.md` | the quests: how they work, decisions, what comes next |
| `docs/STORY-RULES.md` | what a story may contain: the check's rules for writers, every example tested |
| `docs/STORYTELLERS.md`, `docs/PLAYERS.md` | the guides for writers and for players |
| `SETUP.md` | running locally, deploying, cloud setup, roles |
| `twinejs-integrated/APP_INTEGRATION_HEADLESS.md` | the editor inside the app, the engine and its API |

A decision goes into the doc of its area, dated when it settles an open question. This file keeps only the rules and the map.

## Code map

- `app/`: the Next.js site, one folder per page. `app/main/` is the game view after login (soul slots, characters, the star map), `app/tale/` the tale page (today test runs: the scene in its sealed frame, the menu, the end), `app/lib/` logic shared by pages, `app/styles/` the shared CSS modules.
- `backend/main.py` makes the app (its `lifespan` warms the database before the first request) and mounts `ROUTERS` from `backend/routes/__init__.py`, all under `/api/auth`, one module per area: `auth`, `characters`, `sky` (sky, gifts), `catalog`, `actions` (eating, crafting, equipping, binding runes, joining blueprint chips), `storage` (moves between vault, home, camp and bags; bulk moves, salvage, destroy), `market`, `stories` (the editor's stories and pictures, the test party check), `tutorials` (progress, claims, the Quest check), `reviews` (submit, the queue, approve, reject, delete, the shelf), `adventures`, `test_runs` (test runs on engine-test). `routes/deps.py` holds `get_current_address`, `routes/models.py` the response models.
- Beside it the game logic, one module per system: `players.py` (`Player`, `_build_player`, the character flows, the storage documents and transfer rules), `storage.py`, `equipment.py`, `crafting.py`, `recycling.py`, `food.py`, `runes.py`, `condition.py`, `legend.py`, `market.py`, `sky.py`, `gifts.py`, `adventures.py`, `key_accounts.py` and more; the control layer's first part is `test_runs.py`, with `engine_client.py` (calls to the engines) and `scene_html.py` (a scene's HTML cleaned again). The story check is the `story_rules/` package, the quests the `tutorials/` package, the submission rules `submission.py`.
- Numbers and lists: `backend/data/*.json`. Maintenance tools: `scripts/`. Tests: `tests/`.
- `twinejs-integrated/`: the editor and the engine (below).

## Rules for the backend

- **Firestore, not MongoDB.** A read is billed by the whole document, even with a projection: a list many people read gets its own small documents (as `twine_shelf`), and a number shown often is kept as a counter.
- **`find_one_and_update` only through `backend.db.find_one_and_update_checked`:** concurrent calls can each get a document back as if they had won. `update_one(...).modified_count` and `delete_one(...).deleted_count` are reliable, `matched_count` is not. `tests/test_no_raw_find_one_and_update.py` fails on a direct call.
- **One transaction for every public function that writes two or more collections:** `@_in_transaction` (`backend/players.py`; return `BUILD_PLAYER` to answer with the player built after the commit), `@transactional` (`backend.db`), or `run_in_transaction(closure)` in a route.
  - `get_database()` adds the running transaction's session to every call, so helpers join it without passing it (calls side by side inside one take turns).
  - Returning None or raising rolls everything back.
  - A conflict (code 112) reruns the whole function after a short random wait (Motor's `with_transaction` doesn't get Firestore's conflicts through). So read what you decide on inside the function, and keep side effects (bucket, email) until after the commit. After 8 tries: 409 "please try again".
  - Adventures are the exception, with their own statuses and `recover_adventures`. `tests/test_multi_document_flows_are_transactional.py` checks the decorators.
- **Migrate old data instead of reading around it:** a change to a stored shape ships with a one-time `scripts/migrate_...` (dry run by default, `--apply` to write), and the code reads only the new shape. Delete the script once it has run on every database.
- **Ask before anything writes to a database outside the tests:** a script's `--apply`, `python scripts/setup_db_indexes.py`, an index change. Indexes are made only by that script (`db.ensure_indexes`), never at startup; never change a TTL index's `expireAfterSeconds` (creating it again then fails).
- **Times** are stored as UTC ISO texts with their `+00:00` (`datetime.now(timezone.utc).isoformat()`). Timers subtract them from now; only the browser turns them into local time, for display.
- **Numbers and lists live in `backend/data/*.json`,** except the profession levels, hard-coded in `backend/crafting.py`. Where the browser keeps a copy, a test compares the two (`app/lib/characterOptions.ts`, `app/lib/characterNames.ts`, the creation rules; `tutorials.json` is read by both).
- **Untrusted input stays data:** story code never runs where the game's credentials are (the editor's sealed frame, the separate engines), names and story texts pass allow-lists, and the login key never leaves the browser.
- **Tests run against the database in `.env`** (today the beta database). Never run two copies of one test file at once: they share test players. Race tests use real parallel requests (`warm_pool` in `tests/conftest.py`).

## Rules for the website

- Dev isn't minified, so a script only the production build breaks shows up live only. `next.config.ts` runs `scripts/next-build/sr25519-null-byte-loader.cjs` on `@scure/sr25519` (the minifier made `` `proving\00` `` of its `` `proving${'\0'}0` ``, which no browser loads: key login failed everywhere, 2026-11-30), and `build`/`build:app` fail when `check-chunks.mjs` finds a script in `.next/static` that doesn't parse. The Dockerfile copies `scripts/next-build` for both.
- **Voice:** texts players and writers read serve the goal (give an experience, own your progress, authors are dreamweavers of threads and tales, fatal decisions go into the eternal ledger) in a dark fantasy adventure voice wherever it doesn't hide what a rule means: the picture first, the plain fact and its exact numbers right after (`docs/WEBSITE.md` "The voice", with our words). Code, the story check's messages, legal pages and developer docs stay plain.
- ESLint's `react/no-unescaped-entities` rule is enabled — escape raw apostrophes/quotes in JSX text (e.g. `'` → `&apos;`, `"` → `&quot;`).
- **Colours, corners and glow** only from the variables at the top of `app/globals.css` (each colour has an `-rgb` triple for tints, `rgba(var(--c-accent-rgb), 0.3)`; not `color-mix`, which older iPhones lack). No new colours written directly in website CSS or inline styles; colours with a meaning (death and busy statuses, genres, the Library's review states) stay written in.
- **The game screens** (`app/main/welcome`) keep their earlier look: `HomeClient` sets `html[data-view="game"]` while the game is open, and `globals.css` puts the earlier values back under it. A website-only change to a shared component goes under `:global(:root:not([data-view="game"]))`.
- **Shared styles, no page-local copies:** headings from `app/styles/headings.module.css` (one `<h1>` per page, `visuallyHidden` where the header bar names the page), fold-outs (`<details>`) from `app/styles/fold.module.css`.
- **Good above, evil below:** reading boxes take `--bg-noble`, `--bg-ash` or `--bg-crimson` by where they sit on the page (noble high, ash in the middle, crimson low); the page background `--bg-sides` only on the pages `docs/WEBSITE.md` lists.
- **Motion** never runs off screen, in a hidden tab or with reduced motion, and animates only transform and opacity.
- New public pages: set metadata with `pageMetadata()` from `app/lib/seo.ts` (client pages via a folder `layout.tsx`) and add the path to `PUBLIC_PAGES` there (feeds `app/sitemap.ts`). `app/robots.ts` allows all crawlers incl. AI bots, except `/api/` and `/twine/`.

## Generated files

Never edit these by hand; rerun their script:

- The crafting tables in `docs/PLAYERS.md`: `python scripts/generate_crafting_tables.py` (`--check` fails when they are out of date).
- The readable loot tables (`docs/balance/loot-tables.md`): `python scripts/generate_loot_tables.py` after editing `backend/data/loot-tables.json` (`--check` fails when they are out of date).
- The recipe viewer: `python3 public/craft/build-recipe-viewer.py` after editing `public/craft/recipe-viewer.template.html`.
- The crafting diagrams (`docs/crafting/recipes.drawio.xml`, `runes.drawio.xml`): `python scripts/generate_crafting_diagram.py` (`--check` fails when they are out of date).
- The soul page's lines (`public/images/character/soul/`, `lineBoxes.generated.ts`): `python scripts/draw_soul_lines.py` (needs numpy, scipy and Pillow, which `requirements.txt` leaves out).
- The traced picture paths (`affectionPaths.ts`, `app/guide/famePaths.ts`): `scripts/trace_picture_paths.py affection|fame`.
- The tale page's frame styles (`app/tale/frameCss.generated.ts`, from SugarCube's format and the editor's `wudlands-runtime.ts`): `node scripts/generate_tale_frame_css.mjs` (`--check` fails when they are out of date).

The star file `backend/data/sky.json` was made by `scripts/sky/generate_sky.py`, which now writes only `scripts/sky/sky-generated.json`, to compare; stars may be tuned by hand, as long as `tests/test_sky.py` passes.

## Names and things that never change

- Players see **quests** (the code, the page and its address say tutorial) and a **free login** (the code says key account; what they write down stays "your key").
- Once players have data, never remove or reorder a sky figure, star or life place (in the beta: only with every player's star map deleted, ARCHITECTURE.md "Changing the sky's data"), never rename a quest's id, and never rename a genre group without migrating `player_skies`. A live story's id is locked for its author for good.
- The story check is an allow-list: a new rule comes with accepted and refused examples in `docs/STORY-RULES.md`, which `tests/test_story_rules.py` plays.

## Submodule: twinejs-integrated

- The integrated Twine story editor lives in the `twinejs-integrated` git submodule (`retro-ai-forge/twinejs-integrated`). Its working branch is **`develop`** — commit and push changes there, not `main`/`master`.
- After committing inside the submodule, record the new commit in the parent repo (`git add twinejs-integrated && git commit`) so the pointer is bumped. A detached-HEAD checkout means the parent is pinning an older commit; `git -C twinejs-integrated checkout develop` to get back on the branch.
- It is served under `/twine/` in the Wudlands app (dev: Next proxies to the vite dev server; prod: built to `public/twine/`). `npm run dev` starts both; `npm run build` builds and copies the editor.
- The story engine lives in the submodule's `engine/` (Node + jsdom + the real SugarCube 2.37.3, built from the editor's own `publish.ts`/`wudlands-runtime.ts`/`format.js`): `/start`, `/step`, `/move` as in `APP_INTEGRATION_HEADLESS.md` "The engine's API". `cd twinejs-integrated/engine && npm test` (incl. every Accepted example of `docs/STORY-RULES.md` played in SugarCube); image `docker build -f engine/Dockerfile .` from the submodule; deploy per `SETUP.md` "Story engines". Its Legend names are checked against `backend/legend.py` by `tests/test_engine_legend_names.py`.
- The editor's Jest tests: `cd twinejs-integrated && npx jest` (its `npm test` starts watch mode). `import.meta` stays in modules Jest mocks (`src/util/base-url.ts`, `src/util/i18n.ts`, mocked in `src/setupTests.ts`).
