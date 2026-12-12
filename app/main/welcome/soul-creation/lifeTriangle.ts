// The Soul Creation wizard's life triangle (page 1): one joystick on the sun
// illustration (equilize-middle-illu.png) sets the hero's age and how much
// Body and Soul they get. Pure geometry: the wizard keeps the joystick's
// offset (pixels from the illustration's centre) and the illustration's box,
// and asks these functions what they mean.
//
// The budget numbers live in backend/data/character-creation-rules.json,
// which the server's check (backend/character_creation.py) reads too;
// tests/test_character_creation.py replays these formulas.
import creationRules from "@/backend/data/character-creation-rules.json";
import { LIFE_ENERGY_MAX_AGE_MONTHS, LIFE_ENERGY_MIN_AGE_MONTHS } from "@/app/lib/ageScaling";

export type Point = { x: number; y: number };
export type IlluBox = { boxWidth: number; boxHeight: number };
/** The illustration's alpha channel at its natural resolution. */
export type IlluMask = { data: Uint8ClampedArray; width: number; height: number };

export const ILLU_SRC = "/images/soul-creation/equilize-middle-illu.png";
/** The age a hero starts at, where the joystick rests when the triangle wakes. */
export const DEFAULT_AGE_MONTHS = 28 * 12;
// Matches what bodySoulAt produces at the resting point (age 28, dead-centre
// on the Body/Soul axis), so waking the triangle doesn't jump from it.
export const DEFAULT_BODY_SOUL = { body: 25, soul: 25, bodySoulSum: 50 };

const BODY_SOUL_RATIO_MAX: number = creationRules.group.max; // dominant attribute, at either end of the axis
const BODY_SOUL_RATIO_MIN: number = creationRules.group.min; // yielding attribute, at either end of the axis
// The total of Body + Soul isn't fixed - it peaks near mid-age (104, the raw
// split's own natural maximum, reached near the Body/Soul axis itself), tapers
// to 90 at the oldest end, and drops much further to 33 at the youngest end.
const BODY_SOUL_SUM_AT_OLDEST: number = creationRules.bodySoulSum.atOldest;
const BODY_SOUL_SUM_PEAK: number = creationRules.bodySoulSum.peak;
const BODY_SOUL_SUM_AT_YOUNGEST: number = creationRules.bodySoulSum.atYoungest;
const BODY_SOUL_SUM_PEAK_AGE_T: number = creationRules.bodySoulSum.peakAt; // where along the age diagonal the peak sits

const ALPHA_THRESHOLD = 24;
// highest/mostLeft sit on the same line through the centre but, since the
// shape isn't symmetric, rarely at equal distances from it. Measuring each
// side against its own distance keeps the centre exactly at 0.5, and BOOST
// saturates to the true 0/1 ends a bit before the physical edge, so
// imprecise dragging still reaches them.
const BODY_SOUL_AXIS_BOOST = 1.15;

/** Sample the illustration's alpha channel once, so the joystick's travel area
 * matches its silhouette instead of a rough circle. */
export function loadIlluMask(onLoad: (mask: IlluMask) => void): void {
  const img = new window.Image();
  img.src = ILLU_SRC;
  img.onload = () => {
    const canvas = document.createElement("canvas");
    canvas.width = img.naturalWidth;
    canvas.height = img.naturalHeight;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(img, 0, 0);
    onLoad({ data: ctx.getImageData(0, 0, canvas.width, canvas.height).data, width: canvas.width, height: canvas.height });
  };
}

function isOpaqueAt(mask: IlluMask | null, u: number, v: number): boolean {
  if (u < 0 || u > 1 || v < 0 || v > 1) return false;
  if (!mask) return Math.hypot(u - 0.5, v - 0.5) <= 0.5; // a circle until the mask loads
  const x = Math.min(mask.width - 1, Math.max(0, Math.floor(u * mask.width)));
  const y = Math.min(mask.height - 1, Math.max(0, Math.floor(v * mask.height)));
  return mask.data[(y * mask.width + x) * 4 + 3] > ALPHA_THRESHOLD;
}

/** A candidate offset clamped to the furthest opaque point along the ray from
 * the centre - the artwork is star-shaped (a straight line from its centre to
 * any opaque point stays inside the silhouette), true for the sun illustration. */
export function clampToIllu(mask: IlluMask | null, dx: number, dy: number, box: IlluBox): Point {
  if (dx === 0 && dy === 0) return { x: 0, y: 0 };
  const toUv = (t: number) => ({ u: 0.5 + (dx * t) / box.boxWidth, v: 0.5 + (dy * t) / box.boxHeight });
  const full = toUv(1);
  if (isOpaqueAt(mask, full.u, full.v)) return { x: dx, y: dy };
  let lo = 0;
  let hi = 1;
  for (let i = 0; i < 16; i++) {
    const mid = (lo + hi) / 2;
    const { u, v } = toUv(mid);
    if (isOpaqueAt(mask, u, v)) lo = mid;
    else hi = mid;
  }
  return { x: dx * lo, y: dy * lo };
}

// The lower-right ⟷ upper-left diagonal controls the age: the lower-right end
// is youngest (23, fullest life energy), the upper-left end oldest (58).
// Endpoints are the shape's own boundary along that diagonal; the shape being
// star-convex, every point between them stays inside it.
function ageDiagonal(mask: IlluMask | null, box: IlluBox): { upperLeft: Point; lowerRight: Point } {
  return {
    upperLeft: clampToIllu(mask, -box.boxWidth, -box.boxHeight, box),
    lowerRight: clampToIllu(mask, box.boxWidth, box.boxHeight, box),
  };
}

// How far along the axis from `start` to `end` the point's projection falls:
// 0 at `start`, 1 at `end`, clamped. Movement across the axis doesn't count.
function projectOntoAxis(point: Point, start: Point, end: Point): number {
  const ab = { x: end.x - start.x, y: end.y - start.y };
  const ap = { x: point.x - start.x, y: point.y - start.y };
  const abLenSq = ab.x * ab.x + ab.y * ab.y;
  return abLenSq === 0 ? 0 : Math.max(0, Math.min(1, (ap.x * ab.x + ap.y * ab.y) / abLenSq));
}

/** Where the joystick rests at an age: on the age diagonal (t=0 oldest, t=1 youngest). */
export function offsetForAge(mask: IlluMask | null, box: IlluBox, ageMonths: number): Point {
  const { upperLeft, lowerRight } = ageDiagonal(mask, box);
  const t = (LIFE_ENERGY_MAX_AGE_MONTHS - ageMonths) / (LIFE_ENERGY_MAX_AGE_MONTHS - LIFE_ENERGY_MIN_AGE_MONTHS);
  return { x: upperLeft.x + t * (lowerRight.x - upperLeft.x), y: upperLeft.y + t * (lowerRight.y - upperLeft.y) };
}

function ageT(mask: IlluMask | null, box: IlluBox, offset: Point): number {
  const { upperLeft, lowerRight } = ageDiagonal(mask, box);
  return projectOntoAxis(offset, upperLeft, lowerRight);
}

/** The age (in human-equivalent months) the joystick's offset stands for. */
export function ageMonthsAt(mask: IlluMask | null, box: IlluBox, offset: Point): number {
  const t = ageT(mask, box, offset);
  return Math.round(LIFE_ENERGY_MAX_AGE_MONTHS - t * (LIFE_ENERGY_MAX_AGE_MONTHS - LIFE_ENERGY_MIN_AGE_MONTHS));
}

// The axis exactly perpendicular (in real pixel space) to the age diagonal sets
// the Body/Soul split: the "highest" end favours Body, the "most left" Soul.
// True perpendicularity keeps every point on the age diagonal at a neutral
// split: (boxHeight, -boxWidth) is (boxWidth, boxHeight) turned by 90°.
function bodySoulRatioT(mask: IlluMask | null, box: IlluBox, offset: Point): number {
  const highest = clampToIllu(mask, box.boxHeight, -box.boxWidth, box);
  const mostLeft = clampToIllu(mask, -box.boxHeight, box.boxWidth, box);
  const highestDist = Math.hypot(highest.x, highest.y);
  const mostLeftDist = Math.hypot(mostLeft.x, mostLeft.y);
  if (highestDist === 0 || mostLeftDist === 0) return 0.5;
  const signed = (offset.x * highest.x + offset.y * highest.y) / highestDist;
  if (signed >= 0) return 0.5 + 0.5 * Math.max(0, Math.min(1, (signed / highestDist) * BODY_SOUL_AXIS_BOOST));
  return 0.5 - 0.5 * Math.max(0, Math.min(1, (-signed / mostLeftDist) * BODY_SOUL_AXIS_BOOST));
}

// The shared total of Body + Soul along the age diagonal (t=0 oldest, t=1 youngest).
function bodySoulSumAt(t: number): number {
  const clamp = (n: number) => Math.max(BODY_SOUL_SUM_AT_YOUNGEST, Math.min(BODY_SOUL_SUM_PEAK, n));
  if (t <= BODY_SOUL_SUM_PEAK_AGE_T) {
    const local = t / BODY_SOUL_SUM_PEAK_AGE_T;
    return clamp(BODY_SOUL_SUM_AT_OLDEST + local * (BODY_SOUL_SUM_PEAK - BODY_SOUL_SUM_AT_OLDEST));
  }
  const local = (t - BODY_SOUL_SUM_PEAK_AGE_T) / (1 - BODY_SOUL_SUM_PEAK_AGE_T);
  return clamp(BODY_SOUL_SUM_PEAK + local * (BODY_SOUL_SUM_AT_YOUNGEST - BODY_SOUL_SUM_PEAK));
}

/** Body and Soul from two projections of the joystick's offset: the age
 * diagonal sets how much the two share (bodySoulSum), the perpendicular axis
 * how it is split. The raw split (4-100) always sums to 104, so it is scaled
 * to bodySoulSum keeping the ratio, and clamped to [4, 100] each. */
export function bodySoulAt(mask: IlluMask | null, box: IlluBox, offset: Point): typeof DEFAULT_BODY_SOUL {
  const bodySoulSum = bodySoulSumAt(ageT(mask, box, offset));
  const ratioT = bodySoulRatioT(mask, box, offset);
  const bodyRaw = BODY_SOUL_RATIO_MIN + ratioT * (BODY_SOUL_RATIO_MAX - BODY_SOUL_RATIO_MIN);
  const soulRaw = BODY_SOUL_RATIO_MAX - ratioT * (BODY_SOUL_RATIO_MAX - BODY_SOUL_RATIO_MIN);
  const rawSum = bodyRaw + soulRaw;
  const clamp = (n: number) => Math.max(BODY_SOUL_RATIO_MIN, Math.min(BODY_SOUL_RATIO_MAX, Math.round(n)));
  return {
    body: clamp((bodyRaw / rawSum) * bodySoulSum),
    soul: clamp((soulRaw / rawSum) * bodySoulSum),
    bodySoulSum: Math.round(bodySoulSum),
  };
}
