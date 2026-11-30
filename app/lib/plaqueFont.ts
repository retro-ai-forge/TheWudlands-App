import localFont from "next/font/local";

// The gate plaque's lettering (front page Enter button, header Connect):
// IM Fell English SC, the small-capitals cut of the large initials' font
// (app/lib/initialFont.ts), SIL Open Font License, the latin subset Google
// Fonts serves - self-hosted for the same reason.
const plaqueFontFace = localFont({
  src: "../fonts/IMFellEnglishSC-Regular.woff2",
  weight: "400",
  style: "normal",
  display: "swap",
  variable: "--font-plaque",
});

/** Sets --font-plaque on the element; its CSS uses
 *  font-family: var(--font-plaque), "IM Fell English", Georgia, serif. */
export const plaqueFont = plaqueFontFace.variable;
