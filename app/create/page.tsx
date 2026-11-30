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
      <section className={styles.guidelines} style={{ maxWidth: "800px" }}>
        <h1 className={h.pageTitle}>Make them remember</h1>

        <RotatingLine lines={TAGLINES} className={styles.lead} />
        <p className={`${styles.body} ${styles.welcome} ${initialParagraph}`}>
          Welcome, storyteller. You build the world, its dangers and its choices; real players
          step inside with their own characters.
        </p>

        <div className={styles.imageFrame}>
          <Image
            src="/images/create/share-writers-80percent.jpg"
            width={800}
            height={800}
            sizes="(max-width: 860px) 100vw, 860px"
            priority
            alt="Revenue share: 80% goes to writers and creators, 20% covers admin and platform costs."
            className={styles.sectionImage}
          />
        </div>

        <div style={{ marginBottom: "1.5rem", padding: "1rem 1.25rem", background: "var(--bg-noble)", border: "1px solid var(--c-muted)" }}>
          <p className={styles.body} style={{ margin: 0 }}>
            <strong>80% is yours.</strong> Every time a wanderer pays to enter your story, 80% goes to your wallet while
            you write the next one. The other 20% keeps the Wudlands running.
          </p>
        </div>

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

        <div className={styles.imageFrame}>
          <Image
            src="/images/create/createstory.jpg"
            width={1000}
            height={667}
            sizes="(max-width: 860px) 100vw, 860px"
            alt="A magic book with a glowing red cover, open to a page with a quill pen poised above it. The text reads: 'Create your own story in the Wudlands.'"
            className={styles.sectionImage}
          />
        </div>

        <h2 className={h.section}>Remember</h2>
        <p className={styles.body}>
          The battered paperback gamebooks, read with one finger between the pages, just in case? One page opened the
          door, another made you run. Or the nights you led friends through a dungeon of your own making? Here every
          choice you write becomes a fork in the road.
        </p>

        <DungeonMap />

        <h2 className={h.section}>No way back</h2>
        <p className={styles.body}>
          No finger between the pages this time. Decisions are fatal, and it is futile to hope you will always make the
          right one. Every ending stays with the characters who reach it, along with the name they make for themselves.
          A kindness, a betrayal, sometimes death itself follows them into the next story.
        </p>

        <h2 className={h.section}>The world behind your stories</h2>
        <div className={styles.worldCards}>
          {WORLD_CARDS.map((c) => (
            <Link key={c.href} href={c.href} className={styles.worldCard}>
              <span className={styles.worldCardTitle}>{c.title}</span>
              <span className={styles.worldCardLine}>{c.line}</span>
            </Link>
          ))}
        </div>

        <HelpCard />
      </section>
      <PageVersionTag />
    </div>
  );
}
