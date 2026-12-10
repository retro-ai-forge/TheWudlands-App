# Quests: agenda for discussion

Draft, 2026-12-10. What is decided so far is in section 8. Built: quests 1-23 (16-23 on 2026-12-11; three sets of 8, 8 and 7, decision 13), the Handbook move, `$meta_quest` (decision 4). Players see tutorials as quests; the Handbook's six reference levels are at the end of Creator Tools. The quests in order: section 4, "All quests".

## 1. What was checked

- **Editor:** our Twine fork (`twinejs-integrated`) is Twine **2.12.1**; its own reference ships with it in `twinejs-integrated/docs/en` (the exact version). Story format: **SugarCube 2.37.3**, the only one a story may use.
- **Our editor differs from stock Twine:**
  - The Library screen's tabs are **Story · Library · Build · View · Twine**; inside a story **Passage · Story · Build · Twine** (plus zoom and undo pinned on the right). "Story" means different things on the two screens.
  - Added: **Images** and **Hotspot** in the scene window, the **Debug** toggle (off by default; when on, Test runs SugarCube in debug mode and outlines hotspots), **Run here** (Twine's *Test From Here*, renamed so it fits one line in the scene window; kept), the **Quest check** in the tutorial editor.
  - Removed: adding story formats.
  - A new scene is **Tall** (100 × 200); scene cards show the scene's first picture as a thumbnail.
- **Our rules:** `docs/STORY-RULES.md` accepts a subset of SugarCube; the Handbook (`app/create/tutorial/page.tsx`), the starter template, `ARCHITECTURE.md` "Order of work".
- **SugarCube 2.37.3 docs, Twine release notes, outside tutorials:** see section 9 (research notes).

## 2. Findings that shape the plan

1. **A tab-by-tab tour spends stars on buttons that don't matter here.** Publish to File (stories go out by Submit), Story Formats (locked to SugarCube 2.37.3), Story JavaScript (makes a story wait), Archive (only the browser's copy; logged-in stories are in the cloud). The useful buttons are best learnt doing something with them.
2. **Two of your topics wait for features that aren't built:** test runs on the server with the test party (Order of work step 3) and `$keep_` story memory (step 7; the Handbook already says "coming soon"). Skill checks and "pick a member" (step 5) too. A star for something that does nothing yet teaches the wrong thing.
3. **A real submit is a costly lesson.** Each author has one free story; every submission is public in the Library's Days of Grace (`GET /twine-reviews` needs no login); the author can delete it only in the 7 days of grace, after that it waits for the reviewers; submitting needs a wallet (key accounts can't). So the quests submit for real only from quest 23 on, few of them, and each submit is deleted again (see Set 3). Your final quest (test play on the test engine) needs a real submit by design.
4. **"Tags" for a real story are `$meta_genres`** (1-5 from the Library's Story Tags). Twine's story and scene tags are never read for genres; they stay the writer's own (colours, clusters, sorting). The quests must keep the two apart.
5. **The story check doesn't catch a loop without a way out.** It needs one reachable ending and calls every dead end an ending, but 1→2→3→4→1 with no exit has no dead end, so it passes and keeps the player (Run away gets them out: never off for two scenes in a row). Fine since 2026-12-10 (decision 6): an endless ring is the writer's to tell.
6. **Players can't go back.** In Test, SugarCube's arrows step back and forth; in an adventure the server only moves forward. Back/forward is a testing tool only.
7. **Most help online is for Harlowe** (Twine's default format) **or older SugarCube**, and AI chats write `<<script>>`, `<<run>>`, `State.variables` or Harlowe's `(if:)`, which are refused or make a story wait here. The help quest must teach: name the version, give the rules, let the Quest check judge.
8. **The quest constellation has 15 stars** (`STAR_COUNT`) for all quests together. This agenda has about 25 available now.
9. **Quest stars feed the sky.** Claimed, they land in a hero's Uncharted region, whose starting set holds 14 stars: about 14 quests claimed by one hero open the region, and a filled figure is to bring a gift.
10. **The server can check more than it does today.** The editor syncs each scene's position, size and tags, the tag colours and the stylesheet. So "a scene set to Small", "a tag with a colour" or "the dungeon cluster lies below the castle" can be checked. Only browser-side things (F12, preferences, dragging a tab) stay "told".
11. **Big stories meet two limits.** The editor starts to lag at about 300-500 scenes, more from the number of lines on the map than from the scenes. And a story holds at most 512 KB with everything pasted in (`story_paste.py`): `PassageHeader`/`PassageFooter` and widgets count again in every scene they are pasted into. 450 scenes leave about 1.1 KB per scene. Twine has no way to group scenes.
12. **Only `[[...]]` draws a line on the story map**, also inside a button, link or `<<area>>` (our fork's `parse-links.ts` is Twine's). `<<goto>>`, random jumps and `[img[x][Scene]]` draw none, so the scenes a random jump reaches stand unconnected and must be placed by hand. SugarCube brings no editor extensions: no colouring of the code, no dashed lines for `<<include>>`.
13. **Advice online on clickable pictures doesn't apply.** It uses HTML `<map>` with pixel coordinates, which break when the picture scales; that HTML is refused here. Our `<<area>>` is the platform's own and places areas in shares of the picture, so they fit every width.

## 3. Proposed principles

- **One task per quest**, 3-6 steps, 10-15 minutes. Tabs and buttons only where a quest needs them; the rest stays unmentioned (decided 2026-12-10: no tab tour, no reference card per tab).
- **Teach only accepted forms** (`docs/STORY-RULES.md`). Anything else only as "don't".
- **A check reads only what its step teaches** (as today), on the saved story.
- **Every quest ends with something to try:** Test or Run here, and see it work.
- **One practice story** through Sets 1-2; Set 3 turns a story into a real one, from the starter template.

## 4. The track

Check kinds marked *new* need code in `backend/tutorials.py` (most reuse the story check's reading); "told" = the player's word.

### All quests

In play order. Sets 1-3 (Quests 1-23) need no wallet and check with the Quest check; from Set 4 on a wallet is needed (decision 13). A key account's heroes take at most 16 quest stars, Sets 1 and 2; the rest wait for a wallet.

| # | Set | Quest | Steps | Star | State |
|---|---|---|---|---|---|
| 1 | Easy Peasy | The Editor | Twine · Log In · Your First Story · Open Your Story · Rename a Scene · Add a Scene | Found the Way In | built |
| 2 | Easy Peasy | Export & Import | Export Your Story · Import Over It · Delete and Import | Subdued Imports | built |
| 3 | Easy Peasy | Finding Help | Twine's Own Help · SugarCube's Docs · Ask People · Ask an AI · Many Scenes at Once | Asked the Oracle | built |
| 4 | Easy Peasy | Scene Window | Write and Link · Five Ways to Write a Link · Tag a Scene · Small for Text · Rename | Shaped the Scenes | built |
| 5 | Easy Peasy | Choices | Three Ways On · Every Text Once · A Button That Sets a Value | Three Roads Taken | built |
| 6 | Easy Peasy | Playtesting | Test, Play, Run Here · Show a Value · The Debug Bar · Phone Width · Read It All | Saw Through the Player's Eyes | built |
| 7 | Easy Peasy | The Story Map | Move a Group · Go To and Zoom · Undo and Redo · Start Story Here · Delete a Scene | Drew the Map | built |
| 8 | Easy Peasy | Merging | A Fresh Story · Ways Meet Again · Remember the Way · Watch It Work | All Roads Met | built |
| 9 | Storyteller | Pictures | Upload a Picture · Show It in Start · The Card Shows It · A Picture as a Link · The Cover | Painted the Gate | built |
| 10 | Storyteller | Click a Picture | Draw an Area · Two Ways On · See the Outlines · On a Phone | Opened the Picture | built |
| 11 | Storyteller | The Story Tab | Your Own Look · Side by Side · Story Details · Find and Replace · No JavaScript | Dressed the Story | built |
| 12 | Storyteller | Text and Width | Font Size · Flush to the Edge · Your Own Inset · New Lines · Fancy CSS | Set the Type | built |
| 13 | Storyteller | Both Ways | Two Pairs · Remember, Don't Copy · Four Journeys | Crossed Paths | built |
| 14 | Storyteller | Round and Round | A Ring of Scenes · Count the Rounds · Out or Never | Walked the Ring | built |
| 15 | Storyteller | Dice and Danger | Roll the Dice · Roll on a Click · Fate Decides · Harder Each Time | Rolled the Bones | built |
| 16 | Storyteller | Pick and Choose | Radio Buttons · A Checkbox · Drop-Down and Cycle · Read the Pick | Weighed the Options | built |
| 17 | Ready for Wudlands | A New Version | Duplicate It · Change the Copy · Tag the Versions · Filter by Tag | Kept the Old Tale | built |
| 18 | Ready for Wudlands | A Real Story | The Starter Template · Title and Teaser · Your Genres · Practice Only · The Cover · Every Value Right | Set the First Stone | built |
| 19 | Ready for Wudlands | Endings | A Named Success · A Named Failure · List Them · Running Away · The Endings Check | Knew How It Ends | built |
| 20 | Ready for Wudlands | The Test Party | One Hero · A Party · A Hero's Legend | Gathered the Party | built |
| 21 | Ready for Wudlands | Write Once | A Part to Include · Header or Footer · Your Own Widget | Wrote It Once | built |
| 22 | Ready for Wudlands | The Full Check | Nothing Refused · Nothing Waits | Passed the Gate | built |
| 23 | Ready for Wudlands | Key to Wallet | Your Key's Words · Signed In by Wallet | Took the Key Along | built |
| 24 | Set 4 (wallet) | Submit and take back | Submit a practice story · find it in the Days of Grace · submit again · delete it | - | planned |
| 25 | Set 4 (wallet) | Clusters on the map | tags · colours · name prefixes · sizes as a key | - | planned |
| 26 | Set 4 (wallet) | Patterns for big stories | one template per pattern | - | planned |
| 27 | Set 4 (wallet) | Finding your way in 400 scenes | Go To · Find · Details · Run here in a cluster | - | planned |
| 28 | Set 5 | Test run on the server | | - | waits for Order of work step 3 |
| 29 | Set 5 | Story memory: `$keep_` | | - | waits for step 7 |
| 30 | Set 5 | Checks, picking a member, fights | | - | waits for step 5 |

### Set 1 - Easy Peasy: the editor (8: Quests 1-8)

Editor skills and story craft alternate.

| # | Quest | Steps | Tab / part | Check |
|---|---|---|---|---|
| 1 | The Editor (exists) | + New, open, rename a scene, add a scene | Library: Story | exists |
| 2 | Export & Import (exists) | export Twee, import over it, delete and import | Library: Library; Build: Export | exists |
| 3 | Where to find help (built 2026-12-10: Twine's Own Help, SugarCube's Docs, Ask People, Ask an AI with `public/downloads/wudlands-ai-prompt.txt`, Many Scenes at Once (export as Twee, paste the AI's scenes, import over); the Handbook stands in for the Story Rules until the writer tools are reworked) | Twine reference 2.12; SugarCube's docs, linked directly (https://www.motoslave.net/sugarcube/2/docs/ - from GitHub only via the project's website, easy to miss): they always describe the newest SugarCube, Wudlands runs 2.37.3, so after a newer release some of it may not work here (why the version matters); Story Rules (what Wudlands accepts); Telegram; the Twine forum (intfiction.org) and Discord; guides (manonamora's, updated for 2.37.3; the Cookbook is from 2021, partly outdated) - all teach full SugarCube, much of it refused here; ask an AI with our ready-made opening text, paste its answer into a scene, Quest check | - | told; the last step: the AI's scene passes the story check (*new*) |
| 4 | The scene window (built 2026-12-10: Write and Link `Start` -> `Cave`, Tag a Scene in a colour of one's own, Small for Text, Rename to `Dark Cave` - links follow; several windows in the rename step) | write and link (Twine makes the scene, and deletes it again with the link unless it has text, tags or another size); Tag (new tags get a colour since 2.11; change it); Size (Tall for picture scenes, Small for text scenes); Rename (links follow); several windows at once | scene window | *new* sceneTagged, sceneSize; linksFrom |
| 5 | Choices [1:n] (built 2026-12-10: Three Ways On from `Dark Cave`, Every Text Once - make two the same, read the check, fix it -, A Button That Sets a Value) | one scene, three ways on; a button that also sets a value; every text once | - | *new* fanOut (at least 3 ways) |
| 6 | Test like a player (built 2026-12-10: Test, Play, Run Here; Show a Value - `$torch` in `Tunnel`; The Debug Bar; Phone Width; Read It All - Proof) | Test, Play, Run here; Debug toggle and SugarCube's Debug Bar (bottom right): Watch a value change, Turn back to an earlier moment, jump to any scene (Passage + Play, new in 2.37); back and forth (players can't; going back runs a scene's code again); phone width (F12 device toolbar, or the Run here tab dragged out into a narrow window); Proof to read everything | Build; scene window: Run here, Debug | *new* valueShown (set in one scene, shown in another); the rest told |
| 7 | The story map (built 2026-12-10: Move a Group - `Start`, `Dark Cave`, `Tunnel` in a row; Go To and Zoom; Undo and Redo; Start Story Here; Delete a Scene - `Ledge`, its broken link, the start back) | select and move a group, Go To, zoom, undo and redo, Start Story Here vs Run here, delete | Passage tab, zoom, undo | *new* positions (three scenes in a row); told |
| 8 | Merging [n:1] (built 2026-12-10 as the user designed it: A Fresh Story; Ways Meet Again - `Start`'s three choices all lead on to `Camp`; Remember the Way - `$way` set on each way, an `<<if>>` in `Camp`; Watch It Work) | two ways meet again; a value remembers which way was taken; `<<if>>` after the meeting; watch it in the debug tools | - | *new* mergeWithMemory |

### Set 2 - Storyteller: pictures and shapes (8: Quests 9-16; Quest 17 moved to Set 3 on 2026-12-11)

| # | Quest | Steps | Tab / part | Check |
|---|---|---|---|---|
| 9 | Pictures (built 2026-12-10: Upload a Picture, Show It in Start, The Card Shows It - Tall or Large, A Picture as a Link to `Gate`, The Cover in StoryInit) | Images list (upload; sizes from Creator Tools), `[img[...]]`, the card's thumbnail (Tall), a picture as a link, the cover | scene window: Images | *new* imageUploaded, pictureShown, cardShows, pictureLink, coverSet |
| 10 | Click a Picture (built 2026-12-10: Draw an Area on `Gate`'s picture, Two Ways On - apart, See the Outlines, On a Phone) | Hotspot editor, `<<area>>`, Debug outlines, try it at phone width | scene window: Hotspot | *new* hotspots |
| 11 | The Story Tab (built 2026-12-10: Your Own Look - a colour or font for `.passage`, `--scene-gutter` told; Side by Side - two pictures in a styled `<div class>`; Story Details - no broken link; Find and Replace with Passage Tags, told; No JavaScript - empty) | Stylesheet: the scene's font and colours; the default look (pictures full width, text 20px in) and `--scene-gutter` 0-48px; two pictures side by side; Details (words, broken links); Find and Replace; Passage Tags; JavaScript: don't | Story (inside a story) | *new* ownLook, sideBySide, noBrokenLinks, noScript |
| 12 | Text and Width (added and built 2026-12-10 at the user's request: Font Size, Flush to the Edge - `--scene-gutter` 0, Your Own Inset - padding on a class a scene uses, New Lines told, Fancy CSS - `::first-letter`, capitals, letter spacing or a shadow) | text size, the platform's inset and one's own, line breaks and `<p>`, ornament | Story: Stylesheet | *new* fontSize, gutterZero, ownInset, fancyCss |
| 13 | Both Ways [n:m] (built 2026-12-10: Two Pairs - `Forest` and `Hills` both lead to `Ford` and `Tower`; Remember, Don't Copy - `$path` asked in both; Four Journeys, told) | two scenes that both lead to the same two; values instead of copies | - | *new* latticeFrom, latticeMemory |
| 14 | Round and Round (built 2026-12-10: A Ring of Scenes - `Hall`, `Stairs`, `Cellar` lead round; Count the Rounds - `$rounds` started in `Start` and counted up, or `visited()`, asked in an `<<if>>`; Out or Never, told - a way out after a few rounds, or an endless ring as the story itself (decision 6)) | 1→2→3→1; a `$` counter (`_` values vanish with the scene) or `visited()`; out after a few rounds, or never | - | *new* loopFrom, loopCounter |
| 15 | Dice and Danger (built 2026-12-10: Roll the Dice - `random(1, 6)` in a scene's text with an `<<if>>`; Roll on a Click - a button whose `<<if random(...)>>` picks between two `<<goto>>`s, the scenes made with + New since Twine draws no arrow and makes no scene for a `<<goto>>`; Fate Decides - `either()` with three scenes, or `"Door" + random(1, 5)`; Harder Each Time - `random(1, 6) gt $danger` with `$danger += 1`) | `either()`, `"P" + random()`, a roll with `<<if>>`; harder each round (a counter in the limit); a roll in the text vs in a button; the scenes a jump reaches get no lines on the map: place them together | - | *new* diceRoll, clickRoll, randomJump, dangerGrows |
| 16 | Choices from a list (built 2026-12-11 as Pick and Choose: Radio Buttons, A Checkbox, Drop-Down and Cycle, Read the Pick) | radio buttons, checkboxes, drop-downs, cycles, each in its `<label>`; every text once; read the pick later | - | *new* choiceInputs, pickRead |

### Set 3 - Ready for Wudlands (7: Quests 17-23 since 2026-12-11)

Quests 17-23 check with the Quest check (Quests 18-22 the full submit check, nothing stored). From Quest 24 on (Set 4, wallet needed - decision 13), the editor's button is **Submit** (decided 2026-12-10): a real submit, each one followed by deleting it again. A practice story says so itself: `<<set $meta_quest to true>>` in `StoryInit` (proposed 2026-12-10; taught in quest 18, where `StoryInit`'s `$meta_` values come in; missing means false). A quest finishes only when no story of the writer's with `$meta_quest` true is still waiting. Real stories never carry it, so a quest never touches them, and no button has to mark anything. What `$meta_quest` true does:

- **A mark in the Library:** "Quest" written diagonally across the cover's front (`StoryCover.tsx`), on a painted cover as on the drawn one - so quests can teach covers - translucent, so the painted title still reads; also on the card's back. The title stays the writer's.
- **Never live:** Approve refuses it.
- **Not the free story:** it doesn't count as the writer's one free story, and needs no `$meta_access` trick.
- **Never stuck:** it never reaches the reviewers. When its 7 days of grace end it is deleted by itself, swept when requests come in, like expired market offers. So the quest can always finish; it still asks the writer to delete it.
- **Forgotten in a real story:** the story shows the mark in the Days of Grace and can't be approved; set it to false and submit again.

The story check already accepts any `$meta_` value set in `StoryInit`; the server reads `$meta_quest` with the others (`_extract_storyinit_metadata`), as true or false only. A wallet is still needed to submit, practice stories too (decision 13), hence Quest 23. If the public mark proves too much, the Library can show `$meta_quest` stories to their author only.

| # | Quest | Steps | Check |
|---|---|---|---|
| 17 | A new version: Duplicate (built 2026-12-11 as A New Version: Duplicate It, Change the Copy, Tag the Versions - `v1`/`v2`, Filter by Tag told) | why: a live story is locked for good, so a new version goes out as a new story; Duplicate gives a new id and copies the pictures; the old story stays; story tags (yours, not genres) and the View tab's filter to keep versions apart (tabs: Library screen: Story, View) | *new* duplicated (a second story with the same scenes), versionChanged, storyTagged |
| 18 | A real story (built 2026-12-11: The Starter Template, Title and Teaser, Your Genres, Practice Only, The Cover, Every Value Right) | the starter template; `StoryInit`'s `$meta_` values: title, description, author, genres (1-5, not Twine tags), access (one free story per author), party size, weeks, tier, Run away; `$meta_quest` true (this story is practice; a real one leaves it out); the cover | that part of the submit check (*new* templateImported, metaText, metaGenres, questMarked, initValid; coverSet) |
| 19 | Endings (built 2026-12-11: A Named Success, A Named Failure, List Them, Running Away - Retreat leads on to 2 failures, The Endings Check) | `$isEnding` success or failure, with names; `$meta_endings`; `Retreat` (only failures; only the Run away button leads there); `LastResort` | the endings part of the submit check (*new* endingNamed, endingsListed, retreatStory, endingsValid) |
| 20 | Heroes and the test party (built 2026-12-11 as The Test Party: One Hero - Grimjaw to copy, `tutorials.json` `testHero` -, A Party, A Hero's Legend) | three steps, one party each (Test, Run here and Play show it, built 2026-12-10): **1. One hero:** a `TestCharacters` scene with one character (the quest gives one to copy; checked like character creation, problems listed when Test starts); `$char[0].name`, `$char[0].equipment.includes(...)` - `$char` first, `$lead` comes later (the user, 2026-12-10). **2. A party of 2-3:** `$meta_maxCharNum` in `StoryInit`; the leader first; `$char.length`, `$char[1]`, `<<for _i, _c range $char>>`; then `$lead`, the short name for the leader (`$char[0]`). **3. One hero with Legend:** back to one character, now with Legend values (whole numbers 0-100, one side per pair); a scene that reads them (`<<if $lead.mercy gt 20>>`) and changes them (`+=`/`-=`, at most 2 pairs, 10 points); the change carries to the next scene, other writes don't; why a real run moves the numbers less | *new* testParty per step: 1 character / 2-3 characters / 1 character with a Legend value above 0, plus a scene that reads `$char[0]` (step 1), loops over `$char` and reads `$lead` (step 2), reads and changes a Legend value (step 3) |
| 21 | Write once (built 2026-12-11 as Write Once: A Part to Include, Header or Footer, Your Own Widget) | widgets, `<<include>>`, `PassageHeader`/`PassageFooter`, the limits | *new* includeUsed (a part pulled into 2 scenes), frameUsed (text, no way on), widgetCall (`_args[0]`, a written-out argument in 2 scenes) - each with the story pasted cleanly |
| 22 | The full check (built 2026-12-11 as The Full Check: Nothing Refused, Nothing Waits) | refused, waits, note; fix every refusal; nothing waiting, for a fast review | *new* nothingRefused, nothingWaits (the submit check as the Quest check without a step) |
| 23 | Key to wallet (built 2026-12-11 as Key to Wallet: Your Key's Words told, Signed In by Wallet; the last of Set 3) | why Submit needs a wallet; Move to a wallet (`/guide/wallet`) | *new* walletLinked: a wallet signed in for the account - a wallet player passes at once with Finish |

### Set 4 - Submit and big stories (4: Quests 24-27; wallet needed, decision 13; big stories with your templates)

| # | Quest | Steps | Check |
|---|---|---|---|
| 24 | Submit and take back (opens Set 4) | `$meta_quest` true; Submit; find it in the Library's Days of Grace (the Quest mark, the countdown); submit again (the 7 days restart); Delete it there | *new* a submission with `$meta_quest` true seen, then none waiting |
| 25 | Clusters on the map | Ashwell's "Quest" pattern: clusters by place. A tag and colour per place; tags shown as names (2.12); a short name prefix per cluster, never the link's text; sizes as a key (Tall picture, Small text, Large hub, Wide gateway to another cluster); clusters placed by logic (dungeon below the castle, river beside it); few gateway links between clusters (also keeps the editor fast) | *new* clusters (each tag's scenes inside its own area, areas not overlapping, read from positions) |
| 26 | Patterns for big stories | hub and spokes, branch and bottleneck, gauntlet, open map, floating modules (`<<include>>`/widgets), loop and grow; one template per pattern | *new* template imported, a scene added inside a cluster |
| 27 | Finding your way in 400 scenes | Go To, Find with scene names and highlighting, Details' broken links, Run here inside a cluster, finding every use of a value | noBrokenLinks; told |

### Set 5 - After submit (waits for features)

| # | Quest | Waits for |
|---|---|---|
| 28 | Test run on the server: Submit, Play on server with the test party, the real look on a phone with the platform's buttons (Run away, the settings handle, camp), every choice by its label, endings recorded; then delete the submission | Order of work step 3 |
| 29 | Story memory: `$keep_` | step 7 |
| 30 | Checks, picking a member, fights | step 5 |

## 5. The Handbook: what moves where

| Handbook level | Goes to |
|---|---|
| 1 Your first story in 10 minutes (template, `StoryInit`) | Quest 18; "The World Behind Your Story" stays as reference |
| 2 Choices (choices, random jumps) | Quests 5, 8, 12-15 |
| 3 Pictures | Quests 9-11 |
| 4 Heroes and Legend (Legend, items, picking a character) | Quest 20; picking a character → Quest 30 |
| 5 Endings (endings, story memory) | Quest 19; story memory → Quest 29 |
| 6 Submit | Quests 22-24, 28 |

Done 2026-12-10 (decision 7): the Handbook moved as it was to the end of Creator Tools. Once every quest exists, Creator Tools gets reworked: reference cards per topic that the quests link to, without the "Try it" boxes (the quests do that).

## 6. Big-story templates (from you)

- Twee keeps each scene's position and size (`{"position":"x,y","size":"w,h"}`, read by our importer), so a downloaded template opens with its clusters in place.
- Suggested: castle, river and the dungeon under the castle (open map with gateways); a hub town with three side quests (hub and spokes); three acts that meet (branch and bottleneck); a gauntlet with dice.
- 40-80 scenes each is enough to show the idea; one or two "to adapt", checked by Quest 25's cluster check.
- Notes for the reader as comments in `StoryInit`, never a loose scene: a scene with no way on is a dead end and must be an ending.
- Mind the size: a full 450-scene story has about 1.1 KB per scene of the 512 KB, header, footer and widgets included where they are pasted.

## 7. Not quests: for your research

**Revenue share**

- What is the NFT: one per story, held by the author? Shares for co-authors and artists, fixed at submit? Fractions tradeable on the market?
- Merging and splitting ("burn to get x new"): the Polkadot SDK has an NFT fractionalisation pallet (`pallet-nft-fractionalization`: lock an NFT, mint shares; all shares burnt give it back). Not verified here: whether Polkadot's Asset Hub runs it. Worth checking before building our own.
- Legal: fractions of a story that pay revenue may count as a financial product. From memory, not verified here: in the EU, MiCA (recital 11) says fractional parts of an NFT are no longer unique and non-fungible, so they could fall under its rules. Get legal advice before tradeable revenue fractions; splits fixed at submit and paid by the platform are the simpler start.

**Covers as printed booklets**

- Separate the frame from the picture. The booklet look (spine, paper, title band) can be one platform template laid over the writer's cover, the same for every story, like the Library's drawn placeholder cover today. The picture stays the writer's (`StoryInit`'s cover).
- AI-made covers from a prompt or from the story's genres: cost, review of every picture, rights and how AI-made art is labelled, one consistent style. Better as a later option than the default.
- Who paints: writers, the platform, or artists paid from the revenue share (ties the two topics together).

## 8. Decisions

1. Tabs - decided 2026-12-10: no tab tour; a quest uses the tabs and buttons it needs, the rest is left out (Publish to File, Story Formats, Archive, Preferences but tags as names).
2. The constellations - decided 2026-12-10: a somewhat larger star picture on the quest page holding one constellation per set, 3-4 in all, about 30 stars (Set 1: 8, Set 2: 8, Set 3: 7 plus the 3 waiting quests of Set 5, Set 4: 3). Stars light up as quests finish; nothing on this page tracks or rewards a filled constellation (the gift comes from a hero's sky). Updated 2026-12-10 (the user): 2 or 3 constellations, 30 stars in all, and the picture a bit larger than today's (`TutorialConstellation.tsx`: one figure of 15 stars, `STAR_COUNT`, 3:1, at most 200px tall); built 2026-12-10 as two figures of 15 stars, 2:1, at most 300px tall. The constellations aren't tied to the sets (the user, 2026-12-10): the stars light one after another as quests finish, across the figures, so the split between them is free. Changed 2026-12-11 (the user): one figure per set again - 8, 8, 11 for Sets 3 and 4 (7 + 4), 3 for Set 5, still 30 stars; a finished set's figure glows. The figures wind around each other rather than each taking a corner: grown together from four seeds in the middle, one star each in turn, joined to the nearest of its own figure and drawn toward the others (the user's design; corners, waves, nested U's, a Tetris grid and a random partition were tried and dropped the same day).
3. Quest stars in the sky - decided 2026-12-10: fine that about 14 claimed quests open a hero's Uncharted region, and that filled figures there bring their gifts.
4. Submit in quests - decided 2026-12-10: a real Submit from quest 23 on, each followed by a delete; a quest finishes only when the writer's practice stories are deleted, never their real ones (Set 3). Proposed the same day: practice stories carry `$meta_quest` true (from quest 18): "Quest" diagonally across their cover in the Library, never approved, not the free story, deleted by itself after the 7 days. Replaces the "Quest" title word and the button mark. Built 2026-12-11 (the user chose all of it): `$meta_quest` true/false in StoryInit, the Library's mark, Approve refusing it, not the free story, deleted when its 7 days end (`auth_routes._is_quest`, `_sweep_quest_submissions`). Settled 2026-12-11 (decision 13): no - Quests 1-23 need no submit, and Set 4 needs a wallet.
5. The help quest - decided and built 2026-12-10: a copyable opening text for AI chats (`public/downloads/wudlands-ai-prompt.txt`: what Wudlands is with https://thewudlands.eu, the configuration - Twine 2.12, SugarCube 2.37.3 -, the accepted forms, what isn't allowed, an example story the submit check passes); no AI named.
6. A loop with no way to an ending - decided 2026-12-10 (the user): no check; a ring with no escape can be the story itself. Quest 14 shows a way out as one choice and says that a player caught for good leaves by Run away (a failure), which a scene may switch off only for itself, never for two scenes in a row (the user, 2026-12-10; submit check and engine).
7. The Handbook - decided and done 2026-12-10: off the quest page (its selector lists only quests); moved as it was to the end of Creator Tools (`app/create/tools/Handbook.tsx`), old `/create/tutorial#...` links forwarded there. Creator Tools gets cleaned up and its references reworked once every quest exists.
8. Templates: which ones first, and how big?
9. Order - settled by decision 1: with no tab tour, editor skills and story craft alternate as in Sets 1-2.
10. Big stories: one story of up to 450 scenes, or chapters (follow-up stories now, side stories once built, Order of work step 6)? The editor's lag and the 512 KB limit both point to chapters.
11. Build order - decided 2026-12-10: quests 1-24 first, none of them needs the server engine. Built along the way: the bigger star picture (decision 2) before quest 17, since today's constellation holds 15 stars; the editor's Test, Run here and Play loading the test party into `$char` and `$lead` before quest 20 (built 2026-12-10: the server checks the TestCharacters scene, `POST /api/auth/twine-test-party`); `$meta_quest` and the tutorial editor's Submit before quests 23-24 (decision 4). Then the quests pause for the engine (`ARCHITECTURE.md` Order of work steps 3-7) and continue with 24-29. Set 4 needs only the templates (decision 8), not the engine.
12. The test party quest - decided 2026-12-10: one hero first, then a party of 2-3, then one hero with Legend values, as three steps of quest 20 rather than three quests (keeps the star count of decision 2 and the quest numbers). Open: typing a character by hand that passes the check (name rules, attribute budgets, real item ids) is hard, so step 1 gives one to copy; later a hero's stats page could offer "Copy as test character".
13. The wallet line and the sets - decided and built 2026-12-11 (the user): three sets of 8, 8 and 7 (Quest 17, A New Version, moved to Set 3), so Quests 1-23 need no wallet and use the Quest check only; Set 4 on needs one (`walletNeeded` on the set, `tutorials.attempt` refuses a key account). Practice submits keep needing a wallet (decision 4's question: no). Quests 18-22 end with what a wallet opens (Submit puts the practice story in the Library); Quest 23 moves a key into a wallet. A key account holds at most three gifts of the sky (`giftsWithoutWallet`; a figure filled beyond earns none, ever),. Since quest stars fill figures only when claimed (the 5th, 11th, 14th and 17th claimed star), a key account gives its heroes at most 16 quest stars (`questStarsWithoutWallet`; the user, 2026-12-11): Sets 1 and 2, exactly three figures and three gifts; the rest wait, none lost, until a wallet signs in. The quest page counts them "✦ 3/16", glowing at 16/16 (`ARCHITECTURE.md` "Gifts of the sky").

## 9. Research notes

Checked 2026-12-10, in the SugarCube docs and code at its v2.37.3 tag and the Twine reference in `twinejs-integrated/docs/en`.

**SugarCube 2.37.3** (2024-07-26, still the latest; 2.37.1-2.37.3 only fix bugs)

- **Test mode:** debug views (the code shown around macros and links) and the **Debug Bar**, bottom right, folded at first: *Watch* (`$`/`_` values), *Views* (debug views on/off), *Turn* (jump back to a moment still in the history). New in 2.37: watched values refresh every 200 ms, so a link's change shows at once; a *Passage* list with *Play* jumps to any scene. The SugarCube guide still shows Twine 2.2's buttons; in 2.12 it is Build > Test and Passage > Test From Here (our Run here).
- **History:** Backward/Forward in the UI bar (`Config.history.controls`); `Config.history.maxStates` 40 by default (the docs recommend 1 for games). Going back runs a scene's code again.
- **Values:** `$` values last the whole run and go into saves; `_` values only for the current scene, so a counter across scenes must be `$`. `visited()` counts every visit, also ones that dropped out of the history.
- **Pictures:** `[img[...]]`, `[img[...][Scene]]`. No `<<area>>` in SugarCube; image maps online use HTML `<map>` with pixel coordinates.
- **Pitfalls in the docs:** a link's text is run as code first (why our rules want plain words); `[[$var]]` makes a scene named after the code; naked variables print only `$v`, `$v.prop`, `$v[i]`; `<<goto>>` adds junk history and the scene keeps rendering, and two scenes that jump to each other without a condition loop forever (our rules allow `<<goto>>` only in a button or link). New in 2.37: `<<if $x = 1>>` is reported only in Test mode (`Config.enableOptionalDebugging`).

**Twine 2.10-2.12**

- 2.11: one Tag button with a list; new tags get a colour; Deselect All; Find/Replace refuses name clashes and bad patterns. 2.12: tags as named badges on cards (a preference), several tag suggestions, duplicated stories keep their start. 2.12.1: a security fix for desktop Twine, edits saved when the editor loses focus.
- Twine 2.12.1 bundles SugarCube 2.37.3 (since Twine 2.9.2).

**Patterns** (Sam Kabo Ashwell, "Standard Patterns in Choice-Based Games", 2015)

- Time Cave (wide branching, many endings), Gauntlet (a spine, side branches die or rejoin; easiest to write), Branch and Bottleneck (branches meet at shared events; needs values), Quest (clusters by place, few winning endings: the castle-river-dungeon idea), Open Map (travel both ways), Sorting Hat (early choices pick a branch), Floating Modules (encounters by state or chance), Loop and Grow (a loop that opens new options; Spoke and Hub is a variation). They mix.
- For the small shapes (quests 5, 8, 12-15): Emily Short, "Small-Scale Structures in CYOA" (2016).

**Big stories**

- Lag from about 300-500 scenes (idrellegames, author of Wayfarer) to about 700 (HiEv); mostly from the lines on the map (TheMadExile, SugarCube's author). Wayfarer is several Twine stories joined with Tweego; Twine has no scene groups (issue #1389, open).
- Habits: short unique names, never the link's text; a colour per kind of tag (one author: yellow autosave, green major branch, red combat); outline in layers and finish each branch before the next.

**Help**

- twinery.org links the Twine forum at intfiction.org and the Twine Discord. SugarCube bugs: GitHub issues. r/twinegames is unofficial. A resource list on intfiction.org.
- Guides: manonamora, "The 100% Good Twine SugarCube Guide" (updated for 2.37.3); Dan Cox, "Twine Handbook Vol 2: SugarCube" (videos since 2023, Twine 2.6-2.10); the Twine Cookbook (2021, SugarCube 2.18-2.32 recipes, partly outdated). All teach full SugarCube.

**Sources**

- SugarCube docs: https://www.motoslave.net/sugarcube/2/docs/ (Test mode `#guide-test-mode`, Debug Bar `#guide-test-mode-debug-bar`, `#config-api-property-history-maxstates`, `#markup-link`, `#markup-image`, `#functions`, `#special-names`); releases https://www.motoslave.net/sugarcube/2/releases.php; 2.37.0 notes https://github.com/tmedwards/sugarcube-2/releases/tag/v2.37.0; Debug Bar code https://github.com/tmedwards/sugarcube-2/blob/v2.37.3/src/debugbar.js
- Twine reference (local): `twinejs-integrated/docs/en/src/release-notes/2-11.md`, `2-12.md`, `editing-stories/navigating.md`; links on the map: https://github.com/klembot/twinejs/blob/2.12.1/src/util/parse-links.ts
- Ashwell: https://heterogenoustasks.wordpress.com/2015/01/26/standard-patterns-in-choice-based-games/ ; Emily Short: https://emshort.blog/2016/11/05/small-scale-structures-in-cyoa/
- Big stories: https://idrellegames.tumblr.com/post/676871202842787840 , https://intfiction.org/t/performance-with-so-many-passages/48097 , https://idrellegames.tumblr.com/post/779016159251120128 , https://github.com/klembot/twinejs/issues/1389 , https://intfiction.org/t/twine-2-organization/13750
- Help and guides: https://twinery.org/ , https://intfiction.org/c/authoring/twine , https://intfiction.org/t/twine-resource-masterlist-wiki/65903 , https://manonamora.itch.io/twine-sugarcube-guide , https://www.youtube.com/playlist?list=PLlXuD3kyVEr5JmCL3GbEAd0jPsDVcuge7 , https://twinery.org/cookbook/
