"use client";

import { useState } from "react";
import styles from "./handbook.module.css";
import h from "@/app/styles/headings.module.css";
import fold from "@/app/styles/fold.module.css";
import checks from "@/backend/data/skill-checks.json";
import creation from "@/backend/data/character-creation-rules.json";
import { BODY_ATTRIBUTES, SOUL_ATTRIBUTES } from "@/app/lib/characterOptions";
import { storyItemGroups } from "./storyItems";

// Creator Tools' "Skills and gear": how the game rolls a skill check, and every skill of the
// game's own list (backend/data/skill-checks.json, checked by tests/test_skill_checks.py).
// The tables are worked out here from the same numbers, the way backend/skill_checks.py
// rolls (`odds`, `gear_help`, `_help`, `_charm_help`, `harm`); the decisions are in ARCHITECTURE.md "Skill checks".
// The Handbook's "Skill checks" (SkillChecks.tsx) says how to write one.

type Skill = {
  id: string;
  use: string;
  attributes: string[];
  gear: string[];
  harm?: { size: string; to: string[] };
  legend?: { success?: Record<string, number>; failure?: Record<string, number> };
  reputation?: Record<string, number>;
  genre?: string;
  needsSoul?: boolean;
};

const GROUPS = checks.groups as { name: string; skills: Skill[] }[];
/** A rune's set: how it looks and is described, not what it does (ARCHITECTURE.md "Runes"). */
const RUNE_SIDE: Record<string, string> = { light: "Light", grey: "Grey", dark: "Dark" };
const RUNE_LISTS = [
  { heading: "Great runes", runes: checks.runes },
  { heading: "General runes", runes: checks.generalRunes },
  { heading: "Scratched runes", runes: checks.scratchedRunes },
];
/** The skills a soulless hero always fails. */
const MAGIC = GROUPS.flatMap((group) => group.skills).filter((skill) => skill.needsSoul).map((skill) => skill.id);
export const SKILL_COUNT = GROUPS.reduce((n, group) => n + group.skills.length, 0);

const ODDS = checks.odds;
const LEVEL_ODDS = ODDS.level as Record<string, number>;
const LEVELS = checks.levels.map((level) => level.id);
const HARM = checks.harm as Record<string, Record<string, number[]>>;
const SIZES = ["light", "medium", "heavy"];
const TIERS = [1, 2, 3, 4, 5, 6];

const ATTRIBUTE_NAMES = new Map([...BODY_ATTRIBUTES, ...SOUL_ATTRIBUTES].map((a) => [a.id, a.name]));
const attributeNames = (ids: string[]) => ids.map((id) => ATTRIBUTE_NAMES.get(id) ?? id).join(", ");
const capital = (name: string) => `${name[0].toUpperCase()}${name.slice(1)}`;

const APOSTROPHES: Record<string, string> = { merchants_scale: "merchant's scale" };
const gearName = (family: string) => APOSTROPHES[family] ?? family.replace(/_/g, " ");

// The odds and the harm as skill_checks.py works them out (`odds`, `_help`, `_charm_help`, `harm`).
type Help = { most: number; perTier: number; beside: number };
/** The three kinds of runes, the weakest first, with the highest tier each comes in (ARCHITECTURE.md "Runes"). */
const RUNE_KINDS: { name: string; help: Help; tiers: number }[] = [
  { name: "scratched", help: ODDS.runes.scratched, tiers: 3 },
  { name: "general", help: ODDS.runes.general, tiers: 6 },
  { name: "great", help: ODDS.runes.great, tiers: 6 },
];
const fullHelp = (help: { most: number; perTier: number }, tier: number) => help.most + help.perTier * (tier - 1);
const gearShare = (itemTier: number, tier: number) => (itemTier === 0 ? 0 : itemTier >= tier ? 1 : ODDS.tierBelow ** (tier - itemTier));
const tierText = (itemTier: number, tier: number) =>
  itemTier >= tier ? "full strength" : `${Math.round(100 * gearShare(itemTier, tier))}% of its strength`;
const heroBonus = (attribute: number) =>
  Math.min(ODDS.attributes.most, Math.max(ODDS.attributes.least, ODDS.attributes.perPoint * (attribute - ODDS.attributes.average)));
const round = (n: number) => Math.floor(n + 0.5);
const little = (most: number, share: number) => (share === 0 ? 0 : Math.max(ODDS.always, most * share));
/** What a charm at the neck adds: plainly by its own tier, whatever the story's. */
const charmBonus = (charmTier: number) => ODDS.charm.perTier * charmTier;
/** What item and rune add: the better one in full, the other a little; and the least chance, lifted by each
 *  and by the charm. However old, one that helps always adds at least 1. */
function gearBonus(tier: number, itemShare: number, runeHelp: Help, runeShare: number, charmTier: number) {
  const [item, rune] = [fullHelp(ODDS.gear, tier) * itemShare, fullHelp(runeHelp, tier) * runeShare];
  const [itemBeside, runeBeside] = [little(ODDS.gear.beside, itemShare), little(runeHelp.beside, runeShare)];
  const itemLeads = item + runeBeside >= rune + itemBeside; // whichever way gives more
  const better = itemLeads ? item : rune;
  const other = round(better + (itemLeads ? runeBeside : itemBeside)) - round(better);
  return {
    item: itemLeads ? round(better) : other,
    rune: itemLeads ? other : round(better),
    least: round(ODDS.least + little(ODDS.gear.beside * ODDS.lifts, itemShare) + little(runeHelp.beside * ODDS.lifts, runeShare)
      + little(charmBonus(charmTier) * ODDS.lifts, charmTier === 0 ? 0 : 1)),
  };
}
const harmPoints = (points: number, tier: number, share: number) =>
  Math.ceil(Number((points * (1 + checks.harmPerTier * (tier - 1)) * (1 - ODDS.gear.softens * share)).toFixed(6)));
const signed = (n: number) => (n > 0 ? `+${n}` : n < 0 ? `−${-n}` : "±0");
const plain = (n: number) => (n < 0 ? `−${-n}` : `${n}`);

const ITEM_TIERS = [0, ...TIERS];
const HEROES = [
  { attribute: 5, name: "weak" },
  { attribute: 9, name: "typical" },
  { attribute: ODDS.attributes.average, name: "average" },
  { attribute: 17, name: "strong" },
  { attribute: 26, name: "very strong" },
  { attribute: 35, name: "top" },
];

/** One row of buttons on the calculator's grid of seven columns: "none" alone in the first, the tiers
 *  T1-T6 in the other six, so T1 stands above T1 and above the weakest hero. `span`: columns for each button. */
function Choices<T extends number>({ label, options, value, onChange, name, firstColumn = 2, span = 1, worthless }: {
  label: string; options: T[]; value: T; onChange: (v: T) => void; name: (v: T) => string; firstColumn?: number; span?: number;
  worthless?: (v: T) => string | null;
}) {
  return (
    <div className={styles.choiceRow} role="group" aria-label={label}>
      <span className={styles.choiceLabel}>{label}</span>
      <span className={styles.choices}>
        {options.map((option, i) => (
          <button key={option} type="button" aria-pressed={option === value}
            style={{ gridColumn: `${i === 0 ? firstColumn : "auto"} / span ${span}` }} title={worthless?.(option) ?? undefined}
            className={`${styles.choice} ${option === value ? styles.choiceOn : ""} ${worthless?.(option) ? styles.choiceWorthless : ""}`}
            onClick={() => onChange(option)}>
            {name(option)}
          </button>
        ))}
      </span>
    </div>
  );
}

/** A row's name: in full, and short on a phone. */
const Label = ({ full, short }: { full: string; short: string }) => (
  <>
    <span className={styles.longLabel}>{full}</span>
    <span className={styles.shortLabel}>{short}</span>
  </>
);

/** Pick a tier, an item, a rune, a charm and a hero: every step of the sum for the four levels, and what a failure costs. */
function CheckCalculator() {
  const [tier, setTier] = useState(3);
  const [itemTier, setItemTier] = useState(0);
  const [kind, setKind] = useState(RUNE_KINDS.length - 1);
  const [runeTier, setRuneTier] = useState(0);
  const [charmTier, setCharmTier] = useState(0);
  const [attribute, setAttribute] = useState(ODDS.attributes.average);
  const share = gearShare(itemTier, tier);
  const runeShare = gearShare(runeTier, tier);
  const { item, rune, least } = gearBonus(tier, share, RUNE_KINDS[kind].help, runeShare, charmTier);
  const charm = charmBonus(charmTier);
  const hero = round(heroBonus(attribute));
  const heroCut = hero !== ODDS.attributes.perPoint * (attribute - ODDS.attributes.average);
  const body = Math.min(attribute * 4, creation.group.max); // a Body holds at most 100
  const heroName = HEROES.find((h) => h.attribute === attribute)?.name;
  return (
    <div className={styles.calc}>
      <Choices label="Story tier" options={TIERS} value={tier} onChange={setTier} name={(t) => `T${t}`} />
      <Choices label="Best item that helps" options={ITEM_TIERS} value={itemTier} onChange={setItemTier} firstColumn={1}
        name={(t) => (t === 0 ? "none" : `T${t}`)} />
      <Choices label="Kind of rune" options={RUNE_KINDS.map((_, i) => i)} value={kind} span={2}
        onChange={(k) => {
          setKind(k);
          setRuneTier(Math.min(runeTier, RUNE_KINDS[k].tiers));
        }}
        name={(k) => RUNE_KINDS[k].name} />
      <Choices label="Best rune that helps" options={ITEM_TIERS.filter((t) => t <= RUNE_KINDS[kind].tiers)} value={runeTier}
        onChange={setRuneTier} firstColumn={1} name={(t) => (t === 0 ? "none" : `T${t}`)} />
      <Choices label="Hunter's charm at the neck" options={ITEM_TIERS} value={charmTier} onChange={setCharmTier} firstColumn={1}
        name={(t) => (t === 0 ? "none" : `T${t}`)} />
      <Choices label="The hero's attributes" options={HEROES.map((h) => h.attribute)} value={attribute}
        onChange={setAttribute} name={(a) => `${a}`}
        worthless={(a) => (ODDS.attributes.perPoint * (a - ODDS.attributes.average) > ODDS.attributes.most
          ? `No better than ${ODDS.attributes.average + ODDS.attributes.most / ODDS.attributes.perPoint}: the hero adds at most +${ODDS.attributes.most}` : null)} />
      <p className={styles.calcNote}>
        {heroName === "average" ? "An" : "A"} {heroName} hero: {attribute} in the check&apos;s attribute, or on average in a skill&apos;s two, about {body} Body/Soul
        points.{" "}
        {itemTier === 0
          ? "No item that helps."
          : `The item, at ${tierText(itemTier, tier)}, takes ${Math.round(100 * ODDS.gear.softens * share)}% of the harm off.`}
        {runeTier === 0
          ? " No rune that helps."
          : ` The ${RUNE_KINDS[kind].name} rune, at ${tierText(runeTier, tier)}, takes nothing off the harm.`}
        {itemTier > 0 && runeTier > 0 && ` The ${item >= rune ? "item" : "rune"} is the better one and counts in full, the other adds a little.`}
        {charmTier > 0 && ` The charm adds its ${charm}%, whatever the story's tier.`}
      </p>
      <div className={styles.tableScroll}>
        <table className={`${styles.table} ${styles.numTable}`}>
          <thead>
            <tr><th></th>{LEVELS.map((level) => <th key={level}>{level}</th>)}</tr>
          </thead>
          <tbody>
            <tr><td><Label full="Danger level" short="Danger" /></td>{LEVELS.map((level) => <td key={level}>{LEVEL_ODDS[level]}</td>)}</tr>
            <tr><td><Label full={`Story tier ${tier}`} short={`Story T${tier}`} /></td>{LEVELS.map((level) => <td key={level}>{signed(-ODDS.tier * (tier - 1))}</td>)}</tr>
            <tr><td><Label full={`Hero's attribute average: ${attribute}`} short={`Attr: ${attribute}`} /></td>{LEVELS.map((level) => <td key={level}>{signed(hero)}{heroCut && <span className={styles.cutMark}> cut</span>}</td>)}</tr>
            <tr><td>{itemTier === 0 ? "No item" : <Label full={`Item tier ${itemTier}`} short={`Item T${itemTier}`} />}</td>{LEVELS.map((level) => <td key={level}>{signed(item)}</td>)}</tr>
            <tr><td>{runeTier === 0 ? "No rune" : <Label full={`Rune tier ${runeTier}`} short={`Rune T${runeTier}`} />}</td>{LEVELS.map((level) => <td key={level}>{signed(rune)}</td>)}</tr>
            <tr><td>{charmTier === 0 ? "No charm" : <Label full={`Charm tier ${charmTier}`} short={`Charm T${charmTier}`} />}</td>{LEVELS.map((level) => <td key={level}>{signed(charm)}</td>)}</tr>
            <tr className={styles.sumRow}>
              <td>Sum</td>
              {LEVELS.map((level) => <td key={level}>{plain(LEVEL_ODDS[level] - ODDS.tier * (tier - 1) + hero + item + rune + charm)}</td>)}
            </tr>
            <tr className={styles.chanceRow}>
              <td>Chance</td>
              {LEVELS.map((level) => {
                const raw = LEVEL_ODDS[level] - ODDS.tier * (tier - 1) + hero + item + rune + charm;
                const chance = Math.min(ODDS.most, Math.max(least, raw));
                return <td key={level}>{chance}%{chance !== raw && <span className={styles.cutMark}> cut</span>}</td>;
              })}
            </tr>
            <tr className={`${styles.groupRow} ${styles.failRow}`}><td colSpan={5}>A failure costs</td></tr>
            {SIZES.map((size) => (
              <tr key={size}>
                <td>{size}</td>
                {LEVELS.map((level) => {
                  const [least, most] = HARM[size][level].map((p) => harmPoints(p, tier, share));
                  return (
                    <td key={level}>
                      {least === most ? least : `${least}-${most}`}
                      {most >= body && <span className={styles.cutMark}> †</span>}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className={styles.calcNote}>
        The chance is the sum, but never above {ODDS.most}% and never below {least}% for this hero (&quot;cut&quot;). A failure costs: the points
        it takes, least to most, for a skill with light, medium or heavy harm; † can take all {body} Body points of
        this hero and kill them (or leave them soulless, for a skill that harms the Soul).
      </p>
    </div>
  );
}

const points = (changes?: Record<string, number>) =>
  changes && Object.entries(changes).map(([name, n]) => `+${n} ${capital(name)}`).join(", ");

/** "+1 Mercy when it works", "+2 Cruelty, whatever comes of it", or nothing. */
function legendText(legend: Skill["legend"]): string | null {
  const [won, lost] = [points(legend?.success), points(legend?.failure)];
  if (won && won === lost) return `${won}, whatever comes of it`;
  return [won && `${won} when it works`, lost && `${lost} when it fails`].filter(Boolean).join(", ") || null;
}

/** "Cruelty: 1% more for every 5 points; Mercy: 1% less for every 5 points". */
const reputationText = (reputation: Record<string, number>) =>
  Object.entries(reputation)
    .map(([name, percent]) => `${capital(name)}: 1% ${percent > 0 ? "more" : "less"} for every ${Math.round(1 / Math.abs(percent))} points`)
    .join("; ");

/** Every item family that helps, with the skills it helps, by the Handbook's kinds
 *  (storyItems.ts), A to Z in each; a family no kind knows goes under "Other". */
const ITEM_GROUPS = (() => {
  const helps = new Map<string, string[]>();
  for (const group of GROUPS) {
    for (const skill of group.skills) {
      for (const family of skill.gear) helps.set(family, [...(helps.get(family) ?? []), skill.id]);
    }
  }
  const byName = (a: string, b: string) => gearName(a).localeCompare(gearName(b));
  const groups = storyItemGroups()
    .map((group) => ({
      heading: group.heading,
      items: group.items.map((item) => item.familyId).filter((family) => helps.has(family)).sort(byName),
    }))
    .filter((group) => group.items.length > 0);
  const placed = new Set(groups.flatMap((group) => group.items));
  const other = [...helps.keys()].filter((family) => !placed.has(family)).sort(byName);
  if (other.length) groups.push({ heading: "Other", items: other });
  return groups.map((group) => ({ ...group, items: group.items.map((family) => [family, helps.get(family)!] as const) }));
})();
const ITEM_COUNT = ITEM_GROUPS.reduce((n, group) => n + group.items.length, 0);

export default function SkillsAndGear() {
  return (
    <>
      <p className={styles.body}>
        A hook in steady hands makes a cliff fair; a curse finds the hero who left the charm at home. Every check weighs
        the hero who takes it: two of their attributes, the one best item they carry that helps, the runes
        bound to their soul and the charm at their neck. An attribute check weighs one attribute alone: neither item nor rune
        helps, only the charm. You choose the skill and how hard it is; the game
        rolls when the player clicks.
      </p>

      <h5 className={`${h.sub} ${h.muted}`}>How the chance is made</h5>
      <ul className={styles.ruleList}>
        <li>
          <strong>The level:</strong>{" "}
          {LEVELS.map((level) => `${level} ${LEVEL_ODDS[level]}%`).join(", ")}.
        </li>
        <li>
          <strong>Your story&apos;s tier:</strong> {ODDS.tier} less for every tier above 1.
        </li>
        <li>
          <strong>The hero:</strong> the average of the skill&apos;s two attributes as they are now, wounds included,
          or the one attribute of an attribute check.{" "}
          {ODDS.attributes.perPoint} more for every point above {ODDS.attributes.average}, {ODDS.attributes.perPoint} less
          for every point below; never more than +{ODDS.attributes.most}, never less than {ODDS.attributes.least}.
        </li>
        <li>
          <strong>The best item that helps:</strong> of the story&apos;s tier or better {ODDS.gear.most}, plus{" "}
          {ODDS.gear.perTier} for every tier above 1. Each tier the item is below the story leaves two thirds of
          that. Only one item counts, however many the hero carries.
        </li>
        <li>
          <strong>The best rune that helps:</strong> only one bound to the soul, never one in a bag. Of the story&apos;s tier
          or better a great rune gives {ODDS.runes.great.most}, a general one {ODDS.runes.general.most} and a scratched one{" "}
          {ODDS.runes.scratched.most}, each plus {ODDS.runes.great.perTier} for every tier above 1. Two thirds for each tier
          below, like an item. Neither item nor rune helps an attribute check: there the hero stands with empty hands, in
          every tier, and only a charm adds its little.
        </li>
        <li>
          <strong>Item and rune:</strong> the better of the two counts in full, the other adds a little: an item or a great
          rune up to {ODDS.gear.beside}, a general one {ODDS.runes.general.beside}, a scratched one{" "}
          {ODDS.runes.scratched.beside}. So an item or a rune of the story&apos;s tier makes up for that tier alone.
        </li>
        <li>
          <strong>More runes that help:</strong> each adds up to {ODDS.moreRunes} beside the best one, a scratched one up
          to {ODDS.runes.scratched.beside}. When the whole party tries, the best item among them counts, and the runes of
          the one hero whose runes help most.
        </li>
        <li>
          <strong>A charm at the neck:</strong> luck on a string. A hunter&apos;s charm the hero wears adds{" "}
          {ODDS.charm.perTier}% for each of its own tiers, {charmBonus(1)}% to {charmBonus(6)}%, to every check, whatever the
          skill and whatever your story&apos;s tier. Only worn openly: in a bag it does
          nothing. When the whole party tries, the best one worn counts.
        </li>
        <li>
          <strong>Never below {ODDS.least}% and never above {ODDS.most}%:</strong> nothing is certain, nothing hopeless.
          An item and a rune that help each lift the lowest chance too, by up to {ODDS.gear.beside * ODDS.lifts}. However old
          they are, each always adds at least {ODDS.always}%. A charm lifts it by half of what it adds, {little(charmBonus(1) * ODDS.lifts, 1)} to{" "}
          {charmBonus(6) * ODDS.lifts}.
        </li>
        <li>
          <strong>The dead and the soulless:</strong> when a hero&apos;s whole Body or whole Soul is gone, only the
          skill&apos;s attribute of the other half counts. Harm that finds its half already gone takes{" "}
          {checks.otherHalf === 0.5 ? "half" : `${checks.otherHalf} times`} as much from the other: a curse that finds no
          soul tears at the body. Magic needs a soul: a soulless hero always fails{" "}
          {MAGIC.slice(0, -1).join(", ")} and {MAGIC[MAGIC.length - 1]}.
        </li>
      </ul>

      <h5 className={`${h.sub} ${h.muted}`}>Work out a check</h5>
      <p className={styles.body}>
        Pick your story&apos;s tier, the best item and the best rune the hero has for the skill, the charm they wear, and how
        strong the hero is.
        Every item a skill lists helps the same; only its tier counts. For an attribute check, pick no item and no rune. Each tier above 1 makes a
        failure hurt as much again.
      </p>
      <CheckCalculator />

      <h5 className={`${h.sub} ${h.muted}`}>The {SKILL_COUNT} skills</h5>
      {GROUPS.map((group) => (
        <details key={group.name} className={`${fold.fold} ${fold.inner}`}>
          <summary className={fold.summary}>
            {group.name} ({group.skills.length}): {group.skills.map((skill) => skill.id).join(", ")}
          </summary>
          <div className={fold.body}>
            {/* A table on a wide screen, one card per skill on a phone (handbook.module.css .skillCards). */}
            <div className={styles.tableScroll}>
              <table className={`${styles.table} ${styles.skillTable} ${styles.skillCards}`}>
                <thead>
                  <tr><th>Skill</th><th>What it is for</th><th>Attributes</th><th>Items that help</th><th>Failing</th></tr>
                </thead>
                <tbody>
                  {group.skills.map((skill) => {
                    const legend = legendText(skill.legend);
                    return (
                      <tr key={skill.id}>
                        <td className={styles.highlight}>{skill.id}</td>
                        <td>
                          {skill.use}
                          {legend && <span className={styles.skillFact}>Legend: {legend}</span>}
                          {skill.reputation && <span className={styles.skillFact}>{reputationText(skill.reputation)}</span>}
                          {skill.genre && (
                            <span className={styles.skillFact}>
                              Only in a story with the genre <span className={styles.code}>{skill.genre}</span>
                            </span>
                          )}
                          {skill.needsSoul && <span className={styles.skillFact}>Needs a soul</span>}
                        </td>
                        <td data-label="Attributes">{attributeNames(skill.attributes)}</td>
                        <td data-label="Helps">{skill.gear.length ? skill.gear.map(gearName).join(", ") : "nothing: the hero alone"}</td>
                        <td data-label="Failing">{skill.harm ? `${skill.harm.size}: ${attributeNames(skill.harm.to)}` : "nothing"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </details>
      ))}

      <h5 className={`${h.sub} ${h.muted}`}>The {ITEM_COUNT} items that help</h5>
      {ITEM_GROUPS.map((group) => (
        <details key={group.heading} className={`${fold.fold} ${fold.inner}`}>
          <summary className={fold.summary}>{group.heading} ({group.items.length})</summary>
          <div className={fold.body}>
            <table className={`${styles.table} ${styles.skillTable} ${styles.itemHelps}`}>
              <thead>
                <tr><th>Item</th><th>Helps with</th></tr>
              </thead>
              <tbody>
                {group.items.map(([family, skills]) => (
                  <tr key={family}>
                    <td>{gearName(family)}</td>
                    <td className={styles.highlight}>{skills.join(", ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      ))}

      <h5 className={`${h.sub} ${h.muted}`}>The {RUNE_LISTS.reduce((n, list) => n + list.runes.length, 0)} runes that help</h5>
      <p className={styles.body}>
        Power carved in stone, bound to the soul itself: only there a rune helps, one for every 10 Soul the hero has, and one
        of each type. Each of the {checks.runes.length} great runes wakes the skills of one field and fits only its own place
        on the soul, from Mind at the crown to Shadow at the feet. The {checks.generalRunes.length} general
        runes help with everyday skills and are at home nowhere, so every place serves them alike. Both come in six tiers, and a
        higher tier helps more in a higher story, as with items.
      </p>
      <p className={styles.body}>
        Beginners start with the {checks.scratchedRunes.length} scratched runes, cut into a pebble by a shaky hand: easy to
        craft, a little weaker, at home nowhere, and each helps with a single skill, seldom one that saves a life. A pebble
        can be scratched, carved or polished, tiers 1 to 3, and never more: it stays a stone and never turns to magic. Every
        rune belongs to one of three sets, light, grey or dark, which shows in its stone and its glow. The runes of a soulless
        hero fall silent until the soul returns. To try them with your test characters, bind them in the tale&apos;s menu when you
        Play on server: a hero&apos;s Gear has a list for them.
      </p>
      {RUNE_LISTS.map(({ heading, runes }) => (
        <details key={heading} className={`${fold.fold} ${fold.inner}`}>
          <summary className={fold.summary}>
            {heading} ({runes.length}): {runes.map((rune) => rune.name).join(", ")}
          </summary>
          <div className={fold.body}>
            <table className={`${styles.table} ${styles.skillTable} ${styles.itemHelps}`}>
              <thead>
                <tr><th>Rune</th><th>Set</th><th>Helps with</th></tr>
              </thead>
              <tbody>
                {runes.map((rune) => (
                  <tr key={rune.id}>
                    <td>{rune.name}</td>
                    <td>{RUNE_SIDE[rune.side]}</td>
                    <td className={styles.highlight}>{rune.skills.join(", ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      ))}
    </>
  );
}
