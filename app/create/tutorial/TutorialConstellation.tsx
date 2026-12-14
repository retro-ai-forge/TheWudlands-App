"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import { bookFont } from "@/app/lib/initialFont";
import { eclipticAt } from "@/app/lib/sky";
import { DISC, MilkyWay, R } from "@/app/main/welcome/MilkyWayDrawing";
import gem from "@/app/styles/gem.module.css";
import h from "@/app/styles/headings.module.css";
import styles from "./TutorialConstellation.module.css";

// The quests' constellations (TutorialWorkspace.tsx), drawn as the sky map draws
// a middle-sized figure the sky starts with - silver-grey dots on thin lines
// (SkyMap.tsx FigureDrawing, `set_pre`). One figure per set - 8, 8, 11 (Sets 3 and
// 4), 3 (Set 5), 30 stars - grown together from four seeds in the middle, in turns,
// each new star joined to the nearest of its own figure and drawn toward the others,
// so the figures wind around each other (the user's design, 2026-12-11; growSky); new
// every visit (they stay while the page is open), no lines crossing. A figure all
// gold is a set finished. Only counts carry
// meaning: as many stars gold as the player has finished quests - the first ones
// grown, so the gold is always one piece from the start, each figure before
// the next; those whose star a hero has claimed (on a hero's star map) only a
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
// not per star: a quest's star joins the sky once a hero claims it, and a
// constellation filled there brings the player a gift for any hero, as the big map's key says
// (Escape, Close or a click anywhere shut it - on the popup too, where a link still leads on).
// For a key account no wallet has signed in for, the upper right corner counts the
// quest stars its heroes hold of the 16 a key may give, "✦ 3/16" (decided 2026-12-11,
// backend tutorials.claim_open_stars): its star grey, the count gold once one is given,
// both gold and glowing strongly at 16/16. A click explains the limit, the gifts those stars fill, and where a wallet
// comes in (Quest 23, Keep your heroes).
// Nothing moves with reduced motion, off screen or in a hidden tab.

type Point = [number, number];
type Line = [number, number];
type Sky = {
  /** Every star, in the order they light: figure by figure. */
  stars: Point[];
  lines: Line[];
  /** Each figure's stars, as [first, end) in `stars`: a figure all gold glows. */
  figures: [number, number][];
  field: { x: number; y: number; r: number; o: number }[];
};

/** The picture's box (.night in the CSS shows it at the same 250 / 106). */
const VIEW_W = 250;
const VIEW_H = 106;
/** The figures, one per set (quests are done in order, so star n is quest n): Sets 1-3 are
 *  tutorials.json's (8, 8, 7), the third figure holds Set 4 too (4, a wallet needed), the
 *  small one Set 5 (3); both planned, docs/QUESTS.md. */
const SIZES = [8, 8, 11, 3];
/** Where stars may stand: clear of the edges (a gold star and its glow need room) and of a
 *  key player's counter in the upper right corner. */
const ROOM = { left: 12, right: 238, top: 12, bottom: 94 };
const COUNTER = { x: 212, y: 20 };
/** The seeds' box around the middle, half its width and height. */
const SEEDS = { x: 40, y: 15 };
/** How close two stars may come, and how far a new star lies from the one it grows from. */
const APART = 19;
const NEAR = { min: 21, max: 28 };
/** Now and then a longer line: this share of the new stars lies further out, where there is room. */
const FAR = { min: 32, max: 44, share: 0.25 };
/** How far a line stays from every star that isn't its own (a long one could pass right by: outside the current star's ring). */
const CLEAR = 11;
/** How strongly a new star seeks the other figures: per star of theirs within HUG_REACH. */
const HUG = 3;
const HUG_REACH = 34;
/** Places tried for each new star. */
const PLACES = 60;

const dist = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1]);

/** Whether two segments cross (touching at an end doesn't count). */
function crosses(p1: Point, p2: Point, p3: Point, p4: Point) {
  const side = (a: Point, b: Point, c: Point) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
  return side(p1, p2, p3) * side(p1, p2, p4) < 0 && side(p3, p4, p1) * side(p3, p4, p2) < 0;
}

/** How far a point lies from a line between two stars. */
function offLine(p: Point, a: Point, b: Point) {
  const [dx, dy] = [b[0] - a[0], b[1] - a[1]];
  const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)));
  return dist(p, [a[0] + t * dx, a[1] + t * dy]);
}

const inRoom = ([x, y]: Point) =>
  x >= ROOM.left && x <= ROOM.right && y >= ROOM.top && y <= ROOM.bottom && !(x > COUNTER.x && y < COUNTER.y);

/** The figures grown together (the user's design, 2026-12-11): four seed stars close together
 *  in the middle, then in turns each figure not yet full gets a new star near it - mostly
 *  near its newest, so it snakes - joined to its nearest star of the same figure (no line
 *  crossing or passing close by a star, at most three lines at a star, every star APART).
 *  Most lines are about as long, now and then one is longer (FAR). Of PLACES tried, the one
 *  with most stars of the other figures around wins (HUG, a little chance mixed in), so
 *  the figures wind around each other instead of each taking its own corner. Null when a
 *  figure finds no room (about 1 try in 20 grows them all, half a millisecond each). */
function growSky(rand: () => number): Omit<Sky, "field"> | null {
  const figures: { stars: Point[]; lines: [Point, Point][] }[] = SIZES.map(() => ({ stars: [], lines: [] }));
  const all: Point[] = [];
  const allLines: [Point, Point][] = [];
  for (const figure of figures) {
    let seed: Point | null = null;
    for (let tries = 0; tries < 200 && !seed; tries++) {
      const p: Point = [VIEW_W / 2 + (rand() * 2 - 1) * SEEDS.x, VIEW_H / 2 + (rand() * 2 - 1) * SEEDS.y];
      if (!all.some((q) => dist(p, q) < APART + 4)) seed = p;
    }
    if (!seed) return null;
    figure.stars.push(seed);
    all.push(seed);
  }
  while (figures.some((figure, n) => figure.stars.length < SIZES[n])) {
    for (const [n, figure] of figures.entries()) {
      if (figure.stars.length >= SIZES[n]) continue;
      const others = figures.filter((_, m) => m !== n).flatMap((f) => f.stars);
      let best: { p: Point; to: Point; score: number } | null = null;
      // A longer line that finds no room becomes one of the usual length.
      for (const { min, max } of rand() < FAR.share ? [FAR, NEAR] : [NEAR]) {
        if (best) break;
        for (let tries = 0; tries < PLACES; tries++) {
          const { stars } = figure;
          const from =
            tries < (PLACES * 2) / 3
              ? stars[stars.length - 1 - Math.floor(rand() * Math.min(2, stars.length))]
              : stars[Math.floor(rand() * stars.length)];
          const angle = rand() * Math.PI * 2;
          const length = min + rand() * (max - min);
          const p: Point = [from[0] + Math.cos(angle) * length, from[1] + Math.sin(angle) * length];
          if (!inRoom(p) || all.some((q) => dist(p, q) < APART)) continue;
          const to = stars.reduce((near, q) => (dist(q, p) < dist(near, p) ? q : near));
          if (dist(to, p) < min) continue;
          if (allLines.some(([u, v]) => (u !== to && v !== to && crosses(u, v, to, p)) || offLine(p, u, v) < CLEAR)) continue;
          if (all.some((q) => q !== to && offLine(q, to, p) < CLEAR)) continue;
          if (figure.lines.filter(([u, v]) => u === to || v === to).length >= 3) continue;
          const score = HUG * others.filter((q) => dist(q, p) < HUG_REACH).length + rand() * 1.5;
          if (!best || score > best.score) best = { p, to, score };
        }
      }
      if (!best) return null;
      figure.stars.push(best.p);
      figure.lines.push([best.to, best.p]);
      all.push(best.p);
      allLines.push([best.to, best.p]);
    }
  }
  // In lighting order: figure by figure, each in the order its stars grew (one piece).
  const stars = figures.flatMap((f) => f.stars);
  const index = new Map(stars.map((p, i) => [p, i]));
  const ranges: [number, number][] = [];
  let first = 0;
  for (const figure of figures) {
    ranges.push([first, first + figure.stars.length]);
    first += figure.stars.length;
  }
  return {
    stars,
    lines: figures.flatMap((f) => f.lines.map(([u, v]): Line => [index.get(u)!, index.get(v)!])),
    figures: ranges,
  };
}

/** A seeded random number source (mulberry32): if growing at random keeps failing, the
 *  first seed that grows every figure gives the sky - always the same, always found. */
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
    for (let i = 0; i < 400 && !sky; i++) sky = growSky(Math.random);
    for (let seed = 1; !sky; seed++) sky = growSky(seeded(seed));
    const { stars, lines, figures } = sky;
    thisVisit = { stars, lines, figures, field: scatterField(Math.random, stars) };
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
  keyStars,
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
  /** A free login (key account): how many quest stars it may give its heroes. Null for a wallet. */
  keyStars?: { limit: number } | null;
}) {
  const aboutRef = useRef<HTMLDialogElement>(null);
  const keyRef = useRef<HTMLDialogElement>(null);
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
      {keyStars && (
        <button
          type="button"
          className={`${styles.keyStars} ${bookFont} ${
            claimed >= keyStars.limit ? styles.keyStarsFull : claimed > 0 ? styles.keyStarsGiven : ""
          }`}
          onClick={() => keyRef.current?.showModal()}
          aria-haspopup="dialog"
          aria-label={`Quest stars on a free login: ${claimed} of ${keyStars.limit} given to your heroes. Why only ${keyStars.limit}`}
        >
          <svg viewBox="-10 -10 20 20" className={styles.keyStarIcon} aria-hidden="true">
            <path d={starPath(0, 0, 9)} />
          </svg>
          {claimed}/{keyStars.limit}
        </button>
      )}
      {keyStars && (
        <dialog ref={keyRef} className={styles.about} onClick={() => keyRef.current?.close()} aria-labelledby={`${glowId}-key`}>
          <h2 id={`${glowId}-key`} className={`${h.sub} ${styles.aboutTitle}`}>Stars on a free login</h2>
          <p className={styles.aboutText}>
            {claimed >= keyStars.limit
              ? `Your heroes hold all ${keyStars.limit} quest stars a free login gives.`
              : `Your heroes hold ${claimed} of the ${keyStars.limit} quest stars a free login gives.`}{" "}
            Every quest after that still earns its star: it waits here, none lost, and joins your sky once a
            wallet has signed in.
            {lit > claimed && claimed < keyStars.limit && (
              <> {lit - claimed} wait{lit - claimed === 1 ? "s" : ""} for a hero now - open a hero&apos;s star map to give {lit - claimed === 1 ? "it" : "them"}.</>
            )}
          </p>
          <p className={styles.aboutText}>
            Quest 23 moves your free login into a wallet - or do it now in{" "}
            <Link href="/guide/wallet" className={styles.aboutLink}>Keep your heroes</Link>.
          </p>
          <button type="button" className={styles.aboutClose} onClick={() => keyRef.current?.close()}>
            Close
          </button>
        </dialog>
      )}
      <dialog ref={aboutRef} className={styles.about} onClick={() => aboutRef.current?.close()} aria-labelledby={`${glowId}-about`}>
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
        {/* "n of 16" on a free login (the stars it may give), "n of 30" with a wallet. */}
        <p className={styles.aboutText}>
          {loggedIn ? (
            <>
              <strong>
                {keyStars ? Math.min(claimed, keyStars.limit) : claimed} of {keyStars ? keyStars.limit : stars.length}
              </strong>{" "}
              quest stars given to your heroes{lit > claimed ? `, ${lit - claimed} waiting` : ""}
              {keyStars ? (
                <>
                  {" "}(<Link href="/guide/wallet" className={styles.aboutLink}>connect a wallet</Link> to earn more).
                </>
              ) : (
                "."
              )}
            </>
          ) : (
            "Log in to earn your stars."
          )}
        </p>
        <p className={styles.aboutText}>
          <strong>The gift:</strong> each quest&apos;s star joins your sky once a hero claims it. Fill a whole
          constellation there with gold, and you receive a gift for any of your heroes (coming soon).
        </p>
        <button type="button" className={styles.aboutClose} onClick={() => aboutRef.current?.close()}>
          Close
        </button>
      </dialog>
    </figure>
  );
}
