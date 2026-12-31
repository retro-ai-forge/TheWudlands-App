# The Wudlands — Developer's guide

![Engine Architecture](/docs/images/engine.jpg)

The Wudlands brings writers and players together. Writers make interactive stories in Twine, and 80% of what players pay for them goes to the writer. Players make characters, craft, and send them on adventures whose stories change them. This guide is the developers' map: what is built, where the code lives, the database rules, login, a story's way from the editor to an adventure, and the tests. To run the project locally, see [SETUP.md](../SETUP.md).

## Where the project stands

- **Built:** the website, character creation, crafting, storage and the trade market, the story editor with its check and review, the quests that teach writing, and the sky of souls.
- **Foraging:** its page and routes were removed on 2026-12-17; the rules in `backend/foraging.py` wait for a story's forage command (ARCHITECTURE.md, "Foraging in adventures"). Don't build on the old trips.
- **Test buttons and try runs:** removed on 2026-12-17, with the dev adventure toggle (ARCHITECTURE.md, "The sky of souls").
- **Adventures:** the story engines run. The control layer's first part is built: test runs on `engine-test`, with their tale page and the **Play on server** links (2026-12-18 and 2026-12-19, see "Test runs" below). Until the rest is built, only admins can start an adventure (ARCHITECTURE.md, "Today's adventure API, and the gate").
- **Blockchain:** not built yet. Firestore is the record and stays the place for fast queries; revenue and player progress will be copied to the Polkadot ledger from time to time. Today wallets are used for login and for the holdings that open soul slots. Story runs will be paid in DOT first (decided 2026-12-17, ARCHITECTURE.md "Open decisions").
- **From web2 to web3:** a player starts with a free login (a key made in the browser, no wallet) and moves to a wallet for trading, submitting stories and, later, payments. The same 12 words import into any Polkadot wallet.

## The docs

| Doc | For |
|---|---|
| [SETUP.md](../SETUP.md) | running, deploying, cloud setup |
| [ARCHITECTURE.md](../ARCHITECTURE.md) | the services, the control layer, adventures, the sky of souls, open decisions |
| [GAME-SYSTEMS.md](GAME-SYSTEMS.md) | characters, items and storage, crafting, food, foraging, Legend and the market, as built |
| [WEBSITE.md](WEBSITE.md) | the website's look and its pages |
| [QUESTS.md](QUESTS.md) | the writing quests (tutorials): what is built and what comes next |
| [STORY-RULES.md](STORY-RULES.md) | what a story may contain: the story check's rules, written for writers |
| [STORYTELLERS.md](STORYTELLERS.md), [PLAYERS.md](PLAYERS.md) | the guides for writers and for players |
| [balance/](balance/), [crafting-agent.md](crafting/crafting-agent.md) | balance notes; how the crafting diagram is made |
| [APP_INTEGRATION_HEADLESS.md](../twinejs-integrated/APP_INTEGRATION_HEADLESS.md) | how the editor fits into the app, and the story engine |
| [CLAUDE.md](../CLAUDE.md) | working rules and conventions, for people and AI agents |

## Code layout

- `app/`: the Next.js site (React, TypeScript, CSS Modules), one folder per page (`create`, `guide`, `library`, ...). `app/main/` is the game view after login (soul slots, characters, the star map), and `app/lib/` holds logic shared by pages.
- `backend/`: FastAPI.
  - `main.py` makes the app and mounts the routers of `routes/` (listed in `ROUTERS` in `routes/__init__.py`, one module per area, all under `/api/auth`).
  - The game logic sits beside it, one module per system: `players.py`, `storage.py`, `equipment.py`, `crafting.py`, `sky.py`, and so on.
  - The story check is the `story_rules/` package and the quests are the `tutorials/` package.
  - Numbers and lists are in `data/*.json`, so balance changes rarely need code.
- `twinejs-integrated/`: a git submodule holding the Twine editor (served under `/twine/`) and the story engine (`engine/`). Work on its `develop` branch.
- `scripts/`: maintenance tools. Anything that writes is a dry run unless given `--apply`.
- `tests/`: pytest (see Tests below).

## Database

The database is **Google Firestore with MongoDB compatibility**, used through Motor. It is not MongoDB, and the differences matter:

- **Reads are billed by the whole document,** even with a projection. So a list many people read gets its own small documents (`twine_shelf`), and a number shown often is kept as a counter instead of being counted on every read.
- **`find_one_and_update` gives wrong answers under concurrency:** several callers can each get a document back as if they had won. Always call `backend.db.find_one_and_update_checked`, which writes a fresh `_writeToken` and returns the document only to the caller whose token it carries. `update_one(...).modified_count` and `delete_one(...).deleted_count` are reliable; `matched_count` is not. `tests/test_no_raw_find_one_and_update.py` fails on any direct call.
- **Transactions:** every public function that writes two or more collections runs in one transaction.
  - The machinery is `backend.db.run_in_transaction`, with the decorators `@transactional` and, in `players.py`, `@_in_transaction`. An `@_in_transaction` flow may return `BUILD_PLAYER` to answer with the player read after the commit.
  - Returning None or raising rolls everything back.
  - A write conflict (code 112) runs the whole function again after a short random wait. So the function must read what it decides on inside itself, and keep side effects such as cloud storage or email until after the commit. After 8 tries the request gets 409, "please try again".
  - `tests/test_multi_document_flows_are_transactional.py` checks that the flows carry the decorators. Adventures are the exception: they have their own statuses and recovery instead.
- **Indexes** are made once per database by `python scripts/setup_db_indexes.py` (`db.ensure_indexes`), never at startup. Never change a TTL index's `expireAfterSeconds`: creating the index again then fails.
- **Migrate old data instead of reading around it:** a change to a stored shape comes with a one-time script (`scripts/migrate_...`, dry run first), and the code reads only the new shape. Delete the script once it has run on every database.

| Collection | Holds |
|---|---|
| `characters` | one document per character (`address`, `id`): attributes, profession, gear on the body and in the bags, runes bound to the soul, Legend, timers |
| `player_characters` | per player, a light summary of every character (status, tags, timers, slot, portrait, adventure) for the soul slots screen, written alongside the character; no profession levels (read them from the character) |
| `player_vaults` | per player, the vault all their heroes share |
| `character_homes`, `character_camp` | per character, home storage (used while free) and camp storage (used while resting on an adventure) |
| `character_blueprints` | per character, its soulbound blueprints |
| `soul_slots` | per player, the unlocked slots, the starter kits claimed, the foraging pools |
| `sessions`, `nonces` | logins (both expire through TTL indexes) |
| `key_accounts`, `key_account_quota` | free logins, and the daily limit per network |
| `active_players` | who is online (a 15-minute window, cleaned up by TTL) |
| `roles` | reviewers and admins |
| `twine_stories` | the editor's working copies |
| `twine_review`, `twine_rejected` | submissions waiting for review (Approve moves them to `twine_live`), and rejections |
| `twine_live`, `twine_shelf` | live stories, and the small entry per story that the Library lists |
| `story_snapshots` | the fixed copy of a live story version that a run plays; test runs pin the pasted submission as `test:owner:storyId:hash`, with the runs that play it in `runs`: it is deleted with the last of them (`scripts/cleanup_test_runs.py` finds what stayed) |
| `test_runs`, `test_break_log` | one test run per tester and story (`_id` = `tester:owner:storyId`), and one entry per Break the thread in a test run |
| `adventure_sessions`, `adventure_log` | running adventures, and the write-once record of each finished one |
| `story_plays`, `story_history` | runs left per player and story; per hero and story, when and how it last ended |
| `player_skies`, `player_gifts` | the sky of souls, and the gifts it earned |
| `tutorial_progress` | quest steps and quest stars |
| `market_offers` | trade offers |

How storage, items and characters work is in [GAME-SYSTEMS.md](GAME-SYSTEMS.md); the sky and adventures are in [ARCHITECTURE.md](../ARCHITECTURE.md).

## Login

### With a wallet

The code is in `backend/auth.py` and `backend/routes/auth.py`; the browser side is `app/lib/signIn.ts`.

1. `POST /api/auth/challenge` returns the text to sign. Nothing is stored yet; times are UTC ISO texts:
   ```
   The Wudlands — Sign in with your wallet.
   This is a free, off-chain signature to prove wallet ownership.
   No blockchain transaction will be sent and no funds will be spent.

   Domain: thewudlands.eu
   Wallet: {address}
   Nonce: {32 random hex characters}
   Timestamp: {now}
   Session Duration: 72 hours
   Expires: {now + 5 minutes}
   ```
2. The wallet signs it. This is an off-chain signature: no transaction, no fee. Wallet extensions wrap the text in `<Bytes>...</Bytes>`; both forms are accepted.
3. `POST /api/auth/verify` checks the format and the domain, the expiry, that the nonce was never used (the `nonces` collection, unique and kept for 5 minutes) and the sr25519 signature. It then stores a session in `sessions` (deleted by TTL when it ends) and sets it as the cookie `session_token`: httpOnly, Secure, SameSite=Lax, valid for 72 hours. Because nothing lives in memory, any instance can check what another one issued.
4. Every authenticated route depends on `get_current_address` (`backend/routes/deps.py`), which reads the cookie and marks the player as online. `POST /api/auth/logout` deletes the session.

### Free login (key accounts)

This is for players without a wallet. The code is `backend/key_accounts.py` (rules in `data/key-account-rules.json`); the browser side is `app/lib/loginKey.mjs`, `keyAccount.mjs`, `keyStore.ts` and `app/main/KeyPopup.tsx`.

- **The key:** the browser makes one, `WUDLANDS-` followed by 7 groups of 4 characters: 16 random bytes in Crockford base32, plus 2 Reed-Solomon check characters, so every typo of 1-2 characters and every swap of neighbours is caught.
- **Signing:** the 16 bytes are BIP39 entropy. Their 12 words give an sr25519 account with no derivation path (the same address a wallet gets when importing them), which signs the normal challenge with `keyAccount: true`.
- **Where it lives:** the server never sees the key. The browser keeps it in localStorage only, never in a cookie, address, QR code or log.
- **Naming:** players see this as a "free login"; the code they write down stays "your key".

The rules:

- **Daily limit:** each network may start at most `newPerNetworkPerDay` (20) new key accounts per UTC day; past that, 429. The network address is salted and hashed, and an IPv6 address counts by its /64. Behind a load balancer, set `KEY_QUOTA_SKIP_HOPS`.
- **What needs a wallet:** a key account that no wallet has signed in for (`key_accounts.has_no_wallet`) can't post or accept market offers, submit a story or claim a gift (403); paid stories will need a purchase too. It gives its heroes at most 16 quest stars.
- **Cleanup:** such an account is deleted, with everything it owns, after 30 days without a visit (`scripts/cleanup_key_accounts.py`, run weekly). An account is never deleted while it has a role, a running adventure, a waiting submission, a live story, an open offer or any holdings, nor when its holdings can't be read. The terms describe this at `/gtc#key-accounts`.
- **Moving to a wallet:** "Move to a wallet" in the account menu and `/guide/wallet` show the 12 words. Once a wallet signs in for the address, it is a wallet account for good.
- **Trust:** `keyAccount` is the client's word, so a client claiming to be a wallet only skips the quota and the cleanup.
- **The screens:**
  - The wallet picker hands over to the key popup when it finds no wallet, and a saved key logs in at once.
  - A login with a key leads to the Play page, except on the quest page, where the player stays (logging in is a step of Quest 1; 2026-12-14). A wallet login always stays on its page.
  - The header's Log in / Log out button shows "Free login", which opens Show my key / Log out. Logging out forgets the key on that device.
  - The key card (Save as picture, Print) carries the Telegram QR code (never the key) and the site's address.
  - After a hero is made, a key player is asked once per device whether they wrote the key down (`remindKeyAfterHero`).
  - A browser still holding the key of an account a wallet has since signed in for offers to forget it.
- **Records:** `key_accounts` (`_id` = address) is written at the first key login, and only for an address with no player data. It keeps `lastVisitAt`, and `walletLoginAt` once a wallet signs in. `GET /api/auth/me` sends `keyAccount` (`since`, `hasWallet`, `deleteAfterDaysAway`).
- **The quota's details:** `key_account_quota` keeps the network as a salted hash (`NETWORK_HASH_SALT`) for 2 days. The address is read from the right of X-Forwarded-For, skipping private hops.
- **The cleanup's details:** it deletes everything in `ACCOUNT_COLLECTIONS` plus the account's closed market offers, and keeps `adventure_log` and `twine_rejected`.
  - It reads everything again in one transaction before deleting (`delete_abandoned_key_account`).
  - Holdings that can't be read count as held (`balances.holds_any_asset` returns None for "can't tell", never "empty").
- **Tests:** `node --test scripts/make-key.test.mjs`, `tests/test_key_accounts.py` and `tests/test_cleanup_key_accounts.py`. `node scripts/make-key.mjs [key]` makes a key or reads one.

### Who is online

`backend/active_players.py`: `{address, last_active_at}`, counted while under 15 minutes old (`ONLINE_WINDOW`).

- Every authenticated request and the login mark the player (`mark_active`), an upsert throttled per instance to one write per address per 5 minutes; the login forces it. A failure is logged and never fails the request.
- The header badge (`VersionBadge.tsx`) asks `GET /api/auth/active-players/count` every 5 minutes while the tab is visible, which also keeps a reading player online. Logout deletes the entry.
- The 8-hour TTL index only cleans up; the count filters by the window itself.

### Roles and holdings

- **Roles:** the `roles` collection holds `{address, roles: ["reviewer" | "admin"]}`, and admin includes reviewer (`backend/roles.py`; pages ask `GET /api/auth/me/roles`). To grant one, see SETUP.md, "Reviewer / admin roles".
- **Holdings:** what a wallet holds opens soul slots (`backend/soul_slots.py`). `backend/balances.py` reads DOT and WUD on AssetHub through Subscan, Hydration over its own RPC (`backend/hydration_rpc.py`) and NFTs. Holdings also keep a key account from being cleaned up.

## A story's way: editor, submit, review, live

A story's text lives in Firestore and its images in the cloud storage bucket, one collection and one image folder per stage. The routes are in `backend/routes/stories.py` and `backend/routes/reviews.py`, the submission rules in `backend/submission.py` and the bucket code in `backend/twine_images.py`.

| Stage | Text in | Images in | Removed when |
|---|---|---|---|
| Writing | `twine_stories` (and the browser) | `twine-images/{wallet}/create/{storyId}/` | the author deletes the story |
| Submitted | `twine_review` (status `submitted`) | `twine-images/{wallet}/review/{storyId}/` | approve, reject or delete |
| Live | `twine_live` (`_id` = story id), `twine_shelf`, `story_snapshots` | `twine-images/served/{storyId}/` | never |
| Rejected | `twine_rejected` (a record with the reason) | none | never |

**Who may do what with a submission** (the backend decides, the Library and the editor only hide the buttons):

| | In the 7 days of grace | After them, until it is decided |
|---|---|---|
| Author | submit again, load a reviewer's version, Play on server, delete | load a reviewer's version |
| Reviewer | edit (text and images), Play on server | edit, Play on server, approve, reject |
| Admin | as a reviewer, and delete | as a reviewer, and delete |

**What each step copies, overwrites and deletes** (text and images alike, unless it says otherwise; checked 2026-12-21):

| Step | Author's own copy | Submission | Live |
|---|---|---|---|
| Submit, the first or again | stays | a copy of the author's; overwrites the earlier one, a reviewer's edits too (the editor asks first, unless the author loaded them) | |
| A reviewer edits | stays | Save review overwrites the text; an uploaded image overwrites the one of the same name and a deleted one is gone, without waiting for Save review | |
| Author loads the reviewer's version | overwritten: the text, and the images that differ; those the reviewer deleted are deleted | stays | |
| Delete (author or admin) | stays | deleted | |
| Reject | stays | deleted; the reason stays in `twine_rejected` | |
| Approve | stays | copied to live, then deleted | the text, and the images the story shows |
| A practice story's 7 days are over | stays | deleted, the next time the Library's list is read | |
| Author loads the live version | overwritten: the text, and the images that differ | | stays |
| Author deletes the story in the editor | deleted | stays | stays |

Overwritten is overwritten: no step keeps the earlier version. Only the bucket holds deleted and overwritten files for 7 more days (soft delete), for an admin to restore by hand. If deleting images fails, the step still counts, and "Image cleanup" below finds them later.

### 1. Writing

- **Text:** the editor keeps stories in the browser. While the author is logged in, each change is saved to `twine_stories` ten seconds after the last one, and stories the database lacks are uploaded when the editor opens.
- **One account's stories at a time** (2026-12-21): a browser keeps the stories of every account that uses it, but the editor shows and saves only those of the one logged in, and the server refuses a story another account has. After a Log out only stories written without a login are shown (`APP_INTEGRATION_HEADLESS.md`, "Cloud sync").
- **Images:** the Image Manager uploads them through the backend into `create/{storyId}/`, with thumbnails under `thumbs/`.
- **Delete and Duplicate:** deleting a story also deletes its `create/` folder (best effort, after the database delete). Duplicate copies the folder to the copy's new id.
- **The sealed frame:** the editor runs every story (Test, Run here, Play, Proof) in a sealed frame without the viewer's login: `sandbox="allow-scripts"` and a CSP first in the frame's head (`SEALED_FRAME_CSP`: `connect-src 'none'`, no forms, images only from the story bucket, fonts only `data:`), with in-memory storage for SugarCube. So story code can't use anyone's session or send anything out (`twinejs-integrated/src/util/replace-dom.ts`; checked in real Chromium). There is no `allow-modals`, so no alert or prompt can appear over the app's address; SugarCube's error alerts become a box in the page (`DIALOG_SHIM`).
- **The test party:** a story may hold a `TestCharacters` scene, a JSON list of up to 4 heroes (at most `$meta_maxCharNum`), checked like real characters: names, races, birthsigns, professions and groups, attribute budgets, real item ids, Legend 0-100 with one side per pair (`backend/test_characters.py`).
  - Test, Run here and Play first send it to `POST /api/auth/twine-test-party`, which needs no login, stores nothing and lists at most 20 problems. With problems the story doesn't start; without, the answer is the party as a story reads `$char`.
  - The editor then sets `$char` and `$lead` at every scene as the engine does, carrying only Legend changes on (`APP_INTEGRATION_HEADLESS.md`, "Test party in the editor").
  - On submit a problem refuses the story. The party is stored as `twine_review.testCharacters`, and beside it the scene as written, `testCharactersScene` (text, tags, place and size), which review copies put back unchanged (2026-12-19); Save review stores the reviewer's, and Approve copies both to `twine_live`. A story is valid without the scene, and nothing adds one: without it there is no test party and no Play on server, until its author resubmits with one in the 7 days of grace or a reviewer adds one with Save review.
- **Story formats:** only the built-in ones, Paperthin and SugarCube 2.37.3 (`platformStoryFormat` in `twinejs-integrated/src/store/story-formats/defaults.ts`). A format's code runs on the app's address with the login, so users can't add their own: the button is gone, the formats' `repair` drops any added before, and review copies always use the built-in SugarCube. A submission must name exactly SugarCube 2.37.3.
- **The starter template:** writers start from `public/downloads/wudlands-starter.twee`, downloaded from the Handbook in Creator Tools.
  - `tests/test_starter_template.py` imports it the way the editor does and runs the submit check. As imported, only its placeholder title is refused; with a real title it passes without a warning.
  - Its comments stand on their own lines (the passage editor is narrow) and never hold `[[links]]` or `[img[...]]`, because the structure and image lookups read the raw text.
  - The platform's four scenes stand Tall (100 by 200) down the left side, one grid step (25) apart: StoryInit, LastResort, TestCharacters, then Retreat, last because it may lead on to more scenes (2026-12-19). A review copy shows the TestCharacters scene where its writer left it, as submit stores the scene's place and size with it.

### 2. Submit

Submitting needs a wallet.

1. The submit check runs (below). A `BLOCK` finding refuses the submit; every other finding is stored as a warning.
2. Every picture the story shows must be in `create/`. The folder is copied to `review/{storyId}/`, replacing what was there.
3. The submission is frozen in `twine_review` with status `submitted`. The test party is stored as its own field, never as a scene, with the scene's text, place and size beside it for review copies. The final write runs in a transaction that also looks in `twine_live`, so a live story never gets a waiting entry again.
4. Each author may have one free story (`$meta_access` free) in total, waiting for review or live (2026-12-27; before, one in the queue at a time). The live ones are looked up on the shelf's small entries (`twine_shelf`, index on `address`). The check runs on submit and on Save review.

The editor copy and its `create/` folder stay with the author, who keeps working on them. Deleting them leaves the submission and the live story. **Open in editor** on the author's own Library cards (waiting, at any time, or live; 2026-12-27) opens `/twine/#/mine/{storyId}` (`src/routes/mine-load`). It opens the story if the editor has it. If the author's cloud has it, it waits for the editor's start-up merge, so no second copy is made. If it is gone from both, it brings back the platform's version (`GET .../version`, then `POST .../version-loaded` for the pictures) under the story's own id and IFID, as the author's own story. A rejection deletes the submission, so a story deleted in the editor and then rejected is gone.

### 3. Days of grace (7 days after the last submit)

- **The author** may submit again: this replaces the frozen copy and its pictures, and restarts the 7 days. The editor's submit bar says where the submission stands (2026-12-27): "Waiting for review · 5 days left" (in the last day hours, in the last hour minutes) with **Submit again** and Play on server, the same after a submit; after the 7 days "The 7 days of grace are over: it waits for the reviewers" and no Submit, which the server would refuse (409). It counts down to `graceEnds` from `GET /me/twine-stories/{id}/submission` and from the submit's answer, and reads the submission again after a refused submit.
- **Delete** (the author, or an admin at any time; reviewers never, they reject) removes the waiting entry and its `review/` folder, never the editor copy. It only goes through if the entry hasn't changed since it was read, so a resubmit that lands in between survives (`tests/test_review_delete.py`).
- **Reviewers** may open and edit the submission (Save review, pictures; 2026-12-21), but Approve and Reject wait for the end of the 7 days, which an edit doesn't restart.
- **An author and a reviewer at once** (`_review_changes` in `backend/routes/reviews.py`, `tests/test_story_version.py`): every reviewer's change is recorded in `reviewEdits` (`by`, `at`, and `scenes` or `image`). `GET /me/twine-stories/{id}/submission` tells the author what they haven't loaded (`reviewChanges`), and the editor's bar offers **Load their version**. A submit over it answers `reviewerEdited` and stores nothing, unless it names that change in `replaceReviewEdit`. A submit that goes through clears the record.
- **Loading** (`src/components/submit-review/use-load-version.ts`): the editor reads `GET /me/twine-stories/{id}/version`, asks the author, calls `POST .../version-loaded` (into `create/` the pictures that differ, out of it those a reviewer deleted since the last load; `authorLoaded` on the entry), then puts the text in place. It overwrites the author's copy and keeps none of it (Undo brings the text back while the page is open). For a live story the same routes give the live version.

### 4. Before the reviewers

After the 7 days the story is locked for its author and waits for review, with no time limit.

- **Opening it:** reviewers open a local review copy in the editor (`/review/:owner/:storyId`, `twinejs-integrated/src/util/review-copies.ts`), with new ids and the `review/` pictures, never synced, submitted, duplicated or archived. The copy's id starts with `review-`, so that holds even when its mark in `localStorage` is lost, and the server refuses to store such an id (2026-12-21: an older editor tab wiped a newer tab's mark, and the copy was uploaded as the reviewer's own story). `GET /twine-reviews/{owner}/{id}/story` sends it with today's check run on the stored submission (`checkProblems`, `checkWarnings`), and Test, Play and Publish refuse the copy until a Save review passes; a missing or malformed list counts as unchecked (`refuseUncheckedReviewCopy`).
- **Save review** (`PUT /twine-reviews/{owner}/{id}`) stores their fixes to the frozen copy after the full submit check, also in the author's 7 days. It sends the change the copy was opened with (`baseEdit`): when another reviewer changed scenes since, the answer is `reviewerEdited` until the save says to replace that. Its pictures come only from `review/`. Reviewers list, add, replace and delete those (`GET`, `POST`, `DELETE /twine-reviews/{owner}/{id}/images`, the review copy's Image Manager, 2026-12-21): stored under the author's wallet and story id, only in `review/`, recorded in `reviewEdits` too; one the submission shows can't be deleted, and Approve refuses a story whose picture is missing. The author's ids, name, IFID and wallet are kept, `lastUpdate` is untouched, and every save is recorded in `reviewEdits` (`tests/test_review_edits.py`).
- **Held stories:** a story with code (`CODE`) or with something the engine can't play yet (`UNSUPPORTED`) waits: Approve refuses it.
- **Practice stories** (`<<set $meta_quest to true>>`, taught in the quests) never reach the reviewers: reading `GET /twine-reviews` deletes those past their 7 days, with their pictures (`_sweep_quest_submissions`), and Approve refuses them.

### 5. Approve or reject

- **Approve** runs the check again on the stored submission, so a submission older than a rule can't go live.
  1. The pictures the story shows are copied from `review/` to `served/{storyId}/`; unused ones aren't (2026-12-21). This folder has no wallet in its path, because served pictures are public.
  2. In one transaction: the story goes into `twine_live` (with who approved it, the test party and the Legend points), its shelf entry into `twine_shelf`, and the review entry is deleted. A Save review since the check (`editedAt` changed) gives 409 "The submission changed meanwhile" instead, so nothing unchecked goes live.
  3. `review/` is deleted.
- **What `twine_live` keeps:** `passages` as the check read them, with widgets, includes, header and footer pasted in, and `sourcePassages`, the writer's own, when they differ (`_live_story_doc`). Listings name their fields, so neither is ever sent with them.
- **From then on the story id is locked for good:** the author can't submit it again. Changes go out as a new story (the editor's Duplicate), and only the platform fixes a live story.
- **Reject** deletes the entry and its `review/` folder and writes a `twine_rejected` record. The reason is shown publicly, and the author may submit again.
- **A live story's price** goes up only, one step at a time: free → trial → paid, never back (2026-12-27). Its author does it on the story's shelf card (`app/library/PriceUpgrade.tsx`, `POST /api/auth/me/twine-live/{storyId}/access`, `upgrade_live_access`). The story stays the one place for it: the `$meta_access` line in StoryInit is rewritten in `passages` and `sourcePassages` (`twine_graph.replace_set_value`, the line `_extract_set_value` reads), and `metadata.meta_access` and the `twine_shelf` entry follow, in one transaction. The live doc keeps `accessChanges` (`by`, `at`, `from`, `to`). The next run reads the price, and a run under way keeps its snapshot (`tests/test_live_access_upgrade.py`).
- **The Library** (`/library`) shows all four stages as covers, with the reviewers' and authors' buttons: Open in editor (a review copy for reviewers, the author's own story for its author, also on their live stories' covers), Approve and Reject (with a reason, shown publicly) for reviewers, the last two only after the 7 days; Delete for the author in the Days of Grace and for admins. Its shelf reads `GET /twine-live` (no login), which reads only `twine_shelf`: public fields, the cover's served address, and `plays`, a counter raised once per run when it ends (`adventures._finalize`, guarded by the session's `playCounted`). A live story taken down by hand takes its `twine_shelf` entry with it (`tests/test_live_shelf.py`).

### 6. Playing

- Adventures play only `twine_live` (`adventures._live_story`).
- At an adventure's start the live story is copied into `story_snapshots` (`_id` = `author:storyId:hash`), with its step graph (`backend/twine_graph.py`). A running adventure keeps its snapshot, so a new version never breaks a run.

### Image cleanup

The bucket doesn't record when a file was last read. So `scripts/cleanup_story_images.py` deletes a folder only when both hold: nothing uses it, and its newest file is older than 30 days. A `review/` folder is used while that wallet's submission waits, a `served/` folder while the story is live (both since 2026-12-21: a submission's copy whose delete failed at Approve used to stay forever), and a `create/` folder while its story is in any of `twine_stories`, `twine_review` and `twine_live`. The 30 days cover pictures uploaded before a story's first sync. The script is a dry run by default (`--apply` to delete, `--days` for a longer grace time); it refuses to apply when the database lists no story at all, and reads the stories again right before deleting.

## The story check

The check reads a story without running it: an allow-list read the way SugarCube reads a scene. It runs on submit, on Save review, on Approve and in the quests' Quest check. The code is the `backend/story_rules/` package, plus `backend/story_paste.py`, which pastes widgets, `<<include>>` and the header and footer scenes first. The platform's own rules (StoryInit metadata, endings, images, genres) are in `backend/submission.py`. The rules for writers, with accepted and refused examples, are in [STORY-RULES.md](STORY-RULES.md); `tests/test_story_rules.py` plays every example.

Every finding has a weight:

| Weight | Effect |
|---|---|
| `BLOCK` | refuses the submit: code in the wrong place, anything that loads or leads outside, system words, broken platform or game rules |
| `CODE` | the story waits: code, or anything the reading can't follow |
| `UNSUPPORTED` | the story waits: what the engine can't play yet |
| `NOTE` | a warning only |

A waiting story can't be approved: the control layer couldn't follow where it leads, and reviewers couldn't read what it shows players. The warnings are stored on the review entry (`warnings` as `{place, line, kind, message}`, with the flags `held` and `hasCode`); the public queue shows only `warningCount` and the flags.

How it reads:

- **Pasting first:** widgets with written-out arguments, `<<include>>`, and `PassageHeader`/`PassageFooter` around every scene. What can't be pasted stays and waits. The limits are 64 KB per scene and 512 KB per story, and findings in pasted text name both lines (`SourceMap`).
- **Only listed macros and expressions:** a typed expression grammar with no free words, so `Config`, `State`, `setup` and `window` can't appear. Character fields are allowed only by kind: names printed alone, fixed lists only compared with known values, equipment only `.includes()` of a real item or family id, Legend only `+=`/`-=` of whole numbers.
- **Plain words where SugarCube would run code:** a link's text, the story's name, and quoted text. SugarCube runs a link's text as JavaScript, so `[[alert(1)|Cave]]` would run.
- **Every text a player can pick is unique in its scene,** unless it stands in different branches of one `<<if>>`/`<<switch>>`. The engine seeds SugarCube's random numbers per run, so the scene shown again for the click takes the branch the player saw.
- **Skipped parts are still scanned:** a refused command's arguments, a refused scene and CSS in a scene are scanned for the worst cases. A scene with a waiting warning gets no dead-end refusals on top.
- **The platform's parts of the page** (`.wud-...`, `#ui-...`, `[data-passage]`, the scene's side padding) are off limits to the stylesheet and to scenes (`PLATFORM_CSS`, `PLATFORM_HTML`). The text inset is the story's `--scene-gutter` (0-48px).
- **Run away** (`story_rules/expression.py`): a scene switches it off as a whole, never inside an `<<if>>`/`<<switch>>` or from a click, so the step check can read it from the scene's text (`twine_graph._locks_run_away`). Nothing else about it is checked: a player held anywhere has Break the thread (2026-12-13).
- **Endings, genres, Legend points and the test party** are the platform's rules (STORY-RULES.md, "Endings"; `$meta_genres`; at most 2 Legend pairs, `legendPoints` per pair at most 10).
- **Tests:** `tests/test_story_rules.py` (every example of STORY-RULES.md), `test_story_check_weights.py`, `test_story_endings.py`, `test_story_paste.py` and `test_twine_syntax.py`.

## Adventures and the story engines

### Three Cloud Run services

The two story engines exist for one reason: story code must never run where the game's credentials are. Details are in ARCHITECTURE.md, "The three services" and "Engines".

| Service | Runs | Story code |
|---|---|---|
| `serverless-wudlands` | the website, the editor's files, login and the FastAPI backend. It holds the database and the bucket, and decides every step of an adventure | **never** |
| `engine-live` | the real SugarCube 2.37.3, one click at a time, for live stories | reviewed stories |
| `engine-test` | the same engine for submitted stories, for test runs by authors and reviewers; capped at two instances; when both are busy, Cloud Run holds a call up to 10 s, then answers 429 | unreviewed stories |

- **Nothing to steal:** the engines run under a service account with no roles, and have no database, bucket or secrets.
- **No way out:** their outgoing traffic goes into a private network with no route to the internet, a deny-all firewall and no name lookups.
- **Only the main service calls them,** and it picks the engine by where the story came from, never from anything the browser sends.
- **One worker per run** on both engines (a fresh worker per click until 2026-12-17), so a story can only spoil its own run, never another player's or another story's; kept workers are ended when idle or when they use CPU between clicks.

Both engines are one image, built from the submodule's `engine/`. Deploy and network setup are in SETUP.md, "Story engines".

### The engine

The engine is real SugarCube in Node with jsdom, so players get exactly what the author tested in the editor. `POST /start` begins a story, `POST /step` applies a click and `POST /move` sends the story to a scene the server picks (`Retreat`, `LastResort`, a check's outcome). Each call brings the story, the saved state (a few hundred bytes) and fresh character data (`$char`, `$lead`). It returns the cleaned scene, the new state, the ending if one was reached, and the Legend changes. Nothing is kept between calls except built story pages. Each click has 3 seconds of its own CPU time (10 seconds in all) and a memory cap. Its design is in APP_INTEGRATION_HEADLESS.md, "The engine (Node.js + jsdom)"; its tests run with `cd twinejs-integrated/engine && npm test`.

### The control layer (planned)

The engine only calculates; `serverless-wudlands` decides (ARCHITECTURE.md, "`serverless-wudlands` is the control layer"). For each click it:

1. checks the session, the step counter `seq` and that the choice is offered;
2. sends the snapshot, the state, the characters and the click to the right engine;
3. distrusts the answer: the next scene must be one the choice can lead to (the step graph), Legend changes must stay within the rules and the story's points, and the HTML is cleaned again;
4. applies what only Python may do: skill checks, injuries and other consequences. Story code changes nothing but Legend.

`LastResort` is reached only when the engine fails, and gives the run back. `Retreat` opens only through the platform's Run away button.

### Test runs (built 2026-12-18 and 2026-12-19)

The first part of the control layer: the author or a reviewer plays a submission on `engine-test` with its test party, and nothing is changed anywhere (ARCHITECTURE.md, "Test runs").

- **`backend/engine_client.py`** calls the engines: their addresses from `ENGINE_TEST_URL` and `ENGINE_LIVE_URL`, an ID token from the metadata server on Cloud Run, the run's session affinity cookie, one more try after a refusal (`busy` after two), and the story sent only when the engine asks (`unknown_snapshot`). Calls run in their own thread pool.
- **`backend/scene_html.py`** cleans each scene again by allow-lists of tags and attributes, and turns picture names into the bucket addresses of the story's stage.
- **Logged** (one JSON line each, `backend/cloud_log.py`; in Cloud Logging filter by `jsonPayload.event`), with the story version (`snapshot`) and the scene:
  - `scene_cleaned_again`: what the second cleaning removed. WARNING when it is something the engine's own cleaning removes (a script, an event attribute, a picture from outside, a text field, a style beyond the hotspots'): an engine bug, or a story that got out of its page. INFO when the two cleanings merely differ (a tag the engine keeps, a comment). A healthy engine's scenes give neither (tested with links, pictures, inputs and hotspots).
  - `engine_answer_refused` (WARNING): an answer the control layer didn't take: a scene the story doesn't have, a step its graph doesn't allow, a state over 64 KB, HTML over 256 KB, malformed choices, a skill check or loot the scene doesn't have.
  - `test_run_last_resort` (INFO): a test run that went to LastResort, with the engine's status.
- **`backend/test_runs.py`** with its routes in `backend/routes/test_runs.py`, under `/api/auth/me/test-runs/{owner}/{storyId}`: start or start again (`POST`), the run as it is (`GET`), End (`DELETE`: an ended run is deleted, 409 while it goes on), `/step`, `/run-away`, `/jump` (any scene a player can be shown, the story's variables as they are; one that can't take it changes nothing, 422), `/variable` (a story variable, new or overwritten, into the saved state's `active`; never the platform's values, 422; the view's `variables` lists the story's, the latest changed first), `/lead`, `/equipment` (with `rune: true` a rune bound to the soul; the best hunter's charm among the items counts as worn), `/check` and `/check/lead`, `/break` and `/break/answers`.
  - **Skill checks** (2026-12-29, ARCHITECTURE.md "Skill checks"): `/check` names a check the scene shows by its text (and who tries a `pick` check). The skill, level, who and the two scenes come from the step graph's `checks` (the story check's reading, `scene_outline`), never from the engine; `backend/skill_checks.py` (`take_together`) rolls with the test heroes as the scene showed them (`shown`, the lead as shown: `shownLeadId`). The harm stays on the run's copy of the party for the rest of the run; a deed's Legend joins the run's Legend once per hero and skill (`deeds`). Then `/move` enters the scene the roll decided, and the view's `checkResult` (who tried, what each lost, who died, the odds and the roll from 1 to 100) shows with it. When the lead fell the run waits (`pending`, the view's `needLead`) until `/check/lead` names a new lead; when nobody can act, the run ends as `fallen` before the failure scene. Logged as `test_run_check` (INFO).
  - **Loot** (2026-12-31, ARCHITECTURE.md "Loot"): the engine's answer names the `<<loot>>`s a scene shows (`loots`: place and level), taken only when the step graph's `loots` has them for that scene. `_search` rolls each the first time the run gets to it (`looted`: scene, place and level), with `backend/loot.py` (`find`) by the steps of a player's first run: a find drops in full while any of the run's 8 points are left, the next five hold a few coins (`leftover`, counted in `leftovers`), epic only in a success ending. The view's `found` holds what this scene gave, the summary's `loot` everything; what still helps joins the lead's items (`_carried`), as a real find counts from the next scene on. No bags, no camp and no count per player and story yet. Logged as `test_run_loot` (INFO).
  - Every answer is checked: the scene must be one the click can lead to (`twine_graph.step_allowed`), a failing engine moves the run to `LastResort`, and the tester's summary keeps the engine's message.
  - Every move is a conditional update on `seq` and the run's token: a stale click gets 409 with the run as it is, and so does a click of a run that Start again replaced. A call `engine-test` didn't take gets 503 and changes nothing.
  - A run left alone for 7 days counts as ended when it is read. `python scripts/cleanup_test_runs.py` (a dry run; `--apply` deletes, 2026-12-21) deletes the runs nobody touched for 7 days, whose testers closed the tab without End, and the story copies no run plays; never the copies adventures play, nor the test log (`tests/test_cleanup_test_runs.py`).
- **The tale page** (`app/tale/`, at `/tale/test/{owner}/{storyId}`): `TaleClient.tsx` opens the run, or starts one when the tester has none, and sends every click with the step counter it last got; a 409 shows the run as it is, a 503 says the loom is busy.
  - **The sealed frame** (`sceneFrame.ts`, `SceneFrame.tsx`): an iframe sandboxed without `allow-scripts` but with `allow-same-origin`, so nothing in it runs and the page itself reads its clicks (by `data-choice`, an index into `choices`; a skill check's by `data-check` and its `pick` name by `data-check-who`, an index into `checks`) and what is picked in its inputs (radio and checkbox labels, a drop-down's option, a cycle's current option, the texts the step's `picks` names). Its content rules (`frameContentRules`) let it load only pictures from the story's review folder (`imageBase` in the run). The page groups the radio buttons (the cleaning takes their names), makes links and cycles keyboard choices, turns cycles, takes SugarCube's `passage-in` off each scene, which would otherwise stay invisible, draws a check's mark into its empty span, and hides the marks and `pick` names (`wud-solo`) while fewer than two heroes can act.
  - **Its styles** (`frameCss.generated.ts`, made by `node scripts/generate_tale_frame_css.mjs` from SugarCube's format and the editor's `wudlands-runtime.ts`, checked by `tests/test_tale_frame_css.py`): SugarCube's own look, the Wudlands defaults, the story's stylesheet, the Wudlands platform rules, as the editor publishes a story.
  - After a skill check (`CheckLine` in `TaleClient.tsx`): one line beside the menu's triangle with what it cost or gave, a tap shows all of it; only with an impact, or always with the menu's **Show odds** on (kept in `localStorage`, `wud-show-odds`), which adds "Passed: rolled 75 of 85% chance". A `pick` check's name opens the list of who can act; the new-lead panel blocks until a new lead is named.
  - After loot (`TaleLoot.tsx`): a small window over the scene with what was found, for the tester with the place, the level and the run's points; Go on closes it.
  - The menu (`TaleMenu.tsx`, its buttons on a swiped band in `MenuDial.tsx`), the end with its summary and Break the thread's question (`TaleEnd.tsx`), and the hold buttons (`HoldButton.tsx`) sit outside the frame. A run's opening (`with_story`) brings `story` for the menu: the submission's public StoryInit metadata, genres and scene count, as the Library shows them, never `privateMeta`.
- **Play on server** (`GET /api/auth/me/twine-stories/{storyId}/submission` for the editor's submit bar, `hasTestParty` in the review list for the Library, and in a reviewer's copy and Save review's answer for the editor's review bar, which plays the version saved on the server, 2026-12-27): only whether the submission waits and has a test party, that is a stored scene with its checked party. Its author plays it only in the 7 days of grace, while they may still change it; after them only reviewers start test runs (`test_runs._may_start`, 403; the bar's `graceOver` and `mayTest`, the Library's notes), 2026-12-19.
- **Locally:** start an engine (`cd twinejs-integrated/engine && npm start`, port 8080) and set `ENGINE_TEST_URL` in `.env` (`.env-example`).

### Sessions and runs

- **One document per running adventure:** `adventure_sessions` holds the party, the pinned snapshot, the scene, the saved state and `seq`. Its status goes `starting → active → ending → done`, then it is deleted, leaving a record in `adventure_log`.
- **Every step is a conditional update on `seq`,** so two requests can't both apply one step. `recover_adventures` finishes or undoes a request that died halfway, the next time the player lists or starts adventures.
- **One adventure at a time:** a character is in at most one, linked through `availability.adventure` (`{sessionId, storyId, title, coverImage}`, on the character and its `player_characters` entry; the previews route adds the cover's addresses as `cover`, so the soul slots can group heroes by session). Adventures, crafting and foraging exclude each other.
- **The records:**
  - `adventure_log` (`_id` = session id) keeps the members, the outcome (`finished` or `aborted`), the ending scene and the trail.
  - A finished run also writes, per member, `story_history` (`_id` = `address:characterId:storyId`, one document per hero and story, so the character document doesn't grow): `finishedAt` (what follow-up stories will read) and the last `ending` (`{ending: success|failure, ran, died, at}`). The ending is the ending scene's `$isEnding` from the step graph (`adventures._ending_of`); running away is always a failure; `died` means dead when released; `LastResort` keeps none.
  - It also adds to `stats.adventureFinished`. Clicking Run away instead adds to `stats.adventureRunAway` for every member at once (`_count_run_away`, once per member, conditional on `availability.adventure.ranAway`), and such a run never counts as finished.
  - Camp storage is discarded.
- **The step graph** (`backend/twine_graph.py`, saved in the snapshot): every way on that the story check reads in a scene (links, picture links, buttons, `<<goto>>`, random jumps), plus `Retreat` from main-story scenes that don't switch Run away off, and `LastResort` from anywhere.
- **Runs per story** (`story_plays`) follow the story's `$meta_access`:
  - free stories need no counter; trial stories start with 1 run, paid stories with 0, and a purchase adds 3;
  - starting takes a run (at 0, HTTP 402);
  - a finished ending, success or failure, keeps it spent, while `LastResort` or a failed start gives it back;
  - taking and returning are keyed on the session id, so a retry never charges or refunds twice.

## Revenue and the blockchain (planned)

When a player pays for a story, 80% goes to the wallet address of the story's author and 20% to the platform. The platform targets Polkadot. No separate Ethereum address is collected: a payment on an Ethereum-compatible network would go to the address the author's wallet makes from the same recovery phrase (Nova Wallet, Talisman and SubWallet show it), confirmed with the author first. The server can't work that address out from the Polkadot one, and Polkadot Hub's mapped contract address is a different one that only works there.

Revenue and player progress will be copied from Firestore to the ledger from time to time. Firestore stays the place for fast queries.

## Tests

- **Backend:** `source .venv/bin/activate && python -m pytest tests -q`. The tests run against the database in `.env` (today the beta database), so give test characters distinct slot numbers within one test, and never run two copies of the same test file at once: they share test players. A full run takes about 40 minutes.
- **Race tests** use real parallel requests (the `warm_pool` fixture in `tests/conftest.py`).
- **Live tests** read Subscan, Hydration and IPFS, and skip without the keys in `.env`.
- **Key format:** `node --test scripts/make-key.test.mjs`.
- **Engine:** `cd twinejs-integrated/engine && npm test`.
- **Test runs:** `tests/test_test_runs.py` starts a local engine as Cloud Run runs it, and skips without `node` or the engine's build (`cd twinejs-integrated/engine && node build.js`).
- **Editor:** the submodule's Jest tests, `cd twinejs-integrated && npx jest` (its `npm test` starts Jest's watch mode). `import.meta` stays in modules that Jest mocks (`src/util/base-url.ts`, `src/util/i18n.ts`, mocked in `src/setupTests.ts`).
- **Before a push:** `npm run lint` and `npm run type-check`. `npm run build` ends with `scripts/next-build/check-chunks.mjs`, which fails when a production script doesn't parse.

## Tools

- **[Twine](https://twinery.org/):** the free, open-source tool writers use for branching stories, built into the site as our editor.
- **[draw.io](https://www.drawio.com/):** the crafting diagrams ([crafting-agent.md](crafting/crafting-agent.md)).
- **AI tools for text and pictures:** [ChatGPT](https://platform.openai.com/chat) for text, and [OpenAI's image generation](https://platform.openai.com/playground/images) with transparency for pictures, both pay per request.
- **[GitHub](https://github.com/)** for version control, **[Google Cloud Run](https://cloud.google.com/run)** for hosting, **[Firestore](https://cloud.google.com/firestore)** for data.
- **[Polkadot.js](https://polkadot.js.org/)** and the wallets built on it for login, and later payments.
