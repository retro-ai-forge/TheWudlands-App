"use client";

import { useState } from "react";
import styles from "./handbook.module.css";
import h from "@/app/styles/headings.module.css";
import fold from "@/app/styles/fold.module.css";
import checks from "@/backend/data/skill-checks.json";
import { BODY_ATTRIBUTES, SOUL_ATTRIBUTES } from "@/app/lib/characterOptions";

// Creator Tools' "Skills and gear": how the game rolls a skill check, and every skill of the
// game's own list (backend/data/skill-checks.json, checked by tests/test_skill_checks.py).
// The tables are worked out here from the same numbers, the way backend/skill_checks.py
// rolls (`odds`, `gear_help`, `harm`); the decisions are in ARCHITECTURE.md "Skill checks".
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

const APOSTROPHES: Record<string, string> = { hunters_charm: "hunter's charm", merchants_scale: "merchant's scale" };
const gearName = (family: string) => APOSTROPHES[family] ?? family.replace(/_/g, " ");

// The odds and the harm as skill_checks.py works them out (`odds`, `gear_help`, `harm`).
const fullGear = (tier: number) => ODDS.gear.most + ODDS.gear.perTier * (tier - 1);
const gearShare = (itemTier: number, tier: number) => (itemTier === 0 ? 0 : itemTier >= tier ? 1 : 0.5 ** (tier - itemTier));
const heroBonus = (attribute: number) =>
  Math.min(ODDS.attributes.most, Math.max(ODDS.attributes.least, ODDS.attributes.perPoint * (attribute - ODDS.attributes.average)));
const clamp = (chance: number) => Math.min(ODDS.most, Math.max(ODDS.least, chance));
const round = (n: number) => Math.floor(n + 0.5);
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
  { attribute: 26, name: "top" },
];

function Choices<T extends number>({ label, options, value, onChange, name }: {
  label: string; options: T[]; value: T; onChange: (v: T) => void; name: (v: T) => string;
}) {
  return (
    <div className={styles.choiceRow} role="group" aria-label={label}>
      <span className={styles.choiceLabel}>{label}</span>
      <span className={styles.choices}>
        {options.map((option) => (
          <button key={option} type="button" aria-pressed={option === value}
            className={`${styles.choice} ${option === value ? styles.choiceOn : ""}`} onClick={() => onChange(option)}>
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

/** Pick a tier, an item and a hero: every step of the sum for the four levels, and what a failure costs. */
function CheckCalculator() {
  const [tier, setTier] = useState(3);
  const [itemTier, setItemTier] = useState(0);
  const [attribute, setAttribute] = useState(ODDS.attributes.average);
  const share = gearShare(itemTier, tier);
  const item = round(fullGear(tier) * share);
  const hero = round(heroBonus(attribute));
  const body = attribute * 4;
  const heroName = HEROES.find((h) => h.attribute === attribute)?.name;
  return (
    <div className={styles.calc}>
      <Choices label="Story tier" options={TIERS} value={tier} onChange={setTier} name={(t) => `T${t}`} />
      <Choices label="Best item that helps" options={ITEM_TIERS} value={itemTier} onChange={setItemTier}
        name={(t) => (t === 0 ? "none" : `T${t}`)} />
      <Choices label="The hero's two attributes" options={HEROES.map((h) => h.attribute)} value={attribute}
        onChange={setAttribute} name={(a) => `${a}`} />
      <p className={styles.calcNote}>
        {heroName === "average" ? "An" : "A"} {heroName} hero: {attribute} on average in the skill&apos;s two attributes, about {body} Body points.{" "}
        {itemTier === 0
          ? "No item that helps."
          : `The item gives ${share === 1 ? "all" : share === 0.5 ? "half" : `1/${1 / share}`} of its help and takes ${Math.round(100 * ODDS.gear.softens * share)}% of the harm off.`}
      </p>
      <div className={styles.tableScroll}>
        <table className={`${styles.table} ${styles.numTable}`}>
          <thead>
            <tr><th></th>{LEVELS.map((level) => <th key={level}>{level}</th>)}</tr>
          </thead>
          <tbody>
            <tr><td><Label full="Danger level" short="Danger" /></td>{LEVELS.map((level) => <td key={level}>{LEVEL_ODDS[level]}</td>)}</tr>
            <tr><td><Label full={`Story tier ${tier}`} short={`Story T${tier}`} /></td>{LEVELS.map((level) => <td key={level}>{signed(-ODDS.tier * (tier - 1))}</td>)}</tr>
            <tr><td><Label full={`Hero's attribute average: ${attribute}`} short={`Attr: ${attribute}`} /></td>{LEVELS.map((level) => <td key={level}>{signed(hero)}</td>)}</tr>
            <tr><td>{itemTier === 0 ? "No item" : <Label full={`Item tier ${itemTier}`} short={`Item T${itemTier}`} />}</td>{LEVELS.map((level) => <td key={level}>{signed(item)}</td>)}</tr>
            <tr className={styles.sumRow}>
              <td>Sum</td>
              {LEVELS.map((level) => <td key={level}>{plain(LEVEL_ODDS[level] - ODDS.tier * (tier - 1) + hero + item)}</td>)}
            </tr>
            <tr className={styles.chanceRow}>
              <td>Chance</td>
              {LEVELS.map((level) => {
                const raw = LEVEL_ODDS[level] - ODDS.tier * (tier - 1) + hero + item;
                return <td key={level}>{clamp(raw)}%{clamp(raw) !== raw && <span className={styles.cutMark}> cut</span>}</td>;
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
        The chance is the sum, but never below {ODDS.least}% or above {ODDS.most}% (&quot;cut&quot;). A failure costs: the points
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

/** Every item family that helps, with the skills it helps, A to Z. */
const ITEMS = (() => {
  const helps = new Map<string, string[]>();
  for (const group of GROUPS) {
    for (const skill of group.skills) {
      for (const family of skill.gear) helps.set(family, [...(helps.get(family) ?? []), skill.id]);
    }
  }
  return [...helps.entries()].sort(([a], [b]) => gearName(a).localeCompare(gearName(b)));
})();

export default function SkillsAndGear() {
  return (
    <>
      <p className={styles.body}>
        A hook in steady hands makes a cliff fair; a curse finds the hero who left the charm at home. Every check weighs
        the hero who takes it: two of their attributes, and the one best item they carry that helps. You choose the
        skill and how hard it is; the game rolls when the player clicks.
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
          <strong>The hero:</strong> the average of the skill&apos;s two attributes as they are now, wounds included.{" "}
          {ODDS.attributes.perPoint} more for every point above {ODDS.attributes.average}, {ODDS.attributes.perPoint} less
          for every point below; never more than +{ODDS.attributes.most}, never less than {ODDS.attributes.least}.
        </li>
        <li>
          <strong>The best item that helps:</strong> of the story&apos;s tier or better {ODDS.gear.most}, plus{" "}
          {ODDS.gear.perTier} for every tier above 1, so the right gear makes up for the tier exactly. Each tier the item
          is below the story halves it. Only one item counts, however many the hero carries.
        </li>
        <li>
          <strong>Never below {ODDS.least}% and never above {ODDS.most}%:</strong> nothing is certain, nothing hopeless.
        </li>
        <li>
          <strong>The dead and the soulless:</strong> when a hero&apos;s whole Body or whole Soul is gone, only the
          skill&apos;s attribute of the other half counts. Magic needs a soul: a soulless hero always fails{" "}
          {GROUPS.flatMap((group) => group.skills).filter((skill) => skill.needsSoul).map((skill) => skill.id).join(" and ")}.
        </li>
      </ul>

      <h5 className={`${h.sub} ${h.muted}`}>Work out a check</h5>
      <p className={styles.body}>
        Pick your story&apos;s tier, the best item the hero carries for the skill, and how strong the hero is. Every item a
        skill lists helps the same; only its tier counts. Each tier above 1 makes a failure hurt as much again.
      </p>
      <CheckCalculator />

      <h5 className={`${h.sub} ${h.muted}`}>The {SKILL_COUNT} skills</h5>
      <div className={styles.tableScroll}>
        <table className={`${styles.table} ${styles.skillTable} ${styles.wideTable}`}>
          <thead>
            <tr><th>Skill</th><th>What it is for</th><th>Attributes</th><th>Items that help</th><th>Failing</th></tr>
          </thead>
          <tbody>
            {GROUPS.map((group) => [
              <tr key={group.name} className={styles.groupRow}>
                <td colSpan={5}>{group.name}</td>
              </tr>,
              ...group.skills.map((skill) => {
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
                    <td>{attributeNames(skill.attributes)}</td>
                    <td>{skill.gear.map(gearName).join(", ")}</td>
                    <td>{skill.harm ? `${skill.harm.size}: ${attributeNames(skill.harm.to)}` : "nothing"}</td>
                  </tr>
                );
              }),
            ])}
          </tbody>
        </table>
      </div>

      <details className={`${fold.fold} ${fold.inner}`}>
        <summary className={fold.summary}>Items and the skills they help ({ITEMS.length})</summary>
        <div className={fold.body}>
          <table className={`${styles.table} ${styles.skillTable}`}>
            <thead>
              <tr><th>Item</th><th>Helps with</th></tr>
            </thead>
            <tbody>
              {ITEMS.map(([family, skills]) => (
                <tr key={family}>
                  <td>{gearName(family)}</td>
                  <td className={styles.highlight}>{skills.join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  );
}
