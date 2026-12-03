import { useId, useState, type ReactNode } from "react";
import type { SlotCharacterSummary } from "../types";
import styles from "./VitalBars.module.css";

// Body and Soul on a hero's stats page. Folded - always, when the page opens - two bars
// without numbers, each beside its name; 100% of a bar is the group's maximum. From the
// left: green what is left, then what is lost - red injury, and later dark yellow poison
// (only the Body can be poisoned) or light violet magic damage (only the Soul). Opened,
// every attribute has its own bar and its numbers.
// Today every loss is an injury: backend/condition.py keeps no cause yet. Once it does,
// a poison or magic part goes into `parts` after the injury, with its class below.

type Attrs = SlotCharacterSummary["attr"];
type Part = [className: string, points: number];

const GROUPS: { name: string; attrs: [keyof Attrs, string][] }[] = [
  { name: "Body", attrs: [["migh", "Might"], ["agil", "Agility"], ["endu", "Endurance"], ["prec", "Precision"]] },
  { name: "Soul", attrs: [["will", "Will"], ["insi", "Insight"], ["lore", "Lore"], ["pres", "Presence"]] },
];

function Bar({ parts, max, thin }: { parts: Part[]; max: number; thin?: boolean }) {
  return (
    <span className={thin ? `${styles.bar} ${styles.thin}` : styles.bar} aria-hidden="true">
      {max > 0 && parts.map(([className, points]) =>
        points > 0 ? <i key={className} className={className} style={{ width: `${(points / max) * 100}%` }} /> : null,
      )}
    </span>
  );
}

function parts(now: number, max: number): Part[] {
  return [[styles.healthy, now], [styles.injury, max - now]];
}

/** Green at its maximum, red while reduced. */
function tone(now: number, max: number) {
  return now < max ? styles.low : styles.full;
}

export function VitalBars({ max, now, children }: {
  /** The maxima (`character.attr`). */
  max: Attrs;
  /** What is left (`character.attrNow`). */
  now: Attrs;
  /** Shown at the bottom when open: the healing note. */
  children?: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const bodyId = useId();
  const groups = GROUPS.map((g) => ({
    ...g,
    now: g.attrs.reduce((sum, [key]) => sum + now[key], 0),
    max: g.attrs.reduce((sum, [key]) => sum + max[key], 0),
  }));

  return (
    <div className={styles.vitals}>
      <button
        type="button"
        className={styles.head}
        aria-expanded={open}
        aria-controls={bodyId}
        onClick={() => setOpen((o) => !o)}
      >
        {groups.map((g) => (
          <span className={styles.group} key={g.name}>
            <span className={styles.name}>{g.name}</span>
            <Bar parts={parts(g.now, g.max)} max={g.max} />
            <span className={styles.srOnly}>{g.now} of {g.max}</span>
          </span>
        ))}
        <span className={styles.chevron} aria-hidden="true">{open ? "▴" : "▾"}</span>
      </button>
      {open && (
        <div id={bodyId} className={styles.body}>
          {groups.map((g) => (
            <div className={styles.column} key={g.name}>
              <div className={styles.total}>
                <span>{g.name}</span>
                <span className={tone(g.now, g.max)}>{g.now}/{g.max}</span>
              </div>
              {g.attrs.map(([key, label]) => (
                <div className={styles.row} key={key}>
                  <span className={now[key] <= 0 ? `${styles.label} ${styles.low}` : styles.label}>{label}</span>
                  <Bar parts={parts(now[key], max[key])} max={max[key]} thin />
                  <span className={`${styles.value} ${tone(now[key], max[key])}`}>{now[key]}/{max[key]}</span>
                </div>
              ))}
            </div>
          ))}
          {children && <div className={styles.note}>{children}</div>}
        </div>
      )}
    </div>
  );
}
