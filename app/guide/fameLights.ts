import type { Glow } from "@/app/main/picture/PictureGlows";

// The places on the Guide's map of names (public/images/guide/fame.jpg) that
// light up now and then (app/main/picture/PictureGlows.tsx), in the picture's
// pixels: centre and radii of an ellipse over the opening. rgb is the colour of
// each place's own light, sampled from the picture (the brightest sixth of its
// pixels, at full strength, toned down to 55% for colour-dodge) - a colour with
// a meaning, so written in here. Move them if the picture changes.
export const FAME_DOORS: Glow[] = [
  { name: "Tempest Gate", x: 245, y: 168, rx: 22, ry: 34, rgb: "89, 112, 140" },
  { name: "The Forgotten Root", x: 493, y: 160, rx: 24, ry: 38, rgb: "126, 140, 114" },
  { name: "Torch-Lit Cave", x: 790, y: 118, rx: 70, ry: 55, rgb: "140, 92, 48" },
  { name: "The Fallen Tower", x: 1085, y: 165, rx: 28, ry: 38, rgb: "140, 124, 110" },
  { name: "Echoing Door", x: 1303, y: 180, rx: 35, ry: 52, rgb: "110, 96, 140" },
  { name: "Wanderer's Camp", x: 235, y: 395, rx: 60, ry: 40, rgb: "140, 103, 57" },
  { name: "Judgment Door", x: 1203, y: 350, rx: 38, ry: 52, rgb: "140, 110, 70" },
  { name: "The Hungering Door", x: 148, y: 498, rx: 28, ry: 45, rgb: "135, 136, 140" },
  { name: "The Last Inn", x: 1385, y: 492, rx: 105, ry: 52, rgb: "140, 102, 67" },
  { name: "The Etheric Lock", x: 332, y: 672, rx: 30, ry: 50, rgb: "139, 114, 140" },
  { name: "The Runed Seal", x: 1212, y: 650, rx: 30, ry: 50, rgb: "90, 121, 140" },
  { name: "The Overgrown Path", x: 492, y: 825, rx: 35, ry: 60, rgb: "140, 137, 102" },
  { name: "Blood-tied Door", x: 765, y: 785, rx: 42, ry: 58, rgb: "140, 89, 71" },
  { name: "Mistwalker's Door", x: 1098, y: 850, rx: 32, ry: 55, rgb: "99, 123, 140" },
];

/** Vorlis the Whispered's hands: the orb in his left and the staff hand flare
 *  purple together now and then. */
export const FAME_FLARES: Glow[] = [
  { name: "Vorlis's left hand", x: 807, y: 520, rx: 26, ry: 28, tone: "arcane" },
  { name: "Vorlis's staff hand", x: 985, y: 428, rx: 30, ry: 40, tone: "arcane" },
];
