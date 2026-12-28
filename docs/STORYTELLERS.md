# The Wudlands — Storyteller's Guide

![The Wudlands Engine](/public/images/create/wudland-engine.jpg)

Welcome, storyteller. In the Wudlands you write branching adventures that players' heroes live through - with pictures, choices, dice and several endings - and the heroes remember them. You need no coding: the quests on the Create page teach the editor step by step.

## How Adventures Work

A story is a Twine story in SugarCube 2.37.3. The same SugarCube runs in the editor's Test and on the server, so what you test is what players get. The platform plays a story one click at a time and checks every step: a player can only take a way your scene offers, and there is no way back. Planned: skill checks, fights and side stories that the server runs and your scenes call.

## Writing in the Editor

The [Twine](https://twinery.org/) editor is built into the site. Your stories are kept in your browser and, while you are logged in, saved to your account. It gives you:

- **A map of your story:** drag, connect and arrange scenes; see where paths meet, split or loop.
- **Test, Play and Run here,** with your test party (a `TestCharacters` scene) standing in for the heroes.
- **Images and Hotspot** in the scene window: upload pictures and draw clickable areas on them.
- **The Quest check** inside the quests, and the full story check when you submit.

Start from the starter story (Creator Tools, level 1 of the Handbook; import it with Library > Import): it holds every required scene and the `StoryInit` values. What a story may contain, with accepted and refused examples, is in [the story rules](STORY-RULES.md).

**Your stories are yours alone:** the editor shows the stories of the account you are logged in with. Others who log in with the same browser don't see them, and after a Log out nobody does; they are back when you log in. Log out when you leave a shared computer: a login that only ran out (after 72 hours) keeps your stories in view. A story you write without a login goes to the next account that logs in there. To move one to another account, use Publish to File, then Import it there and upload its pictures again.

## Scene Structure

### Required Scenes

- **StoryInit** - the story's values (`$meta_title`, `$meta_genres`, `$meta_access`, `$meta_endings`, ...) and at most one picture, the cover. It only sets up values.
- **The start scene** - where the story begins (Twine's start; `Start` in the template).
- **Retreat** - where the platform's Run away button leads, from any scene of the main story unless that scene switches Run away off for itself (story rules, "Run away"). No scene leads there, and its scenes end in failures: running away is a failure.
- **LastResort** - shown only when the engine fails. The player gets the run back and nothing counts.

### Scene Content

- **Text** with formatting, values and `<<if>>` branches.
- **Pictures** from your story's Images list.
- **Choices:** links and buttons, each leading to another scene; a button may also set a value.
- **Inputs:** radio buttons, checkboxes, drop-downs and cycles.
- **Dice:** `random()` and `either()`, also a random jump to one of several scenes.
- **Endings:** a scene that ends the story sets `$isEnding` to `"success"` or `"failure"`, optionally with a name (`"success:dragon_slain"`), and every ending is listed in `$meta_endings`.

### Branching & Flow

Any shape works: lines, trees, paths that meet again, loops, even a ring with no way out if that is your story (a player caught there can always leave by the platform's Break the thread, but a story that traps its players may be taken from the shelf). A scene with no way on must be an ending.

## Follow-up Stories (planned)

A story may continue another: its `StoryInit` names the earlier story's endings that open it (`$meta_follows`), and your scenes can tell which one did (`$follows`). Running away reaches the Retreat story's failures, so name one of those when a follow-up should open for those who fled. Details: [the story rules](STORY-RULES.md), "Endings".

## Pictures

Pictures are uploaded to your story's Images list (Images in the scene window) and shown by file name, like `[img[gate_open.webp]]`; pictures from anywhere else are refused. A scene's card on the story map shows its first picture. The cover is the one picture in `StoryInit`: paint the title on it, since the Library shows the picture alone (upright pictures, 3:4 or 2:3, fit best).

## Image Hotspots (clickable regions)

A scene picture can carry **clickable regions** that jump to another scene, exactly like a choice button — a left door and a right door, _climb_ or _jump_, a map the player taps to travel. You don't type coordinates: in the scene window, press **Hotspot**, drag a box over the part of the picture you mean, and pick the scene it leads to. The editor draws every region back onto the picture as a numbered, labelled box, so you always _see_ where each link sits, and the Debug toggle outlines them in Test.

Under the hood each region is one `<<area>>` line placed beneath the picture:

```
[img[ruined-gate.webp]]
<<area 0.00 0.20 0.45 0.80 [[The left door->leftDoor]]>>
<<area 0.55 0.20 0.45 0.80 [[Climb the wall->wallTop]]>>
```

The four numbers are `x y width height` as fractions (0–1) of the picture, and every region must lie on it. The `[[...]]` is an ordinary link, so a hotspot counts as a real choice: its target is checked on submit and it keeps a scene from being a dead end. Players never see the label: they tap the picture, and the platform reports the tap without its text. Keep regions to two or three per picture so choices stay clear.

Players see only the picture, so the regions are invisible until you give them a look. Type a class of your own into the class field beside a region, such as `glow`; the editor writes it after the link, `<<area 0.55 0.20 0.45 0.80 [[Climb the wall->wallTop]] "glow">>`, and you style it in the Story Stylesheet:

```
.glow { border-radius: 6px; box-shadow: 0 0 8px 2px rgba(255, 225, 150, 0.35); animation: glow 4s ease-in-out infinite; }
@keyframes glow { 50% { box-shadow: 0 0 18px 6px rgba(255, 225, 150, 0.6); } }
```

The look is yours, the region's place and size stay the platform's, and its animations stand still for players who turn motion down. A tale told in pictures alone, where every choice is a spot on the panel, works like the Graphic Novel Adventures books. Quest 11's Glowing Areas walks through it.

## Story Tags

Your story's genres tell players what kind of tale awaits. List 1 to 5 of them in `StoryInit`, each once, such as `<<set $meta_genres to ["adventure", "mystery"]>>`. The first one picks its star's region on the star map. Only the genres below count; any other word is refused when you submit. Twine's own story and scene tags aren't read, so use them as you like for sorting your library.

Each genre has its own icon (`/icons/tag-<name>.png`), shown on the back of your story's cover, where a tap tells what it stands for. The Story Tags on the Create page list every genre with what it stands for, in the same groups as here:

**Combat & Peril** — `gore` (blood splatter), `combat` (crossed swords), `beast` (beast skull), `lycan` (werewolf), `evil` (demon mask), `undead` (skull)

**Magic & the Uncanny** — `magic` (rune sigil), `fate` (dice), `oracle` (crystal ball), `horror` (specter), `omen` (raven), `mystery` (magnifying glass)

**Guile, Wits & Reward** — `treasure` (gems), `puzzle` (lock & key), `trickster` (joker card), `armor` (breastplate), `stealth` (hooded dagger)

**Roads & Ruins** — `adventure` (compass), `travel` (backpack), `survival` (tent), `dungeon` (torch), `cave` (cave mouth), `relic` (ancient urn)

**Sea, Fire & Ice** — `sea` (wave & ship), `island` (palm isle), `mountain` (peak), `fire` (flame), `ice` (ice crystal)

**Crown & Song** — `court` (crown), `bard` (lute), `comedy` (comedy mask), `tragedy` (tragedy mask)

**Heart & Blood** — `romance` (heart), `love` (two hearts), `erotic` (three hearts, adult), `vampire` (fangs)

**Uncharted** — `other` (star): a theme no other genre captures

## Submission

Submitting needs a wallet login. The story check reads every scene and answers with the line and the reason:

- **Refused:** anything that would run code where it may not, load from outside the story or break the platform's rules - missing `StoryInit`, `Retreat` or `LastResort`, a story that doesn't begin at `Start` (the green rocket on the Start scene), a link to a scene that doesn't exist, a scene with no way on that isn't an ending, endings not listed in `$meta_endings`, a scene leading to `Retreat`.
- **Handed in, but waiting:** code and what the engine can't play yet. A reviewer has to change it before the story can go live.

Each writer has at most one free story (`$meta_access` `"free"`), waiting for review or live: further stories are `"trial"` or `"paid"`. A practice story (`<<set $meta_quest to true>>`) is marked Quest in the Library and deleted after its 7 days instead of going to the reviewers.

**Play on server:** in your story's 7 days of grace, while you can still change it, its card in the Library and the editor's submit bar offer Play on server; after them only the reviewers play it. The server plays the submitted copy with your test party, scene by scene as players will get it, with its pictures and stylesheet. The triangle in the lower-left corner opens the menu: your story's details, the scene's name, a field to jump to any scene (for long stories: the story's variables stay as they are, so jump first to the scenes that set what later ones need; a scene that can't take the jump leaves the run where it was and says why), two fields to set a story variable, new or overwritten, from the next click on (its name, like `$door`, and a number, `true` or `false`, or "text" in quotes), with your story's variables listed under them (the latest changed first, yours in bold until the story changes them; tap one to change it), who leads (tick a box), each hero's gear (Add and Remove, for this run only), and at the bottom a band of buttons, Break | Flee | Close | Pause, with Close in its window: swipe, or tap a neighbour, to bring another in. Flee and Break need a hold of a second, and Pause leaves the run waiting. Flee and Break end the run; End, on its last screen, clears it away, and Play on server then starts a new one. At the end you see how it ended, each hero's Legend changes and how many scenes you visited. A test run has no effects, and only you (in the 7 days) and the reviewers can play it. A story without a `TestCharacters` scene has no test run; the starter template brings one hero, Grimjaw.

You can update a submitted story by submitting it again, but only within 7 days of your last submit (each submit starts the 7 days again). The editor's submit bar shows the time left ("5 days left") and **Submit again**. After that it is locked and waits for a reviewer, however long that takes: reviewers decide only on stories you can no longer change.

**If you need help,** ask us: a reviewer can fix something in your submitted story, also during the 7 days. That changes only the submitted version, never your own copy. The editor's submit bar then names the scenes and images they changed, and you choose: **Load their version** overwrites your own text and images with theirs, or you submit your own again, which overwrites theirs (the editor asks first). Nothing keeps the version that was overwritten.

**Raising the price of a live story:** its card in the Library offers **Upgrade to trial** for a free story and **Upgrade to paid** for a trial one, one step at a time. A price never goes back down. The platform writes it into the story's StoryInit; your own copy in the editor gets it with **Load live version**.

**Deleted your story in the editor?** While it waits for review, and once it is live, its card in the Library has **Open in editor**, which brings it back with its pictures. A rejected story's submitted copy is gone, so keep your own until it passes.

If it is rejected, you get the reason and can fix it and submit it again. If it passes, it goes live and players can play it. A live story is final: it can't be resubmitted. To publish changes, duplicate it in the editor and submit the copy as a new story. Only the platform fixes bugs in a live story. **Load live version** in its submit bar brings the story as it went live, reviewers' fixes included, into your editor, where it overwrites your own copy.

## Revenue Share

When a player pays for your story (payments are coming), **80%** goes to the wallet you submitted it from and **20%** stays with the platform. The platform operates on Polkadot. You need no separate Ethereum address: should a payment ever be made on an Ethereum-compatible network, it goes to the Ethereum address your wallet makes from the same recovery phrase (Nova Wallet, Talisman and SubWallet show it), and we confirm it with you first. For details see the terms (GTC) in the app.

## Runs

Your story's `$meta_access` decides how players get runs: a `free` story can be played any time, a `trial` story gives each player one run, and a `paid` story needs a purchase of three runs (payments are coming). Starting takes a run; reaching an ending, success or failure, keeps it spent, and only LastResort gives it back. Players pay for the seat, not the outcome.
