"use client";

import { useEffect, useId, useRef, useState } from "react";
import storyGenres from "../../backend/data/story-genres.json";
import { genreLabel } from "@/app/library/StoryMarks";
import { bookFont } from "@/app/lib/initialFont";
import { scriptFont } from "@/app/lib/scriptFont";
import { nameArc, onDisc, regionMiddle, REGIONS, type Point } from "@/app/lib/sky";
import { watchSeen } from "@/app/main/picture/seen";
import { DISC, R } from "@/app/main/welcome/MilkyWayDrawing";
import { Field, Ground, START } from "@/app/main/welcome/SkyMap";
import sky from "@/app/main/welcome/SkyMap.module.css";
import styles from "./GenreSky.module.css";

// The Story Tags on the star map (decided 2026-12-23): the sky of souls' two discs as every
// player starts with them, each genre group in its own region - the region a story's star
// lands in when that genre comes first in its $meta_genres. No Milky Way or ecliptic here; the small
// stars and the ground turn slowly as on the big map (only while the map is seen, never with
// reduced motion); the figures are dimmed and nothing wakes or glows on them. The genres
// lie on the regions as buttons (icon, and its name where there is room), the regions' names
// in the ring round the disc; a tap shows what
// one stands for under its disc. On a phone the discs stand under each other and the names
// give way to the icons alone, one now and then shown over its icon (HINT_EVERY).

type Genre = { id: string; desc: string };
const GROUPS: Record<string, Genre[]> = Object.fromEntries(storyGenres.categories.map((c) => [c.title, c.genres]));

// In the drawing's units (400 wide, the disc's radius DISC): how far apart two genres lie
// along their row.
const STEP = 62;

// The two rows of a curved region, as parts of the disc's radius: the inner one well
// outside the centre circle's line (at 0.42), the outer one near the rim.
const ROWS = [0.57, 0.82];

/** Where a region's genres lie: in the centre circle a little block above its name; in a
 *  curved region two rows that follow its turn, two genres nearer the middle and the rest
 *  further out. */
function places(region: number, count: number): Point[] {
  if (REGIONS[region].from === null) {
    if (count === 1) return [[0, -0.06]];
    const cols = 2;
    return Array.from({ length: count }, (_, i): Point => {
      const row = Math.floor(i / cols);
      const col = i % cols;
      return [(col - 0.5) * 0.3, -0.2 + row * 0.27];
    });
  }
  const inner = Math.min(2, count);
  const rows: [radius: number, n: number][] = [[ROWS[0], inner], [ROWS[1], count - inner]];
  return rows.flatMap(([radius, n]) => {
    const lat = 90 - 90 * radius;
    const step = (STEP / (radius * DISC)) * (180 / Math.PI);
    return Array.from({ length: n }, (_, j) => onDisc(regionMiddle(region, lat) + (j - (n - 1) / 2) * step, lat));
  });
}

/** A region's name: a curved one's in the ring round the disc (where the big map has its
 *  degrees), over the region's middle at the rim, to be read from below; the centre's
 *  low in its circle (nameArc). */
function nameAt(region: number): Point[] {
  if (REGIONS[region].from === null) return nameArc(region);
  const middle = regionMiddle(region, 0);
  const half = 46;
  const below = Math.cos((middle * Math.PI) / 180) < -0.05;
  // The letters stand on the arc: from below they hang inward, so their line lies further out.
  const k = below ? 1.088 : 1.032;
  return Array.from({ length: 25 }, (_, i) => {
    const lon = ((middle + (below ? 1 : -1) * half * (1 - i / 12)) * Math.PI) / 180;
    return [Math.sin(lon) * k, -Math.cos(lon) * k];
  });
}

const at = ([x, y]: Point) => `${(R + x * DISC).toFixed(1)} ${(R + y * DISC).toFixed(1)}`;
const path = (points: Point[]) => `M${points.map(at).join("L")}`;
// Rounded to 0.01%: the browser shortens a longer number in the page's HTML, and the
// hydration would then find the server's place different from its own.
const share = (v: number) => `${Math.round(((R + v * DISC) / (2 * R)) * 10000) / 100}%`;
const percent = ([x, y]: Point) => ({ left: share(x), top: share(y) });

// On a narrow disc the genres' names give way to their icons (GenreSky.module.css): now and
// then one, picked at random, shows its name over its icon for a moment, so a writer sees
// that the icons answer a tap (2026-12-23). One every HINT_EVERY ms on each disc, the south
// disc half that later; only while the disc is seen, until the first tap, never with
// reduced motion.
const HINT_EVERY = 7000;
// The widest disc whose names are hidden: as the container query there.
const NARROW = 379;

function Disc({ disc, open, onOpen, hints }: { disc: number; open: string | null; onOpen: (id: string | null) => void; hints: boolean }) {
  const infoId = useId();
  const box = useRef<HTMLDivElement>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => (box.current ? watchSeen(box.current, setSeen) : undefined), []);
  const [hint, setHint] = useState<string | null>(null);
  const lastHint = useRef<string | null>(null);
  useEffect(() => {
    if (!seen || !hints || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const ids = REGIONS.filter((g) => g.disc === disc).flatMap((g) => (GROUPS[g.group] ?? []).map((genre) => genre.id));
    const pick = () => {
      if (!box.current || box.current.clientWidth > NARROW) return;
      // Never the same twice in a row: its class would stay and its name not come again.
      const others = ids.filter((id) => id !== lastHint.current);
      lastHint.current = others[Math.floor(Math.random() * others.length)];
      setHint(lastHint.current);
    };
    let every: number | undefined;
    const first = window.setTimeout(() => {
      pick();
      every = window.setInterval(pick, HINT_EVERY);
    }, 1500 + disc * (HINT_EVERY / 2));
    return () => {
      window.clearTimeout(first);
      window.clearInterval(every);
    };
  }, [seen, hints, disc]);
  const hinted = hints ? hint : null;
  const regions = REGIONS.map((g, i) => ({ ...g, index: i })).filter((g) => g.disc === disc);
  const shown = regions.flatMap((g) => GROUPS[g.group] ?? []).find((genre) => genre.id === open);
  return (
    <div className={styles.discPlace}>
      <div ref={box} className={`${styles.disc} ${seen ? "" : styles.still}`}>
        <svg viewBox={`0 0 ${2 * R} ${2 * R}`} className={`${styles.turning} ${disc ? styles.south : ""}`} aria-hidden="true">
          <defs>
            <radialGradient id={`sky-ground-${disc}`}>
              <stop offset="0" stopColor="var(--c-noble)" />
              <stop offset="1" stopColor="var(--c-noble-lo)" />
            </radialGradient>
          </defs>
          <Field disc={disc} bare />
        </svg>
        <svg viewBox={`0 0 ${2 * R} ${2 * R}`} className={styles.base} aria-hidden="true">
          <Ground disc={disc} figures={START} turning faint bare />
          {regions.map((g) => (
            <g key={g.group}>
              <path id={`genre-sky-${g.index}`} d={path(nameAt(g.index))} fill="none" />
              <text className={`${styles.region} ${g.from === null ? styles.centre : ""}`}>
                <textPath href={`#genre-sky-${g.index}`} startOffset="50%">{g.group}</textPath>
              </text>
            </g>
          ))}
        </svg>
        {regions.map((g) => {
          const genres = GROUPS[g.group] ?? [];
          const spots = places(g.index, genres.length);
          return (
            <div key={g.group} role="group" aria-label={g.group}>
              {genres.map((genre, i) => (
                <button
                  key={genre.id}
                  type="button"
                  // The name away from the middle: above the icon in a curved region's upper half.
                  className={`${styles.tag} ${g.from !== null && spots[i][1] < 0 ? styles.up : ""} ${genre.id === open ? styles.open : ""} ${genre.id === hinted ? styles.hint : ""}`}
                  style={percent(spots[i])}
                  title={genreLabel(genre.id)}
                  aria-expanded={genre.id === open}
                  aria-controls={infoId}
                  onClick={() => onOpen(genre.id === open ? null : genre.id)}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element -- tiny fixed icons */}
                  <img src={`/icons/tag-${genre.id}.png`} alt="" className={styles.icon} />
                  <span className={styles.name}>{genreLabel(genre.id)}</span>
                </button>
              ))}
            </div>
          );
        })}
      </div>
      <div id={infoId} aria-live="polite">
        {shown && (
          <div className={styles.info}>
            {/* eslint-disable-next-line @next/next/no-img-element -- as above */}
            <img src={`/icons/tag-${shown.id}.png`} alt="" className={styles.infoIcon} />
            <p className={styles.infoText}>
              <strong className={styles.infoName}>{genreLabel(shown.id)}</strong> {shown.desc}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}

export default function GenreSky() {
  const [open, setOpen] = useState<string | null>(null);
  // After the first tap the writer knows: no more names shown by themselves.
  const [tapped, setTapped] = useState(false);
  const onOpen = (id: string | null) => {
    setOpen(id);
    setTapped(true);
  };
  return (
    <div className={`${sky.sky} ${styles.discs} ${bookFont} ${scriptFont.variable}`}>
      {[0, 1].map((disc) => (
        <Disc key={disc} disc={disc} open={open} onOpen={onOpen} hints={!tapped} />
      ))}
    </div>
  );
}
