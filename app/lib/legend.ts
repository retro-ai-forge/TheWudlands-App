// Your Legend: the character's reputation values (backend/legend.py), stored
// on the character as legend: {name: 0-100}. Stories read and change them
// per character ($lead.mercy). Every pair (fame/infamy too) is one scale, so only
// one side of it is ever above 0.

/** [first, second] per pair, the same order as backend LEGEND_PAIRS. */
export const LEGEND_PAIRS: [string, string][] = [
  ["fame", "infamy"],
  ["renown", "obscurity"],
  ["faith", "heresy"],
  ["honor", "shame"],
  ["loyalty", "treachery"],
  ["mercy", "cruelty"],
  ["courage", "cowardice"],
  ["favour", "disgrace"],
  ["purity", "corruption"],
  ["wildkin", "despoiler"],
];

/** Level names by their lowest value, highest first, with what each means in
 *  the world (the tutorial's table, Origins' "How far your name carries"). */
export const LEGEND_LEVELS: { min: number; max: number; name: string; meaning: string }[] = [
  { min: 90, max: 100, name: "legendary", meaning: "Songs, statues, and bounties." },
  { min: 70, max: 89, name: "storied", meaning: "Told in tales far from where it happened." },
  { min: 50, max: 69, name: "heralded", meaning: "It opens or closes doors on its own." },
  { min: 30, max: 49, name: "known", meaning: "People recognise it and react." },
  { min: 10, max: 29, name: "whispered", meaning: "Rumours. A few people wonder." },
  { min: 0, max: 9, name: "none", meaning: "Nobody has heard of it." },
];

/** Every Legend name in pair order (bright, then dark): what it is and what it
 *  brings in a story. Origins' "The ten pairs" shows both; Creator Tools' table
 *  for writers only what it brings, and links to Origins for the rest. */
export const LEGEND_STATS: { stat: string; description: string; storyUse: string }[] = [
  { stat: "Fame",       description: "Known among the common folk as a hero: celebrated, and expected to come whenever they call", storyUse: "Strangers offer aid, villagers share food and secrets; every village in trouble sends for you, and a refusal travels faster than a song" },
  { stat: "Infamy",     description: "A name that clears the road before you: the common folk call it infamy", storyUse: "Crowds part and debts are paid on time, the desperate bring you deeds no hero would touch; honest folk bar their doors and hide their children" },
  { stat: "Renown",     description: "Your tales travel far, and your name carries weight in lands you have never seen", storyUse: "Guards recognise you, nobles know your name before you speak it; you never pass unnoticed, and every promise you made waits for you somewhere" },
  { stat: "Obscurity",  description: "Walking unseen by choice, a shadow nobody remembers: the world calls it obscurity", storyUse: "Slip past guards unnoticed, enemies cannot find you, secrets reach ears nobody watches; no one vouches for you when you need it" },
  { stat: "Faith",      description: "Devoted to a god or cosmic force, earning divine favour and owing it obedience", storyUse: "Temples offer shelter, clergy grant healing, holy orders call on you; your god's commands come before your own wishes" },
  { stat: "Heresy",     description: "Open to the powers the temples fear and forbid: the faithful call it heresy", storyUse: "Dark shrines grant power, forbidden rites and old gods answer you; inquisitors follow your trail, temple doors stay shut" },
  { stat: "Honor",      description: "Oaths kept, truth told, fair fights fought, even when a lie or a trick would save you", storyUse: "Your word is accepted as bond, duels are avoided through reputation; every oath binds you, enemies count on your fairness, and one broken word costs you all of it" },
  { stat: "Shame",      description: "Finding the weak point in every oath, fighting with every trick, bending each challenge your way: the honourable call it shame", storyUse: "Loopholes and dirty tricks win what fair play can't, tricksters treat you as one of their own; the honourable won't take your word" },
  { stat: "Loyalty",    description: "Bonds with allies and companions that hold, in good times and in bad", storyUse: "Allies risk their lives for you, secret aid flows freely; their feuds become yours, their debts too, and when they call, you go" },
  { stat: "Treachery",  description: "Loyal to yourself first, changing sides when the moment pays: the ones you left call it treachery", storyUse: "Spymasters and usurpers seek you out, enemies pay for your help; old companions wait for their chance" },
  { stat: "Mercy",      description: "Sparing the defeated, protecting the weak, even when it costs you the victory", storyUse: "Former foes repay you, the oppressed take your side; the weak look to you everywhere, and a spared enemy may come back for you" },
  { stat: "Cruelty",    description: "Doing what others shrink from, to the defeated and to whoever stands in your way: the soft-hearted call it cruelty", storyUse: "You get the truth out faster than anyone, enemies surrender in terror; no one pleads for you" },
  { stat: "Courage",    description: "Standing your ground when others flee, and expected to stand first every time", storyUse: "Soldiers follow you, champions accept your challenge; every hopeless fight is laid at your feet, and you may never be the one who steps back" },
  { stat: "Cowardice",  description: "Knowing which fights to pick, and living to fight another day: the bards call it cowardice", storyUse: "You slip into the great quests by the back door and see the way out before the trap closes; taverns laugh behind your back" },
  { stat: "Favour",     description: "Standing at court with kings, queens and vampire lords, bound by their etiquette and their whims", storyUse: "Audiences granted, titles and courtly love within reach; the crown's errands come first, and one royal mood can end it all" },
  { stat: "Disgrace",   description: "Banished from court in public, let in by night: the court calls it disgrace", storyUse: "The crown hands you the work it can't be seen doing, rebels and smugglers trust you; by day the court's gates stay closed and its agents watch you" },
  { stat: "Purity",     description: "Untouched by blood magic, curses and undeath, and sworn to keep it so", storyUse: "Holy relics answer you, the undead shy away; the darker powers stay closed to you, and a single taint undoes it all" },
  { stat: "Corruption", description: "Embracing what others dare not touch, from blood magic to cursed relics: the pure call it corruption", storyUse: "Vampires call you kin, dark rites open, cursed relics wake at your touch; holy ground burns" },
  { stat: "Wildkin",    description: "Trusted by the wild, the fae and those who live off the land, and bound by their old laws", storyUse: "Hidden paths open, druids and herbfolk share their lore; you take only what the wild allows and keep its secrets, and the fae never forget a broken bargain" },
  { stat: "Despoiler",  description: "Taking what is rightfully yours, from timber and game to the treasures of sacred groves: the druids call you a despoiler", storyUse: "Forests and fields yield their riches to you, beasts flee before you; the wild doesn't understand you, and the fae lead you astray" },
];

export function legendLevel(value: number): string {
  return (LEGEND_LEVELS.find((l) => value >= l.min) ?? LEGEND_LEVELS[LEGEND_LEVELS.length - 1]).name;
}

/** The side of a pair to show: the higher one (the first on a tie). */
export function legendSide(legend: Record<string, number> | undefined, [a, b]: [string, string]): { name: string; value: number } {
  const va = legend?.[a] ?? 0;
  const vb = legend?.[b] ?? 0;
  return vb > va ? { name: b, value: vb } : { name: a, value: va };
}

/** A word for how the world sees the hero, with the least it takes. */
export interface LegendWord {
  word: string;
  /** All points together, both sides. So dark deeds help toward a bright word and bright
   *  ones toward a dark word - wanted, corruption at work: a saint with a few sins
   *  outshines the spotless. Not a bug. */
  total: number;
  /** The stronger side's share of all points, 0.5-1 (0.9 = 90% gold, 10% red). */
  share: number;
}

/** How the world sees the hero - the word of the stats page's folded Legend (decided
 *  2026-12-09) - per side from the first word to the hardest; the highest whose two
 *  minimums are met counts. (No minimum for the lead, gold minus red: it is always total
 *  x (2 x share - 1), so it never decides anything the two don't.) Fewer than UNKNOWN_BELOW
 *  points in all: Unknown; points but no word reached: Grey - known, not decided. No word
 *  means "bad": the dark side is power too (was Trusted · Grey · Shadowed · Feared,
 *  2026-12-04/06). Paced for heroes played over years: at about 10 points an adventure and
 *  26 adventures a year, with high values growing slowly (backend/legend.py), the words
 *  come after about 3, 12, 50 and 135 adventures - 1.5 months, 5 months, 2 years, 5 years -
 *  for a hero who never slips; one who often goes the other way takes far longer. */
export const LEGEND_WORDS: { bright: LegendWord[]; dark: LegendWord[] } = {
  bright: [
    { word: "Respected", total: 30, share: 0.6 },
    { word: "Trusted", total: 120, share: 0.7 },
    { word: "Honored", total: 450, share: 0.8 },
    { word: "Celestial", total: 800, share: 0.9 },
  ],
  dark: [
    { word: "Rumored", total: 30, share: 0.6 },
    { word: "Shadowed", total: 120, share: 0.7 },
    { word: "Feared", total: 450, share: 0.8 },
    { word: "Abyssal", total: 800, share: 0.9 },
  ],
};

/** Fewer points in all is Unknown. The first word's total: higher, a hero with only a few
 *  bright points would read Grey (undecided), which they aren't. */
export const UNKNOWN_BELOW = LEGEND_WORDS.bright[0].total;

/** The hardest word's total: the folded scale's ends. */
const SCALE_END = LEGEND_WORDS.bright[LEGEND_WORDS.bright.length - 1].total;

/** Where the hero stands: `lean` -1 (all dark) to 1 (all bright), `total` all points of
 *  both sides, `place` where the folded scale's marker sits (-1 the dark end, 1 the bright
 *  end: the lean times how far the points are toward the hardest word's total - decided
 *  2026-12-09, so only a Celestial or Abyssal hero reaches an end, a fresh Respected one
 *  sits just off the middle), and the word with its side (null for Unknown and Grey). Every pair counts,
 *  Renown/Obscurity too (decided 2026-12-09, was left out as reach since 2026-12-06):
 *  Renown bright, Obscurity dark, as in Create's tower and pit. Accepted with it: Infamy
 *  echoes into Renown, so the infamous gain a little gold; Renown fades (Obscurity
 *  doesn't), so a resting famous hero slowly loses gold; a hero hiding by choice leans
 *  dark. */
export function legendStanding(legend: Record<string, number> | undefined) {
  let bright = 0;
  let dark = 0;
  for (const [a, b] of LEGEND_PAIRS) {
    bright += legend?.[a] ?? 0;
    dark += legend?.[b] ?? 0;
  }
  const total = bright + dark;
  const known = total >= UNKNOWN_BELOW;
  const lean = total ? (bright - dark) / total : 0;
  const side: "bright" | "dark" = lean >= 0 ? "bright" : "dark";
  const share = total ? Math.max(bright, dark) / total : 0;
  const reached = LEGEND_WORDS[side].filter((w) => total >= w.total && share >= w.share).pop();
  const word = !known ? "Unknown" : reached?.word ?? "Grey";
  const place = lean * Math.min(1, total / SCALE_END);
  return { lean, total, place, word, side: known && reached ? side : null };
}
