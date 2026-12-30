import styles from "./handbook.module.css";
import h from "@/app/styles/headings.module.css";
import checks from "@/backend/data/skill-checks.json";
import { SKILL_COUNT } from "./SkillsAndGear";

// The Handbook's "Skill checks": what a writer writes and what the game does. Every skill,
// the gear that helps and the numbers: Creator Tools' "Skills and gear" (SkillsAndGear.tsx).
// ARCHITECTURE.md "Skill checks"; the story check's rules: docs/STORY-RULES.md "Skill checks".

const CHECK_EXAMPLE = `:: Cliff
The path ends at a sheer cliff.
<<check climb_up hard "Climb the cliff" [[Cliff top]] [[Cliff bottom]]>>
[[Look for another way->Valley]]`;

const CHECK_SEEN = `The path ends at a sheer cliff.
[ Climb the cliff · HARD ]
[ Look for another way ]`;

const PARTY_EXAMPLE = `:: Ford
The ford is gone. The river runs fast and brown.
<<check swim fair party "Swim across" [[Far bank]] [[Swept away]]>>`;

export default function SkillChecks() {
  return (
    <>
      <p className={styles.soon}>
        <span className={styles.soonLabel}>Coming soon:</span> checks in real adventures. Play on server already rolls
        them with your test characters, and their wounds stay with them for the rest of the test run.
      </p>
      <p className={styles.body}>
        A leap over the chasm, a lie to a king&apos;s face: some deeds can go wrong. Name the skill, how hard it is, what
        the button says, and two scenes. The first scene is the success, the second the failure. The game rolls when the
        player clicks and opens one of them.
      </p>
      <pre className={styles.codeBlock}>{CHECK_EXAMPLE}</pre>
      <p className={styles.body}>
        The player sees how hard it is. The odds stay hidden unless the player turns on Show odds in the menu, and even
        then they only appear after the roll:
      </p>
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

      <h5 className={`${h.sub} ${h.muted}`}>Who tries</h5>
      <p className={styles.body}>
        A word after the level says whether there is time to choose. Leave it out, and the lead goes.
      </p>
      <table className={styles.table}>
        <thead>
          <tr><th>Word</th><th>Who tries</th><th>When</th></tr>
        </thead>
        <tbody>
          <tr>
            <td className={styles.highlight}>none</td>
            <td>The lead.</td>
            <td>No time to choose: the bridge burns, the guard turns round.</td>
          </tr>
          <tr>
            <td className={styles.highlight}>pick</td>
            <td>The hero the player chooses. The lead&apos;s name stands beside the button; a tap on it chooses another.</td>
            <td>There is time to think about who is best for it.</td>
          </tr>
          <tr>
            <td className={styles.highlight}>party</td>
            <td>
              All together, in one roll. The stronger help the weak, so the party does a little better than its average,
              and the best item any of them carries counts, with the runes of the one hero whose runes help most and the best charm worn. A failure hurts every one of them.
            </td>
            <td>Everyone has to do it: swim the river, climb out of the pit.</td>
          </tr>
        </tbody>
      </table>
      <pre className={styles.codeBlock}>{PARTY_EXAMPLE}</pre>

      <h5 className={`${h.sub} ${h.muted}`}>What you decide, and what the game does</h5>
      <ul className={styles.ruleList}>
        <li>
          Always two different scenes, and neither is the scene the check stands in. The failure scene can&apos;t lead
          straight back to the check: nobody leaps again while still bleeding on the rocks. Whenever your story comes back
          to the check&apos;s scene, the check can be tried again, as hard as the first time. Want the next try harder? Count
          the tries in a variable and write a harder level for it.
        </li>
        <li>
          In the editor&apos;s Test, Run here and Play nothing rolls: the button stands as players will see it, and{" "}
          <span className={styles.code}>✓</span> and <span className={styles.code}>✗</span> after it open the success
          and the failure scene, so you can walk both roads. Play on server rolls for real, with your test characters.
        </li>
        <li>
          You never roll and never write the tier: the game takes it from <span className={styles.code}>$meta_adventureTier</span>.
        </li>
        <li>
          Two attributes count, the one best item the hero carries that helps, the runes bound to the hero&apos;s soul and a hunter&apos;s charm at the neck. An attribute check, such as{" "}
          <span className={styles.code}>might</span> or <span className={styles.code}>lore</span>, tests one attribute
          alone, and neither item nor rune helps, only the charm. The item counts twice: the check is easier,
          and a failure hurts less, only a quarter as much with the right gear. Gear of your story&apos;s tier or better helps in
          full; each tier below leaves two thirds, so a tier 2 grappling hook in a tier 4 story gives less than half.
        </li>
        <li>
          Failing can hurt, each skill in its own way: a failed climb far more than a lost race. The level says how bad
          this one is, a house or a volcano&apos;s wall; your story&apos;s tier says how dangerous its world is. The same
          insane fall bruises a hero in tier 1 and kills most of the unprepared in tier 6.
        </li>
        <li>
          The game rolls the harm and shows it in a line under your failure scene: who tried, what each one lost, who
          died. If the lead fell, the player names a new lead before your failure scene opens. If nobody is left
          standing, the tale ends there and your failure scene never plays. Your failure scene speaks to those who go on. It can&apos;t know who tried, so don&apos;t name them,
          and <span className={styles.code}>$lead</span> may already be someone new.
        </li>
        <li>
          Some deeds always leave a mark: the game adds their Legend by itself, beside your story&apos;s own two pairs. In
          the two scenes you may add more, like anywhere else.
        </li>
        <li>
          Dark skills need a warning on the cover: torture only in a story with the genre{" "}
          <span className={styles.code}>gore</span>, a curse only in one with <span className={styles.code}>evil</span>.
          Without it in <span className={styles.code}>$meta_genres</span> the story is refused. The list of skills says
          which need one.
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
