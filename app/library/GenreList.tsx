"use client";

import { useId, useState } from "react";
import storyGenres from "../../backend/data/story-genres.json";
import h from "@/app/styles/headings.module.css";
import fold from "@/app/styles/fold.module.css";
import cards from "./CoverMosaic.module.css";
import { label } from "./CoverMosaic";
import styles from "./GenreList.module.css";

// "Story Tags" at the end of the Library (/library#story-tags, linked from the
// tutorial): every genre a story may list in its $meta_genres, by group
// (backend/data/story-genres.json, which the submit check reads too; icons at
// /icons/tag-<id>.png). The groups fold like the Guide's. Each genre is a frame
// with its icon and name, as on the backs of the covers; a tap shows what it
// stands for, under its group. One is open per group, not per list: a tap never
// closes something above it, so the page doesn't jump. Grey (ash) boxes: a
// genre is neither good nor evil, it can be both.

export const STORY_TAGS_ANCHOR = "story-tags";

function Group({ title, genres }: { title: string; genres: { id: string; desc: string }[] }) {
  const [open, setOpen] = useState<string | null>(null);
  const infoId = useId();
  const shown = genres.find((g) => g.id === open);
  return (
    <details className={`${fold.fold} ${fold.ash}`}>
      <summary className={fold.summary}>
        <h3>{title}</h3>
      </summary>
      <div className={fold.body}>
        <div className={cards.genres}>
          {genres.map((g) => (
            <button
              key={g.id}
              type="button"
              className={`${cards.genre} ${styles.genre} ${g.id === open ? styles.open : ""}`}
              aria-expanded={g.id === open}
              aria-controls={infoId}
              onClick={() => setOpen(g.id === open ? null : g.id)}
            >
              {/* eslint-disable-next-line @next/next/no-img-element -- tiny fixed icons */}
              <img src={`/icons/tag-${g.id}.png`} alt="" loading="lazy" className={cards.genreIcon} />
              {label(g.id)}
            </button>
          ))}
        </div>
        <div id={infoId} aria-live="polite" className={styles.infoPlace}>
          {shown && (
            <div className={styles.info}>
              {/* eslint-disable-next-line @next/next/no-img-element -- as above */}
              <img src={`/icons/tag-${shown.id}.png`} alt="" className={styles.infoIcon} />
              <p className={styles.infoText}>
                <strong className={styles.infoName}>{label(shown.id)}</strong> {shown.desc}
              </p>
            </div>
          )}
        </div>
      </div>
    </details>
  );
}

export default function GenreList() {
  return (
    <div id={STORY_TAGS_ANCHOR} className={styles.list}>
      <h2 className={h.section}>Story Tags</h2>
      <p className={styles.intro}>
        Tell players what kind of tale awaits: every story lists 1 to 5 of the genres below in its
        StoryInit, like <span className={styles.code}>{`<<set $meta_genres to ["adventure", "mystery"]>>`}</span>.
        Open a group and tap a genre to read what it stands for. Twine&apos;s own story and scene tags stay yours: they aren&apos;t shown here.
      </p>
      {storyGenres.categories.map((c) => (
        <Group key={c.title} title={c.title} genres={c.genres} />
      ))}
    </div>
  );
}
