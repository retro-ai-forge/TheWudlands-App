"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import Image from "next/image";
import Link from "next/link";
import data from "./coming-soon.json";
import styles from "./ComingSoon.module.css";
import { CharDots, DurationTube } from "./StoryMarks";
import { LEGEND_PAIRS } from "@/app/lib/legend";

// "Coming soon" on the Library shelf: stories on their way, not playable yet
// (app/library/coming-soon.json). A mosaic - every cover at full column width
// and its own height, no gaps - two columns on a phone, three when wider. A tap
// turns a cover to its details; turning another turns the last one back. Each
// column ends in a "Your story here?" tile that fills it to the longest one, so
// the mosaic ends level.
// A tap opens the cover in the middle of the screen (as wide as the phone, at
// most 600 px, and never taller than the screen), turning to its back on the
// way: the whole blurb, the weeks as a glass tube and the party size as purple
// bubbles, larger genre tags and a suggested packing list. The opened card uses
// the original cover files (600 px wide) - Next's re-encoded copies are picked
// by width and looked soft at this size. It stays there while the page scrolls; tapping it, its cover again
// or Escape closes it, tapping another cover opens that one instead.

type Story = (typeof data.stories)[number];

const label = (id: string) => id.charAt(0).toUpperCase() + id.slice(1);

// Short names for the suggested gear (item family ids); others are their id in words.
const GEAR_NAMES: Record<string, string> = {
  glass_lantern: "Lantern",
  antidote_potion: "Antidote",
  healing_potion: "Healing potion",
  metal_spikes: "Spikes",
  signal_whistle: "Whistle",
};
const gearName = (id: string) => GEAR_NAMES[id] ?? label(id.replace(/_/g, " "));

function useColumnCount() {
  const [count, setCount] = useState(2);
  useEffect(() => {
    const wide = window.matchMedia("(min-width: 700px)");
    const update = () => setCount(wide.matches ? 3 : 2);
    update();
    wide.addEventListener("change", update);
    return () => wide.removeEventListener("change", update);
  }, []);
  return count;
}

/** Columns that end nearly level: the tallest covers are placed first, each in the
 *  column that is shortest so far; then every column shows its covers in list order.
 *  Heights are in column widths (a cover's height / width). */
function toColumns(stories: Story[], count: number): { stories: Story[]; height: number }[] {
  const columns = Array.from({ length: count }, () => ({ height: 0, items: [] as { story: Story; order: number }[] }));
  const tallestFirst = stories
    .map((story, order) => ({ story, order }))
    .sort((a, b) => b.story.height / b.story.width - a.story.height / a.story.width);
  for (const item of tallestFirst) {
    const shortest = columns.reduce((a, b) => (b.height < a.height ? b : a));
    shortest.items.push(item);
    shortest.height += item.story.height / item.story.width;
  }
  return columns.map((c) => ({ stories: c.items.sort((a, b) => a.order - b.order).map((i) => i.story), height: c.height }));
}

// The filler shows its words only with room for them: 0.6 column widths.
const FILLER_TEXT_MIN = 0.6;

function Filler({ left }: { left: number }) {
  return (
    <div className={styles.filler}>
      {left >= FILLER_TEXT_MIN && (
        <div className={styles.fillerText}>
          <span className={styles.fillerTitle}>Your story here?</span>
          <Link href="/create" className={styles.fillerLink}>Write your own &rarr;</Link>
        </div>
      )}
    </div>
  );
}

// `first`: the cover at the top of its column, in view when the page opens -
// loaded at once instead of lazily (it is the page's largest picture).
function Tile({ story, open, first, onOpen }: { story: Story; open: boolean; first: boolean; onOpen: (from: DOMRect) => void }) {
  return (
    <button
      type="button"
      className={`${styles.tile} ${open ? styles.tileOpen : ""}`}
      style={{ aspectRatio: `${story.width} / ${story.height}` }}
      aria-pressed={open}
      aria-label={`${story.title}, coming soon: ${open ? "close" : "open"} its details`}
      onClick={(e) => onOpen(e.currentTarget.getBoundingClientRect())}
    >
      <Image
        src={story.cover}
        width={story.width}
        height={story.height}
        sizes="(max-width: 699px) 50vw, 270px"
        priority={first}
        alt=""
        className={styles.coverImg}
      />
      <span className={styles.stamp} aria-hidden="true">Coming soon</span>
    </button>
  );
}

// The opened card's width: the screen less its side margins, at most 600 px,
// and small enough that the cover fits the screen's height.
function openWidth(story: Story): number {
  const ratio = story.width / story.height;
  // Whole pixels, so the centred card never sits on a half pixel.
  return Math.round(Math.max(200, Math.min(window.innerWidth - 12, 600, window.innerHeight * ratio)));
}

function OpenCard({ story, from, onClose }: { story: Story; from: DOMRect; onClose: () => void }) {
  const [width, setWidth] = useState(() => openWidth(story));
  // Once turned, the card drops its 3D turn and is drawn flat: Chrome otherwise
  // keeps the pictures at the small size the turn started from (blurry on phones).
  const [settled, setSettled] = useState(() => window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  useEffect(() => {
    const resize = () => setWidth(openWidth(story));
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("resize", resize);
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener("resize", resize);
      window.removeEventListener("keydown", key);
    };
  }, [story, onClose]);

  // Where the turn starts: the cover's place in the mosaic, relative to the
  // middle of the screen, and its size against the opened card's.
  const start = {
    "--from-x": `${from.left + from.width / 2 - window.innerWidth / 2}px`,
    "--from-y": `${from.top + from.height / 2 - Math.min(window.innerHeight, (width * story.height) / story.width) / 2}px`,
    "--from-scale": `${from.width / width}`,
  } as React.CSSProperties;
  const facts = story.facts.filter(([name]) => name !== "Characters");

  return createPortal(
    <button
      type="button"
      className={styles.openCard}
      style={{ width, ...start, "--card-h": `${(width * story.height) / story.width}px` } as React.CSSProperties}
      aria-label={`${story.title}: close`}
      onClick={onClose}
    >
      <span className={`${styles.inner} ${settled ? styles.settled : ""}`} onAnimationEnd={() => setSettled(true)}>
        <span className={styles.front} aria-hidden="true">
          <Image src={story.cover} width={story.width} height={story.height} unoptimized alt="" className={styles.coverImg} />
        </span>
        <span
          className={styles.back}
          style={{
            backgroundImage: `linear-gradient(rgba(var(--c-bg-rgb), 0.86), rgba(var(--c-bg-rgb), 0.94)), url("${story.cover}")`,
          }}
        >
          <Image src={story.cover} width={story.width} height={story.height} unoptimized alt="" className={styles.backCover} />
          <span className={styles.backTitle}>{story.title}</span>
          {story.author && <span className={styles.backAuthor}>by {story.author}</span>}
          <span className={styles.marks}>
            <span className={styles.mark}>
              <span className={styles.factName}>Weeks</span>
              <DurationTube weeks={story.weeks} />
            </span>
            <span className={styles.mark}>
              <span className={styles.factName}>{story.characters === 1 ? "Solo" : "Group"}</span>
              <CharDots count={story.characters} />
            </span>
          </span>
          {(facts.length > 0 || story.scenes) && (
            <span className={styles.facts}>
              {story.scenes && (
                <span className={styles.fact}>
                  <span className={styles.factName}>Scenes</span> {story.scenes}
                </span>
              )}
              {facts.map(([name, value]) => (
                <span key={name} className={styles.fact}>
                  <span className={styles.factName}>{name}</span> {value}
                </span>
              ))}
            </span>
          )}
          <span className={styles.genres}>
            {story.genres.map((g) => (
              <span key={g} className={styles.genre}>
                {/* eslint-disable-next-line @next/next/no-img-element -- tiny fixed icons */}
                <img src={`/icons/tag-${g}.png`} alt="" className={styles.genreIcon} />
                {label(g)}
              </span>
            ))}
          </span>
          <span className={styles.text}>{story.text}</span>
          {story.legend && story.legend.length > 0 && (
            <span className={styles.legend}>
              <span className={styles.factName}>Your Legend</span>{" "}
              {story.legend
                .map((first) => LEGEND_PAIRS.find(([a]) => a === first))
                .filter((pair): pair is [string, string] => !!pair)
                .map(([a, b]) => `${label(a)} / ${label(b)}`)
                .join(" · ")}
            </span>
          )}
          {story.gear && story.gear.length > 0 && (
            <span className={styles.pack}>
              <span className={styles.factName}>Pack for it</span>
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
          <span className={styles.backStamp}>Coming soon</span>
        </span>
      </span>
    </button>,
    document.body,
  );
}

export default function ComingSoon() {
  const count = useColumnCount();
  const [opened, setOpened] = useState<{ id: string; from: DOMRect } | null>(null);
  const columns = useMemo(() => toColumns(data.stories, count), [count]);
  const longest = Math.max(...columns.map((c) => c.height));
  const openStory = opened && data.stories.find((s) => s.id === opened.id);
  const close = useCallback(() => setOpened(null), []);

  return (
    <section className={styles.comingSoon} aria-labelledby="coming-soon-title">
      <h3 id="coming-soon-title" className={styles.title}>Coming soon</h3>
      <p className={styles.note}>Stories on their way to the shelf. Tap a cover to turn it.</p>
      <div className={styles.mosaic}>
        {columns.map((column, i) => (
          <div key={i} className={styles.column}>
            {column.stories.map((story, n) => (
              <Tile
                key={story.id}
                story={story}
                open={opened?.id === story.id}
                first={n === 0}
                onOpen={(from) => setOpened((o) => (o?.id === story.id ? null : { id: story.id, from }))}
              />
            ))}
            <Filler left={longest - column.height} />
          </div>
        ))}
      </div>
      {openStory && opened && <OpenCard key={openStory.id} story={openStory} from={opened.from} onClose={close} />}
    </section>
  );
}
