import skyData from "../../backend/data/sky.json";

// The sky of souls (ARCHITECTURE.md): the star file, placed on two discs of radius 1.

export type Point = readonly [x: number, y: number];

export interface Figure {
  /** Its place in the file: what a story's star is stored by, with the star's number. */
  index: number;
  region: number;
  disc: number;
  /** The birth sign it is, or the name of a figure from the legends. */
  birthsign?: string;
  name?: string;
  stars: Point[];
  lines: number[][];
  /** A birth sign's places for the life stars of the heroes born under it. */
  lifePlaces: Point[];
  /** For each life place, the star of the sign its thin line goes to; never changes. */
  lifeLinks: number[];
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

/** How a run ended for a hero (backend/sky.py RESULTS). */
export type RunResult = "success" | "alive" | "died";

/** A story's star: the player's heroes have lived it. */
export interface StoryStar {
  id: string;
  title: string;
  figure: number;
  star: number;
  /** The last run, character id -> result. */
  last: Record<string, RunResult>;
  /** Each hero's own last run. */
  heroes: Record<string, RunResult>;
}

export interface Sky {
  heroes: LifeStar[];
  stories: StoryStar[];
}

/** What a story's star shows: always the last run - of anyone, or of one hero. "gone":
 *  nobody from the last run is left; "others": lived, but not by this hero. */
export type StoryState = RunResult | "gone" | "others";

export function storyState(story: StoryStar, heroes: LifeStar[], heroId?: string): StoryState {
  if (heroId) return story.heroes[heroId] ?? "others";
  const there = new Set(heroes.filter((h) => h.state !== "gone").map((h) => h.id));
  const results = Object.values(story.last);
  if (!Object.keys(story.last).some((id) => there.has(id))) return "gone";
  return (["died", "success"] as const).find((r) => results.includes(r)) ?? "alive";
}

/** The figures open in a sky: each region's first, and the next one when all before it are full. */
export function openFigures(stories: StoryStar[]): Set<number> {
  const open = new Set<number>();
  const full = (f: Figure) => stories.filter((s) => s.figure === f.index).length >= f.stars.length;
  for (const f of FIGURES) {
    if (FIGURES.every((g) => g.region !== f.region || g.index >= f.index || full(g))) open.add(f.index);
  }
  return open;
}

const { core, twist } = skyData;
export const REGIONS = skyData.regions as { group: string; disc: number; from: number | null }[];

const RAD = Math.PI / 180;
/** Longitude (clockwise from the top) and latitude (+-90 in the centre, 0 at the rim) on the disc. */
export const onDisc = (lon: number, lat: number): Point => {
  const r = (90 - Math.abs(lat)) / 90;
  return [Math.sin(lon * RAD) * r, -Math.cos(lon * RAD) * r];
};

export const FIGURES: Figure[] = (skyData.figures as { region: string; birthsign?: string; name?: string; stars: number[][]; lines: number[][]; lifePlaces?: number[][]; lifeLinks?: number[] }[])
  .map((f, index) => {
    const region = REGIONS.findIndex((r) => r.group === f.region);
    return {
      index,
      region,
      disc: REGIONS[region].disc,
      birthsign: f.birthsign,
      name: f.name,
      stars: f.stars.map(([lon, lat]) => onDisc(lon, lat)),
      lines: f.lines,
      lifePlaces: (f.lifePlaces ?? []).map(([lon, lat]) => onDisc(lon, lat)),
      lifeLinks: f.lifeLinks ?? [],
    };
  });

/** How far a curved region has turned at this latitude. */
const turned = (lat: number) => (twist * (core - lat)) / core;

/** The circle in the centre of a disc, as a radius. */
export const CORE_RADIUS = (90 - core) / 90;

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

/** A sweeping dashed line as on old charts: the sun's way, half of it on each disc, from
 *  rim to rim (the rim is the equator). Steeper than the real one's 23 degrees. */
export function ecliptic(disc: number): Point[] {
  const [tilt, from] = [34, 200];
  return Array.from({ length: 41 }, (_, i) => {
    const way = i * 4.5;
    const lat = Math.atan(Math.tan(tilt * RAD) * Math.sin(way * RAD)) / RAD;
    return onDisc(from + way + (disc ? 180 : 0), disc ? -lat : lat);
  });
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
export function distanceTo(figure: Figure, [x, y]: Point): number {
  return Math.min(...figure.lines.map(([i, j]) => {
    const [a, b] = [figure.stars[i], figure.stars[j]];
    const [dx, dy] = [b[0] - a[0], b[1] - a[1]];
    const t = Math.max(0, Math.min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy)));
    return Math.hypot(x - a[0] - t * dx, y - a[1] - t * dy);
  }));
}

/** Whether a point lies among a figure's stars (in its outline, the gaps between its arms too). */
export function within(figure: Figure, [x, y]: Point): boolean {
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
