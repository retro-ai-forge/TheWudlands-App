"use client";

import { useEffect, useId, useRef, useState } from "react";
import { eclipticAt } from "@/app/lib/sky";
import { DISC, MilkyWay, R } from "@/app/main/welcome/MilkyWayDrawing";
import gem from "@/app/styles/gem.module.css";
import h from "@/app/styles/headings.module.css";
import styles from "./TutorialConstellation.module.css";

// The quests' constellations (TutorialWorkspace.tsx), drawn as the sky map draws
// a middle-sized figure the sky starts with - silver-grey dots on thin lines
// (SkyMap.tsx FigureDrawing, `set_pre`). Two figures of 15 stars, 30 in all
// (decided 2026-12-10, not tied to the quests' sets), new every visit (they stay
// while the page is open): the first in the upper left, the second in the lower
// right, each grown from a star near its area's left edge toward the right, each
// star joined to one already there, as the map's figures are. Only counts carry
// meaning: as many stars gold as the player has finished quests - the first ones
// grown, so the gold is always one piece from the start, the first figure before
// the second; those whose star a hero has claimed (on a hero's star map) only a
// gold outline, hollow - their light went to the hero - and those still waiting
// full gold, pulsing slowly - and the next one is the current star, with a softly
// breathing glow and now and then catching the light like the gate plaque's gem
// (gem.module.css): a white and a blue star-glint and the red heartbeat. A line
// between two gold stars turns gold; a figure all gold glows. A star lit during
// the visit flares once. As on the big map (SkyMap.tsx Sparkles, its glint),
// one of the stars still waiting sparkles now and then - less often than there. Behind it all a
// stretch of the big map's Milky Way (its North disc, narrow and faint, at 115%
// of the map's scale) turns very slowly, once in 4 minutes, about the point
// where the band comes nearest the disc's middle - so it tilts and sweeps
// through the picture. The browser turns it as a picture (its own layer).
// A click on the picture opens a small popup: what the stars mean, and the gift -
// not per star: a quest's star joins the sky of the hero who claims it, and a
// constellation filled there brings that hero a gift, as the big map's key says
// (Escape or Close shut it, as the big map's dialog).
// Nothing moves with reduced motion, off screen or in a hidden tab.

type Point = [number, number];
type Line = [number, number];
type Sky = {
  /** Every star, in the order they light: the first figure's, then the second's. */
  stars: Point[];
  lines: Line[];
  /** Each figure's stars, as [first, end) in `stars`: a figure all gold glows. */
  figures: [number, number][];
  field: { x: number; y: number; r: number; o: number }[];
};

/** The picture's box: 250 x 125, shown 2:1. */
const VIEW_W = 250;
const VIEW_H = 125;
/** The figures (decided 2026-12-10: two, 30 stars, not tied to the quests' sets - the stars
 *  light one after another, the first figure, then the second): where each may stand, clear of
 *  the edges (a gold star and its glow need room) - the first upper left, the second lower
 *  right - and how wide each must reach. */
const FIGURES = [
  { left: 14, right: 170, top: 12, bottom: 62 },
  { left: 80, right: 238, top: 64, bottom: 113 },
];
const MIN_SPAN = 120;
/** Every figure has this many stars. */
const STAR_COUNT = 15;
/** Line lengths, and how close two stars may come (also of different figures), as on the sky map. */
const STEP = { min: 20, max: 28 };
const APART = 19;

const dist = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1]);

/** Whether two segments cross (touching at an end doesn't count). */
function crosses(p1: Point, p2: Point, p3: Point, p4: Point) {
  const side = (a: Point, b: Point, c: Point) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
  return side(p1, p2, p3) * side(p1, p2, p4) < 0 && side(p3, p4, p1) * side(p3, p4, p2) < 0;
}

type Area = (typeof FIGURES)[number];

/** One figure in its area: grown star by star, mostly rightward from the area's left edge,
 *  with at most one small loop, kept APART from the stars of figures already there. */
function growFigure(rand: () => number, area: Area, others: Point[]): { stars: Point[]; lines: Line[] } | null {
  const stars: Point[] = [[area.left + rand() * 10, (area.top + area.bottom) / 2 - 10 + rand() * 20]];
  if (others.some((s) => dist(s, stars[0]) < APART)) return null;
  const lines: Line[] = [];
  const degree = (i: number) => lines.filter(([a, b]) => a === i || b === i).length;
  const free = (from: Point, to: Point, ends: number[]) =>
    !lines.some(([a, b]) => !ends.includes(a) && !ends.includes(b) && crosses(stars[a], stars[b], from, to));
  let looped = false;
  while (stars.length < STAR_COUNT) {
    let placed = false;
    for (let tries = 0; tries < 80 && !placed; tries++) {
      // Grow mostly from one of the three stars furthest right, so the figure crosses its area.
      const byX = stars.map((s, i) => [s[0], i] as const).sort((a, b) => b[0] - a[0]);
      const parent = rand() < 0.7 ? byX[Math.floor(rand() * Math.min(3, byX.length))][1] : Math.floor(rand() * stars.length);
      if (degree(parent) >= 3) continue;
      const angle = (rand() * 2 - 1) * Math.PI * 0.42 + (rand() < 0.12 ? Math.PI : 0);
      const length = STEP.min + rand() * (STEP.max - STEP.min);
      const p: Point = [stars[parent][0] + Math.cos(angle) * length, stars[parent][1] + Math.sin(angle) * length];
      if (p[0] < area.left || p[0] > area.right || p[1] < area.top || p[1] > area.bottom) continue;
      if (stars.some((s) => dist(s, p) < APART) || others.some((s) => dist(s, p) < APART)) continue;
      if (!free(stars[parent], p, [parent])) continue;
      stars.push(p);
      const added = stars.length - 1;
      lines.push([parent, added]);
      placed = true;
      // Now and then (once) the new star also joins a near one: a small loop.
      if (!looped && stars.length > 5 && rand() < 0.08) {
        const other = stars.findIndex(
          (s, i) => i !== parent && i !== added && dist(s, p) <= STEP.max + 4 && degree(i) < 3 && free(s, p, [i, added]),
        );
        if (other >= 0) {
          lines.push([other, added]);
          looped = true;
        }
      }
    }
    if (!placed) return null;
  }
  const xs = stars.map((s) => s[0]);
  return Math.max(...xs) - Math.min(...xs) >= MIN_SPAN ? { stars, lines } : null;
}

/** Both figures, or null when one doesn't grow (about 1 try in 5 succeeds). */
function growSky(rand: () => number): Omit<Sky, "field"> | null {
  const sky: Omit<Sky, "field"> = { stars: [], lines: [], figures: [] };
  for (const area of FIGURES) {
    const figure = growFigure(rand, area, sky.stars);
    if (!figure) return null;
    const first = sky.stars.length;
    sky.stars.push(...figure.stars);
    sky.lines.push(...figure.lines.map(([a, b]): Line => [a + first, b + first]));
    sky.figures.push([first, sky.stars.length]);
  }
  return sky;
}

/** A seeded random number source (mulberry32): if growing at random keeps failing, the
 *  first seed that grows both figures gives the sky - always the same, always found. */
function seeded(seed: number) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Small background stars, as on the sky map: faint, scattered, none on the figures. */
function scatterField(rand: () => number, stars: Point[]): Sky["field"] {
  const field: Sky["field"] = [];
  for (let tries = 0; field.length < 60 && tries < 3000; tries++) {
    const p: Point = [rand() * VIEW_W, 1 + rand() * (VIEW_H - 2)];
    if (stars.some((s) => dist(s, p) < 9)) continue;
    field.push({ x: p[0], y: p[1], r: 0.35 + rand() * 0.6, o: 0.12 + rand() * 0.25 });
  }
  return field;
}

/** This visit's sky: made once, when the page first shows the figures (the browser only). */
let thisVisit: Sky | null = null;
function skyOfThisVisit(): Sky {
  if (!thisVisit) {
    let sky: Omit<Sky, "field"> | null = null;
    for (let i = 0; i < 200 && !sky; i++) sky = growSky(Math.random);
    for (let seed = 1; !sky; seed++) sky = growSky(seeded(seed));
    thisVisit = { ...sky, field: scatterField(Math.random, sky.stars) };
  }
  return thisVisit;
}

/** The Milky Way behind the figure: the North disc's band (milkyWay.ts) at this share of the
 *  picture's scale, centred on the band's point nearest the disc's middle (where the sun's
 *  way dips furthest in, way 90), in the map's drawing units. Its layer is twice the
 *  picture's width, square, so turned at any angle it still covers the picture. */
const MILKY_SCALE = 1.15;
const MILKY_SIDE = (2 * VIEW_W) / MILKY_SCALE;
const MILKY_AT: Point = (() => {
  const [x, y] = eclipticAt(0, 90);
  return [R + x * DISC, R + y * DISC];
})();

/** How often a waiting star sparkles: every 3.5 to 5.5 seconds (the big map: every 1.7). */
const SPARKLE_MS = { min: 3500, spread: 2000 };
const nextSparkle = () => SPARKLE_MS.min + Math.random() * SPARKLE_MS.spread;

/** A six-rayed star, the shape of the sky map's story stars (SkyMap.tsx `rays`). */
function starPath(x: number, y: number, size: number, count = 6, inner = 0.34) {
  const points = Array.from({ length: count * 2 }, (_, i) => {
    const a = (i * Math.PI) / count;
    const r = size * (i % 2 ? inner : 1);
    return `${(x + Math.sin(a) * r).toFixed(2)} ${(y - Math.cos(a) * r).toFixed(2)}`;
  });
  return `M${points.join("L")}Z`;
}

export default function TutorialConstellation({
  litCount,
  claimedCount,
  loggedIn,
  className,
}: {
  /** Placement from the page; the figure then runs from edge to edge, without its frame. */
  className?: string;
  /** How many quests the player has finished: that many stars gold, the next one current. */
  litCount: number;
  /** How many of those a hero has claimed: the first ones, drawn hollow. */
  claimedCount: number;
  /** Earning stars needs a login: the popup says so to a player who isn't. */
  loggedIn: boolean;
}) {
  const aboutRef = useRef<HTMLDialogElement>(null);
  const [{ stars, lines, figures, field }] = useState(skyOfThisVisit);
  const glowId = `tutorial-glow-${useId().replace(/:/g, "")}`;
  const lit = Math.min(litCount, stars.length);
  const claimed = Math.min(claimedCount, lit);

  // A star lit since the figure was first drawn flares once.
  const seen = useRef<number | null>(null);
  const [flaring, setFlaring] = useState<ReadonlySet<number>>(new Set());
  useEffect(() => {
    const before = seen.current;
    seen.current = lit;
    if (before === null || lit <= before) return;
    setFlaring(new Set(Array.from({ length: lit - before }, (_, i) => before + i)));
    const timer = window.setTimeout(() => setFlaring(new Set()), 2000);
    return () => window.clearTimeout(timer);
  }, [lit]);

  // Now and then a waiting star (not gold, not the current one) sparkles faintly, once.
  const svgRef = useRef<SVGSVGElement>(null);
  const stageRef = useRef<HTMLButtonElement>(null);
  const waiting = useRef(0);
  waiting.current = lit + 1;
  const [sparkle, setSparkle] = useState<{ n: number; i: number } | null>(null);
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let inView = false;
    let n = 0;
    let timer = 0;
    const tick = () => {
      if (inView && !document.hidden && waiting.current < stars.length) {
        n++;
        const from = waiting.current;
        setSparkle({ n, i: from + Math.floor(Math.random() * (stars.length - from)) });
      }
      timer = window.setTimeout(tick, nextSparkle());
    };
    const eye = new IntersectionObserver((entries) => {
      inView = entries[entries.length - 1].isIntersecting;
      // Off screen the Milky Way stops turning too.
      stageRef.current?.toggleAttribute("data-away", !inView);
    });
    if (svgRef.current) eye.observe(svgRef.current);
    timer = window.setTimeout(tick, nextSparkle());
    return () => {
      window.clearTimeout(timer);
      eye.disconnect();
    };
  }, [stars.length]);

  const isLit = (i: number) => i < lit;
  // A figure whose stars are all gold glows.
  const glowing = figures.filter(([, end]) => end <= lit);
  // The current star: the next to light. Its glow and ring in the drawing, its
  // glints laid over the picture (placed by the band shown).
  const spot = lit < stars.length ? stars[lit] : null;
  const line = ([a, b]: [number, number]) =>
    `M${stars[a][0].toFixed(1)} ${stars[a][1].toFixed(1)}L${stars[b][0].toFixed(1)} ${stars[b][1].toFixed(1)}`;
  const goldLines = lines.filter(([a, b]) => isLit(a) && isLit(b));
  const greyLines = lines.filter(([a, b]) => !(isLit(a) && isLit(b)));

  return (
    <figure className={`${styles.figure} ${className ? `${styles.edgeToEdge} ${className}` : ""}`}>
      <button
        type="button"
        ref={stageRef}
        className={styles.stage}
        onClick={() => aboutRef.current?.showModal()}
        aria-haspopup="dialog"
        aria-label={`The quests' constellations: ${lit} of ${stars.length} stars lit. What the stars mean`}
      >
        <svg
          className={styles.milkyTurn}
          viewBox={`${(MILKY_AT[0] - MILKY_SIDE / 2).toFixed(1)} ${(MILKY_AT[1] - MILKY_SIDE / 2).toFixed(1)} ${MILKY_SIDE.toFixed(1)} ${MILKY_SIDE.toFixed(1)}`}
          aria-hidden="true"
        >
          <MilkyWay disc={0} clip={false} />
        </svg>
        <svg
          ref={svgRef}
          className={styles.night}
          viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
          role="img"
          aria-label={`The quests' constellations: ${lit} of ${stars.length} stars lit`}
        >
          <defs>
            <radialGradient id={glowId}>
              <stop offset="0" stopColor="currentColor" stopOpacity="0.75" />
              <stop offset="1" stopColor="currentColor" stopOpacity="0" />
            </radialGradient>
            <radialGradient id={`${glowId}-here`} className={styles.hereColour}>
              <stop offset="0" stopColor="currentColor" stopOpacity="0.7" />
              <stop offset="0.5" stopColor="currentColor" stopOpacity="0.25" />
              <stop offset="1" stopColor="currentColor" stopOpacity="0" />
            </radialGradient>
          </defs>
          {field.map((f, i) => (
            <circle key={`f${i}`} cx={f.x.toFixed(1)} cy={f.y.toFixed(1)} r={f.r.toFixed(2)} opacity={f.o.toFixed(2)} className={styles.field} />
          ))}
          {glowing.map(([first, end]) => (
            <path
              key={`glow${first}`}
              d={lines.filter(([a]) => a >= first && a < end).map(line).join("")}
              className={styles.goldGlow}
            />
          ))}
          <path d={greyLines.map(line).join("")} className={styles.line} />
          <path d={goldLines.map(line).join("")} className={`${styles.line} ${styles.goldLine}`} />
          {stars.map(([x, y], i) =>
            isLit(i) && i < claimed ? (
              // Claimed: its light went to a hero - a gold outline, hollow.
              <path key={i} d={starPath(x, y, 5.5)} className={styles.hollow} />
            ) : isLit(i) ? (
              // Waiting for a hero: full gold, pulsing slowly.
              <g key={i} className={`${styles.gold} ${styles.waitingGold} ${flaring.has(i) ? styles.flare : ""}`} style={{ transformOrigin: `${x}px ${y}px` }}>
                <circle cx={x} cy={y} r={20} fill={`url(#${glowId})`} className={styles.halo} />
                <path d={starPath(x, y, 5.5)} className={styles.goldStar} />
              </g>
            ) : (
              <circle key={i} cx={x.toFixed(1)} cy={y.toFixed(1)} r={i === lit ? 2.3 : 1.9} className={styles.dot} />
            ),
          )}
          {sparkle && sparkle.i > lit && sparkle.i < stars.length && (
            <path key={sparkle.n} d={starPath(stars[sparkle.i][0], stars[sparkle.i][1], 8, 4, 0.2)} className={styles.sparkle} />
          )}
          {spot && (
            <>
              {/* A soft glow that breathes slowly, under the glints. */}
              <circle cx={spot[0]} cy={spot[1]} r={16} fill={`url(#${glowId}-here)`} className={styles.here} />
              <circle cx={spot[0]} cy={spot[1]} r={9} className={styles.ring} />
            </>
          )}
        </svg>
        {spot && (
          <span
            className={styles.glints}
            style={{ left: `${(spot[0] / VIEW_W) * 100}%`, top: `${(spot[1] / VIEW_H) * 100}%` }}
            aria-hidden="true"
          >
            <i className={`${gem.glint} ${gem.pale} ${styles.white}`} />
            <i className={`${gem.glint} ${gem.pale} ${styles.blue}`} />
            <span className={styles.softRed}>
              <i className={`${gem.glint} ${gem.blood}`} />
            </span>
          </span>
        )}
      </button>
      <dialog ref={aboutRef} className={styles.about} aria-labelledby={`${glowId}-about`}>
        <h2 id={`${glowId}-about`} className={`${h.sub} ${styles.aboutTitle}`}>The quests&apos; stars</h2>
        <ul className={styles.key}>
          <li>
            <svg viewBox="-10 -10 20 20" className={styles.keyIcon} aria-hidden="true">
              <path d={starPath(0, 0, 8)} className={`${styles.gold} ${styles.goldStar}`} />
            </svg>
            <span>
              Every finished quest adds a star to the sky of one of your heroes. A full gold star still waits:
              open a hero&apos;s star map to give it.
            </span>
          </li>
          <li>
            <svg viewBox="-10 -10 20 20" className={styles.keyIcon} aria-hidden="true">
              <path d={starPath(0, 0, 8)} className={styles.hollow} />
            </svg>
            <span>A hollow star: its light went to your hero.</span>
          </li>
          <li>
            <svg viewBox="-10 -10 20 20" className={styles.keyIcon} aria-hidden="true">
              <circle r={8} className={styles.keyGlow} />
              <circle r={2.6} className={styles.keyHere} />
            </svg>
            <span>The glowing star: your next quest.</span>
          </li>
          <li>
            <svg viewBox="-10 -10 20 20" className={styles.keyIcon} aria-hidden="true">
              <circle r={2.2} className={styles.dot} />
            </svg>
            <span>Silver stars: the quests still waiting.</span>
          </li>
        </ul>
        <p className={styles.aboutText}>
          {loggedIn
            ? `${lit} of ${stars.length} stars lit${lit > claimed ? `, ${lit - claimed} waiting for a hero` : ""}.`
            : "Log in to earn your stars."}{" "}
          The figures are new every visit - the count stays yours.
        </p>
        <p className={styles.aboutText}>
          <strong>The gift:</strong> each quest&apos;s star joins the sky of the hero who claims it. Fill a whole
          constellation there with gold, and that hero receives a gift (coming soon).
        </p>
        <button type="button" className={styles.aboutClose} onClick={() => aboutRef.current?.close()}>
          Close
        </button>
      </dialog>
    </figure>
  );
}
