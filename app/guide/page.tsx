"use client";

import { useEffect } from "react";
import Image from "next/image";
import Link from "next/link";
import { PageVersionTag } from "../main/PageVersionTag";
import styles from "./page.module.css";
import h from "@/app/styles/headings.module.css";
import StatusCountdown from "./StatusCountdown";
import { initialParagraph } from "@/app/lib/initialFont";
import LivingPicture from "../main/picture/LivingPicture";
import { FAME_PATHS, FAME_SIZE } from "./famePaths";
import { FAME_DOORS, FAME_FLARES } from "./fameLights";
import Embers from "@/app/main/embers/Embers";
import LegendHeroes from "./LegendHeroes";
import HeroFolds from "./HeroFolds";
import SkyCard from "./SkyCard";

// The Guide: the road, seen by an adventurer (strategy paper, "Page by page").
// At most 40 words per section, one picture per topic. The longer world texts
// live in Create > The World (/create/world). At the end the reference: Rules of the road,
// one card, On the road's card, then the hero's folds (HeroFolds) (2026-12-23). Origins was
// folded into the Guide on 2026-12-22: its Legend became the two heroes after the map
// (LegendHeroes), its folds the hero's; what each Legend name means is for writers, in
// Creator Tools.

const SIDE = "(max-width: 899px) 100vw, 520px";

function Topic({
  src, alt, picture, flip = false, priority = false, lead = false, width = 1024, height = 1024, tone, children,
}: {
  src?: string;
  alt?: string;
  /** In place of the picture: a drawing of its own (the sky card's star map). */
  picture?: React.ReactNode;
  flip?: boolean;
  /** The first picture on the page: loaded at once, not lazily. */
  priority?: boolean;
  /** The first card, above the others: from a tablet's width its picture stands
   *  beside the text. */
  lead?: boolean;
  width?: number;
  height?: number;
  /** The card's colour by where it sits (good above, evil below): night blue
   *  without one, "ash" for the grey middle. */
  tone?: "ash";
  children: React.ReactNode;
}) {
  return (
    <div className={`${styles.topic} ${flip ? styles.topicFlip : ""} ${lead ? styles.opening : ""} ${tone === "ash" ? styles.toneAsh : ""}`}>
      <div className={styles.topicPicture}>
        {picture ?? <Image src={src!} width={width} height={height} sizes={SIDE} priority={priority} alt={alt ?? ""} className={styles.sectionImage} />}
      </div>
      <div className={styles.topicText}>{children}</div>
    </div>
  );
}

export default function Guide() {
  // A link to a fold (/guide#race, and old /guide/origins#race through the redirect)
  // opens it and scrolls to it.
  useEffect(() => {
    const id = decodeURIComponent(window.location.hash.slice(1));
    if (!id) return;
    const element = document.getElementById(id);
    if (!(element instanceof HTMLDetailsElement)) return;
    element.open = true;
    const timer = window.setTimeout(() => element.scrollIntoView({ behavior: "smooth", block: "start" }), 100);
    return () => window.clearTimeout(timer);
  }, []);

  return (
    <div className={`${styles.page} ${styles.sidesPage} ${styles.guidePage}`}>
      <Embers />
      <section className={`${styles.guidelines} ${styles.wide}`}>

        {/* The page's name for search engines and screen readers; everyone else
            reads it on the picture. */}
        <h1 className={h.visuallyHidden}>Guide</h1>

        <p className={`${styles.body} ${styles.intro} ${initialParagraph}`}>
          You are a wanderer in the Wudlands. This is the road as you will walk it: what waits for you, what it
          costs, and what follows you from story to story.
        </p>

        <Topic src="/images/guide/adventurer-guide.jpg" alt="The Adventurer's Guide" width={900} height={900} priority lead>
          <h2 id="know-the-road" className={`${h.section} ${h.opening}`}>Know the road</h2>
          <p className={styles.body}>
            There is no right side of the road. White knight or black, healer or necromancer: each is a hero worth
            playing. Your Legend keeps score; some doors open only to the kind, others only to the feared.
          </p>
        </Topic>

        {/* On a wide screen the topics become cards, three in a row. */}
        <div className={styles.cards}>
        <Topic src="/images/guide/the-world-adventures.jpg" alt="The Wudlands Adventures" flip>
          <h2 className={h.section}>A universe of tales</h2>
          <p className={styles.body}>
            Every story here has its own author and its own flavour: dark fantasy, court intrigue, a vampire&apos;s
            hunger, a crown long lost. Pick one and throw yourself in.
          </p>
        </Topic>

        <Topic src="/images/guide/the-world-locked.jpg" alt="The Wudlands Locked Gates">
          <h2 className={h.section}>Locked gates</h2>
          <p className={styles.body}>
            Some stories open only after another one. Live through what lies before you, see it to its end without
            running, and the deeper roads open, one gate at a time.
          </p>
        </Topic>

        <Topic src="/images/guide/the-world-awaits.jpg" alt="The Wudlands Await" flip>
          <h2 className={h.section}>Death is not the end</h2>
          <p className={styles.body}>
            You start <span className={styles.statusAlive}>alive</span>, but may end up{" "}
            <span className={styles.statusDead}>dead</span>, a <span className={styles.statusVampire}>vampire</span>,{" "}
            <span className={styles.statusSoulless}>soulless</span>, <span className={styles.statusMagicless}>magicless</span>,{" "}
            <span className={styles.statusCursed}>cursed</span>, <span className={styles.statusPetrified}>petrified</span> or{" "}
            <span className={styles.statusIncorporal}>incorporeal</span>. Each changes which roads open to you, until a
            later story lifts it.
          </p>
        </Topic>

        {/* Stars you light (decided 2026-12-23; was "Legend follows you", which the Legend
            below says again): the sky of souls, one of its discs turning in place of a picture. */}
        <Topic picture={<SkyCard />} tone="ash">
          <h2 className={h.section}>Stars you light</h2>
          <p className={styles.body}>
            Every story you live lights a star in your sky: gold for a triumph, silver if you lived through it,
            red if you fell. Fill a constellation with gold and a gift awaits you.
          </p>
        </Topic>

        <Topic src="/images/guide/the-world-price.jpg" alt="The Wudlands Price of Play" flip tone="ash">
          <h2 className={h.section}>What it costs</h2>
          <p className={styles.body}>
            Some stories are free, some give you one free try. Others ask a small price for three runs, like a seat
            at the storyteller&apos;s fire: walk them within a year, or they fade. A run broken off by the platform
            comes back.
          </p>
        </Topic>

        {/* Forged together: shared works, and the time work takes - a busy hero's countdowns
            (moved here from On the road, 2026-12-23). */}
        <Topic
          src="/images/guide/forged-together.jpg"
          alt="Builders of every folk haul chains, beams and stone to raise a bridge across a chasm"
          tone="ash"
        >
          <h2 className={h.section}>Forged together</h2>
          <p className={styles.body}>
            Some deeds, like a bridge over the chasm, need many hands, and all take time:{" "}
            <StatusCountdown status="crafting" initialSeconds={45} /> and{" "}
            <StatusCountdown status="travelling" initialSeconds={280} showDays />. A busy hero starts no story till
            it ends.
          </p>
        </Topic>

        </div>

        {/* The map lives, as the World page's Minne map: a spark travels its
            paths, now and then a door lights up, and Vorlis's hands flare purple. */}
        <div className={styles.bleed}>
          <LivingPicture
            src="/images/guide/fame.jpg"
            width={FAME_SIZE.width}
            height={FAME_SIZE.height}
            sizes="100vw"
            alt="Famous and infamous names written on a wall, some in gold and some in blood."
            imageClassName={styles.sectionImage}
            paths={FAME_PATHS}
            doors={FAME_DOORS}
            flares={FAME_FLARES}
          />
        </div>

        {/* Below the wall of names, two of them up close: a player's view of the Legend. */}
        <LegendHeroes />

        {/* Rules of the road's card (Keep your heroes closes it), the hero's fold-outs - what
            you chose at birth - then On the road's card: from 900px all across the page. */}
        <div className={styles.closing}>

          {/* Rules of the road, one card (decided 2026-12-23, Before the road and Rules of the
              road were two): what you choose at birth, the weeks of a year, how to keep your heroes. From 900px
              across the whole width; the hero's folds under it, then On the road. */}
          <div id="before-the-road" className={`${styles.textCard} ${styles.toneCrimson} ${styles.birthCard} ${styles.closingRulesCard} ${styles.anchor}`}>
            <div className={styles.birthPicture}>
              <Image
                src="/images/guide/adventure-group.webp"
                alt="A sketch on parchment: an elf archer, a minotaur with a great axe on his shoulder and a small bearded wizard reading a map, among a lantern, a potion, a key, a compass, a dagger and an open book."
                width={600}
                height={600}
                sizes="(max-width: 699px) 100vw, (max-width: 899px) 240px, 384px"
                className={styles.sectionImage}
              />
            </div>
            <div className={styles.birthText}>
              {/* The words open with "Rules of the road" in the large initial, as On the road's
                  card, so the heading is there for the outline only (2026-12-23). */}
              <h2 id="rules-of-the-road" className={`${h.visuallyHidden} ${styles.anchor}`}>Rules of the road</h2>
              <p className={`${styles.body} ${initialParagraph}`}>
                Rules of the road begin at birth: you choose race and gender, age, the trades your hands learned,
                body and soul, a birth sign. Then you set out with bare hands, and a class waits until a story
                notices you.
              </p>
              <p className={styles.body}>
                A hero has 52 adventure weeks a year. Each story takes one to four of them and ages the hero as much;
                with none left, they wait for their next year.
              </p>
              {/* Keep your heroes was a card of its own beside the folds (until 2026-12-23). */}
              <p id="keep-your-heroes" className={`${styles.body} ${styles.anchor}`}>
                <strong>Make it eternal.</strong> What is magic will stay with you for eternity, written into the
                ledger; the rest fades. Mundane gear is for the road: spend it. Whatever lies untouched for a year is
                forgotten, a free login&apos;s heroes after 30 days. Bind your heroes to a wallet to keep them.
              </p>
              <Link href="/guide/wallet" className={styles.cta}>[ Keep your heroes ]</Link>
            </div>
          </div>

        <div className={`${styles.plain} ${styles.closingRules}`}>
          <HeroFolds />
        </div>

          {/* On the road, a card of its own, last on the page under the hero's folds (decided
              2026-12-23; Party, gear and age, Fights and the way out and the rules card's
              hunger and countdowns were three folds): the words on the left, the party's rear
              taken first on the right; "Not your ending?" closes the Guide. The weeks and age
              are in the rules card; choices are the whole Guide's. */}
          <div id="on-the-road" className={`${styles.textCard} ${styles.toneCrimson} ${styles.roadCard} ${styles.anchor}`}>
            <div className={styles.roadPicture}>
              <Image
                src="/images/guide/on-the-road.webp"
                alt="An ink drawing: a warrior with sword and shield leads an archer and a wizard down a forest path; behind them a hairy hand reaches out of a hollow tree and snatches the dwarf at the rear by his pack."
                width={600}
                height={600}
                sizes="(max-width: 699px) 100vw, (max-width: 899px) 240px, 384px"
                className={styles.sectionImage}
              />
            </div>
            <div className={styles.roadText}>
              {/* The words open with "On the road" in the large initial, so the heading is
                  there for the outline only. Party, gear, survival and fights are one
                  paragraph, Not your ending? its own; Busy went to the Forged together card
                  (2026-12-23). */}
              <h2 className={h.visuallyHidden}>On the road</h2>
              <p className={`${styles.body} ${initialParagraph}`}>
                On the road you travel up to four together, in marching order: the front takes the threats, the
                rear is taken first. Carry too much and you slow down and tire sooner. Hunger, thirst and cold
                follow you through a story and fade when you leave it. Not every fight is meant to be won: every
                adventure has a way out but leaves a mark on you, and taking the{" "}
                <span className={styles.code}>retreat</span> counts as a playthrough.
              </p>
              {/* Not your ending? Was a card of its own beside the rules (until 2026-12-23). */}
              <p className={styles.body}>
                <strong>Not your ending?</strong> Write your own, and let other players live it. The editor is
                free, and once reviewed, your tale joins the Library.
              </p>
              <Link href="/create" className={styles.cta}>[ Write your own ]</Link>
            </div>
          </div>
        </div>

      </section>
      <PageVersionTag />
    </div>
  );
}
