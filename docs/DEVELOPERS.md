# The Wudlands — Developer's Guide

![Engine Architecture](/public/images/dev-section/engine.jpg)

This is the core engine that hosts and runs several adventures in parallel for users. It tracks the current position of an adventurer, game-specific variables, and session status.

Want to run the project locally? See [SETUP.md](../SETUP.md) for the full setup instructions.

## Architecture Overview

The Wudlands platform is built on a **Next.js** frontend and a **FastAPI** backend. The frontend handles rendering, player interaction, wallet integration, and scene content display. The backend is responsible for session state, addon loading, player routing, play count tracking, and revenue share logic. Both layers are designed to run multiple player sessions concurrently without interference — each session is isolated, stateful, and independently routed through its addon's scene graph.

| Layer | Responsibility |
|-------|---|
| Next.js Frontend | Scene rendering, player input, wallet connection, image display, CSS filter application, adventure selection UI. |
| FastAPI Backend | Session management, addon loading and validation, scene graph traversal, play count tracking, dependency resolution, revenue split logic. |
| Addon Engine | Stateless per-request scene lookup. Falls back to `LastResort` on missing scene. Each player session is independently routed with no shared in-memory state. |
| Scene Graph | An id-keyed map of scene objects defined in the addon. Traversed by player choice. Any relationships, loops, and branches are valid structures. |
| Session State | Stored in a shared persistence layer. Holds current scene id, play count, completed adventure record, and player identity. |
| Addon Validation | Schema-checked on contribution. Required fields, scene existence, choice targets, and ending flags are all verified before an addon is made available to players. |
| Dependencies | Resolved per player at adventure entry. Completed addons are recorded. Unlocks are evaluated on completion and made available immediately. |
| Revenue Share | Applied at transaction time. 80% to the contributor's wallet address, 20% to the platform. Polkadot; on an Ethereum-compatible network the address the same recovery phrase makes, confirmed with the contributor first. |
| Blockchain | Currently Polkadot. Migration to another chain might happen. |
| Soul Slots | Ten welcome-page creation slots. One free, nine gated on wallet holdings — NFT collections, token balances, and Grid Miner stars. Checked per wallet and cached, re-verified on roughly one login in thirty-three, or immediately via the Reload button. |

### Three Cloud Run services

The platform runs as three Cloud Run services. The main one holds the whole game. The two story engines exist for one reason: story code must never run where the game's credentials are. Full details are in [ARCHITECTURE.md](../ARCHITECTURE.md), "The three services".

| Service | Runs | Story code |
|---|---|---|
| `serverless-wudlands` | The whole game: the website, the Twine editor's files, the wallet login and the FastAPI backend. It holds the database and the image bucket, and it is the control layer that decides every step of an adventure. | **Never** |
| `engine-live` | The real SugarCube 2.37.3, one click at a time, for **live** stories (`twine_live`) that players play. | Reviewed stories |
| `engine-test` | The same engine for **submitted** stories (`twine_review`), when their author or a reviewer does a test run. Test runs have no effect on characters. | Unreviewed stories |

**What the engines are for.** A Twine story is a SugarCube program: its `<<set>>`, `<<if>>` and links are evaluated as JavaScript. The story check reads every story without running it and keeps code out, but the engines are built for the case where something slips past it:

- **Nothing to steal:** the engines run under `engine-sa`, a service account with no roles, and they have no database access, no bucket access and no secrets. `serverless-wudlands` loads the story and the saved state, sends them with the click, and saves what comes back.
- **No way out:** all their outgoing traffic goes into the private network `engine-net`, which has no route to the internet, a deny-all firewall rule and a DNS policy that answers no lookups. Every deploy checks this.
- **Only the main service calls them:** callers need `roles/run.invoker`; the browser never talks to an engine and never picks one. The engine is chosen by where the story came from: `twine_live` goes to `engine-live`, `twine_review` to `engine-test`.
- **A fresh worker for every click, on both engines** (decided 2026-12-06): every click gets a clean worker that is ended afterwards, so a story can only damage its own click - never another player's, not even its own next one. No worker is shared. The two engines stay apart so unreviewed stories never run on the machines that serve players, and `engine-test` is capped at one instance: when busy it answers 429 instead of queueing testers, and nobody can grow the bill through it.

Both engines are one image, built from the `twinejs-integrated` submodule's `engine/` and tagged with its commit; only their instance limits differ. Deploy with `rav run gcp_engine_deploy` (both engines, with the network flags and the checks) and set up the network once with `rav run gcp_engine_network`; see [SETUP.md](../SETUP.md), "Story engines". The engines are deployed but the backend doesn't call them yet: today's adventure step API is admin-only until the control layer replaces it.

## The Story Engine

A story is written in Twine with the SugarCube 2.37.3 story format, and it runs on the server with that same SugarCube. Players never get the story's other scenes, its variables or the engine: for each click they receive only the finished scene. The engine lives in the `twinejs-integrated` submodule's `engine/` folder. Its design, from the shims it needs to how it cleans the output, is in `twinejs-integrated/APP_INTEGRATION_HEADLESS.md`, "The engine (Node.js + jsdom)".

- **Real SugarCube in Node with jsdom.** A headless browser used about four times the memory (336 MB against 88 MB with one story open). A rewrite of the commands in Python would differ from what authors test in the editor. The engine builds each story page with the editor's own publish code, so players get the page the author tested.
- **One click per call.** `POST /start` begins a story, `POST /step` applies the player's click, and `POST /move` sends the story to a scene the server picks (`Retreat`, `LastResort`, or a skill check's success or failure scene). Each call restores SugarCube from the saved state, sets fresh character data (`$char`, `$lead`), applies the player's picks and click by their labels, and returns the cleaned scene, the new state, the ending if one was reached, and each character's Legend changes. The saved state is a few hundred bytes.
- **Nothing kept between calls** except built story pages, cached per snapshot id. The story, its saved state and the characters come with every call, so any engine instance can serve any click.
- **Limits per click:** 2 seconds and a memory cap, with Node's permission model on top (no child processes, no files beyond the engine's own).

### The control layer around each click

The engine only calculates. `serverless-wudlands` decides everything else (ARCHITECTURE.md, "`serverless-wudlands` is the control layer"):

1. **Check the click:** is it this player's session, does the step counter (`seq`) match, is the choice offered?
2. **Pick the engine** from where the story came from, never from anything the browser sends.
3. **Send and read the answer:** the story's snapshot, the saved state, fresh character data and the click go in; the new scene and the story's requests come back.
4. **Distrust the engine:** the next scene must be one the clicked choice can lead to (the step graph from `backend/twine_graph.py`), Legend changes must stay within the rules and the story's points, and the HTML is cleaned again.
5. **Apply what only Python may do:** skill checks are rolled on the server, and injuries and other consequences go through `condition`. Story code changes nothing but Legend.

**Special scenes.** `LastResort` is reached only when the engine fails (an error or the time limit). The run is then given back. `Retreat` opens only through the platform's Run away button: no scene may link to it. Planned: an adventure becomes a stack of frames (main story, side stories, fights). The control layer pushes and pops them at a click, and only one story ever runs per page (ARCHITECTURE.md, "The story stack").

**Status:** the engines are deployed and tested (`cd twinejs-integrated/engine && npm test`), but the backend doesn't call them yet. Today's step API (`backend/adventures.py`) still trusts the browser, so starting an adventure is admin-only until the control layer replaces it (ARCHITECTURE.md, "Today's adventure API, and the gate").

## Parallel Sessions

Any number of players can run the same story, or different stories, at the same time. Nothing about a session is held in memory between requests. All of it lives in the database, and the engines remember nothing.

- **One document per running adventure:** `adventure_sessions` holds the party, the pinned story version, the current scene, the saved state and a step counter `seq`. Its status goes `starting → active → ending → done`, and then the document is deleted. Each finished run leaves a write-once record in `adventure_log`.
- **Every step is a conditional update on `seq`.** Two requests for the same step can't both apply it; a stale or repeated one gets the current state (409). On Firestore this goes through `backend.db.find_one_and_update_checked`, never a raw `find_one_and_update` (see CLAUDE.md, the Firestore note).
- **Recovery:** if a request dies halfway, `recover_adventures` finishes or undoes it the next time the player lists or starts adventures.
- **Characters:** a character is in at most one adventure at a time, linked through `availability.adventure` on its character document. Adventures, foraging and crafting exclude each other.
- **Scaling:** `serverless-wudlands` and `engine-live` add instances as players come; each engine instance takes at most 4 requests at a time. `engine-test` stays at one instance and answers 429 when busy, so testers get "try again in a moment" instead of waiting.

**Runs per story** (`story_plays`): the story's `$meta_access` decides how a player starts.

| `$meta_access` | Runs to start with |
|---|---|
| `free` | no counter |
| `trial` | 1 |
| `paid` | 0 |

A purchase adds 3 runs.

- **Starting** takes a run; at 0 runs the start is refused (HTTP 402).
- **A finished ending,** success or failure (running away included), keeps the run spent: the seat is paid for, not the outcome.
- **`LastResort` or a failed start** gives the run back.
- **No double counting:** taking and returning a run are conditional writes keyed on the session id, so a retry never charges or refunds twice.

## Story Validation

A story is checked when it is submitted, when a reviewer uses Save review, and once more on Approve, so a submission older than a rule can't go live. The check is `_check_twine_syntax` in `backend/submission.py` with `backend/story_rules.py`; the rules for authors are in [STORY-RULES.md](STORY-RULES.md). It reads the story without running it. Only `BLOCK` findings refuse the submit. Other findings are stored as warnings, and `CODE` or `UNSUPPORTED` ones hold the story so it can't be approved yet.

**Required scenes.** Scene names are case-sensitive, so they must be written exactly like this:

| Scene | What it is |
|---|---|
| `StoryInit` | SugarCube's startup scene. Sets the story's metadata (below) and never sets `$isEnding` or character data. |
| the start scene | Any name: the scene marked as the start in the editor (`startPassage`). The template calls it `Start`. |
| `Retreat` | The first scene of the Retreat story, opened only by the platform's Run away button. No scene may lead to it, its own story's scenes included. |
| `LastResort` | The fault scene the server sends a story to when the engine fails. It links nowhere, nothing links to it, and it sets `<<set $isEnding to "lastresort">>`. |

`TestCharacters` is optional: the test party for the editor. No scene may link to it, and on submit it is stored apart from the scenes.

**Two independent stories in one file.** The main story is every scene reachable from the start scene; the Retreat story is every scene reachable from `Retreat`. No scene may belong to both.

- Each story must reach at least one ending: a dead end that sets `$isEnding`.
- The main story needs at least one `success`. The Retreat story ends only in `failure`, because running away is a failure.
- Every success or failure value a scene sets must be listed in `$meta_endings` (STORY-RULES.md, "Endings").

**Required in StoryInit** (each as `<<set $name to …>>`):

| Variable | Rule |
|---|---|
| `$meta_title` | Letters, digits, spaces and `- ? ! & '`, at most 80 characters; the template's "My Wudlands Story" is refused |
| `$meta_description`, `$meta_author` | Quoted text, not empty |
| `$meta_maxCharNum` | 1 to 4 |
| `$meta_adventureTier` | 1 to 6 |
| `$meta_durationWeeks` | 1 to 4 |
| `$meta_access` | `"free"`, `"trial"` or `"paid"` |
| `$meta_allowRunAway` | `true` (a scene may set it to `false` later) |
| `$meta_endings` | A list of every success and failure ending, as `kind`, `kind:name` or `kind:group:name` |
| `$meta_genres` | 1 to 5 genres from the platform's list, each once |

**Also checked** (STORY-RULES.md has the full list):

- **Story format:** exactly SugarCube 2.37.3.
- **Allowed commands:** only listed macros and expressions; no JavaScript, no `<script>` or `<style>`, no web addresses.
- **Images:** only images uploaded to the story.
- **Choices:** every link and button text is plain words and unique in its scene.
- **Character data:** read only in the allowed ways.
- **Legend:** at most 2 Legend pairs.
- **Stylesheet:** the Story Stylesheet doesn't touch the platform's parts of the page.

## Story Lifecycle: Editor, Submit, Review, Live

A story moves through four places: the author's editor, a frozen submission, the reviewers, and the live stories that adventures play. Its text lives in Firestore and its images in the cloud storage bucket. Each stage has its own collection and its own image folder. The routes are in `backend/routes/reviews.py` and `backend/routes/stories.py`, and the bucket code in `backend/twine_images.py`.

| Stage | Text in | Images in | Removed when |
|---|---|---|---|
| Writing | `twine_stories` (and the browser) | `twine-images/{wallet}/create/{storyId}/` | the author deletes the story (both) |
| Submitted | `twine_review` (status `submitted`) | `twine-images/{wallet}/review/{storyId}/` | approve, reject or delete |
| Live | `twine_live` (`_id` = story id), plus `story_snapshots` | `twine-images/served/{storyId}/` | never |
| Rejected | `twine_rejected` (a record with the reason) | none | never |

### 1. Writing in the editor

- **Text:** the integrated Twine editor keeps the story in the author's browser. When the author is logged in with a wallet, each change is saved to `twine_stories` about a second later. Each time the editor opens, any story in the browser that the database doesn't have is uploaded (`mergeFromCloud`).
- **Images:** the Image Manager uploads them through the backend into `create/{storyId}/`, with a thumbnail under `thumbs/`. Uploading needs a login. The story itself doesn't need to be in the database yet.
- **Delete:** `delete_twine_story` removes the `twine_stories` entry and then the story's `create/` folder. The folder delete is best effort, after the database delete.
- **Duplicate:** the copy gets a new story id, and `POST /me/twine-stories/{id}/images/copy-from/{sourceId}` copies the original's `create/` folder into the copy's new folder (`twine_images.copy_story`).

### 2. Submit

1. The story check runs (`backend/story_rules.py`, rules in [STORY-RULES.md](STORY-RULES.md)). A `BLOCK` finding refuses the submit. Every other finding is stored with the submission as a warning. `CODE` and `UNSUPPORTED` warnings also hold the story, so it can't be approved yet.
2. Every `[img[…]]` must exist in `create/`.
3. `create/` is **copied** to `review/{storyId}/`, replacing what was there.
4. The submission is frozen in `twine_review` with status `submitted`. The test party is stored as its own field, not as a scene. The write (`_store_review_entry`) runs in a transaction that also looks in `twine_live`, so a story that is already live never gets a waiting entry again.

The editor copy in `twine_stories` and its `create/` folder stay; the author keeps working on them.

### 3. Days of grace (7 days after the last submit)

- **Resubmit:** the author may submit again. Each submit replaces the frozen copy, copies `create/` to `review/` again, and restarts the 7 days.
- **Delete:** the Delete button on the review page (`delete_twine_review`), for the author or an admin, removes the `twine_review` entry and its `review/` folder. The delete only goes through if the entry is unchanged since it was read, so a resubmit that lands in between survives.
- **Reviewers:** can't act yet.

### 4. Before the reviewers (after the 7 days)

- **Author:** can no longer submit or delete the story; only admins may delete it.
- **Reviewers:** open a local review copy in the editor that shows the images from `review/`. With **Save review** they may fix the frozen copy; every save is recorded in `reviewEdits`.
- **Held stories:** a story with JavaScript, or with something the engine can't play yet, waits: Approve refuses it.

### 5a. Approve

1. The story check runs again on the stored submission, so a submission older than a rule can't go live.
2. `review/` is **copied** to `served/{storyId}/`. This folder has no wallet in its path, because served images are public.
3. In **one transaction**:
   - the whole story goes into `twine_live`, with who approved it and when, `privateMeta`, `reviewEdits`, the test party and the Legend points;
   - its entry in `twine_review` is **deleted**.
4. Then `review/` is deleted.
5. From now on, `twine_live` locks the story id: its author can never submit it again. A new version goes out as a Duplicate with a new story id.

### 5b. Reject

- The `twine_review` entry is deleted, a record with the reason goes into `twine_rejected` (the reason is shown publicly), and `review/` is deleted.
- The author may fix the story and submit it again.

### 6. Playing

- Adventures play only stories in `twine_live` (`adventures._live_story`).
- At an adventure's start, the live story is copied into `story_snapshots`: text plus the step graph (`backend/twine_graph.py`), one fixed copy per version. A running adventure keeps its snapshot.
- Images load from `served/`.

### Image cleanup

The bucket doesn't record when a file was last read, so unused folders are found by story id instead. `scripts/cleanup_story_images.py` deletes a folder of any stage only when **both** of these hold:

- its story id is in none of `twine_stories`, `twine_review` and `twine_live`;
- its newest file is older than 30 days.

The 30 days cover images uploaded before a story's first sync, and a story that another browser of the same wallet uploads again. The script is a dry run by default:

```bash
source .venv/bin/activate
python scripts/cleanup_story_images.py            # lists what would go
python scripts/cleanup_story_images.py --apply    # deletes it
python scripts/cleanup_story_images.py --days 60  # a longer grace time
```

With `--apply` it refuses to run when the database lists no story at all, since that points to the wrong database. It reads the stories again right before deleting, so a story saved in the meantime keeps its folder.

## Adventure Dependencies & Unlocks

Each addon may declare a list of prerequisite addon ids in its `requires` field and a list of addon ids it unlocks in its `unlocks` field. The engine resolves these at the player level: before a player can enter an addon, the backend checks whether all entries in that addon's `requires` list appear in the player's completed adventure record. If they do not, the adventure is displayed as locked with the missing prerequisites listed. When a player completes an adventure, the engine marks it in their record and evaluates the `unlocks` list, making newly accessible adventures available immediately.

## Blockchain & Revenue Share

The platform operates on a blockchain environment, currently targeting Polkadot. No separate Ethereum address is collected: a payment on an Ethereum-compatible network would go to the Ethereum address the contributor's wallet makes from the same recovery phrase (Nova Wallet, Talisman and SubWallet show it), confirmed with the contributor first - the server can't work it out from the Polkadot address, and Polkadot Hub's mapped contract address is a different one that only works there. When a player pays the entry fee for an adventure, the revenue split is applied at transaction time: 80% is routed to the wallet address declared in the addon's `polkadot_address` field, and 20% is retained by the platform.

## Image Rendering & Style Presets

Each scene may reference a single image by filename. At runtime, the frontend loads the next scene as an HTML site and applies CSS filters to the image based on the scene's declared style preset. The scene text is displayed. Buttons will be rendered for each choice, and the player can click checkboxes and radio buttons for extra interactivity. There will be an escape button in the corner of the screen, backpack, character sheet and numbers of story dependent stats like health, sanity, and gold. The exact layout and design of the UI is still being iterated on, but the core functionality will be in place for Beta 1.0.

## Tools

The Wudlands ecosystem is built with open and creative tools. Here's what powers the platform:

### Story Creation
**[Twine](https://twinery.org/)** — the free, open-source tool for crafting interactive, nonlinear stories. Write your branching adventures visually, see the full map of your narrative, and playtest before submitting. Available on [Linux, macOS, and Windows via Snap](https://snapcraft.io/twinejs).

### Crafting System Design
**[draw.io](https://www.drawio.com/)** — visual recipe and crafting system design. Export as XML for data interchange, or render as JPG with padding for landing page previews. A straightforward way to map out material flows and profession chains.

### Content Generation
**[ChatGPT](https://platform.openai.com/chat)** — text generation via OpenAI's platform. Use GPT-4.1 or higher on a prepaid, per-request basis (no subscription required).

**[DALL-E 3 / Image Generation](https://platform.openai.com/playground/images)** — AI-generated images with transparency support. Request beautiful, detailed fantasy artwork without commissioning external artists. Use model `gpt-image-2-5-sunburst` with transparency enabled for seamless integration.

### Version Control & Deployment
**[GitHub](https://github.com/)** — app version tracking and collaborative development. Every release is tagged and pushed.

**[Google Cloud Run](https://cloud.google.com/run)** — serverless deployment. Scales horizontally to handle concurrent player sessions without the overhead of traditional infrastructure.

### Wallet Integration
**[Polkadot SDK](https://polkadot.js.org/)** — blockchain wallet connection. Players authenticate and transact directly from their wallets. The platform ships with Polkadot support; an Ethereum address, if ever needed, is the one the same recovery phrase makes (see Blockchain & Revenue Share).
