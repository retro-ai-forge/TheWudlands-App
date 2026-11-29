"use client";

import { useEffect, useMemo, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import data from "./coming-soon.json";
import styles from "./ComingSoon.module.css";

// "Coming soon" on the Library shelf: stories on their way, not playable yet
// (app/library/coming-soon.json). A mosaic - every cover at full column width
// and its own height, no gaps - two columns on a phone, three when wider. A tap
// turns a cover to its details; turning another turns the last one back. Each
// column ends in a "Your story here?" tile that fills it to the longest one, so
// the mosaic ends level.

type Story = (typeof data.stories)[number];

const label = (id: string) => id.charAt(0).toUpperCase() + id.slice(1);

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

function Tile({ story, turned, onTurn }: { story: Story; turned: boolean; onTurn: () => void }) {
  return (
    <button
      type="button"
      className={`${styles.tile} ${turned ? styles.turned : ""}`}
      style={{ aspectRatio: `${story.width} / ${story.height}` }}
      aria-pressed={turned}
      onClick={onTurn}
    >
      <span className={styles.inner}>
        <span className={styles.front} aria-hidden={turned}>
          <Image
            src={story.cover}
            width={story.width}
            height={story.height}
            sizes="(max-width: 699px) 50vw, 270px"
            alt={`${story.title}, coming soon`}
            className={styles.coverImg}
          />
          <span className={styles.stamp} aria-hidden="true">Coming soon</span>
        </span>
        <span className={styles.back} aria-hidden={!turned}>
          <span className={styles.backTitle}>{story.title}</span>
          {story.author && <span className={styles.backAuthor}>by {story.author}</span>}
          {story.facts.length > 0 && (
            <span className={styles.facts}>
              {story.facts.map(([name, value]) => (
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
          <span className={styles.backStamp}>Coming soon</span>
        </span>
      </span>
    </button>
  );
}

export default function ComingSoon() {
  const count = useColumnCount();
  const [turned, setTurned] = useState<string | null>(null);
  const columns = useMemo(() => toColumns(data.stories, count), [count]);
  const longest = Math.max(...columns.map((c) => c.height));

  return (
    <section className={styles.comingSoon} aria-labelledby="coming-soon-title">
      <h3 id="coming-soon-title" className={styles.title}>Coming soon</h3>
      <p className={styles.note}>Stories on their way to the shelf. Tap a cover to turn it.</p>
      <div className={styles.mosaic}>
        {columns.map((column, i) => (
          <div key={i} className={styles.column}>
            {column.stories.map((story) => (
              <Tile
                key={story.id}
                story={story}
                turned={turned === story.id}
                onTurn={() => setTurned((t) => (t === story.id ? null : story.id))}
              />
            ))}
            <Filler left={longest - column.height} />
          </div>
        ))}
      </div>
    </section>
  );
}
