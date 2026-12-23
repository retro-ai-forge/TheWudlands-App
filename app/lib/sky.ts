import skyData from "../../backend/data/sky.json";

// The sky of souls (ARCHITECTURE.md): the star file (version 2, made by
// scripts/sky/generate_sky.py), placed on two discs of radius 1.
//
// Openings: every region shows three sets of figures - large, middle and grey. When
// every star of its large set is taken the region opens (backend/sky.py): the large
// set shrinks to middle, the middle to grey, the grey leaves and a new large set comes;
// after five openings the sky is the start again. A smaller size: outer regions keep
// "shrink.outer" of a star's distance to the rim, the centre "shrink.centre" of its
// distance to the middle.

export type Point = readonly [x: number, y: number];

/** A figure of the file, at full size. */
interface FileFigure {
  birthsign?: string;
  name?: string;
  stars: Point[];
  lines: number[][];
}

/** A figure as a player's sky shows it now. */
export interface Figure {
  /** `${region}:${opening}:${index}`: unique on the map. */
  key: string;
  region: number;
  disc: number;
  /** The opening at which its set was large: with `index` and a star's number what a story is stored by.
   *  Below 0: a set the sky starts with, never filled. */
  opening: number;
  /** Its place in its set. */
  index: number;
  /** 0 large, 1 middle, 2 grey. */
  size: number;
  /** Large or middle, and not one the sky starts with: it can be tapped and lived again. */
  active: boolean;
  /** The birth sign it is, or the name of a figure from the legends. */
  birthsign?: string;
  name?: string;
  stars: Point[];
  lines: number[][];
}

/** A hero's life star, as GET /api/auth/me/sky sends it (backend/sky.py). */
export interface LifeStar {
  id: string;
  name: string;
  birthsign: string;
  place: number;
  /** "gone": the hero was deleted. */
  state: "alive" | "dead" | "gone";
}

/** How a run ended for a hero (backend/sky.py RESULTS): "alive" came back without a success,
 *  "ran" ran away - both silver. */
export type RunResult = "success" | "alive" | "ran" | "died";

/** Where a story's star is: region (its name), the opening its set was large at, figure and star. */
export interface StarPlace {
  region: string;
  opening: number;
  figure: number;
  star: number;
}

/** A story's star: the player's heroes have lived it. */
export interface StoryStar extends StarPlace {
  id: string;
  title: string;
  /** The last run, character id -> result. */
  last: Record<string, RunResult>;
  /** Each hero's own last run. */
  heroes: Record<string, RunResult>;
}

export interface Sky {
  heroes: LifeStar[];
  stories: StoryStar[];
  /** Each region's openings so far, by name. */
  levels: Record<string, number>;
  /** When each region last opened, by name. */
  opened?: Record<string, string>;
  /** The constellations that earned a gift (backend sky `filled`): the map's popups. */
  filled?: FilledFigure[];
}

export interface FilledFigure {
  region: string;
  opening: number;
  figure: number;
  /** When it was first all gold. */
  at: string;
  /** When it was last gold again after losing it (no new gift). */
  refilledAt: string | null;
  /** It earned no gift: a key account held its three already (backend gifts.has_room). */
  keyFull?: boolean;
}

/** What a story's star shows: always the last run - of anyone, or of one hero. "gone":
 *  nobody from the last run is left; "others": lived, but not by this hero. */
export type StoryState = RunResult | "gone" | "others";

export function storyState(story: { last: Record<string, RunResult>; heroes?: Record<string, RunResult> }, heroes: LifeStar[], heroId?: string): StoryState {
  if (heroId && story.heroes) return story.heroes[heroId] ?? "others";
  const there = new Set(heroes.filter((h) => h.state !== "gone").map((h) => h.id));
  const results = Object.values(story.last);
  if (!Object.keys(story.last).some((id) => there.has(id))) return "gone";
  return (["died", "success", "alive", "ran"] as const).find((r) => results.includes(r)) ?? "alive";
}

const { core, twist } = skyData;
export const CYCLE: number = skyData.cycle;
const SHRINK = skyData.shrink as { outer: number; centre: number };

type FileRegion = { group: string; disc: number; from: number | null; sets: FileFigure[][] };
const FILE_REGIONS = skyData.regions as unknown as FileRegion[];
export const REGIONS = FILE_REGIONS.map(({ group, disc, from }) => ({ group, disc, from }));
export const regionIndex = (name: string) => REGIONS.findIndex((r) => r.group === name);

/** A birth sign's places for the life stars of the heroes born under it. */
export const LIFE_PLACES = skyData.lifePlaces as unknown as Record<string, Point[]>;

/** Which of a region's five sets is large at this opening. */
export const setIndex = (opening: number) => (((-opening) % CYCLE) + CYCLE) % CYCLE;

/** A point of a region at a smaller size (0 large, 1 middle, 2 grey, 3 where a grey one goes as it leaves). */
export function sized(region: number, [x, y]: Point, size: number): Point {
  if (!size) return [x, y];
  if (REGIONS[region].from === null) {
    const k = SHRINK.centre ** size;
    return [x * k, y * k];
  }
  const r = Math.hypot(x, y);
  const k = (1 - (1 - r) * SHRINK.outer ** size) / r;
  return [x * k, y * k];
}

/** A region's figures of one opening at a size. */
export function figuresAt(region: number, opening: number, size: number): Figure[] {
  const { disc } = REGIONS[region];
  return FILE_REGIONS[region].sets[setIndex(opening)].map((f, index) => ({
    key: `${region}:${opening}:${index}`,
    region,
    disc,
    opening,
    index,
    size,
    active: size <= 1 && opening >= 0,
    birthsign: f.birthsign,
    name: f.name,
    stars: f.stars.map((p) => sized(region, p, size)),
    lines: f.lines,
  }));
}

/** What a region shows at its level: the large, middle and grey set (grey first, so the large lie on top). */
export function shownFigures(region: number, level: number): Figure[] {
  return [2, 1, 0].flatMap((size) => figuresAt(region, level - size, size));
}

/** Every region's figures as a player's sky shows them now (levels by region name; missing: 0). */
export function skyFigures(levels: Record<string, number> = {}): Figure[] {
  return REGIONS.flatMap((r, i) => shownFigures(i, levels[r.group] ?? 0));
}

/** A story's star where it is now: its figure and point, or none when it has left the sky. */
export function starOf(figures: Figure[], place: StarPlace): { figure: Figure; at: Point } | null {
  const figure = figures.find((f) => f.region === regionIndex(place.region) && f.opening === place.opening && f.index === place.figure);
  const at = figure?.stars[place.star];
  return figure && at ? { figure, at } : null;
}

/** Whether every star of a figure is lived (any colour): then it may be named. */
export function filled(figure: Figure, stories: StoryStar[]): boolean {
  const lit = stories.filter((s) => regionIndex(s.region) === figure.region && s.opening === figure.opening && s.figure === figure.index);
  return lit.length >= figure.stars.length;
}

/** The figure of a birth sign: the first of its region's start set. */
export function signFigure(figures: Figure[], birthsign: string): Figure | undefined {
  return figures.find((f) => f.birthsign === birthsign);
}

const RAD = Math.PI / 180;
/** Longitude (clockwise from the top) and latitude (+-90 in the centre, 0 at the rim) on the disc. */
export const onDisc = (lon: number, lat: number): Point => {
  const r = (90 - Math.abs(lat)) / 90;
  return [Math.sin(lon * RAD) * r, -Math.cos(lon * RAD) * r];
};

/** How far a curved region has turned at this latitude. */
const turned = (lat: number) => (twist * (core - lat)) / core;

/** The circle in the centre of a disc, as a radius. */
export const CORE_RADIUS = (90 - core) / 90;

/** The longitude a curved region's middle has at this latitude (it turns toward the rim):
 *  where the Create page's Story Tags lay a group's genres. */
export function regionMiddle(region: number, lat: number): number {
  return REGIONS[region].from! + 60 + turned(lat);
}

/** Where a region's sky is counted (its Roman numeral): the centre's middle, a curved
 *  region's middle near the rim. */
export function countAt(region: number): Point {
  const { from } = REGIONS[region];
  if (from === null) return [0, 0];
  const lat = 8;
  return onDisc(from + 60 + turned(lat), lat);
}

/** A number in Roman numerals (1 = I). */
export function roman(n: number): string {
  const steps: [number, string][] = [[1000, "M"], [900, "CM"], [500, "D"], [400, "CD"], [100, "C"], [90, "XC"], [50, "L"], [40, "XL"], [10, "X"], [9, "IX"], [5, "V"], [4, "IV"], [1, "I"]];
  let out = "";
  for (const [value, letters] of steps) {
    while (n >= value) {
      out += letters;
      n -= value;
    }
  }
  return out;
}

/** Where a curved region begins: from the circle out to the rim. */
export function border(region: number): Point[] {
  const from = REGIONS[region].from!;
  return Array.from({ length: 17 }, (_, i) => {
    const lat = core * (1 - i / 16);
    return onDisc(from + turned(lat), lat);
  });
}

/** The arc a region's name is written on, to be read from below. */
export function nameArc(region: number): Point[] {
  const { from } = REGIONS[region];
  const lat = from === null ? 60 : 30;
  const middle = from === null ? 180 : from + 60 + turned(lat);
  const half = from === null ? 86 : 57;
  const below = Math.cos(middle * RAD) < -0.05;
  return Array.from({ length: 25 }, (_, i) => onDisc(middle + (below ? 1 : -1) * half * (1 - i / 12), lat - (below && from !== null ? 3 : 0)));
}

/** The sun's way: tilted against the rim (the equator) - steeper than the real one's 23
 *  degrees - and where on the first disc it starts. */
const ECLIPTIC = { tilt: 34, from: 200 };

/** A point of the sun's way: `way` 0..180 crosses a disc from rim to rim; outside that it
 *  lies past the rim, where it runs on in the other disc (the Milky Way, milkyWay.ts, goes
 *  that far). */
export function eclipticAt(disc: number, way: number): Point {
  const lat = Math.atan(Math.tan(ECLIPTIC.tilt * RAD) * Math.sin(way * RAD)) / RAD;
  const lon = (ECLIPTIC.from + way + (disc ? 180 : 0)) * RAD;
  const r = (90 - lat) / 90;
  return [Math.sin(lon) * r, -Math.cos(lon) * r];
}

/** A sweeping dashed line as on old charts: the sun's way, half of it on each disc, from
 *  rim to rim. */
export function ecliptic(disc: number): Point[] {
  return Array.from({ length: 41 }, (_, i) => eclipticAt(disc, i * 4.5));
}

/** The region a point on a disc lies in, or -1 outside it. */
export function regionAt(disc: number, [x, y]: Point): number {
  const r = Math.hypot(x, y);
  if (r > 1) return -1;
  const lat = 90 - 90 * r;
  if (lat >= core) return REGIONS.findIndex((g) => g.disc === disc && g.from === null);
  const lon = Math.atan2(x, -y) / RAD - turned(lat);
  return REGIONS.findIndex((g) => g.disc === disc && g.from !== null && (((lon - g.from) % 360) + 360) % 360 < 120);
}

/** How far a point is from a figure's nearest line. */
export function distanceTo(figure: { stars: Point[]; lines: number[][] }, [x, y]: Point): number {
  return Math.min(...figure.lines.map(([i, j]) => {
    const [a, b] = [figure.stars[i], figure.stars[j]];
    const [dx, dy] = [b[0] - a[0], b[1] - a[1]];
    const t = Math.max(0, Math.min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy)));
    return Math.hypot(x - a[0] - t * dx, y - a[1] - t * dy);
  }));
}

/** Whether a point lies among a figure's stars (in its outline, the gaps between its arms too). */
export function within(figure: { stars: Point[] }, [x, y]: Point): boolean {
  const points = [...figure.stars].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const side = (a: Point, b: Point, p: Point) => (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]);
  const half = (from: Point[]) => {
    const out: Point[] = [];
    for (const p of from) {
      while (out.length > 1 && side(out[out.length - 2], out[out.length - 1], p) <= 0) out.pop();
      out.push(p);
    }
    return out.slice(0, -1);
  };
  const hull = [...half(points), ...half([...points].reverse())];
  return hull.every((a, i) => side(a, hull[(i + 1) % hull.length], [x, y]) >= 0);
}
