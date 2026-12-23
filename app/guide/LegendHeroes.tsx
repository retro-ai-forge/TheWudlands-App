"use client";

import Image from "next/image";
import h from "@/app/styles/headings.module.css";
import g from "./page.module.css";
import styles from "./LegendHeroes.module.css";
import { LegendBars } from "@/app/main/welcome/character-preview/LegendBars";
import { initialParagraph } from "@/app/lib/initialFont";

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
      {/* One card (decided 2026-12-23; two framed teasers before): the Eternal Record's
          picture on the left - on top on a phone - and on the right, without headings, what
          the Legend is, opening with a large L, and that growing either way shapes how the
          world meets you. */}
      <div className={styles.card}>
        <div className={styles.picture}>
          <Image
            src="/images/theworld/the-world-eternal.jpg"
            alt="The Eternal Record: an open ledger - deeds on one page, reputation as the world reads it on the other - bound in glowing chains above a town at night, a cloaked wanderer looking up at it."
            width={1024}
            height={1024}
            sizes="(max-width: 699px) 100vw, 384px"
            className={styles.image}
          />
        </div>
        <div className={styles.cardText}>
          {/* The words open with "Legend" in the large initial, as Rules of the road and On
              the road do, so the heading is there for the outline only (2026-12-23). */}
          <h2 className={h.visuallyHidden}>Your Legend</h2>
          <p className={`${styles.teaserText} ${initialParagraph}`}>
            Legend is what the road remembers. Every deed is written into it, bound to your hero&apos;s soul and kept
            with them: it goes into every story, read before you have said a word. Gifts from the stars you light
            may change. Choose your path wisely.
          </p>
          <p className={styles.teaserText}>
            Climb toward honor or learn the dark arts: either way your Legend shapes how the world meets you. The
            honored find open gates and allies, the feared see crowds part and the desperate bring their dark work
            and better wine.
          </p>
        </div>
      </div>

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
