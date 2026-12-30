import type { SlotCharacterSummary } from "../types";

// The ten empty places drawn in public/images/character/soul-lines.svg: top and
// left are each circle's centre in percent of the picture, numbered top to
// bottom, a left/right pair in reading order. Each is named after the great
// rune at home there (`runes` in backend/data/skill-checks.json, compared by
// tests/test_skill_checks.py, which also checks the circles).
export const CHAKRA_SLOTS: { number: number; label: string; top: number; left: number }[] = [
  { number: 1, label: "Mind", top: 10.3, left: 49.8 },
  { number: 2, label: "Senses", top: 22.4, left: 21.7 },
  { number: 3, label: "Spirit", top: 22.4, left: 77.4 },
  { number: 4, label: "Voice", top: 35.4, left: 49.7 },
  { number: 5, label: "Heart", top: 47.9, left: 16.9 },
  { number: 6, label: "Life", top: 47.9, left: 82.4 },
  { number: 7, label: "Force", top: 55.2, left: 49.7 },
  { number: 8, label: "Motion", top: 72.8, left: 26 },
  { number: 9, label: "Craft", top: 72.9, left: 73.1 },
  { number: 10, label: "Shadow", top: 88.6, left: 49.7 },
];

// A slot is active once the character's total soul attributes (will +
// insight + lore + presence), divided by 10 and rounded down, reaches its
// number - e.g. 55 -> floor(5.5) = 5, so slots 1-5 are active; 100 -> all
// ten; 11 -> only slot 1.
export function activeChakraCount(attr: SlotCharacterSummary["attr"]): number {
  return Math.floor((attr.will + attr.insi + attr.lore + attr.pres) / 10);
}
