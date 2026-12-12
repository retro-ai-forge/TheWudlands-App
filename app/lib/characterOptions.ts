// Canonical character creation option lists — shared between the /characters
// lore page and the in-game Soul Creation wizard so both stay in sync.

export const GENDERS = [
  {
    id: "m",
    symbol: "◇",
    name: "Male",
    description: "The world was long written for you. Maidens steal glances from behind castle walls. A princess may slip away from her escort just to speak with you. A noblewoman lowers her guard in ways she would never admit at court. The Guildmistress of a powerful order may find reasons to summon you privately. The innkeeper's daughter remembers your name long after you have gone. Desire finds you before you look for it. The rest writes itself.",
  },
  {
    id: "d",
    symbol: "◈",
    name: "Diverse",
    description: "Neither bound nor defined. You walk between the old lines and the world must decide how to read you — sometimes it cannot. Most adventures open their gates to you, though some stories are written for a specific kind of soul: a tale of seduction built for a man, a rivalry that only burns between women, an intimacy that demands one or the other. Those doors will be closed to you. D is the widest path through the Wudlands — but not every path was cut for it.",
  },
  {
    id: "f",
    symbol: "◆",
    name: "Female",
    description: "Beauty and will are their own kind of power. A prince loses composure the moment you enter the hall. A dark baron with iron arms may discover, to his own surprise, that he wants to protect something. Pirates invite you aboard as an equal — sometimes as more. Marriage opens rivers, land deeds, harbor rights and trading ships. Some doors old tradition bars to others open quietly for you — and some men tear them off their hinges just to follow.",
  },
];

export const RACES = [
  { id: "human", name: "Human", category: "Common", description: "Adaptable and ambitious. Masters of trade and politics. No innate gift, but boundless potential." },
  { id: "elf", name: "Elf", category: "Common", description: "Long-lived and graceful. Affinity for magic and the wild. Time is your advantage." },
  { id: "dwarf", name: "Dwarf", category: "Common", description: "Sturdy and skilled in stone and metal. Natural resistance to harm and magic. Built to last." },
  { id: "halfling", name: "Halfling", category: "Common", description: "Quick-witted and nimble. Lucky by nature. Small body, sharp mind." },
  { id: "gnome", name: "Gnome", category: "Common", description: "Inventive and curious. Affinity for magic and artifice. Your mind works differently." },
  { id: "minotaur", name: "Minotaur", category: "Common", description: "Bull-headed and strong-willed. Labyrinth-dweller seeking a place in the world. Loyalty runs deep." },
  { id: "tiefling", name: "Tiefling", category: "Mystical", description: "Marked by infernal blood. Charismatic but often distrusted. Magic flows through you." },
  { id: "dragonborn", name: "Dragonborn", category: "Mystical", description: "Descended from dragons. Breath as a weapon, scales as armor. Ancient legacy in your blood." },
  { id: "lizardfolk", name: "Lizardfolk", category: "Mystical", description: "Cold-blooded and alien. Survivor's instinct runs deep. Excellent hunters and scouts. Tribal honor matters most." },
  { id: "beastfolk", name: "Beastfolk", category: "Mystical", description: "Touched by animal blood. Part human, part beast. Instinct wars with reason. Fierce and unpredictable." },
  { id: "halfelf", name: "HalfElf", category: "Mixed", description: "Between two worlds. Flexible and diplomatic. Neither fully one thing nor another—both and neither." },
  { id: "halforc", name: "HalfOrc", category: "Mixed", description: "Strength and grace collide. Caught between two heritages. You are more than the prejudice that follows you." },
  { id: "elder", name: "Elder", category: "Mixed", description: "Born in the First Age from a union of an ancient race and something unknowable. You remember fragments of a world before this one. Immortal blood runs thin, but it runs deep." },
  { id: "ogre", name: "Ogre", category: "Giants", description: "Brutish and powerful. Often enslaved or cast out. Strength is all you have—make it count." },
  { id: "goliath", name: "Goliath", category: "Giants", description: "Enormous and athletic. Built for the mountains and the sky. Strength defines your place in the world." },
  { id: "giant", name: "Giant", category: "Giants", description: "Towering and ancient. The world was made for smaller folk. Your size is both gift and curse." },
];

export const racesByCategory = RACES.reduce((acc, race) => {
  if (!acc[race.category]) {
    acc[race.category] = [];
  }
  acc[race.category].push(race);
  return acc;
}, {} as Record<string, typeof RACES>);

export const RACE_GROUP_RIDER_WEIGHT: Record<string, number> = {
  Common: 4,
  Mystical: 4,
  Mixed: 4,
  Giants: 32,
};

export const PROFESSIONS = [
  { id: "farmer", name: "Farmer", category: "Rural", description: "Land and soil. Crops, livestock, seasons. You know survival." },
  { id: "herder", name: "Herder", category: "Rural", description: "Goats, sheep, cattle. Wind and weather. Patience and care." },
  { id: "hunter", name: "Hunter", category: "Rural", description: "Bow and tracking. Wild things and wilderness. You survive through skill." },
  { id: "fisher", name: "Fisher", category: "Rural", description: "Net and line. Coast and tidal knowledge. You harvest the sea's bounty." },
  { id: "miner", name: "Miner", category: "Rural", description: "Stone and darkness. Pickaxe and deep earth. You have dug deep." },
  { id: "blacksmith", name: "Blacksmith", category: "CraftWeapon", description: "Hammer, anvil, fire. Iron and steel know your hands. Creation through force." },
  { id: "armorer", name: "Armorer", category: "CraftArmor", description: "Armor and blades. Protection and precision. Your work saves lives." },
  { id: "tinsmith", name: "Tinsmith", category: "CraftTool", description: "Cups, pots, pans. Useful beauty. Common things, well-made." },
  { id: "mason", name: "Mason", category: "CraftStone", description: "Stone and mortar. Walls and cathedrals. You built things that last." },
  { id: "stonemason", name: "Stonemason", category: "CraftStone", description: "Chisel and hammer. Shaping rock. Strength in precision." },
  { id: "potter", name: "Potter", category: "CraftStone", description: "Clay and wheel. Vessels and art. Hands and water and earth." },
  { id: "leatherworker", name: "Leatherworker", category: "CraftGarment", description: "Hides and dyes. Armor and saddles. Your craft is both practical and beautiful." },
  { id: "tanner", name: "Tanner", category: "CraftGarment", description: "Raw hides into leather. Smells nobody forgets. Essential work, little glory." },
  { id: "weaver", name: "Weaver", category: "CraftGarment", description: "Loom and thread. Cloth and tapestry. Patterns from chaos." },
  { id: "dyer", name: "Dyer", category: "CraftGarment", description: "Colors from plants and minerals. Bringing life to cloth. Chemistry is your art." },
  { id: "glassblower", name: "Glassblower", category: "CraftGlass", description: "Fire and sand. Fragile beauty. Your breath shapes light." },
  { id: "jeweler", name: "Jeweler", category: "CraftGlass", description: "Gems and precious metals. Tiny, intricate, priceless. Luxury is your medium." },
  { id: "carpenter", name: "Carpenter", category: "CraftFurniture", description: "Lumberjack builds roofs, ships and houses. You built the bones of the world." },
  { id: "cooper", name: "Cooper", category: "CraftWood", description: "Cabinet maker, barrels and casks. Wooden vessels, mechanics and tools, great demand." },
  { id: "scribe", name: "Scribe", category: "Aristocratic", description: "Words and ink. Record-keeping and documents. Knowledge flows through your hands." },
  { id: "clerk", name: "Clerk", category: "Aristocratic", description: "Ledgers and liturgy. Keeper of records for temple and court. Order is your domain." },
  { id: "scholar", name: "Scholar", category: "Aristocratic", description: "Books and learning. Your mind is your wealth. Questions guide your life." },
  { id: "merchant", name: "Merchant", category: "Trade", description: "Buy and sell. Travel and negotiation. Money and goods pass through your hands." },
  { id: "trader", name: "Trader", category: "Trade", description: "Exchange and profit. Fair deals and sharp eyes. You know value." },
  { id: "baker", name: "Baker", category: "Food", description: "Flour and fire. Bread and sustenance. You fed people." },
  { id: "butcher", name: "Butcher", category: "Food", description: "Meat and butchery. Practical work. You know anatomy." },
  { id: "brewmaster", name: "Brewmaster", category: "Food", description: "Grain and fermentation. Ale and mead. Chemistry and tradition." },
  { id: "cook", name: "Cook", category: "Food", description: "Hearth and pot. Day-in day-out feeding of workers, soldiers, families. You know hunger." },
  { id: "soldier", name: "Soldier", category: "Military", description: "Discipline and steel. Orders and duty. War taught you its lessons." },
  { id: "guard", name: "Guard", category: "Military", description: "Watch and protect. Constant vigilance. You stand between order and chaos." },
  { id: "painter", name: "Painter", category: "Artists", description: "Canvas and pigment. You see the world in colors and shadows. Beauty is your language." },
  { id: "acrobat", name: "Acrobat", category: "Artists", description: "Balance and daring. Your body is a tool of impossible grace. The crowd gasps when you leap." },
  { id: "clown", name: "Clown", category: "Artists", description: "Laughter and wit. You read the room and play the fool. Humor is your weapon and shield." },
  { id: "firespitter", name: "Fire Spitter", category: "Artists", description: "Flame and breath. You dance with danger and dazzle crowds with impossible fire. Danger thrills you." },
  { id: "storyteller", name: "Storyteller", category: "Artists", description: "Words and wonder. You weave tales that move hearts and shape how the world remembers itself. Stories are your power." },
  { id: "actor", name: "Actor", category: "Artists", description: "Mask and voice. You become anyone the stage demands. Every emotion is yours to command." },
  { id: "alchemist", name: "Alchemist", category: "Alchemy", description: "Vials and reagents. Potions and poisons. You bend nature's chemistry to your will." },
  { id: "poisoner", name: "Poisoner", category: "Alchemy", description: "Venom and vials. Toxins refined to purpose. Death is precise when you have prepared it." },
  { id: "enchanter", name: "Enchanter", category: "Alchemy", description: "Runes and residue. Magic bound into matter. You give ordinary things extraordinary purpose." },
];

export const professionsByCategory = PROFESSIONS.reduce((acc, profession) => {
  if (!acc[profession.category]) {
    acc[profession.category] = [];
  }
  acc[profession.category].push(profession);
  return acc;
}, {} as Record<string, typeof PROFESSIONS>);

/** A profession group as people read it: "CraftWeapon" -> "Weapon crafts".
 *  The ids stay as they are - the backend checks them
 *  (professions_catalog.py). */
export function professionCategoryLabel(category: string): string {
  const craft = /^Craft([A-Z][a-z]+)$/.exec(category);
  return craft ? `${craft[1]} crafts` : category;
}

// Mirror of backend/data/profession-raw-families.json - the 3 raw
// resource families each profession works with: what its soul slot forages,
// its crafting XP and its Trappings starter-material pool. The backend has
// no reason to expose this over an endpoint just for a display caption, so
// it's kept in sync here by hand (tests/test_profession_raw_families.py
// checks it), same "small reference table duplicated rather than fetched"
// convention backend/professions_catalog.py already uses for PROFESSIONS.
export const PROFESSION_RAW_FAMILIES: Record<string, string[]> = {
  farmer: ["harvest", "fiber", "herbs"],
  herder: ["hide", "meat", "fiber"],
  hunter: ["meat", "hide", "feather"],
  fisher: ["fish", "reed", "fiber"],
  miner: ["ore", "stone", "crystal"],
  baker: ["harvest", "herbs", "wood"],
  butcher: ["meat", "bone", "herbs"],
  brewmaster: ["harvest", "herbs", "fish"],
  cook: ["meat", "fish", "harvest"],
  blacksmith: ["ore", "wood", "sand"],
  armorer: ["ore", "wood", "sand"],
  tinsmith: ["ore", "clockwork", "wood"],
  mason: ["stone", "clay", "sand"],
  stonemason: ["stone", "crystal", "clay"],
  potter: ["clay", "sand", "stone"],
  leatherworker: ["hide", "skin", "bone"],
  tanner: ["hide", "skin", "monster_part"],
  weaver: ["fiber", "feather", "reed"],
  dyer: ["pigment", "herbs", "fiber"],
  glassblower: ["sand", "crystal", "ore"],
  jeweler: ["crystal", "ore", "sand"],
  carpenter: ["wood", "fiber", "bone"],
  cooper: ["wood", "bone", "pigment"],
  alchemist: ["herbs", "essence", "crystal"],
  poisoner: ["venom", "herbs", "monster_part"],
  enchanter: ["essence", "crystal", "wood"],
  scribe: ["reed", "skin", "feather"],
  clerk: ["reed", "skin", "feather"],
  scholar: ["crystal", "reed", "feather"],
  merchant: ["wood", "harvest", "monster_part"],
  trader: ["harvest", "stone", "monster_part"],
  soldier: ["ore", "fiber", "monster_part"],
  guard: ["ore", "hide", "monster_part"],
  painter: ["pigment", "stone", "feather"],
  acrobat: ["feather", "fiber", "bone"],
  clown: ["feather", "fiber", "bone"],
  firespitter: ["feather", "fiber", "bone"],
  storyteller: ["feather", "fiber", "bone"],
  actor: ["feather", "fiber", "bone"],
};

// Total XP needed to reach each profession level, 1-30 (index 0 = level 1). The levels
// are hard-coded on the server (backend/crafting.py _PROFESSION_LEVEL_TOTAL_XP); this
// copy is for the professions dialog, checked by tests/test_profession_levels.py.
export const PROFESSION_LEVEL_XP: readonly number[] = [
  0, 100, 220, 360, 540, 740, 1000, 1300, 1600, 2100,
  2600, 3200, 4000, 4800, 5900, 7200, 8700, 11000, 13000, 15000,
  19000, 23000, 27000, 33000, 39000, 47000, 57000, 68000, 82000, 100000,
];

/** A profession's raw families as display text, e.g. "Hide, Skin, Monster Part" ("" if unknown). */
export function professionRawFamiliesLabel(id: string): string {
  const families = PROFESSION_RAW_FAMILIES[id];
  if (!families) return "";
  return families
    .map((family) => family.split("_").map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(" "))
    .join(", ");
}

// Body and Soul share one reserve of points at creation - strengthening one
// yields the other. Descriptions match what each attribute governs in play.
export const BODY_ATTRIBUTES = [
  { id: "migh", name: "Might", description: "Raw strength — lifting, melee damage, forcing doors, grapples." },
  { id: "agil", name: "Agility", description: "Reflexes — dodging, stealth movement, initiative, finesse attacks." },
  { id: "endu", name: "Endurance", description: "HP scaling, poison and disease resistance, fatigue, long treks." },
  { id: "prec", name: "Precision", description: "Aim and control — ranged accuracy, lockpicking, delicate tasks." },
];

export const SOUL_ATTRIBUTES = [
  { id: "will", name: "Will", description: "Mental toughness — resisting fear and charm, concentration, oath and discipline." },
  { id: "insi", name: "Insight", description: "Perception and intuition — spotting traps, reading intent, awareness." },
  { id: "lore", name: "Lore", description: "Learned knowledge — arcana, history, alchemy, rituals, languages." },
  { id: "pres", name: "Presence", description: "Charisma and aura — persuasion, intimidation, leadership, divine favor." },
];

// The Soul Creation wizard's Birthsign step (its flip-card grid) and the
// character preview's own birthsign popup both need the full flavor/effect
// copy, not just a display name - single source of truth for both.
export type BirthsignId =
  | "fatecoil_mark"
  | "grit_stitch_brand"
  | "hearthfinder_sigil"
  | "far_sight_rune"
  | "courtseers_eye"
  | "legend_crest"
  | "glassvein_birthmark"
  | "fortunes_thistle";

// The name is baked into each sign's own artwork, so only the flavor line
// and its in-game effect need to be typed out here.
export const BIRTHSIGNS: {
  id: BirthsignId;
  name: string;
  image: string;
  flavor: string;
  effect: string;
}[] = [
  {
    id: "fatecoil_mark",
    name: "Fatecoil Mark",
    image: "/images/soul-creation/birth_fatecoil_mark.png",
    flavor: "You feel fate loosen for a heartbeat—enough to tug a choice back from ruin.",
    effect:
      "Before you attempt a risky check (skill, stealth, trap, save, challenge), you may invoke the mark to gain a Re-roll option. Each invocation uses 1 charge.",
  },
  {
    id: "grit_stitch_brand",
    name: "Grit Stitch Brand",
    image: "/images/soul-creation/birth_grid_stitch_brand.png",
    flavor: "Pain becomes a seam you can pull tight—if you pay for the thread.",
    effect:
      "After a failed check, the Brand offers fail-forward recovery: Recover, Retreat, Brace, or Pay a cost to survive. Each recovery uses 1 charge.",
  },
  {
    id: "hearthfinder_sigil",
    name: "Hearthfinder Sigil",
    image: "/images/soul-creation/birth_hearthfinders_sigh.png",
    flavor: "Your instincts hunt shelter like a hound hunts blood.",
    effect:
      "In many standard scenes you can attempt a Safe Rest to recover. It usually works without special story support, but some places still refuse rest. Each rest costs 1 charge.",
  },
  {
    id: "far_sight_rune",
    name: "Far Sight Rune",
    image: "/images/soul-creation/birth_far_sight_rune.png",
    flavor: "Your eyes catch the angle of tomorrow — just enough to choose your step.",
    effect:
      "The Rune can reveal a hint about what's ahead (treasure, exit, fight). Each reveal costs 1 charge.",
  },
  {
    id: "courtseers_eye",
    name: "Courtseer's Eye",
    image: "/images/soul-creation/birth_courtseer_eye.png",
    flavor: "When power walks into the room, your mind leaves a nail in the doorframe.",
    effect:
      "When a VIP / important person appears, you may enter a vision and wake up from it. Each scene cost 1 charge.",
  },
  {
    id: "legend_crest",
    name: "Legend Crest",
    image: "/images/soul-creation/birth_legend_crest.png",
    flavor: "Your deeds echo louder than they should, and the world answers as if it must.",
    effect:
      "When a legend-impact choice appears, you may press the Amplifier to make that impact stronger. Each impact costs 1 charge.",
  },
  {
    id: "glassvein_birthmark",
    name: "Glassvein Birthmark",
    image: "/images/soul-creation/birth_glassvein_birthmark.png",
    flavor: "A thin sheen over the soul like moonlight on glass — lets you glimpse what's hidden.",
    effect: "You may peer into a VIP's soul to learn one random attribute and their level. Each peek costs 1 charge.",
  },
  {
    id: "fortunes_thistle",
    name: "Fortune's Thistle",
    image: "/images/soul-creation/birth_fortunes_thistle.png",
    flavor: "Strange hair grows where luck takes root; it prickles when the world is about to bend.",
    effect:
      "You gain a small bonus to all non-combat, non-magic checks — a quiet edge that turns near-misses into narrow wins. Rises with charge level.",
  },
];
