"use client";

// What a scene's <<loot>> gave (ARCHITECTURE.md "Loot"), over the scene and
// outside its sealed frame, like every part of the platform. A test run says
// for its tester where it lay and how many of the run's loot points are used;
// nothing of it reaches a real hero.

import Image from "next/image";
import { useEffect, useRef } from "react";
import { findPlace, type TaleFind, type TaleLootPoints, type TaleThing } from "./testRun";
import styles from "./tale.module.css";

/** Things found, each with its picture, amount and condition. */
export function ThingList({ things }: { things: TaleThing[] }) {
  return (
    <ul className={styles.things}>
      {things.map((thing) => (
        <li key={`${thing.id}:${thing.condition}`} className={styles.thing}>
          <Image src={thing.icon} alt="" width={40} height={40} className={styles.thingIcon} unoptimized />
          <span>
            {thing.amount > 1 && `${thing.amount} × `}
            {thing.name}
            <span className={styles.thingNote}>
              {" "}
              T{thing.tier}
              {thing.condition && `, ${thing.condition}`}
            </span>
          </span>
        </li>
      ))}
    </ul>
  );
}

/** The same things of several finds as one, in the order they were found. */
function together(things: TaleThing[]): TaleThing[] {
  const all = new Map<string, TaleThing>();
  for (const thing of things) {
    const key = `${thing.id}:${thing.condition}`;
    all.set(key, { ...thing, amount: thing.amount + (all.get(key)?.amount ?? 0) });
  }
  return [...all.values()];
}

export function LootFound({
  found,
  points,
  top,
  onClose,
}: {
  found: TaleFind[];
  points: TaleLootPoints;
  /** At the end of the run its summary lies below. */
  top: boolean;
  onClose: () => void;
}) {
  const button = useRef<HTMLButtonElement>(null);
  useEffect(() => button.current?.focus({ preventScroll: true }), []);
  const things = together(found.flatMap((find) => find.things));
  const onlyCoins = things.every((thing) => /^coin_\d$/.test(thing.id));
  return (
    <div
      className={top ? `${styles.loot} ${styles.top}` : styles.loot}
      role="dialog"
      aria-labelledby="tale-loot-title"
      onKeyDown={(event) => event.key === "Escape" && onClose()}
    >
      <h2 id="tale-loot-title" className={styles.lootTitle}>
        {!things.length ? "Nothing left to find" : onlyCoins ? "Not much left, just these coins" : "Your party finds"}
      </h2>
      {things.length > 0 && <ThingList things={things} />}
      <p className={styles.hint}>
        Test run: {found.map((find) => `${findPlace(find)}${find.spent ? " (points used up)" : ""}`).join("; ")}. Loot
        points used: {points.used} of {points.of}.
      </p>
      <button ref={button} type="button" className={styles.button} onClick={onClose}>
        Go on
      </button>
    </div>
  );
}
