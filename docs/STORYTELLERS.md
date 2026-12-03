# The Wudlands — Storyteller's Guide

![The Wudlands Engine](/public/images/create/wudland-engine.jpg)

Welcome, Narrative Architect. The Wudlands engine lets you create branching, scene-driven adventures — complete with images, choices, stat checks, and multiple endings — without writing any code.

## How Adventures Work

Adventures are self-contained story add-ons: a scene graph of interconnected scenes, each with text, an optional image, and a set of player choices that lead to other scenes. The engine handles everything else — loading, validation, session management, rendering, and player routing. You focus entirely on the story.

## Writing Adventures with Twine

Adventures are authored using [Twine](https://snapcraft.io/twinejs), a free, open-source tool for creating interactive fiction. Twine gives you a visual map of your story's branching paths, making it easy to see how scenes connect, spot dead ends, and manage complex narratives.

You can use the integrated Wudlands twine browser editor. Twine lets you:

- **Visually map** your entire scene graph — drag, connect, and rearrange passages
- **Preview and playtest** your adventure before submitting
- **Manage branching complexity** — see at a glance where paths converge, diverge, or loop
- **Write rich scene text** with formatting, stat checks, and conditional content

The Wudlands platform provides a Twine story format that maps Twine passages directly to engine scenes, so what you build in Twine is what players experience in the game.

## Scene Structure

Every adventure is a graph of scenes, each identified by a unique id. The engine walks this graph one step at a time, driven by the player's choices.

### Required Scenes

Every adventure must include three special scenes:

- **start** — the normal starting point when a player begins the adventure
- **LastResort** — a fallback the engine uses if a scene link is broken or missing, so the player can always exit gracefully
- **retreat** — an always-available exit the player can use to leave mid-adventure

### Scene Content

Each scene can include:

- **Text** — the narrative content the player reads, supporting rich formatting
- **Image** — a single image reference with a CSS style preset applied at render time
- **Choices** — buttons the player clicks to move to the next scene, each pointing to a target scene id
- **Interactive elements** — checkboxes, radio buttons, and other inputs for richer player interaction
- **Ending flag** — marks the scene as a story conclusion (decrements play count)

### Branching & Flow

Any graph structure is valid: linear paths, branching trees, convergent storylines, loops, and combinations of all of these. Endless loops or completely isolated sections should be avoided unless the story specifically calls for them.

## Adventure Dependencies & Unlocks

Adventures can form chains. Each adventure may declare:

- **requires** — a list of other adventures the player must have completed before entering this one
- **unlocks** — a list of adventures that become available once the player completes this one

Locked adventures are displayed with their missing prerequisites listed, so players know what to do next.

## Image Specifications & Style Presets

Each scene may reference a single image by filename. At runtime, the frontend loads the image and applies CSS filters based on the scene's declared style preset. The exact visual style — dark, eerie, bright, washed-out — is controlled by the preset, not the raw image, so a single illustration can serve multiple moods.

## Image Hotspots (clickable regions)

A scene image can carry **clickable regions** that jump to another scene, exactly like a choice button — a left door and a right door, _climb_ or _jump_, a map the player taps to travel. You don't type coordinates: in the passage editor, press **Hotspots**, drag a box over the part of the image you mean, and pick the scene it leads to. The editor draws every region back onto the image as a numbered, labelled box, so you always _see_ where each link sits. The read-only image preview shows the same boxes without opening the editor.

Under the hood each region is one `<<area>>` macro placed beneath the image:

```
[img[ruined-gate.webp]]
<<area 0.00 0.20 0.45 0.80 [[The left door->leftDoor]]>>
<<area 0.55 0.20 0.45 0.80 [[Climb the wall->wallTop]]>>
```

The four numbers are `x y width height` as fractions (0–1) of the image, and the `[[...]]` is an ordinary link, so a hotspot counts as a real choice: its target is validated on submit and it keeps a scene from being treated as a dead end. The label doubles as an accessible fallback button rendered beneath the image, so every hotspot is reachable by keyboard and screen reader too. Keep regions to two or three per image so choices stay clear.

## Story Tags

Your story's genres tell players what kind of tale awaits. List 1 to 5 of them in `StoryInit`, each once, such as `<<set $meta_genres to ["adventure", "mystery"]>>`. Only the genres below count; any other word is refused when you submit. Twine's own story and scene tags aren't read, so use them as you like for sorting your library.

Each genre has its own icon (`/icons/tag-<name>.png`), shown on the back of your story's cover. The Library lists every genre with what it stands for, in the same groups as here:

**Combat & Peril** — `gore` (blood splatter), `combat` (crossed swords), `beast` (beast skull), `lycan` (werewolf), `evil` (demon mask), `undead` (skull)

**Magic & the Uncanny** — `magic` (rune sigil), `fate` (dice), `oracle` (crystal ball), `horror` (specter), `omen` (raven), `mystery` (magnifying glass)

**Guile, Wits & Reward** — `treasure` (gems), `puzzle` (lock & key), `trickster` (joker card), `armor` (breastplate), `stealth` (hooded dagger)

**Roads & Ruins** — `adventure` (compass), `travel` (backpack), `survival` (tent), `dungeon` (torch), `cave` (cave mouth), `relic` (ancient urn)

**Sea, Fire & Ice** — `sea` (wave & ship), `island` (palm isle), `mountain` (peak), `fire` (flame), `ice` (ice crystal)

**Crown & Song** — `court` (crown), `bard` (lute), `comedy` (comedy mask), `tragedy` (tragedy mask)

**Heart & Blood** — `romance` (heart), `love` (two hearts), `erotic` (three hearts, adult), `vampire` (fangs)

**Uncharted** — `other` (star): a theme no other genre captures

## Submission

Adventures are submitted alongside their image assets. The engine validates every adventure against the platform schema before making it available to players. Validation checks include:

- Presence of all required fields
- Existence of `Start`, `LastResort`, and `Retreat` scenes
- Validity of all choice targets (every `to` field must point to an existing scene)
- Every ending marked with `$isEnding`: `"success"` or `"failure"` (at least one success in the main story; the Retreat story ends in failures), each listed in `$meta_endings`, and `"lastresort"` in `LastResort`; no scene leads to `Retreat` (the Run away button opens it)

Adventures that fail validation are not published. You can update a submitted story by submitting it again, but only within 7 days of your last submit (each submit starts the 7 days again). After that it is locked and waits for a reviewer, however long that takes: reviewers only look at stories you can no longer change. If it is rejected, you get the reason and can fix it and submit it again. If it passes, it goes live and players can play it. A live story is final: it can't be resubmitted. To publish changes, duplicate it in the editor and submit the copy as a new story. Only the platform fixes bugs in a live story. Everything you need to know about the addon format, image specifications, style presets, and submission requirements is documented in the Storyteller section of the app.

## Revenue Share

When a player pays the entry fee for your adventure, the revenue split is applied at transaction time: **80%** is routed to the wallet address you declare in your adventure, and **20%** is retained by the platform. The platform operates on Polkadot. You need no separate Ethereum address: should a payment ever be made on an Ethereum-compatible network, it goes to the Ethereum address your wallet makes from the same recovery phrase (Nova Wallet, Talisman and SubWallet show it), and we confirm it with you first. For details see the terms (GTC) in the app.

## Play Count Model

Play counts are tracked per player per adventure. When a player enters your adventure, the engine checks their remaining play count. If the count is zero, entry is refused until the player pays the entry fee again. Play count decrements when the player reaches an ending scene or uses the retreat. Only reaching an ending of the main story counts as completing it, which unlocks follow-up stories; a retreat doesn't. This mirrors the real-world model of paying for the seat, not the outcome.
