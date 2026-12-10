"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { plaqueFont } from "@/app/lib/plaqueFont";
import cards from "./CoverMosaic.module.css";
import { CardBack, type Cover } from "./CoverMosaic";
import { TierValue } from "./StoryMarks";
import styles from "./StoryCover.module.css";

// A writer's story as a cover in the Library's mosaics (CoverMosaic.tsx): the
// picture its StoryInit names, the author's short wallet in the lower middle and,
// at the press, the days of grace running down in the top middle. The title is the
// picture's business: writers are told to paint it on (docs/STORY-RULES.md, Creator
// Tools). A story without a picture gets a drawn cover with its title and
// "[placeholder]". Everything else, the pen name too, is on the back. A practice
// story ($meta_quest true, the quests from 18 on) carries "Quest" across its front,
// see-through so a painted title still reads, and says so on the back, with a link
// to the quests: each finished one earns a star for a hero's sky.

export interface StoryMetadata {
  meta_title?: string;
  meta_description?: string;
  meta_author?: string;
  meta_maxCharNum?: number;
  meta_adventureTier?: number;
  meta_durationWeeks?: number;
  meta_access?: string;
}

/** What the review queue and the shelf both send about a story. */
export interface StoryDoc {
  address: string;
  storyId: string;
  name?: string;
  metadata?: StoryMetadata;
  sceneCount?: number;
  tags?: string[];
  /** A practice story ($meta_quest true): marked "Quest", never goes live (review queue only). */
  quest?: boolean;
}

export const storyTitle = (doc: Pick<StoryDoc, "name" | "metadata">) =>
  doc.metadata?.meta_title || doc.name || "Untitled";

/** How players get runs of a story ($meta_access). */
const ACCESS: Record<string, string> = { free: "Free", trial: "One free try", paid: "Paid" };

export function shortAddress(a: string): string {
  if (!a) return "—";
  return a.length <= 10 ? a : `${a.slice(0, 4)}…${a.slice(-4)}`;
}

// The drawn cover's fixed shape, 600 x 900 like a book: writers' pictures are
// scaled to 600 px wide too and keep their own height, so the mosaic staggers as
// Coming soon's does. Also the guess for a picture that hasn't loaded yet.
const PLACEHOLDER_RATIO = 900 / 600;

// Padded with a non-breaking space, not a zero, so the line keeps its width while
// it counts; the days are always one digit.
const pad2 = (n: number) => String(n).padStart(2, "\u00a0");

function formatRemaining(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(s / 86400)}d ${pad2(Math.floor((s % 86400) / 3600))}h ${pad2(Math.floor((s % 3600) / 60))}m ${pad2(s % 60)}s`;
}

/** The time left until `end` (ms), counting down by the second. */
export function Countdown({ end }: { end: number }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  return <span className={styles.digits}>{formatRemaining(end - now)}</span>;
}

/** A word in the countdown's place: "In review". */
export function StateWord({ children }: { children: string }) {
  return <span className={styles.state}>{children}</span>;
}

// The muted colours of drawn covers: --c-cloth-1 to -8 in globals.css. Chance
// picks one by the story's id, so a story keeps its colour on every visit.
const CLOTHS = 8;

function clothOf(storyId: string): string {
  let sum = 0;
  for (let i = 0; i < storyId.length; i++) sum = (sum * 31 + storyId.charCodeAt(i)) >>> 0;
  return `var(--c-cloth-${(sum % CLOTHS) + 1})`;
}

// A story without a picture: a book in a muted cloth, framed in gold like the
// front page's plaque.
function Placeholder({ title, cloth }: { title: string; cloth: string }) {
  return (
    <span className={`${styles.placeholder} ${plaqueFont}`} style={{ backgroundColor: cloth }}>
      <span className={styles.frame}>
        <span className={`${styles.gem} ${styles.gemLeft}`} />
        <span className={`${styles.gem} ${styles.gemRight}`} />
        <span className={styles.words}>
          <span className={`${styles.placeholderTitle} ${title.length > 34 ? styles.placeholderLong : ""}`}>{title}</span>
          <span className={styles.placeholderNote}>[placeholder]</span>
        </span>
      </span>
    </span>
  );
}

function StoryCover({
  doc,
  picture,
  top,
  eager = false,
  onShape,
}: {
  doc: StoryDoc;
  picture?: string | null;
  top?: ReactNode;
  eager?: boolean;
  onShape?: (ratio: number) => void;
}) {
  // The picture may be gone from the store: then it is a story without one.
  const [missing, setMissing] = useState(false);
  return (
    <span className={styles.cover}>
      {picture && !missing ? (
        // eslint-disable-next-line @next/next/no-img-element -- story covers live in the story bucket, outside Next's image pipeline
        <img
          src={picture}
          alt=""
          className={cards.coverImg}
          loading={eager ? "eager" : "lazy"}
          onLoad={(e) => onShape?.(e.currentTarget.naturalHeight / e.currentTarget.naturalWidth)}
          onError={() => setMissing(true)}
        />
      ) : (
        <Placeholder title={storyTitle(doc)} cloth={clothOf(doc.storyId)} />
      )}
      {doc.quest && (
        <span className={styles.questMark} aria-hidden="true">
          <span className={plaqueFont}>Quest</span>
        </span>
      )}
      {top && <span className={`${styles.label} ${styles.top}`}>{top}</span>}
      <span className={`${styles.label} ${styles.wallet}`}>{shortAddress(doc.address)}</span>
    </span>
  );
}

// The cover again, at the top of the back, as the writer painted it.
function BackPicture({ src, ratio }: { src: string; ratio: number }) {
  const [missing, setMissing] = useState(false);
  if (missing) return null;
  return (
    // eslint-disable-next-line @next/next/no-img-element -- as above
    <img
      src={src}
      alt=""
      className={`${cards.backCover} ${styles.backPicture}`}
      style={{ aspectRatio: `1 / ${ratio}` }}
      onError={() => setMissing(true)}
    />
  );
}

/** A story as a cover for the mosaic. */
export function storyCover(
  doc: StoryDoc,
  {
    picture,
    status,
    stamp,
    top,
    eager = false,
    facts = [],
    more,
  }: {
    /** The address of its StoryInit picture, if it has one. */
    picture?: string | null;
    /** Where the story stands, as a screen reader says it: "in its days of grace". */
    status: string;
    /** The same at the foot of the back: "Days of grace". */
    stamp: string;
    /** In the cover's top middle: the time left. */
    top?: ReactNode;
    /** The mosaic is at the top of the page: its first covers load at once. */
    eager?: boolean;
    /** Facts for the back, after the tier, the scenes and the access. */
    facts?: (readonly [name: string, value: ReactNode])[];
    /** The end of the back: a reviewer's tools. */
    more?: ReactNode;
  },
): Cover {
  const meta = doc.metadata ?? {};
  const title = storyTitle(doc);
  const access = meta.meta_access;
  return {
    id: `${doc.address}/${doc.storyId}`,
    title,
    status: `${meta.meta_author ? `by ${meta.meta_author}, ${status}` : status}${doc.quest ? ", a practice story" : ""}`,
    hint: title,
    ratio: PLACEHOLDER_RATIO,
    picture,
    cloth: clothOf(doc.storyId),
    tile: (first, onShape) => <StoryCover doc={doc} picture={picture} top={top} eager={eager && first} onShape={onShape} />,
    front: <StoryCover doc={doc} picture={picture} top={top} eager />,
    back: (ratio) => (
      <CardBack
        cover={picture ? <BackPicture src={picture} ratio={ratio} /> : undefined}
        title={title}
        author={meta.meta_author}
        // Short, as on the front; a mouse resting on it shows the whole address.
        wallet={<span title={doc.address}>{shortAddress(doc.address)}</span>}
        weeks={meta.meta_durationWeeks}
        characters={meta.meta_maxCharNum}
        facts={[
          ...(meta.meta_adventureTier != null
            ? [["Tier", <TierValue key="tier" tier={meta.meta_adventureTier} />] as const]
            : []),
          ...(doc.sceneCount != null ? [["Scenes", doc.sceneCount] as const] : []),
          ...(access ? [["Access", ACCESS[access] ?? access] as const] : []),
          ...(doc.quest
            ? [
                ["Quest", "Practice story - never goes live"] as const,
                // A link on the back never closes the card (CoverMosaic's onTap).
                [
                  "Stars",
                  <Link key="stars" href="/create/tutorial" className={styles.factLink}>
                    each finished quest earns one for your heroes&apos; sky
                  </Link>,
                ] as const,
              ]
            : []),
          ...facts,
        ]}
        genres={doc.tags ?? []}
        text={meta.meta_description}
        stamp={stamp}
      >
        {more}
      </CardBack>
    ),
  };
}
