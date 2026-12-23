import type { Glow } from "@/app/main/picture/PictureGlows";

// The places on the Minne picture (public/images/create/affection.jpg) that
// light up now and then (app/main/picture/PictureGlows.tsx), in the picture's
// pixels: centre and radii of an ellipse over the opening. rgb is the colour of
// each place's own light, sampled from the picture (the brightest sixth of its
// pixels, at full strength, toned down to 55% for colour-dodge) - a colour with
// a meaning, so written in here. Move them if the picture changes.

export const AFFECTION_DOORS: Glow[] = [
  { name: "The Forgotten Tower", x: 233, y: 120, rx: 18, ry: 30, rgb: "92, 140, 135" },
  { name: "The Etheric Gate", x: 512, y: 105, rx: 45, ry: 80, rgb: "73, 107, 140" },
  { name: "The Stormward Path", x: 858, y: 78, rx: 22, ry: 30, rgb: "140, 105, 139" },
  { name: "The Veiled Path", x: 202, y: 348, rx: 30, ry: 48, rgb: "140, 115, 80" },
  { name: "The Barricaded Inn", x: 775, y: 282, rx: 60, ry: 28, rgb: "140, 102, 61" },
  { name: "The Trial", x: 985, y: 415, rx: 25, ry: 50, rgb: "123, 137, 140" },
  { name: "The Temporary Camp", x: 178, y: 500, rx: 45, ry: 40, rgb: "140, 101, 69" },
  { name: "The Door of Regret", x: 133, y: 745, rx: 32, ry: 60, rgb: "93, 118, 140" },
  { name: "The Hungering Cave", x: 355, y: 750, rx: 55, ry: 55, rgb: "140, 103, 71" },
  { name: "The Path of Blood", x: 713, y: 668, rx: 33, ry: 55, rgb: "140, 83, 65" },
  { name: "The Door of Dreams", x: 908, y: 795, rx: 32, ry: 55, rgb: "140, 108, 137" },
];

/** The magic in the girl's hand: it flickers like a flame now and then. */
export const AFFECTION_FLARES: Glow[] = [
  { name: "The magic in her hand", x: 641, y: 445, rx: 26, ry: 40, tone: "fire" },
];
