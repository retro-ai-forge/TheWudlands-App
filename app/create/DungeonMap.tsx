"use client";

import { useEffect, useMemo, useRef, useState, useSyncExternalStore, type KeyboardEvent } from "react";
import { bookFont } from "@/app/lib/initialFont";
import h from "@/app/styles/headings.module.css";
import { drawDungeon, GENRE_NAMES, neighbours, shortestWay, START, type Dungeon, type GenreId } from "./dungeon";
import styles from "./DungeonMap.module.css";

// The genres of the Wudlands as an old adventure's dungeon map: rooms are genres,
// corridors the ways from story to story (dungeon.ts). A hero walks from room to
// room with a pencil line behind, and the line under the map says what one story
// leaves for the next. A tap sends the hero to a room; with the keyboard the arrows
// choose a room and Enter sends. Every visit draws the map in one of three inks, on
// old paper, night blue or blood red.
//
// Two layers: the drawing below never changes, so only the light one above it - the
// names, the pencil, the hero - is painted while the hero walks.

/** The map's inks, one picked at random per visit (DungeonMap.module.css). */
const INKS = ["paper", "night", "crimson"] as const;
type Ink = (typeof INKS)[number];

const NARROW = "(max-width: 640px)";
const onWidth = (changed: () => void) => {
  const mq = window.matchMedia(NARROW);
  mq.addEventListener("change", changed);
  return () => mq.removeEventListener("change", changed);
};

// The pencil line: so many passages stay, the older the paler.
const KEPT = 8;
// Between two walks, and after a tap before the hero wanders on alone.
const REST_MS = 1900;
const REST_AFTER_TAP_MS = 9000;

interface Step {
  from: string | null;
  to: string;
  line: string;
}

export default function DungeonMap() {
  // Drawn in the browser only (the server can't know the width or the ink); its
  // place is kept free, and the names are in the list below for everyone else.
  const narrow = useSyncExternalStore(onWidth, () => window.matchMedia(NARROW).matches, () => null);
  const [ink, setInk] = useState<Ink>("night");
  useEffect(() => setInk(INKS[Math.floor(Math.random() * INKS.length)]), []);
  const dungeon = useMemo(() => (narrow === null ? null : drawDungeon(narrow)), [narrow]);

  return (
    <figure className={`${styles.map} ${styles[ink]} ${bookFont}`}>
      <figcaption className={h.visuallyHidden}>Dark fantasy in the Wudlands: {GENRE_NAMES.join(", ")}.</figcaption>
      <div className={styles.sheet}>{dungeon && <Drawing dungeon={dungeon} />}</div>
      {dungeon ? <Walk key={String(dungeon.narrow)} dungeon={dungeon} /> : <p className={styles.line} aria-hidden="true" />}
    </figure>
  );
}

// ── The drawing ─────────────────────────────────────────────────────────────

function Drawing({ dungeon: d }: { dungeon: Dungeon }) {
  const { width, height, narrow } = d;
  const edge = narrow ? 4 : 7;
  const right = width - (narrow ? 20 : 46);
  const high = narrow ? 28 : 34;
  return (
    <svg viewBox={`0 0 ${width} ${height}`} className={styles.layer} aria-hidden="true">
      <defs>
        <pattern id="dungeon-squares" width={d.square} height={d.square} patternUnits="userSpaceOnUse">
          <path d={`M${d.square} 0H0V${d.square}`} fill="none" stroke="var(--squares)" />
        </pattern>
        <mask id="dungeon-floor">
          <path d={d.floors} fill="white" />
          <path d={d.corridors} fill="none" stroke="white" strokeWidth={d.corridor} />
        </mask>
        <radialGradient id="dungeon-age" cy="0.45" r="0.75">
          <stop offset="0.55" stopColor="var(--age)" stopOpacity="0" />
          <stop offset="1" stopColor="var(--age)" stopOpacity="0.38" />
        </radialGradient>
        <linearGradient id="dungeon-fold">
          <stop offset="0" stopColor="black" stopOpacity="0" />
          <stop offset="0.47" stopColor="black" stopOpacity="0.1" />
          <stop offset="0.5" stopColor="white" stopOpacity="0.13" />
          <stop offset="0.56" stopColor="black" stopOpacity="0" />
        </linearGradient>
      </defs>
      <rect width={width} height={height} fill="var(--rock)" />
      <path d={d.hatch} fill="none" stroke="var(--hatch)" strokeWidth={narrow ? 0.8 : 1} strokeLinecap="round" opacity="0.8" />
      <path d={d.secret} fill="none" stroke="var(--rock)" strokeWidth={d.corridor + 4} />
      <path d={d.secret} fill="none" stroke="var(--wall)" strokeWidth={narrow ? 1.4 : 2} strokeDasharray={narrow ? "3 3" : "5 4"} />
      {/* Walls first, all of them, then the floors over them: what is left is the
          outline of rooms and corridors together. */}
      <path d={d.corridors} fill="none" stroke="var(--wall)" strokeWidth={d.corridor + 2 * d.wall} />
      <path d={d.floors} fill="var(--wall)" stroke="var(--wall)" strokeWidth={2 * d.wall} strokeLinejoin="round" />
      <path d={d.corridors} fill="none" stroke="var(--floor)" strokeWidth={d.corridor} />
      <path d={d.floors} fill="var(--floor)" />
      <rect width={width} height={height} fill="url(#dungeon-squares)" mask="url(#dungeon-floor)" />
      {d.pillars.map(([x, y]) => (
        <circle key={`${x} ${y}`} cx={x} cy={y} r={narrow ? 2 : 3} fill="var(--wall)" />
      ))}
      <path d={d.stairs} fill="none" stroke="var(--wall)" strokeWidth="1.6" />
      {d.rooms.map((r) => r.thing && (
        <path
          key={r.id}
          d={r.thing.d}
          transform={`translate(${r.thing.x} ${r.thing.y}) scale(${narrow ? 0.62 : 0.86})`}
          fill="none"
          stroke="var(--wall)"
          strokeWidth="1.5"
          strokeLinejoin="round"
          opacity="0.85"
        />
      ))}
      {/* The sheet: folded once, darker at its edges, a frame, its title, a compass. */}
      <rect x={width * 0.41} width={width * 0.18} height={height} fill="url(#dungeon-fold)" />
      <rect width={width} height={height} fill="url(#dungeon-age)" />
      <rect x={edge} y={edge} width={width - 2 * edge} height={height - 2 * edge} fill="none" stroke="var(--wall)" strokeWidth="1.4" />
      <text x={narrow ? 14 : 28} y={narrow ? 35 : 43} fontSize={narrow ? 25 : 34} fill="var(--name)">Dark fantasy</text>
      <text x={right - (narrow ? 22 : 32)} y={high + 5} fontSize={narrow ? 11.5 : 14} textAnchor="end" fill="var(--name)">
        {narrow ? "Where stories meet" : "Level one: where stories meet. One square is ten feet."}
      </text>
      <g transform={`translate(${right} ${high}) scale(${narrow ? 0.75 : 1})`} stroke="var(--wall)" fill="var(--wall)">
        <path d="M0 -20L3.4 0L0 20L-3.4 0Z" />
        <path d="M-15 0L0 -2.6L15 0L0 2.6Z" fill="none" />
      </g>
    </svg>
  );
}

// ── The names, the pencil and the hero ──────────────────────────────────────

function Walk({ dungeon: d }: { dungeon: Dungeon }) {
  const { narrow } = d;
  const box = useRef<SVGSVGElement>(null);
  const pencil = useRef<SVGGElement>(null);
  const hero = useRef<SVGGElement>(null);
  const send = useRef<(to: GenreId) => void>(() => {});
  // Set while the keyboard is in the map: the hero waits for it.
  const held = useRef(false);
  const [step, setStep] = useState<Step>({ from: null, to: nameOf(d, START), line: "Tap a room to send the hero there." });
  const [been, setBeen] = useState<GenreId[]>([START]);
  const [chosen, setChosen] = useState<GenreId>(START);

  useEffect(() => {
    const svg = box.current;
    const lines = pencil.current;
    const mark = hero.current;
    if (!svg || !lines || !mark) return;
    const near = neighbours(d.passages);
    const still = window.matchMedia("(prefers-reduced-motion: reduce)");
    let at: GenreId = START;
    let before: GenreId | null = null;
    let way: GenreId[] = [];
    let goal: GenreId | null = null;
    let walking = false;
    let inView = false;
    let restUntil = 0;
    let timer = 0;
    let frame = 0;

    const later = (ms: number) => {
      window.clearTimeout(timer);
      timer = window.setTimeout(next, ms);
    };

    function next() {
      if (walking) return;
      if (goal) {
        way = shortestWay(near, at, goal);
        goal = null;
      }
      if (!way.length) {
        if (!inView || still.matches || document.hidden || held.current || performance.now() < restUntil) return later(700);
        const on = near[at].filter((n) => n.to !== before);
        const choice = on.length ? on : near[at];
        way = [choice[Math.floor(Math.random() * choice.length)].to];
      }
      const to = way.shift()!;
      walk(to, way.length ? 0.55 : 1);
    }

    function walk(to: GenreId, haste: number) {
      const passage = d.passages[near[at].find((n) => n.to === to)!.by];
      const from = at;
      walking = true;
      setStep({ from: nameOf(d, from), to: nameOf(d, to), line: passage.line });

      const line = document.createElementNS("http://www.w3.org/2000/svg", "path");
      line.setAttribute("d", passage.a === from ? passage.walk : passage.walkBack);
      lines!.append(line);
      const drawn = [...lines!.children] as SVGPathElement[];
      drawn.slice(0, -KEPT).forEach((old) => old.remove());
      drawn.slice(-KEPT).reverse().forEach((l, age) => (l.style.opacity = String(1 - age / KEPT)));

      const length = line.getTotalLength();
      const [dash, gap] = narrow ? [4, 3] : [6, 4];
      const time = still.matches ? 1 : Math.max(500, (length / (narrow ? 95 : 150)) * 1000) * haste;
      let begun = 0;
      const draw = (now: number) => {
        begun ||= now;
        const done = Math.min(1, (now - begun) / time);
        const far = length * done;
        const spot = line.getPointAtLength(far);
        mark!.setAttribute("transform", `translate(${spot.x.toFixed(1)} ${spot.y.toFixed(1)})`);
        // The dashes up to the hero, then nothing.
        let dashes = "";
        for (let x = 0; x < far; x += dash + gap) dashes += `${Math.min(dash, far - x).toFixed(1)} ${gap} `;
        line.setAttribute("stroke-dasharray", `${dashes}0 ${2 * length}`);
        if (done < 1) {
          frame = requestAnimationFrame(draw);
          return;
        }
        line.setAttribute("stroke-dasharray", `${dash} ${gap}`);
        before = from;
        at = to;
        walking = false;
        setBeen((rooms) => [...rooms.filter((r) => r !== to), to].slice(-6));
        later(way.length || goal ? 120 : REST_MS);
      };
      frame = requestAnimationFrame(draw);
    }

    send.current = (to) => {
      restUntil = performance.now() + REST_AFTER_TAP_MS;
      way = [];
      goal = to;
      if (!walking) next();
    };

    const eye = new IntersectionObserver((entries) => (inView = entries[entries.length - 1].isIntersecting));
    eye.observe(svg);
    later(REST_MS);
    return () => {
      window.clearTimeout(timer);
      cancelAnimationFrame(frame);
      eye.disconnect();
      lines.replaceChildren();
      send.current = () => {};
    };
  }, [d, narrow]);

  // The arrows choose the next room in their direction, Enter sends the hero.
  const onKey = (e: KeyboardEvent, id: GenreId) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      send.current(id);
      return;
    }
    const by = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1] }[e.key];
    if (!by) return;
    e.preventDefault();
    const here = d.rooms.find((r) => r.id === id)!;
    const there = d.rooms.find((r) => r.column === here.column + by[0] && r.row === here.row + by[1]);
    if (!there) return;
    setChosen(there.id);
    box.current?.querySelector<SVGGElement>(`[data-room="${there.id}"]`)?.focus();
  };

  const size = narrow ? 12.6 : 16.5;
  return (
    <>
      <svg
        ref={box}
        viewBox={`0 0 ${d.width} ${d.height}`}
        className={`${styles.layer} ${styles.above}`}
        role="group"
        aria-label="Map of the genres. Arrow keys choose a room, Enter sends the hero there."
        onFocus={(e) => (held.current = e.target.matches(":focus-visible"))}
        onBlur={() => (held.current = false)}
      >
        {d.secretDoors.map(([x, y]) => (
          <text key={`${x} ${y}`} x={x} y={y + (narrow ? 3.4 : 4.6)} fontSize={narrow ? 11 : 14} className={`${styles.number} ${styles.overFloor}`}>S</text>
        ))}
        <g ref={pencil} fill="none" stroke="var(--pencil)" strokeWidth={narrow ? 2 : 2.8} strokeLinecap="round" />
        {d.rooms.map((r) => {
          const top = r.y - (r.lines.length - 1) * size * 0.52 + size * 0.28;
          return (
            <g
              key={r.id}
              data-room={r.id}
              role="button"
              tabIndex={r.id === chosen ? 0 : -1}
              aria-label={r.lines.join(" ")}
              className={styles.room}
              onClick={() => {
                setChosen(r.id);
                send.current(r.id);
              }}
              onKeyDown={(e) => onKey(e, r.id)}
            >
              <path d={r.outline} className={`${styles.floor} ${been.includes(r.id) ? styles.been : ""}`} />
              <text x={r.x} y={top - size * 0.98} fontSize={narrow ? 9.5 : 11.5} className={`${styles.number} ${styles.overFloor}`}>{r.number}</text>
              {r.lines.map((line, i) => (
                <text key={line} x={r.x} y={top + i * size * 1.02} fontSize={size} className={`${styles.name} ${styles.overFloor}`}>{line}</text>
              ))}
            </g>
          );
        })}
        <g ref={hero} transform={`translate(${d.start[0]} ${d.start[1]})`} className={styles.hero}>
          <circle r={narrow ? 4.6 : 6.4} fill="var(--pencil)" stroke="var(--floor)" strokeWidth="2" />
          <circle r={narrow ? 1.6 : 2.2} fill="var(--floor)" />
        </g>
      </svg>
      <p className={styles.line}>
        <span className={styles.from}>
          {!step.from ? (
            <>The hero starts in <b>{step.to}</b></>
          ) : narrow ? (
            // Short enough for one row on a phone.
            <><b>{step.from}</b> &rarr; <b>{step.to}</b></>
          ) : (
            <>From <b>{step.from}</b> to <b>{step.to}</b></>
          )}
        </span>
        <span className={styles.saying}>{step.line}</span>
      </p>
    </>
  );
}

const nameOf = (d: Dungeon, id: GenreId) => d.rooms.find((r) => r.id === id)!.lines.join(" ");
