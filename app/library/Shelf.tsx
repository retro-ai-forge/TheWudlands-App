"use client";

import { useEffect, useMemo, useState } from "react";
import storyGenres from "../../backend/data/story-genres.json";
import ComingSoon from "./ComingSoon";
import { CoverMosaic, label } from "./CoverMosaic";
import { OwnStoryLink, toolsBox } from "./OwnStoryLink";
import { PriceUpgrade } from "./PriceUpgrade";
import { storyCover, storyTitle, type StoryDoc } from "./StoryCover";
import styles from "./Shelf.module.css";

// "On the shelf" (strategy paper, Library): every live story as a cover that
// turns to its details, open to everyone - one mosaic like Coming soon's, newest
// or most played first, filtered by genre and price. Data: GET
// /api/auth/twine-live (public fields only).

interface LiveStory extends StoryDoc {
  approvedAt?: string;
  plays: number;
  cover: { thumb: string; full: string } | null;
}

type Sort = "newest" | "played";
type Price = "all" | "free" | "paid";

// Genre order and labels from the curated list the submit check uses.
const GENRE_ORDER: string[] = storyGenres.categories.flatMap((c) => c.genres.map((g) => g.id));

/** `me`: the signed-in wallet, whose own stories get their way into the editor. */
export default function Shelf({ me }: { me?: string }) {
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

  const covers = useMemo(
    () => shown.map((s) => storyCover(s, {
      picture: s.cover?.full,
      status: "on the shelf",
      stamp: "On the shelf",
      eager: true,
      facts: [["Runs", s.plays]],
      // Its writer's tools; a tap beside them must not close the card (CoverMosaic).
      more: me !== undefined && me === s.address ? (
        <div style={toolsBox} data-keep-open>
          <OwnStoryLink storyId={s.storyId} />
          <PriceUpgrade
            storyId={s.storyId}
            title={storyTitle(s)}
            access={s.metadata?.meta_access}
            onUpgraded={(access) =>
              setStories((all) =>
                all && all.map((one) =>
                  one.storyId === s.storyId ? { ...one, metadata: { ...one.metadata, meta_access: access } } : one,
                ),
              )
            }
          />
        </div>
      ) : undefined,
    })),
    [shown, me],
  );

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

      {shown.length === 0 ? (
        <p className={styles.empty}>No story on the shelf matches this choice.</p>
      ) : (
        <div className={styles.live}>
          <p className={styles.note}>Tap a cover to turn it.</p>
          <CoverMosaic covers={covers} />
        </div>
      )}
      <ComingSoon />
    </div>
  );
}
