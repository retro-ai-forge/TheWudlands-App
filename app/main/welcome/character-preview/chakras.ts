import type { SlotCharacterSummary } from "../types";

// The 10 dark squares baked into chakra-page-active.jpg (600x900) - found
// by pixel-analyzing the image for near-black square regions, each
// ~75x75px, i.e. ~12.5% of the image's own width (and, since the image is
// a fixed 2:3 ratio, the same 12.5% works as a percent of the frame's
// width too, scaling in lockstep with the image at any render size).
// top/left are each square's measured center; numbered top to bottom per
// row (row of 1 in the center counts as one number, a left/right pair
// counts as two, in reading order). Each is named after the great rune at home
// there (`runes` in backend/data/skill-checks.json, compared by
// tests/test_skill_checks.py); the picture has the names painted in.
export const CHAKRA_SLOTS: { number: number; label: string; top: number; left: number }[] = [
  { number: 1, label: "Mind", top: 10.2, left: 49.7 },
  { number: 2, label: "Senses", top: 22.4, left: 21.8 },
  { number: 3, label: "Spirit", top: 22.4, left: 77.4 },
  { number: 4, label: "Voice", top: 35.4, left: 49.6 },
  { number: 5, label: "Heart", top: 47.8, left: 16.8 },
  { number: 6, label: "Life", top: 47.8, left: 82.4 },
  { number: 7, label: "Force", top: 55.1, left: 49.6 },
  { number: 8, label: "Motion", top: 72.9, left: 25.9 },
  { number: 9, label: "Craft", top: 72.9, left: 73.0 },
  { number: 10, label: "Shadow", top: 88.6, left: 49.6 },
];

// A slot is active once the character's total soul attributes (will +
// insight + lore + presence), divided by 10 and rounded down, reaches its
// number - e.g. 55 -> floor(5.5) = 5, so slots 1-5 are active; 100 -> all
// ten; 11 -> only slot 1.
export function activeChakraCount(attr: SlotCharacterSummary["attr"]): number {
  return Math.floor((attr.will + attr.insi + attr.lore + attr.pres) / 10);
}
