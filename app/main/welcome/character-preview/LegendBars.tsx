import { useId, useState } from "react";
import { LEGEND_PAIRS, legendLevel, legendSide, legendStanding } from "@/app/lib/legend";
import styles from "./LegendBars.module.css";

// Your Legend on the stats page (bars since 2026-12-09): one row per pair, the bright name
// (the pair's first) on the left, the dark one on the right, and between them a bar that
// fills from its middle line toward the side with points - the end of the bar is 100. Every
// pair is one scale (fame/infamy too, since 2026-12-09), so only one side ever has points;
// the bar and the name light in that side's colour - gold left, blood red right, as the folded
// scale (swapped 2026-12-09: bright left). Tapping a row shows its level (whispered 10, known
// 30, heralded 50, storied 70, legendary 90) above the fill and a line with its number and
// the next level - only then, so the list stays compact (2026-12-09). Two columns (the
// first five pairs left) where the column is wide enough, else one in pair order.
// Folded - always, when the page opens - only a scale from bright to dark with a word: all
// bright points (the first name of every pair) against all dark ones, Renown and Obscurity
// too, read as how the world sees the hero (legendStanding in app/lib/legend.ts: from
// Celestial through Grey to Abyssal, each word with the least points it takes).

const STEPS = [10, 30, 50, 70, 90];

type Side = "bright" | "dark";

interface Row {
  bright: string;
  dark: string;
  /** The side with points (bright while neither has any). */
  side: Side;
  name: string;
  value: number;
}

function rows(legend: Record<string, number> | undefined): Row[] {
  return LEGEND_PAIRS.map((pair) => {
    // One scale: only one side has points; should a record hold both, the larger shows.
    const { name, value } = legendSide(legend, pair);
    return { bright: pair[0], dark: pair[1], side: name === pair[0] ? "bright" : "dark", name, value };
  });
}

const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** startOpen: the bars show from the start (the Guide's two heroes); the stats page
 *  leaves it out, so the box opens folded there. */
export function LegendBars({ legend, startOpen = false }: { legend: Record<string, number> | undefined; startOpen?: boolean }) {
  const [open, setOpen] = useState(startOpen);
  const [told, setTold] = useState<string | null>(null);
  const bodyId = useId();
  const { place, total, word, side } = legendStanding(legend);

  return (
    <div className={styles.legend}>
      <h3 className={styles.title}>
        <button type="button" className={styles.head} aria-expanded={open} aria-controls={bodyId} onClick={() => setOpen((o) => !o)}>
          <span className={styles.titleText}>Legend</span>
          <span className={styles.scale} aria-hidden="true">
            {/* Bright (place 1) on the left, dark (-1) on the right; at the ends still whole on
                the scale (half the marker is 0.35rem; 0.45rem leaves a little room). */}
            <i className={styles.marker} style={{ left: `calc(0.45rem + ${(1 - place) / 2} * (100% - 0.9rem))`, opacity: total < 1 ? 0.35 : Math.min(1, 0.55 + total / 120) }} />
          </span>
          <span className={styles.end}>
            <span className={`${styles.word} ${word === "Unknown" ? styles.none : side ? styles[`${side}Name`] : ""}`}>
              {word}
            </span>
            <span className={styles.chevron} aria-hidden="true">{open ? "▴" : "▾"}</span>
          </span>
        </button>
      </h3>
      {open && (
      <ul id={bodyId} className={styles.rows}>
        {rows(legend).map((row) => {
          const whole = Math.floor(row.value);
          const level = legendLevel(row.value);
          const next = STEPS.findIndex((step) => whole < step);
          const isTold = told === row.bright;
          // Half the bar is 100 points; the level word stands over the middle of the fill.
          const half = (Math.min(row.value, 100) / 100) * 50;
          const fillStyle = row.side === "bright" ? { right: "50%", width: `${half}%` } : { left: "50%", width: `${half}%` };
          const labelAt = row.side === "bright" ? 50 - half / 2 : 50 + half / 2;
          const lit = (side: Side) => (row.value > 0 && row.side === side ? styles[`${side}Name`] : "");
          return (
            <li key={row.bright}>
              <button
                type="button"
                className={`${styles.row} ${isTold ? styles.rowTold : ""}`}
                aria-expanded={isTold}
                onClick={() => setTold(isTold ? null : row.bright)}
              >
                <span className={`${styles.name} ${lit("bright")}`}>{row.bright}</span>
                <span className={styles.bar} aria-hidden="true">
                  {row.value > 0 && <i className={`${styles.fill} ${row.side === "bright" ? styles.fillBright : styles.fillDark}`} style={fillStyle} />}
                  {isTold && level !== "none" && <span className={styles.level} style={{ left: `${labelAt}%` }}>{level}</span>}
                </span>
                <span className={`${styles.name} ${styles.darkSide} ${lit("dark")}`}>{row.dark}</span>
                <span className={styles.srOnly}>
                  {row.value > 0 ? `: ${row.name} ${level === "none" ? "below whispered" : level}` : ": nothing yet"}
                </span>
              </button>
              {isTold && (
                <p className={styles.told}>
                  {/* Short, one line on a 340px phone ("Corruption 89 · legendary at 90"): the
                      level word stands above the bar meanwhile. */}
                  {row.value > 0 ? (
                    <>
                      {capital(row.name)} {whole}
                      {next >= 0 ? <> · {legendLevel(STEPS[next])} at {STEPS[next]}</> : " of 100"}
                    </>
                  ) : (
                    "Nothing yet - stories will tell."
                  )}
                </p>
              )}
            </li>
          );
        })}
      </ul>
      )}
    </div>
  );
}
