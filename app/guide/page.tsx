"use client";

import { useEffect } from "react";
import Image from "next/image";
import Link from "next/link";
import { PageVersionTag } from "../main/PageVersionTag";
import styles from "./page.module.css";
import h from "@/app/styles/headings.module.css";
import fold from "@/app/styles/fold.module.css";
import GuideTable from "./GuideTable";
import StatusCountdown from "./StatusCountdown";
import { initialParagraph } from "@/app/lib/initialFont";
import LivingPicture from "../main/picture/LivingPicture";
import { FAME_PATHS, FAME_SIZE } from "./famePaths";
import { FAME_DOORS, FAME_FLARES } from "./fameLights";
import Embers from "@/app/main/embers/Embers";
import LegendHeroes from "./LegendHeroes";
import HeroFolds from "./HeroFolds";

// The Guide: the road, seen by an adventurer (strategy paper, "Page by page").
// At most 40 words per section, one picture per topic. The longer world texts
// live in Create > The World (/create/world). At the end the reference in two fold
// groups: Before the road (who a hero is at birth, HeroFolds) and Rules of the road.
// Origins was folded in here on 2026-12-22: its Legend became the two heroes after the
// map (LegendHeroes), its folds Before the road; what each Legend name means is for
// writers, in Creator Tools.

const CODE_URL = "https://github.com/retro-ai-forge/TheWudlands-App";
const SIDE = "(max-width: 899px) 100vw, 520px";

const SURVIVAL_ROWS = [
  { key: "Choices", value: "Every decision carries weight. The story remembers what you did — and what you chose not to." },
  { key: "Survival", value: "Hunger, thirst, cold, disease — push too hard and your hands will shake at the wrong moment." },
  { key: "Combat", value: "Not every fight is one you are meant to win. Knowing when to run is as valuable as knowing when to stand." },
  { key: "Shelter", value: "Between stories your hero lives at home. On the road, some places let you make camp and rest." },
  { key: "Retreat", value: (<>Every adventure has a way out. It may cost you something to reach it. Using the <span className={styles.code}>retreat</span> counts as a playthrough.</>) },
];

// Race and professions are in Before the road's folds.
const PARTY_ROWS = [
  { key: "Party", value: "Up to four adventurers. Set a marching order — the front takes threats, the rear gets taken first." },
  { key: "Equipment", value: "Soft carry limits. Exceed them and the weight tells — slower movement, quicker exhaustion." },
  { key: "Age & Time", value: "Every adventure adds one to four weeks to your life. Old age accumulates. Life potions exist — but nothing here is free." },
];

function Topic({
  src, alt, flip = false, priority = false, lead = false, width = 1024, height = 1024, tone, children,
}: {
  src: string;
  alt: string;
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
        <Image src={src} width={width} height={height} sizes={SIDE} priority={priority} alt={alt} className={styles.sectionImage} />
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
    <div className={`${styles.page} ${styles.sidesPage}`}>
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
        <Topic src="/images/theworld/the-world-adventures.jpg" alt="The Wudlands Adventures" flip>
          <h2 className={h.section}>A universe of tales</h2>
          <p className={styles.body}>
            Every story here has its own author and its own flavour: dark fantasy, court intrigue, a vampire&apos;s
            hunger, a crown long lost. Pick one and throw yourself in.
          </p>
        </Topic>

        <Topic src="/images/theworld/the-world-locked.jpg" alt="The Wudlands Locked Gates">
          <h2 className={h.section}>Locked gates</h2>
          <p className={styles.body}>
            Some stories open only after another one. Live through what lies before you, see it to its end without
            running, and the deeper roads open, one gate at a time.
          </p>
        </Topic>

        <Topic src="/images/theworld/the-world-awaits.jpg" alt="The Wudlands Await" flip>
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

        <Topic src="/images/theworld/the-world-eternal.jpg" alt="The Wudlands Eternal Record" tone="ash">
          <h2 className={h.section}>Legend follows you</h2>
          <p className={styles.body}>
            Fame, infamy and the people you met travel with you from story to story. Written in the eternal ledger
            and{" "}
            <Link href={CODE_URL} target="_blank" rel="noopener noreferrer" className={styles.externalLink}>open source</Link>,
            your legend can outlive any one server.
          </p>
        </Topic>

        <Topic src="/images/theworld/the-world-price.jpg" alt="The Wudlands Price of Play" flip tone="ash">
          <h2 className={h.section}>What it costs</h2>
          <p className={styles.body}>
            Some stories are free, some give you one free try. Others ask a small price for three runs, like a seat
            at the storyteller&apos;s fire. A run broken off by the platform comes back.
          </p>
        </Topic>

        <Topic
          src="/images/theworld/forged-together.jpg"
          alt="Builders of every folk haul chains, beams and stone to raise a bridge across a chasm"
          tone="ash"
        >
          <h2 className={h.section}>Forged together</h2>
          <p className={styles.body}>
            Some deeds need many hands: a bridge over the chasm, a ship for the sky, the old mines reopened. Only
            proven builders may carry such works into later stories.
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

        {/* In reading order for a phone: the first call, the rules with their
            fold-outs, the second call. On a wide screen the rules sit on the left
            and the two calls stack on the right. */}
        <div className={styles.closing}>
        <div className={`${styles.plain} ${styles.textCard} ${styles.toneCrimson} ${styles.closingSide} ${styles.closingSideTop}`}>
          <h2 className={h.section}>Not your ending?</h2>
          <p className={styles.body}>
            Write your own, and let other players live it. The editor is free, and once reviewed, your tale joins
            the Library.
          </p>
          <Link href="/create" className={styles.cta}>[ Write your own ]</Link>
        </div>

        <div className={`${styles.plain} ${styles.closingRules}`}>
          {/* Before the road, in the order soul creation asks it; then the road itself. */}
          <div className={`${styles.textCard} ${styles.toneCrimson} ${styles.rulesCard} ${styles.birthCard}`}>
            <div className={styles.birthPicture}>
              <Image
                src="/images/character/adventure-group.webp"
                alt="A sketch on parchment: an elf archer, a minotaur with a great axe on his shoulder and a small bearded wizard reading a map, among a lantern, a potion, a key, a compass, a dagger and an open book."
                width={600}
                height={600}
                sizes="(max-width: 699px) 100vw, 240px"
                className={styles.sectionImage}
              />
            </div>
            <div className={styles.birthText}>
              <h2 id="before-the-road" className={`${h.section} ${styles.anchor}`}>Before the road</h2>
              <p className={styles.body}>
                You are born with bare hands. Your blood marks you, and your hands learned a trade: one profession, or
                two or three for an older hero. A class is never given at birth: a story must notice you first.
              </p>
            </div>
          </div>

          <HeroFolds />

          <div className={`${styles.textCard} ${styles.toneCrimson} ${styles.rulesCard} ${styles.roadCard}`}>
            <h2 id="rules-of-the-road" className={`${h.section} ${styles.anchor}`}>Rules of the road</h2>
            <p className={styles.body}>
              Once you set out: the company at your side, hunger and blades, and what a story leaves on you. The rules
              are below, for when you want them.
            </p>
          </div>

          <details id="party" className={`${fold.fold} ${fold.crimson} ${styles.anchor}`}>
            <summary className={fold.summary}>Party, gear and age</summary>
            <div className={fold.body}>
              <GuideTable rows={PARTY_ROWS} />
            </div>
          </details>

          <details id="survival" className={`${fold.fold} ${fold.crimson} ${styles.anchor}`}>
            <summary className={fold.summary}>Survival and combat</summary>
            <div className={fold.body}>
              <GuideTable rows={SURVIVAL_ROWS} />
            </div>
          </details>

          <details id="story-effects" className={`${fold.fold} ${fold.crimson} ${styles.anchor}`}>
            <summary className={fold.summary}>Story effects</summary>
            <div className={fold.body}>
              <p className={styles.body}>
                Hunger, thirst, cold, blessings: they last while you are inside a story and fade when you leave it.
              </p>
            </div>
          </details>

          <details id="availability" className={`${fold.fold} ${fold.crimson} ${styles.anchor}`}>
            <summary className={fold.summary}>Availability</summary>
            <div className={fold.body}>
              <p className={styles.body}>
                A hero is <span className={styles.statusFree}>ready now</span> or busy for a while:{" "}
                <StatusCountdown status="crafting" initialSeconds={45} />,{" "}
                <StatusCountdown status="travelling" initialSeconds={280} showDays />,{" "}
                <StatusCountdown status="imprisoned" initialSeconds={576} showDays />. Busy heroes can&apos;t start
                a story until the countdown ends.
              </p>
            </div>
          </details>
        </div>

        <div className={`${styles.plain} ${styles.textCard} ${styles.toneCrimson} ${styles.closingSide} ${styles.closingSideBottom}`}>
          <h2 id="keep-your-heroes" className={h.section}>Keep your heroes</h2>
          <p className={styles.body}>
            A free login is kept while you visit within 30 days. A wallet keeps your heroes for good.
          </p>
          <Link href="/guide/wallet" className={styles.cta}>[ Keep your heroes ]</Link>
        </div>
        </div>

      </section>
      <PageVersionTag />
    </div>
  );
}
