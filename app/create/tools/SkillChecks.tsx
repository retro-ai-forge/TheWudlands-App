import styles from "./handbook.module.css";
import h from "@/app/styles/headings.module.css";
import checks from "@/backend/data/skill-checks.json";
import { SKILL_COUNT } from "./SkillsAndGear";

// The Handbook's "Skill checks": what a writer writes and what the game does. Every skill,
// the gear that helps and the numbers: Creator Tools' "Skills and gear" (SkillsAndGear.tsx).
// Planned: ARCHITECTURE.md "Skill checks".

const CHECK_EXAMPLE = `:: Cliff
The path ends at a sheer cliff.
<<check climb_up hard "Climb the cliff" [[Cliff top]] [[Cliff bottom]]>>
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
          Two attributes count, and the one best item the hero carries that helps. An attribute check, such as{" "}
          <span className={styles.code}>might</span> or <span className={styles.code}>lore</span>, tests one attribute
          alone, and no item helps. The item counts twice: the check is easier,
          and a failure hurts less, only a quarter as much with the right gear. Gear of your story&apos;s tier or better helps in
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

      <p className={styles.body}>
        All {SKILL_COUNT} skills, the attributes and items that count for each, and what a failure costs:{" "}
        <a href="#skills-and-gear" className={styles.inlineLink}>Skills and gear</a>, higher up on this page.
      </p>
    </>
  );
}
