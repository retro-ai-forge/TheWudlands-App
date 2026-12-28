import { memo, useEffect, useId, useMemo, useRef, useState, type MouseEvent, type ReactNode } from "react";
import { BIRTHSIGNS } from "@/app/lib/characterOptions";
import { bookFont } from "@/app/lib/initialFont";
import { scriptFont } from "@/app/lib/scriptFont";
import {
  border, CORE_RADIUS, countAt, distanceTo, ecliptic, figuresAt, filled, LIFE_PLACES, nameArc, regionAt, regionIndex, REGIONS,
  roman, signFigure, sized, skyFigures, starOf, storyState, within,
  type Figure, type LifeStar, type Point, type Sky, type StoryStar, type StoryState,
} from "@/app/lib/sky";
import h from "@/app/styles/headings.module.css";
import { tutorialStarLabel } from "@/app/lib/tutorials";
import { constellationName } from "@/app/lib/gifts";
import { useAmbientLoop } from "../useAmbientLoop";
import { GiftTimer } from "./GiftTimer";
import { QuestStarsWaiting } from "./QuestStarsWaiting";
import { DISC, MilkyWay, R, RIM } from "./MilkyWayDrawing";
import styles from "./SkyMap.module.css";

// The sky of souls (ARCHITECTURE.md "The sky of souls"; the figures are in
// backend/data/sky.json, app/lib/sky.ts): one map per player, shown below a hero's
// stats and, for all heroes, in place of the soul slots. Each hero has a life star near
// their birth sign - grey while they live, red once dead, a grey ring once deleted
// ("gone") - and the birth signs of the living glow. Each lived story has a
// star in a figure, in the colour of its last run (until players can start adventures
// only an admin's test buttons add some, SkyTest.tsx).
//
// Openings (backend/sky.py): every region shows three sets of figures - large, middle
// and grey. At the start only the large ones are in colour; the middle ones the sky
// starts with are silver-grey, the grey ones a dull grey, and neither can be tapped. A
// story takes a star in its region's large set; when the large set is full the region
// opens: a popup, then its stars drift (outer regions out toward the rim, the centre
// toward its middle) and a new large set blends in. Large and middle stars can be lived
// again; grey ones are frozen. The sky rests; every few seconds one star wakes with its
// name (a hero's with their sign), a named figure, and one region's name. A tap names
// what is there at once: a story's star, a figure with its region, or the region; a
// hero's star only when no figure is there - near one of its lines or within its outline
// (hero stars are an add-on beneath the figures). While the map is open (the soul slots'
// Stars, a hero's full-screen map; not the small one beside a portrait) its sound loops.
//
// Two layers, so the disc isn't painted again when something fades above it.

// The drawing is 400 wide: the sky, then a ring with degrees, then the rim (R, RIM, DISC,
// shared with the Milky Way's drawing in ./MilkyWayDrawing).
// Names stay inside this.
const EDGE = 176;
const at = ([x, y]: Point) => `${(R + x * DISC).toFixed(1)} ${(R + y * DISC).toFixed(1)}`;
const path = (points: Point[]) => `M${points.map(at).join("L")}`;

const SOUND = "/sounds/star_rough.mp3";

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

/** The night ground, the Milky Way, the dashed ecliptic and the small stars - one picture,
 *  which on the big map turns; the rim with its numbers stays. Drawn once. Also the Create
 *  page's Story Tags (app/create/GenreSky.tsx: `bare`, only the ground and the small stars),
 *  which needs a `sky-ground-<disc>` gradient. */
export const Field = memo(function Field({ disc, bare }: { disc: number; bare?: boolean }) {
  return (
    <>
      <circle cx={R} cy={R} r={RIM} fill={`url(#sky-ground-${disc})`} />
      {!bare && <MilkyWay disc={disc} />}
      {!bare && <path d={path(ecliptic(disc))} className={styles.ecliptic} />}
      {FIELD[disc].map((s, i) => (
        <circle key={i} cx={s.x.toFixed(1)} cy={s.y.toFixed(1)} r={s.r.toFixed(2)} className={styles.star} opacity={s.bright.toFixed(2)} />
      ))}
    </>
  );
});

/** How a figure looks: in colour (large or middle, lived and to live), silver-grey (a middle
 *  set the sky starts with), dull grey (a grey set: frozen). */
const figureLook = (f: Figure) => (f.size >= 2 ? "grey" : f.opening < 0 ? "pre" : f.size === 1 ? "middle" : "large");
const STAR_SIZE = { large: [2.1, 1.5], middle: [1.6, 1.2], pre: [1.5, 1.15], grey: [1, 0.85] } as const;

/** A disc's figures as the player's sky shows them now; `turning`: its ground and small stars are a layer of their own (Field);
 *  `faint`: the figures dimmed, behind what lies on them, and `bare`: the ring round the edge without its ticks and
 *  degrees, for words written there (both the Create page's Story Tags). */
export const Ground = memo(function Ground({ disc, figures: all, turning, faint, bare }: { disc: number; figures: Figure[]; turning?: boolean; faint?: boolean; bare?: boolean }) {
  const figures = all.filter((f) => f.disc === disc);
  return (
    <>
      {!turning && <Field disc={disc} />}
      <circle cx={R} cy={R} r={RIM} fill="none" className={styles.rim} />
      <circle cx={R} cy={R} r={DISC + 1} className={styles.innerRim} />
      {!bare && <path d={TICKS} className={styles.innerRim} />}
      {/* Degrees round the edge, and the hemisphere's letter in the corner: they only look good. */}
      {!bare && Array.from({ length: 36 }, (_, i) => (
        <text key={i} x={R} y={R - DISC - 8.5} transform={`rotate(${i * 10} ${R} ${R})`} className={styles.degree}>{i * 10}</text>
      ))}
      <text x="30" y="47" className={styles.hemisphere}>{disc ? "S" : "N"}</text>
      <g className={styles.border}>
        <circle cx={R} cy={R} r={CORE_RADIUS * DISC} />
        {REGIONS.map((g, i) => g.disc === disc && g.from !== null && <path key={g.group} d={path(border(i))} />)}
      </g>
      {figures.map((f) => <FigureDrawing key={f.key} figure={f} opacity={faint ? 0.4 : undefined} />)}
    </>
  );
});

/** A figure's lines and stars in its look (figureLook). */
function FigureDrawing({ figure: f, opacity }: { figure: Figure; opacity?: number }) {
  const look = figureLook(f);
  const [first, rest] = STAR_SIZE[look];
  return (
    <g className={styles[`set_${look}`]} opacity={opacity}>
      <path d={f.lines.map(([a, b]) => path([f.stars[a], f.stars[b]])).join("")} className={styles.line} />
      {f.stars.map(([x, y], i) => (
        <circle key={i} cx={(R + x * DISC).toFixed(1)} cy={(R + y * DISC).toFixed(1)} r={i ? rest : first} className={styles.star} />
      ))}
    </g>
  );
}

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

/** A story's star (gold, silver, "ran" silver with a black dot, red, grey) or a hero's own:
 *  "living" grey, "dead" red, "ring" once deleted (gone). Gold and silver only for stories. */
export type Look = "silver" | "gold" | "ran" | "dead" | "gone" | "ring" | "living";
/** The looks with a glow of their own, and its gradient (sky-<name>): the others stay plain. */
const HALO: Partial<Record<Look, "silver" | "gold" | "dead">> = { silver: "silver", gold: "gold", ran: "silver", dead: "dead" };
const LOOK: Record<StoryState, Look> = { success: "gold", alive: "silver", ran: "ran", died: "dead", gone: "gone", others: "silver" };

/** A line's colour at one end: its star's look, or a sign's plain star. */
const FADE: Record<Look | "sign", string> = {
  silver: styles.fadeSilver, gold: styles.fadeGold, ran: styles.fadeSilver, dead: styles.fadeDead, gone: styles.fadeGrey, ring: styles.fadeGrey,
  living: styles.fadeGrey, sign: styles.fadeSign,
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

/** A story's or a hero's star; also the Guide's sky card (app/guide/SkyCard.tsx), which needs the
 *  sky-silver, sky-gold and sky-dead gradients for the glows. */
export function Star({ kind, at: p, faint, awake, small }: { kind: Look; at: Point; faint: boolean; awake: boolean; small?: boolean }) {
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
  // The red one (a death) has long rays: smaller, so it doesn't outweigh the others - on a
  // large figure a little more than on a middle one.
  const size = (faint ? 4 : 6) * (small ? 0.75 : 1) * (kind === "dead" ? (small ? 0.75 : 0.62) : 1);
  return (
    <>
      <g className={`${styles[kind]} ${look}`}>
        {HALO[kind] && <circle cx={x} cy={y} r={size * 3.6} fill={`url(#sky-${HALO[kind]})`} className={styles.halo} />}
        {kind === "dead" ? (
          <>
            <path d={rays(x, y, size * 0.95, 8, 0.66, FATAL)} />
            <circle cx={x} cy={y} r={size * 0.36} className={styles.heart} />
          </>
        ) : (
          <path d={rays(x, y, size, 6, 0.34)} />
        )}
      </g>
      {/* Ran away: a black dot on top, outside the star's dimming, so it stays black. */}
      {kind === "ran" && <circle cx={x} cy={y} r={size * 0.23} className={styles.ranDot} />}
    </>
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

/** A disc's figures (but the grey) as points, where a name should not lie. */
const linePoints = (disc: number, figures: Figure[]) =>
  figures.filter((f) => f.disc === disc && f.size < 2).flatMap((f) =>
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

const figureName = (f: { name?: string; birthsign?: string }) => f.name ?? BIRTHSIGNS.find((b) => b.id === f.birthsign)?.name ?? "";
const figureLines = (f: Figure) => f.lines.map(([a, b]) => path([f.stars[a], f.stars[b]])).join("");

const SPARKLE_MS = 1700;

/** Now and then a figure's star sparkles - any figure, birth signs too, lit or not - and
 *  every fourth time one of the stars one can tap (a hero's, a story's) glows a little.
 *  One thing at a time per disc, chosen by a timer, so the sky stays cheap to draw; none
 *  while the disc is out of sight or the player asks for less motion. */
function Sparkles({ disc, glowing, figures }: { disc: number; glowing: Spot[]; figures: Figure[] }) {
  const [now, setNow] = useState<{ n: number; at: Point; glow?: string } | null>(null);
  const spot = useRef<SVGGElement>(null);
  const tappable = useRef(glowing);
  tappable.current = glowing;
  const shown = useRef(figures);
  shown.current = figures;

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const stars = () => shown.current.filter((f) => f.disc === disc && f.size < 2).flatMap((f) => f.stars);
    let inView = false;
    let n = 0;
    let timer = 0;
    const tick = () => {
      if (inView && !document.hidden) {
        n++;
        const glow = tappable.current.filter((s) => s.disc === disc && HALO[s.kind]);
        if (n % 4 === 0 && glow.length) {
          const s = glow[Math.floor(Math.random() * glow.length)];
          setNow({ n, at: s.at, glow: HALO[s.kind] });
        } else {
          const all = stars();
          if (all.length) setNow({ n, at: all[Math.floor(Math.random() * all.length)] });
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

/** A figure someone asked for: brighter, with its name above or below it (a birth sign
 *  always, any other once all its stars are lived; an unnamed one only brighter). */
function Lit({ figure, named }: { figure: Figure; named: boolean }) {
  const points = figure.stars.map(px);
  const [top, bottom] = [Math.min(...points.map((p) => p[1])), Math.max(...points.map((p) => p[1]))];
  const y = top > 44 ? top - 10 : bottom + 20;
  const half = Math.max(0, chord(y) - figureName(figure).length * 4.2);
  const middle = points.reduce((n, p) => n + p[0], 0) / points.length;
  return (
    <>
      <path d={figureLines(figure)} className={styles.litLine} />
      {named && <text x={Math.min(R + half, Math.max(R - half, middle))} y={y} className={styles.figureName}>{figureName(figure)}</text>}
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
  /** A hero's sign wakes with them. */
  sign?: Figure;
  /** A life star's thin line to the nearest star one can tap. */
  tether?: { to: Point; figure: string; star: number };
  /** A middle-sized story star: drawn a little smaller. */
  small?: boolean;
}

const FIRST = ["alive", "dead", "gone"];
const ENDED = { success: "success", alive: "came back", ran: "ran", died: "died there" };
const NO_STORIES: StoryStar[] = [];
const NO_LEVELS: Record<string, number> = {};

/** The stars one can tap on a disc (large and middle sets, not those the sky starts with). */
const activeStars = (figures: Figure[], disc: number) =>
  figures.filter((f) => f.disc === disc && f.active).flatMap((f) => f.stars.map((at, star) => ({ at, figure: f.key, star })));

/** The life stars, one spot per place near a birth sign; each with its thin line to the
 *  nearest star one can tap (they are an add-on: figures may lie over them). */
function heroSpots(sky: Sky, figures: Figure[], hero?: { id: string; alive: boolean }): Spot[] {
  const places = new Map<string, { disc: number; at: Point; heroes: LifeStar[]; birthsign: string }>();
  for (const star of sky.heroes) {
    const spot = LIFE_PLACES[star.birthsign]?.[star.place];
    const region = REGIONS.findIndex((_, i) => figuresAt(i, 0, 0)[0]?.birthsign === star.birthsign);
    if (!spot || region < 0) continue;
    const key = `${star.birthsign} ${star.place}`;
    const place = places.get(key) ?? { disc: REGIONS[region].disc, at: spot, heroes: [], birthsign: star.birthsign };
    // The open page knows its hero's state best (a death just now).
    place.heroes.push(star.id === hero?.id ? { ...star, state: hero.alive ? "alive" : "dead" } : star);
    places.set(key, place);
  }
  const tappable = [0, 1].map((disc) => activeStars(figures, disc));
  return [...places].map(([key, { disc, at: spot, heroes, birthsign }]) => {
    heroes.sort((a, b) => Number(b.id === hero?.id) - Number(a.id === hero?.id) || FIRST.indexOf(a.state) - FIRST.indexOf(b.state));
    const [first] = heroes;
    const names = heroes.length > 1
      ? [...heroes.slice(0, 4).map((s) => s.name), ...(heroes.length > 4 ? [`and ${heroes.length - 4} more`] : [])]
      : nameLines(first.name);
    const gone = first.state === "gone";
    const other = !!hero && first.id !== hero.id;
    const nearest = tappable[disc].reduce<{ at: Point; figure: string; star: number } | null>(
      (best, s) => (!best || Math.hypot(s.at[0] - spot[0], s.at[1] - spot[1]) < Math.hypot(best.at[0] - spot[0], best.at[1] - spot[1]) ? s : best), null);
    return {
      key,
      disc,
      at: spot,
      sign: signFigure(figures, birthsign),
      kind: gone ? "ring" : first.state === "dead" ? "dead" : "living",
      faint: other,
      title: gone || other ? undefined : first.name,
      lines: gone ? [...names, "gone"] : heroes.length > 1 || other ? names : [],
      tether: nearest ? { to: nearest.at, figure: nearest.figure, star: nearest.star } : undefined,
    };
  });
}

/** The stars of lived stories one can tap (large and middle sets); grey ones are part of their grey figure. */
function storySpots(sky: Sky, figures: Figure[], heroId?: string): Spot[] {
  const name = new Map(sky.heroes.map((s) => [s.id, s.name]));
  return sky.stories.flatMap((story): Spot[] => {
    const where = starOf(figures, story);
    if (!where || !where.figure.active) return [];
    // A quest's star (app/lib/tutorials.ts) reaches the sky only when a hero claims it.
    const tutorial = tutorialStarLabel(story.id);
    const state = storyState(story, sky.heroes, heroId);
    const been = Object.entries(story.heroes).map(([id, result]) =>
      `${name.get(id) ?? "Someone forgotten"}: ${tutorial ? "claimed" : ENDED[result]}`);
    if (tutorial) been.unshift(tutorial);
    return [{
      key: `story ${story.id}`,
      disc: where.figure.disc,
      at: where.at,
      kind: LOOK[state],
      faint: state === "others",
      small: where.figure.size === 1,
      title: state === "others" ? undefined : story.title,
      lines: [...nameLines(story.title), ...been.slice(0, 4), ...(been.length > 4 ? [`and ${been.length - 4} more`] : [])],
    }];
  });
}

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
  ["silver", false, <><b className={styles.aliveWord}>Silver</b>: came back without a success - a failure, or a story left alone.</>],
  ["ran", false, <><b className={styles.aliveWord}>Silver with a black dot</b>: they ran away.</>],
  ["dead", false, <><b className={styles.deadWord}>Red</b>: a hero died there. The death counts, even if they were brought back.</>],
  ["gone", false, <><b className={styles.goneWord}>Grey</b>: nobody from the last run is left.</>],
  ["silver", true, <>Faint: only your other heroes have lived it.</>],
  ["living", false, <>Every hero has a star of their own near their birth sign: <b className={styles.goneWord}>grey</b> while they live, <b className={styles.deadWord}>red</b> once they died.</>],
  ["ring", false, <><b className={styles.goneWord}>Gone</b>: a small grey ring once the hero is deleted.</>],
];

/** A small figure of three gold stars: a constellation filled. */
const KEY_FIGURE: Point[] = [[-0.11, 0.035], [0, -0.04], [0.11, 0.025]];

/** A star's way through openings: large, middle, grey. */
const KEY_OPENING: { kind: Look; at: Point; small?: boolean }[] = [
  { kind: "silver", at: [-0.1, 0] },
  { kind: "silver", at: [0.01, 0], small: true },
  { kind: "gone", at: [0.1, 0], small: true },
];

/** Under the map over the whole screen: what the colours mean, how a region opens, and what a filled figure brings. */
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
          {KEY_OPENING.map((s, i) => <Star key={i} kind={s.kind} at={s.at} faint={false} awake={!s.small} small={s.small} />)}
        </svg>
        <span>
          <b className={styles.goldWord}>The sky opens</b>: a story lights a star in the large figures of its
          region. When every one of them is lit, the region opens - the large figures shrink to middle size,
          new large ones come, and the middle ones turn grey. Large and middle stars change with every run;
          grey ones are frozen, and a story lived again takes a new star.
        </span>
      </p>
      <p className={styles.gifts}>
        <svg viewBox={`${R - 28} ${R - 14} 56 28`} aria-hidden="true">
          <path d={path(KEY_FIGURE)} className={styles.keyFigureLine} />
          {KEY_FIGURE.map((p, i) => <Star key={i} kind="gold" at={p} faint={false} awake />)}
        </svg>
        <span>
          <b className={styles.goldWord}>Fill a constellation</b>: when every star of a large or middle figure is
          gold, the figure shines gold and closes a wound in the sky. You receive a gift for it, for any of your
          heroes (coming soon). A figure that turns grey before it is all gold is lost.
        </span>
      </p>
    </div>
  );
}

/** The sky before any opening, as every player starts with it: what the small map shows,
 *  and the Create page's Story Tags. */
export const START = skyFigures();

// The small map's two discs overlap by this much of the drawing's width.
const THUMB_OVERLAP = 70;

/** Both discs, small and a little overlapping, the hero's own in front with their sign:
 *  the button that opens the whole sky. Drawn only. */
export function SkyThumb({ birthsign, alive }: { birthsign: string; alive: boolean }) {
  const sign = signFigure(START, birthsign);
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
          <Ground disc={disc} figures={START} />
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

// ── The opening ─────────────────────────────────────────────────────────────

const OPEN_TEXT = "The sky opens. Unknown stars await you.";
const BANNER_MS = 2000;
const DRIFT_MS = 1700;
const BLEND_MS = 1100;
const OVERLAP_MS = 350;
const ease = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
const clamp = (t: number) => Math.max(0, Math.min(1, t));

/** Which openings this browser has shown, per player (the first hero's id stands for them) and
 *  view: the sky of all heroes, and the heroes' own (one record for all of them). So an opening
 *  plays at most twice: on the sky of all heroes, and on the first hero's own sky opened after it. */
const SEEN_KEY = "wudlands.sky.seen";
function readSeen(who: string): Record<string, number> | null {
  try {
    return JSON.parse(localStorage.getItem(SEEN_KEY) ?? "{}")[who] ?? null;
  } catch {
    return null;
  }
}
function writeSeen(who: string, levels: Record<string, number>) {
  try {
    const all = JSON.parse(localStorage.getItem(SEEN_KEY) ?? "{}");
    localStorage.setItem(SEEN_KEY, JSON.stringify({ ...all, [who]: levels }));
  } catch {
    // no storage: the opening shows again next time
  }
}

/** Which filled constellations this browser has shown, per player and view as `SEEN_KEY`:
 *  "region:opening:figure" -> the fill's (or refill's) time. */
const GIFTS_SEEN_KEY = "wudlands.sky.gifts.seen";
function readGiftsSeen(who: string): Record<string, string> | null {
  try {
    return JSON.parse(localStorage.getItem(GIFTS_SEEN_KEY) ?? "{}")[who] ?? null;
  } catch {
    return null;
  }
}
function writeGiftsSeen(who: string, stamps: Record<string, string>) {
  try {
    const all = JSON.parse(localStorage.getItem(GIFTS_SEEN_KEY) ?? "{}");
    localStorage.setItem(GIFTS_SEEN_KEY, JSON.stringify({ ...all, [who]: stamps }));
  } catch {
    // no storage: the popup shows again next time
  }
}

interface Opening {
  /** The regions opening, by name, with the level they had before. */
  from: Record<string, number>;
  phase: "banner" | "move";
  t0: number;
}

/** One moment of an opening: what was there drifts one size smaller (the grey ones on and
 *  out), then the new large figures blend in. */
function OpeningDrawing({ disc, opening, now }: { disc: number; opening: Opening; now: number }) {
  const t = now - opening.t0;
  const drift = ease(clamp(t / DRIFT_MS));
  const blend = clamp((t - (DRIFT_MS - OVERLAP_MS)) / BLEND_MS);
  return (
    <>
      {Object.entries(opening.from).flatMap(([name, n0]) => {
        const region = regionIndex(name);
        if (REGIONS[region].disc !== disc) return [];
        const moving = [2, 1, 0].flatMap((size) => figuresAt(region, n0 - size, 0).map((full) => {
          const at = (s: number) => ({ ...full, size: s, active: s <= 1 && full.opening >= 0, stars: full.stars.map((p) => sized(region, p, size + drift)) });
          return size === 2
            ? <FigureDrawing key={full.key} figure={at(2)} opacity={1 - drift} />
            : (
              <g key={full.key}>
                <FigureDrawing figure={at(size)} opacity={1 - drift} />
                <FigureDrawing figure={at(size + 1)} opacity={drift} />
              </g>
            );
        }));
        const coming = figuresAt(region, n0 + 1, 0).map((f) => <FigureDrawing key={f.key} figure={f} opacity={blend} />);
        return [...moving, ...coming];
      })}
    </>
  );
}

export function SkyMap({ hero, version, full, large, children }: {
  /** A hero's own page: this hero's star is bright, the others are faint. Without it, the sky of all heroes. */
  hero?: { id: string; birthsign: string; alive: boolean };
  /** A new value reads the sky again (the test buttons). */
  version?: number;
  /** Over the whole screen (SkyDialog): the discs as large as it allows. */
  full?: boolean;
  /** The soul slots screen: on a desktop the discs as large as over the whole screen. */
  large?: boolean;
  /** Laid over the discs, placed by its own CSS (SkyDialog's Close). */
  children?: ReactNode;
}) {
  // As loud as home's night wind: its file sounds 28 LU louder than the campfire's (-16 LUFS against -44).
  useAmbientLoop(SOUND, 0.09);
  const box = useRef<HTMLDivElement>(null);
  const show = useRef<(what: Named) => void>(() => {});
  const [named, setNamed] = useState<Named>({});
  const [sky, setSky] = useState<Sky | null>(null);
  const [opening, setOpening] = useState<Opening | null>(null);
  const [now, setNow] = useState(0);

  useEffect(() => {
    let left = false;
    fetch("/api/auth/me/sky", { credentials: "include" })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => !left && data && setSky({
        heroes: data.heroes ?? [], stories: data.stories ?? [], levels: data.levels ?? {}, opened: data.opened ?? {}, filled: data.filled ?? [],
      }))
      .catch(() => {}); // the sky without its stars
    return () => {
      left = true;
    };
  }, [version]);

  // A region that opened since this browser last showed it: the popup, then the stars drift
  // and the new ones blend in (only the popup when the player asks for less motion) - once on
  // the sky of all heroes and once on a hero's own (readSeen).
  const ownSky = !!hero;
  useEffect(() => {
    if (!sky) return;
    const who = `${sky.heroes[0]?.id ?? "none"}${ownSky ? " hero" : ""}`;
    const seen = readSeen(who);
    const levels = sky.levels;
    if (!seen) {
      writeSeen(who, levels);
      return;
    }
    const from = Object.fromEntries(Object.entries(levels).filter(([r, n]) => n > (seen[r] ?? 0)).map(([r, n]) => [r, n - 1]));
    if (!Object.keys(from).length) {
      // Nothing new; a region may be back at the start (after a database reset): remember that.
      writeSeen(who, levels);
      return;
    }
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame = 0;
    setOpening({ from, phase: "banner", t0: 0 });
    const timer = window.setTimeout(() => {
      if (still) {
        setOpening(null);
        writeSeen(who, levels);
        return;
      }
      const t0 = performance.now();
      setOpening({ from, phase: "move", t0 });
      const step = (t: number) => {
        setNow(t);
        if (t - t0 < DRIFT_MS + BLEND_MS - OVERLAP_MS) frame = requestAnimationFrame(step);
        else {
          setOpening(null);
          writeSeen(who, levels);
        }
      };
      frame = requestAnimationFrame(step);
    }, BANNER_MS);
    return () => {
      window.clearTimeout(timer);
      cancelAnimationFrame(frame);
      setOpening(null); // a new sky on the way: its own run decides what plays (or nothing)
    };
  }, [sky, ownSky]);

  // A constellation filled since this browser last showed it (backend sky `filled`): its own
  // popup once an opening has played - the first fill brings a gift, a fill again doesn't.
  // Remembered per player and view like the openings, so it shows at most twice.
  const [notice, setNotice] = useState<string | null>(null);
  useEffect(() => {
    if (!sky?.filled || opening) return;
    const who = `${sky.heroes[0]?.id ?? "none"}${ownSky ? " hero" : ""}`;
    const seen = readGiftsSeen(who);
    const stamps = Object.fromEntries(sky.filled.map((f) => [`${f.region}:${f.opening}:${f.figure}`, f.refilledAt ?? f.at]));
    if (!seen) {
      writeGiftsSeen(who, stamps);
      return;
    }
    const fresh = sky.filled.filter((f) => seen[`${f.region}:${f.opening}:${f.figure}`] !== (f.refilledAt ?? f.at));
    if (!fresh.length) {
      writeGiftsSeen(who, stamps);
      return;
    }
    const first = fresh.find((f) => seen[`${f.region}:${f.opening}:${f.figure}`] === undefined);
    const shown = first ?? fresh[0];
    const { text } = constellationName(shown.region, shown.opening, shown.figure);
    setNotice(
      (first
        ? first.keyFull
          ? `The wound of ${text} is closed. Your free login holds its three gifts already: a wallet earns the next ones.`
          : `The wound of ${text} is closed. A gift awaits you.`
        : `${text[0].toUpperCase()}${text.slice(1)} shines again. Its gift was given once.`)
      + (fresh.length > 1 ? ` (${fresh.length - 1} more)` : ""),
    );
    const timer = window.setTimeout(() => {
      setNotice(null);
      writeGiftsSeen(who, stamps);
    }, BANNER_MS * 2);
    return () => {
      window.clearTimeout(timer);
      setNotice(null);
    };
  }, [sky, ownSky, opening]);

  // The spots that wake in turn: heroes, stories and named figures by turns.
  const turns = useRef<{ heroes: string[]; stories: string[]; figures: string[] }>({ heroes: [], stories: [], figures: [] });
  const byKey = useRef(new Map<string, Figure>());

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
        const { heroes, stories, figures } = turns.current;
        const kinds = [heroes, stories, figures].filter((k) => k.length);
        if (kinds.length) {
          const from = kinds[turn % kinds.length];
          const key = from[Math.floor(turn / kinds.length) % from.length];
          const figure = from === figures ? byKey.current.get(key) : undefined;
          show.current(figure ? { region: figure.region, figure } : { region: (turn * 3) % REGIONS.length, spot: key });
        } else {
          show.current({ region: (turn * 3) % REGIONS.length });
        }
        turn++;
      }
      timer = window.setTimeout(wake, WAKE_EVERY_MS);
    };
    const eye = new IntersectionObserver((entries) => {
      // Out and in again may come as one report: the last of it is how things are.
      const seenNow = entries[entries.length - 1].isIntersecting;
      if (seenNow && !inView) {
        window.clearTimeout(timer);
        timer = window.setTimeout(wake, WAKE_FIRST_MS);
      }
      inView = seenNow;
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
  const levels = sky?.levels ?? NO_LEVELS;
  // While a region opens it shows its level before the opening until its stars have moved.
  const shownLevels = useMemo(() => (opening ? { ...levels, ...opening.from } : levels), [levels, opening]);
  const figures = useMemo(() => skyFigures(shownLevels), [shownLevels]);
  const moving = useMemo(() => new Set(opening?.phase === "move" ? Object.keys(opening.from).map(regionIndex) : []), [opening]);
  const still = useMemo(() => (moving.size ? figures.filter((f) => !moving.has(f.region)) : figures), [figures, moving]);
  const points = useMemo(() => [0, 1].map((disc) => linePoints(disc, still)), [still]);
  const spots = useMemo(
    () => (sky
      ? [...storySpots(sky, still, heroId), ...heroSpots(sky, still, heroId ? { id: heroId, alive: !!heroAlive } : undefined)]
      : []),
    [sky, still, heroId, heroAlive],
  );

  // A figure may be named: a birth sign always, any other once all its stars are lived.
  const nameable = useMemo(() => (f: Figure) => !!f.birthsign || (!!f.name && filled(f, stories)), [stories]);
  useEffect(() => {
    byKey.current = new Map(still.map((f) => [f.key, f]));
  }, [still]);

  // The birth signs of the living (where their set is in the sky).
  const signsOf = hero ? (hero.alive ? [hero.birthsign] : []) : (sky?.heroes ?? []).filter((s) => s.state === "alive").map((s) => s.birthsign);
  const glowing = [...new Set(signsOf)].map((b) => signFigure(still, b)).filter((f): f is Figure => !!f);

  // What a figure's star shows: the look of the story lived there, if any.
  const lookAt = useMemo(() => {
    const kinds = new Map(spots.filter((s) => !s.faint).map((s) => [s.key, s.kind]));
    const at = new Map(stories.map((s) => [`${regionIndex(s.region)}:${s.opening}:${s.figure}/${s.star}`, s.id]));
    return (figure: string, star: number) => {
      const id = at.get(`${figure}/${star}`);
      return id ? kinds.get(`story ${id}`) : undefined;
    };
  }, [spots, stories]);

  // The lines between lived stories, each fading from one star's colour to the
  // other's; a gold glow where a whole figure is a success.
  const lived = useMemo(() => {
    return still.filter((f) => f.active).map((f) => {
      const looks = f.stars.map((_, i) => lookAt(f.key, i));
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
  }, [still, lookAt]);
  // Gradient ids, unique on the page.
  const fadeId = useId().replace(/[^A-Za-z0-9_-]/g, "");

  const onTap = (e: MouseEvent<HTMLDivElement>, disc: number) => {
    const b = e.currentTarget.getBoundingClientRect();
    const p: Point = [
      (((e.clientX - b.left) / b.width) * 2 * R - R) / DISC,
      (((e.clientY - b.top) / b.height) * 2 * R - R) / DISC,
    ];
    const nearest = (from: Spot[]) => from
      .filter((spot) => spot.disc === disc)
      .map((spot) => ({ spot, far: Math.hypot(spot.at[0] - p[0], spot.at[1] - p[1]) }))
      .filter(({ far }) => far < 0.075)
      .sort((x, y) => x.far - y.far)[0];
    // A story's star first: a hero's star beneath it doesn't count.
    const story = nearest(spots.filter((s) => s.key.startsWith("story ")));
    if (story) {
      show.current({ spot: story.spot.key, tapped: true });
      return;
    }
    const [figure] = still
      .filter((f) => f.disc === disc && f.active)
      .map((f) => ({ f, far: within(f, p) ? 0 : distanceTo(f, p) }))
      .filter(({ far }) => far < 0.08)
      .sort((x, y) => x.far - y.far);
    if (figure) {
      show.current({ region: figure.f.region, figure: figure.f, tapped: true });
      return;
    }
    const soul = nearest(spots.filter((s) => !s.key.startsWith("story ")));
    if (soul) {
      show.current({ spot: soul.spot.key, tapped: true });
      return;
    }
    const region = regionAt(disc, p);
    if (region >= 0) show.current({ region, tapped: true });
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
    turns.current = {
      heroes: keys.filter((k) => !k.startsWith("story ")),
      stories: keys.filter((k) => k.startsWith("story ")),
      figures: still.filter((f) => f.active && nameable(f)).map((f) => f.key),
    };
  }, [standing, still, nameable]);

  // A tapped spot that has more to say than its standing name.
  const asked = named.tapped ? spots.find((s) => s.key === named.spot && s.lines.length) : undefined;
  const awakeSign = spots.find((s) => s.key === named.spot)?.sign;
  const sign = hero && signFigure(START, hero.birthsign);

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
              <Ground disc={disc} figures={still} turning />
              {opening?.phase === "move" && <OpeningDrawing disc={disc} opening={opening} now={now} />}
              {/* Each region's sky, counted in gold: I at the start, II after its first opening... */}
              {REGIONS.map((g, i) => {
                if (g.disc !== disc) return null;
                const [x, y] = px(countAt(i));
                return (
                  <text key={`count ${g.group}`} x={x.toFixed(1)} y={y.toFixed(1)} className={`${styles.count} ${g.from === null ? styles.countCentre : ""}`}>
                    {roman((shownLevels[g.group] ?? 0) + 1)}
                  </text>
                );
              })}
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
                  <g key={f.key} className={awakeSign?.key === f.key ? styles.awake : ""}>
                    <path d={figureLines(f)} className={styles.glow} />
                    <path d={figureLines(f)} className={styles.signLine} />
                    {f.stars.map(([x, y], i) => (
                      <circle key={i} cx={R + x * DISC} cy={R + y * DISC} r={(i ? 2 : 2.7) * (f.size ? 0.75 : 1)} className={styles.signStar} />
                    ))}
                  </g>
                ))}
              </svg>
            )}
            <svg viewBox={`0 0 ${2 * R} ${2 * R}`} className={styles.above} aria-hidden="true">
              <Sparkles disc={disc} glowing={spots} figures={still} />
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
                <g key={l.figure.key}>
                  {l.gold && <path d={l.path} className={styles.goldGlow} />}
                  {l.segments.map((s) => (
                    <FadeLine
                      key={s.key}
                      id={`${fadeId}-${l.figure.key.replace(/[^0-9a-z-]/gi, "_")}-${s.key}`}
                      a={s.a}
                      b={s.b}
                      from={s.from}
                      to={s.to}
                      className={styles.livedLine}
                    />
                  ))}
                </g>
              ))}
              {named.figure?.disc === disc && <Lit figure={named.figure} named={nameable(named.figure)} />}
              {spots.filter((spot) => spot.disc === disc).map((spot) => (
                <Star key={spot.key} kind={spot.kind} at={spot.at} faint={spot.faint} small={spot.small} awake={named.spot === spot.key} />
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
        <div className={`${styles.banner} ${opening?.phase === "banner" || (!opening && notice) ? styles.bannerOn : ""}`} aria-live="polite">
          {opening ? OPEN_TEXT : notice ?? ""}
        </div>
        {/* The gifts waiting (a key account: how long it keeps them) - over the whole screen and
            on the sky of all heroes; the quest stars waiting only on the sky of all heroes (a
            hero's own map has the claim card). */}
        {(full || !hero) && (
          <div className={styles.corner}>
            <GiftTimer version={version} onHeroMap={!!hero} />
            {!hero && <QuestStarsWaiting canGive={!!sky?.heroes.some((s) => s.state === "alive")} />}
          </div>
        )}
        {children}
      </div>
      {sky && sky.heroes.length > 0 && (
        <ul className={h.visuallyHidden}>
          {REGIONS.map((g) => <li key={g.group}>{g.group}: sky {(levels[g.group] ?? 0) + 1}</li>)}
          {sky.heroes.map((s) => <li key={s.id}>{s.name}: {s.state}</li>)}
          {stories.map((s) => <li key={s.id}>{s.title}: {ENDED[storyState(s, sky.heroes) as keyof typeof ENDED] ?? "its heroes are gone"}</li>)}
        </ul>
      )}
      <p className={styles.note}>
        {sign && `Born under the ${figureName(sign)}, in ${REGIONS[sign.region].group}. Every story lived will light a star.`}
        {!hero && sky && sky.heroes.length === 0 && "The sky waits for your first hero."}
        {!hero && sky && sky.heroes.length > 0 && (
          <>
            Every hero has a star near the sign they were born under: <span className={styles.goneWord}>grey</span> while
            they live, <span className={styles.deadWord}>red</span> when they die, a <span className={styles.goneWord}>grey ring</span> once
            they are gone. A full region opens: new stars come, the oldest turn grey.
          </>
        )}
      </p>
      {full && <SkyKey />}
    </section>
  );
}
