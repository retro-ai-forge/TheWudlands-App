"use client";

import Link from "next/link";
import Image from "next/image";
import { PageVersionTag } from "../main/PageVersionTag";
import styles from "./page.module.css";
import h from "@/app/styles/headings.module.css";
import PcOnlyLink from "./PcOnlyLink";
import DungeonMap from "./DungeonMap";
import HelpCard from "./HelpCard";
import RotatingLine from "./RotatingLine";
import { initialParagraph } from "@/app/lib/initialFont";

// Create (strategy paper, step 5): a welcome for new authors, the 80% share, then
// the way into the tutorial and the tools. The long world texts live in /create/world.
// Phone first, in reading order; from 900px the page widens like the Guide and the
// parts lie side by side (page.module.css "The Create page on a wide screen").
// The line under the headline, one after another (RotatingLine); the first is
// the one search engines and readers without JavaScript see.
const TAGLINES = [
  "Stories that change the characters who live them.",
  "Your words leave scars.",
  "Let them fall in love. Then make them choose.",
  "Write what they can't undo.",
  "Desire is a door. You decide what waits behind it.",
  "Every choice has a price. You set it.",
  "Write the kiss they won't forget.",
  "Forge the world they bleed in.",
  "Some hearts are worth the risk. Make them earn it.",
  "Author of their legend.",
  "Longing, temptation, a promise in the dark.",
  "Give them hope. Then take it away.",
  "Lead them in. Decide who walks out.",
  "Every hero has a breaking point. Find it.",
  "Mercy is optional.",
  "Some doors should stay closed. You hold the key.",
]

// In the order of the World page itself.
const WORLD_CARDS = [
  { href: "/create/world#legends", title: "The Wud Legends", line: "Gavun of Wud and his company." },
  { href: "/create/world#inspirations", title: "Where it comes from", line: "The books and games the Wudlands grew from." },
  { href: "/create/world#minne", title: "Minne", line: "Love, admiration and fame in the Wudlands." },
  { href: "/create/world#ancient", title: "The Ancient Background", line: "Twenty chapters of history every story can lean on." },
];

export default function Create() {
  return (
    <div className={styles.page}>
      <section className={`${styles.guidelines} ${styles.createWide}`}>
        <h1 className={h.pageTitle}>Make them remember</h1>

        <RotatingLine lines={TAGLINES} className={styles.lead} />

        {/* On a wide screen one card: the share picture left, the welcome and the
            80% right. */}
        <div className={styles.opening}>
          <p className={`${styles.body} ${styles.welcome} ${initialParagraph}`}>
            Welcome, storyteller. You build the world, its dangers and its choices; real players
            step inside with their own characters.
          </p>

          <div className={`${styles.imageFrame} ${styles.openingPicture}`}>
            <Image
              src="/images/create/share-writers-80percent.jpg"
              width={800}
              height={800}
              sizes="(max-width: 899px) 100vw, 520px"
              priority
              alt="Revenue share: 80% goes to writers and creators, 20% covers admin and platform costs."
              className={styles.sectionImage}
            />
          </div>

          <div className={styles.share}>
            <p className={styles.body}>
              <strong>80% is yours.</strong> Every time a wanderer pays to enter your story, 80% goes to your wallet while
              you write the next one. The other 20% keeps the Wudlands running.
            </p>
          </div>
        </div>

        <div className={styles.topic}>
          <div className={styles.topicText}>
            <h2 className={h.section}>Go deeper</h2>
            <p className={styles.body}>
              No programming needed, only a computer: the tutorial takes you from the starter story to your first test run
              in about ten minutes.
            </p>
            <div className={styles.ctaRow}>
              <PcOnlyLink href="/create/tutorial" what="tutorial" className={styles.editorCta}>
                Tutorial
              </PcOnlyLink>
              <Link href="/create/tools" className={styles.editorCta}>
                Creator Tools
              </Link>
            </div>
          </div>

          <div className={`${styles.imageFrame} ${styles.topicPicture}`}>
            <Image
              src="/images/create/createstory.jpg"
              width={1000}
              height={667}
              sizes="(max-width: 899px) 100vw, 640px"
              alt="A magic book with a glowing red cover, open to a page with a quill pen poised above it. The text reads: 'Create your own story in the Wudlands.'"
              className={styles.sectionImage}
            />
          </div>
        </div>

        {/* On a wide screen the dungeon map on the left, both texts beside it. */}
        <div className={styles.remember}>
          <div className={styles.rememberText}>
            <h2 className={h.section}>Remember</h2>
            <p className={styles.body}>
              The battered paperback gamebooks, read with one finger between the pages, just in case? One page opened the
              door, another made you run. Or the nights you led friends through a dungeon of your own making? Here every
              choice you write becomes a fork in the road.
            </p>
          </div>

          <div className={styles.rememberMap}>
            <DungeonMap />
          </div>

          <div className={styles.rememberMore}>
            <h2 className={h.section}>No way back</h2>
            <p className={styles.body}>
              No finger between the pages this time. Decisions are fatal, and it is futile to hope you will always make the
              right one. Every ending stays with the characters who reach it, along with the name they make for themselves.
              A kindness, a betrayal, sometimes death itself follows them into the next story.
            </p>
          </div>
        </div>

        {/* Honored above feared at every width: the tower above, the pit below, each
            text before its picture on a phone and beside it on a wide screen. The
            pictures' floors and circles aren't game values (decided 2026-12-04). */}
        <div className={styles.paths}>
          <div className={styles.pathText}>
            <h2 id="honored-or-feared" className={h.section}>Honored or feared</h2>
            <p className={styles.body}>
              Every choice that moves a hero&apos;s Legend is a valid choice, in either direction. Mercy or cruelty,
              loyalty or treachery: each forms the character who makes it. Never write the dark road as the wrong answer.
            </p>
            <p className={styles.body}>
              <strong className={styles.honored}>Honored.</strong> Fame, honor, loyalty, mercy, courage and the other bright
              values. Kept oaths and spared foes raise them, and the world answers with trust, open doors and allies.
            </p>
          </div>

          <div className={styles.pathPicture}>
            <Image
              src="/images/create/honored-lvl.jpg"
              width={600}
              height={900}
              sizes="(max-width: 649px) 100vw, (max-width: 899px) 600px, 500px"
              alt="A tower of nine floors grown round an oak, rising into the sunset: Kindness, Generosity, Courage, Mercy, Justice, Wisdom, Unity, Renown, and a crown of light at the top, Legend."
              className={styles.sectionImage}
            />
          </div>

          <div className={styles.pathText}>
            <p className={styles.body}>
              <strong className={styles.feared}>Feared.</strong> Infamy, cruelty, treachery, heresy, corruption and the other
              dark values. Broken oaths and blood on the hands raise them. Doors close, but the desperate come looking, and
              dark rites open.
            </p>
            <div className={styles.favour}>
              <p className={styles.body}>
                <strong>Say which side you favour.</strong> If your story rewards the honored or the feared, say so plainly in
                its description, the teaser players read in the Library, so nobody walks in blind. A story open to both
                needs no word.
              </p>
            </div>
            <p className={styles.note}>
              The tower&apos;s floors and the pit&apos;s circles are pictures, not values a story can set. The game counts ten
              Legend pairs, each in five levels from whispered to legendary:{" "}
              <Link href="/create/tools?section=storyimpact" className={styles.inlineLink}>Your Legend</Link>.
            </p>
          </div>

          <div className={styles.pathPicture}>
            <Image
              src="/images/create/feared-lvl.jpg"
              width={600}
              height={900}
              sizes="(max-width: 649px) 100vw, (max-width: 899px) 600px, 500px"
              alt="A pit of nine circles dug beneath a moonlit wood: Limbo, Lust, Gluttony, Greed, Wrath, Heresy, Violence, Fraud, and frozen at the bottom, Treachery."
              className={styles.sectionImage}
            />
          </div>
        </div>

        <h2 className={h.section}>The world behind your stories</h2>
        <div className={styles.worldCards}>
          {WORLD_CARDS.map((c) => (
            <Link key={c.href} href={c.href} className={styles.worldCard}>
              <span className={styles.worldCardTitle}>{c.title}</span>
              <span className={styles.worldCardLine}>{c.line}</span>
            </Link>
          ))}
        </div>

        <div className={styles.closingHelp}>
          <HelpCard />
        </div>
      </section>
      <PageVersionTag />
    </div>
  );
}
