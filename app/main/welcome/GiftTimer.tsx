"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { daysLeft, loadGifts, type Gifts } from "@/app/lib/gifts";
import styles from "./GiftTimer.module.css";

// The upper right corner of a hero's full-screen star map and of the sky of all heroes
// (SkyMap.tsx): the gifts of the sky no hero has claimed yet (backend/gifts.py). A key
// account sees how long it keeps the one running out first; a tap explains, with the way to
// keep them for good (Keep your heroes). Nothing shows while no gift waits.

export function GiftTimer({ version, onHeroMap }: {
  /** A new value reads the gifts again (a claim, the test buttons). */
  version?: number;
  /** A hero's own map, where the claim card is (SkyDialog). */
  onHeroMap: boolean;
}) {
  const [state, setState] = useState<{ gifts: Gifts; now: number } | null>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let live = true;
    loadGifts()
      .then((gifts) => live && setState(gifts ? { gifts, now: Date.now() } : null))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [version]);

  if (!state || state.gifts.gifts.length === 0) return null;
  const { gifts, canClaim, keepDays } = state.gifts;
  const timed = gifts.find((g) => g.expiresAt);
  const days = timed?.expiresAt ? daysLeft(timed.expiresAt, state.now) : null;
  const what = gifts.length === 1 ? "Gift" : `${gifts.length} gifts`;
  const label = days !== null ? `${what} · ${days} day${days === 1 ? "" : "s"}` : `${what} waiting`;

  return (
    <div className={styles.spot}>
      <button
        type="button"
        className={`${styles.chip} ${days !== null && days <= 3 ? styles.soon : ""}`}
        aria-expanded={open}
        onClick={(e) => {
          e.stopPropagation(); // not a tap on the sky
          setOpen((o) => !o);
        }}
      >
        <span aria-hidden="true">✦ </span>{label}
      </button>
      {open && (
        <div className={styles.about} onClick={(e) => e.stopPropagation()}>
          <p>
            A constellation filled with gold closed a wound in the sky: {gifts.length === 1 ? "its gift waits" : "their gifts wait"} for
            one of your heroes.
          </p>
          {canClaim ? (
            <p>{onHeroMap ? "Give it to this hero below the map, or to another on their own map." : "Open a hero's star map to give it."}</p>
          ) : (
            <p>
              Trial accounts keep a gift for {keepDays} days{days !== null ? ` - this one ${days} more` : ""}. Move to a wallet to keep
              it for good and claim it: <Link href="/guide/wallet">Keep your heroes</Link>.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
