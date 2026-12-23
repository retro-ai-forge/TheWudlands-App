"use client";

import h from "@/app/styles/headings.module.css";
import g from "./page.module.css";
import styles from "./LegendHeroes.module.css";
import { LegendBars } from "@/app/main/welcome/character-preview/LegendBars";

// Your Legend on the Guide, as a player meets it (decided 2026-12-22, moved here from
// Origins): two invented heroes, each with the stats page's own Legend box (LegendBars,
// open) and a goal. What each name means and how it moves are for writers, in Creator
// Tools; here only that decisions steer it. Both heroes stand on the second word of four
// (legendStanding in app/lib/legend.ts: Trusted and Shadowed, a few months on the road)
// with the next one, Honored or Feared, as their goal. Each pair has points on one side
// only, and their sins match their stories (Wenna's Disgrace, Sedric's Favour).

const HEROES = [
  {
    name: "Wenna Thistledown",
    line: "Halfling · Herder",
    side: "honored",
    story:
      "Wenna left her goats on the hill to carry a fevered boy across the salt flats. Since then she has spared every bandit who begged, and the river villages send for her by name.",
    goal: "Honored",
    goalText:
      "A lord once threw her out of his hall for taking a thief's side. She means to sit at the king's table one day, without breaking a single promise on the way.",
    legend: { fame: 32, renown: 14, honor: 26, loyalty: 24, mercy: 43, courage: 21, purity: 9, wildkin: 18, disgrace: 7 },
  },
  {
    name: "Sedric Vael",
    line: "Human · Poisoner",
    side: "feared",
    story:
      "Sedric sold the guild that raised him for a seat at a vampire's table. Guards look away when he passes, and the desperate leave coin at his door with a name written beside it.",
    goal: "Feared",
    goalText:
      "He wants the vampire lords to call him kin, and every rival who laughed at the poisoner to learn his name too late.",
    legend: { renown: 8, favour: 13, infamy: 36, heresy: 12, shame: 15, treachery: 33, cruelty: 47, cowardice: 11, corruption: 28, despoiler: 10 },
  },
] as const;

export default function LegendHeroes() {
  return (
    <section id="legend" className={`${styles.legend} ${g.anchor}`}>
      <h2 className={h.section}>Your Legend</h2>
      {/* Two short teasers, each framed (decided 2026-12-22): what the Legend is, and that
          growing either way shapes how the world meets you. Side by side from 900px. */}
      <div className={styles.teasers}>
        <div className={styles.teaser}>
          <h3 className={`${h.sub} ${styles.teaserTitle}`}>Bound to your soul</h3>
          <p className={styles.teaserText}>
            The road remembers. Every deed is written into your Legend, bound to your hero&apos;s soul and kept with
            them: it goes into every story, read before you have said a word. Gifts from the
            stars you light may change.
          </p>
        </div>
        <div className={styles.teaser}>
          <h3 className={`${h.sub} ${styles.teaserTitle}`}>Honored or feared</h3>
          <p className={styles.teaserText}>
            Climb toward honor or learn the dark arts: both shape how the world meets you. The honored find open
            gates and allies, the feared see crowds part and the desperate bring their dark work and better wine.
          </p>
        </div>
      </div>
      <p className={`${g.body} ${styles.intro}`}>Two wanderers, as their hero page shows them:</p>

      <div className={styles.heroes}>
        {HEROES.map((hero) => (
          <article key={hero.name} className={`${styles.hero} ${styles[hero.side]}`}>
            <h3 className={`${h.sub} ${styles.name}`}>{hero.name}</h3>
            <p className={styles.line}>{hero.line}</p>
            <p className={styles.story}>{hero.story}</p>
            <div className={styles.sheet}>
              <LegendBars legend={hero.legend} startOpen />
            </div>
            <p className={styles.goal}>
              <strong className={styles.goalWord}>Next: {hero.goal}.</strong> {hero.goalText}
            </p>
          </article>
        ))}
      </div>
    </section>
  );
}
