import { eclipticAt, type Point } from "@/app/lib/sky";

// The Milky Way of the sky of souls, as on old star charts: a band along the dashed sun's
// way (eclipticAt), under the small stars, turning with them (SkyMap.tsx Field). `g` runs
// round both discs along it, 0..360: the first disc's way 0..180 is g 0..180, the second's
// g 180..360, and past the rim it runs on in the other disc. Broad and bright toward the
// galaxy's centre (g 275, on the second disc), narrow and faint on its far side; star clouds
// where the real ones are; the Great Rift (g 195-325) splitting it, black at its heart, with
// dark branches like tree limbs that reach only outward, toward the rim; the Coalsack.
// Seeded: the same for everyone. Its colours, a photo's, are in SkyMap.module.css (.milky).

/** How much the glow, its colour and the star clouds show; how dark the dust is. */
const SHOW = 0.45;
const DUST = 0.92;
/** The whole band, glow, dust and its stars alike, per disc: the first disc's (the galaxy's
 *  far side, narrow and faint) shows fully, the second's (its bright centre) more softly. */
export const WHOLE = [1, 0.6];

/** The galaxy's centre, as g. */
const CENTRE = 275;

export type GlowTone = "edge" | "haze" | "glow" | "core";
export type TintTone = "tan" | "rust" | "umber" | "cream" | "blue" | "rose";

/** A soft round patch; `r` in disc units (the disc's radius is 1). */
export interface Patch {
  at: Point;
  r: number;
  a: number;
}

export interface Band {
  /** The glow, broad and faint outside to narrow and bright in the middle, ragged at the edges. */
  glow: { points: Point[]; alpha: number; tone: GlowTone }[];
  /** Colour, faint and soft. */
  tints: (Patch & { tone: TintTone })[];
  /** Star clouds, and a mottle all along it. */
  clouds: (Patch & { warm: boolean })[];
  /** Dark dust: the rift's lanes and its branches; `w` in disc units. */
  lanes: { from: Point; to: Point; w: number; a: number }[];
  /** Dark specks, and the Coalsack. */
  holes: Patch[];
  /** Many faint stars crowded into it; `r` in the drawing's units, as the small stars'. */
  stars: Patch[];
}

const RAD = Math.PI / 180;

function seeded(seed: number) {
  let s = seed;
  return () => (s = (s * 16807) % 2147483647) / 2147483647;
}

/** Smooth and seeded: a sum of waves, about -1..1. */
function noise(rand: () => number, terms: number, base: number) {
  const waves = Array.from({ length: terms }, (_, k) => ({ f: base * (k + 1) * (0.6 + rand() * 0.8), p: rand() * 7, a: 1 / (k + 1) }));
  const norm = waves.reduce((s, w) => s + w.a, 0);
  return (t: number) => waves.reduce((s, w) => s + w.a * Math.sin(w.f * t * RAD + w.p), 0) / norm;
}

/** How far apart two places along the band are, in degrees (0..180). */
const gap = (a: number, b: number) => Math.abs(((((a - b) % 360) + 540) % 360) - 180);

const GLOW: [share: number, alpha: number, tone: GlowTone][] = [[1.7, 0.02, "edge"], [1.0, 0.024, "haze"], [0.66, 0.03, "glow"], [0.36, 0.04, "core"]];
// The real star clouds: Cygnus (g 200), Scutum (247), Sagittarius (278, 292), Carina (347), two faint ones.
const CLOUDS: [g: number, size: number, a: number][] = [[200, 6, 0.12], [247, 5, 0.14], [278, 8, 0.17], [292, 6, 0.13], [347, 6, 0.1], [40, 5, 0.06], [140, 5, 0.06]];
// Where dark branches leave the band: Ophiuchus by the rift, Taurus on the far side.
const BRANCHES: [g: number, a: number][] = [[252, 0.85], [260, 0.9], [268, 0.85], [276, 0.7], [244, 0.7], [120, 0.55], [132, 0.5]];
const PALETTE: [TintTone, number][] = [["tan", 4], ["rust", 3], ["umber", 2], ["cream", 3], ["blue", 3], ["rose", 1]];

function build(disc: number): Band {
  const rand = seeded(311); // the same waves on both discs, so the band runs on across the rim
  const wob = noise(rand, 6, 2);
  const wob2 = noise(rand, 6, 5);
  const edge = noise(rand, 7, 9);
  const edge2 = noise(rand, 7, 13);
  const riftOff = noise(rand, 5, 4);
  const split = noise(rand, 4, 6);
  const lumps = Array.from({ length: 9 }, () => ({ g: rand() * 360, w: (rand() - 0.35) * 6, s: 8 + rand() * 14 }));
  const local = seeded(911 + disc * 53); // what is scattered differs per disc
  const shift = disc ? 180 : 0;
  const G = (way: number) => way + shift;
  const ways: number[] = [];
  for (let w = -14; w <= 194; w += 1.2) ways.push(w);
  const anyWay = () => ways[Math.floor(local() * ways.length)];

  /** The band's half width at a place, in degrees of sky. */
  const width = (way: number) => {
    const g = G(way);
    return Math.max(
      2.5,
      4.5 + 11 * Math.exp(-((gap(g, CENTRE) / 45) ** 2)) + 2.6 * wob(g) + 1.2 * wob2(g * 1.7) +
        lumps.reduce((s, l) => s + l.w * Math.exp(-((gap(g, l.g) / l.s) ** 2)), 0),
    );
  };
  const bright = (way: number) => {
    const g = G(way);
    return 0.55 + 0.45 * Math.exp(-((gap(g, CENTRE) / 60) ** 2)) - 0.25 * Math.exp(-((gap(g, CENTRE + 180) / 55) ** 2));
  };
  /** A point `off` degrees of sky to one side of the line. */
  const point = (way: number, off: number): Point => {
    const p = eclipticAt(disc, way);
    const q = eclipticAt(disc, way + 0.5);
    const dx = q[0] - p[0];
    const dy = q[1] - p[1];
    const L = Math.hypot(dx, dy) || 1;
    return [p[0] - ((dy / L) * off) / 90, p[1] + ((dx / L) * off) / 90];
  };

  const glow = GLOW.map(([share, alpha, tone], li) => {
    const rag = (g: number) => 0.38 * edge(g * 1.3 + li * 40) + 0.18 * edge2(g * 3.1 + li * 17);
    const rag2 = (g: number) => 0.38 * edge2(g * 1.2 + li * 70) + 0.18 * edge(g * 2.9 + li * 23);
    const top = ways.map((w) => point(w, share * width(w) * (1 + rag(G(w))) + 1.6 * wob2(G(w))));
    const bottom = ways.map((w) => point(w, -share * width(w) * (1 + rag2(G(w))) + 1.6 * wob2(G(w)))).reverse();
    return { points: [...top, ...bottom], alpha: alpha * SHOW, tone };
  });

  const clouds: Band["clouds"] = [];
  for (const [g, size, a] of CLOUDS) {
    const way = g - shift;
    if (way < -6 || way > 186) continue;
    for (let k = 0; k < 6; k++) {
      clouds.push({
        at: point(way + (local() - 0.5) * size * 1.6, (local() - 0.5) * width(way) * 0.8),
        r: (size * (0.5 + local() * 0.6)) / 90,
        a: 0.45 * a * (0.5 + local() * 0.6),
        warm: gap(g, CENTRE) < 40,
      });
    }
  }
  for (let k = 0; k < 420; k++) {
    const way = anyWay();
    const across = ((local() + local() + local() - 1.5) / 1.5) * width(way);
    clouds.push({ at: point(way, across), r: (0.6 + local() * 2.6) / 90, a: 0.018 * bright(way) * Math.max(0, 1 - Math.abs(across) / (width(way) * 1.1)), warm: false });
  }

  // The rift: where it splits, two strands.
  const lanes: Band["lanes"] = [];
  const rift = ways
    .map((w) => {
      const g = G(w);
      const into = Math.min(1, (g - 195) / 10, (325 - g) / 10);
      return {
        w,
        g,
        off: 2.4 * riftOff(g) + 0.6,
        wd: 1.6 * (1.6 + 2.4 * Math.exp(-((gap(g, 262) / 32) ** 2))) * Math.max(0, into),
        a: 0.4 + 0.5 * Math.exp(-((gap(g, 262) / 22) ** 2)),
      };
    })
    .filter((r) => r.wd > 0);
  for (let k = 1; k < rift.length; k++) {
    const [a, b] = [rift[k - 1], rift[k]];
    const two = split(a.g) > 0.25;
    for (const s of two ? [-1, 1] : [0]) {
      lanes.push({ from: point(a.w, a.off + s * 1.4), to: point(b.w, b.off + s * 1.4), w: ((a.wd + b.wd) / 2 / 90) * (two ? 0.6 : 1), a: a.a });
    }
  }
  // Branches, forking as they go; one that would turn back toward the middle ends there.
  const grow = (from: Point, angle: number, length: number, w: number, a: number, depth: number) => {
    if (depth > 4 || length < 0.012) return;
    const to: Point = [from[0] + Math.cos(angle) * length, from[1] + Math.sin(angle) * length];
    if (Math.hypot(...to) < Math.hypot(...from)) return;
    lanes.push({ from, to, w, a });
    const forks = local() < 0.6 ? 2 : 1;
    for (let f = 0; f < forks; f++) {
      grow(to, angle + (local() - 0.5) * 1.1 + (f ? 0.5 : -0.3), length * (0.55 + local() * 0.25), w * 0.68, a * 0.85, depth + 1);
    }
  };
  for (const [g, a] of BRANCHES) {
    const way = g - shift;
    if (way < 2 || way > 178) continue;
    const off = rift.find((r) => Math.abs(r.g - g) < 1.5)?.off ?? 0;
    const p = point(way, off);
    const [plus, minus] = [point(way, 9), point(way, -9)];
    const out = Math.hypot(...plus) > Math.hypot(...minus) ? plus : minus;
    grow(p, Math.atan2(out[1] - p[1], out[0] - p[0]) + (local() - 0.5) * 0.7, 0.07 + local() * 0.07, 0.02, a, 0);
  }

  const holes: Patch[] = [];
  const coalsack = 334 - shift;
  if (coalsack > 2 && coalsack < 178) holes.push({ at: point(coalsack, 1), r: 4.8 / 90, a: 0.95 });
  for (let k = 0; k < 28; k++) {
    const way = anyWay();
    holes.push({ at: point(way, (local() - 0.5) * width(way) * 1.2), r: (0.7 + local() * 1.8) / 90, a: 0.25 + local() * 0.35 });
  }
  // The bulge round the galaxy's centre: warm and soft.
  const bulge = CENTRE - shift;
  if (bulge > -10 && bulge < 190) {
    for (let k = 0; k < 5; k++) {
      clouds.push({ at: point(bulge + (local() - 0.5) * 14, (local() - 0.5) * 6), r: (7 + local() * 6) / 90, a: 0.1 + local() * 0.06, warm: true });
    }
  }

  const total = PALETTE.reduce((s, [, w]) => s + w, 0);
  const pick = (): TintTone => {
    let r = local() * total;
    for (const [tone, w] of PALETTE) if ((r -= w) <= 0) return tone;
    return PALETTE[0][0];
  };
  const tints: Band["tints"] = [];
  for (let k = 0; k < 46; k++) {
    const way = anyWay();
    tints.push({
      at: point(way, (local() - 0.5) * width(way)),
      r: (width(way) * (0.5 + local() * 0.8)) / 90,
      a: (0.05 + local() * 0.06) * (0.6 + 0.6 * bright(way)),
      tone: pick(),
    });
  }

  const stars: Patch[] = [];
  for (let k = 0; k < 1000; k++) {
    const way = anyWay();
    stars.push({ at: point(way, (local() + local() - 1) * width(way) * 1.1), r: 0.25 + local() ** 3 * 0.55, a: 0.12 + local() * 0.24 });
  }

  for (const c of clouds) c.a *= SHOW;
  for (const t of tints) t.a *= SHOW;
  for (const s of stars) s.a *= 0.6;
  for (const l of lanes) l.a *= DUST;
  for (const h of holes) h.a *= DUST;
  return { glow, tints, clouds, lanes, holes, stars };
}

const bands: Band[] = [];

/** A disc's part of the Milky Way, made once. */
export function milkyWay(disc: number): Band {
  return (bands[disc] ??= build(disc));
}
