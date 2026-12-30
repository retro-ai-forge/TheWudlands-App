import type { SlotCharacterSummary } from "../types";
import type { LINE_BOXES } from "./soul/lineBoxes.generated";

// The ten places of the soul: top and left are the centre of each ring in
// public/images/character/soul/web.webp, in percent of the picture, numbered
// top to bottom, a left/right pair in reading order. Each is named after the
// great rune at home there (`runes` in backend/data/skill-checks.json).
// tests/test_skill_checks.py compares the names, the rings and the lines below
// with that list and with scripts/draw_soul_lines.py, which draws them.
export const CHAKRA_SLOTS: { number: number; label: string; top: number; left: number }[] = [
  { number: 1, label: "Mind", top: 10.3, left: 49.8 },
  { number: 2, label: "Senses", top: 22.4, left: 21.7 },
  { number: 3, label: "Voice", top: 22.4, left: 77.4 },
  { number: 4, label: "Heart", top: 35.4, left: 49.7 },
  { number: 5, label: "Force", top: 47.9, left: 16.9 },
  { number: 6, label: "Spirit", top: 47.9, left: 82.4 },
  { number: 7, label: "Life", top: 55.2, left: 49.7 },
  { number: 8, label: "Motion", top: 72.8, left: 26 },
  { number: 9, label: "Craft", top: 72.9, left: 73.1 },
  { number: 10, label: "Shadow", top: 88.6, left: 49.7 },
];

type LineName = keyof typeof LINE_BOXES;

// The lines from one place straight to another.
export const SOUL_LINES: { name: LineName; joins: [number, number] }[] = [
  { name: "places_2_4", joins: [2, 4] },
  { name: "places_3_4", joins: [3, 4] },
  { name: "places_4_7", joins: [4, 7] },
  { name: "places_5_7", joins: [5, 7] },
  { name: "places_6_7", joins: [6, 7] },
  { name: "places_5_7_beside", joins: [5, 7] },
  { name: "places_6_7_beside", joins: [6, 7] },
];

// The two crossroads: each place's own line runs to the small circle where
// they meet, so any two of the places are joined through it. `top` is the
// circle's centre; both sit in the middle of the page.
export const SOUL_CROSSROADS: { name: LineName; top: number; lines: { name: LineName; place: number }[] }[] = [
  {
    name: "upper",
    top: 22.44,
    lines: [
      { name: "place_1", place: 1 },
      { name: "place_2", place: 2 },
      { name: "place_3", place: 3 },
      { name: "place_4", place: 4 },
    ],
  },
  {
    name: "lower",
    top: 72.81,
    lines: [
      { name: "place_7", place: 7 },
      { name: "place_8", place: 8 },
      { name: "place_9", place: 9 },
      { name: "place_10", place: 10 },
    ],
  },
];

/** The lines and crossroads awake while these places hold a rune: those with one at both ends. */
export function awakeLines(filled: Set<number>): Set<LineName> {
  const awake = new Set<LineName>();
  for (const { name, joins } of SOUL_LINES) {
    if (joins.every((place) => filled.has(place))) awake.add(name);
  }
  for (const { name, lines } of SOUL_CROSSROADS) {
    const reached = lines.filter((line) => filled.has(line.place));
    if (reached.length < 2) continue;
    awake.add(name);
    reached.forEach((line) => awake.add(line.name));
  }
  return awake;
}

/** The hero's whole Soul, wounds not counted. */
export function soulPoints(attr: SlotCharacterSummary["attr"]): number {
  return attr.will + attr.insi + attr.lore + attr.pres;
}

/** Soul points for each rune a hero can hold (backend/runes.py, SOUL_PER_RUNE). */
export const SOUL_PER_RUNE = 10;
