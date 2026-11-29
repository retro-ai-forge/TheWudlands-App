"use client";

import { useEffect, useMemo, useState } from "react";
import storyGenres from "../../backend/data/story-genres.json";
import ComingSoon from "./ComingSoon";
import styles from "./Shelf.module.css";

// "On the shelf" (strategy paper, Library): every live story as a book cover,
// open to everyone. Sorted and filtered by genre first, then newest or most
// played, free or paid; by default grouped by each story's first genre, newest
// first. Data: GET /api/auth/twine-live (public fields only).

interface LiveStory {
  address: string;
  storyId: string;
  name?: string;
  metadata?: Record<string, string>;
  sceneCount?: number;
  tags?: string[];
  approvedAt?: string;
  plays: number;
  cover: { thumb: string; full: string } | null;
}

type Sort = "newest" | "played";
type Price = "all" | "free" | "paid";

// Genre order and labels from the curated list the submit check uses.
const GENRE_ORDER: string[] = storyGenres.categories.flatMap((c) => c.genres.map((g) => g.id));
const label = (id: string) => id.charAt(0).toUpperCase() + id.slice(1);

const ACCESS: Record<string, string> = { free: "Free", trial: "One free try", paid: "Paid" };

function Cover({ story, title }: { story: LiveStory; title: string }) {
  // Thumbnail first (only there if the editor made one), then the full picture,
  // then the "Coming soon" placeholder.
  const [step, setStep] = useState<0 | 1 | 2>(story.cover ? 0 : 2);
  if (step === 2 || !story.cover) {
    return (
      <div className={styles.placeholder} aria-label={`${title}: cover coming soon`}>
        <span className={styles.placeholderText}>Coming soon</span>
      </div>
    );
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element -- story covers live in the story bucket, outside Next's image pipeline
    <img
      src={step === 0 ? story.cover.thumb : story.cover.full}
      alt={`Cover of ${title}`}
      className={styles.coverImg}
      loading="lazy"
      onError={() => setStep(step === 0 ? 1 : 2)}
    />
  );
}

function Book({ story }: { story: LiveStory }) {
  const meta = story.metadata ?? {};
  const title = meta.meta_title || story.name || "Untitled";
  const access = ACCESS[meta.meta_access ?? ""];
  return (
    <li className={styles.book}>
      <Cover story={story} title={title} />
      <div className={styles.bookText}>
        <span className={styles.bookTitle}>{title}</span>
        {meta.meta_author && <span className={styles.bookAuthor}>by {meta.meta_author}</span>}
        <span className={styles.bookGenres}>
          {(story.tags ?? []).map((t) => (
            // eslint-disable-next-line @next/next/no-img-element -- tiny fixed icons
            <img key={t} src={`/icons/tag-${t}.png`} alt={label(t)} title={label(t)} className={styles.genreIcon} />
          ))}
        </span>
        <span className={styles.bookFacts}>
          {access && <span>{access}</span>}
          <span>{story.plays === 1 ? "1 run" : `${story.plays} runs`}</span>
        </span>
      </div>
    </li>
  );
}

export default function Shelf() {
  const [stories, setStories] = useState<LiveStory[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [genre, setGenre] = useState<string>("all");
  const [sort, setSort] = useState<Sort>("newest");
  const [price, setPrice] = useState<Price>("all");

  useEffect(() => {
    let cancelled = false;
    fetch("/api/auth/twine-live")
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error(String(res.status)))))
      .then((data: LiveStory[]) => { if (!cancelled) setStories(data); })
      .catch(() => { if (!cancelled) setFailed(true); });
    return () => { cancelled = true; };
  }, []);

  const genresOnShelf = useMemo(() => {
    const present = new Set((stories ?? []).flatMap((s) => s.tags ?? []));
    return GENRE_ORDER.filter((g) => present.has(g));
  }, [stories]);

  const shown = useMemo(() => {
    const list = (stories ?? []).filter((s) => {
      const access = s.metadata?.meta_access;
      if (price === "free" && access === "paid") return false;
      if (price === "paid" && access !== "paid") return false;
      return genre === "all" || (s.tags ?? []).includes(genre);
    });
    return list.sort((a, b) =>
      sort === "played" ? b.plays - a.plays : String(b.approvedAt ?? "").localeCompare(String(a.approvedAt ?? "")),
    );
  }, [stories, genre, sort, price]);

  // All genres: one shelf per first genre, in the curated order.
  const groups = useMemo(() => {
    if (genre !== "all") return null;
    const byGenre = new Map<string, LiveStory[]>();
    for (const s of shown) {
      const first = s.tags?.[0] ?? "other";
      byGenre.set(first, [...(byGenre.get(first) ?? []), s]);
    }
    return [...byGenre.entries()].sort(
      ([a], [b]) => (GENRE_ORDER.indexOf(a) + 1 || 999) - (GENRE_ORDER.indexOf(b) + 1 || 999),
    );
  }, [shown, genre]);

  // The coming stories show under the live ones, and on their own while none is live.
  if (failed) {
    return (
      <>
        <p className={styles.empty}>The shelf can&apos;t be loaded right now. Try again in a moment.</p>
        <ComingSoon />
      </>
    );
  }
  if (stories === null) return <p className={styles.empty}>Loading the shelf…</p>;
  if (stories.length === 0) {
    return (
      <>
        <p className={styles.empty}>No stories are live yet. These are on their way, and more are at the press below.</p>
        <ComingSoon />
      </>
    );
  }

  return (
    <div className={styles.shelf}>
      <div className={styles.controls}>
        <div className={styles.genreChips} role="group" aria-label="Genre">
          <button type="button" className={`${styles.chip} ${genre === "all" ? styles.chipOn : ""}`} aria-pressed={genre === "all"} onClick={() => setGenre("all")}>
            All genres
          </button>
          {genresOnShelf.map((g) => (
            <button key={g} type="button" className={`${styles.chip} ${genre === g ? styles.chipOn : ""}`} aria-pressed={genre === g} onClick={() => setGenre(g)}>
              {/* eslint-disable-next-line @next/next/no-img-element -- tiny fixed icons */}
              <img src={`/icons/tag-${g}.png`} alt="" className={styles.chipIcon} />
              {label(g)}
            </button>
          ))}
        </div>
        <div className={styles.selects}>
          <label className={styles.selectLabel}>
            Sort
            <select id="shelf-sort" className={styles.select} value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
              <option value="newest">Newest</option>
              <option value="played">Most played</option>
            </select>
          </label>
          <label className={styles.selectLabel}>
            Price
            <select id="shelf-price" className={styles.select} value={price} onChange={(e) => setPrice(e.target.value as Price)}>
              <option value="all">All</option>
              <option value="free">Free to start</option>
              <option value="paid">Paid</option>
            </select>
          </label>
        </div>
      </div>

      {shown.length === 0 && <p className={styles.empty}>No story on the shelf matches this choice.</p>}

      {groups
        ? groups.map(([g, list]) => (
            <section key={g} className={styles.group} aria-label={label(g)}>
              <h3 className={styles.groupTitle}>{label(g)}</h3>
              <ul className={styles.books}>{list.map((s) => <Book key={s.storyId} story={s} />)}</ul>
            </section>
          ))
        : <ul className={styles.books}>{shown.map((s) => <Book key={s.storyId} story={s} />)}</ul>}
      <ComingSoon />
    </div>
  );
}
