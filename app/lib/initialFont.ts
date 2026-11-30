import localFont from "next/font/local";
import styles from "@/app/styles/initial.module.css";

// The font of the large first letters: IM Fell English (a 17th-century book
// type), SIL Open Font License, the latin subset Google Fonts serves -
// self-hosted like the
// creation wizard's script (see scriptFont.ts for why not Google Fonts at
// build time).
const initialFont = localFont({
  src: "../fonts/IMFellEnglish-Regular.woff2",
  weight: "400",
  style: "normal",
  display: "swap",
  variable: "--font-initial",
});

/** Only the font, without the large letter: sets --font-initial on the element. */
export const bookFont = initialFont.variable;

/** Classes for an opening paragraph whose first letter becomes a large
 *  book initial: <p className={`${styles.body} ${initialParagraph}`}>.
 *  Done with ::first-letter, so the word stays whole for screen readers. */
export const initialParagraph = `${styles.initial} ${initialFont.variable}`;
