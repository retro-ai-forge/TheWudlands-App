# Game systems

How the game's systems work as built, and where their code and numbers live. The numbers are in `backend/data/*.json`, so balance changes rarely need code. The player-facing explanation, with generated tables, is `docs/PLAYERS.md`. Adventures, the sky of souls, adventure weeks and the story-side Legend rules are in `ARCHITECTURE.md`; the code and database conventions in `docs/DEVELOPERS.md`.

## Characters

### Soul slots

A player has 10 soul slots (`backend/soul_slots.py` `SOUL_SLOTS`), each holding at most one character (unique index on `characters` (address, slotNumber)). Slot 1 is free; the others open by what the wallet holds (WUD, DOT, NFTs, mining stars), looked up on Subscan and cached in `soul_slots` (rechecked now and then; `SLOT_LAYOUT_VERSION` resets a cache made for another slot layout). A new key account's address holds nothing, so it has only the free slot. The grid (`SoulSlotGrid.tsx`) shows the free heroes first, then the empty slots, then the heroes in a running tale, each party together under its tale's cover and title (`talesUnderWay`; the cover from `availability.adventure.cover`), then the locked slots, each in number order; while Reload re-checks, the cards keep their places. The planned change to places is in ARCHITECTURE.md "Soul slots: places, not fixed slots".

### Creation

`POST /me/characters` (`backend/routes/characters.py`) checks the wizard's answer with `backend/character_creation.py` (numbers and lists in `data/character-creation-rules.json`) and refuses with 400 and the reason:

- **Choices** (`check_choices`): gender, race with its race group, birthsign; profession 1 required, slots filled in order, no two professions from one group, at most `professions_allowed(age_month)` (a second from 612 months = 51 human years, a third from 732 = 61).
- **Points** (`check_attributes`): `age_month` 276-756 (23-63 human years), every attribute at least 1, Body and Soul at most 100 each, together at most `max_body_soul(age_month)`: the wizard's shared total for that age (90 at the oldest, 104 at 43, 33 at the youngest) plus its rounding, so nothing the wizard makes is refused. Fewer points are allowed.
- **Trappings** (`check_trappings`): the starting raw materials and the one starting blueprint must come from the professions' options (`craft_catalog`).
- **Name**: see below.
- **Portrait** (`check_portrait`, also on the portrait editor's save, `PATCH /me/characters/{id}/portrait`): `""` for none or an https address, at most 2,048 characters without spaces. The server never fetches it, so whether it holds a picture only the browser finds out: wherever a portrait is shown, one that doesn't load shows as none (the soul slots show "?"). Zoom, pan and crop areas take finite numbers only (`routes/models.py`).

Then `players.save_new_character` writes everything in one transaction: the slot must be unlocked and empty (`slot_problem`), then the character, its blueprints, the starter kit (once per slot ever, `has_claimed_starter_kit`) and the slot's foraging pool. The wizard (`app/main/welcome/soul-creation/SoulCreation.tsx`, its age-to-points geometry in `lifeTriangle.ts`) reads the same JSON; `tests/test_character_creation.py` compares its genders, races, birthsigns and formulas with the server's.

### Names

`backend/character_names.py`, rules in `data/character-name-rules.json`, mirrored for the form in `app/lib/characterNames.ts`. An allow-list: Latin letters only (accents and `extraLetters` such as ß, ø, æ), one space, hyphen or apostrophe between two letters, at most 24 characters per name; in the whole name at most two accents, one hyphen and one apostrophe; no reserved word (every SugarCube macro name, `area`, staff words; also with separators removed, "R un" = run; `wudlands` anywhere). Stored NFKC, curly apostrophes made plain, spaces collapsed. Names reach stories (`$char`), messages and other players, so nothing in them may read as markup or code. `clean_full_name` runs at creation, the only place a name is set (`tests/test_character_names.py`).

### Life state and temporary loss

`backend/condition.py`. `attr` holds the maximum; damage is `attrLost` (current = max - lost, never below 0) with `healFrom`, the healing clock. One point heals per 20 hours of uninterrupted free time (`HEALING_INTERVAL_MINUTES` shortens it locally), weighted by the points lost; the clock restarts after each loss and stops while foraging, crafting or adventuring. Heals are seeded by the clock, so reads work out the current state without writing (`condition.annotate`: `attrNow`, `nextHealAt`).

A point aimed at an attribute at 0 goes to another in its group, then to the other group. `vitalStatus` is a list: the life state first (`alive`, `dead`), then conditions: all Body at 0 is `["dead"]`, all Soul at 0 adds `"soulless"`. Only the life state counts for physical actions (the dead can't forage, craft or adventure); soulless is meant to block soul actions such as magic. A drained group never heals. The leading tags of `player_characters` mirror it.

### Deeds

The stats tab's tiles (`StatsTab.tsx`), counted on the hero's `stats` (`backend/character.py`, decided 2026-12-13):

- **Adventures** (`adventureStories`): the different stories whose run ended for the hero, stood or ran, never a replay. The first such run marks the hero's `story_history` doc with its session (`firstRun`, `story_history.counts_as_new_story`), and the release adds 1 only for that run, so a cut-off release counts it once (`adventures._release_character`).
- **Stood** (`adventureFinished`) and **Ran** (`adventureRunAway`): every run, replays too. Ran counts at the click (ARCHITECTURE.md "Runs, endings and recovery"); `LastResort` counts neither. A run where every member fell counts as Stood and as one of the Adventures (decided 2026-12-13; the `fallen` ending is not built yet).
- **Salvaged** (`salvaged`): every piece salvaged at home or camp, in the salvage's transaction (`storage.salvage_home`).
- **Blueprints** and **Items** are read from the hero; Crafted, Slain and Deaths are not counted yet (0).

### Deletion

`players.delete_character`, one transaction: all gear (body, bags, home, mounts, companions) goes into the shared vault; blueprints, home, camp (temporary adventure loot, not salvaged) and the hero's `story_history` are deleted; the sky keeps the hero's name (`sky.remember`). Refused for a hero in a running adventure.

## Items, storage and equipment

### Items

Two kinds (`backend/items_catalog.py`, families in `data/item-inventory-properties.json`):

- **Stacks**: an item id and a count (`itemBalances`), for everything without its own condition (raw materials, food, ammo, chalk, runes).
- **Instances**: one document each (`items`, with `instanceId`, `itemId`, `familyId`, `location`, `slotRef`, `quality`), for every family with `needsItemDefinition`: weapons, armour, tools, stations, bags, mounts, companions, the ladder.

**Condition** (`backend/item_condition.py`, chances in `data/item-conditions.json`): an instance's `quality` is 4 new, 3 used, 2 damaged, 1 broken, the same for every tier. **Broken is broken for good** (decided 2026-12-31): new, used and damaged are the three usable levels, and a broken thing is a wreck (`item_condition.is_wreck`) that goes into no slot, helps with nothing, crafts nothing, raises no salvage share and never wears away; only salvage is left. One that breaks in use stays where it is worn until it is taken off; a bag that breaks on the body takes nothing more in (`bag_capacity` 0), and what it holds can be taken out. A station that breaks finishes the craft it was used for and comes back broken. **Only creatures differ** (`brokenStillWorks`, what goes into the Mount or Companion slot): their condition is their health, they help down to the last level and are gone below it. Their gear breaks for good like any other, a companion's charm too. **Stacks have no condition:** they exist or they are used up. Wear is a chance to drop one level, not points: foraging rolls once per trip per piece when the trip found anything (weapon 10%, item or charm 5%; a bow only when its ammo ran short), crafting once per craft for a borrowed tool or station (2% per item crafted, at most 50%), a night out for the tent and bedroll in use (5%). Stacks may lose a unit per use (gathering stacks and the tinderbox 2% per trip). New items start at 4; lost equipment found while foraging at 1. Mounts and companions show it as Health: Good, Tired, Exhausted, Dying. What salvage leaves of each: "Salvage" below. On screen: a green, yellow or red corner on the tile, a dying creature also glows red from its edges, and popups say "Condition: ...". A wreck shows its picture as a shattered mirror (`ItemIcon`'s `wreck`, `ShatteredIcon.module.css`), and its popup a text of its own (`condition.ts`) without what it helps with, its slots or its armor class.

### Where things are

| Place | Stored in | Holds |
|---|---|---|
| Vault | `player_vaults`, one per player | stacks and instances shared by all heroes; lazy-loaded (`GET /me/vault`) |
| Home | `character_homes`, one per hero | used while the hero is free; like the camp not in `GET /me/characters/{id}`, so a page that shows it asks for it (`needsHome` in `CharacterPreview.tsx`) |
| Camp | `character_camp`, one per hero | used while the hero rests on an adventure; lost when the adventure ends |
| Body, backpack, saddlepack, cart | the `characters` doc (`gear.items`, `gear.itemBalances.<bag>`) | what the hero wears and carries |

`_build_player` joins home into the character's gear while the hero is free, camp while it rests on an adventure.

### What reaches what

The transfer rules (`players._TRANSFER_RULES`, checked by `_check_reach`):

- **Home** trades with the vault, the bags and the body, only off an adventure. **Camp** trades with the bags and the body, only while resting on one; never with home or the vault.
- **The vault** trades only with home, and equips straight onto the body, off an adventure. Never with camp or a bag; the body never puts anything into it.
- **Bags and body** trade with each other at any time.

### Bags

- **Only a worn bag carries anything** (`items_catalog.bag_capacity`): its slots come from its tier; one of each bag is worn at a time. Taking a bag off empties it into home or camp.
- **Room:** an instance takes its size class's slots (`data/item-size-classes.json`, an item may override its family's); a stack takes whole stacks of its stack size (`resolve_item_balance_stack`), so 41 wood is two slots (`players._added_slots`, `_check_container_capacity_slots`).
- **What goes in** (`players._bag_refusal`): bags, mounts and companions go into no bag, only home or camp. A backpack or saddlepack takes what is `backpackable`; the cart also takes a ladder. Every move checks it, so the item popup's buttons and the server agree.

### Moves

`backend/storage.py`, routes generated per pair in `backend/routes/storage.py`:

- **One thing:** `move_item` / `move_balance` between home or camp and a bag, or bag to bag (`/items/{id}/{source}-to-{target}`, `/item-balances/{id}/{source}-to-{target}`); vault and home both ways (`vault-to-home`, `to-vault`).
- **Several:** a bulk move from home or camp into one bag (as much as fits, the rest stays) or from home into the vault (`bulk_move_storage`); from the vault into home (`bulk_move_vault`).
- **Pack all** (`move_all_storage_to_bags`): what home or camp holds - only what the grid shows - goes into the worn bags, the cart first, then the saddlepack, then the backpack, as far as it fits.
- **Burn all** (`destroy_all_storage`) destroys what the grid shows; the vault's Destroy removes one thing there.

### Equipment

`backend/equipment.py`. An item goes onto the body from a bag, home, camp or the vault, as far as the transfer rules reach:

- The slots must be exactly one of the family's slot groups (a dagger: one hand or the girdle; a greatsword: both hands). The slots of an animal's own gear (bridle, saddle, barding, saddlepack, hitch; charm, rune) need the mount or companion worn.
- A family is worn once; a taken slot refuses. Units of a stack become one instance on the body (a stack with a quantity when the family stacks, up to its stack size) and go back to a stack when taken off.
- **A hunter's charm brings its luck only at the neck:** 1% for each tier on every skill check (`odds.charm` in `data/skill-checks.json`, ARCHITECTURE.md "The odds") and on salvage. In a bag it does nothing, and no skill has it on its list of items (decided 2026-12-30); its six descriptions say so. The holy symbol and the signal whistle go to the same slot, so a hero wears one of the three; those two help with their skills from a bag as well.
- **Unequip names its destination:** a bag (room permitting) or home or camp. A bag, mount or companion goes only home or to camp, with what it holds or carries.

### Runes

27 families of the kind `rune` (`data/base-items-rune.json`, the ids of `data/skill-checks.json`): ten great and five general ones in six tiers, twelve scratched ones in tiers 1 to 3 (scratched, carved, polished; decided 2026-12-29). Each belongs to a set, light, grey or dark (`side`), which shows in its stone and glow; its description says so. Under the description its card says where it goes and what it helps with, from the rune lists of `skill-checks.json` (`app/lib/runes.ts`, the recipe viewer the same): "Rune place: Mind" for a great rune, the one place it fits ("any" for the others) and "Helps with:" its skills.

- **A stack, never an instance:** an id and a count in `itemBalances` (`rune_mind_3`: 2), each tier its own stack. No `quality`: a rune never wears out, breaks or loses a unit by use, and salvage takes nothing off for its condition.
- **Tiny:** ten of one tier share one bag slot. Vault, home, camp, bags and trade treat it like any other stack.
- **Carried** in the backpack, saddlepack or cart, or worn in either hand, on the girdle or at the side, as chalk or a candle is.
- **Its power** comes from a place on the soul page (`backend/runes.py`, `ARCHITECTURE.md` "Runes"). Binding one takes a unit from home (the camp while resting) or a bag, never from the vault: `POST /me/characters/{id}/runes/{place}/bind`. Breaking it out (`.../break`) frees the place and destroys the rune. One rune for every 10 Soul, wounds not counted, and only one of each type, whatever the tier; a great rune only in its own place. The hero keeps them as `runes` (`{"1": "rune_mind_3"}`), stored from the first one bound. `tests/test_runes.py`.
- **Only a rune in a soul place counts** (decided 2026-12-29): carried, in a bag, a hand, on the girdle or at the side, it helps no check. A soulless hero's runes fall silent until the soul comes back. What each gives a check: `odds.runes` in `skill-checks.json`, `_help` in `backend/skill_checks.py` (the best in full, further ones up to 3; `ARCHITECTURE.md` "Runes"). Checks are rolled only in test runs so far, with the test party. `tests/test_rune_items.py` checks the items, with a real craft, `tests/test_skill_checks.py` the numbers.

### Loot items

Things that only drop in stories (ARCHITECTURE.md "Loot"), never crafted, a kind of their own, `loot` (`data/base-items-loot.json`, rules in `data/loot-rules.json`, decided 2026-12-29). They can only be salvaged, opened or put together; their pictures will live apart, in `public/images/loot/`. `tests/test_loot_items.py`.

- **Blueprint chips:** one per crafting station and tier, 15 stations × 6 tiers = 90 (`chip_anvil` ... `chip_scriptorium`), named after the station of that tier ("Iron Anvil Chip"). **The wrench has them too** (decided 2026-12-31, `chip_wrench`, 6 more): the one tool that works as a station with nothing in its place (chain, lock and key, merchant's scale, clockwork from its bits), while the stone axe, which needs no blueprint, does the work of the axe and the dagger; they lie where clockwork does (smithy, workshop, watchtower, clockwork vault). No chips for the other blueprints: 125 of them would make finding five alike hopeless. Five of one station (`chipsPerBlueprint`, settled 2026-12-30) make that station's blueprint, of the lowest tier among them, the one way to get a blueprint through trade, since blueprints themselves can't be traded. Tiny stacks of 20; torn blueprint pages, coarse rag paper at tier 1 up to starlit vellum at 6, burnt, ripped, frozen, wet or caked with earth.
- **Containers** (decided 2026-12-29, `containers` in `loot-rules.json`): five kinds in six tiers, the tier saying how rich the loot inside is. Four have a lock at one of the four check levels, each level a family of its own (`strongbox_hard`), rolled when it drops; a harder lock holds richer loot. Opening one is a skill check with any of its skills, at home or at camp, the container's tier taken as the story's tier; a failure costs the skill's harm and the container stays shut, never lost (proposed: one try per stack a day, since `unlock` has no harm).
  - **Strongbox** (Battered up to Star Metal; `unlock` or `force`), medium, one per slot.
  - **Burial urn** (Cracked Burial Jar up to Star Metal Urn; `force` or `exorcise`), medium, one per slot.
  - **Sea bottle** (Barnacled Bottle up to Star Glass Phial; its note read with `decipher`), light.
  - **Reliquary** (Carved up to Star Metal Reliquary; `arcana` or `ward`), light.
  - **Coin pouch** (Frayed Coin Pouch up to Star-Silk Purse), no lock, tiny stacks of 10.
- **Loot to salvage** (2026-12-29): 19 kinds in six tiers that are only broken up (dice also help a check, below), each into a mix of raws of its tier (`salvage-yields.json`), so loot feeds every trade. Its units follow the room it takes, so a bag slot of loot holds about what a slot of raws does (40): 3-4 for a tiny piece (ten to a slot), 12 for a light one, 25 for a medium one (two slots); the salvage share (base, skill, tool, charm) is taken from them as for any item. Trophies lean on wood, ore and fiber (plaques, fittings, backing), the scarce raws, rather than bone, of which foraging already finds more than the game uses (`docs/balance/raw-material-markets.md`). Trinkets: ring, amulet, idol, goblet, dice. **Dice also help with `gamble` checks** (decided 2026-12-30), from the bag and without being used up: the one loot with a use beside salvage, and their descriptions say so. Beast parts: claw, scale, horn, eye in a jar. Scrap: broken hilt, shield boss, torn banner, cracked mirror, clockwork gizmo. Trophies: mounted head, horned skull, pelt, drinking horn, stuffed bird. The chopping block takes them like any item.
- **Coins** (2026-12-30): copper, bronze, iron, silver, gold and star metal, tiny stacks of 100. No currency: a hundred of one tier melt into an ingot of that tier at the furnace, an option of the ingot's recipe beside its 25 ore (ore listed first, so salvage still walks an ingot back to ore, and a hero with both uses ore first).
- **Clockwork bits** (decided 2026-12-31, `clockwork_bits`): six tiers like the clockwork they come from, tiny stacks of 100. They lie beside a find instead of coins in six places (smithy, workshop, battlefield, watchtower, thieves' den, clockwork vault; `bits` in `loot-tables.json`), 6 to 12 for each loot point. **Ten make one clockwork of their tier at the wrench**, no blueprint needed (`craft-recipes.json`); not salvaged. Clockwork is the raw found in the fewest places for what recipes need of it (darksteel, the rune of craft), and it still breaks into ore at the chopping block: its fixed yield wins over its recipe (`recycling.resolve_salvage_preview`), so it never turns back into bits. A bit is worth about a coin (a tenth of a clockwork against a quarter of an ore).
- **Knowledge pages and tomes** (decided and built 2026-12-31): the one way to raise attributes after creation. `tests/test_tomes.py`.
  - **Pages:** 8 kinds, one per attribute (Might, Agility, Endurance, Precision, Will, Insight, Lore, Presence), tiers 1 to 3 only (a story of tier 4 to 6 drops tier 3 pages). A fine find (`pages` in `loot-tables.json`) in the library, wizard's tower, ruined temple, noble house, crypt and catacombs, and inside reliquaries and burial urns; tiny stacks of 20, traded, salvaged like chips (their yield). `loot.py` holds a family made in fewer tiers to its highest; coins beside it keep the tier the find rolled. Worth half a chip in the loot doc (`PAGE_WORTH`, a quarter of a tome).
  - **Tomes:** two kinds, the Body tome and the Soul tome, tiers 1 to 3. The scribe binds one at the scriptorium (the blueprint the scribe's, offered to clerk and scholar) from one page of each of the group's four attributes, with leather and thread; by the usual crafting rule a tier 2 tome takes pages of tier 2 or higher and comes out at tier 2, so the lowest page sets it. A kind of their own, `tome` (`data/base-items-tome.json`), light stacks of 5; salvaged into the raws of their leather and thread, never back into pages.
  - **Reading** raises each attribute of the group by 1, 2 or 3 (4, 8 or 12 points in all), maximum and current value together: all four alike, so no one attribute is pumped up. **One Body tome and one Soul tome a year,** counted from the last one read of that group; no limit beyond that for now, not even the 100 of creation (checks stop growing at +30%, rune places at ten). At home or at camp while resting, the tome taken from there first, then from the bags, never from the vault. **The dead read only the Soul tome, the soulless only the Body tome:** a book never brings a drained half back, only stories do. Points lost stay lost (`attrLost`); the maximum rises and the current value with it. `backend/tomes.py`, `POST /me/characters/{id}/read-tome`, the numbers in `data/tome-rules.json`, the date on the character (`tomesRead`); in the game the tome's popup says what it gives and when the next can be read, and has a button to hold (`inventory/TomeAction.tsx`).
- **Putting chips together** (built 2026-12-30, `backend/chips.py`, `POST /me/characters/{id}/blueprints/join-chips`): the five chips are used up and the blueprint is bound to the soul of the hero who joins them (`character_blueprints`), who can craft with it at once. At home, or at camp while resting; the chips come from there first, then from the bags, never from the vault. Refused for the dead, the soulless (no soul to bind it to) and on the road, and when the hero already knows that blueprint at the same or a higher tier, which would waste the chips. **Chips of a higher tier fill up a set** (decided 2026-12-31): three of tier 2 and two of tier 4 make the tier 2 blueprint, never the other way round. The blueprint's own chips go first, then the lowest higher ones, and at least one must be of its own tier (`chip_set`). The higher chips are lost for a lower blueprint, so the popup names them in a warning, says so when they would make a better blueprint by themselves, and sends what the player agreed to (`higher`); the server refuses any other set. Any profession can learn any blueprint this way. In the game: the chip's popup counts the chips at hand and has a button to hold for a second (`inventory/ChipAction.tsx`). `tests/test_chips.py`.
- **Breaking up chips** (built 2026-12-30, `blueprintChip` in `salvage-yields.json`): chips left over go on the chopping block, each worth 2 reed, 1 skin and 1 herb of its tier before the salvage share: what parchment, leather and ink are made of. One yield for all 15 stations; two reed, so that a single chip gives something even at the base share of 25%. As with every stack, the block takes all chips of one kind there, so a hero with more than five puts the five together first.
- **Loot tables** (draft of 2026-12-30, `data/loot-tables.json`; since 2026-12-31 `backend/loot.py` rolls the places, so far only in test runs): 43 places, 14 kinds of enemies, the goods they share (broken weapons and armour lie where scrap lies), the writer's four levels, the ladder that thins a story's loot out, and what containers hold. Readable, with what each find is worth, in `docs/balance/loot-tables.md`, made by `python scripts/generate_loot_tables.py` (`--check` fails when it is out of date). The rules behind them: `ARCHITECTURE.md` "Loot". `tests/test_loot_tables.py`.
- **Not built yet:** opening a container. Until then containers can only be held, moved and traded.

### Salvage

`recycling.py` and `storage.salvage_home`: the chopping block salvages selected instances and stacks in home or camp; what they give back goes there. The yield is a share of the recipe's raw materials: profession skill for that raw family, the best station for that raw standing where it happens (5% a tier; at home or at camp, each with its own stations; one in a bag or worn doesn't count until it is set down there, decided 2026-12-30), a worn hunter's charm. **Of that share a new thing gives all, a used one 85%, a damaged one 60%, a broken one 30%** (`salvageShare` in `data/item-conditions.json`, decided 2026-12-31; until then points were taken off, 50 for a broken one, which left a beginner with their 25% nothing), and whatever is salvaged, new or worn, gives at least 1 of its most common raw (`salvageMinimum`; a stack counts once, or 40 clockwork would always make 40 ore). A sword's 254 recoverable raws, broken: 19 for a beginner, 42 for a middling hero, 69 for the best. The preview (`preview_home_salvage`) shows what each row gives.

**Which station for which raw** (`stations` in `data/salvage-yields.json`, `recycling.SALVAGE_STATIONS`, decided 2026-12-30; the table is in `docs/PLAYERS.md`): each raw family has one or two, mostly the ones whose recipes work it, and each of the 15 stations has at least one raw. Until then any station counted for everything, so one cheap one of a high tier was enough. Each raw takes its own best station: a sword's ore the anvil or furnace, its wood the workbench.

**Without a recipe** (`data/salvage-yields.json`, `recycling.SALVAGE_YIELDS`, 2026-12-29): a family with a fixed yield is salvaged too, its raw units of the same tier taken through the same share. Raw clockwork is broken into ore one for one when it isn't needed; loot has its yields there too, the blueprint chips one for all of them, and the four companion charms (2026-12-31: 3 units each, as loot of their size, so that a broken one is worth something). Raw materials can be selected for the chopping block, and only those with a yield are offered.

## Crafting

`backend/crafting.py`; recipes in `data/craft-recipes.json`, blueprints in `data/profession-blueprints.json`. The page is the workbench right of the tent, at home and at a rest camp (`CraftingView.tsx`, which loads `public/craft/recipe-viewer.template.html`; rebuild the viewer with `python3 public/craft/build-recipe-viewer.py` after editing the template).

- **Where from** (`_Workshop`): never the vault. The active storage (home when free, camp while resting, nothing on the road) and what the hero carries: stacks from storage first, then the backpack, saddlepack and cart; tools and stations from storage, body or bags. `activeCraft.storage` records which storage; the output, and tools borrowed from it, go back there (a camp craft that outlives its adventure returns home).
- **Tiers:** crafting at tier T accepts any consumed ingredient of tier T or higher, exact tier first (`_ingredient_tier_ids`, `_take_across_tiers`; the viewer mirrors them as `tierIdsFrom` and `takeAcrossTiers` and shows owned as `exact +higher / needed`, higher in purple). The output is always tier T. Tools and stations craft only recipes at their own tier or below.
- **The viewer** is loaded with `?filters=1` on the crafting page (All / Craftable / My blueprints); character creation leaves the filters out.
- **Alternatives:** an ingredient may list options (torch: bone or wood, plus reed, hide or fiber); crafting takes the first one the hero has enough of, one option per slot and batch; salvage gives back the first.
- **The chain** (`_resolve_craft_chain`): a missing processed ingredient is made from raw by a step of its own, if the hero holds every blueprint the chain needs (`_owns_blueprint_at_or_above`); one timer runs for all steps. Lacquer is the one processed material behind a blueprint (the dyer's), so a cooper's ebony or a tanner's chitin needs a dyer's lacquer.
- **A craft never fails** (decided 2026-12-31, replacing the planned failed crafts softened by the profession level): what can be started always succeeds, at every level. A chance to fail may come only with enchanting, a later step of its own (ARCHITECTURE.md "Open decisions", "Enchanted items"). A profession's level today counts for salvage alone ("Salvage"), later for enchanting too: items that contain materials the profession works.
- **Refusals** (`_craft_refusal`): dead, already crafting or foraging, on the road, or a fresh dish (one at a time, once a day).
- **XP:** raw-material crafting XP for every step when the craft starts, capped per day at 30% of what the profession's next level costs; the blueprint's assembly bonus when it is collected (`finish_craft`).
- **Levels** 1-30 are one hard-coded table (`crafting._PROFESSION_LEVEL_TOTAL_XP`, decided 2026-12-12), shown in `docs/PLAYERS.md` and copied for the professions dialog (`PROFESSION_LEVEL_XP` in `app/lib/characterOptions.ts`); `tests/test_profession_levels.py` keeps the three equal.
- **Blueprints:** every profession owns blueprints (`own`, its trade) and uses others (`offered`); a new hero picks one starting blueprint from the union at the tier of its profession count. Every blueprint has an owner (checked at load). Every armour piece has its own blueprint (`blueprint_<set>_head_armor`, `_chest_armor`, `_leg_armor`, 6 tiers each). Dead ends are intended: heroes need each other for stations (a sword needs kiln, furnace and anvil).
- **Intermediates only where they do a job** (decided 2026-12-30): a processed material stays only when it gives a station its work or makes trade worthwhile. Eleven are kept: metal ingot and bar (furnace; coins will smelt into ingots), plank (axe), leather (tanning rack), thread (spinning wheel), woven cloth (loom), glass pane (kiln), cut crystal (lapidary bench), lacquer (the dyer's blueprint), herbal extract (mortar and pestle, the base of every potion) and ground spice (mortar and pestle: herbs 3, harvest 1, in hearty stew, bangers, fish chowder and jerky; the cook may start with the mortar), plus the written scroll. A twelfth came back on 2026-12-31: the clay crock (kiln, below). The other 28 (refined ore and clay, frames, panels, dusts, bottles, cleaned fish and meat, coal...) were folded into the recipes that used them, each as what it was made of, so no raw cost changed. Firewood took coal's place as fuel (one per ingot, bar and ink; not recovered by salvage). Folded in on purpose, not by sum: the stone axe and the sharpened stick are bound with hide 1, where the carcass was, and the glass lantern lost its carcass.
- **The grinding stone grinds stone** (2026-12-30): 4 stone into 1 sand (a raw made by a recipe, never offered for salvage) and 2 stone into 1 sling stone, the sling's ammunition, the most oversupplied raw into a scarce one and into ammunition. The sling (leather 2, thread 4, workbench; the hunter's) needs a shot pouch (leather 2, thread 2, workbench; the leatherworker's) and sling stones, as a bow a quiver and arrows.
- **The kiln fires clay** (decided 2026-12-31), beside its glass, so the potter's kiln has work of its own and clay a use beyond building stations: **fired clay shot** (clay 2), sling ammunition beside the sling stone and the same in use, dropping wherever sling stones do; and the **clay crock** (clay 4, processed), the jar pickled fish keeps in (2 crocks where it took 2 glass panes: 11 raws instead of 15, still dearer than any fresh dish), so glass is left for potions, ink and lanterns. No blueprints, like the other ammunition and processed materials: the kiln is the trade. The sling's second ammunition stands in the loot tables and here; foraging, the one code that reads `weaponAmmo`, waits for the adventures (CLAUDE.md), and the fights will read both.
- **Professions and raw materials** (`data/profession-raw-families.json`, `resources_catalog.PROFESSION_RAW_FAMILIES`): every profession works 3 raw families - what its soul slot forages, which raws earn it crafting XP, its salvage bonus, its starter kit - and every raw family belongs to at least one profession. Mirrored in `app/lib/characterOptions.ts` (`tests/test_profession_raw_families.py`).
- **Tables:** the crafting tables in `docs/PLAYERS.md` are generated between `BEGIN/END generated` markers by `python scripts/generate_crafting_tables.py` (`--check` fails when they are out of date). Rules for the crafting diagram: `docs/crafting/crafting-agent.md`; balance: `docs/balance/raw-material-markets.md`.

## Food

`backend/food.py`, numbers in `data/food-rules.json`. Three kinds:

- **Fresh** dishes (no blueprint; cooked fish, roast haunch, bangers for Body; fish skewer, chowder, stew for Soul) are eaten when the craft is collected (`freshHealPoints` 1 in the dish's group), never stored and never an ingredient. One at a time, each dish once per 24 hours (`meals.freshAt.<family>`), so at most 3 Body and 3 Soul points a day.
- **Preserved** food (blueprint; jerky, smoked or pickled fish for Body; roasted nuts, fig cake for Soul) is eaten from home, camp or the bags (`POST /me/characters/{id}/eat`, `preservedHealPoints` 3 per unit; refused when the group has nothing to heal).
- **Rations** (iron ration, fisherman's ration; built from several trades' preserved food) don't heal: carried on an adventure they are the member's provisions. When a real adventure ends, preserved food in the bags is used up and a ration with a 10% chance (`adventure_log.provisions`); provisions have no effect yet.

Healing by eating goes through `condition.apply_heal`, so a drained group stays locked.

## Foraging (rules only; moving into adventures)

**Foraging moves into adventures** (`ARCHITECTURE.md` "Foraging in adventures"): the foraging page and its routes were removed on 2026-12-17, so no player reaches it until a story's forage command calls these rules. They stay as built: `backend/foraging.py`, rules in `data/foraging-rules.json`, names and sentences in `data/foraging-missions.json` and `data/foraging-messages.json`, tested by `tests/test_foraging.py` through `start_forage`/`finish_forage`.

- **Pools:** each soul slot gets one pool ever (`soul_slots.forage_pools.<slot>`), made at creation; it survives deletion, and the next hero there uses the families its professions cover. A site gives `floor(base * 0.5 ** (count / halfLife))` per trip (at least 1 while it holds anything), its half-life worked out from its size so it empties in about size / 4 trips, at most 18. Gear bonuses come on top of what leaves the site. A site forgotten on the former page stays empty (`forgotten`).
- **A trip** lives on `characters.foraging.activeForage` (status `foraging`). Everything is rolled at the start and kept hidden (`activeForage.result`, `hide_pending_result`, `public_pc_entry`); collecting puts the finds into home and keeps `foraging.lastResult`. Whether a hero is still away is `foraging.forage_active`, never `readyAt`: a lost hero comes back later than planned.
- **Light:** ore, crystal and clockwork need light and a tinderbox: 1 hour per unit the site gives, burned as whole units (lantern oil, then torches, then candles, lowest tier first); the best light sets a bonus. Units the light can't cover are dug as in the dark: 50% less, and one accident roll (minor, serious, hardcore; temporary Body points, can kill). Serious and hardcore accidents also leave the hero lost 1-7 days, one Soul point per day; the real return (`returnAt`) is never sent to the browser.
- **Nights:** weather rolled at the start (some only for certain materials, underground ones for ore and crystal); a tent and bedroll prevent the loss, one of them limits it to 1 point. A severe night may destroy the tent; any night may wear the tent and bedroll.
- **Extras:** surprise raws (5% for 1-3 of a tier 1-3 raw, 1% for 1 of tier 4-6) and lost equipment (15%: a broken tier 1 tool) outside the pool.
- **To change when it moves into adventures:** these rules still let a hunter's charm help from a bag. Since 2026-12-30 it brings luck only when worn ("Equipment").

Foraging, crafting and adventures exclude each other (`foraging.forage_active` is still checked).

## Legend

`backend/legend.py`, numbers in `data/legend-rules.json`. A hero's reputation: `legend: {name: 0-100}` on the character doc, 20 names in 10 pairs (`LEGEND_PAIRS`). Each pair is one scale, so only one side is above 0; all 20 are stored.

- **Changes** go through `apply_change`: growth slows away from 0 (a point costs 1 raw point below 50, 2 from 50, 3 from 70, 4 from 90) while a step back toward 0 counts in full; one-step echoes into related names; written at once by `change_legend` (optimistic retry on `legendSeq`). Values are floats; levels use the whole part.
- **Levels:** 0-9 none, 10-29 whispered, 30-49 known, 50-69 heralded, 70-89 storied, 90-100 legendary.
- **Renown fades** 1 point per 7 days (`decayed` works it out on read from `legendUpdatedAt`); once Renown is 0 the fade grows Obscurity, which never fades.
- **The platform's own points:** setting out on an adventure adds 1 Renown to each member, never past 25; standing to the end adds 1 Courage, running away 1 Cowardice. A free story gives each once per hero ever, trial and paid stories every run (`ARCHITECTURE.md` "Legend and story points", where the story-side rules are). Try runs touch no Legend, and nothing else calls `change_legend` yet: stories will, through the control layer.
- **On the stats page** (`LegendBars.tsx`, words in `app/lib/legend.ts`, decided 2026-12-09): one standing word - Respected, Trusted, Honored, Celestial on the bright side, Rumored, Shadowed, Feared, Abyssal on the dark - needing both the points in all (both sides together: 30 / 120 / 450 / 800) and the stronger side's share of them (60 / 70 / 80 / 90%); under 30 points Unknown, else Grey. Paced for heroes played over years (at ~10 points an adventure, 26 a year: about 1.5 months, 5 months, 2 years, 5 years). No word means "bad". Dark deeds count toward a bright word too (wanted, corruption at work), and the infamous gain a little gold through Infamy's echo while Renown fades and Obscurity doesn't: both intended. Then one bar per pair, gold for the bright side, blood red for the dark; a tap shows the level and how far to the next.

## Trade market

`backend/market.py`, rules in `data/market-rules.json`, page `MarketView.tsx` (the home selection bar's market button). Barter between players, no currency, home only (camp loot must not leave; a key account needs a wallet to post or accept).

- **An offer** (`market_offers`) gives goods taken out of the seller's home when posting, and asks one line: an item, a count and, for tracked items, a minimum condition. It can be paid with the asked tier or higher (exact tier first); the seller gets what was paid.
- **Delivery** goes to the seller's hero's home; if that hero is gone, to the hero now in the same slot; with the slot empty, to the vault.
- **Races:** open to taken, cancelled or expired is an `update_one` checked on `modified_count` inside the transaction, so racing buyers or cancel against accept give one winner (`tests/test_market.py`).
- **Lifetime:** offers last 7 days; overdue ones are swept lazily on market requests and the seller's home read, which returns the goods. At most 10 offers per player, open or closed; a closed offer keeps its place until the seller deletes it. Nothing is deleted automatically (no TTL).
- **Listing:** pages of rows that fit the screen (at most 20), cursors for up to 4 pages ahead; never other players' wallet addresses.
