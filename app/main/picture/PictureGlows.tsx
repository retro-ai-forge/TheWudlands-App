"use client";

import { Fragment, useEffect, useRef } from "react";
import type { CSSProperties } from "react";
import styles from "./PictureGlows.module.css";
import { watchSeen } from "./seen";

// Now and then a place on a picture lights up from within - a door, a gate,
// a cave mouth (colour-dodge in its own colour, so its painted details glow
// instead of fogging over) - one at a time; and more rarely its flares flicker
// together, every flicker a new one: a fire, or a wizard's purple hands.
// Nothing while the picture is out of sight or the tab hidden, nothing at all
// for reduced motion. Only opacity and transform change (Web Animations), so
// nothing re-renders.

/** A place on a picture, in the picture's pixels: centre and radii of an
 *  ellipse. A door's rgb is the colour of its own light (r, g, b, toned down
 *  for colour-dodge); a flare's tone says what burns there. */
export type Glow = {
  name: string;
  x: number;
  y: number;
  rx: number;
  ry: number;
  rgb?: string;
  tone?: "fire" | "arcane";
};

const DOOR_EVERY: [number, number] = [4500, 8500]; // the dark between two doors
const DOOR_MS = 3400;
const DOOR_PEAK = 0.85;
const FIRE_EVERY: [number, number] = [10000, 17000];
const FIRE_MS = 3800;
const AVOID_RECENT = 4; // not one of the last few doors again
const REACH = 1.3; // the light reaches a little past the opening

const later = ([lo, hi]: [number, number]) => lo + Math.random() * (hi - lo);

/** Where a glow lies, in percent of the picture, so it scales with it. */
function place(g: Glow, width: number, height: number, reach: number): CSSProperties {
  const rx = g.rx * reach;
  const ry = g.ry * reach;
  return {
    left: `${((g.x - rx) / width) * 100}%`,
    top: `${((g.y - ry) / height) * 100}%`,
    width: `${((2 * rx) / width) * 100}%`,
    height: `${((2 * ry) / height) * 100}%`,
  };
}

/** One flicker: a swell and a fall, with uneven steps in between. */
function flicker(strength: number): Keyframe[] {
  const steps = 13;
  const frames: Keyframe[] = [];
  for (let i = 0; i <= steps; i++) {
    const t = i / steps;
    const swell = Math.sin(Math.PI * t) ** 0.6;
    const edge = i === 0 || i === steps;
    frames.push({
      offset: t,
      opacity: edge ? 0 : swell * strength * (0.5 + 0.5 * Math.random()),
      transform: `scale(${0.94 + 0.08 * Math.random()}, ${0.9 + 0.22 * Math.random()})`,
    });
  }
  return frames;
}

export default function PictureGlows({
  doors,
  flares,
  width,
  height,
}: {
  doors: Glow[];
  flares: Glow[];
  width: number;
  height: number;
}) {
  const layer = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const box = layer.current;
    if (!box || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const doorLights = [...box.querySelectorAll<HTMLElement>("[data-door]")];
    const flames = [...box.querySelectorAll<HTMLElement>("[data-flame]")];
    const embers = [...box.querySelectorAll<HTMLElement>("[data-ember]")];

    let doorTimer = 0;
    let fireTimer = 0;
    const recent: number[] = [];

    const door = () => {
      const free = doorLights.map((_, i) => i).filter((i) => !recent.includes(i));
      const pick = free[Math.floor(Math.random() * free.length)] ?? 0;
      recent.push(pick);
      if (recent.length > Math.min(AVOID_RECENT, doorLights.length - 1)) recent.shift();
      doorLights[pick]?.animate(
        [{ opacity: 0 }, { opacity: DOOR_PEAK, offset: 0.4 }, { opacity: DOOR_PEAK, offset: 0.6 }, { opacity: 0 }],
        { duration: DOOR_MS, easing: "ease-in-out" },
      );
      doorTimer = window.setTimeout(door, DOOR_MS + later(DOOR_EVERY));
    };

    const burn = () => {
      flames.forEach((el) => el.animate(flicker(1), { duration: FIRE_MS }));
      embers.forEach((el) => el.animate(flicker(0.8), { duration: FIRE_MS }));
      fireTimer = window.setTimeout(burn, FIRE_MS + later(FIRE_EVERY));
    };

    const rest = () => {
      window.clearTimeout(doorTimer);
      window.clearTimeout(fireTimer);
      doorTimer = fireTimer = 0;
    };

    const stop = watchSeen(box, (seen) => {
      rest();
      if (!seen) return;
      if (doorLights.length) doorTimer = window.setTimeout(door, later([1500, 3500]));
      if (flames.length) fireTimer = window.setTimeout(burn, later([4000, 7000]));
    });

    return () => {
      stop();
      rest();
      box.getAnimations({ subtree: true }).forEach((a) => a.cancel());
    };
  }, [doors, flares]);

  return (
    <div ref={layer} className={styles.glows} aria-hidden="true">
      {doors.map((d) => (
        <i
          key={d.name}
          data-door=""
          className={styles.door}
          style={{ ...place(d, width, height, REACH), "--glow": d.rgb } as CSSProperties}
        />
      ))}
      {flares.map((f) => {
        const tone = f.tone === "arcane" ? styles.arcane : "";
        return (
          <Fragment key={f.name}>
            <i data-flame="" className={`${styles.flame} ${tone}`} style={place(f, width, height, 1.25)} />
            <i data-ember="" className={`${styles.ember} ${tone}`} style={place(f, width, height, 0.75)} />
          </Fragment>
        );
      })}
    </div>
  );
}
