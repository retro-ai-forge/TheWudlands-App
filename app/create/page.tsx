"use client";

import Link from "next/link";
import Image from "next/image";
import { PageVersionTag } from "../main/PageVersionTag";
import styles from "./page.module.css";
import h from "@/app/styles/headings.module.css";
import PcOnlyLink from "./PcOnlyLink";
import DungeonMap from "./DungeonMap";
import HelpCard from "./HelpCard";
import StoryTags from "./StoryTags";
import RotatingLine from "./RotatingLine";
import { initialParagraph } from "@/app/lib/initialFont";
import Embers from "@/app/main/embers/Embers";

// Create (strategy paper, step 5): a welcome for new authors, the 80% share, then
// the way into the tutorial and the tools. The long world texts live in /create/world.
// Phone first, in reading order; from 900px the page widens like the Guide and its
// cards stand two side by side (page.module.css "The Create page as cards").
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

// In the order of the World page itself (the Wud Legends and where the world comes
// from are on this page since 2026-12-23).
const WORLD_CARDS = [
  { href: "/create/world#minne", title: "Minne", line: "Love, admiration and the reaching." },
  { href: "/create/world#favour", title: "Fame and favour", line: "A name that arrives before you do." },
  { href: "/create/world#ancient", title: "The Ancient Background", line: "Twenty chapters of history every story can lean on." },
];

// Where it comes from (moved from the World page 2026-12-23): Gavun of Wud and his
// company, and the books and games the Wudlands grew from.
const LEGENDS = [
  { href: "https://gavunwud.com", src: "/images/create/gavun-wud-black.png", alt: "Gavun the Wud", name: "Gavun of Wud" },
  { href: "https://x.com/gavunwud", src: "/images/create/gavun-slayer-of-polkadut.jpg", alt: "Dark Lord of Polkadut", name: "Slayer of Polkadut" },
  { href: "https://linktr.ee/gavunwud", src: "/images/create/gavun-beyr-slayr.jpg", alt: "The Beyr Slayr", name: "The Beyr Slayr" },
  { href: "https://www.youtube.com/@gavunwud", src: "/images/create/gavun-warlord-of-the-wud.jpg", alt: "Warlord of the Wud", name: "Warlord of the Wud" },
];

const INSPIRATIONS = [
  { href: "https://www.fightingfantasy.com/", name: "Fighting Fantasy" },
  { href: "https://boardgamegeek.com/boardgame/199723/ultraquest-gold-ruhm-und-ehre", name: "UltraQuest" },
  { href: "https://www.projectaon.org/en/Main/Home", name: "Lone Wolf Saga" },
  { href: "https://vanrydergames.com/collections/gna", name: "Graphic Novel Adventures" },
  { href: "https://www.everquest.com/home", name: "EverQuest" },
  { href: "https://goodman-games.com/dungeon-crawl-classics-rpg/", name: "Dungeon Crawl Classics" },
  { href: "https://en.wikipedia.org/wiki/Steve_Jackson_(British_game_designer)", name: "Steve Jackson" },
  { href: "https://en.wikipedia.org/wiki/Ian_Livingstone", name: "Ian Livingstone" },
  { href: "https://gavunwud.com", name: "the GAVUN WUD meme" },
];

export default function Create() {
  return (
    <div className={`${styles.page} ${styles.sidesPage} ${styles.createPage}`}>
      <Embers />
      <section className={`${styles.guidelines} ${styles.createWide}`}>
        <h1 className={h.pageTitle}>Make them remember</h1>

        <RotatingLine lines={TAGLINES} className={styles.lead} />

        {/* As the Guide opens: the first words alone, centred, then one card - the
            artists' picture left from 900px, the 80% and the way in right of it. */}
        <p className={`${styles.body} ${styles.welcome} ${initialParagraph}`}>
          Welcome, storyteller.<br className={styles.phoneBreak} /> You build the world; real players walk in with their own heroes. Some will love you,
          some will curse you, some remember.
        </p>

        <div className={`${styles.card} ${styles.opening}`}>
          <Image
            src="/images/create/share-writers-80percent.jpg"
            width={800}
            height={800}
            sizes="(max-width: 899px) 100vw, 520px"
            priority
            alt="Call for artists and writers: 80% goes to writers and creators, 20% covers admin and platform costs."
            className={styles.sectionImage}
          />
          <div className={`${styles.cardText} ${styles.openingText}`}>
            <h2 className={`${h.section} ${h.opening}`}>80% is yours</h2>
            <p className={styles.body}>
              When a wanderer pays to enter your story, 80% goes to your wallet. The other 20% keeps the Wudlands
              running.
            </p>
            <p className={styles.body}>
              Get started by doing the tutorials: short quests that teach you the story editor, each lighting a star
              in your own sky.
            </p>
            {/* The first way in, on the first screen: the tutorial. The Creator Tools have
                the section after this card. */}
            <div className={styles.openingButtons}>
              <PcOnlyLink href="/create/tutorial" what="tutorial" className={`${styles.bracketCta} ${styles.bigCta}`}>
                {/* Step 1: the tutorials first, the Creator Tools after them. */}
                <span className={styles.stepBadge}>
                  <span className={h.visuallyHidden}>Step </span>1
                </span>
                [ Tutorial ]
              </PcOnlyLink>
            </div>
          </div>
        </div>

        {/* Where it comes from, after the 80% card (moved from the World page 2026-12-23):
            the Wud Legends where a picture would be - on top on a phone, from 900px on the
            right of the words, the other way round from the 80% card. */}
        <div className={`${styles.card} ${styles.opening} ${styles.openingFlip}`}>
          <section id="legends" className={`${styles.wudSection} ${styles.anchor}`} aria-label="The Wud Legends">
            <p className={styles.wudTitle}>— The Wud Legends —</p>
            <div className={styles.wudGrid}>
              {LEGENDS.map((l) => (
                <Link key={l.href} href={l.href} target="_blank" rel="noopener noreferrer" className={styles.wudCard}>
                  <Image src={l.src} alt={l.alt} width={80} height={80} className={styles.wudIcon} />
                  <span className={styles.wudName}>{l.name}</span>
                </Link>
              ))}
            </div>
          </section>
          <div className={`${styles.cardText} ${styles.openingText}`}>
            <h2 id="inspirations" className={`${h.section} ${h.opening} ${styles.anchor}`}>Where it comes from</h2>
            <p className={styles.body}>
              The Wudlands grew from the old choice-based books and games:{" "}
              {INSPIRATIONS.map((i, n) => (
                <span key={i.href + i.name}>
                  <Link href={i.href} target="_blank" rel="noopener noreferrer" className={styles.inlineLink}>{i.name}</Link>
                  {n < INSPIRATIONS.length - 2 ? ", " : n === INSPIRATIONS.length - 2 ? " and " : "."}
                </span>
              ))}
            </p>
          </div>
        </div>

        {/* Three cards: Go deeper, Remember, No way back - in a row from 1100px. */}
        <div className={styles.trio}>
          <div className={`${styles.card} ${styles.trioDeeper}`}>
            <Image
              src="/images/create/tavern.jpg"
              width={1000}
              height={667}
              sizes="(max-width: 899px) 100vw, (max-width: 1099px) 520px, 420px"
              alt="A herald with a trumpet and a scroll calls out in a crowded tavern, where an elf, a red-haired dwarf, a bard, a wizard and other adventurers sit over a map, cards and tankards."
              className={styles.sectionImage}
            />
            <div className={styles.cardText}>
              <h2 className={h.section}>Go deeper</h2>
              <p className={styles.body}>
                No programming needed, only a computer: the tutorial takes you from the starter story to your first test
                run in about ten minutes. Then the Creator Tools hold the rest: the rules, the pictures and the Legend
                your story can move.
              </p>
            </div>
          </div>

          <div className={`${styles.card} ${styles.trioRemember}`}>
            <Image
              src="/images/create/wikings.jpg"
              width={1000}
              height={667}
              sizes="(max-width: 899px) 100vw, (max-width: 1099px) 520px, 420px"
              alt="Three Vikings in horned helmets haul firewood across the snow at sunset, a sled of barrels drawn by dogs behind them."
              className={styles.sectionImage}
            />
            <div className={styles.cardText}>
              <h2 className={h.section}>Remember</h2>
              <p className={styles.body}>
                The battered paperback gamebooks, read with one finger between the pages, just in case? Or the nights
                you led friends through a dungeon of your own making? Here every choice you write becomes a fork in the
                road they walk.
              </p>
            </div>
          </div>

          <div className={`${styles.card} ${styles.trioBack}`}>
            <Image
              src="/images/create/ship.jpg"
              width={1000}
              height={667}
              sizes="(max-width: 899px) 100vw, (max-width: 1099px) 520px, 420px"
              alt="A black-sailed ship fights a storm toward a rocky coast, where a watchtower stands above a path up the cliff."
              className={styles.sectionImage}
            />
            <div className={styles.cardText}>
              <h2 className={h.section}>No way back</h2>
              <p className={styles.body}>
                No finger between the pages this time. Decisions are fatal, and no one always chooses right. Every ending
                stays with the characters who reach it: a kindness, a betrayal, sometimes death itself follows them into
                the next story.
              </p>
            </div>
          </div>
        </div>

        {/* On the page above the cards; in a card of its own where they stand in one
            column (below 900px, .sidesIntro). */}
        <div className={styles.sidesIntro}>
          <h2 id="honored-or-feared" className={h.section}>Honored or feared</h2>
          <p className={`${styles.body} ${styles.reading}`}>
            Every choice that moves a hero&apos;s{" "}
            <Link href="/create/tools?section=storyimpact" className={styles.inlineLink}>Legend</Link> is a valid choice,
            in either direction. Mercy or cruelty, loyalty or treachery: each forms the character who makes it. Never write
            the dark road as the wrong answer.
          </p>
        </div>

        {/* The tower, the choice and the pit: three cards in a row from 1100px (the
            book cropped square like the other two); 900-1099px the tower beside the pit,
            the choice across under them. */}
        <div className={styles.sides}>
          <div className={`${styles.card} ${styles.sideHonored}`}>
            <Image
              src="/images/create/honored-lvl.jpg"
              width={1024}
              height={1024}
              sizes="(max-width: 899px) 100vw, (max-width: 1099px) 520px, 420px"
              alt="A tower of ten floors grown round an oak, rising into the sunset: Wildkin, Purity, Favour, Courage, Mercy, Loyalty, Honor, Faith, Renown, and a beacon at the top, Fame."
              className={styles.sectionImage}
            />
            <div className={styles.cardText}>
              <p className={styles.body}>
                <strong className={styles.honored}>Honored.</strong> Fame, renown, faith, honor, loyalty, mercy, courage,
                favour, purity and wildkin: the bright side of every pair. Kept oaths and spared foes raise them, and the
                world answers with trust, open doors and allies.
              </p>
            </div>
          </div>

          <div className={`${styles.card} ${styles.sideChoice}`}>
            <Image
              src="/images/create/createstory.jpg"
              width={1000}
              height={667}
              sizes="(max-width: 899px) 100vw, (max-width: 1099px) 520px, 420px"
              alt="The choice: a white lady of light and a black wizard of shadow above an open book of glowing roads, heroes walking the paths between castles, ruins, standing stones and a goblin cave."
              className={styles.sectionImage}
            />
            <div className={styles.cardText}>
              <p className={styles.body}>
                <strong>Say which side you favour.</strong> If your story rewards the honored or the feared, say so plainly
                in its description, the teaser players read in the Library, so nobody walks in blind. A story open to both
                needs no word.
              </p>
            </div>
          </div>

          <div className={`${styles.card} ${styles.sideFeared}`}>
            <Image
              src="/images/create/feared-lvl.jpg"
              width={1024}
              height={1024}
              sizes="(max-width: 899px) 100vw, (max-width: 1099px) 520px, 420px"
              alt="A pit of ten circles dug beneath a moonlit wood: Despoiler, Corruption, Disgrace, Cowardice, Cruelty, Treachery, Shame, Heresy, Obscurity, and frozen at the bottom, Infamy."
              className={styles.sectionImage}
            />
            <div className={styles.cardText}>
              <p className={styles.body}>
                <strong className={styles.feared}>Feared.</strong> Infamy, obscurity, heresy, shame, treachery, cruelty,
                cowardice, disgrace, corruption and despoiler: the dark side of every pair. Betrayals and blood raise them.
                Doors close, but the desperate come looking, and dark rites open.
              </p>
            </div>
          </div>
        </div>

        {/* Story Tags, the genres a story may name (moved from the Library 2026-12-23),
            before the Creator Tools. */}
        <StoryTags />

        {/* Creator Tools, a section of its own (decided 2026-12-22), after Honored or feared
            and before the dungeon map (moved there 2026-12-23; first after the 80% card, then
            after the three cards): the Wudlands Engine's picture (only here, not on Creator
            Tools), what the tools hold, and a large way in - from 900px the picture on the
            right, the other way round from the 80% card. Low on the page, so crimson. */}
        <div className={`${styles.card} ${styles.opening} ${styles.openingFlip} ${styles.cardCrimson}`}>
          <Image
            src="/images/create/wudland-engine.jpg"
            width={1024}
            height={1024}
            sizes="(max-width: 899px) 100vw, 520px"
            alt="The Wudlands Engine: a harbour city above the engine's glowing core, and beside its name a story map of linked scenes."
            className={styles.sectionImage}
          />
          <div className={`${styles.cardText} ${styles.openingText}`}>
            <h2 id="creator-tools" className={`${h.section} ${h.opening}`}>Creator Tools</h2>
            <p className={styles.body}>
              Finished the tutorials? Here waits all the knowledge behind them, everything the Wudlands engine runs
              on: the story rules, pictures and their sizes, the Legend your story can move, people who return from
              earlier tales, skill checks, and the Handbook, level by level.
            </p>
            <Link href="/create/tools" className={`${styles.bracketCta} ${styles.bracketCtaLit} ${styles.bigCta}`}>
              {/* Step 2: after the tutorials. */}
              <span className={styles.stepBadge}>
                <span className={h.visuallyHidden}>Step </span>2
              </span>
              [ Creator Tools ]
            </Link>
          </div>
        </div>

        {/* The dungeon map after the choice: the roads a story may take. */}
        <div className={styles.dungeon}>
          <DungeonMap />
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
