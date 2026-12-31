# The Wudlands — Player's Guide

Welcome, adventurer. In the Wudlands your heroes live the stories writers make: you create characters, craft their gear, trade with other players and send your heroes on adventures where every choice counts and there is no way back. It is inspired by the Fighting Fantasy gamebooks of Steve Jackson and Ian Livingstone, Lone Wolf, Graphic Novel Adventures, UltraQuest, EverQuest and Dungeon Crawl Classics.

Character creation, crafting and the market are open now; adventures open to every player once the story engine's control layer is built.

Visit [The Wudlands](https://thewudlands.eu/) to begin your journey.

## Soul Creation Slots

A player's welcome page shows ten soul-creation slots. The first is free and open to everyone — it is clickable the moment the page renders, without waiting on any lookup. The other nine are earned by what the player's wallet holds: an NFT from a specific collection, a total token balance, or a number of Grid Miner stars. Locked slots still show their artwork, greyed out, so a player can see what each reward looks like before qualifying for it.

Requirements are read from public sources. Token balances and NFT collection ownership come from the Subscan API for Polkadot Asset Hub and from Hydration's own RPC — fast enough for the page to wait on. The Grid Miner star count is slower: it reads every owned item from Asset Hub's `nfts` pallet over RPC, then fetches each item's metadata document from IPFS to total the `Stars` trait. Those two slots therefore resolve on a second, background request and keep their loading indicator until it returns, so the rest of the grid is never held up.

Token thresholds are cumulative — holding 5B WUD unlocks the 1B slot as well. Balances are summed across both chains.

| Slot | Requirement | Source | Speed |
|------|---|---|---|
| 1 | Free — open to everyone | — | Immediate |
| 2 | WUD 1st Year NFT | Asset Hub collection 441 | Fast |
| 3 | WUD 2nd Year NFT | Asset Hub collection 842 | Fast |
| 4 | OG WUD BURN NFT | Asset Hub collection 244 | Fast |
| 5 | 1,000,000,000 WUD | Asset Hub + Hydration balance | Fast |
| 6 | 5,000,000,000 WUD | Asset Hub + Hydration balance | Fast |
| 7 | 1,000 DOT | Asset Hub + Hydration balance | Fast |
| 8 | 5,000 DOT | Asset Hub + Hydration balance | Fast |
| 9 | 20 Grid Miner stars | Collection 852 metadata (IPFS) | Background |
| 10 | 100 Grid Miner stars | Collection 852 metadata (IPFS) | Background |

Results are stored per wallet so the checks do not run on every visit. A player with no stored record is always checked; after that, roughly one login in thirty-three re-verifies, which keeps the unlock state current without spending the API quota on data that rarely changes. A "Reload Balances & NFTs" button on the welcome page forces an immediate re-check outside that schedule, for a player who wants to confirm a fresh balance or NFT right away. If the NFT/token lookup cannot run at all — no API key configured, or Subscan is unreachable — those slots are reset to unearned and that reset is stored, the same as any other fresh result; the grid never keeps reporting a wallet unlocked from a check it can no longer confirm. The Grid Miner star slots are unaffected by a Subscan outage, since they resolve over RPC and IPFS instead.

## Character Names

Every character has a first name and a surname of up to 24 characters each. Use Latin letters (a to z), with accents and umlauts; ß, æ, ø, œ, ł, ð and þ work too. A single space, hyphen or apostrophe may sit between two letters, as in Mary Jane, Anne-Marie or O'Brien. The whole name, first name and surname together, may hold at most two accents, one hyphen and one apostrophe. Digits, brackets, quotes, slashes, other signs and other alphabets are not allowed, because names appear in stories and to other players.

Some words can't be part of a name: the story engine's command words (such as set, run, goto, link or print) and words that would make a character look like the game or its staff (such as Wudlands, admin, moderator or support). This also counts when the word is split up, as in "R un".

## Age, Body and Soul

Where you place the marker on the creation page sets your character's age and how its points are split between **Body** (Might, Agility, Endurance, Precision) and **Soul** (Will, Insight, Lore, Presence). The age decides how many points Body and Soul share: 33 for the youngest characters, 104 at middle age and 90 for the oldest. Each group holds between 4 and 100 points, and every attribute gets at least 1.

The age also decides how many professions a character has learned: one at first, a second from 51 years and a third from 61 (in human years; other races show their own age). Two professions can't come from the same group. The game checks all of this again when the character is saved.

## Profession Levels

Crafting professions level from 1 to 30 on a shared XP curve that starts cheap and escalates steadily rather than exploding: each level costs roughly 1.2× the previous one's XP, so early levels come fast while level 30 asks for real investment. `Total XP` is the XP needed to reach a level, `Diff` how much more that level costs than the one before it.

**Crafting always works.** With the materials, the blueprint and the tools at hand, you get what you set out to make, at level 1 as at level 30. A higher level gives you more raw materials back when you salvage (see Item Condition).

| Level | Total XP | Diff to previous |
|-------|----------|-------------------|
| 1  | 0       | —      |
| 2  | 100     | 100    |
| 3  | 220     | 120    |
| 4  | 360     | 140    |
| 5  | 540     | 180    |
| 6  | 740     | 200    |
| 7  | 1,000   | 260    |
| 8  | 1,300   | 300    |
| 9  | 1,600   | 300    |
| 10 | 2,100   | 500    |
| 11 | 2,600   | 500    |
| 12 | 3,200   | 600    |
| 13 | 4,000   | 800    |
| 14 | 4,800   | 800    |
| 15 | 5,900   | 1,100  |
| 16 | 7,200   | 1,300  |
| 17 | 8,700   | 1,500  |
| 18 | 11,000  | 2,300  |
| 19 | 13,000  | 2,000  |
| 20 | 15,000  | 2,000  |
| 21 | 19,000  | 4,000  |
| 22 | 23,000  | 4,000  |
| 23 | 27,000  | 4,000  |
| 24 | 33,000  | 6,000  |
| 25 | 39,000  | 6,000  |
| 26 | 47,000  | 8,000  |
| 27 | 57,000  | 10,000 |
| 28 | 68,000  | 11,000 |
| 29 | 82,000  | 14,000 |
| 30 | 100,000 | 18,000 |

## Professions: Raw Materials and Starting Blueprints

Every profession works with 3 raw-material families. They decide what its soul slot can forage (foraging moves into adventures soon), which raw materials earn it crafting XP, its salvage bonus and the starter materials it may pick at creation. Every raw material belongs to at least one profession.

Every profession also has its own blueprints - the things its trade makes ("Own") - and blueprints it may pick because it uses them ("Also Offered"). At character creation you pick **1 starting blueprint** from your professions' lists, at the tier of your number of professions (1 profession: T1, 2: T2, 3: T3). Every blueprint is owned by at least one profession, so anything that can be crafted has a profession whose trade it is - and characters depend on each other for the rest: a sword needs a kiln, a furnace and an anvil, each another trade's station.

Every armor piece has its own blueprint: an iron helmet, breastplate and greaves are three blueprints, learned and picked separately.

The blueprints of the 15 crafting stations can also be pieced together from **blueprint chips**, torn scraps of a plan found in stories or traded on the market. **Five chips of the same station and tier** become its blueprint: open the chip at home or at camp and hold the button. **A chip of a higher tier can stand in for a missing one:** three of tier 2 and two of tier 4 make the tier 2 blueprint. The higher ones are lost with the rest, so the popup warns you first. The chips are used up, and the blueprint is bound to that character's soul for good. Chips left over can be salvaged for some reed, skin and herbs of their tier.

**Tomes of forgotten knowledge** are the one way to grow after creation. Stories hide **knowledge pages**, one for each attribute, in tiers 1 to 3. A scribe binds one page of each Body attribute (Might, Agility, Endurance, Precision), with leather and thread, into a **Body tome** at the scriptorium, and one of each Soul attribute (Will, Insight, Lore, Presence) into a **Soul tome**; the lowest page sets the tome's tier. Read at home or at camp, a tome raises each of its four attributes by its tier, 1 to 3, for good, and is used up. **A hero reads one Body tome and one Soul tome a year**, counted from the last one. The dead can still read a Soul tome, the soulless a Body tome.

<!-- BEGIN generated: professions -->
| Category | Profession | Raw Materials | Own Blueprints | Also Offered |
|---|---|---|---|---|
| Alchemy | alchemist | herbs, essence, crystal | alchemy_stand, antidote_potion, healing_potion, mana_potion, meteoric_chest_armor, meteoric_head_armor, meteoric_leg_armor, meteoric_shield, mortar_and_pestle, rune_life | rune_spirit |
| Alchemy | enchanter | essence, crystal, wood | enchanters_table, lapidary_bench, magic_staff, rune_craft, rune_force, rune_heart, rune_life, rune_motion, rune_shadow, rune_spirit, starlight_catcher, wand | holy_symbol, mana_potion, meteoric_chest_armor, meteoric_head_armor, meteoric_leg_armor, meteoric_shield, rune_mind |
| Alchemy | poisoner | venom, herbs, monster_part | alchemy_stand, antidote_potion, mortar_and_pestle, rune_shadow, venom_vial | chitin_chest_armor, chitin_head_armor, chitin_leg_armor, dagger, rune_life |
| Aristocratic | clerk | reed, skin, feather | holy_symbol, rune_spirit | bridle, hourglass, lock_and_key, merchants_scale, rune_coin, rune_ink, scriptorium, tome_body, tome_soul |
| Aristocratic | scholar | crystal, reed, feather | rune_mind, spyglass | chalk, enchanters_table, holy_symbol, hourglass, magic_staff, rune_spirit, scriptorium, starlight_catcher, tome_body, tome_soul, wand, written_scroll |
| Aristocratic | scribe | reed, skin, feather | rune_ink, scriptorium, tome_body, tome_soul, written_scroll | rune_mind, wand, workbench |
| Artists | acrobat | feather, fiber, bone | rune_motion | bridle, cloth_chest_armor, cloth_cloak, cloth_head_armor, cloth_leg_armor, quilted_cloak, saddlepack |
| Artists | actor | feather, fiber, bone | rune_voice | cloth_chest_armor, cloth_cloak, cloth_head_armor, cloth_leg_armor, dagger, mirror, quilted_cloak, rune_heart, rune_shadow, saddlepack |
| Artists | clown | feather, fiber, bone | rune_motion | bolt_girdle, cloth_chest_armor, cloth_cloak, cloth_head_armor, cloth_leg_armor, quilted_cloak, rune_voice, saddlepack, signal_whistle |
| Artists | firespitter | feather, fiber, bone | rune_heart | alchemy_stand, cloth_chest_armor, cloth_cloak, cloth_head_armor, cloth_leg_armor, quilted_cloak, wand |
| Artists | painter | pigment, stone, feather | chalk | lapidary_bench, mortar_and_pestle, rune_ink, workbench |
| Artists | storyteller | feather, fiber, bone | rune_voice | bridle, cloth_cloak, quilted_cloak, rune_ink, saddlepack, scriptorium, wand, written_scroll |
| CraftArmor | armorer | ore, wood, sand | anvil, chainmail_chest_armor, chainmail_head_armor, chainmail_leg_armor, darksteel_chest_armor, darksteel_head_armor, darksteel_leg_armor, darksteel_shield, metal_chest_armor, metal_head_armor, metal_leg_armor, metal_shield | reinforced_wooden_shield |
| CraftFurniture | carpenter | wood, fiber, bone | enchanters_table, ladder, loom, oven, scriptorium, spinning_wheel, tanning_rack, workbench | cart, rune_craft |
| CraftGarment | dyer | pigment, herbs, fiber | lacquer, mortar_and_pestle | chitin_shield, cloth_cloak, ebony_chest_armor, ebony_head_armor, ebony_leg_armor, ebony_shield, quilted_cloak |
| CraftGarment | leatherworker | hide, skin, bone | bolt_girdle, leather_chest_armor, leather_cloak, leather_head_armor, leather_leg_armor, saddle, saddlepack, shot_pouch, workbench | - |
| CraftGarment | tanner | hide, skin, monster_part | chitin_chest_armor, chitin_head_armor, chitin_leg_armor, chitin_shield, fur_cloak, leather_barding, tanning_rack | - |
| CraftGarment | weaver | fiber, feather, reed | bridle, cloth_chest_armor, cloth_cloak, cloth_head_armor, cloth_leg_armor, loom, quilted_cloak, spinning_wheel | rune_motion |
| CraftGlass | glassblower | sand, crystal, ore | alchemy_stand, furnace, glass_lantern, hourglass, kiln, lapidary_bench, mirror | - |
| CraftGlass | jeweler | crystal, ore, sand | grinding_stone, lapidary_bench, magic_staff, mirror, rune_senses, wand | holy_symbol, meteoric_chest_armor, meteoric_head_armor, meteoric_leg_armor, meteoric_shield, rune_coin |
| CraftStone | mason | stone, clay, sand | furnace, grinding_stone, kiln, oven | pickaxe, rune_yoke |
| CraftStone | potter | clay, sand, stone | alchemy_stand, kiln, mortar_and_pestle | shovel |
| CraftStone | stonemason | stone, crystal, clay | furnace, grinding_stone, lapidary_bench, mortar_and_pestle | pickaxe |
| CraftTool | tinsmith | ore, clockwork, wood | chain, crossbow, crowbar, grappling_hook, lock_and_key, manacles, merchants_scale, metal_barding, quiver, rune_craft, wrench | darksteel_chest_armor, darksteel_head_armor, darksteel_leg_armor, darksteel_shield |
| CraftWeapon | blacksmith | ore, wood, sand | anvil, axe, battle_axe, dagger, greatsword, mace, short_sword, sickle, spear, sword, warhammer, whetstone | rune_force |
| CraftWood | cooper | wood, bone, pigment | bolt_girdle, bow, crossbow, ebony_chest_armor, ebony_head_armor, ebony_leg_armor, ebony_shield, quiver, reinforced_wooden_shield, wooden_shield, workbench | rune_craft |
| Food | baker | harvest, herbs, wood | fig_cake, fishermans_ration, iron_ration, oven | mortar_and_pestle, rune_hearth |
| Food | brewmaster | harvest, herbs, fish | mortar_and_pestle, oven, pickled_fish, rune_hearth | alchemy_stand, rune_life |
| Food | butcher | meat, bone, herbs | jerky, smokehouse | whetstone |
| Food | cook | meat, fish, harvest | oven, roasted_nuts, rune_hearth | fig_cake, iron_ration, mortar_and_pestle, pickled_fish, smoked_fish |
| Military | guard | ore, hide, monster_part | rune_senses | chain, chainmail_chest_armor, chainmail_head_armor, chainmail_leg_armor, crossbow, lock_and_key, mace, manacles, reinforced_wooden_shield, rune_force, signal_whistle, spear, wooden_shield |
| Military | soldier | ore, fiber, monster_part | rune_force | cloth_chest_armor, cloth_head_armor, cloth_leg_armor, grappling_hook, iron_ration, metal_barding, metal_chest_armor, metal_head_armor, metal_leg_armor, metal_shield, rune_voice, rune_yoke, short_sword, signal_whistle, spear, spyglass, sword |
| Rural | farmer | harvest, fiber, herbs | oven, rune_yoke, shovel, sickle, smokehouse, spinning_wheel | ladder, roasted_nuts, rune_hearth |
| Rural | fisher | fish, reed, fiber | fishermans_ration, fishing_pole, net, smoked_fish, smokehouse | pickled_fish, rune_road, rune_senses, spear |
| Rural | herder | hide, meat, fiber | bridle, rune_yoke, saddle, signal_whistle, spinning_wheel, tanning_rack | cart, fur_cloak, leather_barding, leather_cloak, rune_heart, rune_road |
| Rural | hunter | meat, hide, feather | bow, hunters_charm, monster_trap, quiver, sling, smokehouse, spear, tanning_rack | fur_cloak, jerky, leather_chest_armor, leather_cloak, leather_head_armor, leather_leg_armor, net, rune_motion, rune_senses, rune_shadow, spyglass, whetstone |
| Rural | miner | ore, stone, crystal | furnace, grinding_stone, kiln, pickaxe | crowbar, glass_lantern, rune_yoke, shovel, warhammer |
| Trade | merchant | wood, harvest, monster_part | cart, rune_coin | bridle, leather_barding, leather_cloak, merchants_scale, rune_road, saddle, saddlepack |
| Trade | trader | harvest, stone, monster_part | cart, rune_road | bridle, fig_cake, iron_ration, jerky, leather_cloak, merchants_scale, pickled_fish, roasted_nuts, rune_coin, saddlepack, smoked_fish, smokehouse |
<!-- END generated: professions -->

## Crafting XP

Each profession can gain at most 30% of what its next level costs per day, from raw-material and final-item XP combined — grinding past that cap earns nothing more until the next day.

Crafting pays out two kinds of XP, which can land on different professions from the same craft. **Raw-material XP** is automatic: we count all raw materials used across a recipe's full creation chain, but not tools or other ingredients that already have their own blueprint. Consuming a raw material grants XP equal to the amount consumed to every profession the character has that works that material (see Professions: Raw Materials and Starting Blueprints) — a single craft can pay out to more than one profession at once if its raw materials overlap across professions.

**Final-item XP** only applies to genuinely blueprint-gated tools and items (not plain processing steps like refining ore or tanning leather): finishing one pays out a flat, tier-scaled assembly bonus — `10% × the item's full raw-material chain × its tier` — on top of whatever raw-material XP was already earned crafting its ingredients. Unlike raw-material XP, this bonus isn't tied to a fixed profession — the character's selected prime profession receives it.

<!-- BEGIN generated: blueprint-xp -->
| Item | Blueprint | Raw XP | Raw Materials | T1 Bonus | T2 Bonus | T3 Bonus | T4 Bonus | T5 Bonus | T6 Bonus | T1 Total XP |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| Ebony Shield | Ebony Shield | 530 | Pigment x240, Herbs x144, Wood x96, Bone x50 | 53 | 106 | 159 | 212 | 265 | 318 | 583 |
| Chitin Shield | Chitin Shield | 507 | Pigment x240, Herbs x144, Hide x72, Wood x36, Monster Part x15 | 51 | 101 | 152 | 203 | 254 | 304 | 558 |
| Greatsword | Greatsword | 477 | Ore x375, Wood x102 | 48 | 95 | 143 | 191 | 238 | 286 | 525 |
| Warhammer | Warhammer | 477 | Ore x375, Wood x102 | 48 | 95 | 143 | 191 | 238 | 286 | 525 |
| Battle Axe | Battle Axe | 469 | Ore x375, Wood x94 | 47 | 94 | 141 | 188 | 235 | 281 | 516 |
| Anvil | Anvil | 370 | Ore x310, Wood x60 | 37 | 74 | 111 | 148 | 185 | 222 | 407 |
| Darksteel Chest Armor | Darksteel Chest Armor | 358 | Ore x300, Wood x30, Clockwork x28 | 36 | 72 | 107 | 143 | 179 | 215 | 394 |
| Darksteel Head Armor | Darksteel Head Armor | 358 | Ore x300, Wood x30, Clockwork x28 | 36 | 72 | 107 | 143 | 179 | 215 | 394 |
| Darksteel Leg Armor | Darksteel Leg Armor | 358 | Ore x300, Wood x30, Clockwork x28 | 36 | 72 | 107 | 143 | 179 | 215 | 394 |
| Meteoric Chest Armor | Meteoric Chest Armor | 350 | Crystal x140, Ore x120, Essence x90 | 35 | 70 | 105 | 140 | 175 | 210 | 385 |
| Meteoric Head Armor | Meteoric Head Armor | 350 | Crystal x140, Ore x120, Essence x90 | 35 | 70 | 105 | 140 | 175 | 210 | 385 |
| Meteoric Leg Armor | Meteoric Leg Armor | 350 | Crystal x140, Ore x120, Essence x90 | 35 | 70 | 105 | 140 | 175 | 210 | 385 |
| Ebony Chest Armor | Ebony Chest Armor | 340 | Wood x132, Bone x80, Pigment x80, Herbs x48 | 34 | 68 | 102 | 136 | 170 | 204 | 374 |
| Ebony Head Armor | Ebony Head Armor | 340 | Wood x132, Bone x80, Pigment x80, Herbs x48 | 34 | 68 | 102 | 136 | 170 | 204 | 374 |
| Ebony Leg Armor | Ebony Leg Armor | 340 | Wood x132, Bone x80, Pigment x80, Herbs x48 | 34 | 68 | 102 | 136 | 170 | 204 | 374 |
| Chitin Chest Armor | Chitin Chest Armor | 314 | Hide x144, Pigment x80, Herbs x48, Monster Part x30, Wood x12 | 31 | 63 | 94 | 126 | 157 | 188 | 345 |
| Chitin Head Armor | Chitin Head Armor | 314 | Hide x144, Pigment x80, Herbs x48, Monster Part x30, Wood x12 | 31 | 63 | 94 | 126 | 157 | 188 | 345 |
| Chitin Leg Armor | Chitin Leg Armor | 314 | Hide x144, Pigment x80, Herbs x48, Monster Part x30, Wood x12 | 31 | 63 | 94 | 126 | 157 | 188 | 345 |
| Mace | Mace | 314 | Ore x250, Wood x64 | 31 | 63 | 94 | 126 | 157 | 188 | 345 |
| Sword | Sword | 314 | Ore x250, Wood x64 | 31 | 63 | 94 | 126 | 157 | 188 | 345 |
| Metal Chest Armor | Metal Chest Armor | 310 | Ore x250, Wood x60 | 31 | 62 | 93 | 124 | 155 | 186 | 341 |
| Metal Head Armor | Metal Head Armor | 310 | Ore x250, Wood x60 | 31 | 62 | 93 | 124 | 155 | 186 | 341 |
| Metal Leg Armor | Metal Leg Armor | 310 | Ore x250, Wood x60 | 31 | 62 | 93 | 124 | 155 | 186 | 341 |
| Chainmail Chest Armor | Chainmail Chest Armor | 255 | Ore x225, Wood x30 | 26 | 51 | 76 | 102 | 128 | 153 | 281 |
| Chainmail Head Armor | Chainmail Head Armor | 255 | Ore x225, Wood x30 | 26 | 51 | 76 | 102 | 128 | 153 | 281 |
| Chainmail Leg Armor | Chainmail Leg Armor | 255 | Ore x225, Wood x30 | 26 | 51 | 76 | 102 | 128 | 153 | 281 |
| Darksteel Shield | Darksteel Shield | 242 | Ore x200, Wood x30, Clockwork x12 | 24 | 48 | 73 | 97 | 121 | 145 | 266 |
| Axe | Axe | 226 | Ore x180, Wood x46 | 23 | 45 | 68 | 90 | 113 | 136 | 249 |
| Meteoric Shield | Meteoric Shield | 215 | Crystal x86, Ore x75, Essence x54 | 22 | 43 | 64 | 86 | 108 | 129 | 237 |
| Short Sword | Short Sword | 193 | Ore x150, Wood x43 | 19 | 39 | 58 | 77 | 96 | 116 | 212 |
| Crossbow | Crossbow | 171 | Ore x75, Wood x60, Fiber x36 | 17 | 34 | 51 | 68 | 86 | 103 | 188 |
| Reinforced Wooden Shield | Reinforced Wooden Shield | 167 | Ore x125, Wood x42 | 17 | 33 | 50 | 67 | 84 | 100 | 184 |
| Spear | Spear | 163 | Ore x125, Wood x38 | 16 | 33 | 49 | 65 | 82 | 98 | 179 |
| Metal Shield | Metal Shield | 159 | Ore x125, Wood x34 | 16 | 32 | 48 | 64 | 80 | 95 | 175 |
| Sickle | Sickle | 159 | Ore x125, Wood x34 | 16 | 32 | 48 | 64 | 80 | 95 | 175 |
| Pickaxe | Pickaxe | 157 | Ore x125, Wood x32 | 16 | 31 | 47 | 63 | 78 | 94 | 173 |
| Dagger | Dagger | 155 | Ore x125, Wood x30 | 16 | 31 | 46 | 62 | 78 | 93 | 171 |
| Bow | Bow | 152 | Fiber x132, Wood x20 | 15 | 30 | 46 | 61 | 76 | 91 | 167 |
| Leather Chest Armor | Leather Chest Armor | 150 | Hide x120, Wood x18, Bone x12 | 15 | 30 | 45 | 60 | 75 | 90 | 165 |
| Leather Head Armor | Leather Head Armor | 150 | Hide x120, Wood x18, Bone x12 | 15 | 30 | 45 | 60 | 75 | 90 | 165 |
| Leather Leg Armor | Leather Leg Armor | 150 | Hide x120, Wood x18, Bone x12 | 15 | 30 | 45 | 60 | 75 | 90 | 165 |
| Lacquer | Lacquer | 140 | Pigment x80, Herbs x48, Wood x12 | 14 | 28 | 42 | 56 | 70 | 84 | 154 |
| Kiln | Kiln | 86 | Clay x60, Sand x20, Stone x6 | 9 | 17 | 26 | 34 | 43 | 52 | 95 |
| Furnace | Furnace | 74 | Clay x36, Stone x16, Sand x12, Ore x10 | 7 | 15 | 22 | 30 | 37 | 44 | 81 |
| Cloth Chest Armor | Cloth Chest Armor | 72 | Fiber x72 | 7 | 14 | 22 | 29 | 36 | 43 | 79 |
| Cloth Head Armor | Cloth Head Armor | 72 | Fiber x72 | 7 | 14 | 22 | 29 | 36 | 43 | 79 |
| Cloth Leg Armor | Cloth Leg Armor | 72 | Fiber x72 | 7 | 14 | 22 | 29 | 36 | 43 | 79 |
| Loom | Loom | 62 | Wood x46, Fiber x12, Bone x4 | 6 | 12 | 19 | 25 | 31 | 37 | 68 |
| Leather Barding | Leather Barding | 58 | Hide x48, Monster Part x10 | 6 | 12 | 17 | 23 | 29 | 35 | 64 |
| Lapidary Bench | Lapidary Bench | 54 | Clay x24, Stone x12, Ore x10, Sand x8 | 5 | 11 | 16 | 22 | 27 | 32 | 59 |
| Grinding Stone | Grinding Stone | 51 | Clay x24, Stone x14, Sand x8, Ore x5 | 5 | 10 | 15 | 20 | 26 | 31 | 56 |
| Heart Rune | Heart Rune | 48 | Clay x18, Pigment x8, Essence x6, Meat x6, Sand x6, Monster Part x4 | 5 | 10 | 14 | 19 | 24 | 29 | 53 |
| Antidote Potion | Antidote Potion | 44 | Herbs x26, Sand x12, Venom x6 | 4 | 9 | 13 | 18 | 22 | 26 | 48 |
| Saddlepack | Saddlepack | 44 | Hide x26, Fiber x18 | 4 | 9 | 13 | 18 | 22 | 26 | 48 |
| Life Rune | Life Rune | 43 | Harvest x14, Essence x9, Herbs x8, Monster Part x6, Stone x6 | 4 | 9 | 13 | 17 | 22 | 26 | 47 |
| Craft Rune | Craft Rune | 42 | Clay x12, Clockwork x10, Stone x10, Essence x6, Sand x4 | 4 | 8 | 13 | 17 | 21 | 25 | 46 |
| Enchanters Table | Enchanters Table | 42 | Wood x30, Crystal x6, Bone x4, Herbs x1, Monster Part x1 | 4 | 8 | 13 | 17 | 21 | 25 | 46 |
| Force Rune | Force Rune | 42 | Stone x18, Monster Part x10, Bone x8, Essence x6 | 4 | 8 | 13 | 17 | 21 | 25 | 46 |
| Healing Potion | Healing Potion | 42 | Herbs x26, Sand x12, Harvest x4 | 4 | 8 | 13 | 17 | 21 | 25 | 46 |
| Mana Potion | Mana Potion | 42 | Crystal x15, Sand x12, Essence x9, Monster Part x6 | 4 | 8 | 13 | 17 | 21 | 25 | 46 |
| Motion Rune | Motion Rune | 42 | Feather x18, Hide x8, Crystal x6, Stone x6, Essence x4 | 4 | 8 | 13 | 17 | 21 | 25 | 46 |
| Voice Rune | Voice Rune | 42 | Skin x14, Reed x12, Stone x10, Essence x6 | 4 | 8 | 13 | 17 | 21 | 25 | 46 |
| Senses Rune | Senses Rune | 41 | Crystal x21, Stone x10, Fish x6, Essence x4 | 4 | 8 | 12 | 16 | 21 | 25 | 45 |
| Shadow Rune | Shadow Rune | 40 | Herbs x8, Pigment x8, Stone x8, Essence x6, Venom x6, Monster Part x4 | 4 | 8 | 12 | 16 | 20 | 24 | 44 |
| Scriptorium | Scriptorium | 39 | Wood x30, Fiber x5, Bone x4 | 4 | 8 | 12 | 16 | 20 | 23 | 43 |
| Saddle | Saddle | 37 | Hide x32, Wood x3, Bone x2 | 4 | 7 | 11 | 15 | 18 | 22 | 41 |
| Workbench | Workbench | 37 | Wood x30, Bone x4, Feather x1, Reed x1, Skin x1 | 4 | 7 | 11 | 15 | 18 | 22 | 41 |
| Metal Barding | Metal Barding | 36 | Ore x20, Hide x12, Bone x2, Fish x2 | 4 | 7 | 11 | 14 | 18 | 22 | 40 |
| Sling | Sling | 36 | Fiber x24, Hide x12 | 4 | 7 | 11 | 14 | 18 | 22 | 40 |
| Spirit Rune | Spirit Rune | 36 | Essence x12, Bone x10, Monster Part x8, Stone x6 | 4 | 7 | 11 | 14 | 18 | 22 | 40 |
| Tanning Rack | Tanning Rack | 34 | Wood x24, Ore x10 | 3 | 7 | 10 | 14 | 17 | 20 | 37 |
| Venom Vial | Venom Vial | 33 | Herbs x12, Sand x12, Venom x9 | 3 | 7 | 10 | 13 | 16 | 20 | 36 |
| Cart | Cart | 32 | Wood x32 | 3 | 6 | 10 | 13 | 16 | 19 | 35 |
| Shovel | Shovel | 32 | Ore x25, Wood x7 | 3 | 6 | 10 | 13 | 16 | 19 | 35 |
| Alchemy Stand | Alchemy Stand | 31 | Clay x18, Sand x6, Ore x5, Stone x2 | 3 | 6 | 9 | 12 | 16 | 19 | 34 |
| Wooden Shield | Wooden Shield | 28 | Wood x16, Hide x12 | 3 | 6 | 8 | 11 | 14 | 17 | 31 |
| Leather Cloak | Leather Cloak | 26 | Hide x18, Fiber x6, Bone x1, Fish x1 | 3 | 5 | 8 | 10 | 13 | 16 | 29 |
| Cloth Cloak | Cloth Cloak | 25 | Fiber x25 | 2 | 5 | 8 | 10 | 12 | 15 | 27 |
| Glass Lantern | Glass Lantern | 25 | Sand x12, Ore x10, Crystal x3 | 2 | 5 | 8 | 10 | 12 | 15 | 27 |
| Hearth Rune | Hearth Rune | 25 | Clay x12, Harvest x5, Meat x4, Sand x4 | 2 | 5 | 8 | 10 | 12 | 15 | 27 |
| Road Rune | Road Rune | 25 | Reed x8, Hide x6, Stone x6, Sand x5 | 2 | 5 | 8 | 10 | 12 | 15 | 27 |
| Spinning Wheel | Spinning Wheel | 25 | Wood x23, Bone x2 | 2 | 5 | 8 | 10 | 12 | 15 | 27 |
| Yoke Rune | Yoke Rune | 25 | Bone x8, Hide x6, Stone x6, Harvest x5 | 2 | 5 | 8 | 10 | 12 | 15 | 27 |
| Bolt Girdle | Bolt Girdle | 24 | Hide x12, Wood x12 | 2 | 5 | 7 | 10 | 12 | 14 | 26 |
| Coin Rune | Coin Rune | 24 | Stone x8, Crystal x6, Sand x6, Fish x4 | 2 | 5 | 7 | 10 | 12 | 14 | 26 |
| Fur Cloak | Fur Cloak | 24 | Hide x24 | 2 | 5 | 7 | 10 | 12 | 14 | 26 |
| Quilted Cloak | Quilted Cloak | 24 | Feather x24 | 2 | 5 | 7 | 10 | 12 | 14 | 26 |
| Shot Pouch | Shot Pouch | 24 | Fiber x12, Hide x12 | 2 | 5 | 7 | 10 | 12 | 14 | 26 |
| Bridle | Bridle | 22 | Fiber x12, Hide x8, Bone x1, Fish x1 | 2 | 4 | 7 | 9 | 11 | 13 | 24 |
| Hunters Charm | Hunters Charm | 22 | Monster Part x12, Bone x10 | 2 | 4 | 7 | 9 | 11 | 13 | 24 |
| Jerky | Jerky | 22 | Meat x9, Herbs x6, Wood x5, Harvest x2 | 2 | 4 | 7 | 9 | 11 | 13 | 24 |
| Magic Staff | Magic Staff | 22 | Wood x16, Crystal x6 | 2 | 4 | 7 | 9 | 11 | 13 | 24 |
| Quiver | Quiver | 22 | Wood x16, Ore x5, Skin x1 | 2 | 4 | 7 | 9 | 11 | 13 | 24 |
| Chain | Chain | 20 | Ore x20 | 2 | 4 | 6 | 8 | 10 | 12 | 22 |
| Mortar And Pestle | Mortar And Pestle | 20 | Clay x12, Sand x4, Stone x4 | 2 | 4 | 6 | 8 | 10 | 12 | 22 |
| Wrench | Wrench | 20 | Ore x20 | 2 | 4 | 6 | 8 | 10 | 12 | 22 |
| Mirror | Mirror | 17 | Sand x12, Ore x5 | 2 | 3 | 5 | 7 | 8 | 10 | 19 |
| Starlight Catcher | Starlight Catcher | 17 | Sand x12, Crystal x3, Reed x2 | 2 | 3 | 5 | 7 | 8 | 10 | 19 |
| Fig Cake | Fig Cake | 15 | Harvest x8, Reed x4, Herbs x3 | 2 | 3 | 4 | 6 | 8 | 9 | 17 |
| Grappling Hook | Grappling Hook | 15 | Ore x15 | 2 | 3 | 4 | 6 | 8 | 9 | 17 |
| Manacles | Manacles | 15 | Ore x15 | 2 | 3 | 4 | 6 | 8 | 9 | 17 |
| Roasted Nuts | Roasted Nuts | 15 | Harvest x10, Wood x5 | 2 | 3 | 4 | 6 | 8 | 9 | 17 |
| Ink Rune | Ink Rune | 14 | Pigment x8, Stone x6 | 1 | 3 | 4 | 6 | 7 | 8 | 15 |
| Net | Net | 14 | Fiber x12, Wood x2 | 1 | 3 | 4 | 6 | 7 | 8 | 15 |
| Mind Rune | Mind Rune | 13 | Skin x6, Stone x4, Essence x3 | 1 | 3 | 4 | 5 | 6 | 8 | 14 |
| Oven | Oven | 13 | Wood x8, Stone x5 | 1 | 3 | 4 | 5 | 6 | 8 | 14 |
| Tome Body | Tome Body | 12 | Fiber x6, Hide x6 | 1 | 2 | 4 | 5 | 6 | 7 | 13 |
| Tome Soul | Tome Soul | 12 | Fiber x6, Hide x6 | 1 | 2 | 4 | 5 | 6 | 7 | 13 |
| Pickled Fish | Pickled Fish | 11 | Clay x8, Fish x2, Herbs x1 | 1 | 2 | 3 | 4 | 6 | 7 | 12 |
| Chalk | Chalk | 10 | Stone x6, Pigment x4 | 1 | 2 | 3 | 4 | 5 | 6 | 11 |
| Crowbar | Crowbar | 10 | Ore x10 | 1 | 2 | 3 | 4 | 5 | 6 | 11 |
| Fishermans Ration | Fishermans Ration | 10 | Fiber x10 | 1 | 2 | 3 | 4 | 5 | 6 | 11 |
| Iron Ration | Iron Ration | 10 | Fiber x10 | 1 | 2 | 3 | 4 | 5 | 6 | 11 |
| Lock And Key | Lock And Key | 10 | Ore x10 | 1 | 2 | 3 | 4 | 5 | 6 | 11 |
| Signal Whistle | Signal Whistle | 10 | Bone x5, Reed x4, Fish x1 | 1 | 2 | 3 | 4 | 5 | 6 | 11 |
| Smoked Fish | Smoked Fish | 10 | Fish x5, Wood x5 | 1 | 2 | 3 | 4 | 5 | 6 | 11 |
| Whetstone | Whetstone | 10 | Stone x6, Sand x4 | 1 | 2 | 3 | 4 | 5 | 6 | 11 |
| Holy Symbol | Holy Symbol | 9 | Hide x6, Crystal x3 | 1 | 2 | 3 | 4 | 4 | 5 | 10 |
| Monster Trap | Monster Trap | 9 | Fiber x6, Wood x3 | 1 | 2 | 3 | 4 | 4 | 5 | 10 |
| Smokehouse | Smokehouse | 9 | Hide x4, Meat x3, Harvest x2 | 1 | 2 | 3 | 4 | 4 | 5 | 10 |
| Ladder | Ladder | 8 | Wood x6, Fiber x2 | 1 | 2 | 2 | 3 | 4 | 5 | 9 |
| Spyglass | Spyglass | 8 | Ore x5, Crystal x3 | 1 | 2 | 2 | 3 | 4 | 5 | 9 |
| Hourglass | Hourglass | 7 | Sand x7 | 1 | 1 | 2 | 3 | 4 | 4 | 8 |
| Wand | Wand | 7 | Wood x4, Crystal x3 | 1 | 1 | 2 | 3 | 4 | 4 | 8 |
| Written Scroll | Written Scroll | 6 | Skin x6 | 1 | 1 | 2 | 2 | 3 | 4 | 7 |
| Fishing Pole | Fishing Pole | 4 | Wood x3, Fiber x1 | 0 | 1 | 1 | 2 | 2 | 2 | 4 |
| Merchants Scale | Merchants Scale | 4 | Stone x2, Wood x2 | 0 | 1 | 1 | 2 | 2 | 2 | 4 |
<!-- END generated: blueprint-xp -->

### Items and Tools Without a Blueprint

These recipes need no learned blueprint to craft, so they never earn the tier-scaled assembly bonus above — only the raw-material XP their full chain pays out.

In both tables, raw materials are counted down the whole creation chain, and an ingredient with options (torch, candle, oil, leather, rope, glass pane, arrow, bolt, coal) is counted with its first option.

<!-- BEGIN generated: no-blueprint-xp -->
| Item | Raw XP | Raw Materials |
|---|---:|---|
| Metal Bar | 155 | Ore x125, Wood x30 |
| Tent | 99 | Fiber x96, Wood x3 |
| Metal Ingot | 30 | Ore x25, Wood x5 |
| Woven Cloth | 24 | Fiber x24 |
| Ink | 17 | Herbs x6, Sand x6, Wood x5 |
| Metal Spikes | 15 | Ore x15 |
| Backpack | 10 | Hide x10 |
| Hearty Stew | 9 | Harvest x3, Herbs x3, Meat x3 |
| Fish Chowder | 8 | Harvest x3, Herbs x3, Fish x2 |
| Bangers | 7 | Herbs x3, Meat x3, Harvest x1 |
| Glass Pane | 6 | Sand x6 |
| Herbal Extract | 6 | Herbs x6 |
| Leather | 6 | Hide x6 |
| Rope | 6 | Hide x6 |
| Stone Axe | 6 | Wood x3, Stone x2, Hide x1 |
| Thread | 6 | Fiber x6 |
| Almost Lucky Pebble | 5 | Stone x3, Bone x2 |
| Bedroll | 5 | Hide x3, Fiber x2 |
| Blabber Stone | 5 | Stone x3, Feather x2 |
| Club | 5 | Wood x5 |
| Firewood | 5 | Wood x5 |
| Glitter Stone | 5 | Stone x3, Crystal x2 |
| Grunt Stone | 5 | Stone x3, Monster Part x2 |
| Hiccup Stone | 5 | Stone x3, Harvest x2 |
| Moon Spoon Stone | 5 | Stone x3, Sand x2 |
| Puffing Pebble | 5 | Stone x3, Reed x2 |
| Rude Rock | 5 | Stone x3, Skin x2 |
| Smudgy Pebble | 5 | Stone x3, Pigment x2 |
| Tiptoe Stone | 5 | Stone x3, Hide x2 |
| Whatsit Stone | 5 | Stone x3, Fish x2 |
| Wobbly Pebble | 5 | Stone x3, Clay x2 |
| Clay Crock | 4 | Clay x4 |
| Ground Spice | 4 | Herbs x3, Harvest x1 |
| Parchment | 4 | Reed x4 |
| Plank | 4 | Wood x4 |
| Quill | 4 | Feather x4 |
| Sand | 4 | Stone x4 |
| Sharpened Stick | 4 | Bone x2, Hide x1, Wood x1 |
| Cut Crystal | 3 | Crystal x3 |
| Grilled Fish Skewer | 3 | Fish x2, Wood x1 |
| Roast Haunch | 3 | Meat x3 |
| Tinderbox | 3 | Stone x2, Wood x1 |
| Waterskin | 3 | Skin x3 |
| Arrow | 2 | Bone x1, Feather x1 |
| Bolt | 2 | Bone x1, Stone x1 |
| Candle | 2 | Hide x1, Reed x1 |
| Clay Shot | 2 | Clay x2 |
| Cooked Fish | 2 | Fish x2 |
| Oil | 2 | Bone x1, Fish x1 |
| Sling Stone | 2 | Stone x2 |
| Torch | 2 | Bone x1, Reed x1 |
| Clockwork | 0 | Clockwork Bits x10 (found) |
<!-- END generated: no-blueprint-xp -->

### Light Sources

*Light is for foraging, which moves into adventures soon; these numbers may change with it.*

Mining ore, crystal and clockwork needs 1 hour of light per unit the site gives - without it they are dug in the dark: half the find and a risk of accidents. Every light costs 2 raw materials at tier 1 (crafting takes the first option you have enough of); the raw materials' tier follows the light's tier, and burn time doubles each tier. A burning light also counts like a weapon for the trip:

| Light Source | Raw Materials | Burns (T1 / T6) | Raw per Hour (T1) | Bonus (T1 / T6) |
|---|---|---:|---:|---:|
| Candle | Hide or Monster Part or Meat (or Harvest x2) + Reed or Fiber | 1h / 32h | 2.0 | +15% / +65% |
| Torch | Bone or Wood + Reed or Hide or Fiber | 2h / 64h | 1.0 | +25% / +75% |
| Glass Lantern + Oil (per flask) | Oil: Fish or Monster Part or Meat + Bone or Harvest or Fiber · Lantern once: Sand x12, Ore x10, Crystal x3, Meat x3, Bone x2 | 4h / 128h | 0.5 | +35% / +85% |

Candles are the cheap starter light: no tools, from hide, meat or harvest most characters have - but they cost the most per hour and give the smallest bonus. Torches are the everyday light. The lantern costs a kiln and 30 raw materials once (28 if you hold a dagger for its carcass instead of making a bone blade), then burns its oil at a quarter of a candle's cost with the best bonus. A lantern burns as long as the lower of its own and its oil's tier (a tier-6 lantern with tier-1 oil only gets 4h, and its bonus is the tier-1 lantern's). On a trip, oil burns first, then torches, then candles, each lowest tier first; the burning light with the highest bonus sets the trip's bonus. Light stacks 10 per slot, so 10 oil is 40h in one slot (plus the lantern's own slot), 10 torches 20h, 10 candles 10h.

Total raw material cost to keep a light burning, tier 1:

| Duration | Candle | Torch | Lantern + Oil |
|---|---:|---:|---:|
| 10h | 20 | 10 | 36 |
| 20h | 40 | 20 | 40 |
| 40h | 80 | 40 | 50 |
| 60h | 120 | 60 | 60 |
| 100h | 200 | 100 | 80 |

The lantern pays for itself against torches after about 60 hours - and finds 10% more on every lit trip from the start. It wears like any gathering item (a 5% chance per trip to drop a condition level), so it lasts for many trips.

## Food

Food heals lost attribute points - each dish or preserve feeds either the **Body** or the **Soul**. Numbers live in `backend/data/food-rules.json`.

| Kind | Items | Blueprint | How it works |
|---|---|---|---|
| **Fresh** (everyday, cheapest) | Cooked Fish, Roast Haunch, Bangers (Body); Fish Skewer, Fish Chowder, Hearty Stew (Soul) | none | Eaten the moment the craft is collected - never stored. Heals **1 point**. **Each dish once per character per 24 hours**, cooked one at a time. |
| **Preserved** (stockpile, more expensive) | Jerky, Smoked Fish, Pickled Fish (Body); Roasted Nuts, Fig Cake (Soul) | yes | Stored, eaten any time ("Eat" in the item popup) from home, camp or your bags. Each unit heals **3 points**. Carried on an adventure it counts as provisions - and **all carried preserved food is used up when the adventure ends**. |
| **Rations** (carefree, most expensive) | Iron Ration, Fisherman's Ration | yes | Carried on an adventure they are your provisions. After the adventure the ration is used up only with a **10% chance**. They don't heal. |

### Healing Body and Soul

A character's attributes come in two groups - **Body** (Might, Agility, Endurance, Precision) and **Soul** (Will, Insight, Lore, Presence). Lost points come back three ways:

- **Rest:** one point per 20 hours of uninterrupted free time, on its own.
- **Fresh dishes:** each of the six dishes heals 1 point once a day - the three Body dishes up to **3 Body points**, the three Soul dishes up to **3 Soul points** per day. Cooking the same dish again the same day is refused; a different dish is fine.
- **Preserved food:** 3 points per unit in its group, any time, as often as you have food - the expensive way to heal fast or on the road.

Food never revives: a drained Body (dead) or drained Soul (soulless) doesn't heal, from rest or food.

Rations take preserved food from several trades: the Iron Ration needs jerky (butcher), roasted nuts (cook) and fig cake (baker); the Fisherman's Ration smoked fish (fisher) and fig cake (baker). For now provisions are only recorded in the adventure log - stories will decide later what an adventure without them costs.

## Storage, Bags and Weight

Your things are kept in four places:

| Place | What it is |
|---|---|
| **Vault** | shared by all your heroes. It trades only with a hero's home, and can put gear straight onto a hero who is at home - never during an adventure. |
| **Home** | one per hero, with no slot limit, used while the hero is free. |
| **Camp** | one per hero on an adventure, used while resting; whatever is left there when the adventure ends is lost. |
| **Bags** | the worn backpack, saddlepack (on a mount) and cart, which travel with the hero. |

Home trades with the vault, the body and the bags while the hero is free; camp trades with the body and the bags while the hero rests on an adventure, never with home or the vault. Body and bags trade with each other at any time.

### Bags

Only a **worn** bag carries anything, and a hero wears one of each. Its slots come from its tier:

| Tier | Backpack | Backpack Slots | Saddlepack Slots | Cart Slots |
|---|---|---:|---:|---:|
| 1 | Bindle Backpack | 4 | 8 | 6 |
| 2 | Ragged Backpack | 7 | 16 | 10 |
| 3 | Traveler's Backpack | 10 | 28 | 14 |
| 4 | Journeyman's Backpack | 14 | 40 | 18 |
| 5 | Adventurer's Backpack | 17 | 56 | 22 |
| 6 | Explorer's Great Backpack | 20 | 80 | 26 |

Taking a bag off sends it home (or to camp) with everything in it. Bags, mounts and companions never go into a bag; the ladder goes only into the cart. Everything else fits any bag with room.

### Size Classes & Slot Weight

Every piece of gear belongs to a size class, which decides how many bag slots one unit of it costs:

| Size Class | Slots per Item |
|---|---:|
| Tiny | 1 |
| Light | 1 |
| Medium | 2 |
| Heavy | 4 |
| Extra Large | 16 |

Tiny and Light both take 1 slot each — the difference is that a Tiny item is often stackable.

### Stacking Limits

Raw and processed crafting materials (ore, wood, meat, fiber, and so on) stack by their own fixed limit:

| Kind | Units per Slot |
|---|---:|
| Raw material | 40 |
| Processed material | 20 |
| Stackable Tiny item (ammo, potions, food, runes and similar) | 10 |

So 41 wood takes two slots, and 10 arrows one. Runes never wear out; each tier of a rune is a stack of its own. Most gear — weapons, armor, tools — doesn't stack: each piece takes its own slots at its size class's weight.

### Carry Weight

What a hero wears, plus the backpack and everything in it, counts against their carry weight: `10 + (Might + Endurance) / 3`. The stats page shows **Light** within it, **Encumbered** up to 130% of it and **Crushed** beyond; adventures will make that count. The saddlepack and its contents ride on the mount and count against the mount's own carry capacity instead.

### Equipping

Gear goes onto the body from a bag, home, camp or (off an adventure) the vault. Taking something off asks where it goes: a bag with room, or home or camp. Units of a stack (arrows, torches) become one worn item and go back to a stack when taken off.

## Item Condition

Weapons, armor, tools, stations, bags and tents wear: **new → used → damaged → broken**. The first three work alike. **A broken thing is broken for good:** it lies in shards, can't be equipped, packed or used to craft, and helps with nothing. It never wears away; salvage is all it is good for. Wear is a small chance to drop one step each time: a borrowed crafting tool or station 2% per item crafted, a foraging weapon 10% and a foraging tool 5% per trip, the tent and bedroll 5% per night out. Small supplies that stack (torches, ink, a waterskin) don't wear: they are there or used up. Mounts and companions are alive, so theirs is health: Good, Tired, Exhausted, Dying. They serve to the last, and after it they are gone. What they wear breaks like any gear: a companion's broken charm helps no more. A green, yellow or red corner on an item's tile shows its condition, and a dying creature glows red.

**Salvage.** The chopping block at home or camp breaks gear and materials back into raw materials: more with a profession that works them and the right station standing there, less for worn items. Your share is 25%, plus 1% for each level of a profession that works the material, 5% for each tier of its station and 1% for each tier of a worn hunter's charm. A new item gives you that whole share, a used one 85% of it, a damaged one 60%, a broken one 30%. Whatever you salvage, new or broken, always gives back at least one of its most common raw material, however small it is; a stack counts as one.

A station adds 5% for each of its tiers to the materials it works. The best one counts, and it has to stand at home or at the camp where you salvage: one in your bags doesn't help.

| Material | Stations that help |
|---|---|
| Ore | furnace, anvil |
| Clockwork | anvil |
| Wood, bone | workbench |
| Stone | grinding stone |
| Sand | kiln, grinding stone |
| Clay | kiln |
| Crystal | lapidary bench |
| Fiber | spinning wheel, loom |
| Feather | spinning wheel, scriptorium |
| Hide, skin | tanning rack |
| Reed | loom, scriptorium |
| Pigment | mortar and pestle, scriptorium |
| Herbs | mortar and pestle, alchemy stand |
| Venom | alchemy stand |
| Monster parts | alchemy stand, enchanter's table |
| Essence | enchanter's table |
| Harvest | oven, mortar and pestle |
| Meat, fish | oven, smokehouse |

## Companions & Mounts

Companions and mounts are living creatures that travel with a character. Each one is equipped into its own slot on the character's Body page: a **Companion** (a familiar, pet or spirit at the character's side) goes into the Companion slot, and a **Mount** (a creature the character rides) goes into the Mount slot. A character can have one of each at a time. Taken off, a creature goes home or to camp with its gear, never into a bag; mount gear and a companion's charm or rune can only be put on while the creature is worn.

Like other gear, every creature belongs to a family with six tiers: T1-T3 are ordinary creatures, while T4-T6 are magical or mythic.

### Companions

| Family | T1 | T2 | T3 | T4 | T5 | T6 |
|---|---|---|---|---|---|---|
| Winged | Bat | Raven | Owl | Hawk | Harpy | Phoenix |
| Critter | Rat | Ferret | Fox | Shadowcat | Moonhare | Kitsune |
| Arcane | Glowmoth | Crystal Lizard | Living Grimoire | Blink Hound | Mandrake | Astral Familiar |
| Fey | Wisp | Fairy | Sprite | Homunculus | Djinn | Seraph |
| Aquatic | Crab | Otter | Octopus | Selkie | Siren | Water Elemental |
| Dark | Witch Toad | Imp | Hellhound | Wraith | Shadow Demon | Abyssal Horror |

### Mounts

| Family | T1 | T2 | T3 | T4 | T5 | T6 |
|---|---|---|---|---|---|---|
| Steed | Riding Dog | Horse | Warhorse | Centaur | Unicorn | Pegasus |
| Beast | Boar | Dire Wolf | Mammoth | Griffin | Roc | Dragon |
| Exotic | Terror Bird | Giant Scorpion | Giant Spider | Manticore | Chimera | Hydra |
| Aquatic | Giant Turtle | Hippocampus | Giant Shark | Kraken | Sea Serpent | Leviathan |

### Mount Gear

Equip your mount with specialized gear to enhance its capabilities. Each piece is crafted to match your mount's tier.

| Gear | T1 |
|---|---|
| Saddle | Rope Saddle |
| Bridle | Rope Halter |
| Saddlepack | Worn Saddlebag |
| Leather Barding | Leather Barding |
| Iron Barding | Copper Barding |

## Trade Market

No trade covers everything it needs. Foraging finds plenty of some raw materials and too little of others, so you trade goods with other players. There is no money: every trade swaps goods for goods.

**Posting an offer.** At home, select the goods you want to trade (press and hold an item to start selecting), then press the market button in the selection bar. Choose what you want back: one item or material, a tier and a count. For gear that wears (weapons, armor, tools, stations, tents...) you can also ask for a minimum condition. Your goods leave your home and are held by the market until the trade happens.

**Accepting an offer.** In the market's list, press **Accept** on an offer to pay its ask from your character's home. You can pay with the asked tier or any higher one. Lower tiers are used first, so your best goods stay home. The goods arrive in your home right away.

**Where goods go.** Everything you get from the market arrives in your character's home, even while that character is on an adventure. If the character no longer exists, the goods go to whoever now lives in the same soul slot. If the slot is empty, they go to your vault.

**Rules**
- The market is only open at home, never at a camp during an adventure.
- An offer stays open for 7 days. If nobody accepts it, your goods come back home. You can cancel an open offer at any time.
- You can have up to 10 offers at a time, open or closed: a sold, cancelled or expired offer keeps its place until you delete it.
- Posting and accepting offers needs a wallet login; a free login can look but not trade.
- You can't accept your own offers. Blueprints can't be traded, but their chips can.

## Tales Fade

**What is magic will stay with you for eternity. The rest fades.**

Iron rusts, rope rots, and the world forgets the ones who stop walking it. Only the eternal ledger remembers. What is written to the blockchain stays forever: your NFTs, and later your heroes' greatest deeds. Everything else is a tool for the road, there to carry your heroes through their tales and to grow their body and soul, and then to be worn out, traded away or left behind.

So spend it. Swing the common sword, burn the torches, eat the rations, craft and break and craft again: every mundane thing is there to push your heroes further, not to be hoarded. What you want to keep, raise into real magic: an item upgraded and minted as an NFT is yours forever (first for the great runes, tier 4 to 6).

- Everything about a story is deleted 364 days after you last played it or it last changed for you: its runs left, paid ones too, what the tale remembers of your heroes, the things left behind in it and its page in their chronicle. Starting a run counts as playing. Play your runs within a year.
- Mundane items and materials, which live only in the game and not on the blockchain, are lost when you stay away for a year. When you come back, your heroes rise again from what the ledger holds, and your magic NFTs are still yours.

This comes with adventures and the blockchain, once they open to every player.

## Crafting Diagram

The crafting recipes drawn as one map: which raw materials and tools make which item. Download it to enlarge. To search the recipes by item or ingredient, use the recipe viewer in the game, on the Trappings page of character creation and on a character's crafting page. The viewer always shows the current recipes; the diagram may lag behind.

![Crafting diagram](/docs/crafting/crafting-image.jpg)
