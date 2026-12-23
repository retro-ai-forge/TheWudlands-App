"use client";

import {
  createContext, useCallback, useContext, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore,
  type CSSProperties, type MouseEvent, type ReactNode, type RefObject,
} from "react";
import { createPortal } from "react-dom";
import Link from "next/link";
import styles from "./CoverMosaic.module.css";
import { CharDots, DurationTube, GENRE_DESCS, GENRE_IDS, genreLabel } from "./StoryMarks";

// The Library's covers, one look for all of it: Coming soon (ComingSoon.tsx), On
// the shelf (Shelf.tsx), Days of Grace and Before the Reviewers (page.tsx).
//
// A mosaic - every cover at full column width and its own height, no gaps - two
// columns on a phone, three when wider (Coming soon: four). Each column ends in a
// tile that fills it to the longest one, so the mosaic ends level; the largest of
// these asks "Your story here?".
//
// A tap opens the cover in the middle of the screen (as wide as the phone, at
// most 600 px, and never taller than the screen), turning to its back on the
// way: the details. The opened card uses the original cover files (600 px wide)
// - Next's re-encoded copies are picked by width and looked soft at this size.
// It stays there while the page scrolls; tapping it, its cover again, anywhere
// else on the page (2026-12-20) or Escape closes it, tapping another cover - in
// any section - opens that one instead.
// Buttons, links and fields on a back work without closing it, and while one of
// them asks something (useHoldCard) the card stays until that is answered.

export interface Cover {
  /** Unique on the whole page: one card is open at a time. */
  id: string;
  /** The story's title: what screen readers call the tile and its card. */
  title: string;
  /** Spoken after the title: "coming soon", "by Dreamweaver, on the shelf". */
  status: string;
  /** Shown when a mouse rests on the cover. */
  hint?: string;
  /** Height / width. For a writer's picture a guess until it has loaded (onShape). */
  ratio: number;
  /** The picture behind the back's words, darkened. */
  picture?: string | null;
  /** Without a picture: the drawn cover's colour, darkened behind them instead. */
  cloth?: string;
  /** The cover in the mosaic. `first`: at the top of its column, in view when the
   *  page opens - loaded at once instead of lazily. */
  tile: (first: boolean, onShape: (ratio: number) => void) => ReactNode;
  /** The cover on the card's front, seen while it turns. */
  front: ReactNode;
  back: (ratio: number) => ReactNode;
}

// ── One open card on the page ───────────────────────────────────────────────

interface Opened {
  id: string;
  /** The cover's place in the mosaic when it was tapped. */
  from: DOMRect;
}

interface OpenCover {
  opened: Opened | null;
  /** Opens a cover, or closes the open one (null). */
  show: (next: Opened | null) => void;
  holds: RefObject<number>;
}

const OpenCoverContext = createContext<OpenCover | null>(null);

/** Around all mosaics of a page, so opening a cover closes the one before. */
export function OpenCoverProvider({ children }: { children: ReactNode }) {
  const [opened, setOpened] = useState<Opened | null>(null);
  const holds = useRef(0);
  const show = useCallback((next: Opened | null) => {
    if (holds.current === 0) setOpened(next);
  }, []);
  const value = useMemo(() => ({ opened, show, holds }), [opened, show]);
  return <OpenCoverContext.Provider value={value}>{children}</OpenCoverContext.Provider>;
}

function useOpenCover(): OpenCover {
  const value = useContext(OpenCoverContext);
  if (!value) throw new Error("a cover mosaic needs an OpenCoverProvider around it");
  return value;
}

/** While `active`, the open card can't be closed or replaced: something on it
 *  waits for an answer (a reason being typed, "Yes, delete" or Cancel). */
export function useHoldCard(active: boolean) {
  const { holds } = useOpenCover();
  useEffect(() => {
    if (!active) return;
    holds.current += 1;
    return () => {
      holds.current -= 1;
    };
  }, [active, holds]);
}

// ── The mosaic ──────────────────────────────────────────────────────────────

// Writers' pictures may have any shape: from 16:9 to about 9:16 they keep it,
// beyond that the middle is shown (a strip would have no room for its labels).
const FLATTEST = 0.56;
const TALLEST = 1.8;

// The filler shows its words only with room for them: 0.6 column widths.
const FILLER_TEXT_MIN = 0.6;

// Right from the first drawing, not corrected after it: a mosaic that starts with
// two columns is a thousand pixels taller for a moment, and a link to a place below
// it lands wrong.
const WIDE = "(min-width: 700px)";
const onWidth = (changed: () => void) => {
  const wide = window.matchMedia(WIDE);
  wide.addEventListener("change", changed);
  return () => wide.removeEventListener("change", changed);
};
const useWide = () => useSyncExternalStore(onWidth, () => window.matchMedia(WIDE).matches, () => false);

interface Placed {
  cover: Cover;
  ratio: number;
}

interface Column {
  placed: Placed[];
  height: number;
}

/** Row by row, left to right: for a list whose order means something. */
function inOrder(placed: Placed[], count: number): Column[] {
  const columns: Column[] = Array.from({ length: Math.min(count, placed.length) }, () => ({ placed: [], height: 0 }));
  placed.forEach((item, i) => {
    const column = columns[i % count];
    column.placed.push(item);
    column.height += item.ratio;
  });
  return columns;
}

/** Columns that end nearly level: the tallest covers are placed first, each in the
 *  column that is shortest so far; then every column shows its covers in list order.
 *  Heights are in column widths (a cover's height / width). */
function balanced(placed: Placed[], count: number): Column[] {
  const columns = Array.from({ length: Math.min(count, placed.length) }, () => ({
    height: 0,
    items: [] as { item: Placed; order: number }[],
  }));
  const tallestFirst = placed.map((item, order) => ({ item, order })).sort((a, b) => b.item.ratio - a.item.ratio);
  for (const next of tallestFirst) {
    const shortest = columns.reduce((a, b) => (b.height < a.height ? b : a));
    shortest.items.push(next);
    shortest.height += next.item.ratio;
  }
  return columns.map((c) => ({ placed: c.items.sort((a, b) => a.order - b.order).map((i) => i.item), height: c.height }));
}

function Filler({ left, invite }: { left: number; invite: boolean }) {
  return (
    <div className={styles.filler}>
      {invite && left >= FILLER_TEXT_MIN && (
        <div className={styles.fillerText}>
          <span className={styles.fillerTitle}>Your story here?</span>
          <Link href="/create" className={styles.fillerLink}>
            Write your own <span className={styles.fillerArrow} aria-hidden="true">&rarr;</span>
          </Link>
        </div>
      )}
    </div>
  );
}

export function CoverMosaic({
  covers,
  columns: wideCount = 3,
  level = false,
  invite = true,
}: {
  covers: Cover[];
  /** Columns on a wide screen; a phone has two. */
  columns?: number;
  /** Sort the covers into columns that end nearly level, instead of row by row. */
  level?: boolean;
  /** "Your story here?" where a column leaves room for it. */
  invite?: boolean;
}) {
  const count = useWide() ? wideCount : 2;
  const { opened, show } = useOpenCover();
  const [shapes, setShapes] = useState<Record<string, number>>({});
  const onShape = useCallback((id: string, ratio: number) => {
    const kept = Math.min(TALLEST, Math.max(FLATTEST, ratio));
    setShapes((known) => (known[id] === kept ? known : { ...known, [id]: kept }));
  }, []);

  const columns = useMemo(() => {
    const placed = covers.map((cover) => ({ cover, ratio: shapes[cover.id] ?? cover.ratio }));
    return (level ? balanced : inOrder)(placed, count);
  }, [covers, shapes, count, level]);
  const longest = Math.max(0, ...columns.map((c) => c.height));
  // Fewer covers than columns: one wide filler takes the rest of the row.
  const spare = count - columns.length;
  // What each column leaves free. "Your story here?" is asked once, where there
  // is most room for it.
  const gaps = [...columns.map((c) => longest - c.height), ...(spare > 0 ? [longest] : [])];
  const roomiest = gaps.indexOf(Math.max(...gaps));

  const openCover = opened && covers.find((c) => c.id === opened.id);
  const close = useCallback(() => show(null), [show]);

  return (
    <div className={styles.mosaic}>
      {columns.map((column, i) => (
        <div key={i} className={styles.column}>
          {column.placed.map(({ cover, ratio }, n) => (
            <Tile
              key={cover.id}
              cover={cover}
              ratio={ratio}
              open={opened?.id === cover.id}
              first={n === 0}
              onShape={onShape}
              onOpen={(from) => show(opened?.id === cover.id ? null : { id: cover.id, from })}
            />
          ))}
          <Filler left={gaps[i]} invite={invite && i === roomiest} />
        </div>
      ))}
      {spare > 0 && (
        <div className={styles.column} style={{ flexGrow: spare }}>
          <Filler left={longest} invite={invite && roomiest === columns.length} />
        </div>
      )}
      {openCover && opened && <OpenCard key={openCover.id} cover={openCover} from={opened.from} onClose={close} />}
    </div>
  );
}

function Tile({
  cover,
  ratio,
  open,
  first,
  onShape,
  onOpen,
}: {
  cover: Cover;
  ratio: number;
  open: boolean;
  first: boolean;
  onShape: (id: string, ratio: number) => void;
  onOpen: (from: DOMRect) => void;
}) {
  return (
    <button
      type="button"
      className={`${styles.tile} ${open ? styles.tileOpen : ""}`}
      style={{ aspectRatio: `1 / ${ratio}` }}
      title={cover.hint}
      aria-haspopup="dialog"
      aria-expanded={open}
      data-cover-tile=""
      aria-label={`${cover.title}, ${cover.status}: ${open ? "close" : "open"} its details`}
      onClick={(e) => onOpen(e.currentTarget.getBoundingClientRect())}
    >
      {cover.tile(first, (shape) => onShape(cover.id, shape))}
    </button>
  );
}

// ── The opened card ─────────────────────────────────────────────────────────

// The opened card's width: the screen less its side margins, at most `widest`,
// and small enough that the cover (height = width * ratio) fits the screen's height.
function openWidth(ratio: number, widest: number): number {
  // Whole pixels, so the centred card never sits on a half pixel.
  return Math.round(Math.max(200, Math.min(window.innerWidth - 12, widest, window.innerHeight / ratio)));
}

// Behind the back's words: the cover's picture, or a drawn cover's colour, dark.
function backdrop({ picture, cloth }: Cover): CSSProperties {
  // An address inside url("..."): nothing in it may end the quotes.
  if (picture) {
    const src = picture.replace(/["\\\n\r]/g, encodeURIComponent);
    return { backgroundImage: `linear-gradient(rgba(var(--c-bg-rgb), 0.86), rgba(var(--c-bg-rgb), 0.94)), url("${src}")` };
  }
  if (cloth) {
    return { backgroundColor: cloth, backgroundImage: "linear-gradient(rgba(var(--c-bg-rgb), 0.72), rgba(var(--c-bg-rgb), 0.88))" };
  }
  return {};
}

function OpenCard({ cover, from, onClose }: { cover: Cover; from: DOMRect; onClose: () => void }) {
  const ratio = from.height / from.width;
  // Without a picture the back holds only words: a smaller card.
  const widest = cover.picture ? 600 : 420;
  const [width, setWidth] = useState(() => openWidth(ratio, widest));
  // Once turned, the card drops its 3D turn and is drawn flat: Chrome otherwise
  // keeps the pictures at the small size the turn started from (blurry on phones).
  const [settled, setSettled] = useState(() => window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  const card = useRef<HTMLDivElement>(null);
  const back = useRef<HTMLDivElement>(null);
  const height = width * ratio;

  // Where the turn starts: exactly on the cover in the mosaic, seen from the
  // card's place. Set before the first paint.
  useLayoutEffect(() => {
    const el = card.current;
    if (!el) return;
    const place = el.getBoundingClientRect();
    el.style.setProperty("--from-x", `${from.left + from.width / 2 - (place.left + place.width / 2)}px`);
    el.style.setProperty("--from-y", `${from.top + from.height / 2 - (place.top + (place.width * ratio) / 2)}px`);
    el.style.setProperty("--from-scale", `${from.width / place.width}`);
  }, [from, ratio]);

  useEffect(() => {
    const resize = () => setWidth(openWidth(ratio, widest));
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    // A click anywhere outside the card closes it too, but not one on a cover:
    // that opens its own card or closes this one (Tile) - the click that opened
    // this card among them. A card held for an answer stays (useHoldCard).
    const outside = (e: Event) => {
      const target = e.target as Element | null;
      if (!target || card.current?.contains(target) || target.closest?.("[data-cover-tile]")) return;
      onClose();
    };
    window.addEventListener("resize", resize);
    window.addEventListener("keydown", key);
    document.addEventListener("click", outside);
    return () => {
      window.removeEventListener("resize", resize);
      window.removeEventListener("keydown", key);
      document.removeEventListener("click", outside);
    };
  }, [ratio, widest, onClose]);

  // The keyboard goes into the card, and back to the cover when it closes.
  useEffect(() => {
    const cameFrom = document.activeElement as HTMLElement | null;
    const opened = back.current;
    opened?.focus({ preventScroll: true });
    return () => {
      const now = document.activeElement;
      if (cameFrom?.isConnected && (now === document.body || now === null || opened?.contains(now))) {
        cameFrom.focus({ preventScroll: true });
      }
    };
  }, []);

  const onTap = (e: MouseEvent) => {
    // Its own buttons, links and fields do their work without closing it, like
    // the box around them (data-keep-open: a near miss is no tap on the card),
    // and marking text to copy it is no tap either.
    if ((e.target as Element).closest("a, button, input, select, textarea, label, summary, [data-keep-open]")) return;
    if (window.getSelection()?.toString()) return;
    onClose();
  };

  return createPortal(
    <div
      ref={card}
      className={styles.openCard}
      style={{ width, "--card-h": `${height}px` } as CSSProperties}
      onClick={onTap}
    >
      <div
        className={`${styles.inner} ${settled ? styles.settled : ""}`}
        onAnimationEnd={(e) => e.target === e.currentTarget && setSettled(true)}
      >
        <div className={styles.front} aria-hidden="true">{cover.front}</div>
        <div
          ref={back}
          role="dialog"
          aria-label={cover.title}
          tabIndex={-1}
          className={styles.back}
          style={backdrop(cover)}
        >
          <button type="button" className={styles.close} onClick={onClose}>Close</button>
          {cover.back(ratio)}
        </div>
      </div>
    </div>,
    document.body,
  );
}

// ── The back ────────────────────────────────────────────────────────────────

export const label = genreLabel;

/** A story's genres on its back: a tap on one shows what it stands for under
 *  them (2026-12-23), a second tap or another genre closes it. The card stays
 *  open (a button on it never closes it). */
function GenreTags({ genres }: { genres: string[] }) {
  const [open, setOpen] = useState<string | null>(null);
  const infoId = useId();
  const shown = open && GENRE_DESCS[open] ? open : null;
  return (
    <span className={styles.genreBlock}>
      <span className={styles.genres}>
        {genres.map((g) =>
          GENRE_IDS.has(g) ? (
            <button
              key={g}
              type="button"
              className={`${styles.genre} ${styles.genreButton} ${g === open ? styles.genreOpen : ""}`}
              aria-expanded={g === open}
              aria-controls={infoId}
              onClick={() => setOpen(g === open ? null : g)}
            >
              {/* eslint-disable-next-line @next/next/no-img-element -- tiny fixed icons */}
              <img src={`/icons/tag-${g}.png`} alt="" className={styles.genreIcon} />
              {label(g)}
            </button>
          ) : (
            // An old submission may hold a word that is no genre: no icon, nothing to tell.
            <span key={g} className={styles.genre}>{label(g)}</span>
          ),
        )}
      </span>
      <span id={infoId} aria-live="polite" className={styles.genreInfoPlace}>
        {shown && (
          <span className={styles.genreInfo}>
            {/* eslint-disable-next-line @next/next/no-img-element -- as above */}
            <img src={`/icons/tag-${shown}.png`} alt="" className={styles.genreInfoIcon} />
            <span>
              <strong className={styles.genreInfoName}>{label(shown)}</strong> {GENRE_DESCS[shown]}
            </span>
          </span>
        )}
      </span>
    </span>
  );
}

/** The back of every card: the cover again, then the story's details. */
export function CardBack({
  cover,
  title,
  author,
  wallet,
  weeks,
  characters,
  facts = [],
  genres,
  text,
  stamp,
  children,
}: {
  cover?: ReactNode;
  title: string;
  author?: string;
  /** The author's wallet, short. */
  wallet?: ReactNode;
  weeks?: number;
  characters?: number;
  facts?: (readonly [name: string, value: ReactNode])[];
  genres: string[];
  text?: string;
  /** Where the story stands, at the foot of the card. */
  stamp: string;
  /** More, between the text and the stamp. */
  children?: ReactNode;
}) {
  return (
    <>
      {cover}
      <span className={styles.backTitle}>{title}</span>
      {author && <span className={styles.backAuthor}>by {author}</span>}
      {wallet && (
        <span className={styles.wallet}>
          <span className={styles.factName}>Wallet</span> {wallet}
        </span>
      )}
      <span className={styles.marks}>
        {weeks != null && (
          <span className={styles.mark}>
            <span className={styles.factName}>Weeks</span>
            <DurationTube weeks={weeks} />
          </span>
        )}
        {characters != null && (
          <span className={styles.mark}>
            <span className={styles.factName}>{characters === 1 ? "Solo" : "Group"}</span>
            <CharDots count={characters} />
          </span>
        )}
      </span>
      {facts.length > 0 && (
        <span className={styles.facts}>
          {facts.map(([name, value]) => (
            <span key={name}>
              <span className={styles.factName}>{name}</span> {value}
            </span>
          ))}
        </span>
      )}
      <GenreTags genres={genres} />
      {text && <span className={styles.text}>{text}</span>}
      {children}
      <span className={styles.backStamp}>{stamp}</span>
    </>
  );
}
