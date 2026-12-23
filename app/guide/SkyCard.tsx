"use client";

import { useEffect, useRef, useState } from "react";
import { REGIONS } from "@/app/lib/sky";
import { scriptFont } from "@/app/lib/scriptFont";
import { watchSeen } from "@/app/main/picture/seen";
import { R } from "@/app/main/welcome/MilkyWayDrawing";
import { Field, Ground, Star, START, type Look } from "@/app/main/welcome/SkyMap";
import sky from "@/app/main/welcome/SkyMap.module.css";
import styles from "./SkyCard.module.css";

// The picture of the Guide's sky card (decided 2026-12-23, the card was "Legend follows
// you" before): the sky of souls' first disc as every player starts with it, its ground,
// Milky Way and small stars turning slowly as on the big map (only while seen, never with
// reduced motion). On one figure three stories have lit their stars - gold, silver, red -
// the colours the card's words explain. Nothing to tap.

const DISC = 0;

// The first large figure of Roads & Ruins with five stars or more: its first, third and
// fifth star lit.
const FIGURE = START.find((f) => f.disc === DISC && f.size === 0 && REGIONS[f.region].group === "Roads & Ruins" && f.stars.length >= 5);
const LIT: [Look, number][] = [["gold", 0], ["silver", 2], ["dead", 4]];

export default function SkyCard() {
  const box = useRef<HTMLDivElement>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => (box.current ? watchSeen(box.current, setSeen) : undefined), []);
  return (
    <div
      ref={box}
      className={`${sky.sky} ${styles.card} ${seen ? "" : styles.still} ${scriptFont.variable}`}
      role="img"
      aria-label="The sky of souls: a round star map with its constellations, one of them with a gold, a silver and a red star."
    >
      <div className={styles.disc}>
        <svg viewBox={`0 0 ${2 * R} ${2 * R}`} className={styles.turning} aria-hidden="true">
          <defs>
            <radialGradient id={`sky-ground-${DISC}`}>
              <stop offset="0" stopColor="var(--c-noble)" />
              <stop offset="1" stopColor="var(--c-noble-lo)" />
            </radialGradient>
          </defs>
          <Field disc={DISC} />
        </svg>
        <svg viewBox={`0 0 ${2 * R} ${2 * R}`} className={styles.base} aria-hidden="true">
          <defs>
            {(["silver", "gold", "dead"] as const).map((state) => (
              <radialGradient key={state} id={`sky-${state}`} className={sky[state]}>
                <stop offset="0" stopColor="currentColor" stopOpacity="0.75" />
                <stop offset="1" stopColor="currentColor" stopOpacity="0" />
              </radialGradient>
            ))}
          </defs>
          <Ground disc={DISC} figures={START} turning />
          {FIGURE && LIT.map(([kind, i]) => FIGURE.stars[i] && (
            <Star key={kind} kind={kind} at={FIGURE.stars[i]} faint={false} awake />
          ))}
        </svg>
      </div>
    </div>
  );
}
