import { memo, useEffect, useId, useMemo, useRef, useState, type MouseEvent, type ReactNode } from "react";
import { BIRTHSIGNS } from "@/app/lib/characterOptions";
import { bookFont } from "@/app/lib/initialFont";
import { scriptFont } from "@/app/lib/scriptFont";
import {
  border, CORE_RADIUS, distanceTo, ecliptic, FIGURES, nameArc, openFigures, regionAt, REGIONS, storyState, within,
  type Figure, type LifeStar, type Point, type Sky, type StoryStar, type StoryState,
} from "@/app/lib/sky";
import h from "@/app/styles/headings.module.css";
import styles from "./SkyMap.module.css";

// The sky of souls (ARCHITECTURE.md "The sky of souls"; the figures are in
// backend/data/sky.json, app/lib/sky.ts): one map per player, shown below a hero's
// stats and, for all heroes, in place of the soul slots. Each hero has a life star near
// their birth sign - silver, gold while a story of theirs is a success, red when dead,
// grey once deleted - and the birth signs of the living glow. Each lived story has a
// star in a figure, in the colour of its last run (until players can start adventures
// only an admin's test buttons add some, SkyTest.tsx).
//
// Each region shows its open figures, the first a birth sign; the stars of the others
// are only loose stars. The sky rests; every few seconds one star wakes with its name
// (a hero's with their sign), and one region's name, and fades again. A tap names what
// is there at once: a star, a figure with its region, or the region.
//
// Two layers, so the disc isn't painted again when something fades above it.

// The drawing is 400 wide: the sky, then a ring with degrees, then the rim.
const R = 200;
const RIM = 198.5;
const DISC = 179;
// Names stay inside this.
const EDGE = 176;
const at = ([x, y]: Point) => `${(R + x * DISC).toFixed(1)} ${(R + y * DISC).toFixed(1)}`;
const path = (points: Point[]) => `M${points.map(at).join("L")}`;

const WAKE_FIRST_MS = 1500;
const WAKE_EVERY_MS = 8000;
const AWAKE_MS = 4600;
// A tapped star may have more to read.
const TAPPED_MS = 7000;

// Small stars behind the figures: few bright, many dim, as in a real sky. The same
// for everyone (seeded).
const FIELD = [0, 1].map((disc) => {
  let seed = 11 + disc;
  const next = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  next();
  return Array.from({ length: 240 }, () => {
    const a = next() * 2 * Math.PI;
    const r = Math.sqrt(next()) * 0.98;
    return { x: R + Math.cos(a) * r * DISC, y: R + Math.sin(a) * r * DISC, r: 0.28 + 0.8 * next() ** 5, bright: 0.16 + 0.4 * next() ** 2 };
  });
});

const TICKS = Array.from({ length: 144 }, (_, i) => {
  const a = (i * Math.PI) / 72;
  const point = (r: number) => `${(R + Math.cos(a) * r).toFixed(1)} ${(R + Math.sin(a) * r).toFixed(1)}`;
  return `M${point(DISC + 1)}L${point(i % 2 ? DISC + 3 : i % 4 ? DISC + 4.5 : DISC + 6)}`;
}).join("");

/** The night ground, the dashed ecliptic and the small stars - one picture, which on the
 *  big map turns; the rim with its numbers stays. */
function Field({ disc }: { disc: number }) {
  return (
    <>
      <circle cx={R} cy={R} r={RIM} fill={`url(#sky-ground-${disc})`} />
      <path d={path(ecliptic(disc))} className={styles.ecliptic} />
      {FIELD[disc].map((s, i) => (
        <circle key={i} cx={s.x.toFixed(1)} cy={s.y.toFixed(1)} r={s.r.toFixed(2)} className={styles.star} opacity={s.bright.toFixed(2)} />
      ))}
    </>
  );
}

/** What never changes on a disc; `turning`: its ground and small stars are a layer of their own (Field). */
const Ground = memo(function Ground({ disc, open, turning }: { disc: number; open: Set<number>; turning?: boolean }) {
  const figures = FIGURES.filter((f) => f.disc === disc);
  return (
    <>
      {!turning && <Field disc={disc} />}
      <circle cx={R} cy={R} r={RIM} fill="none" className={styles.rim} />
      <circle cx={R} cy={R} r={DISC + 1} className={styles.innerRim} />
      <path d={TICKS} className={styles.innerRim} />
      {/* Degrees round the edge, and the hemisphere's letter in the corner: they only look good. */}
      {Array.from({ length: 36 }, (_, i) => (
        <text key={i} x={R} y={R - DISC - 8.5} transform={`rotate(${i * 10} ${R} ${R})`} className={styles.degree}>{i * 10}</text>
      ))}
      <text x="30" y="47" className={styles.hemisphere}>{disc ? "S" : "N"}</text>
      <g className={styles.border}>
        <circle cx={R} cy={R} r={CORE_RADIUS * DISC} />
        {REGIONS.map((g, i) => g.disc === disc && g.from !== null && <path key={g.group} d={path(border(i))} />)}
      </g>
      {figures.map((f) => (
        <g key={f.index}>
          {open.has(f.index) && <path d={f.lines.map(([a, b]) => path([f.stars[a], f.stars[b]])).join("")} className={styles.line} />}
          {f.stars.map(([x, y], i) => (
            <circle key={i} cx={(R + x * DISC).toFixed(1)} cy={(R + y * DISC).toFixed(1)} r={!open.has(f.index) ? 0.8 + (i % 3) * 0.25 : i ? 1.5 : 2.1} className={styles.star} opacity={open.has(f.index) ? 0.85 : 0.5} />
          ))}
        </g>
      ))}
    </>
  );
});

// ── The stars ───────────────────────────────────────────────────────────────

const px = ([x, y]: Point): [number, number] => [R + x * DISC, R + y * DISC];

/** A star with so many rays; `long` stretches single rays (a hero's death has thorns and a dagger). */
function rays(x: number, y: number, size: number, count: number, inner: number, long: number[] = []) {
  const points = Array.from({ length: count * 2 }, (_, i) => {
    const a = (i * Math.PI) / count;
    const r = size * (i % 2 ? inner : long[i / 2] ?? 1);
    return `${(x + Math.sin(a) * r).toFixed(1)} ${(y - Math.cos(a) * r).toFixed(1)}`;
  });
  return `M${points.join("L")}Z`;
}

const FATAL = [2.1, 1, 1.75, 1.1, 3.4, 1.1, 1.75, 1];

/** A hero's star, or a story's: the same colours mean the same. "ring": a deleted hero. */
type Look = "silver" | "gold" | "dead" | "gone" | "ring";
const LOOK: Record<StoryState, Look> = { success: "gold", alive: "silver", died: "dead", gone: "gone", others: "silver" };

/** A line's colour at one end: its star's look, or a sign's plain star. */
const FADE: Record<Look | "sign", string> = {
  silver: styles.fadeSilver, gold: styles.fadeGold, dead: styles.fadeDead, gone: styles.fadeGrey, ring: styles.fadeGrey, sign: styles.fadeSign,
};

/** A line between two stars that starts in the colour of one and ends in the other's. */
function FadeLine({ id, a, b, from, to, className }: { id: string; a: Point; b: Point; from?: Look; to?: Look; className: string }) {
  const [x1, y1] = px(a).map((v) => v.toFixed(1));
  const [x2, y2] = px(b).map((v) => v.toFixed(1));
  return (
    <>
      <defs>
        <linearGradient id={id} gradientUnits="userSpaceOnUse" x1={x1} y1={y1} x2={x2} y2={y2}>
          <stop offset="0" className={FADE[from ?? "sign"]} />
          <stop offset="1" className={FADE[to ?? "sign"]} />
        </linearGradient>
      </defs>
      <line x1={x1} y1={y1} x2={x2} y2={y2} className={className} style={{ stroke: `url(#${id})` }} />
    </>
  );
}

function Star({ kind, at: p, faint, awake }: { kind: Look; at: Point; faint: boolean; awake: boolean }) {
  const [x, y] = px(p);
  const look = `${styles.life} ${faint ? styles.faint : ""} ${awake ? styles.awake : ""}`;
  if (kind === "ring") {
    return (
      <g className={`${styles.ring} ${look}`}>
        <circle cx={x} cy={y} r="4.6" />
        <path d={rays(x, y, 3.2, 4, 0.34)} />
      </g>
    );
  }
  const size = faint ? 4 : 6;
  return (
    <g className={`${styles[kind]} ${look}`}>
      {kind !== "gone" && <circle cx={x} cy={y} r={size * 3.6} fill={`url(#sky-${kind})`} className={styles.halo} />}
      {kind === "dead" ? (
        <>
          <path d={rays(x, y, size * 0.95, 8, 0.66, FATAL)} />
          <circle cx={x} cy={y} r={size * 0.36} className={styles.heart} />
        </>
      ) : (
        <path d={rays(x, y, size, 6, 0.34)} />
      )}
    </g>
  );
}

/** Half the disc's width at this height. */
const chord = (y: number) => Math.sqrt(Math.max(0, EDGE ** 2 - (y - R) ** 2));

interface Label {
  x: number;
  y: number;
  anchor: "start" | "middle" | "end";
  box: [left: number, top: number, right: number, bottom: number];
}

/** A disc's open figures as points, where a name should not lie. */
const linePoints = (disc: number, open: Set<number>) =>
  FIGURES.filter((f) => f.disc === disc && open.has(f.index)).flatMap((f) =>
    f.lines.flatMap(([a, b]) =>
      Array.from({ length: 9 }, (_, i): [number, number] => {
        const [p, q] = [px(f.stars[a]), px(f.stars[b])];
        return [p[0] + ((q[0] - p[0]) * i) / 8, p[1] + ((q[1] - p[1]) * i) / 8];
      }),
    ),
  );

/** Where a name fits best beside a star: inside the disc, off other names, stars and lines. */
function findRoom(p: Point, lines: string[], points: [number, number][], taken: Label["box"][]): Label {
  const [x, y] = px(p);
  const w = Math.max(...lines.map((l) => l.length)) * 6.3 + 2;
  const tall = lines.length * 14;
  const labels: Label[] = ([
    ["start", x + 11, y - tall / 2], ["end", x - 11, y - tall / 2], ["middle", x, y + 10], ["middle", x, y - 10 - tall],
    ["start", x + 7, y + 6], ["end", x - 7, y + 6], ["start", x + 7, y - 6 - tall], ["end", x - 7, y - 6 - tall],
  ] as const).map(([anchor, lx, top]) => {
    const left = anchor === "start" ? lx : anchor === "end" ? lx - w : lx - w / 2;
    return { anchor, x: lx, y: top + 11, box: [left, top, left + w, top + tall] };
  });
  // Beside the star itself is where it belongs, so its own box doesn't count.
  const others = taken.filter((o) => !(o[0] < x && o[2] > x && o[1] < y && o[3] > y));
  const cost = ({ box: [l, t, r, b] }: Label) =>
    100 * [[l, t], [r, t], [l, b], [r, b]].filter(([u, v]) => Math.hypot(u - R, v - R) > EDGE).length +
    12 * others.filter((o) => l < o[2] && r > o[0] && t < o[3] && b > o[1]).length +
    points.filter(([u, v]) => u > l - 2 && u < r + 2 && v > t - 1 && v < b + 1).length;
  return labels.reduce((best, label) => (cost(label) < cost(best) ? label : best));
}

function Words({ label, lines, awake }: { label: Label; lines: string[]; awake: boolean }) {
  return (
    <text textAnchor={label.anchor} className={`${styles.name} ${awake ? styles.awake : ""}`}>
      {lines.map((line, i) => (
        <tspan key={i} x={label.x.toFixed(1)} y={(label.y + i * 14).toFixed(1)}>{line}</tspan>
      ))}
    </text>
  );
}

const starBox = ({ at: p }: { at: Point }): Label["box"] => {
  const [x, y] = px(p);
  return [x - 7, y - 7, x + 7, y + 7];
};

/** A long name in two lines. */
const nameLines = (name: string) => {
  const cut = name.lastIndexOf(" ");
  return name.length > 17 && cut > 0 ? [name.slice(0, cut), name.slice(cut + 1)] : [name];
};

const figureName = (f: Figure) => f.name ?? BIRTHSIGNS.find((b) => b.id === f.birthsign)?.name ?? "";
const figureLines = (f: Figure) => f.lines.map(([a, b]) => path([f.stars[a], f.stars[b]])).join("");

const SPARKLE_MS = 1700;

/** Now and then a figure's star sparkles - any figure, birth signs too, lit or not - and
 *  every fourth time one of the stars one can tap (a hero's, a story's) glows a little.
 *  One thing at a time per disc, chosen by a timer, so the sky stays cheap to draw; none
 *  while the disc is out of sight or the player asks for less motion. */
function Sparkles({ disc, glowing }: { disc: number; glowing: Spot[] }) {
  const [now, setNow] = useState<{ n: number; at: Point; glow?: Look } | null>(null);
  const spot = useRef<SVGGElement>(null);
  const tappable = useRef(glowing);
  tappable.current = glowing;

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const stars = FIGURES.filter((f) => f.disc === disc).flatMap((f) => f.stars);
    let inView = false;
    let n = 0;
    let timer = 0;
    const tick = () => {
      if (inView && !document.hidden) {
        n++;
        const glow = tappable.current.filter((s) => s.disc === disc && s.kind !== "gone" && s.kind !== "ring");
        if (n % 4 === 0 && glow.length) {
          const s = glow[Math.floor(Math.random() * glow.length)];
          setNow({ n, at: s.at, glow: s.kind });
        } else {
          setNow({ n, at: stars[Math.floor(Math.random() * stars.length)] });
        }
      }
      timer = window.setTimeout(tick, SPARKLE_MS);
    };
    const eye = new IntersectionObserver((entries) => {
      inView = entries[entries.length - 1].isIntersecting;
    });
    if (spot.current) eye.observe(spot.current.ownerSVGElement ?? spot.current);
    timer = window.setTimeout(tick, SPARKLE_MS * (1 + disc / 2));
    return () => {
      window.clearTimeout(timer);
      eye.disconnect();
    };
  }, [disc]);

  const [x, y] = now ? px(now.at) : [0, 0];
  return (
    <g ref={spot}>
      {now && (now.glow ? (
        <circle key={now.n} cx={x} cy={y} r={15} fill={`url(#sky-${now.glow})`} className={styles.glowOnce} />
      ) : (
        <path key={now.n} d={rays(x, y, 8, 4, 0.2)} className={styles.glint} />
      ))}
    </g>
  );
}

/** A figure someone asked for: brighter, with its name above or below it. */
function Lit({ figure }: { figure: Figure }) {
  const points = figure.stars.map(px);
  const [top, bottom] = [Math.min(...points.map((p) => p[1])), Math.max(...points.map((p) => p[1]))];
  const y = top > 44 ? top - 10 : bottom + 20;
  const half = Math.max(0, chord(y) - figureName(figure).length * 4.2);
  const middle = points.reduce((n, p) => n + p[0], 0) / points.length;
  return (
    <>
      <path d={figureLines(figure)} className={styles.litLine} />
      <text x={Math.min(R + half, Math.max(R - half, middle))} y={y} className={styles.figureName}>{figureName(figure)}</text>
    </>
  );
}

// ── The map ─────────────────────────────────────────────────────────────────

/** What is awake: by the clock a region and a spot, or whatever was tapped. */
interface Named {
  region?: number;
  figure?: Figure;
  spot?: string;
  tapped?: boolean;
}

/** A star one can tap: a place with its hero (several share one only when a sign has no
 *  free place left), or a story. */
interface Spot {
  key: string;
  disc: number;
  at: Point;
  kind: Look;
  faint: boolean;
  /** Its name, which wakes in turn; none for a deleted hero, who is only named on a tap. */
  title?: string;
  /** More to say on a tap, or all there is for a deleted hero. */
  lines: string[];
  /** The hero a tap opens on the sky of all heroes. */
  opens?: string;
  /** A hero's sign wakes with them. */
  sign?: Figure;
  /** A life star's thin line to a star of its sign, the same for good. */
  tether?: { to: Point; figure: number; star: number };
}

const FIRST = ["alive", "dead", "gone"];
const ENDED = { success: "success", alive: "came back", died: "died there" };
const NO_STORIES: StoryStar[] = [];

/** The life stars, one spot per place near a birth sign. */
function heroSpots(sky: Sky, hero?: { id: string; alive: boolean }): Spot[] {
  const places = new Map<string, { sign: Figure; at: Point; linked: number; heroes: LifeStar[] }>();
  for (const star of sky.heroes) {
    const sign = FIGURES.find((f) => f.birthsign === star.birthsign);
    const spot = sign?.lifePlaces[star.place];
    if (!sign || !spot) continue;
    const key = `${star.birthsign} ${star.place}`;
    const place = places.get(key) ?? { sign, at: spot, linked: sign.lifeLinks[star.place], heroes: [] };
    // The open page knows its hero's state best (a death just now).
    place.heroes.push(star.id === hero?.id ? { ...star, state: hero.alive ? "alive" : "dead" } : star);
    places.set(key, place);
  }
  return [...places].map(([key, { sign, at: spot, linked, heroes }]) => {
    const link = sign.stars[linked];
    heroes.sort((a, b) => Number(b.id === hero?.id) - Number(a.id === hero?.id) || FIRST.indexOf(a.state) - FIRST.indexOf(b.state));
    const [first] = heroes;
    const won = sky.stories.some((s) => s.heroes[first.id] === "success");
    const names = heroes.length > 1
      ? [...heroes.slice(0, 4).map((s) => s.name), ...(heroes.length > 4 ? [`and ${heroes.length - 4} more`] : [])]
      : nameLines(first.name);
    const gone = first.state === "gone";
    const other = !!hero && first.id !== hero.id;
    return {
      key,
      disc: sign.disc,
      at: spot,
      sign,
      kind: gone ? "ring" : first.state === "dead" ? "dead" : won ? "gold" : "silver",
      faint: other,
      title: gone || other ? undefined : first.name,
      lines: gone ? [...names, "gone"] : heroes.length > 1 || other ? names : [],
      opens: gone ? undefined : first.id,
      tether: link && { to: link, figure: sign.index, star: linked },
    };
  });
}

/** The stars of lived stories. */
function storySpots(sky: Sky, heroId?: string): Spot[] {
  const name = new Map(sky.heroes.map((s) => [s.id, s.name]));
  return sky.stories.flatMap((story): Spot[] => {
    const figure = FIGURES[story.figure];
    const spot = figure?.stars[story.star];
    if (!spot) return [];
    const state = storyState(story, sky.heroes, heroId);
    const been = Object.entries(story.heroes).map(([id, result]) => `${name.get(id) ?? "Someone forgotten"}: ${ENDED[result]}`);
    return [{
      key: `story ${story.id}`,
      disc: figure.disc,
      at: spot,
      kind: LOOK[state],
      faint: state === "others",
      title: state === "others" ? undefined : story.title,
      lines: [...nameLines(story.title), ...been.slice(0, 4), ...(been.length > 4 ? [`and ${been.length - 4} more`] : [])],
    }];
  });
}

/** Where the blue ends, as a share of a disc's half width: a click beyond it is the background. */
/** One example star, drawn as on the map (its glow comes from the map's own gradients). */
function KeyStar({ kind, faint }: { kind: Look; faint?: boolean }) {
  return (
    <svg viewBox={`${R - 22} ${R - 22} 44 44`} aria-hidden="true">
      <Star kind={kind} at={[0, 0]} faint={!!faint} awake={!faint} />
    </svg>
  );
}

const KEY: [Look, boolean, ReactNode][] = [
  ["gold", false, <><b className={styles.goldWord}>Gold</b>: the last run was a success, and nobody died.</>],
  ["silver", false, <><b className={styles.aliveWord}>Silver</b>: back alive without a success - a failure, running away, or a story left alone.</>],
  ["dead", false, <><b className={styles.deadWord}>Red</b>: a hero died there. The death counts, even if they were brought back.</>],
  ["gone", false, <><b className={styles.goneWord}>Grey</b>: nobody from the last run is left.</>],
  ["silver", true, <>Faint: only your other heroes have lived it.</>],
  ["ring", false, <>Every hero has a star of their own near their birth sign, in the same colours - and a small grey ring once they are deleted.</>],
];

/** A small figure of three gold stars: a constellation filled. */
const KEY_FIGURE: Point[] = [[-0.11, 0.035], [0, -0.04], [0.11, 0.025]];

/** Under the map over the whole screen: what the colours mean, and what a filled figure brings. */
function SkyKey() {
  return (
    <div className={styles.key}>
      <h3 className={styles.keyTitle}>What the stars mean</h3>
      <ul className={styles.keyList}>
        {KEY.map(([kind, faint, text], i) => (
          <li key={i}>
            <KeyStar kind={kind} faint={faint} />
            <span>{text}</span>
          </li>
        ))}
      </ul>
      <p className={styles.gifts}>
        <svg viewBox={`${R - 28} ${R - 14} 56 28`} aria-hidden="true">
          <path d={path(KEY_FIGURE)} className={styles.keyFigureLine} />
          {KEY_FIGURE.map((p, i) => <Star key={i} kind="gold" at={p} faint={false} awake />)}
        </svg>
        <span>
          <b className={styles.goldWord}>Fill a constellation</b>: when every star of a figure is gold for
          a hero, the figure shines gold and closes a wound in the sky. That hero will receive a gift
          (coming soon).
        </span>
      </p>
    </div>
  );
}

export const DISC_SHARE = RIM / R;

const FIRST_OPEN = openFigures([]);

// The small map's two discs overlap by this much of the drawing's width.
const THUMB_OVERLAP = 70;

/** Both discs, small and a little overlapping, the hero's own in front with their sign:
 *  the button that opens the whole sky. Drawn only. */
export function SkyThumb({ birthsign, alive }: { birthsign: string; alive: boolean }) {
  const sign = FIGURES.find((f) => f.birthsign === birthsign);
  const front = sign?.disc ?? 0;
  const width = 4 * R - THUMB_OVERLAP;
  return (
    <svg viewBox={`0 0 ${width} ${2 * R}`} className={`${styles.thumb} ${scriptFont.variable}`} aria-hidden="true">
      <defs>
        {[0, 1].map((disc) => (
          <radialGradient key={disc} id={`sky-ground-${disc}`}>
            <stop offset="0" stopColor="var(--c-noble)" />
            <stop offset="1" stopColor="var(--c-noble-lo)" />
          </radialGradient>
        ))}
      </defs>
      {/* North on the left, South on the right; the hero's own disc lies on top. */}
      {[1 - front, front].map((disc) => (
        <g key={disc} transform={`translate(${disc ? 2 * R - THUMB_OVERLAP : 0} 0)`}>
          <circle cx={R} cy={R} r={RIM + 4} className={styles.thumbEdge} />
          <Ground disc={disc} open={FIRST_OPEN} />
          {disc === front && sign && alive && (
            <g className={styles.thumbSign}>
              <path d={figureLines(sign)} className={styles.glow} />
              <path d={figureLines(sign)} className={styles.signLine} />
            </g>
          )}
        </g>
      ))}
    </svg>
  );
}

export function SkyMap({ hero, onOpen, version, full, large }: {
  /** A hero's own page: this hero's star is bright, the others are faint. Without it, the sky of all heroes. */
  hero?: { id: string; birthsign: string; alive: boolean };
  /** A tap on a hero's star opens the hero. */
  onOpen?: (characterId: string) => void;
  /** A new value reads the sky again (the test buttons). */
  version?: number;
  /** Over the whole screen (SkyDialog): the discs as large as it allows. */
  full?: boolean;
  /** The soul slots screen: on a desktop the discs as large as over the whole screen. */
  large?: boolean;
}) {
  const box = useRef<HTMLDivElement>(null);
  const show = useRef<(what: Named) => void>(() => {});
  const [named, setNamed] = useState<Named>({});
  const [sky, setSky] = useState<Sky | null>(null);

  useEffect(() => {
    let left = false;
    fetch("/api/auth/me/sky", { credentials: "include" })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => !left && data && setSky({ heroes: data.heroes ?? [], stories: data.stories ?? [] }))
      .catch(() => {}); // the sky without its stars
    return () => {
      left = true;
    };
  }, [version]);

  // The spots that wake in turn, heroes and stories by turns.
  const turns = useRef<{ heroes: string[]; stories: string[] }>({ heroes: [], stories: [] });

  useEffect(() => {
    let inView = false;
    let turn = 0;
    let hide = 0;
    let timer = 0;
    show.current = (what) => {
      window.clearTimeout(hide);
      setNamed(what);
      hide = window.setTimeout(() => {
        hide = 0;
        setNamed({});
      }, what.tapped && what.spot ? TAPPED_MS : AWAKE_MS);
    };
    // Every third region, so the names come from all over the sky. Never in place of
    // something still awake: that is what the player tapped.
    const wake = () => {
      if (inView && !document.hidden && !hide) {
        const { heroes, stories } = turns.current;
        const from = stories.length && (turn % 2 || !heroes.length) ? stories : heroes;
        const nth = stories.length && heroes.length ? Math.floor(turn / 2) : turn;
        show.current({ region: (turn * 3) % REGIONS.length, spot: from[nth % from.length] });
        turn++;
      }
      timer = window.setTimeout(wake, WAKE_EVERY_MS);
    };
    const eye = new IntersectionObserver((entries) => {
      // Out and in again may come as one report: the last of it is how things are.
      const now = entries[entries.length - 1].isIntersecting;
      if (now && !inView) {
        window.clearTimeout(timer);
        timer = window.setTimeout(wake, WAKE_FIRST_MS);
      }
      inView = now;
    });
    if (box.current) eye.observe(box.current);
    return () => {
      window.clearTimeout(timer);
      window.clearTimeout(hide);
      eye.disconnect();
    };
  }, []);

  const heroId = hero?.id;
  const heroAlive = hero?.alive;
  const stories = sky?.stories ?? NO_STORIES;
  const open = useMemo(() => openFigures(stories), [stories]);
  const points = useMemo(() => [0, 1].map((disc) => linePoints(disc, open)), [open]);
  const spots = useMemo(
    () => (sky ? [...storySpots(sky, heroId), ...heroSpots(sky, heroId ? { id: heroId, alive: !!heroAlive } : undefined)] : []),
    [sky, heroId, heroAlive],
  );

  // The birth signs of the living.
  const glowing = hero
    ? FIGURES.filter((f) => f.birthsign === hero.birthsign && hero.alive)
    : FIGURES.filter((f) => sky?.heroes.some((s) => s.state === "alive" && s.birthsign === f.birthsign));

  // What a figure's star shows: the look of the story lived there, if any.
  const lookAt = useMemo(() => {
    const kinds = new Map(spots.filter((s) => !s.faint).map((s) => [s.key, s.kind]));
    return (figure: number, star: number) => {
      const story = stories.find((s) => s.figure === figure && s.star === star);
      return story && kinds.get(`story ${story.id}`);
    };
  }, [spots, stories]);

  // The lines between lived stories, each fading from one star's colour to the
  // other's; a gold glow where a whole figure is a success.
  const lived = useMemo(() => {
    return FIGURES.map((f) => {
      const looks = f.stars.map((_, i) => lookAt(f.index, i));
      const segments = f.lines
        .filter(([a, b]) => looks[a] && looks[b])
        .map(([a, b]) => ({ key: `${a}-${b}`, a: f.stars[a], b: f.stars[b], from: looks[a], to: looks[b] }));
      return {
        figure: f,
        segments,
        path: segments.map((s) => path([s.a, s.b])).join(""),
        gold: looks.every((k) => k === "gold"),
      };
    }).filter((l) => l.segments.length);
  }, [lookAt]);
  // Gradient ids, unique on the page.
  const fadeId = useId().replace(/[^A-Za-z0-9_-]/g, "");

  const onTap = (e: MouseEvent<HTMLDivElement>, disc: number) => {
    const b = e.currentTarget.getBoundingClientRect();
    const p: Point = [
      (((e.clientX - b.left) / b.width) * 2 * R - R) / DISC,
      (((e.clientY - b.top) / b.height) * 2 * R - R) / DISC,
    ];
    const [near] = spots
      .filter((spot) => spot.disc === disc)
      .map((spot) => ({ spot, far: Math.hypot(spot.at[0] - p[0], spot.at[1] - p[1]) }))
      .filter(({ far }) => far < 0.075)
      .sort((x, y) => x.far - y.far);
    if (near) {
      if (onOpen && near.spot.opens) onOpen(near.spot.opens);
      else show.current({ spot: near.spot.key, tapped: true });
      return;
    }
    const [figure] = FIGURES
      .filter((f) => f.disc === disc && open.has(f.index))
      .map((f) => ({ f, far: within(f, p) ? 0 : distanceTo(f, p) }))
      .filter(({ far }) => far < 0.08)
      .sort((x, y) => x.far - y.far);
    const region = figure ? figure.f.region : regionAt(disc, p);
    if (region >= 0) show.current({ region, figure: figure?.f, tapped: true });
  };

  // The names that wake in turn. Each has its room for good, so nothing jumps while it fades.
  const standing = useMemo(() => {
    const taken = [0, 1].map((disc) => spots.filter((s) => s.disc === disc).map(starBox));
    return spots.filter((spot) => spot.title).map((spot) => {
      const lines = nameLines(spot.title!);
      const label = findRoom(spot.at, lines, points[spot.disc], taken[spot.disc]);
      taken[spot.disc].push(label.box);
      return { spot, lines, label };
    });
  }, [spots, points]);
  useEffect(() => {
    const keys = standing.map(({ spot }) => spot.key);
    turns.current = { heroes: keys.filter((k) => !k.startsWith("story ")), stories: keys.filter((k) => k.startsWith("story ")) };
  }, [standing]);

  // A tapped spot that has more to say than its standing name.
  const asked = named.tapped ? spots.find((s) => s.key === named.spot && s.lines.length) : undefined;
  const awakeSign = spots.find((s) => s.key === named.spot)?.sign;
  const sign = hero && FIGURES.find((f) => f.birthsign === hero.birthsign);

  return (
    <section
      className={`${styles.sky} ${hero && !full ? styles.below : ""} ${full ? styles.full : ""} ${large ? styles.large : ""} ${bookFont} ${scriptFont.variable}`}
      aria-label="Sky of Souls"
    >
      {hero && <h2 id="sky-title" className={styles.heading}>Sky of Souls</h2>}
      <div ref={box} className={`${styles.discs} ${named.tapped ? styles.tapped : ""}`}>
        {[0, 1].map((disc) => (
          <div key={disc} className={styles.disc} data-disc onClick={(e) => onTap(e, disc)}>
            {/* The small stars behind the figures turn very slowly, each disc its own way round as
                in a real sky; nothing one can tap moves. */}
            <svg viewBox={`0 0 ${2 * R} ${2 * R}`} className={`${styles.turning} ${disc ? styles.south : ""}`} aria-hidden="true">
              <Field disc={disc} />
            </svg>
            <svg
              viewBox={`0 0 ${2 * R} ${2 * R}`}
              className={styles.base}
              role="img"
              aria-label={`Sky of Souls: ${REGIONS.filter((g) => g.disc === disc).map((g) => g.group).join(", ")}`}
            >
              <defs>
                <radialGradient id={`sky-ground-${disc}`}>
                  <stop offset="0" stopColor="var(--c-noble)" />
                  <stop offset="1" stopColor="var(--c-noble-lo)" />
                </radialGradient>
                {disc === 0 && (["silver", "gold", "dead"] as const).map((state) => (
                  <radialGradient key={state} id={`sky-${state}`} className={styles[state]}>
                    <stop offset="0" stopColor="currentColor" stopOpacity="0.75" />
                    <stop offset="1" stopColor="currentColor" stopOpacity="0" />
                  </radialGradient>
                ))}
              </defs>
              <Ground disc={disc} open={open} turning />
              {REGIONS.map((g, i) => g.disc === disc && (
                <g key={g.group}>
                  <path id={`sky-name-${i}`} d={path(nameArc(i))} fill="none" />
                  <text className={`${styles.region} ${g.from === null ? styles.centre : ""} ${named.region === i ? styles.awake : ""}`}>
                    <textPath href={`#sky-name-${i}`} startOffset="50%">{g.group}</textPath>
                  </text>
                </g>
              ))}
            </svg>
            {glowing.some((f) => f.disc === disc) && (
              <svg viewBox={`0 0 ${2 * R} ${2 * R}`} className={styles.sign} aria-hidden="true">
                {glowing.filter((f) => f.disc === disc).map((f) => (
                  <g key={f.index} className={awakeSign === f ? styles.awake : ""}>
                    <path d={figureLines(f)} className={styles.glow} />
                    <path d={figureLines(f)} className={styles.signLine} />
                    {f.stars.map(([x, y], i) => (
                      <circle key={i} cx={R + x * DISC} cy={R + y * DISC} r={i ? 2 : 2.7} className={styles.signStar} />
                    ))}
                  </g>
                ))}
              </svg>
            )}
            <svg viewBox={`0 0 ${2 * R} ${2 * R}`} className={styles.above} aria-hidden="true">
              <Sparkles disc={disc} glowing={spots} />
              {spots.filter((spot) => spot.disc === disc && spot.tether).map((spot, i) => (
                <FadeLine
                  key={`line ${spot.key}`}
                  id={`${fadeId}-life-${disc}-${i}`}
                  a={spot.at}
                  b={spot.tether!.to}
                  from={spot.kind}
                  to={lookAt(spot.tether!.figure, spot.tether!.star)}
                  className={styles.lifeLine}
                />
              ))}
              {lived.filter((l) => l.figure.disc === disc).map((l) => (
                <g key={l.figure.index}>
                  {l.gold && <path d={l.path} className={styles.goldGlow} />}
                  {l.segments.map((s) => (
                    <FadeLine
                      key={s.key}
                      id={`${fadeId}-${l.figure.index}-${s.key}`}
                      a={s.a}
                      b={s.b}
                      from={s.from}
                      to={s.to}
                      className={styles.livedLine}
                    />
                  ))}
                </g>
              ))}
              {named.figure?.disc === disc && <Lit figure={named.figure} />}
              {spots.filter((spot) => spot.disc === disc).map((spot) => (
                <Star key={spot.key} kind={spot.kind} at={spot.at} faint={spot.faint} awake={named.spot === spot.key} />
              ))}
              {standing.filter(({ spot }) => spot.disc === disc && spot !== asked).map(({ spot, label, lines }) => (
                <Words key={spot.key} label={label} lines={lines} awake={named.spot === spot.key} />
              ))}
              {asked?.disc === disc && (
                <Words label={findRoom(asked.at, asked.lines, points[disc], spots.filter((s) => s.disc === disc).map(starBox))} lines={asked.lines} awake />
              )}
            </svg>
          </div>
        ))}
      </div>
      {sky && sky.heroes.length > 0 && (
        <ul className={h.visuallyHidden}>
          {sky.heroes.map((s) => <li key={s.id}>{s.name}: {s.state}</li>)}
          {stories.map((s) => <li key={s.id}>{s.title}: {ENDED[storyState(s, sky.heroes) as keyof typeof ENDED] ?? "its heroes are gone"}</li>)}
        </ul>
      )}
      <p className={styles.note}>
        {sign && `Born under the ${figureName(sign)}, in ${REGIONS[sign.region].group}. Every story lived will light a star.`}
        {!hero && sky && sky.heroes.length === 0 && "The sky waits for your first hero."}
        {!hero && sky && sky.heroes.length > 0 && (
          <>
            Every hero has a star near the sign they were born under: <span className={styles.aliveWord}>silver</span> while
            they live, <span className={styles.goldWord}>gold</span> once a story went well, <span className={styles.deadWord}>red</span> when they die, <span className={styles.goneWord}>grey</span> when
            they are gone. Tap a hero&apos;s star to go to them.
          </>
        )}
      </p>
      {full && <SkyKey />}
    </section>
  );
}
