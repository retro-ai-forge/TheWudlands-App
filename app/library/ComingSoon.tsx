"use client";

import { useState } from "react";
import Image from "next/image";
import data from "./coming-soon.json";
import h from "@/app/styles/headings.module.css";
import styles from "./ComingSoon.module.css";
import cards from "./CoverMosaic.module.css";
import { CardBack, CoverMosaic, label, type Cover } from "./CoverMosaic";
import { LEGEND_PAIRS } from "@/app/lib/legend";

// "Coming soon" on the Library shelf: stories on their way, not playable yet
// (app/library/coming-soon.json), as covers that turn to their details
// (CoverMosaic.tsx): the whole blurb, the weeks as a glass tube and the party
// size as purple bubbles, the genres and a suggested packing list. Every visit
// shows three of them, picked at random, and "Your story here?": one row on a wide
// screen, two by two on a phone.

// Short names for the suggested gear (item family ids); others are their id in words.
const GEAR_NAMES: Record<string, string> = {
  glass_lantern: "Lantern",
  antidote_potion: "Antidote",
  healing_potion: "Healing potion",
  metal_spikes: "Spikes",
  signal_whistle: "Whistle",
};
const gearName = (id: string) => GEAR_NAMES[id] ?? label(id.replace(/_/g, " "));

const COVERS: Cover[] = data.stories.map((story) => ({
  id: story.id,
  title: story.title,
  status: "coming soon",
  ratio: story.height / story.width,
  picture: story.cover,
  // The first cover of a column is the page's largest picture: loaded at once.
  tile: (first) => (
    <>
      <Image
        src={story.cover}
        width={story.width}
        height={story.height}
        sizes="(max-width: 699px) 50vw, 200px"
        priority={first}
        alt=""
        className={cards.coverImg}
      />
      <span className={styles.stamp} aria-hidden="true">Coming soon</span>
    </>
  ),
  front: <Image src={story.cover} width={story.width} height={story.height} unoptimized alt="" className={cards.coverImg} />,
  back: () => (
    <CardBack
      cover={<Image src={story.cover} width={story.width} height={story.height} unoptimized alt="" className={cards.backCover} />}
      title={story.title}
      author={story.author}
      weeks={story.weeks}
      characters={story.characters}
      facts={[
        ...(story.scenes ? [["Scenes", story.scenes] as const] : []),
        // The party size is in the bubbles.
        ...story.facts.filter(([name]) => name !== "Characters").map(([name, value]) => [name, value] as const),
      ]}
      genres={story.genres}
      text={story.text}
      stamp="Coming soon"
    >
      {story.legend && story.legend.length > 0 && (
        <span className={styles.legend}>
          <span className={cards.factName}>Your Legend</span>{" "}
          {story.legend
            .map((first) => LEGEND_PAIRS.find(([a]) => a === first))
            .filter((pair): pair is [string, string] => !!pair)
            .map(([a, b]) => `${label(a)} / ${label(b)}`)
            .join(" · ")}
        </span>
      )}
      {story.gear && story.gear.length > 0 && (
        <span className={styles.pack}>
          <span className={cards.factName}>Pack for it</span>
          <span className={styles.gearList}>
            {story.gear.map((id) => (
              <span key={id} className={styles.gear}>
                {/* eslint-disable-next-line @next/next/no-img-element -- small item icons */}
                <img src={`/images/items/${id}_t1.png`} alt="" className={styles.gearIcon} />
                {gearName(id)}
              </span>
            ))}
          </span>
        </span>
      )}
    </CardBack>
  ),
}));

const SHOWN = 3;

/** Some of the covers, in random order. */
function pick(covers: Cover[], count: number): Cover[] {
  const rest = [...covers];
  return Array.from({ length: Math.min(count, rest.length) }, () => rest.splice(Math.floor(Math.random() * rest.length), 1)[0]);
}

export default function ComingSoon() {
  // Drawn once per visit. Safe without a server's copy to match: the shelf shows
  // this section only after its own request, in the browser.
  const [covers] = useState(() => pick(COVERS, SHOWN));
  return (
    <section className={styles.comingSoon} aria-labelledby="coming-soon-title">
      <h3 id="coming-soon-title" className={h.sub}>Coming soon</h3>
      <p className={styles.note}>
        Three of the {COVERS.length} stories on their way to the shelf, drawn anew on every visit. Tap a cover to turn it.
      </p>
      <CoverMosaic covers={covers} columns={SHOWN + 1} level />
    </section>
  );
}
