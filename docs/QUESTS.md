# Quests

The quests bring new writers and contributors in by doing. Each quest is one task in the real editor, checked on the saved story, and it earns a star for a hero's sky. Players see "quests"; the code, the page and its address say "tutorial".

**Built:** Quests 1-23, in three sets. **Next:** Set 4 (needs a wallet) and Set 5 (waits for features), once a real story runs in a test run on the server (decided 2026-12-17: test runs come first).

## How they work

### The pieces

- **The page** is `/create/tutorial` (`app/create/tutorial/TutorialWorkspace.tsx`). Each set's texts have their own file (`easyPeasy.tsx`, `storyteller.tsx`, `readyForWudlands.tsx`), joined in `questTexts.ts`. On a wide screen the editor takes the place of the intro and its picture, so a welcome popup shows them once (`WelcomeWriter.tsx`, 2026-12-29): "Welcome, dreamweaver", closed for good in that browser (`localStorage`, `wud_tutorial_welcome_seen`). The width counts only on the way up (2026-12-29): a page opened under 950px shows the readable page and turns into the editor once the window is wide enough; an open editor stays when the window narrows, since switching back would drop its frame and reload it.
- **The editor** sits beside the page in a frame, `/twine/?tutorial=1` (`twinejs-integrated/src/util/tutorial-editor.ts`). Its bar offers only the **Quest check**, never a submit: `POST /me/twine-stories/{id}/check` (`check_twine_story`) reads the saved copy's text and pictures, stores nothing, needs no wallet and skips the account's rules (one free story, the review window). The page and the frame talk by postMessage: the page sends the step shown and "logged in", and the frame sends the check's answer and Login clicks.
- **The data:** sets, quests, steps and their checks are in `backend/data/tutorials.json`. Its `_comment` explains every check kind. The page reads the same file through `app/lib/tutorials.ts`.
- **The server** is the `backend/tutorials/` package: one module of checks per set, plus `common.py` and `progress.py`.

### Order and progress

- **Order:** quests are numbered and done in order across the sets. A later quest can be read, greyed, with a note to do the quests in order. A quest has 3-6 steps (Quest 3 seven), also done in order, shown one at a time.
- **Progress** is stored in `tutorial_progress` (`_id` = address). Reading is free; earning needs a login.
- **One way in:** every step goes through `tutorials.attempt` (transactional), from the page's Finish buttons and from the editor's Quest check.
  - The browser names the step it shows, but that only picks which check runs.
  - Only the player's next open step is credited. A finished step never earns twice, and a later step is refused.
  - A step once earned stays. The one exception is Reset, under Quest 2's table, for a player who exported the wrong story; it is refused once the quest is finished.
- **What a check reads:** the saved story the editor sends (any story whose name isn't Twine's default "Untitled Story", in any of the editor's languages), or else the story the quest worked on last.
  - `told` steps take the player's word. One done before logging in is kept in the browser and sent at login.
  - Set 3's checks report in the submit check's own words.
- **The page never moves on by itself:** a passed step shows "Step done." (the very first one "Step done, continue with Next Step below"), and Next step pulses until it is clicked.
  - Finish is always active and checks when it is clicked; what is missing shows under it. It never logs in: that is the header's button.
  - Quest 1's Log In step isn't earned by the login itself: back from it, the step shows "Logged in" beside Finish and waits for the click.

### Stars and the wallet line

- **Stars:** only a whole quest earns something: its star (`starAt`, named by `starTitle`).
  - The star stays off the star maps until a hero claims it. On a living hero's full-screen star map, a card offers the waiting stars (`QuestStarClaim.tsx`, `POST /me/tutorials/claim`); the sky of all heroes shows how many wait and where to give them (`QuestStarsWaiting.tsx`).
  - Claimed stars go into that hero's Uncharted region as gold story stars (`sky.record`, story id `tutorial-<id>`).
  - Never rename a quest's id once players have its star.
- **The wallet line:** Quests 1-23 need no wallet and submit nothing.
  - A set marked `walletNeeded` (Set 4 on) earns nothing for a key account.
  - A key account gives its heroes at most 16 quest stars (`questStarsWithoutWallet`: Sets 1 and 2). The rest wait for a wallet, none lost.
  - Quest 23 moves a key into a wallet.

### The constellation

Above each quest is its constellation (`TutorialConstellation.tsx`): one figure per set, 30 stars in all (8, 8, then 11 for Sets 3 and 4, then 3 for Set 5).

- **Drawn anew on every visit** (`skyOfThisVisit`, once per page load): the figures grow together from four seeds in the middle and wind around each other (`growSky`, its distances and tries as constants there), with no crossing lines, at most three lines at a star and now and then a longer line among the usual length, over a stretch of the sky map's Milky Way.
- **Colours:**
  - gold: a finished quest;
  - hollow gold: a star already given to a hero;
  - glowing: the next quest;
  - silver: a quest still waiting.
- **Extras:** a finished set's figure glows. A click opens the key to the colours. A key account's count shows in the corner (✦ n/16).

### Writing quest texts

- Quest titles are at most 15 characters, so "Quest N: title" fits one line of the panel.
- A button to press is `btn("Skip")`, and a menu path is `btn("Build") › btn("Test")`. Scene names are bold, Twine code goes in `code(...)`.
- Teach only forms the story check accepts ([STORY-RULES.md](STORY-RULES.md)); anything else appears only as a "don't".
- No quest links back to `Start`: it is only where a story begins. From Quest 4 on, every step that reads a story first wants a scene called `Start`, before its own problems, and once its own check passes refuses a way back to `Start` anywhere in the story ([[links]], image links, buttons, `<<goto>>`) (`progress.attempt`, 2026-12-15).

**Tests:** `tests/test_tutorials.py`, `tests/test_tutorial_check.py` and `tests/test_tutorial_item_list.py`, plus the editor's `submit-review-banner.test.tsx`.

## Principles

- **One task per quest:** 3-6 steps, 10-15 minutes (Quest 3 has seven short ones: less text in each, 2026-12-14; Quest 4 seven too, with All Made Small, 2026-12-15). Tabs and buttons appear only where a quest needs them; there is no tab tour.
- **A check reads only what its step teaches,** on the saved story. Every quest ends with something to try, in Test or Run here (Quest 5 leaves it to Quest 6, Playtesting, which teaches both, 2026-12-15).
- **Practice stories:** Quests 1-3 share one. From Quest 4 to Quest 17 every quest starts a fresh one in its first step and builds there what it needs (2026-12-15, `freshStory` in `easyPeasy.tsx`; told, not checked: the checks read the open story). Quest 4's first step accepts only Start and Cave, with Cave written and unlinked, and names any other scene to delete. Quest 8's A Fresh Story is pressed from inside the new story, Quest check instead of Finish: a story of its own name with a Start (`openStory`, 2026-12-17). Its Watch It Work ends with Remember the Way's check, like Quest 6's last steps. Set 3 turns one story into a real one, from the starter template (Quests 18-22).

## The quests

**Set 1, Easy Peasy: the editor.** Editor skills and story craft alternate.

| # | Quest | Steps | Star |
|---|---|---|---|
| 1 | The Editor | Twine · Log In · Your First Story · Open Your Story · Rename a Scene · Add a Scene | Found the Way In |
| 2 | Export & Import | Export Your Story · Import Over It · Delete and Import | Subdued Imports |
| 3 | Finding Help | Twine's Own Help · SugarCube's Docs · Ask People · Ask an AI · A Helper Scene · Many Scenes at Once · Link Them In | Asked the Oracle |
| 4 | Scene Window | Write and Cut · Link It Again · Five Ways to Write a Link · Tag a Scene · Small for Text · All Made Small · Two Arrows In · Rename | Shaped the Scenes |
| 5 | Choices | Three Ways On · Every Text Once · A Button That Sets a Value | Three Roads Taken |
| 6 | Playtesting | Test and Run Here · Show a Value · Step Back · The Debug Bar · Phone Width · Read It All | Saw Through the Player's Eyes |
| 7 | The Story Map | Move a Group · Go To and Zoom · Undo and Redo · Start Story Here · Delete a Scene | Drew the Map |
| 8 | Merging | A Fresh Story · Ways Meet Again · Remember the Way · Watch It Work | All Roads Met |

**Set 2, Storyteller: pictures, style and shapes.**

| # | Quest | Steps | Star |
|---|---|---|---|
| 9 | Pictures | Upload a Picture · Show It in Start · The Card Shows It · A Picture as a Link · The Cover | Painted the Gate |
| 10 | Click a Picture | Draw an Area · Two Ways On · See the Outlines · On a Phone | Opened the Picture |
| 11 | The Story Tab | Your Own Look · Side by Side · Glowing Areas · Story Details · Find and Replace · No JavaScript | Dressed the Story |
| 12 | Text and Width | Font Size · Flush to the Edge · Your Own Inset · New Lines · Reveal on a Click · Fancy CSS | Set the Type |
| 13 | Both Ways | Two Pairs · Remember, Don't Copy · Four Journeys | Crossed Paths |
| 14 | Round and Round | A Ring of Scenes · Count the Rounds · Out or Never | Walked the Ring |
| 15 | Dice and Danger | Roll the Dice · Roll on a Click · Fate Decides · Harder Each Time | Rolled the Bones |
| 16 | Pick and Choose | Radio Buttons · A Checkbox · Drop-Down and Cycle · Read the Pick | Weighed the Options |

**Set 3, Ready for Wudlands.** A real story, checked by the submit check (nothing stored). Quests 18-22 end by saying what a wallet opens.

| # | Quest | Steps | Star |
|---|---|---|---|
| 17 | A New Version | Duplicate It · Change the Copy · Tag the Versions · Filter by Tag | Kept the Old Tale |
| 18 | A Real Story | The Starter Template · Title and Teaser · Your Genres · Practice Only · The Cover · Every Value Right | Set the First Stone |
| 19 | Endings | A Named Success · A Named Failure · List Them · Running Away · The Endings Check | Knew How It Ends |
| 20 | The Test Party | One Hero · A Party · A Hero's Legend | Gathered the Party |
| 21 | Write Once | A Part to Include · Header or Footer · Your Own Widget | Wrote It Once |
| 22 | The Full Check | Nothing Refused · Nothing Waits | Passed the Gate |
| 23 | Key to Wallet | Your Key's Words · Signed In by Wallet | Took the Key Along |

## Decisions

1. **No tab tour** (2026-12-10). A quest uses the tabs and buttons it needs. Publish to File, Story Formats, Archive and most Preferences are left out.
2. **One constellation figure per set,** 30 stars, grown together as described above (2026-12-11). Nothing on the quest page rewards a filled figure: gifts come from a hero's sky.
3. **Quest stars in the sky** (2026-12-10): about 14 claimed quests may open a hero's Uncharted region, and figures filled there bring their gifts.
4. **Practice stories** (built 2026-12-11) carry `<<set $meta_quest to true>>` in StoryInit (true or false; missing means false).
   - The Library shows "Quest" across the cover; Approve refuses the story.
   - It is never its author's one free story, and it never reaches the reviewers: it is deleted when its 7 days of grace end (`submission._is_quest`, `_sweep_quest_submissions`).
   - Submitting one still needs a wallet.
5. **The help quest** (2026-12-10) gives a copyable opening text for AI chats (`public/downloads/wudlands-ai-prompt.txt`). Its example story passes the submit check (`tests/test_ai_prompt.py`), and no AI is named.
   - Kept as one quest (2026-12-14): its scenes may come from an AI or the writer. Helper only needs some text that passes the story check; a link isn't needed.
   - The five scenes take two steps: Many Scenes at Once counts at least five scenes with text besides Start (Helper and older ones count too, 2026-12-15), Link Them In that at least five of them can be reached from Start, by any way (only that: no check for broken links or links back to Start there). Both leave StoryInit, Retreat and what only Retreat leads to, and LastResort aside: an AI may write them along, and Quests 18 and 19 teach them.
6. **No check for a loop without a way out** (2026-12-10): a ring can be the story itself. A player caught there leaves by Run away or, where a scene switched it off and in the Retreat story, by the platform's Break the thread (2026-12-13, ARCHITECTURE.md "Break the thread"), so no check looks at loops or at what follows a scene that switches Run away off, in the Retreat story neither.
7. **The Handbook** moved as it was to the end of Creator Tools (`app/create/tools/Handbook.tsx`, 2026-12-10). Old `/create/tutorial#...` links are forwarded there (`handbookAnchors.ts`). Once every quest exists, Creator Tools gets reworked into reference cards the quests link to, without "Try it" boxes.
8. **Build order:** Quests 1-23 first, since none needs the server engine. Set 4 needs only the templates; Set 5 waits for the engine (ARCHITECTURE.md, "Order of work").
9. **The test party quest** (2026-12-10): one hero, then a party of 2-3, then one hero with Legend values, as the three steps of Quest 20. Typing a valid hero by hand is hard, so the quest gives one to copy (`testHero` in `tutorials.json`). Since 2026-12-19 the starter template brings him in its `TestCharacters` scene, so a new story can be played on the server once submitted; the first step then only asks a scene to read him, and still gives him to copy to a story without the scene. A later idea: "Copy as test character" on a hero's stats page.
10. **The wallet line** (2026-12-11): sets of 8, 8 and 7, so Quests 1-23 need no wallet and use the Quest check only, and Set 4 on needs one. A key account holds at most 3 gifts of the sky and gives at most 16 quest stars (above).

11. **Glowing Areas** (2026-12-28): a step of Quest 11, after Side by Side, not a quest of its own, so no quest number, set size or constellation star moves (those who finished Quest 11 find the new step open, with no second star). The writer gives a clickable area a class of their own in the Hotspot window (`<<area ... [[Courtyard]] "glow">>`) and styles it in the Story Stylesheet; it opens with a tale told in pictures alone, pointing to the Graphic Novel Adventures books for ideas, as the Create page's "Where it comes from" does.
12. **Reveal on a Click** (2026-12-28): a step of Quest 12, before Fancy CSS, for the same reasons. A `<details>` fold-out with a class of the writer's own, styled in three rules into a link that gives way to its text: the Wudlands' `<<linkreplace>>`, opened in the player's browser with no click to the server. What it holds is in the page before it opens, so secrets go in the next scene. SugarCube's `<<linkreplace>>` itself stays refused for now (it would need its text ready when the scene opens, so no commands inside); it may be taken in later if stories from elsewhere keep waiting on it.

**Open:**

- Which templates come first, and how big are they?
- Big stories: one story of up to 450 scenes, or chapters (follow-up stories now, side stories once built)? The editor's lag and the 512 KB limit both point to chapters.

## Next

### Set 4: submit and big stories (needs a wallet)

| # | Quest | Steps | Check |
|---|---|---|---|
| 24 | Submit and take back | `$meta_quest` true; Submit; find it in the Library's Days of Grace (the Quest mark, the countdown); submit again (the 7 days restart); delete it | a practice submission seen, then none waiting |
| 25 | Clusters on the map | a tag and colour per place; tags shown as names; a short name prefix per cluster, never the link's text; sizes as a key (Tall picture, Small text, Large hub, Wide gateway); clusters placed by logic (the dungeon below the castle); few gateway links | each tag's scenes inside its own area, read from positions |
| 26 | Patterns for big stories | hub and spokes, branch and bottleneck, gauntlet, open map, floating modules, loop and grow; one template per pattern | a template imported, a scene added in a cluster |
| 27 | Finding your way in 400 scenes | Go To, Find with highlighting, Details' broken links, Run here inside a cluster, every use of a value | no broken links; told |

### Set 5: after submit (waits for features)

| # | Quest | Waits for |
|---|---|---|
| 28 | Test run on the server: Play on the test engine with the test party, the real look on a phone with the platform's buttons, endings recorded; then delete the submission | test runs (Order of work step 3) |
| 29 | Story memory: `$keep_` | story memory (step 8) |
| 30 | Checks, picking a member, fights | checks and picking (step 4), fights (step 6) |

### Big-story templates (from the user)

- **Positions:** Twee keeps each scene's position and size (`{"position":"x,y","size":"w,h"}`, read by our importer), so a downloaded template opens with its clusters in place.
- **Suggested templates:** a castle, a river and the dungeon under the castle (an open map with gateways); a hub town with three side quests; three acts that meet; a gauntlet with dice.
- **Size:** 40-80 scenes each, enough to show the idea.
- **Notes for the reader** go in comments in `StoryInit`, never in a loose scene: a scene with no way on is a dead end and must be an ending.
- **The size limit:** a full 450-scene story has about 1.1 KB per scene of the 512 KB, with the header, footer and widgets counted where they are pasted.

## Notes for writing quests

### Our editor

Our editor is Twine 2.12.1, whose own reference ships in `twinejs-integrated/docs/en`, with SugarCube 2.37.3 as the only story format.

- **Tabs:** the library has the tabs Story · Library · Build · View · Twine; inside a story there are Passage · Story · Build · Twine.
- **Added:** Images and Hotspot in the scene window, the Debug toggle (outlines hotspots), Run here (Twine's Test From Here) and the Quest check.
- **Removed:** adding story formats.
- **Defaults:** a new scene is Tall (100 x 200), and cards show the scene's first picture.

### What shapes the quests

- **Most help online is for Harlowe or older SugarCube,** and AI chats write `<<script>>`, `State.variables` or `(if:)`, which are refused or make a story wait here. The quests teach writers to name the versions, give the rules, and let the Quest check judge.
- **Only `[[...]]` draws a line on the story map,** also inside a button, link or `<<area>>`. `<<goto>>`, random jumps and `[img[x][Scene]]` draw none, so the scenes they reach must be placed by hand.
- **Image maps found online** use HTML `<map>` with pixel coordinates, which is refused here. `<<area>>` places areas in shares of the picture. An area's text never reaches players (the engine reports a tap by a handle and drops `title` and `aria-label`), so no quest teaches naming areas.
- **Players can't go back:** Test's arrows are a testing tool only, since an adventure only moves forward.
- **Build › Play isn't taught:** it is Test without the Debug Bar. Quest 6 step 1 teaches Test and Run here, and its Quest check wants a scene that starts with one or more empty lines, so its first line no longer hides below SugarCube's `>` sign (`blankTop`, 2026-12-15). The engine keeps those lines, so players see them as a gap at the top.
- **Quest 6 Show a Value checks the torch's commands as written:** Start, Dark Cave and Tunnel each hold the `<< >>` commands of the step's examples, in order and just like that (spaces aside; the words around them are the writer's own, other commands may stand between), so Start's `<<set $torch to false>>` alone can't pass it without the button (`sceneCommands`, 2026-12-17). Running both ways is Step Back's, the step after; Step Back, The Debug Bar, Phone Width and Read It All end with the same check, as the server can't see a run in the browser.
- **Big stories:** the editor lags from about 300-500 scenes, mostly from the lines on the map. A story holds at most 512 KB with everything pasted in. Twine has no scene groups.
- **What the server can check:** each scene's position, size and tags, the tag colours and the stylesheet are synced. Only browser-side things (F12, preferences, dragging a tab) stay "told".
- **A real submit is a costly lesson:** each author has one free story, the Days of Grace are public, and submitting needs a wallet. Hence quests submit only from Set 4 on.

### SugarCube 2.37.3

The latest release, from 2024-07-26.

- **Test mode:** the Debug Bar (Watch, Views, Turn, and new in 2.37 a Passage list with Play) and debug views.
- **History:** going back runs a scene's code again.
- **Values:** `$` values last the run, `_` values only the current scene, so a counter across scenes must use `$`. `visited()` counts every visit.
- **Pitfalls:** a link's text is run as code first (hence plain words). `[[$var]]` names a scene after the code. Two scenes that `<<goto>>` each other without a condition loop forever (hence `<<goto>>` only in a button or link).

### Twine 2.10-2.12

- 2.11: one Tag button, and new tags get a colour.
- 2.12: tags shown as named badges, and duplicated stories keep their start.
- 2.12.1 bundles SugarCube 2.37.3.

### Patterns

- **Sam Kabo Ashwell, "Standard Patterns in Choice-Based Games"** (2015): Time Cave, Gauntlet, Branch and Bottleneck, Quest (clusters by place), Open Map, Sorting Hat, Floating Modules, Loop and Grow.
- **Emily Short, "Small-Scale Structures in CYOA"** (2016): the small shapes.

### Help for writers

- **People:** the Twine forum at intfiction.org and the Twine Discord. SugarCube bugs go to its GitHub issues.
- **Guides:** manonamora's "100% Good Twine SugarCube Guide" (updated for 2.37.3), and Dan Cox's Twine Handbook videos. The Twine Cookbook (2021) is partly outdated. All of them teach full SugarCube.

### Sources

- **SugarCube:** the docs https://www.motoslave.net/sugarcube/2/docs/, the releases https://www.motoslave.net/sugarcube/2/releases.php, and the Debug Bar code https://github.com/tmedwards/sugarcube-2/blob/v2.37.3/src/debugbar.js.
- **Twine:** the reference in `twinejs-integrated/docs/en/src/release-notes/2-11.md` and `2-12.md`; links on the map, https://github.com/klembot/twinejs/blob/2.12.1/src/util/parse-links.ts.
- **Patterns:** https://heterogenoustasks.wordpress.com/2015/01/26/standard-patterns-in-choice-based-games/ and https://emshort.blog/2016/11/05/small-scale-structures-in-cyoa/.
- **Big stories:** https://idrellegames.tumblr.com/post/676871202842787840, https://intfiction.org/t/performance-with-so-many-passages/48097 and https://github.com/klembot/twinejs/issues/1389.
- **Help and guides:** https://intfiction.org/c/authoring/twine, https://intfiction.org/t/twine-resource-masterlist-wiki/65903, https://manonamora.itch.io/twine-sugarcube-guide and https://twinery.org/cookbook/.
