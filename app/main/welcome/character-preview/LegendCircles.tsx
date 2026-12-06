import { useId, useState } from "react";
import { LEGEND_PAIRS, legendLevel, legendSide } from "@/app/lib/legend";
import styles from "./LegendCircles.module.css";

// Your Legend on the stats page: per side five circles, one per level (whispered 10,
// known 30, renowned 50, storied 70, legendary 90). The bright side of a pair (the first
// name) lights as small gold suns, the dark side as eclipses - a black disc with a glowing
// ring - so that both look like power, never like damage. All the same size; higher levels
// glow more; legendary has rays and a slow shine. The next circle fills as a thin ring
// toward its level. Tapping a row tells its level and number. Except for fame/infamy a
// pair is one scale, so it shows one side; fame and infamy have a row each.
// Folded - always, when the page opens - only a scale from dark to bright with a word: all
// bright points (the first name of every pair) against all dark ones, Renown and Obscurity
// left out (decided 2026-12-06: how far a name carries, fed by Fame and Infamy alike), read as
// how the world sees the hero (Unknown, Honored, Trusted, Grey, Shadowed, Feared; leanWord).

const STEPS = [10, 30, 50, 70, 90];
const RADIUS = 4.4;
const GAP = 15;
const WIDTH = GAP * STEPS.length;

type Side = "bright" | "dark";

interface Row {
  key: string;
  /** The side with points, or both names while neither has any. */
  label: string;
  side: Side;
  value: number;
}

function rows(legend: Record<string, number> | undefined): Row[] {
  const [fame, infamy] = LEGEND_PAIRS[0];
  return [
    { key: fame, label: fame, side: "bright", value: legend?.[fame] ?? 0 },
    { key: infamy, label: infamy, side: "dark", value: legend?.[infamy] ?? 0 },
    ...LEGEND_PAIRS.slice(1).map((pair) => {
      const { name, value } = legendSide(legend, pair);
      return {
        key: pair[0],
        label: value > 0 ? name : `${pair[0]} · ${pair[1]}`,
        side: (name === pair[0] ? "bright" : "dark") as Side,
        value,
      };
    }),
  ];
}

/** A level's circle: hollow, lit, or filling as a ring toward it (share 0-1). */
function Circle({ i, side, lit, share }: { i: number; side: Side; lit: boolean; share: number }) {
  const x = GAP * i + GAP / 2;
  const r = RADIUS;
  const legendary = i === STEPS.length - 1;
  if (!lit) {
    return (
      <g>
        <circle cx={x} cy={8} r={r} className={styles.hollow} />
        {share > 0 && (
          <circle
            cx={x}
            cy={8}
            r={r}
            pathLength={100}
            strokeDasharray={`${(share * 100).toFixed(1)} 100`}
            transform={`rotate(-90 ${x} 8)`}
            className={`${styles.ring} ${styles[side]}`}
          />
        )}
      </g>
    );
  }
  return (
    <g className={`${styles[side]} ${styles[`level${i}`]} ${legendary ? styles.legendary : ""}`}>
      <circle cx={x} cy={8} r={r * 2.1} fill={`url(#legend-halo-${side})`} className={styles.halo} />
      {legendary && <path d={rays(x, 8, r * 1.75, r * 1.12)} className={styles.rays} />}
      {side === "bright" ? (
        <circle cx={x} cy={8} r={r} fill="url(#legend-sun)" />
      ) : (
        <>
          <circle cx={x} cy={8} r={r} className={styles.eclipseRim} />
          <circle cx={x} cy={8} r={r * 0.7} className={styles.eclipseCore} />
        </>
      )}
    </g>
  );
}

/** Eight short rays round a legendary circle. */
function rays(x: number, y: number, outer: number, inner: number) {
  return Array.from({ length: 8 }, (_, k) => {
    const a = (k * Math.PI) / 4;
    const p = (r: number) => `${(x + Math.sin(a) * r).toFixed(2)} ${(y - Math.cos(a) * r).toFixed(2)}`;
    return `M${p(inner)}L${p(outer)}`;
  }).join("");
}

/** Renown and Obscurity are reach, not a side: Infamy echoes into Renown as much as Fame
 *  does, so counting it as bright pulled the infamous toward Grey. */
const REACH = "renown";

/** Where the hero leans, -1 dark to 1 bright, how much there is to lean with, and the
 *  lead of the stronger side in points. */
function leaning(legend: Record<string, number> | undefined) {
  let bright = 0;
  let dark = 0;
  for (const [a, b] of LEGEND_PAIRS) {
    if (a === REACH) continue;
    bright += legend?.[a] ?? 0;
    dark += legend?.[b] ?? 0;
  }
  const total = bright + dark;
  return { lean: total ? (bright - dark) / total : 0, total, lead: Math.abs(bright - dark) };
}

/** The end words need a clear lead: a whispered level's worth (decided 2026-12-04). */
const CLEAR_LEAD = 10;

/** How the world sees the hero, in the words of the Create page's "Honored or feared"
 *  (decided 2026-12-04): Honored, Trusted, Grey, Shadowed, Feared - one kind deed makes a
 *  hero trusted, not yet honored. Shadowed (was Shunned, 2026-12-06): the dark side's
 *  first step, in the dark without being condemned for it. */
function leanWord(lean: number, total: number, lead: number) {
  if (total < 1) return "Unknown";
  if (lean >= 0.6) return lead >= CLEAR_LEAD ? "Honored" : "Trusted";
  if (lean >= 0.2) return "Trusted";
  if (lean > -0.2) return "Grey";
  if (lean > -0.6) return "Shadowed";
  return lead >= CLEAR_LEAD ? "Feared" : "Shadowed";
}

export function LegendCircles({ legend }: { legend: Record<string, number> | undefined }) {
  const [open, setOpen] = useState(false);
  const [told, setTold] = useState<string | null>(null);
  const bodyId = useId();
  const { lean, total, lead } = leaning(legend);
  const word = leanWord(lean, total, lead);

  return (
    <div className={styles.legend}>
      <h3 className={styles.title}>
        <button type="button" className={styles.head} aria-expanded={open} aria-controls={bodyId} onClick={() => setOpen((o) => !o)}>
          <span className={styles.titleText}>Legend</span>
          <span className={styles.scale} aria-hidden="true">
            <i className={styles.marker} style={{ left: `${50 + lean * 50}%`, opacity: total < 1 ? 0.35 : Math.min(1, 0.55 + total / 120) }} />
          </span>
          <span className={`${styles.word} ${total < 1 ? styles.none : lean >= 0.2 ? styles.brightName : lean <= -0.2 ? styles.darkName : ""}`}>
            {word}
          </span>
          <span className={styles.chevron} aria-hidden="true">{open ? "▴" : "▾"}</span>
        </button>
      </h3>
      <svg width="0" height="0" className={styles.defs} aria-hidden="true">
        <defs>
          <radialGradient id="legend-sun" cx="0.4" cy="0.38" r="0.7">
            <stop offset="0" stopColor="#fff6d2" />
            <stop offset="0.55" stopColor="#f2c25a" />
            <stop offset="1" stopColor="#b9772a" />
          </radialGradient>
          <radialGradient id="legend-halo-bright">
            <stop offset="0.35" stopColor="#ffc95a" stopOpacity="0.85" />
            <stop offset="1" stopColor="#ffc95a" stopOpacity="0" />
          </radialGradient>
          <radialGradient id="legend-halo-dark">
            <stop offset="0.35" stopColor="#e2479f" stopOpacity="0.85" />
            <stop offset="1" stopColor="#5a1040" stopOpacity="0" />
          </radialGradient>
        </defs>
      </svg>
      {open && (
      <ul id={bodyId} className={styles.rows}>
        {rows(legend).map((row) => {
          const whole = Math.floor(row.value);
          const level = legendLevel(row.value);
          const next = STEPS.findIndex((step) => whole < step);
          const open = told === row.key;
          return (
            <li key={row.key}>
              <button
                type="button"
                className={styles.row}
                aria-expanded={open}
                onClick={() => setTold(open ? null : row.key)}
              >
                <span className={`${styles.name} ${row.value > 0 ? styles[`${row.side}Name`] : styles.none}`}>
                  {row.label}
                </span>
                <svg viewBox={`0 0 ${WIDTH} 16`} className={styles.circles} aria-hidden="true">
                  {STEPS.map((step, i) => (
                    <Circle
                      key={step}
                      i={i}
                      side={row.side}
                      lit={whole >= step}
                      share={i === next && row.value > 0 ? (row.value - (STEPS[i - 1] ?? 0)) / (step - (STEPS[i - 1] ?? 0)) : 0}
                    />
                  ))}
                </svg>
                <span className={styles.srOnly}>{level === "none" ? "no level yet" : level}</span>
              </button>
              {open && (
                <p className={styles.told}>
                  {row.value > 0 ? (
                    <>
                      {level === "none" ? "Not yet whispered" : level} · {whole} of 100
                      {next >= 0 && <> · {legendLevel(STEPS[next])} at {STEPS[next]}</>}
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
