import styles from "./handbook.module.css";
import fold from "@/app/styles/fold.module.css";
import h from "@/app/styles/headings.module.css";
import checks from "@/backend/data/skill-checks.json";
import { BODY_ATTRIBUTES, SOUL_ATTRIBUTES } from "@/app/lib/characterOptions";

// The Handbook's "Skill checks": what a writer writes, and every skill of the game's own
// list (backend/data/skill-checks.json, checked by tests/test_skill_checks.py). Planned:
// ARCHITECTURE.md "Skill checks".

type Skill = {
  id: string;
  use: string;
  attributes: string[];
  gear: string[];
  harm?: { size: string; to: string[] };
  legend?: { success?: Record<string, number>; failure?: Record<string, number> };
  genre?: string;
};

const GROUPS = checks.groups as { name: string; skills: Skill[] }[];
export const SKILL_COUNT = GROUPS.reduce((n, group) => n + group.skills.length, 0);

const ATTRIBUTE_NAMES = new Map([...BODY_ATTRIBUTES, ...SOUL_ATTRIBUTES].map((a) => [a.id, a.name]));
const attributes = (ids: string[]) => ids.map((id) => ATTRIBUTE_NAMES.get(id) ?? id).join(" and ");

const APOSTROPHES: Record<string, string> = { hunters_charm: "hunter's charm", merchants_scale: "merchant's scale" };
const gearName = (family: string) => APOSTROPHES[family] ?? family.replace(/_/g, " ");

const points = (changes?: Record<string, number>) =>
  changes && Object.entries(changes).map(([name, n]) => `+${n} ${name[0].toUpperCase()}${name.slice(1)}`).join(", ");

/** "+1 Mercy when it works", "+2 Cruelty, whatever comes of it", or nothing. */
function legendText(legend: Skill["legend"]): string | null {
  const [won, lost] = [points(legend?.success), points(legend?.failure)];
  if (won && won === lost) return `${won}, whatever comes of it`;
  return [won && `${won} when it works`, lost && `${lost} when it fails`].filter(Boolean).join(", ") || null;
}

const CHECK_EXAMPLE = `:: Cliff
The path ends at a sheer cliff.
<<check climb hard "Climb the cliff" [[Cliff top]] [[Cliff bottom]]>>
[[Look for another way->Valley]]`;

const CHECK_SEEN = `The path ends at a sheer cliff.
[ Climb the cliff · HARD ]
[ Look for another way ]`;

export default function SkillChecks() {
  return (
    <>
      <p className={styles.soon}>
        <span className={styles.soonLabel}>Coming soon:</span> <span className={styles.code}>&lt;&lt;check&gt;&gt;</span> is
        planned. The editor and the submit check don&apos;t accept it yet, and details may still change.
      </p>
      <p className={styles.body}>
        A leap over the chasm, a lie to a king&apos;s face: some deeds can go wrong. Name the skill, how hard it is, what
        the button says, and two scenes. The first scene is the success, the second the failure. The game rolls when the
        player clicks and opens one of them.
      </p>
      <pre className={styles.codeBlock}>{CHECK_EXAMPLE}</pre>
      <p className={styles.body}>The player sees how hard it is, never the odds:</p>
      <pre className={styles.codeBlock}>{CHECK_SEEN}</pre>

      <h5 className={`${h.sub} ${h.muted}`}>How hard</h5>
      <table className={styles.table}>
        <thead>
          <tr><th>Level</th><th>What to expect</th></tr>
        </thead>
        <tbody>
          {checks.levels.map((level) => (
            <tr key={level.id}>
              <td className={styles.highlight}>{level.id}</td>
              <td>{level.meaning}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h5 className={`${h.sub} ${h.muted}`}>What you decide, and what the game does</h5>
      <ul className={styles.ruleList}>
        <li>
          Always two different scenes, and neither is the scene the check stands in. A check can be tried once per run, so
          nobody climbs until it works.
        </li>
        <li>
          You never roll and never write the tier: the game takes it from <span className={styles.code}>$meta_adventureTier</span>.
          One hero takes the check for the party: the one the player chose, or the lead.
        </li>
        <li>
          Two attributes count, and the one best item the hero carries that helps. It counts twice: the check is easier,
          and a failure hurts less, half as much with the right gear. Gear of your story&apos;s tier or better helps in
          full; each tier below halves it, so a tier 2 grappling hook in a tier 4 story gives a quarter.
        </li>
        <li>
          Failing can hurt, each skill in its own way: a failed climb far more than a lost race. The level says how bad
          this one is, a house or a volcano&apos;s wall; your story&apos;s tier says how dangerous its world is. The same
          insane fall bruises a hero in tier 1 and kills most of the unprepared in tier 6.
        </li>
        <li>
          The game rolls the harm and tells a death itself. Your failure scene speaks to those who are left, so never
          write that the hero who tried gets up again.
        </li>
        <li>
          Some deeds always leave a mark: the game adds their Legend by itself, beside your story&apos;s own two pairs. In
          the two scenes you may add more, like anywhere else.
        </li>
        <li>
          Never make an insane check the only way on, unless failing leads to a good scene too.
        </li>
        <li>
          Your story&apos;s card in the Library will show which skills it tests, so players can send the right hero with
          the right gear.
        </li>
      </ul>

      <h5 className={`${h.sub} ${h.muted}`}>The {SKILL_COUNT} skills</h5>
      {GROUPS.map((group) => (
        <details key={group.name} className={`${fold.fold} ${fold.inner}`}>
          <summary className={fold.summary}>{group.name} ({group.skills.map((skill) => skill.id).join(", ")})</summary>
          <div className={fold.body}>
            <table className={`${styles.table} ${styles.skillTable}`}>
              <thead>
                <tr><th>Skill</th><th>What it is for</th></tr>
              </thead>
              <tbody>
                {group.skills.map((skill) => {
                  const legend = legendText(skill.legend);
                  return (
                    <tr key={skill.id}>
                      <td className={styles.highlight}>{skill.id}</td>
                      <td>
                        {skill.use}
                        <span className={styles.skillFact}>{attributes(skill.attributes)}</span>
                        <span className={styles.skillFact}>Helps: {skill.gear.map(gearName).join(", ")}</span>
                        {skill.harm && (
                          <span className={styles.skillFact}>Failing: {skill.harm.size} harm to {attributes(skill.harm.to)}</span>
                        )}
                        {legend && <span className={styles.skillFact}>Legend: {legend}</span>}
                        {skill.genre && (
                          <span className={styles.skillFact}>
                            Only in a story with the genre <span className={styles.code}>{skill.genre}</span>
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </details>
      ))}
    </>
  );
}
