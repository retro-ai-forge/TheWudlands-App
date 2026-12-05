// Your Legend: the character's reputation values (backend/legend.py), stored
// on the character as legend: {name: 0-100}. Stories read and change them
// per character ($lead.mercy). Except for fame/infamy a pair is one scale, so only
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
  { min: 50, max: 69, name: "renowned", meaning: "It opens or closes doors on its own." },
  { min: 30, max: 49, name: "known", meaning: "People recognise it and react." },
  { min: 10, max: 29, name: "whispered", meaning: "Rumours. A few people wonder." },
  { min: 0, max: 9, name: "none", meaning: "Nobody has heard of it." },
];

/** Every Legend name in pair order (bright, then dark): what it is and what it
 *  brings in a story. Creator Tools' table for writers, Origins' "The ten pairs"
 *  for players. */
export const LEGEND_STATS: { stat: string; description: string; storyUse: string }[] = [
  { stat: "Fame",       description: "Known among the common folk as a hero: trusted, admired, celebrated", storyUse: "Strangers offer aid, villagers share food and secrets" },
  { stat: "Infamy",     description: "Known among the common folk as a threat: feared, cursed, whispered about", storyUse: "Doors close, prices rise, but the desperate seek you for dark deeds" },
  { stat: "Renown",     description: "Your tales travel far, even distant lands have heard of you", storyUse: "Guards recognise you, nobles know your name before you speak it" },
  { stat: "Obscurity",  description: "Unknown, forgotten, walking unseen through the world", storyUse: "Slip past guards unnoticed, enemies cannot find you" },
  { stat: "Faith",      description: "Devoted to a god or cosmic force, earning divine favour", storyUse: "Temples offer shelter, clergy grant healing, holy orders call on you" },
  { stat: "Heresy",     description: "Denounced by the faithful, touched by forbidden powers", storyUse: "Inquisitors hunt you, temples bar entry, dark shrines grant power" },
  { stat: "Honor",      description: "Oaths kept, truth told, fair fights fought", storyUse: "Your word is accepted as bond, duels are avoided through reputation" },
  { stat: "Shame",      description: "Broken oaths, lies and dishonest victories", storyUse: "Challenged constantly, no one takes your word" },
  { stat: "Loyalty",    description: "Bonds with allies and companions that hold", storyUse: "Allies risk their lives for you, secret aid flows freely" },
  { stat: "Treachery",  description: "Betrayed allies and abandoned companions", storyUse: "Ambushed by those who once knew you, help comes at a price" },
  { stat: "Mercy",      description: "Sparing the defeated, protecting the weak", storyUse: "Former foes repay you, the oppressed take your side" },
  { stat: "Cruelty",    description: "Tormenting the defeated, preying on the weak", storyUse: "Enemies surrender in terror, but no one pleads for you" },
  { stat: "Courage",    description: "Standing your ground when others flee", storyUse: "Soldiers follow you, champions accept your challenge" },
  { stat: "Cowardice",  description: "Fleeing when it mattered most", storyUse: "Mocked in taverns, left out of the great quests" },
  { stat: "Favour",     description: "Standing at court with kings, queens and vampire lords", storyUse: "Audiences granted, titles and courtly love within reach" },
  { stat: "Disgrace",   description: "Banished from court, out of royal grace", storyUse: "Court gates closed, the crown's agents watch you" },
  { stat: "Purity",     description: "Untouched by blood magic, curses and undeath", storyUse: "Holy relics answer you, the undead shy away" },
  { stat: "Corruption", description: "Tainted by dark powers, blood and cursed relics", storyUse: "Vampires call you kin, dark rites open, holy ground burns" },
  { stat: "Wildkin",    description: "Trusted by the wild, the fae and those who live off the land", storyUse: "Hidden paths open, druids and herbfolk share their lore" },
  { stat: "Despoiler",  description: "Plunderer of forests, fields and sacred groves", storyUse: "The wild turns against you, fae lead you astray" },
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
