import localFont from "next/font/local";

// A copperplate script, Pinyon Script (SIL Open Font License): the creation
// wizard's large numbers, and the numbers and letters round the star map.
//
// Self-hosted rather than pulled from Google Fonts at build time: next/font/google
// downloads the file during `next build`, so a momentary network blip failed the
// whole Docker image build ("Failed to fetch `Pinyon Script`", ETIMEDOUT after
// three quick retries). This is the same latin-subset woff2 Google serves, just
// committed - see app/fonts/PinyonScript-Regular.woff2.
export const scriptFont = localFont({
  src: "../fonts/PinyonScript-Regular.woff2",
  weight: "400",
  style: "normal",
  display: "swap",
  variable: "--font-script",
});
