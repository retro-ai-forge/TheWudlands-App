# Architecture: services, the control layer and the story stack

Updated 2026-12-12. How TheWudlands is split into Cloud Run services, what each one may do, how a story gets from the editor to players, and how `serverless-wudlands` controls every adventure: the story stack (main story, side stories, fights), checks, Legend, endings.

How Twine and SugarCube behave inside (what SugarCube runs as code, the story check, the editor's sealed frame, the jsdom engine) is in `twinejs-integrated/APP_INTEGRATION_HEADLESS.md`. What a story may contain is in `docs/STORY-RULES.md` ("the story rules").

## Goals

**The platform:**

- **Writers and players together:** writers' stories change the characters players make, craft with and send out; 80% of what players pay for a story goes to its writer.
- **Firestore is the record and stays the place for fast queries.** Revenue and player progress will be copied to the Polkadot ledger from time to time (not built yet).
- **From web2 to web3:** a player starts with a free login and moves to a wallet for trading, submitting and payments (`docs/DEVELOPERS.md`, "Login").
- **Writers learn by doing,** in quests inside the real editor (`docs/QUESTS.md`).

**Adventures:**

- Players can't see a story's logic, its other scenes or its variables.
- Players can't cheat through the browser: they only send which choice they clicked, and see nothing behind it.
- Dice, checks, fights, Legend and rewards are decided on the server.
- The browser is a thin renderer: it shows the scene and sends back a pick.
- Authors test with the same engine players play with.

## The three services

| Service | Runs | Status |
|---|---|---|
| `serverless-wudlands` | The whole game: website, Twine editor files, wallet login and the FastAPI backend. The control layer. | Exists |
| `engine-live` | SugarCube for one click at a time, for **live** stories (`twine_live`) played by players | Deployed 2026-11-22; not called by the backend yet |
| `engine-test` | SugarCube for one click at a time, for **submitted** stories (`twine_review`) played by their author and by reviewers | Deployed 2026-11-22; not called by the backend yet |

Both engines are the same image, tagged with the `twinejs-integrated` commit it was built from, and both keep one worker per run (decided 2026-12-17, a fresh worker per click before; see "Engines"). Only their instance limits differ (see "Settings"). They answer `/health` and pass the deploy checks, and since 2026-12-19 test runs call `engine-test`; nothing calls `engine-live` yet (step 5 of "Order of work").

## Rights

| | `serverless-wudlands` | `engine-live` | `engine-test` |
|---|---|---|---|
| Service account | `cloud-run-firestore-sa` | `engine-sa` (no permissions) | `engine-sa` (no permissions) |
| Database (Firestore) | Read and write | **No** | **No** |
| Image bucket | Read and write | **No** | **No** |
| Secrets in the environment | Yes | **None** | **None** |
| Outbound internet | Yes | **No**, not even name lookups (checked after every deploy) | **No**, not even name lookups (checked after every deploy) |
| Who may call it | Everyone (website and API) | Only `serverless-wudlands` (`roles/run.invoker`), plus project owners | Only `serverless-wudlands` (`roles/run.invoker`), plus project owners |
| Runs story code | **Never** | Reviewed stories | Unreviewed stories |
| Remembers anything between clicks | Everything (it holds the database) | Nothing but cached story pages | Nothing but cached story pages |

Project owners can call the engines because their role includes every permission; the deploy script uses that for its `/health` check. Keep the list of project owners short. Without a token the engines answer 403.

The engines need no database: `serverless-wudlands` loads the story and the saved state, sends them with the click, and saves what comes back. In the 2026-11-19 tests one `<<set>>` line escaped jsdom and ran its own commands (details in the engine document). An engine with credentials would hand them to such a story. Story code must never run inside `serverless-wudlands`: every process there can fetch the service account's token from the metadata server.

## Who plays what, where

| Who | Plays | Where the story's code runs | Effects on characters |
|---|---|---|---|
| Player | Live stories | `engine-live` | Yes: Legend, injuries, loot, completed stories, plays used |
| Author | Their own submitted story (test run) | `engine-test` | **None** |
| Reviewer | Submitted stories (test run) | `engine-test` | **None** |
| Author or reviewer in the editor (Test, Run here, Play, Proof) | The story open in their editor | A sealed frame in their own browser | None (no server involved) |

The browser never chooses an engine and never talks to one. It talks only to `serverless-wudlands`.

## From the editor to a running adventure

1. **Writing:** the editor (static files at `/twine/` in `serverless-wudlands`) keeps stories in the browser and syncs them to `twine_stories`. Images go to the bucket's `create` stage. Editing needs no login; cloud save, image upload, submit and review copies do.
2. **Submitting:** `POST /api/auth/me/twine-stories/{id}/submit` pastes widgets, `<<include>>`, `PassageHeader` and `PassageFooter` in where they are used (`backend/story_paste.py`, since 2026-12-06), then runs the story check on the pasted story (`_check_twine_syntax` in `backend/submission.py`, with the `backend/story_rules/` package): the story rules for every scene, the story's name, tags and fields, the links and endings, `Retreat` and `LastResort`. It stores the `TestCharacters` party apart from the scenes as `testCharacters`, with the scene as written beside it (`testCharactersScene`: text, tags, place and size, for review copies, 2026-12-19), freezes a copy in `twine_review` and copies the images to the `review` stage. For 7 days after the last submit the author may submit again (each submit restarts the 7 days; when a reviewer changed the submitted version, the submit asks first, see 3); then the story is locked and waits for review, with no time limit. The 7-day lock only stops submitting: the working copy in `twine_stories` can always be edited.
3. **Reviewing:** Approve and Reject only after the 7 days (409 before); editing the submission also during them (2026-12-21), so a reviewer can help an author who asks. A reviewer opens the submission from the review page as a review copy in their editor. The server sends today's story check with it (`checkProblems`); while it finds problems the editor won't run the copy. The reviewer may fix it and **Save review** (`PUT /twine-reviews/{owner}/{storyId}`, `save_twine_review`): reviewers only, the full story check, images only from the submission's review stage, where reviewers may add, replace and delete them (2026-12-21, "Images"), the submission stays the author's (id, name, IFID, owner wallet; `lastUpdate` untouched), each save recorded in `reviewEdits` with the scenes it changed. The author's story in the editor knows nothing of an edit, so **nobody's work is replaced unasked** (2026-12-21): the author's editor says what reviewers changed and offers to load it, a submit over a change the author hasn't loaded asks first and stores nothing, and a Save review over another reviewer's scenes asks too. After the author's next submit the record starts anew. Planned: the reviewer also sets each scene's environment, from an LLM's suggestion (see "When a side story starts"). Then **Approve** or **Reject** (with a public reason).
4. **Live:** Approve runs today's story check again (409 with the first problem), refuses a story that shows a picture its review stage doesn't have, copies the images the story shows to the `served` stage, stores the live copy in `twine_live` (`_id` = story id, so one live story per id; `passages` is the story pasted as the check read it, so what was checked is exactly what runs, and `sourcePassages` the writer's own version with its widgets, kept only when the two differ) and deletes the review entry with its images. A live story is locked for its author for good: changes go out as a new story with a new id (the editor's Duplicate); only the platform fixes a live story. **Load live version** (2026-12-21) brings it into its author's editor with the reviewers' fixes, as its scenes were written (`sourcePassages`), pictures included; it overwrites the author's own copy, after asking. While the story waits, the same button loads the reviewed version.
5. **Starting a run:** the run loads the story from `twine_live` and pins that version in `story_snapshots` (`author:storyId:hash`), so a platform fix never changes a running adventure.

## Images

- **Stages** (`backend/twine_images.py`): `twine-images/{wallet}/create/{storyId}/` is the author's working copy, `twine-images/{wallet}/review/{storyId}/` the copy frozen on submit, and `twine-images/served/{storyId}/` the live copy (no wallet; Approve copies it there).
- **Access:** files are public by exact URL, the bucket can't be listed. Uploads go only through the backend (jpeg, png or webp; the editor converts to WebP).
- **During review** (2026-12-21): a review copy's Image Manager works on the submission's pictures, `/api/auth/twine-reviews/{owner}/{storyId}/images`, reviewers only and while Save review works: always under the author's wallet and story id, never the reviewer's. A change counts at once, without Save review, and is recorded in `reviewEdits`. A picture a scene of the submission shows can't be deleted.
- **The author's own copy** (decided 2026-12-21): a reviewer changes only the submission, text and pictures, never `create`. The author decides: **load** the reviewed version, which overwrites their text and the pictures that differ and deletes those a reviewer deleted, or submit their own again (in the 7 days), which overwrites the reviewers' work. Overwritten is overwritten: neither side keeps a copy (the bucket itself keeps deleted files for 7 days, soft delete).
- **Replacing one:** the bucket serves public files with an hour of browser cache, so the editor gives a changed picture a new address for that hour (`?v=`). A test run may show the old one until the hour is over.
- **In stories:** images are referenced by file name (`[img[oasis.webp]]`). The story check refuses names that weren't uploaded; the engine's output points them at the bucket.
- **Later, if needed:** signed URLs (against sharing spoiler links) or a CDN or R2 in front of `served` (egress costs). Either is a backend-only change.

## `serverless-wudlands` is the control layer

The engines only calculate. `serverless-wudlands` decides everything else, and only it can push a side story or a fight onto an adventure.

### Every click

1. **Check the click:** load the session; is it this player's turn, does the step counter (`seq`) match, is the choice offered? A stale or repeated request gets the current state (409).
2. **Pick the engine** from where the top frame's story came from, never from anything the browser sends: a story from `twine_live` runs on `engine-live`, one from `twine_review` on `engine-test`.
   ```python
   def engine_url(frame) -> str:
       return ENGINE_TEST_URL if frame["mode"] == "test" else ENGINE_LIVE_URL
   ```
3. **Decide whether to push** (see "The story stack"): the clicked element may ask for a fight, and the control layer may start a side story here.
4. **Send** the snapshot ID (the full story only when the engine doesn't have it cached), the frame's saved SugarCube state, fresh `$char`/`$lead` and the choice with its picks (see "What the player receives").
5. **Read the answer:** the new scene and state, plus what the story asked for: Legend changes, an ending, a skill check, a consequence (a predefined tag, such as an injury), a fight.
6. **Decide:**
   - **Story continues:** save the state (conditional update on `seq`), send the scene to the browser.
   - **Skill check:** roll in Python (see "Skill checks"), then let the engine enter the success or the failure scene.
   - **Consequence:** a scene can ask for one with a predefined tag, such as an injury; Python applies it (an injury through `condition.apply_loss`). If the lead can't act any more, the player picks a new lead first; if no member can, the adventure ends (see "When characters die").
   - **Fight or side story:** push it (see below).
   - **Ending:** pop the frame, or end the run if it was the bottom one.
7. **Distrust the engine:** the next scene must be one the clicked choice can lead to (the step graph, built from the story check's own reading of each scene: links, both button forms and `<<goto>>` between a button's tags, per label; decided 2026-11-21), Legend changes must stay within the rules and the story's points, the HTML is cleaned and sizes are limited. Whatever this removes or refuses is logged (decided 2026-12-18): on a healthy engine it finds nothing, so a warning means an engine bug or a story that got out of its page (docs/DEVELOPERS.md "Test runs").

The server steps in only where the story asks it to, with commands the author writes (such as a future `<<fight "goblins">>`) and result variables the author knows, or between scenes for side stories, which no story code can start or stop.

### Skill checks (decided 2026-11-21, worked out 2026-12-21)

Skill checks such as jumping or climbing are rolled by the control layer, not by story code. Built so far: the list of skills with all numbers (`backend/data/skill-checks.json`, shown in Creator Tools' "Skills and gear", `SkillsAndGear.tsx`, with the Handbook's "Skill checks" saying how to write one) and the rolling (`backend/skill_checks.py`: the odds, the harm, the deed's Legend; it writes nothing), both tested by `tests/test_skill_checks.py`. Next: the command in stories (story check, engine, editor), then test runs.

- **The writer names** the skill, the level, the button's text and two scenes, the first the success, the second the failure:

  ```
  <<check climb_up hard "Climb the cliff" [[Cliff top]] [[Cliff bottom]]>>
  ```

  Everything else is the server's: the roll, the harm, the Legend of the deed. The two scenes tell what happened, and may change Legend like any scene. A form in the scene window that writes the line may come later.
- **The story check enforces:** exactly two scenes that exist, two different ones, neither the scene of the check; a skill and a level from the list. A scene may hold several checks beside its other choices; none inside `<<for>>`.
- **52 skills in 8 groups** (Moving, Body, Cunning, Wild, Knowledge, Words, Heart, Magic), each with two attributes, the item families that help, its harm and its Legend: 15 use two Body attributes, 18 two Soul attributes, 19 one of each. More may come later; an id is never renamed or removed once a live story uses it. Shooting comes with the fights.
  - **Magic and the soul** (decided 2026-12-22): `arcana` is the magic a story puts in the hero's hands (a scroll, a wand, a rune circle), not spells of the hero's own, which come later with their own rules ("Later: magic spells"). `ward` withstands a spell, a curse or an illusion, `mind_control` keeps the hero's own mind, `soul_drain` holds on to the soul: its heavy harm may leave a hero soulless. Magic needs a soul (`needsSoul`): a soulless hero always fails `arcana` and `pray` (0%, the one exception to the 5% floor), as "Alive but soulless" decided; defending against magic is no magic. Poison is a skill of its own (the antidote helps there), apart from `drink`; `dodge` takes falling rocks and sprung traps, helped by any shield. `carry` hauls a load over a distance where `force` is one push, helped by the bags (backpack, saddlepack, cart). Mounts help `ride`, beasts, exotic mounts and dark companions `threaten`, every companion and its charm at least one skill (decided 2026-12-22).
  - **The dead and the soulless use what is left** (decided 2026-12-22): when a hero's whole Body or whole Soul is at 0, a check counts only the skill's attribute of the other group: a soulless hero resists with Endurance alone, a dead one on a soul adventure sneaks with Insight alone. A skill whose two attributes are both of the empty group is tried with 0 (the -10 floor). One attribute at 0 in a living group still counts as 0, or a hero would roll better with Agility 0 than with 1.
  - **Dangerous soul skills** (decided 2026-12-22): tampering with old magic (`arcana`) and a curse that gets through (`ward`) do heavy harm to the Soul, like a fall to the Body, and forbidden pages (`decipher`) light harm; an insane check of the kind may leave a hero soulless. Talking, trading and feelings cost nothing but the scene they lead to.
- **Four levels:** easy, fair, hard, insane. The story's tier comes from `$meta_adventureTier`; the writer never adds it to a check.
- **The player sees the level** as a badge beside the button's text ("Climb the cliff · HARD"), never the odds, the skill's name or the scenes (this replaces "the player sees only the label" of 2026-11-21).
- **The story's card shows which skills it tests** (decided 2026-12-21), read from its checks, so players can send the right hero with the right gear: nobody can pack for 52 skills.
- **`$picked` takes the check** for the whole party (decided 2026-11-21): the lead at the start, then whoever the player picked with `<<pick_member>>` or in Settings (see "Settings during a story").
- **Python rolls at the click,** with the hero's current values (`attrNow`, injuries included). The roll is drawn fresh and nothing about it is kept. The engine then enters one of the two scenes.
- **The odds** (first numbers, to be tuned in test runs; always between 5% and 95%):
  - The level: easy 80, fair 60, hard 30, insane 5. Each tier of the story above 1 takes 8 away (4 until 2026-12-22).
  - The average of the skill's two attributes: 2 for each point above or below 11 (the average hero: 90 points in all, 45 Body and 45 Soul), from -10 to +30.
  - The best helpful item the hero carries, only one: 25, plus 8 for each tier of the story above 1. Gear of the story's tier or better gives all of it, never more; each tier below halves it. So the right gear is worth the same in every tier, and old gear soon counts for nothing: in a tier 4 story a tier 4 grappling hook gives 49, a tier 2 one 12.
  - Professions don't count at first.

  | Hero | easy | fair | hard | insane |
  |---|---|---|---|---|
  | Average, right gear or better | 95 | 85 | 55 | 30 |
  | Strong (17 in both), right gear or better | 95 | 95 | 67 | 42 |
  | Average, no gear, tier 1 | 80 | 60 | 30 | 5 |
  | Average, no gear, tier 6 | 40 | 20 | 5 | 5 |

- **What a failure costs, skill by skill** (decided 2026-12-21, applied by Python through `condition.apply_loss`): each skill has its size of harm, or none, and the attributes it hits: a fall from a cliff heavy, a lost race light, giving in to fear a loss of Will. The points are rolled between the least and the most. Two scales: the writer's level says how bad this climb is (a house or a volcano's wall), the story's tier how dangerous its world is. In a tier 1 story (first numbers, for heroes with 80 to 104 points in all, 45 of them Body on average; one heals in 20 hours):

  | Harm | easy | fair | hard | insane |
  |---|---|---|---|---|
  | light | 0 | 0 | 0-1 | 1-3 |
  | medium | 0 | 0-1 | 1-3 | 3-7 |
  | heavy | 0-1 | 1-3 | 3-7 | 6-21 |

- **Each tier adds as much again** (decided 2026-12-21 with 0.6 times, doubled 2026-12-22), rounded up, so tier 6 hurts six times as much as tier 1. A failed climb without gear:

  | Tier | 1 | 2 | 3 | 4 | 5 | 6 |
  |---|---|---|---|---|---|---|
  | fair | 1-3 | 2-6 | 3-9 | 4-12 | 5-15 | 6-18 |
  | hard | 3-7 | 6-14 | 9-21 | 12-28 | 15-35 | 18-42 |
  | insane | 6-21 | 12-42 | 18-63 | 24-84 | 30-105 | 36-126 |

- **Gear softens the failure too** (decided 2026-12-21): the same item that raises the odds lowers the harm. Gear of the story's tier or better takes three quarters off (half until 2026-12-22), each tier below halves that help: 38% less, then about 19%.
- **A failure can kill** (decided 2026-12-21: dead heroes, to be revived later, are part of the game): no roll of its own, the hero dies when Body reaches 0, as everywhere. The rule the numbers must keep: with the right gear an unhurt average hero survives any single fall, in every tier; the unprepared often don't. How many insane falls in 100 kill:

  | Tier | 1 | 2 | 3 | 4 | 5 | 6 |
  |---|---|---|---|---|---|---|
  | Average hero (45 Body), no gear | 0 | 0 | 44 | 62 | 81 | 88 |
  | Average hero, right gear | 0 | 0 | 0 | 0 | 0 | 0 |
  | Weak hero (25 Body), right gear | 0 | 0 | 0 | 0 | 12 | 31 |
  | Average hero, half hurt already, right gear | 0 | 0 | 0 | 0 | 31 | 44 |

  A weak hero with tier 1 gear who tries an insane climb in a tier 3 story dies in three tries of four (about half before 2026-12-22), as it should be (decided 2026-12-21).

  **Higher tiers are for the prepared** (decided 2026-12-22, setting A): a beginner wandered through a tier 5 story with easy and fair checks, so the tier now takes 8 from the odds instead of 4, harm grows by as much again per tier instead of 0.6, and the right gear takes three quarters of it off instead of half. A hero with gear of the story's tier keeps the same odds in every tier and is safer than before. Simulated, 5 checks (climb up fair, jump easy, swim fair, dodge hard, poison fair), an average hero, how many in 100 die:

  | Tier | 1 | 2 | 3 | 4 | 5 | 6 |
  |---|---|---|---|---|---|---|
  | Before, tier 1 gear | 0 | 0 | 0 | 0 | 2 | 13 |
  | Now, tier 1 gear | 0 | 0 | 0 | 6 | 47 | 71 |
  | Now, gear of the story's tier | 0 | 0 | 0 | 0 | 0 | 0 |

  Harm to Body stops at 0 and never spills into Soul (`place_point` would). The platform tells the death itself, on a small screen of its own, and then the failure scene plays for the others; the rest is "When characters die". **Not live before a way back exists** ("Dead is never the end" under "When characters die"): until then a dead hero is lost.
- **Deeds with a Legend of their own** (decided 2026-12-21, the points first numbers): the server gives them to the hero who took the check: 1 Mercy for comfort and heal, 1 Wildkin for tame, 1 Courage for resist, 1 Fame for sing, each when it works; 1 Shame for steal and lie when they fail (caught); 2 Cruelty for torture, whatever comes of it. Only deeds that mean the same in every story: praying may be faith or heresy, a threat may save a village. They are the platform's own points, apart from the story's two pairs and its 10 points; a deed counts once per run, in a free story once per hero ever (see "Legend and story points").
- **Torture** also reads the hero's Legend: 1% more for every 5 points of Cruelty, 1% less for every 5 of Mercy (first numbers). A story that uses it must have the genre `gore`.
- **Trying again** (proposed 2026-12-21): a check can be tried once per run, or a story that leads back to it would let players click until it works. What a player sees who comes back to it is open.
- **A tier set too low** makes a story's checks easier and its falls softer, so what a story gives (finds, rewards) has to follow its tier too.
- **In the editor** a placeholder offers **Pass** / **Fail** buttons, so authors can test both branches.
- **A story's own random numbers** (`random`, `either` in a button) stay for pure chance, such as which way the current carries the boat or whether the guard is asleep.

### Picking a party member (decided 2026-11-21)

When a story lets the player choose which character acts, the control layer makes that choice, not story code:

- **The story names the scene to go to,** for example `<<pick_member [[CliffTop]]>>` (as in the tutorial, which marks it as coming soon; may still change). The server shows one button per party member who can act (see "When characters die"), labelled with the character's name; clicking one picks that member and enters the scene.
- **The server knows who was picked by character id.** Each of these buttons gets a neutral handle, like a hotspot, so two members with the same name are no problem, and the names never pass through SugarCube's link text, which it runs as code.
- **The control layer keeps the pick** (the character id) in the story's frame. Every click the engine fills `$picked` with that character's current data, like `$lead`, so it never holds old values or old Legend.
- **`$picked` stays until it is picked again,** with `<<pick_member>>` or in Settings, through any number of scenes, and every skill check is taken by that character. Before the first pick it is the lead, so it is never empty and the check needn't prove that a pick comes first on every path. When the picked member can't act any more, the pick is cleared, so `$picked` is the lead again.
- **Story code can't set it,** like `$char` and `$lead`: it reads `$picked` and changes its Legend with `+=`/`-=`, and only `<<pick_member>>` changes who it is.
- **Each story frame has its own pick.** A side story starts with `$picked` as the lead; when it is popped, the story below has its own pick back.
- **Authors don't build per-character choices themselves:** links and buttons inside `<<for>>` stay refused. A click would only say "Help", not whose row it came from, and the button would act on the last character of the loop.
- **In the editor** a placeholder shows one button per member of the test party.

### When characters die (decided 2026-11-21)

Only Python changes characters (an injury from a failed skill check, a consequence tag, a fight), so the control layer sees the moment a character dies, and steps in where needed. Death itself is the character's `dead` status, written when it happens, like anywhere else in the game.

- **The undead still act.** A dead character can be turned into a vampire or another kind of undead, in a story that allows it. These are life states of their own, never `dead`, the first entry of `vitalStatus` like `alive` and `dead`: `["vampire"]`, `["undead"]` (the kinds listed in a data file; `soulless` stays a condition after the life state). They last after the adventure, and everywhere else in the game they count as alive: foraging, crafting and starting adventures treat `alive`, `vampire` and `undead` alike (`is_alive` will read that list instead of only `alive`). Turning gives Body back: each Body attribute gets a share of its maximum, rounded up, 25% for an undead and 50% for a vampire (numbers in a data file; stored as a smaller `attrLost`); Soul stays as it is. Their values are then above 0, because only the dead have Body at 0, so skill checks, foraging and crafting use them like a living character's, and a vampire or undead whose Body reaches 0 is dead again (`condition` already turns a drained Body into `dead`). No special rules for the undead yet: healing, Soul and everything else work as for the living, so a turned character heals back towards its maximum over time (maybe special rules later). A member **can act** when it is alive or undead: it can lead, gets a `<<pick_member>>` button and keeps the adventure going. A member whose life state is `dead` has **fallen**.
- **Fallen members stay in the party until the adventure ends.** They keep their place in `$char`, so `$char[1]` still means the same character, and a story can tell who is dead or undead from `vitalStatus`, which `$char` already carries (planned: the story check lets stories read it, such as `<<if $char[1].vitalStatus.includes("vampire")>>`). They get no `<<pick_member>>` button and never lead.
- **When the lead falls, the player picks a new lead** before the next scene, from the members who can act, on the same one-button-per-member screen as `<<pick_member>>`, made by the platform, not the story. On the stack it is a small platform frame: pushed when the lead falls, popped with the new lead, then the remembered step goes on, so the next scene already gets the new `$lead`.
- **The session moves the `lead` flag** in `members` and `serverVars.lead`; `$char` keeps the marching order.
- **With one member left who can act,** it becomes the lead without asking. A lead who dies and is turned in the same step stays the lead.
- **Story code never sets `$lead`** (`<<set $lead to …>>` stays refused): a death can happen in any scene, so the story can't plan for it, and only the platform's pick keeps the lead a member who can act.
- **The dead come home** (decided 2026-12-21): nobody stays behind. When a hero who walks alone dies, the story ends and the hero is home, dead, with the gear they carried; a fallen member of a party comes home with the others.
- **Dead is never the end** (decided 2026-12-21): it is a status, as undead and vampire are, and a hero can always leave it. Nobody is lost for good, and nothing makes a player delete a dead hero. The ways back, all of them adventures, no potions at first (they may come later):
  - **Friends bring them back:** a story made for it lets in at least one living hero and the dead one, and its success revives them.
  - **A soul adventure:** a story only the dead may enter, alone, for the hero without friends (23 of 25 players have a single hero in the beta, and a free login has one soul slot). There the dead can act, but with Body at 0 they have only their Soul: a check on two Soul attributes works as ever, one that needs Body is close to hopeless. The soulless can't enter: they have nothing left to walk there with.
  - **Dead and soulless, two steps back:** friends enter a story with the dead hero and win the soul back (or a story's ending gives back both). With the soul the hero is only dead, and may walk the soul adventure alone, or be rescued.
  - **Alive but soulless:** the hero goes on adventures like anyone (decided 2026-12-21), with Soul at 0 in every check (a skill that also takes a Body attribute counts that one alone, see "Skill checks") and no magic, and may find their own soul again one day: any story may give it back to them, alone or with friends.
  - **Another player's hero helps:** later, with several wallets in one adventure (see "Open decisions").
- **The story's ending names what it gives back** (how is still to design): the soul, or life, or both; and life as alive, or as undead or vampire where the story allows it. The server sets it, never the story. A hero who fails there stays dead and may try again.
- **Still open for the way back:** how a revived hero is changed (nothing decided beyond the birth sign below); whether such a story needs at least the tier the hero died in, or an easy one would make death mean nothing; that one soul adventure is the platform's own and free, so nobody has to pay to get a hero back; and what a player's only hero does when dead and soulless, with no friend to win the soul back (rare: a living soulless hero can still look for it) - at least a soul adventure shouldn't take the last Soul point (proposed: its harm stops at 1).
- **A revival raises the birth sign** (decided 2026-12-04, not built): a hero brought back from death - revived, or turned undead, which counts as a way back too - or one who regains a lost soul (no longer `soulless`), gets their birth sign's next level, one more charge per adventure, at most three - as the stats page's birth sign note already promises ("rare events like death and revival, or regaining a lost soul, may grant a second or third charge"). Birth sign charges themselves aren't built yet. On the star map the death still counts: the story's star is red.
- **When every member has fallen, the adventure ends at once,** wherever it is (a party of vampires plays on): every frame is popped (side stories, fights) without being resumed, and the run ends as a `fallen` ending (the platform's own `$isEnding` value, `docs/STORY-RULES.md` "Endings"). The run stays spent, everything in camp storage is lost, and the characters already carry the dead status. It is logged as `fallen`, not `finished`, so it records no `finishedAt` in `story_history` and unlocks no follow-up stories. A death counts as standing, never as running away (decided 2026-12-04): on the stats page the hero's last runs (`recentRuns`, a bronze dot like every run the hero stood through) and Stalwart or Craven, and in the stood/ran totals. On the stats tab a `fallen` run counts as **Stood** for every member (they stood to the end, decided 2026-12-13), and its story as one of their Adventures, as a finished run does (`adventures._release_character`, `docs/GAME-SYSTEMS.md` "Deeds").
- **Stories for everything, their entry requirements on the card** (decided 2026-12-21): every way back is a story like any other, not a screen or a button of its own. A story's card in the Library lists what it asks for: who must come (one living and one dead hero, a dead one alone, a soulless one), who may not, the party's size, its tier and the skills it tests; and what it gives back, when it gives life or a soul. Players see the same list before a start, with what their party lacks. A dead or soulless hero's page points to the stories that take them (proposed).
- **The story decides who may enter.** Settings in `StoryInit` like the other `$meta_` values (names still to design): either what may enter (such as only `vampire`) or what may not (such as no `undead`), and what must be there (such as one `alive` and one `dead`, for a story about carrying a fallen friend home). The values are the life states and `soulless`. Without settings, every member who can act may enter and the fallen may not, as today (`start_adventure` refuses the dead). The lead is always a member who can act. The submit check accepts only known values and never both lists; the start checks the party against them.

### Settings during a story (decided 2026-11-21, the menu 2026-12-17, its look 2026-12-19, its buttons 2026-12-20)

On a phone the tale page shows only the scene. The small triangle in its lower-left corner (a tent at a `camp` scene) opens the settings menu, which holds:

- **Its look** (decided 2026-12-19): the whole height of the screen (2026-12-20), a silver vine in each corner (`public/images/play`), its words in silver, and its buttons night-blue plaques in silver frames with one word each, like the front page's gate plaque. Under the title the story's details, as the Library's card shows them: the author, the weeks, the group, the tier, the scenes, the access, the genres and the description.
- **Its parts fold** (decided 2026-12-21): Story (the details below), Jump to, Change stats (setting variables, with their list) and Characters (the party, the lead, the gear), all folded at first, each staying as the tester left it; the scene's name stays unfolded between Story and Jump to.
- **Its buttons on one band, like a compass's** (decided 2026-12-20): Break | Flee | Close | Pause along the bottom. Only the word in the plaque window in the middle acts; three quarters of each neighbouring button show at the sides, dim, and the rest is out of sight. A tap on a neighbour brings it into the window without pressing it, and so does a swipe, one word per swipe (Break, two away from Close, takes two); a mouse drag and the arrow keys do too, and a screen reader reaches every word. The menu opens with Close in the window, the harmless one.

- **The party:** each member opens their sheet, the character page's Stats, Body (equipment) and their bags, to check values and re-equip. Fallen members stay listed.
- **The lead,** any member who can act: a tick box before each name, under small heads (Lead, Name, a backpack over the Gear buttons). The session moves the `lead` flag as after a fallen lead.
- **Who takes the checks** (`$picked`), any member who can act. It is the lead at the start and follows the lead until someone is picked, here or with `<<pick_member>>`.
- **Both count from the next scene on.** They are control-layer actions, not story choices: the scene isn't run again, and the current scene's choices, a skill check included, still act with the characters it was shown with, so the player can't switch to the best climber after seeing the check.
- **Gear changes count from the next scene too** (decided 2026-12-17): a scene's choices are drawn when it is entered, so a button shown only with some item appears in the next scene, not in the one where the gear changed. Stories mostly check whether a character carries an item (`equipment`, `.includes("rope")`), not where it sits, so re-equipping rarely matters to a story; it matters to Python's checks and fights.
- **Close** closes the menu, back to the scene.
- **Pause** (leave the screen) goes back to the soul slots; the tale waits (see "What the player receives").
- **Flee** (run away, only where the story allows it) **and Break** (the thread, always) need a hold of a second to confirm (Pause doesn't: it ends nothing; the menu's line says 2 seconds, 2026-12-20), like "Hold to unmake": on a phone a stray tap must never end a run. A finger that starts to swipe while holding lets go of the hold. Start again isn't in the menu (decided 2026-12-19): Flee and Break end the run, and its end offers only End (2026-12-20), which deletes it, so Play on server in the Library starts a new one; only a test run whose story was resubmitted meanwhile offers Restart in the menu, beside that notice.
- Story memory isn't reloaded (see "Story memory"). Not during a fight (the fight rules decide).
- **Later: magic spells** the characters can speak, and more. A spell is a control-layer action like a skill check: Python decides what it does, only a character with a soul can speak one (`has_soul`: soulless characters can't), and a story learns about it only through result variables it knows.

### Camp during a story (decided 2026-11-21, one camp for the party 2026-12-17)

- **Authors mark rest places with a `camp` scene tag.** The control layer reads the tag from the pinned story, not from the engine: when the run enters a `camp` scene it opens the camp (`availability.resting`), when it leaves one it closes it. No extra button: at a `camp` scene the settings triangle turns into a tent, and the members' sheets in its menu also reach the party's camp, for the finds, repacking and eating; elsewhere they show only what the heroes carry (body, backpack, saddlepack, cart). The Home tab already shows the camp while `availability.resting` is on (`CharacterPreview.tsx`). The camp's transfer endpoints keep checking the flag.
- **On the ending screen** the camp is open too, until the player leaves (see "The field camp and leaving an adventure").
- **One camp for the whole party** (decided 2026-12-17): shared by every member like the vault, worked like home through the member whose sheet is open, the active character. Mounts, companions and bags go into it as today, a mount with the gear in its own slots and a bag with its load, and any member may take them from it: a mule and its saddlepack can change hands at a camp. As that member the player equips from the camp, takes things off into it, moves things between it and the member's bags (Pack all included), salvages, crafts with the stations set up there and eats from it; another member's sheet shows their body and bags beside the same camp. Things pass from one member to another through the camp. A station or tent set up in it serves every member.
- **The camp never counts as carried:** story checks read only what the members carry (`equipment`). The camp has no size limit, so if a rope lying in it counted, carrying would mean nothing.
- **Stored per adventure:** one camp document per session instead of today's one per hero (`character_camp`, keyed by the hero). The places that look up the hero's camp (about 20 in storage, equipment, crafting, food and `_build_player`) look up the camp of the hero's adventure instead, through `availability.adventure.sessionId`; every resting member sees the same camp, and it ends with the session, not with each member's release. The transfer rules and the equip code stay: they already work through one hero. No migration (no camps exist on 2026-12-17); it needs one index (ask first). Built with the tale page (step 5), since only an adventure opens the camp.
- **Parties of several wallets (later)** need an owner on every item of the shared camp; one wallet plays the whole party until then. **Test runs have no camp:** they have no effects, and the test party carries a fixed list.
- **Only the control layer opens the camp:** the browser's `PATCH /me/characters/{id}/resting` and the dev adventure toggle (`/in-adventure`) were removed on 2026-12-17.

### The story stack

An adventure is a stack of frames. The top frame is the active one; everything below waits, unchanged.

```
 ┌─────────────────────────┐
 │ fight: goblins          │  ← active: Python runs it, no engine
 ├─────────────────────────┤
 │ side story: the familiar│  parked at the click that started the fight
 ├─────────────────────────┤
 │ main story              │  parked at the click that started the side story
 └─────────────────────────┘
```

- **Frames:** a **story** frame (the bottom one: the story the player started), a **side story** frame (another live story, picked by the control layer, for example for the party's familiar or companion), or a **fight** frame (run by Python with the platform's fight screen; no engine, no story code). A story or side story frame holds its own pinned snapshot, its own SugarCube state and its engine mode.
- **Push, only at a click, before the click is applied:** the frame below is parked as it is (the scene the player is on), together with the click that was made. Nothing of the click has run yet.
- **Pop, with a result:** the top frame ends (a side story's ending, a fight's outcome) and is removed. Its result is written into the parked frame's state as result variables the author knows (such as `$fightWon`, or the side story's outcome), and then the remembered click is applied. The resumed story continues exactly like a normal step: restore its state, apply the click, show the next scene, which can read the result.
- **Why this rule:** a restored scene runs its commands again. Because a push never happens inside a scene's rendering, a resumed scene can't ask for the same fight or side story twice, and the existing "restore, click, count changes once" step works unchanged for every frame.
- **One session, one counter:** the whole stack lives in one `adventure_sessions` document with one `seq`, so a push or pop is a single conditional update and a racing request can't apply it twice. Planned shape: `stack: [{kind, mode, storyAuthor, storyId, snapshotId, state, parkedClick}]`, top last.
- **Never two stories in one page:** the engine always runs one frame's story. Side stories are never injected into the main story's page or its variables.
- **Recovery:** `recover_adventures` must understand stacks: a crash mid-push or mid-pop leaves the previous stack, and the retry runs the click again.

#### When a side story starts (decided 2026-11-21)

- **Every scene has an environment,** such as at sea or in a forest. Prepared side stories list the environments they fit.
- **Reviewers set the environments, not authors.** Authors only give the story its genre tags. During review, an LLM suggests an environment for each scene and the reviewer confirms or corrects it.
- **A small chance in every scene:** at each click in a scene of the main story, the control layer rolls once. Each side story that fits the scene's environment has its own small chance, such as 0.5%; a hit pushes that side story before the click is applied.
- **The platform sets each side story's chance,** stored with the live side story at approval. Authors never set it.
- **Example:** a ship voyage is the main story and its scenes are set at sea. The dolphin companion side story fits the sea at 0.5% per scene.
- **How often that is:** the chance adds up over the scenes. At 0.5% per scene, a 30-scene voyage meets the dolphin in about 14% of runs (1 − 0.995^30), a 60-scene one in about 26%.

Recommendations for the details:

- **A fixed list of environments** in a data file, like the other rules. A scene without one never starts a side story, so a reviewer can keep a tense scene free of them.
- **Stored apart from the story text:** a separate field next to the story, like `testCharacters`, not a scene and not tags written into the scenes. It maps each scene name to its environment, such as `sceneEnvironments: {"Harbour": "sea", "Smugglers' cave": "cave", "Captain's cabin": null}` (`null`: no side story starts there). It is kept with the review entry and the live copy, pinned in each run's snapshot, and filled in by the reviewer on the review page. The author's text stays untouched, environments never leak into the story's public genres, and the platform can retune them later without a new story version.
- **The LLM only suggests:** it reads the story text, and a story can contain text written to steer it. Its answer is limited to the fixed list and one environment per scene, and the reviewer confirms it.
- **The server rolls fresh,** when it handles the click, and nothing about the roll is stored in advance, so nobody can work it out ahead. The step counter already makes sure a saved click never runs again (a lost answer sent again or a double click gets the current state); a click that failed before its result was saved (a crash, an engine time-out) simply rolls again when it is sent again. The same goes for skill checks and fights. (A story's own `random()` and `either()` are different: the engine seeds them per run (2026-12-06), so a scene shown again draws the same numbers as when the player saw it, and a click sent again lands where it would have the first time; see "Random numbers in a story" in the engine document.)
- **Where it can happen:** only in the main story's own scenes, not in the `Retreat` graph, `StoryInit` or `LastResort`, and never inside a side story (see the depth rule below).

#### Leaving a side story early (decided 2026-11-21)

- **Retreat or an engine failure** (an error or the time limit) inside a side story pops just that side story: the character drops back into the parked story, and the remembered click is applied as after any other pop.
- **The result word** says why, so the story below can react if it wants to: "fled" after Retreat, "failed" after an engine failure.
- **Only the bottom story** ends the run this way: Retreat there is running away (counted at the click), an engine failure there sends it to `LastResort`.
- Retreat out of a fight belongs to the fight rules (see "Skill check and fight commands" under "Open decisions").

Rules still to decide (recommendations in brackets):

| Question | Recommendation |
|---|---|
| How deep may it go? | [At most 3: story → side story → fight. No side story inside a side story; a fight is always the top.] |
| Does a side story need a matching familiar or companion in the party, or can it introduce one (anyone at sea may meet the dolphin)? | [Open: depends on what side stories are for.] |
| How many side stories per run? | [At most one per run, and never the same side story twice in one run.] |
| Who pays | [Only the bottom story takes a run. A side story takes none and isn't recorded as finished in `story_history`.] |
| Legend from side stories | [Each side story has its own points per character, like any story, so a side story met again can't be farmed.] |
| What a side story returns | [One outcome word chosen by its ending, written into the parked frame as `$sideResult`.] |

### Scene timers (decided 2026-11-21)

A scene can make the party wait, such as a forage trip of 20 hours or a night at the inn:

- **The timer sits on the scene:** the frame on top gets a `waitUntil`, and the control layer refuses its choices until then (409, the server's rule, not just greyed-out buttons). The play screen shows the time left. It is a field of the frame, not a frame of its own; a frame is for another story (a side story, a fight).
- **Who sets the time:** Python rules where they exist (a forage trip's hours come from the foraging rules), otherwise a story command with a platform limit (syntax and limits still to design). SugarCube's own `<<timed>>` stays refused: it runs in the browser and counts seconds.
- **The real end can be later than shown,** like a forage trip whose character got lost: the hidden end stays on the server, as `activeForage.returnAt` does today.
- **Pushes still happen only at a click,** so a side story never breaks into a timer: it can start at the first click after the wait.
- The characters stay busy as in any adventure: no crafting or foraging elsewhere, healing paused.

### The field camp and leaving an adventure (decided 2026-11-21)

- **Finds go into the party's free space** (decided 2026-12-17, was the field camp): forage finds, later loot, go into the members' bags where there is room, so a found rope counts in the next scene (a find counts from the next scene on, like a gear change). The member the find is meant for comes first (a story's command may name one, such as `$picked`), then the marching order; members who can't act take nothing new. Stacks go in as far as they fit, member by member, in Pack all's order (cart, saddlepack, backpack). Only what fits nowhere, and what no bag may hold (bags, mounts, companions), goes into the party's camp.
- **Free space means slots and weight** (decided 2026-12-17: mounts, saddlepacks and carts count): every worn bag's slots (`items_catalog.bag_capacity`), the cart on a mount's hitch or pulled by hand (both hands), the saddlepack only on a worn mount. The cart is limited by its slots only; the saddlepack also by the mount's carry weight (`mount_carry_weight_capacity`, its gear plus the saddlepack's load); the backpack also by the hero's own carry weight. A find may leave a member Encumbered but never Immobile (`encumbrance_state`, decided 2026-12-17): first everything goes where it keeps the whole party Light (carts, then saddlepacks, then backpacks, so the animals and wheels carry before the heroes), then backpacks up to Encumbered (130% of the carry weight), member by member in the same order; only then the camp. The popup says when a hero is weighed down ("Peter shoulders the rope and walks heavier now." - Rope → Peter's backpack, Encumbered).
- **A lost mount or bag drops its load, never loses it:** when a mount, a worn saddlepack, backpack or cart is gone during a run (killed, or worn below broken in a fight or an accident), what it carried (the saddlepack and a hitched cart with their loads; bridle, saddle and barding) goes into the party's free space by the same rule, and the rest into the camp, with the popup saying so ("The mule is lost. Its packs wait at the camp."). Today's wear never hits mounts or bags (foraging wears gathering gear, tents and bedrolls), so this is new with adventures.
- **A popup says who got what,** in the game's voice with the plain place after it: "Peter shoulders the rope." (Rope → Peter's backpack); for what didn't fit: "No room left in the packs: the iron sword waits at the camp." Several finds at once are one popup. It is platform data sent next to the scene and drawn outside the sealed frame, like the platform's buttons.
- **Packing is done in the camp itself:** the camp already moves things between the camp and body, backpack, saddlepack and cart, so no extra screen is needed. What the characters carry comes home with them; what is still in the camp is left behind. Today `adventures._release_character` simply discards the camp.
- **Leaving is the player's click:** reaching an ending no longer releases the characters at once. The ending screen shows **Leave the adventure**, and the camp stays open there, also when the ending isn't a rest place (the camp is otherwise only open at `restAllowed` scenes). If the camp still holds anything, Leave first asks in a popup: take everything with you (it fills the members' free space in the same order as finds), or what stays behind may be stolen. Only then is the run finished. The same after Retreat and after `LastResort`.
- **Left behind, maybe still there:** the left-behind items are kept once per player and story (decided 2026-12-17), not with each member's story memory, or a party of three would find three copies. When a party of that player plays the story again, each stack and item has a chance to still be there, drawn fresh at that start (numbers in a data file; recommended: lower the longer it lay). They can't be reached from anywhere else, and never go home or to the vault on their own.
- **When the whole party falls,** the camp is lost (see "When characters die").

### Story memory (decided 2026-11-21)

- **Every run's data is kept** per character and story, so a replay can load values from the last time: a door already opened, a friend who remembers you, the camp left behind.
- **Authors mark what is kept with a `$keep_` prefix** (in the tutorial, marked as coming soon): only those variables are kept, everything else starts fresh. `StoryInit` gives the first-time value; on a replay the remembered value replaces it.
- **Saved on the fly:** when a step changes a `$keep_` value, it is written at once for every member of the party, after the step's conditional update on `seq` has succeeded. Values are set, never added, so writing one twice does no harm and needs no transaction. Nothing waits for the end, so an engine failure or a run never left keeps what happened.
- **Read once, from the lead,** when the run starts; a lead without a memory of the story starts with the `StoryInit` values. A later lead change (see "Settings during a story") doesn't reload it, so values never jump in the middle of a run.
- **Recommended limits:** only plain values (numbers, true/false, quoted words from the story), checked like `$meta_` values, a size limit per story, and never readable by another story. Keyed by the story's id: a changed story goes out under a new id and starts with a new, empty memory (decided; nothing is taken over from the old id).
- **Left-behind items are stored beside it,** once per player and story (see "The field camp and leaving an adventure"), by the platform: story code never reads or changes them, and items are never story variables.

### Foraging in adventures (planned)

Foraging moves from the former foraging page into adventures, without moving its rules:

- **The rules stay in Python:** pools per soul slot, digs, light, nights, accidents and gear wear stay in `backend/foraging.py`. A story calls them with a control-layer command (such as `<<forage>>`) at a timed scene, and the finds go into the party's free space, the camp taking only what doesn't fit (see "The field camp and leaving an adventure").
- **A travel adventure,** free (`$meta_access` `free`) and written by the platform, tells the trip: setting out, the nights, the way home.
- **The foraging page is gone** (decided 2026-12-13, removed 2026-12-17): its frontend (`ForagingSection.tsx` on the stories tab, the foraging parts of the soul slots and the stats tab, the lost-in-the-dark notice) and its routes (`GET`, `/start`, `/finish`, `/forget` of `…/foraging`), so nobody can call them. The rules in `backend/foraging.py` stay for the forage command a story will call: the pools' yield, light, nights, accidents, extras, gear wear and the gear's bonus; `start_forage`/`finish_forage` stay as the tested trip. A one-time script collected the trips still waiting on beta.
- **Other stories may offer foraging** in scenes whose environment fits (the environments reviewers set), and the control layer may offer it as a random event, like a side story.
- **The same pool:** foraging in any story draws from the character's soul-slot pool, so adventures don't open a second endless source of raw materials for crafting and the market.
- **The pools** (settled 2026-12-17; first planned as `$keep_` values on 2026-12-13): pools belong to the soul, and a soul can have many. It starts with one pool per base material (raw-material family) of each of its professions, rolled once when the first soul is made in the slot (`foraging.ensure_slot_pool`, as built: `soul_slots.forage_pools.<slot>.families.<family>`), never again: a later hero in that slot draws from what is left. More pools may come later. Only the platform writes a pool; a story's forage command reads it and draws from it, story code never sets or refills it. In a party each member draws from their own pool. Every story's foraging draws from the same pool. So the pool stays platform data on the soul slot (`soul_slots.forage_pools`) and is not story memory: `$keep_` values are kept per hero and story and are written by story code, which a pool must never be.
- **Foraging can lead deeper:** a forage scene is a scene like any other, so a companion side story or a deeper dungeon can be pushed on top of it at the click after the wait, and popped back.
- Accidents follow the rules in "When characters die".

### Legend and story points

- Story code changes only the characters' Legend, per character with `+=` and `-=`, in at most 2 pairs. The engine reports each character's changes by name; Python applies them by the Legend rules (`backend/legend.py`: pair scale, growth that slows at high values while a step back counts in full, echoes, limits, written by `change_legend`).
- **Story points:** the story check works out, per pair, the sum of the changes the story writes (at most 10; `legendPoints` on the review entry and the live copy). The first time a character plays the story, Python stores these points for that character with the run counter (`story_plays`), hidden from players. Each applied change uses up its size; a spent pair no longer changes for that character in this story, on any replay. Points are never refilled. A new version is a new story with its own id and points, so review must refuse near-copies of a live story.
- Injuries and other attribute changes come only from Python: skill checks, fights and predefined tags on a scene. Story code never writes character data.
- **The platform's own points** (decided 2026-12-11, `legend-rules.json` "adventure" and "runs", never part of a story's points): setting out adds 1 Renown to each member, never past 25 (more comes only from stories); the run's end adds 1 Courage to each living member who stood to the end, or 1 Cowardice to each who ran away (at the click) - one pair, so running wears Courage down first; nothing for the dead or a `LastResort`. Trial and paid stories give both on every run, as every run is paid for; a free story gives each once per hero ever (the marks `freeLegend.start|end` on the hero's `story_history` doc, set conditionally before the points: `story_history.mark_free_legend` from `adventures._run_legend`), so replaying it farms nothing. Courage echoes a quarter into Fame. Try runs (`test-...` stories) touch no Legend.

### Runs, endings and recovery

- **Run counter** (`story_plays`): `$meta_access` decides the start (`free` = no counter, `trial` = 1, `paid` = 0; a purchase adds 3). Starting takes a run; a `finished` (any success or failure, the Retreat story's too), `fallen` (the whole party dead, see "When characters die") or `abandoned` (left alone for days, see "What the player receives") ending keeps it spent; `LastResort` (`aborted`) or a failed start gives it back (decided 2026-11-21: `LastResort` always, also when the run already had effects, since only an engine failure leads there). Reviewers see per live story how many runs ended there, counted on its `twine_shelf` entry when the run ends, as `plays` is (no count over `adventure_log`, which has no index by story), on a list of live stories on the review page; a story that keeps failing goes back to be fixed before it can be used to collect loot and get the run back.
- **Ending a run:** `_finalize` writes the adventure log, settles the run counter, updates stats, uses up provisions and releases the characters. A `finished` run (any success or failure, the Retreat story's too) keeps each member's `finishedAt` and ending in `story_history` (`backend/story_history.py`, one doc per hero and story), which follow-up stories will read (`docs/STORY-RULES.md` "Endings"); every run that ends adds 1 to its story's `plays` on `twine_shelf`, once (the session's `playCounted`).
- **Retreat:** with the engine, the play screen offers it while `$meta_allowRunAway` is true in the engine's state - the engine sets it back to true as each scene starts, so a scene switches it off only for itself; any scene may, as many in a row as the story likes (decided 2026-12-13), but never inside an `<<if>>`/`<<switch>>` or from a click, so today's step check can read each scene's own `<<set>>`. The control layer moves the frame to `Retreat`. The Run away button (in the in-game settings, to come) is the only way into `Retreat`: the submit check refuses any scene that leads there. Inside the Retreat story Run away is never offered, whatever `$meta_allowRunAway` says (decided 2026-12-13). The click counts the run-away at once, for every member (`stats.adventureRunAway`, `adventures._count_run_away`: the step marks the session `ranAway`, each member's count is a write conditional on its adventure link not being marked, repeated at the run's end in case it was cut off), even if the run then ends at `LastResort`; such a run never also counts as finished, since the stats tab's Stalwart/Craven bar adds the two up. The Retreat story ends in failures like any other (decided 2026-11-24).
- **Break the thread** (decided 2026-12-13 and 2026-12-17, not built): a second button in the in-game settings, always offered, beside Run away where that is offered. It is the platform's own way out, so the story check no longer looks for loops, for what follows a scene that switches Run away off, or for a way out of the Retreat story. Writers never set or list it: it is its own ending kind, apart from `lastresort` (an engine failure).
  - **Only physical finds are taken back** (decided 2026-12-17): the physical items and tools (instance items) and the blueprints found in the run, so breaking the thread never loots a story of its gear. Nothing else is tracked or taken back: raw materials and other stackables found stay, and so do the run and the weeks spent, the age, Legend, injuries and deaths, the provisions used, wear and story memory. So it is never a way out of a fatal choice, and a run needs no snapshot.
  - **How the finds are known:** the run's effects are listed on the adventure record (the session) as the platform hands them out, not copied at the start: an instance id per physical item or tool, the id of every physical item crafted during the run (decided 2026-12-17, so a find can't be turned into something that stays), and the blueprint ids. Break the thread takes the instances back wherever they are now (camp, bags, equipped) and unlearns the blueprints learned in the run; one already gone (broken, salvaged) is not charged elsewhere. The same list serves `recover_adventures`.
  - **No review, a log** (decided 2026-12-17): nobody reviews the reports and no story is disabled for them. Each break writes one small log entry (`break_log`: story, session, the scene it happened in, the answers, when), enough to find the stories that are broken.
  - **A small questionnaire after the click** (wording decided 2026-12-17): the run ends at the click, then the player is asked what happened, in a few taps, and may skip it. Each answer gets a picture later (the user provides them).
    - Title: "The thread is cut. What frayed it?"
    - Answers: **Walls on every side:** no way on, or a path that circles forever; **A dead word:** a choice did nothing, or led somewhere it shouldn't; **Torn pages:** text or pictures were broken or missing; **A false promise:** the story wasn't what it claimed to be; **Something else**.
    - An optional note, "Tell the weavers more (optional, up to 300 characters)": plain text, stored as data and shown to no other player. Buttons: Leave it, Send to the weavers.
    - Below it, plain: "Your run ends here. Items, tools and blueprints found in this run are taken back; everything else stays."
  - **It counts as Stood** on the hero sheet (`adventureFinished`, decided 2026-12-17), never as Ran.
  It ships with the play screen, before players start adventures.
- **LastResort:** with the engine, only the server sends a frame there, when the engine fails (an error or the time limit). Today a step can still ask for it (see "Today's adventure API").

### Adventure weeks and age (decided 2026-11-24)

- **52 adventure weeks per character year.** A character's year runs from its creation day (`createdAt`), so not every year starts on 1 January; when it ends, the character gets its full 52 weeks back, worked out on read (no background job). Each story costs its `$meta_durationWeeks` (1 to 4, checked on submit). The character keeps the weeks used in its current year, mirrored in `player_characters` so lists can show the weeks left.
- **Soft limit:** with any weeks left, a character can start a story of any length; the story takes what is left, down to 0, never below. Only at 0 weeks left can it start no story until its next year, and the story list marks the stories as not playable for it.
- **Taken at the start, from every member** (each needs more than 0 weeks left), like the run counter, and given back only by `lastresort` or a failed start: exactly what was taken, never above 52. Every other ending keeps them spent, an early one too.
- **Characters age only on adventures, the hard way:** when a run starts, each member's `age_month` grows by the story's full weeks, also when it had fewer weeks left, and it never goes back, not even after `lastresort` (a start that fails changes nothing). `age_month` stays the age at creation (whole human-equivalent months, the same for every race); next to it the character counts the whole weeks lived on adventures, and its age is both together, a week being 12/52 of a month (stored in months, a 1-week adventure would round away). The race multiplier stays in the display (`app/lib/ageScaling.ts`, an elf about x8): an elf's shown age grows by the full weeks times its multiplier (a 4-week adventure: a human's shown age grows by 4 weeks, an elf's by about 33) and its lifespan is as many times longer, so nothing is multiplied when storing, and the displayed age is never stored.
- **Shown in the character stats** as "Adventures: 17 weeks" (the weeks left), a tap on the row showing one short line under it: "17 weeks left, resets in 68 days."

### The sky of souls (decided 2026-12-03)

**Built (2026-12-03 to 12-11):** the star file (`backend/data/sky.json`, version 2, read by `app/lib/sky.ts`, its rules in `tests/test_sky.py`), life stars, story stars (`backend/sky.py`: `GET /me/sky`, `sky.record`, `sky.free_star`), openings, gifts (`backend/gifts.py`), quest stars claimed by heroes, the admins' test buttons and the try runs (both removed 2026-12-17, below), on one map (`app/main/welcome/SkyMap.tsx`; see "The map" below). Tests: `tests/test_sky.py` (the file), `tests/test_sky_heroes.py` (stars and openings), `tests/test_sky_gifts.py` (gifts). **Not built:** `_finalize` calling `record` with real results (it needs who died and the ending records). Dropped for now (2026-12-04): a white star while a hero is in a story, giving a star back, a story's size and rays.

A star map of the stories a player's heroes have lived. The same sky is shown twice: over the whole screen from a hero's stats page with only that hero's results, and once for all heroes of the player. Points in brackets are assumptions, not decided.

**One sky per player, the same for all of the player's heroes** (not one per hero, not one for all players). The figures are the same for everyone; which story lies on which star is each player's own:

- **Two discs, eight regions.** Each region is a genre group of `story-genres.json`. Every disc has a circle in the centre and three curved regions ("bananas") around it. First disc: Uncharted in the centre, around it Roads & Ruins, Sea, Fire & Ice and Guile, Wits & Reward. Second disc: Crown & Song in the centre, around it Combat & Peril, Magic & the Uncanny and Heart & Blood. The centres hold fewer stars, so they are small groups.
- **Figures are generated** (since 2026-12-06; before, 22 were drawn by hand) and kept in one data file that ships with the page (`backend/data/sky.json`, version 2, about 25 KB): per region five sets of figures, each figure its stars at full size in the order they are taken and its lines, birth signs and the legends' names. A place is a point on a disc of radius 1. Once players have stars a figure never loses a star or changes their order, because a story keeps its star in its figure; stars may be moved (also by hand) if the tests pass.
- **The first figure of every region is a birth sign:** Far-Sight Rune (Uncharted), Hearthfinder Sigil (Roads & Ruins), Legend Crest, drawn like a trident (Sea, Fire & Ice), Fortune's Thistle (Guile, Wits & Reward), Courtseer's Eye (Crown & Song), Grit Stitch Brand (Combat & Peril), Fatecoil Mark (Magic & the Uncanny), Glassvein Birthmark (Heart & Blood). The next ones come from the legends on the World page; the generated figures have no names yet. Each set's figures are filled in order, so a figure is full before the next one is started.
- **Rules a test checks on the file** (`tests/test_sky.py`), at every size and every level, within a region and between regions whatever their levels (each region opens on its own): no line crosses another; every star after the first touches an earlier one of its figure; tappable stars (large, middle) keep 0.062 apart (big enough to tap on a phone), a grey one only not on top of another; stars keep clear of lines they don't belong to. A star may lie a little inside a neighbouring region and still belongs to its own, so figures interlock like a puzzle.

**Openings (decided and built 2026-12-06).** Every region shows three sets of figures: large, middle and grey. When every star of its large set is lit (any colour), the region opens: a popup "The sky opens. Unknown stars await you.", then the stars drift - in the outer regions each star's distance to the rim halves, straight out, so old figures turn flat and grey by the rim; in the centre everything zooms toward its middle (x0.7) - the grey set leaves, and a new large set blends in. After five openings the sky is exactly the start again: five sets per region, and a region with n openings shows at size s (0 large, 1 middle, 2 grey) the set `(s - n) mod 5` (its large set `set_index(n) = -n mod 5`), the smaller sizes by the file's `shrink` (outer regions keep 0.5 of a star's distance to the rim, the centre 0.7 of its distance to the middle). The figures were made backwards (growing) by `scripts/sky/generate_sky.py`: every set's stars take turns, each at the best place beside its own figure, checked at all three sizes against everything it ever shares the sky with, so no opening leaves big empty spaces; then small figures fill the last gaps, and once more after the seeds that never grew into a figure are dropped (a dropped seed had counted as filled sky: Roads & Ruins' fourth sky had a hole of 0.24 of a disc's radius; added 2026-12-06: 15 figures as large as the room allows, 3-6 stars, none in today's set 0, every earlier star kept; one joined to a figure nearby where one more line keeps every rule - the others can't be joined, not even by a star between them: at some opening another star is in the way). Over all 625 combinations of levels per disc the biggest empty spot is now at most about 0.2 (typically 0.16).
- **The start:** today's figures (pulled toward the centre circle, every birth sign by the circle line, the centre's birth sign in its outer ring) are the large set; the middle and grey sets the sky starts with are visible but greyed out - silver-grey and dull grey - and never filled.
- **Stories go into the large set** of their first genre's region (a full set has opened already, so there is always a free star there).
- **Large and middle stars are active:** they can be tapped and lived again (the colour follows the last run). **A star that turns grey is deleted** (decided 2026-12-11): the grey figures are drawn without anyone's stars, and a story lived again after that takes a new star in the large set, like a new one. Real runs stay in `adventure_log`.
- **Gifts:** only large and middle figures count (see "Gifts of the sky"); a figure that turns grey before it was all gold is lost.
- **Per player:** `player_skies.levels` (openings per region), `opened` (when); the browser remembers which openings it has shown (`localStorage` "wudlands.sky.seen") and plays the popup and the zoom for the others.
- **Like a real sky:** uneven steps, closed loops, small and long figures, one that winds around the centre. The first star of both centre figures is large and close to the centre, not on it. Openings give every region endless room; the limit is a phone, where two stars must stay far enough apart to tap.

**A story's star:**

- **It is given when a hero's first run of the story ends with a result** (`sky.record` in `_finalize`), and the story keeps it for all the player's heroes while it is large or middle. A failed start or LastResort never reaches the sky, so no star has to be given back. The region is that of its first listed genre.
- **Always next to a lit star:** in the region's open figure it takes a free star that has a line to one already taken [one of them at random, so every player's figures grow their own way]. Only the first story of a figure takes the figure's first star. So what is lit is always connected. A test starts stories in random orders and checks it.
- **Stored as region, the opening its set was large at, figure and star number,** never as a position, in `player_skies`, in one transaction, so two runs ending at the same moment take different stars.

**Its colour always shows the last result,** whatever came before:

| Colour | Last run |
|---|---|
| gold | `success`, and nobody died |
| silver | came back alive without a success: `alive`, worded "came back" (a failure; also an `abandoned` run, decided 2026-12-04) |
| silver with a black dot | `ran`, worded "ran": the party ran away (its own result and look since 2026-12-06) |
| red, the most fatal look | a hero died there, also when the rest of the party succeeded, and also when they were revived or turned undead in the same run: the death counts (decided 2026-12-04) |
| grey | nobody from the last run is left (all deleted) |
| faint | on a hero's own sky: only other heroes have lived it |

- **All heroes or one:** the sky of all heroes shows the last run by any of them. A hero's own sky shows that hero's last run, so a survivor has gold where the player's sky is red. The player's sky is always connected, a single hero's own stars may have gaps, which the faint stars of the other heroes fill. A dead hero can't play again, so their star stays red.
- **`lastresort` changes nothing.** A `fallen` run is red.
- **Lines** get bright when both their stories have been lived, whatever the colour, so a figure is never lost again. Every line fades from one star's colour to the other's (silver to gold, red to silver; built 2026-12-03). A figure shines gold while all its stars are gold, which can be lost.
- **Birth signs of living heroes glow** from the first day, so a new player's sky isn't empty.
- **Every hero has a life star** (built), separate from the stories' stars and not part of a figure, at a fixed spot near their birth sign (`lifePlaces` in `sky.json`, 10 per sign, as many as there are soul slots): grey while the hero lives, red when dead, however the hero died - gold and silver are only for story stars (decided 2026-12-06; before, a hero's star was silver, gold while a story's last run was a success for them). It stays for good: once the hero is deleted ("gone") it is a small grey ring that tells the name when tapped. When a sign has no free spot, several share one, the living last. The longest gone are forgotten beyond 60 deleted heroes. A thin line ties each life star to the nearest active star (large or middle, of any figure; decided 2026-12-06 - before, a fixed star of its sign); it fades from the hero's colour to that star's. Life stars are an add-on: figures may lie over them, and a tap goes to the real star.
- **The sky rests.** Life stars are dim and nameless; every 8 seconds one hero's star wakes with their sign and name, and one region's name, and fades again. A tap wakes something at once: a hero, a figure with its name, or a region.
- **The sky of all heroes** takes the place of the soul slots on their screen, with a switch between the two: first after a new login (when there is a hero), the soul slots first when a player comes back to a session that still runs (`takeNewLogin` in `app/lib/signIn.ts`). A tap on a hero's star names the hero, as everywhere on the sky; it no longer opens the hero (decided 2026-12-05).
- **Names:** lived stories show their name where there is room, a tap shows who was there and how it ended for each. The region names fade in faintly one at a time, also on a tap; with reduced motion they stay faintly visible.

**The map** (`app/main/welcome/SkyMap.tsx`):

- **Where it shows:**
  - **On a hero's stats page,** over the whole screen (`character-preview/SkyDialog.tsx`), opened only by the small two-disc map beside the portrait. That hero is bright, the others faint.
    - Its Close is the front page's gate plaque in the sky's blue, laid over the discs: below, between them side by side; on the right, where they meet, one above the other. Escape closes it too; a click elsewhere never does (decided 2026-12-06).
    - Under it comes a key of the star colours and of the gift.
  - **For all heroes,** behind a switch on the soul slots screen (`WelcomeView`). The headline "Souls · Stars" is the switch: the open view's name large, the other small and dim, then the sound toggle.
    - The map comes first after a new login (`takeNewLogin`), the slots when a session still runs.
    - The slots' grid loads when first shown and then stays mounted.
- **Drawn:**
  - At the start only the large figures are in colour; the middle sets the sky starts with are silver-grey and the grey sets dull grey (`--set-silver`, `--set-grey`), neither tappable.
  - Birth signs are always named, other figures once filled.
  - Every line fades from one star's colour to the other's (`FadeLine`, a gradient per line).
  - Life stars are plain: no glow, never a sparkle.
- **Alive only a little** (all of it off with reduced motion):
  - The Milky Way, the small background stars and the dashed ecliptic turn once in 7 minutes inside the fixed rim (`Field`, drawn once, a layer the browser turns as a picture; nothing tappable moves).
  - A timer lets one figure star sparkle faintly, and every fourth time a tappable star glow (`Sparkles`).
  - Every 8 seconds one star with its name and one region's name wake. A tap names a hero, a figure or a region at once.
- **The Milky Way** (`milkyWay.ts`, seeded, made once per disc; drawn by `MilkyWayDrawing.tsx`, which the quest page shares):
  - It lies along the ecliptic (`eclipticAt` in `app/lib/sky.ts`, running on into the other disc past the rim): broad and bright toward the galaxy's centre on the South disc, narrow and faint on the North.
  - The Great Rift's dark lanes have branches only outward, toward the rim; the Coalsack is there too.
  - How strongly it shows is set in `milkyWay.ts` (`SHOW`, `DUST`, `WHOLE`), its colours, a photo's, in `.milky` (`SkyMap.module.css`). Its 1000 small stars are one path per brightness, not 1000 elements.
- **Openings on screen:** an opening the browser hasn't shown plays the popup, then the stars drift and the new ones blend in (only the popup with reduced motion).
  - Shown openings are remembered in `localStorage` "wudlands.sky.seen": one record per player for the sky of all heroes, and one for the heroes' own skies together.
  - The animation plays at most twice; after that the new stars just stand there.
- **Sound:** while a map is open (Stars on the soul slots, a hero's full-screen map, not the small one), `public/sounds/star_rough.mp3` loops under the game's one sound switch (`SoundProvider`).
  - `useAmbientLoop` (`app/main/useAmbientLoop.ts`, which home's campfire uses too) plays each loop through the page's audio graph, with a gain for its volume: iPhones ignore an audio element's own volume, and a gain may go above 1.
  - Gains: campfire 1.7 (it peaks at -5 dB, so about 1.75 is the most before it clips), night wind 0.85, star map 0.09, about -37 LUFS, as loud as the night wind (its file sounds 28 LU louder than the campfire's).
  - An iPhone's silent switch may mute it. It fades out on leaving and, where the browser won't play sound before a touch, starts at the first touch.

**Test buttons and try runs (removed 2026-12-17):** the admins' test buttons under a hero's full-screen map and the Stories tab's try runs recorded made-up stories (ids `test-...`) through the real `sky.record`. They are gone with the dev adventure toggle; the one-time scripts took their data back on beta, and the code keeps no test-story handling. The database is reset to zero once test runs and the story engine work (decided 2026-12-17).

**Changing the sky's data:**

- **The star file** was made by `scripts/sky/generate_sky.py` (seeded; it reads `scripts/sky/sky-before-openings.json`). Since 2026-12-12 neither it nor `export_sky.py` writes the star file: they write `scripts/sky/sky-generated.json`, to compare. Tune stars in the star file by hand and rerun `tests/test_sky.py`.
- **Never remove or reorder:** once players have stars, never remove a figure, star or life place, nor change their order, because a story is stored by region, opening, figure and star number. Moving stars is fine if the tests pass. **In the beta** (decided 2026-12-12) a new sky may replace the star file anyway, if every player's star map (`player_skies`) is deleted with the deploy that brings it: their stories would otherwise point at stars that have moved or are gone.
- **Renaming a genre group** means renaming its region in every stored sky too: `player_skies` keeps regions by name (stories' `region`, the `levels` and `opened` keys). So a rename needs a migration, or its stars vanish (`get_sky` leaves out regions it doesn't know).

**What is stored:** one document per player, `player_skies`: per story its star, the last run (session id, when it ended, result, members) and each hero's own last result, plus every hero's life star: birth sign and place, and once deleted the name and when (the part that is built; `_id` is the address, so no index is needed). The document's exact shape is in `backend/sky.py`'s opening comment. `GET /me/sky` gives a hero who has no place yet their place (`_place_new_heroes`, in a transaction, only when one is missing).

- **Written when a run ends,** in `_finalize`, only if the run ended later than the one stored (`record`'s `at`), so a repeated or late `_finalize` never overwrites a newer result. It needs to know who died in the run, so the red star comes with death in adventures (see "When characters die"), and success or failure with the ending records.
- **A memory, not a history:** apart from the gifts below, nothing reads it to decide anything. Deleting a character still wipes its endings, story history and Legend; `delete_character` only adds the name here, in its transaction (`sky.remember`). Nothing is rebuilt from `adventure_log`. `docs/STORY-RULES.md` "Endings" gets a sentence on it when it is built.
- **Only the player sees it** (`GET /me/sky`). Key accounts that are cleaned up lose it too (`delete_abandoned_key_account`).

**Gifts of the sky (talked through 2026-12-03; reworked, decided and built 2026-12-11 - except what a gift gives).** A player whose heroes fill a constellation with successes closes one of the wounds in the sky: the World page's Ancient Background tells how Za-Ruth's chains tore them (chapter 1), Vaelre the Sky-Breaker reopened them (chapter 4), and the Mourning Matron tends the wound of the world (chapter 18). The player receives a gift for it, and gives it to any of their heroes.

- **Per player** (decided 2026-12-11, was per hero): a figure is filled when every one of its stars is gold on the sky of all heroes (the last run by any hero a success, nobody died). Any living hero of the player may claim the gift, now or later.
- **A constellation is `region:opening:figure`:** `opening` counts a region's openings and only goes up (only the drawing repeats after five), so a constellation never comes back once its set turns grey. When the same drawing returns five openings later, it is a new constellation with a new gift - replaying to earn more is fine: runs cost plays, drops shrink inside adventures and Legend points are spent after the first run.
- **Two records, separate lives:**
  - *The marker* in `player_skies.filled.{region:opening:figure}` = `{at, refilledAt?, test?, keyFull?}`: written in `sky.record`'s transaction when the figure is all gold and has no marker (the state, not the moment it turned gold, so a run's end cut short finds it on the next record). Gold lost by a replay and won back finds the marker: no new gift, only `refilledAt`. Deleted with the set's stars when it turns grey (`sky._prune_filled`, in the same writes as `_prune`) - its key can't come back. `GET /me/sky` sends them as `filled`.
  - *The gift* in its own collection, `player_gifts` (`backend/gifts.py`): one document per gift, `_id` = `address|region:opening:figure`, `{address, region, opening, figure, earnedAt, expiresAt (None without a timer), test?, claimedBy, claimedAt}`, upserted (`$setOnInsert`) in the same transaction as the marker; grey stars and markers never touch it. `GET /me/gifts` lists the unclaimed ones (`canClaim`, `keepDays`); `POST /me/gifts/claim {giftId, characterId}` sets `claimedBy`/`claimedAt` only where `claimedBy` is null and `expiresAt` is as read (`update_one`, checked on `modified_count`), so two taps or two tabs give one claim; the hero must be the player's and alive. On a hero's full-screen map a card offers one gift at a time (`GiftClaim.tsx`, stacked with the quest stars' card). A claim only records who took it until the gifts themselves are decided. Deleting a hero changes nothing for unclaimed gifts. In `key_accounts.ACCOUNT_COLLECTIONS`.
- **Popups on the map** (shown on the next open, after an opening's, remembered per browser like openings, `localStorage` "wudlands.sky.gifts.seen"; a figure without a name is "a figure in <region>"): the first fill ("The wound of the X is closed. A gift awaits you.") and a fill again ("The X shines again. Its gift was given once.").
- **Trial (key) accounts:** a gift is claimable only with a wallet (403 for a key account no wallet signed in for, `key_accounts.has_no_wallet`, as the market and submitting). A key account's gift has `expiresAt` = `earnedAt` + `keepGiftDaysWithoutWallet` (30, in `backend/data/key-account-rules.json`, beside `deleteAfterDaysAway` - that one counts days away, this one from the gift). The first wallet sign-in sets `expiresAt` to None on the gifts still in time, in the step that sets `walletLoginAt`; gifts past it stay gone. Overdue gifts are deleted on read (no background jobs on Cloud Run) and every read treats them as gone before that. The timer (`GiftTimer.tsx`) shows in the upper right corner of a hero's full-screen map and of the sky of all heroes (for a wallet account "✦ Gift waiting"; red from 3 days left): the gift nearest to running out ("✦ Gift · 6 days", a count when more); a tap explains it ("Trial accounts keep a gift for 30 days. Move to a wallet to keep it for good and claim it.") with a link to Keep your heroes (`/guide/wallet`). At most `giftsWithoutWallet` (3) gifts wait for such an account at once (decided 2026-12-11): a figure filled while three wait (unclaimed, still in time) earns none - its marker carries `keyFull`, the map's first-fill popup says "Your key holds its three gifts already: a wallet earns the next ones" - and a wallet signing in later doesn't bring it back (`gifts.has_room`, `tests/test_sky_gifts.py`). A gift lost to its 30 days makes room again. When a figure fills isn't tied to a quest: quest stars reach the sky only when a hero claims them, and other stories fill figures too. Claimed, quest stars fill the Uncharted figures with the 5th, 11th, 14th and 17th star (the start set's 5, 6 and 3 stars, then the first opening's 3). So a key account gives its heroes at most `questStarsWithoutWallet` (16) quest stars (decided 2026-12-11, `tutorials.claim_open_stars`: oldest quest first, counted inside the claim's transaction; the answer's `left` says how many still wait): exactly three figures, three gifts, and the fourth one star short - quests alone never meet the gift limit, which stays as a backstop for other stories. The rest wait, none lost, and join the sky once a wallet signed in (`tests/test_tutorials.py`). 16 is Sets 1 and 2; at the end of Set 3 seven stars wait, and Quest 23 moves the key into a wallet. The quest page's constellation counts a key player's given stars "✦ 3/16" in its upper right corner (the star grey; gold and glowing strongly at 16/16); a click explains the limit and the gifts, with a link to Keep your heroes. The claim card on a hero's map says how many go now and how many wait for a wallet. Quest 23 (Key to Wallet) is the way through, and the sets from Set 4 on need a wallet.
- **Which stories count:**
  - *free* (`$meta_access`): one star per player, ever. The first run of it by any hero gives a star and writes `player_skies.freeStars.{storyId}`; after its set turns grey it never takes a new star for that player. `sky.record` reads the story's access from `twine_live` each time, so a story switched to trial or paid (planned: one way, never back to free - each writer has at most one free story, so a writer frees the slot by switching) counts as such at once; its old `freeStars` entry is ignored and dropped the next time that story is recorded for the player, no write to every player at the switch. Built and tested with made-up live stories; nothing calls it with one yet.
  - *trial and paid:* a new star each time their star has turned grey (the runs are paid for).
  - *quests* (`tutorial-...`): a finished quest's star stays off the star maps until a hero claims it (decided and built 2026-12-11): while it waits it is shown only on the quest page's constellation, and a hero's full-screen map only offers "claim n stars" (`QuestStarClaim.tsx`). Claiming (`tutorials.claim_open_stars`) is the quest star's first run: it takes its star in Uncharted's large set then. So a waiting quest star holds no star, lights no figure and can't be lost to a grey set; once claimed it is a normal star, deleted for good when its set turns grey (a quest is done once).
- **Stories that count** (decided): only stories with at least a minimum number of scenes (the number in a data file), and the review judges a story's replay value and rewards, so a writer can't make gifts cheap with tiny stories.
- **[Each constellation has its own gift, tied to its sign or legend - or the player picks one from a list: to be confirmed.]** For example the Grit Stitch Brand gives a new profession, the Courtseer's Eye an audience at court. The soul gifts may come from the Mourning Matron's stewards, who mend and stitch.
- **The gifts and their rules:**
  - *A new name:* the same check as at creation (`character_names.clean_full_name`, today the only place a name is set), never during an adventure (a running story holds the name as `$char`). The life star shows the new name; logs keep the old one.
  - *Readjust the attributes:* within the creation limits for the hero's age (`character_creation.check_attributes`), only at home and idle. [Temporary losses (`attrLost`): only the maximum values move, the losses stay.]
  - *A new profession* (decided: it starts at level 1): it replaces one of the hero's professions, keeps the "one per group" rule, only at home and idle (no craft, no foraging trip); blueprints are kept. The soul slot's foraging sites follow the professions. *A 4th profession* (an idea, not decided): three are built into the character (`prof1`-`prof3` with level and XP, the prime profession, the stats page, the soul slot's foraging pool, creation), so a 4th touches all of these, and the balance - heroes are meant to need each other for stations and materials.
  - *An audience with a local lord or king,* who honours the hero for helping to hold the sky together: a platform story that a filled constellation unlocks, a new kind of unlock beside follow-ups (finished stories).
- **Real runs:** adventures don't call `sky.record` yet (only quest claims do), and there are no live stories yet; the gifts work once they do.

### Test runs (decided 2026-11-21 and 2026-12-17)

**Built** (2026-12-18 and 2026-12-19): the backend, the control layer's first part, in `backend/test_runs.py` with `backend/engine_client.py` and `backend/scene_html.py`; the tale page for test runs (`app/tale/`, at `/tale/test/{owner}/{storyId}`); **Play on server** in the editor's submit bar and on the Library's cards; and the starter template's test party, Grimjaw, the hero Quest 20 gives to copy (docs/DEVELOPERS.md "Test runs"). Opening the page when the tester has no test run of the story starts one: the link was the wish to play, and a reload shows the run where it is. Pause goes to the Library; the editor opens the page in a new tab, so the editor stays open for fixes.

- **Started from Submit:** there is no separate test copy. Testing plays the submitted copy; each resubmit restarts the 7 days, as today, and once the 7 days are over the story stays locked for the reviewers, with no time limit. A submission waiting there can still be test-played.
- **Who:** only the story's author and reviewers. The server checks this on start, so a copied link grants nothing.
- **What:** the submitted copy in `twine_review`, pasted as Approve would paste it (`story_paste.paste_story`) and pinned like a live story; a resubmit doesn't change a running test. A side story is tested alone, as the bottom frame.
- **Party: only `TestCharacters`,** the list submit checks and keeps with the review copy as a separate field (never in the story text). Never the author's real characters, not even as read-only copies. A story without a test party has no test run (decided 2026-12-18): where **Play on server** would be, the author reads "Add a TestCharacters scene and resubmit to play it on the server" in the 7 days of grace, and a reviewer after them "No test party: add a TestCharacters scene with Save review to play it on the server". A party counts only with its scene stored beside it, and nothing ever adds a scene by default: a story is valid without one (decided 2026-12-19). The starter template brings a small test party, so new stories have one.
- **No effects:** no Legend, injuries, items, XP, completed stories, plays used or stats. Real characters aren't locked.
- **Link:** the editor's submit status shows **Play on server** while the story is submitted, and so does the story's card in the Library (Days of Grace, Before the Reviewers) for its author and reviewers (decided 2026-12-17). Its author plays it only in the 7 days of grace, while they may still change it; after them only the reviewers do, and the author's card and bar say so (decided 2026-12-19).
- **The tale page, as players get it** (decided 2026-12-17): the same page and menu, with no muster: the party is the story's test party in its order, the first the lead; the menu can still change the lead and who takes the checks, to test both. Its sheets show the test heroes without storage or camp. Break the thread ends the test run, and its answers go to a test log, apart from the live stories' log. Pictures come from the review stage, as the reviewers see them.
- **One test run per tester and story,** "Start again" replacing it; one left alone ends after 7 days. **End** (decided 2026-12-20), the one button on an ended run's summary, deletes the run's document with all it kept (its copy of the party, the engine's frame and cookie, the summary) and, since 2026-12-21, the copy of the story it played once no other test run plays it, and opens the Library; the next Play on server starts a new run. Only an ended run: one still going ends with Flee or Break first. Break's entry in the test log stays, for the author. The engine's worker for the run can't be reached without the run's token, and ends itself after 2 minutes idle.
- **For testers only** (decided 2026-12-17): the current scene's name, small in the menu, and at the end a summary of what the run would have done: how it ended (success or failure, ran, died, broke the thread), each hero's Legend changes and how many scenes were visited, out of all scenes connected to the start, to `Retreat` or to `LastResort`, these three included (2026-12-21; a loose scene no way leads to doesn't count).
- **Ending a test run** (decided 2026-12-18): no End button while the run goes on (End clears away a run that has ended, 2026-12-20); Break the thread ends the tester's own run (its questions can be skipped), with the summary so far. Nobody ends another tester's run: test runs have no effects and hold no characters, and Start again and the 7 days clear them away. A run whose story was resubmitted after it started says so in the menu, beside Start again: "The tale was rewoven since you began: its author resubmitted it. Start again to play the new version."
- **Jump to a scene** (decided 2026-12-20, to test large stories part by part; test runs only, never a player's run): the menu has a field for a scene's name, under the scene's own, offering the scenes that match while the tester types; Jump takes only a scene a player can be shown (not StoryInit, TestCharacters or the other special passages). The engine's `/move` goes there with the run's frame, so **the story's variables stay as they are**: the tester jumps first to the scenes that set what later ones need. A jump the scene can't take (most often a variable it needs isn't set yet) changes nothing: the run stays where it was, and the menu shows the engine's message. A jump to an ending scene ends the run there. The run is marked as jumped, and its summary says so: its scenes and Legend changes are no path a player can take.
- **Setting a story variable** (decided 2026-12-20, with Jump; test runs only): under the jump field two fields, a variable's name (`$door`, `$quest.stage`) and its value: a number, `true` or `false`, or text in quotes; anything else is refused, so `50` and `"50"` never mix. It sets a new variable or overwrites one the story set, from the next click on: the backend writes it into the run's saved state (`active`, the story's variables as JSON), which the engine puts in place before the next click or jump; the scene shown stays, as with gear. No engine change. Never the platform's values: the party (`$char`, `$lead`, `$picked`), `$isEnding` (only an ending scene sets it) and the story's facts (`$meta_...`); `$keep_...` and `$follows` may be set, to try the branches they open. It counts as a step, so a click based on the state before it gets the run as it is. Under the fields the story's variables, folded ("Variables · n"): at the start those StoryInit set, in its order; then whatever the last click, jump or Set changed goes on top, marked by a line at the left (the backend compares the saved variables before and after each move: `varOrder`, `varChanged`). The tester's own are bold until a scene changes them (`varMine`). A tap fills the two fields with that variable, to change it (only its name for an object or a list). The platform's values aren't listed. The summary says a run whose variables the tester set is no path a player can take.
- **Equipment for testing** (decided 2026-12-18, so gear-dependent choices can be tried without resubmitting): each test hero's sheet, a plain list and not a character page, lists what the hero carries, with a Remove button beside each item and an Add button with its field below. Add takes an item id with its tier, as the `TestCharacters` list does (`rope_2`), checked against the story check's own list (`ITEM_IDS`, 206 families in tiers 1 to 6); the sheet links to that list in Creator Tools ("Items the Characters Carry", `/create/tools#items`). At most 64 items per hero. A change counts from the next scene, like any gear change, and changes only the run's copy of the party, never the submitted story; Start again begins with the submitted party.

### What the player receives

- **Scene HTML, cleaned:** the visible text and the visible labels, nothing behind them. No scripts, no event attributes, no `data-passage` or other link targets, no setters, no `title` or `aria-label` that names a scene, no check's skill or scenes (its level is a field of its own, shown as a badge), no variable values the scene doesn't print. Clickable elements keep their classes, so the story stylesheet still applies. Image names are rewritten to the bucket URLs by the control layer, for the story's stage (`review` in test runs, `served` for live stories).
- **Choices are sent back by their label:** the player's click names the button's or link's visible label, and choice inputs name the text they show, never the value the story stores: drop-downs and cycles their option's text, radio buttons and checkboxes the text of the `<label>` each sits in. The story check makes every text a player can pick unique among what its scene shows at the same time (decided 2026-11-21): link and button texts, radio and checkbox labels and options, also across lists, so a text always names one choice; it also refuses choices inside `<<for>>` (`docs/STORY-RULES.md`). Since 2026-12-06 the same text may stand in different branches of one `<<if>>` or `<<switch>>`: only one is ever shown, and the engine's seeded random numbers make the scene it shows again for the click take the branch the player saw (engine document, "Random numbers in a story"); such a text may lead to any of its branches' scenes. So a click or pick needs nothing but its text. A hotspot has no visible label, and a `<<pick_member>>` button stands for a character, so the server gives these a neutral handle. When the label isn't in the scene any more (a stale click), the click is refused and the scene is shown as it is now, instead of running a different choice.
- **Platform buttons are data, not story HTML:** Retreat, Leave, Settings (the lead and who takes checks), the `<<pick_member>>` buttons and a scene's timer are sent next to the scene and drawn by the play screen outside the sealed frame. The browser sends them back as platform actions (`retreat`, `leave`, `setLead`, `setPicked`, a member's handle), which the control layer handles itself; only Retreat moves the engine. Nothing is put into the story's page, where story code could reach it.
- **The story stylesheet,** applied inside a sealed frame without scripts, so it can't style or reach the rest of the app - between the platform's two stylesheets, as the editor publishes it (`twinejs-integrated/src/util/wudlands-runtime.ts`: the defaults before it, the authoritative rules after it). Without the authoritative rules a picture's clickable areas slip off it: they're placed on the `.wud-hotspots` wrapper, and only those rules make the picture fill it exactly (measured in Chromium, 2026-11-25: up to 20px off with a story's own full-width picture rule). The text inset is the story's `--scene-gutter` (20px by default, held to 0-48px). Under the platform's defaults lies SugarCube's own look for a scene (its normalize, core, display and passage styles), as in the editor's Play. Built for test runs (2026-12-19, `app/tale/sceneFrame.ts`, the styles generated from the editor's files by `scripts/generate_tale_frame_css.mjs`): unlike the editor's frame, which runs the story's code and so gets an empty origin of its own, the tale page's frame runs none - sandboxed without `allow-scripts` but with `allow-same-origin`, so the page reads the clicks and the picked inputs itself - and its content rules let it load nothing but the story's own picture folder.
- **Never:** other scenes, variables the scene doesn't print, link destinations, the engine, parked frames or other players' state.
- **The tale page** (decided 2026-12-17, replacing the play screen in a hero's Stories tab): a page of its own (such as `/tale/{session}`), so a reload or the back button lands in the same scene, and test runs use the same page without any soul slots. It shows only the scene in its frame and its choices, the fight screen when a fight frame is on top, and the small triangle in the lower-left corner that opens the settings menu (see "Settings during a story"); at a `camp` scene it turns into a tent. The handle looks small but is a full touch target (about 44 px), and the scene keeps room at the bottom so the handle never covers a choice. The same on wide screens, one behaviour everywhere.
- **While a click is on its way** (decided 2026-12-18, with these times): the page times the wait itself, with nothing from the engine.
  - **At once:** it greys out the choices.
  - **After about 1.5 s:** it shows the loading lines under the scene, rotating. These are the lines of the pending view, `app/dungeonFlavorText.ts`; most clicks answer in under a second.
  - **After about 8 s:** a plain line joins them: "This one takes longer. Still waiting for the story's answer: up to half a minute."
  - **The longest wait** adds the engine's 10 s in all, Cloud Run's queue (up to 10 s) and one more try (see "Engines").
  - **Then the page shows the answer:**
    - the next scene;
    - `LastResort` for an engine failure;
    - for a call Cloud Run refused twice: "Too many threads on the loom at once. Your choice wasn't woven: try it again in a moment."
  - **A reload meanwhile** shows the scene the session is at, as after any reload.
- **Leaving the tale page isn't leaving the adventure** (decided 2026-11-21): Leave the screen in the menu leads back to the soul slots, to play another party. The session stays as it is, the characters stay busy, a scene's timer keeps running, and the soul slots (which group characters by `availability.adventure.sessionId`, see "Choosing a tale and the party") lead back into the story at the same scene. The top frame keeps the last scene as the player saw it (the cleaned HTML and its choices, size-limited), so coming back shows exactly that scene without calling the engine, and random text in it isn't drawn again.
- **A story left alone ends by itself** (decided 2026-11-21): after a few days without a click and without a running timer (the days counted from the last click or from the end of the last timer; the number in a data file, recommended 7, like market offers), the run is left as with Leave without packing: what the characters carry comes home, what is still in the camp is left behind with its chance to be there next time, story memory is already saved. Logged as `abandoned`: the run stays spent and doesn't count as completed. Like the market's expired offers, this is swept lazily when the player's requests come in (`recover_adventures`), with no background job. Gear changed on other tabs reaches the story at the next scene, because character data is sent fresh with every click.

### Choosing a tale and the party (decided 2026-12-17)

A tale belongs to the party, not to one hero, so it is chosen and gathered on the soul matrix, never inside a hero's page.

- **The story list lives in the game:** a third view beside the soul slots and the star map (the headline switch becomes Souls · Stars · Tales). At the top the tales under way, each with its cover, its party's faces and Return; below them the shelf, the Library's covers (`CoverMosaic`, no second story browser) with what only a logged-in player sees: runs left, the weeks it costs, the party size, and whether a hero of theirs may enter. A few filters for phones: genre, free, trial or paid, party size. The Library stays the public window.
- **The muster:** a cover's Set out opens the player's heroes as portraits. Tapping them in order sets the marching order (1, 2, 3, up to the story's party size; tapped again, out), no dragging. The first is the lead (a crown, tapped onto another to move it). Heroes who can't come are greyed with the plain reason under them (crafting, no weeks left, dead, in another tale, not allowed by the story's entry rules); the server checks all of it again at the start. One line says the cost before Set out ("Uses 1 of your 3 runs · 2 weeks of each hero's year · they age 2 weeks") and that the order stays for the whole run (the lead and who takes the checks can still change in the settings menu).
- **Heroes in a tale are grouped by its cover:** on the soul slots each party sits together under its tale's cover and title, below the free heroes (see "Soul slots: places, not fixed slots"). A tap on such a hero leads back into the tale.
- **The ending lights a star:** the ending screen shows the star the tale lit, with a way to see it in the sky. In the sky, a region may offer the tales of its genre and a lived star "walk it again": a second door to the list, never the only one (the sky shows only tales already lived).
- **A hero's Stories tab becomes their chronicle:** the tales they walked, the latest first (decided 2026-12-21), what happened last in each, how it ended, the rewards it brought, Stood and Ran, and while they are in a tale a way back into it.
- **Planned: the people a hero met** (an idea, 2026-12-17): the chronicle names the notable people (VIPs) a hero met in a tale, with a short line about each. Story code never writes a hero's data, so it needs a platform command the engine reports, as with Legend changes, naming a person the story declares (such as in `StoryInit`), whose name and text pass the story check's allow-lists. Open: the syntax, the limits per story, and whether a person gets a picture.

### Today's adventure API, and the gate

`backend/adventures.py` already runs the lifecycle (start, pinned versions, run counter, endings, adventure log, recovery), but its step API was built for a story running in the browser: `POST /api/auth/me/adventures/{id}/step` takes `{seq, fromPassage, toPassage, vars}`, and `GET …/story` returns every scene. With a live story that would let anyone:

- read every scene and ending in advance (`GET …/story`)
- step straight to an ending (a `finished` run unlocks follow-up stories)
- step to `LastResort` and get the run back, so a trial or purchased run can be read in full and returned, again and again
- take links inside a false `<<if>>`, and supply the variables

**Gate (2026-11-21):** starting an adventure (`POST /api/auth/me/adventures`, `start_my_adventure`) is for admins only, so approving the first story doesn't open these. No page calls the adventure API yet. Tests: `tests/test_adventure_gate.py`.

**Replacement:** the step takes `{seq, choice, picks}` (the choice and the picks by their labels, see "What the player receives") and the server works out the next scene; `GET …/story` is removed; variables from the browser are never accepted (`serverVars` becomes the character data sent to the engine); `backend/twine_graph.py` stays for the story check (endings, reachable scenes, `Retreat` kept apart) but no longer decides steps. The gate goes when this is in place.

## Soul slots: places, not fixed slots (decided 2026-12-17)

The requirements and how many slots a player may have will change soon, so a slot's number no longer stands for a requirement or a place on the grid. It stays what makes the slot itself: the place a soul lives in.

- **Holdings give a number of places:** the free one, plus one for each requirement the wallet meets (the NFTs, each WUD or DOT level, the mining stars: a list in a data file, to be changed). Today's list gives every wallet exactly as many places as today; more than ten become possible. The grid shows the open places, then locked cards saying what opens the next one.
- **Every place has a number, for good:** a new soul takes the lowest free number from 1 to the count of places, and keeps it. The starter kit, the foraging pools and market deliveries stay keyed by it, so deleting and making a soul again never gives a fresh kit or pool beyond the count. Souls already made keep their numbers, also above the count (no migration needed); such a number is only never given to a new soul.
- **The grid's order is automatic** (built 2026-12-17, the first step): the free heroes first, then the empty places, then the tales under way, each party together under its tale's cover, then the locked slots, each in number order. The slots are where a player sees who can act now; getting back into a tale is the Tales view's job (its top lists the tales under way). While Reload re-checks, the cards keep their places and the order moves once the answer is in.
- **Asleep:** when a check finds fewer places than souls, the player chooses who sleeps ("2 places are no longer open: choose who sleeps"). A sleeping soul keeps everything, shows as Asleep on its card, and can't go on a tale, craft or trade. A soul in a running tale finishes it first. When places come back, the sleepers wake; with fewer places than sleepers, the player chooses who wakes.
- **A live check when a soul is made:** opened slots are cached and checked again only about once in 33 logins, so one NFT passed from wallet to wallet could open a place in each. Making a soul in a place that isn't the free one checks the wallet's holdings live first; it is rare, so the extra lookup costs little. (A shared NFT can still keep souls awake until the next check.)
- **Built with the new requirements:** the count, the locked cards, Asleep and the live check. Until then the slots keep today's requirements.

## Badges (planned, 2026-12-13)

Achievements of the player, the soul, not of one hero, on the soul slot grid (`app/main/welcome/SoulSlotGrid.tsx`). Few, so they don't clutter:

- **All shown from the start,** faint, so a player sees what can be earned; a click tells what it is for and how far the player has come. Lit once earned.
- **One badge per kind, with a number on top** that grows instead of a new badge: stories played shows 1, then 5, 10, 15, 20 and on. Every badge picture has room for the number.
- **Never taken back:** a badge keeps its highest step, even when what it counts goes down (a hero dies or is deleted) or a quest is added to a finished set.
- **First ideas:** each quest set finished (every quest of the set claimed); the first story submitted; the first story live in the Library; the first star added to the sky; the first item ever crafted; stories entered (1, 5, 10, ...); runs stood to the end and runs fled, from the counts heroes already keep (`stats.adventureRunAway` and the finished runs); blueprints known by all heroes together; badges tied to a single story by name. More to brainstorm; the pictures are made by hand.
- **Data (to decide when built):** one small document per player with each badge's step and when it was reached, written in the same transaction as what earns it (a claim, a submit, a craft), and read once for the grid, never counted over other collections. In `key_accounts.ACCOUNT_COLLECTIONS`. Beta players who already did these things get theirs from a one-time `scripts/migrate_...`.

## Engines

- **Code and API:** the engine lives in `twinejs-integrated/engine/` (decided 2026-11-22), next to the editor code it reuses; its calls (`/start`, `/step`, `/move`), fields and answers are in the engine document, "The engine's API". Each frame keeps the engine version that saved its state.
- **One click per call:** restore the frame's saved state, set `$char`/`$lead`, apply the picks, click the chosen element, return the scene and the new state. How that works inside SugarCube and jsdom is in the engine document.
- **Story pages cached per snapshot ID** in the parent process, which never runs story code.
- **One worker per run, on both engines** (`WORKER_MODE=per-run`, decided and built in the engine 2026-12-17; a fresh worker per click from 2026-12-06): the clicks of one story in one run share a worker, kept between them, so a story can spoil only the rest of its own run, never another player's or another story's. Not one worker per player: a player's tales can be different stories. The control layer names each story frame of a run with an opaque token (`run` in the engine's request, never a session id or anything about a player); the engine keys the worker by that token and the snapshot id, so a side story in the same run gets its own. Every click still restores the state the backend sends: the worker's memory decides nothing. A call without a token, or one that finds the run's worker busy, gets a fresh worker, ended afterwards. Workers are worker threads, each its own JavaScript world; the permission model holds in them too (engine document, "What story code could do in the engine"). `pool.js` keeps the `single-use` and `shared` modes, unused.
- **Its guards:** a kept worker idle for 2 minutes is ended (`IDLE_MS`); one that keeps using CPU while its player reads is ended (busy more than 20% of the time in three one-second checks in a row), since story code that got out of its page could otherwise burn the instance's CPU between clicks (tested with such stories: one burning about 85%, one stuck in an endless loop). A single spike is housekeeping: a first rule, more than 50 ms in one check, ended 19 healthy workers on one laptop core (51-99 ms each, at random moments) and 3-13% of clicks on `engine-test`, and was replaced the same day; each end is logged (`ended`: `idle`, `idleCpu`, `full` or `memory`) and counted in `/health`; one after a call that didn't end well (`time_limit`, `story_error`, `too_large`) and after 300 calls; at most `KEPT_MAX` (20 on Cloud Run) are kept, the least recently used idle one ended first. **The memory guard** (2026-12-18): whenever the engine holds more than `MEMORY_GUARD_MB` in all (1,400 MB of the instance's 2 GiB), the least recently used idle kept worker is ended too, one at a time, the next once the last has exited. A kept, idle worker holds about 70 MB with the small test story and about 100 MB with a story at the 512 KB limit (measured on a laptop: 20 kept workers of such a story held 2,120 MB, more than an instance has, and Cloud Run would have stopped it with every run on it). With the guard the engine held at most 1,470 MB and kept 16 workers of the small story or 11 of the big one, so the guard, not `KEPT_MAX`, sets how many players an instance keeps warm. One spare fresh worker is kept started for new runs; it starts after each call, which is why both engines run with CPU always on.
- **The same instance:** both engines run with Cloud Run's session affinity (`engine-test` since 2026-12-18, when it got a second instance); the backend keeps the cookie per run (with the control layer). A click that lands on another instance gets a fresh worker there: slower, never wrong.
- **Why it's worth it** (measured 2026-12-17): on one laptop core 5.4 clicks per second instead of 1.3; on `engine-test` after the deploy 2.7-3.15 instead of 0.6, one player's click 0.31 s instead of 1.61 s as the caller sees it (the engine's 0.22 s instead of 1.52 s), kept workers playing 413 of 420 calls (see "Capacity").
- **Why two engines all the same:** a worker is a thread in the same process as the other clicks of that moment, and Node treats neither worker threads nor its permission model as a defence against harmful code. The wall between Cloud Run services is the strong one, so unreviewed stories never run on the machines that serve players. And `engine-test` stays capped, at two instances since 2026-12-18 (one before): a story that burns its 3 seconds on every click slows only the testers' queue and can't make `engine-live` start instances we pay for.
- **Limits:** Node's permission model (no child processes, no files beyond its own), a time limit per click and a memory limit.
  - **The time limit** (decided 2026-12-18) is 3 seconds of the story's own CPU time, which a busy instance doesn't stretch, and 10 seconds in all as a backstop.
  - Before, it was 2 seconds of wall time, and that ended two calls of a small story on a busy `engine-live` instance (see "Capacity").

## Settings

`scripts/deploy_engines.sh` (`rav run gcp_engine_deploy`) does all of it: runs the engine tests, builds and pushes the image, deploys both engines, gives the main service the invoker role, and checks. The checks are both engines answering `/health` with a login and refusing without one, their service account and network settings, and the outbound check job `engine-egress-check`. `--check` runs only the checks. The private network and `engine-sa` are set up once with `scripts/setup_engine_network.sh` (`SETUP.md`, "Story engines: private network and service account").

```bash
# Instances for the service (--min/--max, as the console shows them) and the revision
# (--min-instances/--max-instances) alike: where both are set, Cloud Run takes the lower maximum.
# Unreviewed stories: at most two instances (decided 2026-12-18; one before)
gcloud run deploy engine-test --image <engine image> --region europe-west1 \
  --service-account engine-sa@thewudlands.iam.gserviceaccount.com \
  --no-allow-unauthenticated --min 0 --max 2 --min-instances 0 --max-instances 2 \
  --cpu 1 --memory 2Gi --set-env-vars WORKER_MODE=per-run,KEPT_MAX=20,MEMORY_GUARD_MB=1400 --no-cpu-throttling --session-affinity \
  --concurrency 4 --timeout 30 \
  --network engine-net --subnet engine-subnet --network-tags engine --vpc-egress all-traffic

# Live stories: 0 to 5 instances (decided 2026-12-18; raise as players come)
# --min 0 until players buy runs; then 1, so nobody waits for a cold start
gcloud run deploy engine-live --image <engine image> --region europe-west1 \
  --service-account engine-sa@thewudlands.iam.gserviceaccount.com \
  --no-allow-unauthenticated --min 0 --max 5 --min-instances 0 --max-instances 5 \
  --cpu 1 --memory 2Gi --set-env-vars WORKER_MODE=per-run,KEPT_MAX=20,MEMORY_GUARD_MB=1400 --no-cpu-throttling --session-affinity \
  --concurrency 4 --timeout 30 \
  --network engine-net --subnet engine-subnet --network-tags engine --vpc-egress all-traffic

# Only the main service may call the engines
for svc in engine-test engine-live; do
  gcloud run services add-iam-policy-binding $svc --region europe-west1 \
    --member serviceAccount:cloud-run-firestore-sa@thewudlands.iam.gserviceaccount.com \
    --role roles/run.invoker
done
```

`engine-live` ran shared workers at 2 vCPU with CPU only during requests until the decision of 2026-12-06. **What an instance costs** (Cloud Run's pricing page, checked 2026-12-18; europe-west1 is Tier 1): with CPU always on, Cloud Run bills an instance for every second from its start until it stops (at least a minute), at one rate whether it works or waits: $0.000018 per vCPU-second and $0.000002 per GiB-second. For 1 vCPU and 2 GiB that is about $0.08 an hour, or $57 a month for an instance that never stops ($47 the CPU, $10 the memory); Cloud Run's free tier takes about $5 a month off the whole bill. With CPU only during requests, a waiting minimum instance would cost about $19 a month at the idle rate ($0.0000025 per vCPU-second and per GiB-second), but the engine needs its CPU between calls (above). With no minimum (since 2026-12-18) a quiet engine costs nothing: an instance stays up to 15 minutes after its last call in case more come, and that time is billed too, so a 20-minute test costs about 5 cents. Steps (2026-12-06): no minimum until players buy runs; then 1 (about $57 a month, so nobody waits for a start), which about 850 paid runs a month cover (the platform keeps 20% of $1 for 3 runs). Extra instances at busy times cost only while they are up: all five at once about $0.40 an hour.

**At most 4 requests per instance, 30 s per request** (2026-11-23). An instance runs one click per vCPU at a time and queues the rest; the time limit only starts when a worker takes the click. With Cloud Run's defaults (40 requests, 300 s) a burst waited in one instance instead of Cloud Run starting more. Now `engine-live` spreads a burst over more instances. **Cloud Run holds calls instead of refusing them at once** (measured 2026-12-18, see "Capacity"; Cloud Run's documentation on concurrency and autoscaling). It sends an instance whose CPU is busy fewer calls than its 4 places, and each second above 90% CPU takes a place away. It wants another instance once the CPU passes 60%. A call no instance takes waits in its queue up to 10 seconds (or 3.5 times an instance's start-up time, if longer) and then gets 429. So `engine-test`, then capped at one instance, kept testers waiting up to 10 s while its CPU was busy, and refused some while the engine itself still had room. With its second instance (2026-12-18) held calls wait for that one's start instead, until both are busy. A crowd starting tales at once keeps it busy for about 40 s (see "Capacity"). `engine-live` starts another instance instead, and the held calls wait for its start (about 2 s). Many refusals come at once, not after the 10 s, so a retry a second later often meets the same busy instance. The control layer therefore waits up to 15 s for an engine's answer and tries a refused call once more after a few seconds. Only then does it show the tester "the test engine is busy, try again in a moment" (proposed 2026-12-18).

Optional on top: `--ingress internal` on both engines, which needs `serverless-wudlands` to send its outgoing traffic through a VPC. The engines' missing internet access is enforced by the platform, because Node's permission model can't block the network: all their outgoing traffic goes into the private network `engine-net`, which has no route out (its default route to the internet is deleted, 2026-11-23), a firewall rule denying everything, and a DNS policy that answers no name lookups, so not even a lookup of `<data>.attacker.example` can carry data out (logged, so a story trying it shows up). How to set it up, the service account without roles, and how to check it: `SETUP.md`, "Story engines: private network and service account".

## Capacity (measured on engine-test 2026-12-17 and 18, engine-live estimated from it)

Measured on a laptop on 2026-11-19 with the prototype, and again on 2026-11-22 with the engine: about 175 ms per call in one worker, 190 ms through shared workers, and 520 ms through single-use workers, so starting a fresh worker costs about 0.35 s. Measured on Cloud Run after the first deploy: a step took 0.55-0.63 s on `engine-live` (then shared), and 1.3-1.9 s on `engine-test` before the next fresh worker started between calls with CPU always on; not measured since that change. Every call logs its duration (`engine`, `call`, `status`, `ms`) in Cloud Run's logs. An active player clicks about every 20 seconds. Node uses one core, so one worker per vCPU.

| | `engine-live` | `engine-test` |
|---|---|---|
| Workers | One per run, kept between its clicks (from 2026-12-17; a fresh one per click before, which the first measurements below were made with) | the same |
| Memory per worker | A kept worker about 70 MB between clicks with the small test story, about 100 MB with a story at the 512 KB limit (measured on a laptop 2026-12-18), more during a click. The memory guard (1,400 MB in all) keeps about 16 workers of a light story warm, 11 of a big one | the same |
| Time per click | One worker per run: the engine's 0.22-0.26 s (p50), 0.31 s as the caller sees it with one player; with 4 to 20 players reading 8 s between clicks the engine's 0.23-0.31 s (p50, the most 1.72 s). A start about 1.6 s: its fresh worker's start and the first scene. Before, with a fresh worker per click, about 1.6 s per click | the same (measured) |
| One instance | 1 vCPU, 2 GiB: about 3 clicks/s (measured on `engine-test`). A reading player takes about 3% of its CPU at a click every 8 s. Cloud Run starts another instance once the CPU passes 60%: at about 18 players clicking every 8 s. Reading every 20 s, memory is the limit before the CPU: the memory guard keeps the workers of about 16 players on a light story, 11 on a story at the 512 KB limit; more players there get fresh workers, which cost about six clicks each, and that CPU makes Cloud Run start another instance. A crowd starting tales at once fills it sooner: a start costs about six clicks | 1 vCPU, 2 GiB: about 3 clicks/s whatever the number of testers (measured). 16 testers reading at the same moment use about half its CPU, with nearly every click going straight through. 20 use about 60%, and Cloud Run holds or refuses 6-14% of their calls. A crowd starting at once keeps it busy for about 40 s, while Cloud Run holds calls up to 10 s and refuses some (429; see "Engines"). 8 testers clicking flat out each wait about 1.8 s (p50) |
| Scaling | Up to 5 instances (decided 2026-12-18 for about the next year, while onboarding and advertising bring players slowly; raised when they come), about 80 players at the same moment reading about 20 s per click on a story as light as the test's, about 55 on stories at the 512 KB limit (the workers an instance keeps warm, 2026-12-18; 4 GiB per instance, about $10 a month more for each instance while it runs, would keep 20 of either). The tests' edge was 45 players clicking every 8 s, like about 110 such readers; heavier stories or faster clicking mean fewer. 45 players in tales at once means about 500 or more players with heroes (estimated 2026-12-18), so 5 is enough for half a year to a year (`serverless-wudlands`: 1 to 5 instances of 40 requests since 2026-12-18, set by `rav run gcp_deploy`; before, 2 of 10 from the console, where a page load's burst of files started another instance and its first file waited 10-20 s) | At most two instances (one until 2026-12-18) |

The Cloud Run step times include the network from the laptop and may include building the story page for a first call, so the true engine time per click is somewhere between the two figures. Measured under load on 2026-12-17 and 18 (below): many steps on a cached page, with `scripts/measure_engine.mjs` reading the `ms` field of the log; it prints the time per click as the caller and the engine see it, and the players one instance carries. `rav run gcp_engine_measure`: 4 to 20 players reading about 8 s between clicks on `engine-test`, arriving about 6 s apart (`--stagger 0` for a crowd starting at once). `rav run gcp_engine_measure_live`: 45 players on `engine-live` clicking every 8 s, each keeping Cloud Run's session affinity cookie as the control layer will (`--pause 20` for a real reading pace). `rav run gcp_engine_measure_flat`: rising levels clicking flat out. A stack adds no engine cost: only the top frame runs, and a parked frame is about 2 KB of saved state in the session document. Memory with large stories was measured on 2026-12-18 (see "Engines", the memory guard).

**Measured 2026-12-17** with `rav run gcp_engine_measure_flat` (then the default) on `engine-test` (1 vCPU, a fresh worker per click), 1, 2, 4 and 8 players clicking a small looping story flat out, 30 clicks each: 0.59-0.63 clicks per second at every level; the time per click as the caller saw it 1.6 s with one player (p50; p90 1.7 s), 3.3 s with two, 6.5 s with four and 11.2 s with eight (7 calls of 217 turned away, 429); the engine's own `ms` stayed at 1.5-1.6 s (p50; the highest 2.06 s). A cold start with the page built took 1.7 s. So a click costs about 1.6 vCPU-seconds, more than the 1 estimated. Not yet known: the engine's `ms` includes waiting for the fresh worker to start, which clicking flat out leaves no time for between clicks, while a reading player does; and the 2 s limit counts only the story's own work, not the worker's start. **With players reading about 8 s between clicks** (`--pause 8`, the same day): one player's click took 0.78 s as the caller saw it (p50, the most 0.91 s), 0.63 s of it the engine's; with four players (about 0.5 clicks per second, near the 0.6 an instance manages) most clicks still took 0.8 s, but one in ten took over 2.2 s (the most 3.1 s; the engine's p90 1.56 s, the most 2.92 s), when clicks of two players met: the second waits while the next fresh worker starts. No click reached the 2 s limit, which starts only once the worker is ready. So a click costs an instance about 1.5 vCPU-seconds: about 0.6 s for the click itself and about 0.9 s for starting the next fresh worker; one instance serves about 3-4 reading players with nearly every click under a second, and is full at about 6. **Node's compile cache, tried on a laptop the same day** (under the permission model, as deployed): a fresh worker was ready in about 240 ms instead of 310, the click itself unchanged at about 310 ms, so a click cost about 550 ms instead of 620 (11% less), and a reading player would notice nothing (the start happens while they read). Under the permission model Node uses the cache only when the engine may write to its folder, so it is safe only with the folder read-only by ownership (root's, the engine running as `node`), checked at every start; not adopted. **A worker kept warm** played the same click in about 150 ms (a fresh worker's click is twice as slow, on top of its start): a worker per run would give an instance about four times the clicks (see "Engines"). Next: log the wait and the story's work apart; raise the time limit to 5 s (proposed 2026-12-17; decided instead on 2026-12-18: 3 s of the story's own CPU time, 10 s in all).

**After the deploy of one worker per run** (`engine-test`, the same day, flat out, 30 clicks per player): 3.12 clicks per second with one player, 3.15 with two, 2.82 with four, 2.74 with eight (instead of about 0.6); the time per click as the caller saw it 0.31 s with one player (p50; p90 0.41 s), 0.51 s with two, 1.02 s with four, 1.84 s with eight (6 calls of 216 turned away, 429); the engine's own click 0.22-0.26 s at every level (p50; the most 1.49 s, a fresh worker or a busy moment). Kept workers played 30 of 30, 60 of 60, 117 of 120 and 206 of 210 calls: the rest were players' first calls or a second call while the player's worker was busy. A cold start with the page built took 1.9 s. So a click costs about 0.3 vCPU-seconds instead of about 1.5. **The first reading test** (4, 8, 16 and 20 players reading about 8 s) didn't measure what its levels said: all players started at the same moment, the instance turned most starts away, and the script neither retried nor counted them, so only 4, 6, 6 and 7 players played (fixed the same day: starts spread over the first pause and tried again, a "played" column). With those players a click took 0.40-0.45 s (p50), about 1 s at p90, the engine's own click about 0.3 s; 3-13% of clicks got a fresh worker, which the CPU guard's first rule caused (see "Engines").

**The reading test again, three times** (2026-12-18). The new guard was deployed, and starts were spread over the first 8 s and tried again. 4, 8, 16 and 20 players read about 8 s between clicks, 10 clicks each. Kept workers played every click: the guard ended none.

- **The engine:** its own time per click was 0.23-0.31 s (p50); the slowest took 1.72 s.
- **As the caller saw it:**
  - 4 players: 0.32-0.35 s (p50), every click under 1 s.
  - 8 players: 0.35-0.36 s (p50). One click in 80 took 4.5-4.7 s each time.
  - 16 players: 0.40-0.51 s (p50). One click in ten took over 1.1-3 s, and the slowest 9-11 s.
  - 20 players: 0.45-0.65 s (p50). One click in ten took over 3.9-5.2 s, and the slowest 10.4-11.6 s.
- **Refused (429):**
  - Cloud Run refused 4-7 starts and 0-5 clicks at 16 players, and 11-16 starts and 10-21 clicks at 20.
  - Each refused call was tried twice more, a second apart. In the third run that wasn't enough: one player at 16 and two at 20 never started, and one at each of those levels stopped after a click was refused three times.
  - The script counted only the refused clicks then; it now counts the starts too.
- **The waits were in front of the engine, not in it:**
  - Cloud Run's request log gives the same times as the engine's own (the slowest 1.73 s).
  - Its refusals say "aborted after waiting too long for an available instance". About 40% came after holding the call 10-11 s, and 60% at once.
  - At most refusals the engine had one or two calls in hand, never four.
  - This fits Cloud Run's adaptive concurrency as its documentation describes it (see "Engines", 4 requests per instance). Replaying it on the engine's log, the calls that waited were those that arrived while the instance was at its lowered limit: 136 of 143 held calls and 65 of 80 refusals. Nine in ten of the calls that went straight in arrived below it.
- **What overwhelms an instance is a crowd starting at once, not reading players:**
  - Nearly all waits and refusals came in the first 40 seconds of a level, while every player started. The engine was 77-99% busy then (16 and 20 players).
  - A start costs the engine about 1.6 s, as much as six clicks (p50: 0.9 s until its fresh worker is ready, 0.7 s for the first scene).
  - Afterwards the engine was 11-13%, 25-26%, 45-52% and 55-64% busy at the four levels, about 3% of the CPU per reading player.
  - From then on calls went straight in, except at 20 players, where Cloud Run still held or refused 6-14% of them.
- **A higher limit than 4 wouldn't help.** The replay drives it down to one from 10, 20 or 80 alike, since it rises again only once the instance reaches it.
- **What one instance carries:** about 16 reading players in steady play. A crowd starting at once makes Cloud Run hold and refuse calls for about 40 s.
- **Close to the time limit:** under load the longest call played 1.70 s. The 2 s limit then counted wall time, so on a busy instance it could end an innocent story's run in `LastResort`.

**45 players on `engine-live`** (2026-12-18, `rav run gcp_engine_measure_live`): they arrived about 3 s apart and read about 8 s between clicks, 30 clicks each. `engine-live` was set to 1 to 5 instances in the console (service level), 4 requests per instance, session affinity on.

- **Instances:** Cloud Run started 5 more beside the warm one in the first minute, while players arrived (each start costs about 1.6 s of CPU). One of them, beyond the limit of 5, took only two calls.
- **Steady play was clean.** Once all 45 played (09:45-09:47 UTC):
  - clicks took 0.25-0.30 s (p50) and under 0.8 s at p90; the slowest 1.8 s;
  - no call waited in Cloud Run's queue, and nearly every click found its kept worker;
  - the instances were 14-40% busy, so three would have carried them.
- **The arrival was rough.** For about two minutes the instances were 43-79% busy, 71 calls were held, and clicks took up to 1.75 s at p90. 227 clicks (18% of all) found no kept worker.
- **Why the arrival fed on itself:**
  - Cloud Run breaks session affinity when an instance's CPU is at its maximum or the instance is at its concurrency limit (its documentation).
  - The click then goes to another instance and needs a fresh worker there: about 1.3 s instead of 0.3, and about 1.5 s of CPU. The old worker stays kept until it idles out.
  - The instances filled up to their 20 kept workers and ended 170 of them early (`full`), mostly in those two minutes, and those runs then needed fresh workers too.
  - This went on until the arrivals stopped.
- **Two calls hit the 2 s limit,** on an instance 35 s old that was busy starting fresh workers: a start after waiting 2.4 s, and a click after 3 s.
  - Our small story, so the limit ended two innocent runs: one player never started and one stopped. For players these would be `LastResort` runs.
  - The limit then counted wall time. Node 22 measures a worker's own CPU time (`worker.cpuUsage()`), which a busy instance doesn't stretch. So the limit became 3 s of that, with 10 s in all as a backstop (decided the same day; the log line has the call's `cpu` since).
- **Every call was answered** (no 429).
- **Log noise:** Node logs a SecurityWarning for every fresh worker (`--allow-worker`), two lines each: 566 of the run's 3,543 log lines.

**45 players on `engine-live` again** (2026-12-18, after the deploy of the CPU-time limit, the same settings and test):

- **No call hit the time limit,** with the instances 81-96% busy. The most CPU a call used was 0.79 s (a click on a fresh worker; a start 0.74 s, a click on a kept worker 0.58 s).
- **But the run stayed in the arrival's churn until players began to finish.** In steady play, against the first run under the same load:

  | Steady play | First run | This run |
  |---|---|---|
  | Busy per instance | 20-34% | 81-96% |
  | Clicks on a fresh worker | 0-6% | 50-68% |
  | Click time, p50 / p90 | under 0.3 / 0.8 s | 0.96 / 4.5 s |
  | Refused calls | 0 | 12 |

- **Why:**
  - Cloud Run breaks session affinity when an instance's CPU is at its maximum. The instances were never at their 4 calls: 0% of the time.
  - A moved click needs a fresh worker, about 1.2 s of CPU instead of 0.2, which keeps the CPU at its maximum.
  - So the same load has two steady states. The first run left the churn once everyone had arrived; this one didn't. It began with one instance for 40 s, while the first run had five within a minute.
  - With 5 instances at most, Cloud Run couldn't add more to break out.
- **So at this load,** 5 instances of 1 vCPU are at their edge. That is 45 players clicking every 8 s, about 110 who read 20 s per click.
  - A higher limit than 4 calls wouldn't help, since it was never reached.
  - What would help: more instances allowed (10), or 2 vCPU each, so a busy moment doesn't max out the CPU.

**45 players at a real reading pace on `engine-live`** (2026-12-18, `--pause 20 --stagger 3 --levels 45 --clicks 30`, 1 to 5 instances): clean.

- **Every call answered:** all 45 played and every click was answered, none refused.
- **Click times:** after the starts 0.52 s (p50) and 0.90 s at p90, the slowest 2.1 s.
- **Kept workers:** 95% of clicks found theirs. The fresh ones came while players arrived and Cloud Run started 4 instances (51 of the 69). Afterwards 1-6 a minute.
- **Load:** the instances were at most 28% busy, so the churn of the 8 s runs never began. The most CPU a call used was 0.79 s.
- **A worker that waits 20 s does more work on its next click:**
  - At this pace a kept worker's click used 250 ms of CPU (p50) and took 0.44 s.
  - In the calm part of the 8 s run it was 160 ms and 0.24 s.
  - Not measured further: possibly V8 dropping compiled code of functions unused for a while. To look into if clicks need to get faster.

Next:
1. ~~The time limit~~ (2026-12-18: 3 s of the story's own CPU time, 10 s in all; the most a call used under load was 0.79 s).
2. ~~45 players at a real reading pace~~ (clean, see above). Then, as players come, one change at a time and measured: more instances allowed, 4 GiB per instance (once the memory guard ends kept workers often: `ended: memory` in the log), or 2 vCPU per instance.
3. Before an advertising campaign or a big story's launch, raise `LIVE_MAX` in `scripts/deploy_engines.sh` for those days (recommended). Crowds arriving at once strain the engine most: they caused the second run's churn.

## Open decisions

| Question | Options |
|---|---|
| Story stack rules | See the table under "The story stack" |
| How a story is marked as a side story | A story setting (such as `$meta_kind`), with the environments it fits; its chance set by the platform at approval |
| Skill check and fight commands | For the checks, worked out 2026-12-21 (see "Skill checks"): the first soul adventure and how an ending names the status a hero comes back with (see "Dead is never the end"; needed before checks go live), what a player sees on coming back to a check already tried, and the numbers after the first test runs. For the fights: their syntax and odds; the predefined tags; the editor placeholders. Decided 2026-12-18, built right after test runs: **one hero takes a check for the party**: only they must pass, and the others then follow more easily (the story tells how). **The player picks who, in the scene, before clicking the check's button** (such as "Jump check: hard"): someone is always picked, at first the lead, then the last one chosen, and the player can change it there. Open whether the settings menu still needs "who takes the checks" |
| Radio look for `<<pick_member>>` | Radio buttons with the names plus a go-on button, for a pick that sits next to other choices in the scene (such as "use the rope"); only buttons until then. `<<pick_member>>` comes with the checks (decided 2026-12-18): with it the author lets only one character go on to the next scene, the one the player picks. Open whether the others then wait outside the story (left out of `$char` until the party meets again) or stay in its party, with only `$picked` acting |
| The undead (`vampire`, `undead`) | How a character is turned: only Python, through a predefined consequence tag or a story setting such as "here the dying rise as vampires", never story code. Whether it can be undone. Special rules for the undead (healing, Soul, light), later |
| Entry rules beyond the life state | Whether the may-enter and may-not-enter lists also take races, race groups, professions or birthsigns (such as a story only for dwarves) |
| Scene timers set by stories | Their syntax and limits (longest wait per scene and per story), or only Python-set waits at first |
| The camp after `LastResort` | The engine failed, not the player: Leave with the camp open, as after any ending (recommended), or the whole camp kept for the next run |
| Left-behind items | The chance per stack or item, how it drops with time, how long they are kept at most |
| Story memory | The size limit per story |
| Foraging in a story | Which raw materials a scene's environment offers (a table from environment to raw families), and whether a party forages together (each member from its own soul-slot pool) |
| Carts in tight places | Mounts follow the party everywhere (decided 2026-12-17: they are fantasy creatures, a saddlepack goes where its mount goes), and so do companions. Only the cart is open: where it can't follow (climbing, caves, a dungeon's stairs), its load shouldn't count as carried or take finds. To decide later; until then the cart follows too. One function, "what the party carries in this scene", decides it for story checks and finds, so a later rule changes only that function (an idea: a table per environment in a data file, a mine with rails letting it follow; worked out per scene with no tracking, the cart back at the next scene where it can follow; a scene's environment from what reviewers set or a scene tag). A cart pulled by hand takes both hands: what that means in a fight belongs to the fight rules |
| Water creatures | The aquatic companions (crab, otter, octopus, selkie, siren, water elemental) and mounts (giant turtle, hippocampus, giant shark, kraken, sea serpent, leviathan) belong in water. Some could walk with the party (crab, otter, turtle, selkie), others can't leave the water (shark, kraken, leviathan): on land they would wait with what they carry (a water mount's saddlepack) and be back at the next water scene, and in water scenes they may be the party's way across. To decide later (which family goes where, maybe per creature in a data file); until then they follow like the others. The same function as for carts decides it |
| Spells in the settings panel | Which spells, who may speak them (Soul attributes, professions), what they cost, when they count (from the next scene, like the other settings, or at once), and how a story can react to one |
| Several wallets in one adventure | Later: for now one wallet plays all characters of an adventure. Then it needs invitations, access for every member, a rule for who pays (and who picks a new lead when the lead falls), and polling; recommended: the lead chooses for the group |
| Beta testers | None, or a list of wallets per story with effect-free test runs |
| Payments | DOT first (decided 2026-12-17), WUD later. The hope is the new Polkadot app, where a run can cost $1 in a stablecoin; what works depends on which payments work inside wallets (there were problems lately). With DOT: a dollar quote that holds for a few minutes, and whether authors are owed DOT or dollars |
| The ledger copy | What is copied from Firestore to the Polkadot ledger (revenue, player progress), how often, and in what form |
| Revenue shares | What the NFT is: one per story, held by the author? Shares for co-authors and artists, fixed at submit? Tradeable fractions? The Polkadot SDK has an NFT fractionalisation pallet (`pallet-nft-fractionalization`: lock an NFT, mint shares, burn all shares to get it back); not checked whether Asset Hub runs it. Legal: revenue-paying fractions may count as a financial product (in the EU, MiCA recital 11 on fractional NFTs, from memory) - get legal advice first; splits fixed at submit and paid by the platform are the simpler start |
| Covers as printed booklets | One platform frame (spine, paper, title band) over the writer's picture, like the Library's drawn placeholder; AI-made covers later at most (cost, review of every picture, rights and labelling, one style); who paints: writers, the platform, or artists paid from the revenue share |

## Order of work

1. ~~Seal the editor's story runs~~, ~~**Save review** for reviewers~~ and ~~the story check with the stored test party~~ (2026-11-20); ~~close the check's gaps found against the real SugarCube, re-check review copies, seal the frame from the network, gate the adventure API~~ (2026-11-21).
2. Before the engine: ~~the story check's label rule for radio buttons and checkboxes~~ (2026-11-21), ~~the step graph built from the story check~~ (2026-11-22, `story_rules.macro_exits`: every way on a scene's commands write; per label once the control layer checks clicks by label), and ~~the engine API contract~~ (drafted 2026-11-22 in the engine document). Then ~~the engine with its shims, both worker modes, the limits and the image~~ (2026-11-22, `twinejs-integrated/engine/`, `npm test`), ~~deploy `engine-test` and `engine-live` with the private network and the outbound check~~ (2026-11-22, `scripts/deploy_engines.sh`); ~~measure the time per click on Cloud Run under load~~ (2026-12-17 and 18, see "Capacity": 45 players at a real reading pace run cleanly on `engine-live`'s 5 instances).
3. Test runs from `twine_review` with `TestCharacters`, no effects, and the **Play on server** link in the submit status (decided 2026-12-17; the engines measured and the last open points settled on 2026-12-18), so authors see how their story really looks: ~~the engine's memory guard, the engine client and the backend~~ (2026-12-18), ~~then the tale page and the links~~ (2026-12-19). The quests go on once a real story runs in a test run.
4. Skill checks with the pick of who takes them, and `<<pick_member>>` (the same pick, for a scene only one character goes on to), in Python with their story commands and editor placeholders: right after test runs, so authors can try them on the server (moved ahead of the tale page for players on 2026-12-18; see "Open decisions").
5. The tale page for players on `engine-live`, replacing today's step API, with the Tales view and the muster (see "Choosing a tale and the party"), the settings menu with Run away and Break the thread, a list of live stories with their `LastResort` counts for reviewers, the Break the thread log, and the camp opened only by the control layer (`camp` scene tags); then lift the gate.
6. Consequence tags (injuries) and fights in Python, with their story commands and editor placeholders; fights as stack frames.
7. Side stories as stack frames.
8. Scene timers, leaving an adventure with the field camp open and story memory; then foraging in adventures and the travel adventure.
9. Birth sign charges, one per adventure, and the next level after a revival or a regained soul (see "When characters die").
10. The sky of souls: ~~the star file, the sky, openings, gifts and quest stars~~ (2026-12-03 to 12-11); real stars come with players starting adventures (step 5), gold and silver with the ending records, red with death in adventures. What a gift gives is still open (see "Gifts of the sky").
