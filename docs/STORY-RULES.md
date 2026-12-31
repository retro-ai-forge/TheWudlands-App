# Story Rules

> **Enforced.** The story check runs when you submit, when a reviewer saves edits, and again before a story goes live. For anything not described here it tells you the scene, the line and an accepted form to use instead - and how much it weighs (see "How the check decides").

Stories run on the Wudlands server, not in the player's browser. The player only receives the finished scene: text, images and buttons. These rules keep it that way: a story can tell its tale, keep track of things, react to the characters and shape their Legend, but it can't run its own program code, reach outside the story or show players anything the platform didn't check.

Everything in "Accepted forms" below has been tested in SugarCube 2.37.3, the story format the editor uses. It is the only format a story can use: the editor offers no other, and a story naming any other format or version is refused.

## What a story may contain

- Scene text, with a little HTML for layout (see "HTML").
- Images from the story's own image list, and clickable areas on them.
- Links and buttons to other scenes.
- Choices from fixed options: radio buttons, checkboxes, drop-downs and cycling options.
- Story variables: numbers, true/false, short texts, and lists defined in `StoryInit`.
- Conditions, simple maths and dice.
- The characters' names and values, to read.
- Changes to each character's Legend.
- Endings.

Not allowed anywhere: links, images or styles that load anything from outside the story, and SugarCube's system names. Everything else outside this document - JavaScript in the Story JavaScript, commands that aren't listed here, text input from players, destinations built from variables - can be handed in, but makes the story wait (see below).

## How the check decides

Every finding has one of three weights. Your story is checked as a whole, and you see all findings at once.

| Weight | What happens | What it covers |
|---|---|---|
| **Refused** | The submit is refused until you fix it. | Only the worst cases: JavaScript or CSS in the wrong place (`<<script>>`, `<<run>>`, `<script>`, `on...` attributes, `javascript:`, `<style>`, scenes tagged `script` or `stylesheet` - JavaScript goes in the Story JavaScript, CSS in the Story Stylesheet); anything that loads or leads outside the story (web addresses, `url(`, `@import`, `<a>`, `<iframe>`, `href`, images that aren't in the story's Images list); SugarCube's system names (`Config`, `Engine`, `Save`, `UI`, `Dialog`, `eval`, `Function`, `.constructor`, `fetch` and the like, also in the Story JavaScript); the platform's parts of the page (`.wud-...`, `#ui-...`, see "Stylesheet"); and the platform's and the game's rules (the story's name, the Start scene, the special scenes and `$meta_` values, links to real scenes, endings, the genres, what a story may change on a character, the Legend limits, the test party). |
| **Waits** | Accepted, but the story can't go live until there are rules for it: expect a long review. | The Story JavaScript; anything the check can't read (forms and commands not in this document, code in a scene); and what the platform can't play yet (typing, timers, sound, changing a scene in place, a widget or `<<include>>` that can't be pasted in (see "Widgets and includes"), a scene that jumps on its own, SugarCube's special scenes other than `PassageHeader` and `PassageFooter`, the same choice text twice in a scene). |
| **Note** | Accepted; the reviewer decides. | Harmless things outside the rules: a `style` attribute or `@@` style (style things in the Story Stylesheet instead), other HTML tags and attributes, comments written `/* */`, `<<unset>>`. |

For a fast review, use only the forms in "Accepted forms": they need no rules beyond these. The reviewer sees every warning; the public review list shows only how many there are and whether the story waits.

## No nesting inside tags

A command's `<< >>` and an HTML tag's `< >` never contain another command or HTML tag. The one exception is a `[[link]]` inside `<<button>>`, `<<link>>` and `<<area>>`: `[[ ]]` links draw the lines between scenes in the editor, so use them for every way out of a scene. Commands go between an opening and a closing tag instead.

Accepted:

```
<<button [[Take the sword|Cave]]>><<set $hasSword to true>><</button>>
[img[gate.webp]]
<<area 0.10 0.20 0.30 0.40 [[Gate]]>>
<<for _i, _c range $char>><<if _c.equipment.includes("rope")>><<set _hasRope to true>><</if>><</for>>
```

Not accepted:

```
<<print "<<goto 'Cave'>>">>        (a command inside a command)
<span class="<<print $mood>>">     (a command inside an HTML tag)
<<link "<b>Go</b>" "Cave">>        (an HTML tag inside a command)
```

## Characters

The server puts the playing characters into every scene. A story reads all their values but changes only one kind: their Legend (see "Legend"). Injuries and other changes to attributes come only from tags the platform defines (see "Checks and fights").

| Variable | What it holds |
|---|---|
| `$char` | All characters in marching order: `$char[0]`, `$char[1]`, ... |
| `$char.length` | Party size, 1 to 4 |
| `$lead` | The party lead (same values as one `$char` entry) |

Each character has these values:

| Kind | Values |
|---|---|
| **Names** (typed by players) | `firstName`, `lastName`, `name` (both together) |
| **Fixed lists** | `race`, `gender`, `birthsign`, `class1`, `class2`, `prof1`, `prof2`, `prof3` (`"none"` when empty) |
| **Numbers** | `might`, `agility`, `endurance`, `precision`, `will`, `insight`, `lore`, `presence`, `classLvl1`, `classLvl2`, `profLvl1`, `profLvl2`, `profLvl3` (attributes as they are now, injuries included) |
| **Equipment** | `equipment`: the items the character carries, checked by item ID: `"rope"` for any rope, `"pickaxe_2"` for a pickaxe of tier 2 or better |
| **Legend** | `fame`, `infamy`, `renown`, `obscurity`, `faith`, `heresy`, `honor`, `shame`, `loyalty`, `treachery`, `mercy`, `cruelty`, `courage`, `cowardice`, `favour`, `disgrace`, `purity`, `corruption`, `wildkin`, `despoiler`, each 0 to 100 |

**How each kind may be used:**

1. **Names only appear in scene text.** Print them on their own, never inside another command, condition, link, button or piece of text being put together.
2. **Fixed-list values** may be printed and compared with a quoted value.
3. **Numbers** may be printed, compared and used in maths.
4. **Equipment** may be checked with `.includes("item")`. An item's family ID means any tier: `"candle"` is a candle of any tier. With a tier added, that tier is the lowest one that counts: `"pickaxe_2"` means a pickaxe of tier 2 or better, so `"candle_1"` is the same as `"candle"`. The ID must exist; the tutorial lists every item (`/create/tutorial#items`).
5. **Legend values** may also be changed, only with `+=` or `-=` and a whole number (see "Legend").
6. **Nothing else** may be set, changed or removed, and `StoryInit` never contains character data.

Accepted:

```
<<print $lead.firstName>> draws her sword.
$lead.firstName draws her sword.
<<print $char[1].name>> keeps watch.
<<if $lead.might gte 6>>You force the door open.<</if>>
<<if $lead["might"] + $lead["endurance"] gte 12>>The boulder rolls aside.<</if>>
<<if $lead.class1 is "warrior">>The guard salutes you.<</if>>
<<if $lead.fame gte 30>>The innkeeper knows your name.<</if>>
<<set $lead.mercy += 3>>
```

Not accepted:

```
<<set $greeting to "Hello " + $lead.firstName>>   (a name inside a command)
<<if $lead.firstName is "Grimjaw">>               (a name in a condition)
[[Ask $lead.firstName|Tavern]]                     (a name in a link)
<<set $lead.might -= 2>>                           (injuries come from the platform's tags)
<<set $lead.mercy to 50>>                          (Legend only changes with += or -=)
<<set $char to [...]>>                             (the server sets the party)
```

**The whole party** - loop over `$char` with `<<for ... range>>`:

```
<<set _total to 0>>
<<for _i, _c range $char>><<set _total to _total + _c.might>><</for>>
<<if _total gte 15>>Together you push the boulder aside.<</if>>

<<for _i, _c range $char>>
  <<if _c.agility gte 5>>_c.firstName leaps across.<<else>>_c.firstName stumbles but makes it.<</if>>
<</for>>

<<for _i, _c range $char>><<set _c.courage += 1>><</for>>
```

`range $char` is the only loop: it always ends.

**Equipment:**

```
<<if $lead.equipment.includes("rope")>>You climb down on your rope.<</if>>
<<if $lead.equipment.includes("pickaxe_2")>>Your pickaxe bites into the hard rock.<</if>>
```

Not accepted:

```
<<if $lead.equipment.includes("rope_7")>>You climb down.<</if>>   (items have tiers 1 to 6)
<<if $lead.equipment.includes("Rope")>>You climb down.<</if>>     (the ID, not the name)
```

### Checks and fights (planned)

A story never injures a character or changes its attributes itself. That will come from tags the platform defines:

- **Checks:** you mark where a check happens, such as a difficult jump, with `<<check>>` (see "Skill checks" under Accepted forms). The server rolls it with the hero's values, gear, bound runes and charm and decides what a failure costs, such as an injury. The list of skills is in Creator Tools' "Skills and gear".
- **Fights:** fight scenes come from the platform, not from your story, and have a fixed layout. When a fight ends, the player returns to the scene of your story where it began. A fight can injure characters.

Comparing character values with `<<if>>` only steers your story. It never costs a character anything.

### Test characters

To try a story with characters, add a scene called `TestCharacters` with up to 4 characters as a plain list (JSON), leader first. The editor's Test, Run here and Play put them into `$char` and `$lead`, as a real adventure does: fresh at every new scene, each with an `id` (`test1`, `test2`, ...), `name`, every Legend value and its equipment listed with the lower tiers and family ids (see "Characters"). Legend changes carry on to the next scene; anything else written into `$char` or `$lead` is gone there. In Test a change is plain addition on the pair's scale; the game also slows growth away from 0 and limits a story's points, so the same story may move a real character less. Going back in Test shows a scene with the party it had. The `TestCharacters` scene itself is left out of the story when it plays, so Run here can't start from it. When you submit, the party is checked and stored with your submission as its test party, apart from the scenes, for test runs on the server (Play on server); it never becomes a scene of the story. The scene is kept as you wrote it, with its place and size, for the reviewers. The starter template brings one test hero, Grimjaw. In a real adventure, the server brings in the players' characters instead.

```
[
  {"firstName": "Grimjaw", "lastName": "Ironfoot", "race": "dwarf", "gender": "m", "birthsign": "grit_stitch_brand",
   "might": 18, "agility": 9, "endurance": 17, "precision": 10,
   "will": 11, "insight": 8, "lore": 6, "presence": 7,
   "courage": 12, "honor": 8, "loyalty": 5,
   "class1": "none", "classLvl1": 0, "class2": "none", "classLvl2": 0,
   "prof1": "blacksmith", "profLvl1": 3, "prof2": "miner", "profLvl2": 2, "prof3": "none", "profLvl3": 0,
   "equipment": ["warhammer_1", "metal_head_armor_1", "metal_chest_armor_1", "metal_shield_1",
                 "pickaxe_2", "torch_2", "tinderbox_1", "rope_1"]},
  {"firstName": "Elara", "lastName": "Moonwhisper", "race": "elf", "gender": "f", "birthsign": "hearthfinder_sigil",
   "might": 6, "agility": 13, "endurance": 8, "precision": 11,
   "will": 14, "insight": 15, "lore": 20, "presence": 12,
   "wildkin": 10, "mercy": 6, "obscurity": 4,
   "class1": "none", "classLvl1": 0, "class2": "none", "classLvl2": 0,
   "prof1": "alchemist", "profLvl1": 4, "prof2": "hunter", "profLvl2": 2, "prof3": "none", "profLvl3": 0,
   "equipment": ["bow_2", "arrow_1", "dagger_1", "leather_chest_armor_1",
                 "healing_potion_2", "antidote_potion_1", "waterskin_1", "candle_1"]}
]
```

It holds data only, no commands, and is checked so a test party looks like a real one:

- **Party:** a list of 1 to 4 characters, and no more than `$meta_maxCharNum`.
- **Values:** every value above, no others; `name` is made from `firstName` and `lastName`. Legend values may be left out, and then count as 0.
- **Legend:** whole numbers from 0 to 100. In a pair only one side is above 0, fame and infamy too.
- **Names:** follow the character name rules.
- **Fixed lists:** `race`, `gender` (`m`, `f` or `d`) and `birthsign` come from the game's lists; professions are game professions or `"none"`, with levels 1 to 30 when set and 0 for `"none"`; `prof1` is never `"none"`, and no two professions come from the same group (as at character creation). Classes don't exist in the game yet, so `class1` and `class2` stay `"none"` with level 0.
- **Attributes:** whole numbers of at least 1, with the same budgets as character creation: Body (`might`, `agility`, `endurance`, `precision`) adds up to 4-100, Soul (`will`, `insight`, `lore`, `presence`) to 4-100, and both together to 33-104 (33 for the youngest characters, 104 at the peak age). Grimjaw above has 54 + 32 = 86, Elara 38 + 61 = 99.
- **Equipment:** existing item IDs with a tier, such as `"torch_2"`: a test character carries real items, so a family ID alone (`"torch"`) isn't one.

Before the story starts the editor asks the server to check the list (no login needed, nothing is stored), so Test needs a connection while a story has a `TestCharacters` scene; it refuses to start while the list has problems and says which. A party with problems refuses the submit, so the stored party is always one a test run can play with. A story without a `TestCharacters` scene has no test party. A reviewer who opens your submission gets your `TestCharacters` scene back as you wrote it, and saving their edits stores theirs. No scene may link to `TestCharacters`, and no other scene or `StoryInit` may replace `$char` or `$lead`.

## Accepted forms

### StoryInit

`StoryInit` sets up the story: the required `$meta_` values, your own starting values and the lists you want to use later. Lists may only be created here.

```
<<set $meta_title to "The Salt Road">>
<<set $meta_allowRunAway to true>>
<<set $water to 2>>
<<set $cursed to false>>
<<set $waterStatus to ["dying of thirst", "parched", "thirsty", "fine"]>>
<<set $inventory to ["rope", "torch"]>>
<<set $meta_endings to ["success:coast:reached_the_port", "failure:desert:out_of_water", "failure:ran_away"]>>
<<set $meta_genres to ["adventure", "survival"]>>
```

`$meta_endings` lists your story's endings (see "Endings"). `$meta_genres` lists 1 to 5 genres from the "Story Tags" on the Create page (`backend/data/story-genres.json`), such as `adventure`, `horror` or `other`, each once; players find your story by them.

`$meta_allowRunAway` is always `true` in `StoryInit`: every adventure starts with the Run away button offered. A scene may switch it off for itself (see "Run away").

`$meta_quest` marks a practice story, the quests' (from Quest 18): `<<set $meta_quest to true>>` in `StoryInit`, `true` or `false` only, left out in a real story. Submitted, a practice story shows "Quest" across its cover in the Library, never counts as your one free story, is never approved and is deleted by itself when its 7 days of grace end. A real story with it left on can't be approved: set it to `false` and submit again.

### Variables and maths

```
<<set $gold to $gold + 5>>
<<set $gold -= 2>>
<<set $hasSword to true>>
<<set $mood to "angry">>
<<set $a to 1, $b to 2>>
<<set $torch = 3>>
<<set _roll to random(1, 6)>>
<<set $guard to either("asleep", "awake")>>
```

- Story variables start with `$`, temporary ones (only for this scene) with `_`.
- Values: whole or decimal numbers, `true`/`false`, and text in quotes. Quoted text can't contain `< > [ ] { } $ \`, backquotes or `@@` - except the variable name a choice stores into, such as `"$path"` in `<<radiobutton "$path" "north">>`.
- Maths: `+ - * / %` and brackets; changes with `to` (or `=`, the same), `+=`, `-=`, `*=`, `/=`. Several changes in one `<<set>>` or one link's `[ ]` part are separated with a comma. `=` only sets a value: in a condition, compare with `is` (see "Conditions").
- Functions: `random(min, max)`, `either(a, b, ...)`, `visited("Scene")`, a list's `.includes(value)` and `.length`. No others.

### Conditions

```
<<if $gold gte 10 and not $cursed>>You are rich.<<elseif $gold gt 0>>You have a little.<<else>>You are broke.<</if>>
<<if $inventory.includes("rope")>>You tie the rope to the rock.<</if>>
<<if visited("Well")>>You have been to the well before.<</if>>
<<switch $guard>><<case "asleep">>The guard snores.<<case "awake">>The guard watches you.<<default>>The post is empty.<</switch>>
```

Comparisons: `is`, `isnot`, `gt`, `gte`, `lt`, `lte` (or `==`, `!=`, `>`, `>=`, `<`, `<=`); combine with `and`, `or`, `not`.

### Showing values

```
You carry <<print $gold>> gold.
You carry $gold gold.
You are <<print $waterStatus[$water]>>.
```

Every shown value appears as plain text, exactly as stored.

### Links and images

```
[[Next]]
[[Go north|North]]
[[Walk north->North]]
[[North<-Head north]]
[[Drink|Well][$water to 3]]
<<if $hasKey>>[[Unlock the door|Hall]]<<else>>[[Try the door|Locked]]<</if>>
<<if $hasKey>>[[Open the door|Hall]]<<else>>[[Open the door|Locked]]<</if>>
[img[oasis.webp]]
[img[gate.webp][Gate]]
<<area 0.10 0.20 0.30 0.40 [[Gate]]>>
<<area 0.55 0.20 0.45 0.80 [[Climb the wall->WallTop]]>>
<<area 0.10 0.70 0.30 0.20 [[Well]] "glow">>
```

- Destinations are always written out: a scene name, never a variable.
- **Loose scenes** (2026-12-21): a scene no way leads to, from the start or from `Retreat`, is only a warning ("unreachable from the start passage or Retreat"). The story is accepted with it, also when the scene is a dead end without `$isEnding`; players never see it, and a test run doesn't count it. Its commands and links follow all the other rules.
- Every link and button a scene shows at the same time has its own text (`[[Cave]]` counts as the text "Cave"; upper and lower case and extra spaces don't make a difference). The player's choice comes back to the server as its text, never as where it leads, so two choices with the same text side by side would be ambiguous. The same text is fine in different branches of one `<<if>>` or `<<switch>>` (`<<if>>`, `<<elseif>>`, `<<else>>`; each `<<case>>` and `<<default>>`), since only one of them is ever shown: "Open the door" leading to `Hall` with the key and to `Locked` without it. Not in two separate `<<if>>`s, which can both be true, nor once inside an `<<if>>` and once outside it. Links and buttons don't go inside `<<for>>`, which would show them once per character. Hotspots and image links have no text of their own and aren't counted. Radio buttons, checkboxes and options count too (see Choices): no two choices in a scene share a text.

Not accepted:

```
[[Go on|Cave]] [[Go on|Camp]]
[[Cave]] <<button "Cave" "Camp">><</button>>
<<if $a>>[[Rest|Camp]]<</if>> <<if $b>>[[Rest|Inn]]<</if>>
<<if $hasKey>>[[Open the door|Hall]]<<else>>[[Open the door|Locked]]<</if>> [[Open the door|Yard]]
<<for _i, _c range $char>><<button [[Help|Camp]]>><</button>><</for>>
```
- Link and button texts are plain words: letters, digits, spaces and `. , ! ? ' : ; -` (typographic quotes, dashes and `…` too, but no straight `"`). SugarCube runs a link's text as program code before showing it, so brackets, `=`, `+`, `$`, `_` and the like are refused there.
- The part in the second brackets (`[$water to 3]`) runs when the player clicks.
- Images are uploaded files from the story's Images list, written as the plain file name: a name of letters, digits, `_` and `-`, then `.webp`, `.png` or `.jpg`, like `[img[gate_open.webp]]`. No folders, web addresses, `data:` images, variables or tooltips (`[img[text|file]]`), and every image must be uploaded before you submit. An image may sit inside `<<if>>` to show it only sometimes; put its `<<area>>` lines in the same branch. The clickable areas always belong to the top-most picture of the scene.
- Nothing else may show a picture: no `<img>`, `<svg>`, `<picture>` or media tags, no `src=`, and no `url(...)` or `@import` in styles. Scenes tagged `Twine.image` aren't accepted.
- `<<area>>` makes a clickable area on the scene's image (the first one, if there are several). The editor's hotspot tool writes these lines at the end of the scene: x, y, width and height as fractions of the image size with two decimals, then the link. A label that differs from the scene name is written as `[[Label->Scene]]`. Players never get that label: the platform reports a tap on an area without its text, so areas may share a text with each other or with a link.
- An area may take a class of your own after its link, in quotes, like `"glow"` (decided 2026-12-28): one word of up to 40 letters, digits, `-` and `_`, starting with a letter, written by the Hotspot window's class field. Style it in the Story Stylesheet like any class of yours - a glow, a frame, a pulse - since areas are otherwise invisible to players. The look is yours, the place and size the platform's: the area stays where it was drawn, can't be moved, hidden or made unclickable, and its animations stand still for players who turn motion down. The platform's names (`passage`, `error-view`, `wud-...`) are refused.
- An area lies on the picture: a scene with `<<area>>` shows a picture, and each area stays inside it - x and y from 0, width and height above 0, x + width and y + height at most 1 (0.01 more is accepted, as two rounded numbers may add up past the edge). An area off the picture or a scene without one is refused.

Not accepted:

```
<<area 0.10 0.20 0.30 0.40 [[Gate]]>>
[img[gate.webp]] <<area 0.80 0.20 0.30 0.40 [[Gate]]>>
[img[gate.webp]] <<area 0.10 0.20 0 0.40 [[Gate]]>>
[img[gate.webp]] <<area 0.10 0.20 0.30 0.40 [[Gate]] "wud-hotspot">>
[img[gate.webp]] <<area 0.10 0.20 0.30 0.40 [[Gate]] "two words">>
[img[gate.webp]] <<area 0.10 0.20 0.30 0.40 [[Gate]] glow>>
```

### Buttons

```
<<button [[Go to the cave|Cave]]>><</button>>
<<button [[Take the sword|Cave]]>><<set $hasSword to true>><</button>>
<<link [[Rest|Camp]]>><<set $water -= 1>><</link>>
<div class="row"><<button [[Enter the cave|Cave]]>><</button>><<button [[Sit down|Camp]]>><</button>></div>
```

- Write where a button or link leads as a `[[link]]` inside it, so the editor draws the line to that scene.
- Button and link texts are written out, never built from variables.
- Between the opening and the closing tag: `<<set>>` and `<<if>>`. They run when the player clicks, before the story moves on.
- Also accepted: the destination as quoted text, `<<button "Go to the cave" "Cave">>`, and `<<goto "Scene">>` between a button's or link's tags. Neither draws a line in the editor, but both count as the scene's ways on (a scene whose only exit is such a button is no ending). `<<goto>>` is only allowed there, so a scene never jumps on its own. The scene must exist, and it is never `LastResort`.

### Skill checks

```
<<check climb_up hard "Climb the cliff" [[Cliff top]] [[Cliff bottom]]>>
<<check climb_up hard pick "Send a climber up" [[Cliff top]] [[Cliff bottom]]>>
<<check swim fair party "Swim the river" [[Far bank]] [[Swept away]]>>
<<check might easy "Lift the stone" [[Under the stone]] [[Strained]]>>
<<if $rope>><<check climb_down fair "Climb down" [[Ledge]] [[Fallen]]>><<else>>[[Climb down|Long way]]<</if>>
```

- A check (accepted 2026-12-29): the skill, the level, who takes it, the button's text, then two scenes - the first where it goes on after a success, the second after a failure. The skills are those of Creator Tools' "Skills and gear" (and the eight attributes, such as `might`), the levels `easy`, `fair`, `hard` and `insane`. Who takes it: nothing for the lead, `pick` when there is time and the player chooses, `party` for the whole party in one roll.
- The server rolls it with the hero's values and gear, and the failure's harm is the platform's. The player sees the button's text with the level beside it, never the skill or the scenes. In the editor's own Test, Run here and Play there is no roll: the button is shown as players see it but does nothing, and [✓] and [✗] after it lead to the first and the second scene, so you can walk both ways. Play on server rolls for real, with your test characters.
- The button's text is plain words and counts as a choice like a link's: no other choice the scene shows at the same time has the same text. A scene may hold several checks beside its other choices; not inside `<<for>>`, nor between a button's tags.
- The two links are scene names only, two different scenes, neither the check's own. No way on from the failure scene leads straight back to the check's scene: a failed check can't be tried again at once (the way back may go through another scene, and then the check is offered again, as hard as before).
- Dark skills only in a story that warns its players (refused otherwise since 2026-12-29): `torture` and `punish` need the genre `gore` in `$meta_genres`, and `use_poison`, `tempt`, `raise_dead`, `possess`, `drain`, `curse` and `dominate` the genre `evil`. So `<<check torture hard "Make him talk" [[He talks]] [[He laughs]]>>` is accepted with `<<set $meta_genres to ["gore", "mystery"]>>` in `StoryInit`, and refused with `<<set $meta_genres to ["mystery"]>>`.

Not accepted:

```
<<check fly hard "Fly over" [[Far side]] [[Fallen]]>>
<<check climb_up tough "Climb the cliff" [[Cliff top]] [[Cliff bottom]]>>
<<check climb_up hard lead "Climb the cliff" [[Cliff top]] [[Cliff bottom]]>>
<<check climb_up hard "Climb the cliff" [[Cliff top]]>>
<<check climb_up hard "Climb the cliff" [[Cliff top]] [[Cliff top]]>>
<<check climb_up hard "Climb the cliff" [[Scene]] [[Cliff bottom]]>>
<<check climb_up hard "Climb the cliff" [[Up->Cliff top]] [[Cliff bottom]]>>
<<check climb_up hard "Climb the cliff" [[Cliff top]] [[Cliff bottom]]>> [[Climb the cliff|Path]]
<<for _i, _c range $char>><<check swim fair "Swim" [[Far bank]] [[Swept away]]>><</for>>
```

### Loot

```
<<loot crypt medium>>
<<loot forest low>>
<<if $hasKey>><<loot noble_house high>><<else>>The chest stays shut.<</if>>
<<set $isEnding to "success:tomb_opened">><<loot ruined_temple epic>>
```

- A find (accepted 2026-12-31): the place, then the level. The server rolls what lies there when the party gets to the scene, in things of the story's tier or one beside it, and shows it beside the scene; where the command stands the player sees nothing. The places (`forest`, `shipwreck`, `tavern`, `battlefield`, `crypt`, `rune_circle` and 37 more) are listed in Creator Tools' Handbook ("Loot"), the levels are `low`, `medium`, `high` and `epic`.
- Loot is always random: a story names no item, no tier and no amount, here or anywhere else. The writer doesn't know what drops, so the scene's text promises nothing ("Something glints between the bones"); the review reads for it. What the tale itself needs is a value of the story, not loot.
- The level sets what a find is worth, the place only what kind of things it holds. A run has 8 loot points: `low` takes 1, `medium` 2, `high` 3, and once they are used up only a few old coins are left, in the end nothing. A story may hold as much loot as it likes, on every way.
- `epic` is the reward of a success: only in a scene that sets `$isEnding` to a `success`, once per run and on top of the 8 points. Where an ending scene ends differently by a condition, it drops only in the success.
- Each place and level of a scene gives once per run: a scene that comes back has been searched. So the same line stands in a scene only once, except in different branches of one `<<if>>` or `<<switch>>`. Not inside `<<for>>`, nor between a button's or link's tags (lead to a scene of its own), nor in `LastResort`.
- In the editor's own Test, Run here and Play a small note shows the writer where loot drops, and nothing is rolled. Play on server rolls it for the test characters, as for a player's first run of the story; nothing of it reaches a real character. Real adventures come later.

Not accepted:

```
<<loot ruined_temple epic>>
<<loot crypt>>
<<loot crypt huge>>
<<loot treasury low>>
<<loot crypt medium rope>>
<<loot $place low>>
<<loot "crypt" "low">>
<<loot crypt low>> <<loot crypt low>>
<<for _i, _c range $char>><<loot crypt low>><</for>>
<<button [[Search|Coffin]]>><<loot crypt low>><</button>>
```

### Random jumps

```
<<button "Run for it">><<goto `either("P1", "P7", "P8")`>><</button>>
<<button "Turn the page">><<goto `"P" + random(1, 30)`>><</button>>
<<button "Dive in">><<set $roll to random(1, 100)>><<if $roll lte 20>><<goto "Pearl">><<else>><<goto "Shore">><</if>><</button>>
```

- `` `either("P1", "P7", "P8")` `` goes to one of the listed scenes, each equally likely.
- `` `"P" + random(1, 30)` `` goes to one of the scenes `P1` to `P30`, each equally likely; every one of them must exist. A range reaches at most 200 scenes, and the text in quotes may also be empty, for scenes named `1` to `30`.
- The backquotes are needed: without them SugarCube reads the pick as a scene name and never jumps. These two shapes are the only backquotes accepted, with written-out scene names and whole numbers only.
- For uneven odds, roll a number and pick the scene with `<<if>>`, as in the third line.
- Like every `<<goto>>`, a random jump sits between a button's or link's tags.
- A number rolled in the scene's own text, like `<<set _win to random(1, 6)>>` before an `<<if>>` that shows a win or a loss, stays as the player saw it: when the player clicks, the server rolls the scene's dice the same way again, so the choice clicked is the one the player saw. A roll inside a button or link is new each time the player clicks it.

Not accepted:

```
<<button "Run for it">><<goto either("P1", "P7", "P8")>><</button>>
<<button "Turn the page">><<goto "P" + random(1, 30)>><</button>>
<<button "Go">><<goto `"P" + $page`>><</button>>
<<button "Go">><<goto `"P" + random(1, 500)`>><</button>>
<<button "Go">><<goto `either("P1", "P1")`>><</button>>
```

### Choices

```
<label><<radiobutton "$path" "north">> North</label>
<label><<radiobutton "$path" "south">> South</label>
<label><<checkbox "$careful" false true>> Move carefully</label>
<<listbox "$weapon">><<option "Sword" "sword">><<option "Bow" "bow">><</listbox>>
<<cycle "$stance">><<option "Defensive" "defensive">><<option "Bold" "bold">><</cycle>>
[[Continue|Next]]
```

Players only pick from the options you wrote; they never type anything. Each radio button and checkbox sits inside its own `<label>`, with plain words as its text (like a link's text) and nothing else in it. Every text a player can pick appears once among what a scene shows at the same time: link and button texts, radio button and checkbox labels, and the options of drop-downs and cycles, also across different lists, because the player's pick comes back as its text. As with links, the same text may stand in different branches of one `<<if>>` or `<<switch>>`. A choice stores into your own story variable (never `$char`, `$lead`, `$isEnding` or a `$meta_` value). Also accepted: `checked` or `autocheck` after a radio button or checkbox, `autoselect` after the variable of a listbox or cycle, and `selected` after an option.

Options are always written out with `<<option>>`. `<<optionsfrom>>` isn't accepted: its texts would come from a variable while the story is played, so the check couldn't read them. For options that change during the story, put radio buttons inside `<<if>>`, like `<<if $hasRope>><label><<radiobutton "$tool" "rope">> Rope</label><</if>>`.

Not accepted:

```
<<radiobutton "$path" "north">> North
<label><<radiobutton "$path" "north">></label>
<label><<radiobutton "$path" "north">> $direction</label>
<label><<radiobutton "$path" "north">><<radiobutton "$path" "south">> North or south</label>
<label><<radiobutton "$a" true>> Yes</label> <label><<radiobutton "$b" true>> Yes</label>
<<listbox "$weapon">><<option "Sword" "a">><</listbox>> <<cycle "$stance">><<option "Sword" "b">><</cycle>>
<label><<checkbox "$rest" false true>> Rest</label> [[Rest|Camp]]
<<listbox "$item">><<optionsfrom $inventory>><</listbox>>
```

### Legend

Every character has 20 Legend values from 0 to 100, in 10 pairs: `fame`/`infamy`, `renown`/`obscurity`, `faith`/`heresy`, `honor`/`shame`, `loyalty`/`treachery`, `mercy`/`cruelty`, `courage`/`cowardice`, `favour`/`disgrace`, `purity`/`corruption`, `wildkin`/`despoiler`.

```
<<if $lead.fame gte 30>>The guards wave you through.<</if>>
<<set $lead.mercy += 3>>
<<set $char[1].cruelty += 2>>
<<for _i, _c range $char>><<set _c.cowardice += 2>><</for>>
```

- Change a Legend value only with `+=` or `-=` and a whole number: on `$lead`, on `$char[1]` and so on, or on `_c` in a `range $char` loop. Never with `to` or `=`.
- The server applies every change with the Legend rules: a pair is one scale (fame and infamy too), so raising one side first wears the other down; high values grow slowly (away from 0, a change moves its full size up to 50, half of it from 50, a third from 70, a quarter from 90, while a step back toward 0 always counts in full); and some changes echo into other values. A real run can therefore end with other numbers than the editor's Test, which only adds on each pair's scale (0-100) with no slowing, echoes or point limit.
- The platform moves Renown too: every adventure started adds 1 Renown to each hero, and Renown fades by about a point a week; once it is 0, Obscurity grows instead. Neither counts toward your story's pairs or points.
- **Focus:** a story changes at most 2 pairs. The submit check refuses a third. Only the changes your story writes count: echoes that the Legend rules add (such as cruelty raising infamy) don't, and reading any value is always fine.
- **Most a story can change:** for each pair, add up the sizes of all the changes your story writes for it, counting each written change once. That total, but never more than 10, is the most your story can ever move that pair for one character. The first time a character plays your story, the server sets these points aside, without showing them. Every change uses up its size, and a change bigger than what's left moves only what's left. Once a pair's points are spent, nothing in your story changes it for that character again, also not on a replay.
- A change counts as soon as its scene plays, and stays even if the run ends in `Retreat` or `LastResort`.
- `Retreat` costs no Legend by default. You may set a small price there, such as 1 cowardice; it counts like any other change.

### Endings

```
<<set $isEnding to "success">>
<<set $isEnding to "success:title:won_baron_title">>
<<set $isEnding to "failure:captured">>
<<set $isEnding to "failure:fled_the_crypt">>
```

Every scene without links ends the story and sets `$isEnding` to how the run ends:

| Value | Written by | Where | Run |
|---|---|---|---|
| `success` | author | endings of the main story | spent |
| `failure` | author | endings of the main story, and every ending of the `Retreat` story | spent |
| `lastresort` | author | the `LastResort` scene, which must set it, and nowhere else | given back |
| `fallen` | platform | every member is dead | spent |
| `abandoned` | platform | no click for days | spent |

- A `success` or `failure` may carry a name after a colon, such as `"failure:fled_the_crypt"`, or a group and a name, such as `"success:title:won_baron_title"` and `"success:title:won_lord_title"`. Each part is a word: a letter first, then letters, digits, `_` or `-`, at most 40 characters. Both are optional; at most a group and a name.
- The `Retreat` story ends only in failures: running away is a failure like any other, counted with the main story's. Only the platform's Run away button opens `Retreat`, so no scene may lead to it, not even one of the Retreat story; the click counts in the character's run-away stat (`adventureRunAway`), and the ending needs nothing more.
- Every story needs at least one `success` ending.
- List every `success` and `failure` ending once (the Retreat story's too) in `StoryInit`, as words, no sentences: `<<set $meta_endings to ["success:title:won_baron_title", "success:title:won_lord_title", "failure:road:out_of_food", "failure:road:out_of_water", "failure:ran_away"]>>`. Every ending a scene sets must be in the list. A name is never also a group: `"success:title"` and `"success:title:won_baron_title"` can't both be listed. `lastresort` isn't listed. A listed ending no scene sets is a note for the reviewer.
- An ending scene may end differently by a condition: `<<if $gold gte 10>><<set $isEnding to "success:rich">><<else>><<set $isEnding to "failure:poor">><</if>>`.
- Only an ending scene sets `$isEnding`, in its own text when it is shown (an `<<if>>` is fine), never by a click: not in a link's `[ ]` part and not between a link's or button's tags. Nothing removes it (`<<unset>>`), nor any other of the platform's values. Before the ending scene it isn't set at all.
- `StoryInit` never sets `$isEnding`, and `true` and `false` aren't used any more.
- Every `success` or `failure` ends the run and uses up the play, also one in the Retreat story; `LastResort` gives the play back.

**What endings open (decided 2026-11-24, not built yet).** Recording each character's endings, follow-up stories and the story list's symbols come next. Only `$follows` is checked already: a story never sets it.

- A `success` or `failure` belongs to the character that played it; in a party, every member gets it. Deleting a character wipes its endings with the rest of its story history and its Legend.
- The story list in the characters section shows, for the selected character, a symbol on each story it ended - one for success and one for failure, with how often - and when opened, the endings it reached. Nobody else sees them.
- A Legend price for running away is up to you (see "Legend"). `lastresort` isn't recorded for the character and gets no symbol; it is kept only for the platform's error analysis.
- A follow-up story names the endings it continues, in its own `StoryInit`: `<<set $meta_follows to ["<id of the earlier story>:success:dragon_slain", "<id of the earlier story>:success:dragon_tamed"]>>`. Any one of the entries opens it. In a party, the endings of the character selected to start it (the lead) count. Every submitted and live story shows its id with a copy button.
- When the story starts, the platform stores the ending that opened it in `$follows`: the first entry the lead's endings fit, exactly as you wrote it, story id included, such as `"<id of the earlier story>:success:dragon_slain"`. So a follow-up to two different stories can tell which one opened it. Your scenes can use it: `<<if $follows is "<id of the earlier story>:success:dragon_slain">>The village still sings of the dragon you killed.<<elseif $follows is "<id of the earlier story>:success:dragon_tamed">>Your dragon circles above the village.<</if>>`. Your story only reads `$follows`, never sets it. Add an `<<else>>` with a general intro too, since a reviewer may add entries later. In test runs, the test party's lead can carry `"follows"` with one of your entries to try each branch.
- `<id>:success` means any success of that story, and `<id>:success:title` any ending of the group `title`. A more specific entry (a group, a named ending or a failure) must be one of the earlier story's endings or groups; the check confirms it without naming the others. Anyone who runs away reaches your Retreat story's failures, so name one apart (`failure:fled_the_crypt`) when a follow-up should open only for those who fled. Nobody has to have played the earlier story to follow it, but the platform never hands out its tags: it shows a tag only to characters who reached it.
- A reviewer may add entries that fit the story, with Save review.
- A follow-up is approved only once the earlier story is live.
- In the story list, a follow-up the selected character can't start yet is shown locked but still with its images, so the player gets a glimpse, and with a link to each earlier story so the player can play that one first. The hint names only the earlier stories, never a named ending: "Play The Salt Road first", or "Opens after another ending of The Salt Road" when the character already played it. The server refuses to start a locked follow-up too.


### Run away

The platform's Run away button leads into your `Retreat` story. It is offered in every scene of the main story, as `StoryInit` starts it with `$meta_allowRunAway` set to `true`, and never inside the Retreat story. A scene may switch it off for itself with `<<set $meta_allowRunAway to false>>` (an ambush, a locked cell); the next scene offers Run away again by itself. Any scene may switch it off, as many in a row as you like, and any story may loop with no way out (decided 2026-12-13): a player who feels stuck can always leave by the platform's Break the thread, which tells us what went wrong. Warn the player clearly before they enter a part of the story without Run away, be it one scene or several in a row (a threat spoken aloud, the signs of an ambush, a door that will not open again): the last scene before it still offers Run away, their last chance to take it or to prepare. The check can't see a warning; the review reads for it (2026-12-23). A story that traps its players may be taken from the shelf.

- The switch stands on its own in the scene's text, anywhere in it (the top is easiest to read), never inside an `<<if>>` or `<<switch>>` and never from a click. For an ambush that happens only sometimes, lead to a scene of its own that switches it off (decided 2026-12-12).

### Layout

```
<div class="row">[[Left|L]] [[Center|C]] [[Right|R]]</div>
<<nobr>>
These lines
are shown as one.
<</nobr>>
<!-- A note for yourself: players never see it. -->
<<button [[Rest|Camp]]>><!-- also between a button's tags --><<set $water -= 1>><</button>>
```

Comments (`<!-- ... -->`) go anywhere in a scene, on one line or several, but never inside a command's `<< >>`.

### Widgets and includes

Write a piece once and use it in many scenes. Before the check reads your story, the server pastes each widget call and each `<<include>>` in where it stands, and players play the story pasted that way. The examples show several scenes, each starting with `:: Name`, as in a `.twee` file.

```
:: Tables [widget]
<<widget "rollgoto">>
<<set $roll to random(1, 100)>>
<<set $result to $roll + _args[0]>>
<<if $result lte 40>><<goto "Hall">>
<<elseif $result lte 90>><<goto "Pit">>
<<else>><<goto "Treasure">>
<</if>>
<</widget>>

:: Cellar
The stairs end in darkness.
<<link "Venture deeper">><<rollgoto 10>><</link>>
```

```
:: Party
Your companions follow you in silence.

:: Road
The road winds north.
<<include "Party">>
[[Go on|Inn]]
```

- A widget is defined in a scene tagged `widget` that holds nothing but `<<widget "name">> ... <</widget>>` definitions. Its name is letters, digits, `_` and `-`, never one of SugarCube's own commands (`link`, `set`...). Call it by its name, like `<<rollgoto 10>>`, also between a link's or button's tags.
- Arguments are written out: numbers, quoted text, `true` or `false`. Inside the widget they are `_args[0]`, `_args[1]`...; `_args[0]` on its own in the text shows the value. Not `$args`, `_args.length` or the like, and no container widgets (`_contents`).
- `<<include "Party">>` (or `<<include [[Party]]>>`) pulls a scene in where it stands. A scene that is only pulled in and that nothing leads to is a part of others, not a scene of its own: it needs no way on and no ending.
- `PassageHeader` and `PassageFooter` are put before and after every scene the player sees, `Retreat` and `LastResort` included. A link in them is a way on from every scene, also from your endings, which must be dead ends.
- Every rule of this document holds for the pasted text, where it is used: a `<<goto>>` from a widget only between a link's or button's tags, a choice text a widget brings in twice is the same text twice, a Legend change in a widget counts at every call. A finding names the line of the call and the line in the widget or scene it came from.
- Temporary values (`_name`) set in a widget are the calling scene's own, as in SugarCube.
- Up to 3 deep (a widget that calls a widget that pulls in a scene), never calling itself. With everything pasted in, a scene holds at most 64 KB of text and the whole story 512 KB.
- What can't be pasted stays as you wrote it and makes the story wait: a scene name or an argument held in a variable (`<<include $where>>`, `<<rollgoto $depth>>`), a widget that calls itself or goes deeper.

## HTML

Allowed tags: `p`, `br`, `div`, `span`, `b`, `strong`, `i`, `em`, `u`, `s`, `small`, `mark`, `sup`, `sub`, `h1` to `h6`, `ul`, `ol`, `li`, `dl`, `dt`, `dd`, `blockquote`, `hr`, `label`, `figure`, `figcaption`, tables (`table`, `caption`, `thead`, `tbody`, `tfoot`, `tr`, `th`, `td`) and fold-outs (`details`, `summary`; the tags after `label` accepted since 2026-12-28). The only attribute is `class`, and on a table cell also `colspan` and `rowspan`, a whole number from 1 to 99; style things in the story stylesheet. A fold-out opens and closes in the player's browser without a click to the server, and what it holds is in the page before it opens: no secrets in it. With a class of your own and three rules in the stylesheet it becomes a link that gives way to its text, as SugarCube's `<<linkreplace>>` would: `.reveal summary { list-style: none; color: #68d; cursor: pointer; }`, `.reveal summary::-webkit-details-marker { display: none; }` and `.reveal[open] summary { display: none; }` (Quest 12, Reveal on a Click).

```
<h4>The pack</h4>
<table class="pack"><tr><th>Item</th><th>Weight</th></tr><tr><td>Rope</td><td>2</td></tr><tr><td colspan="2">Carried by the lead</td></tr></table>
<figure class="panel">[img[gate.webp]]<figcaption>The old gate</figcaption></figure>
<details><summary>The letter</summary>Meet me at the mill when the <mark>third</mark> bell rings.</details>
<dl><dt>Rope</dt><dd>Fifty feet, frayed at one end.</dd></dl>
H<sub>2</sub>O, the 3<sup>rd</sup> day
```

Other tags and attributes are notes: the story is accepted, and the reviewer decides. The classes `passage` and `error-view`, classes starting with `wud-`, and the ids `passages`, `story` and `ui-...` are the platform's and refused: the engine finds the scene, its clickable image areas and its error box by them. Not allowed: links (`<a>`), images (`<img>`, use `[img[...]]`), forms and inputs, `<script>`, `<style>`, `<iframe>`, and any `on...` attribute. HTML comments (`<!-- -->`) are fine in scene text, but not inside a command.

## Stylesheet

Any normal CSS is fine. Not allowed: `url(...)`, `image-set(...)`, `image(...)`, `cross-fade(...)`, `element(...)`, `@import`, `@font-face`, `@namespace`, `expression(...)`, `behavior`, `-moz-binding` and `javascript:`, because they load things from outside the story or run code; also backslash escapes (they can hide the words above), `<`, and `!important` (decided 2026-12-27): the platform's own rules must always win. Its defaults give way without it to a rule of yours that is at least as specific: `.passage img` or `.row img` beats the default for pictures, a plain `img` doesn't. The story is shown in its own frame, so its styles can't change the rest of the app.

The platform insets the text 20px from both edges, and pictures span the full width. Change the inset, from 0 to 48px, with `:root { --scene-gutter: 0px; }` (0 puts the text flush with the edges); you need no `.passage` padding or `.passage img` rules for it. A picture with clickable areas always spans the full width and fills its frame exactly, so the areas stay on it; plain pictures you may lay out with your own classes, such as two side by side: `<div class="row">[img[a.webp]][img[b.webp]]</div>` with `.row { display: flex; gap: 8px; }` and `.row img { width: 50%; margin: 0; }`. You may style the scene itself with `.passage` (also `#passages` and `#story`), except its side padding, which follows `--scene-gutter`. The platform's buttons (Run away, Settings) are drawn outside the story's frame, so no style reaches them. Refused are the platform's parts inside the scene: the clickable image areas (`.wud-...`; give an area a class of your own to style it, see "Links and images"), the error box (`.error-view`), SugarCube's side bar (`#ui-...`), and selectors on `[data-passage]`, `[data-tags]`, `[class...]` or `[id...]`, which could reach them too.

## Story name and tags

- `$meta_title` in `StoryInit` is the title players see, in the story list and on the review page. Letters, digits, spaces and `- ? ! & '` only, at most 80 characters, so it fits a story card. The starter template's "My Wudlands Story" is refused: give your story its own title. The story's name is your own label in the library.
- The story's name (Story > Rename) is plain words, like a link text: letters, digits, spaces and `. , ! ? ' : ; -`, at most 100 characters. SugarCube shows the name in its sidebar as markup, so `<`, `[`, `$` and the like could run there; a backslash or a line break stops the story from starting.
- Tags are single words without spaces (the editor turns a space into `-`). SugarCube splits a scene's tags at spaces, so one tag `x widget` would make it a widget scene.
- The genres are listed in `StoryInit` as `$meta_genres` (see "StoryInit"). Twine's own story tags and scene tags aren't read for them; they stay yours, for sorting your library.
- The story's own settings have the kinds the editor gives them: text for the stylesheet and the Story JavaScript, a list of tags, colour names for tag colours.

## Special scenes

- Every story begins at the scene called `Start` (decided 2026-12-17). The editor's green rocket marks where the story begins: Passage › Start Story Here moves it, handy for testing from another scene, but a story is refused until the rocket stands on `Start` again. Refused too: a story without a scene called `Start`.
- `StoryInit`, `Retreat` and `LastResort` are the only special scenes (see the submission rules for Retreat and LastResort), plus `TestCharacters`, the test party, which is stored apart from the scenes on submit (see "Test characters").
- `StoryInit` only sets up values: `<<set>>`, `<<if>>` and `<<switch>>`, and at most one picture, the story's cover in the story list, like `[img[cover.webp]]`. The cover is optional; a story without one gets the platform's own, with its title and `[placeholder]` on it. Paint the title on your cover: the Library shows the picture alone, with only the time left at the top and your short wallet address at the bottom, both in the middle. Everything else is on the back. Upright pictures (3:4 or 2:3) fit best; keep the title out of the top and bottom 100 px of a 600 px wide picture.
- Refused: scenes tagged `script` or `stylesheet`, in any letter case. SugarCube plays such a scene as an ordinary scene in a Twine 2 story, so whatever is hidden in it - code in a link's text that would pass as CSS - runs; JavaScript goes in the Story JavaScript, styles in the Story Stylesheet. Also media scenes (`Twine.image`, `Twine.audio`, `Twine.video`, `Twine.vtt`).
- `PassageHeader` and `PassageFooter` are put around every scene the player sees (see "Widgets and includes").
- The story waits for: `PassageReady`, `PassageDone`, `StoryInterface`, `StoryCaption`, `StoryMenu`, `StoryBanner`, `StorySubtitle`, `StoryAuthor`, `StoryShare`, `StoryDisplayTitle`, scenes tagged `init`, and scenes tagged `widget` that hold anything but widgets that can be pasted.
- The Story JavaScript may hold JavaScript, but then the story waits until there are rules for JavaScript; SugarCube's system names are refused there too. The platform adds what it needs, such as `<<area>>`, itself.

## Not accepted

What each one weighs is explained in "How the check decides".

| Example | Why | Weight | Use instead |
|---|---|---|---|
| `<<script>>`, `<script>` | JavaScript goes in the Story JavaScript | Refused | The forms above |
| Code in the Story JavaScript | There are no rules for it yet | Waits | The forms above |
| `<<run ...>>` | JavaScript goes in the Story JavaScript | Refused | `<<set>>` |
| `<<if Config.debug>>` | Reaches into SugarCube's system | Refused | - |
| `onclick="..."` or another `on...` attribute | JavaScript goes in the Story JavaScript | Refused | `<<button>>`, `<<link>>` |
| `<<textbox>>`, `<<textarea>>`, `<<numberbox>>` | Players never type text | Waits | Choices |
| `<<goto $target>>`, `[[Go|$target]]`, `<<include $where>>` | Destination built from a variable | Waits | Written-out scene names, or a random jump (see Random jumps) |
| `<<goto "Scene">>` outside a button or link | Scene jumps on its own | Waits | A link or button |
| `<<timed>>`, `<<repeat>>`, `<<type>>`, audio | Needs a live browser | Waits | - |
| `<<linkreplace>>`, `<<append>>`, `<<replace>>` and similar | Changes the page without a new scene | Waits | A link to a new scene; for text alone, a fold-out (see HTML) |
| `<<back>>`, `<<return>>` | The server controls the way back | Waits | A link |
| `<<set $list to [...]>>` outside `StoryInit` | Lists are created in one place | Waits | Create it in `StoryInit` |
| `<<set $meta_mercy += 3>>` | Legend belongs to each character | Waits | `<<set $lead.mercy += 3>>` |
| `<<set $isEnding to true>>`, `<<set $isEnding to false>>` | An ending says how the run ends | Refused | `<<set $isEnding to "success">>`, `"failure"`, `"lastresort"` in LastResort |
| `<<set $isEnding to "retreat">>` | Running away is a failure | Refused | `<<set $isEnding to "failure">>` or a named one |
| `<<link "Claim the crown">><<set $isEnding to "success">><</link>>`, `[[Win\|Throne][$isEnding to "success"]]` | An ending is set when its scene is shown, never by a click | Refused | `<<set $isEnding to "success">>` in the ending scene's text |
| `<<unset $isEnding>>`, `<<unset $meta_title>>` | The platform's values are never removed | Refused | - |
| `<<if $ambush>><<set $meta_allowRunAway to false>><</if>>` | A scene switches Run away off as a whole | Refused | A scene of its own that switches it off, like `<<if $ambush>>[[Go on\|Ambush]]<<else>>[[Go on\|Road]]<</if>>` |
| `<<set $follows to "x">>` | The platform sets it when a follow-up story starts | Refused | Only read it |
| `<<if $gold = 5>>` | `=` sets the value instead of comparing it, so the condition is always true | Waits | `<<if $gold is 5>>` |
| `<<set $a to 1; $b to 2>>`, `[[Go\|Cave][$a to 1; $b to 2]]` | Changes are separated with a comma | Waits | `<<set $a to 1, $b to 2>>` |
| `<<set $lead.might -= 2>>` | Attributes only change through the platform's checks and fights | Refused | - |
| `"<<"`, `"[["` or `"$gold"` inside quoted text (other than a choice's variable name) | Could read as a command | Waits | Plain words |
| `[[alert(1)\|Cave]]`, `[[$name\|Cave]]` | SugarCube runs a link's text as code | Waits | Plain words, like `[[Go north\|North]]` |
| `@@color:red;text@@`, `/* comment */` | Not part of the rules | Note | A class and the stylesheet; `<!-- comment -->` |
| `<<set $gold to 5 <!-- note -->>>` | A comment inside a command | Waits | `<<set $gold to 5>> <!-- note -->` |
| `<<print "<<goto 'Cave'>>">>`, `<span class="<<print $mood>>">` | A command inside a tag | Waits | Commands between an opening and a closing tag |
| `<a href="...">`, `<img src="https://...">`, `url(...)` in CSS | Loads from outside the story | Refused | `[[...]]`, `[img[...]]` |

## How the server enforces this

1. **When a story is submitted**, the server reads every scene and checks each command, condition, link and HTML tag against these rules, without running anything (the `backend/story_rules/` package). A refusal names the scene, the line and an accepted form. Warnings are stored with the submission; the reviewer reads them, and a story with a warning that makes it wait isn't approved. The server also counts the Legend pairs the story changes and adds up its points per pair (stored as `legendPoints`), and checks and stores the test party (`backend/test_characters.py`). A reviewer's saved edits pass the same check, and Approve runs it once more, so a story submitted before a rule existed can't go live without it.
2. **While a story is played**, every shown value appears as plain text, the characters are put in fresh before every scene, Legend changes go through the Legend rules and the story's points, players can only click what the scene shows, and each click has a time limit.
