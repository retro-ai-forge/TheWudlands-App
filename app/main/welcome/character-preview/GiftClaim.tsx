"use client";

import { useEffect, useState } from "react";
import { claimGift, constellationName, loadGifts, type Gift } from "@/app/lib/gifts";
import styles from "./QuestStarClaim.module.css";

// On a hero's star map (SkyDialog.tsx): a gift of the sky waiting for a hero (a filled
// constellation, backend/gifts.py) can be given to this one - one gift at a time, the one
// running out first first. Only for a living hero and an account that may claim (a key
// account needs a wallet first: GiftTimer explains). What a gift gives isn't decided yet,
// so a claim only records who took it.

export function GiftClaim({ heroId, alive, version, onClaimed }: {
  heroId: string;
  alive: boolean;
  /** A new value reads the gifts again (the test buttons). */
  version: number;
  onClaimed: () => void;
}) {
  const [gift, setGift] = useState<{ next: Gift; more: number } | null>(null);
  const [state, setState] = useState<"ask" | "busy" | "done" | "away">("ask");
  const [given, setGiven] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!alive) return;
    let live = true;
    loadGifts()
      .then((g) => live && setGift(g?.canClaim && g.gifts.length ? { next: g.gifts[0], more: g.gifts.length - 1 } : null))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [alive, version]);

  useEffect(() => {
    if (state !== "done") return;
    const timer = window.setTimeout(() => setState("ask"), 4000);
    return () => window.clearTimeout(timer);
  }, [state]);

  if (!alive || state === "away" || (!gift && state !== "done")) return null;

  const claim = async () => {
    if (!gift) return;
    setState("busy");
    setError(null);
    try {
      const after = await claimGift(gift.next.id, heroId);
      setGiven(constellationName(gift.next.region, gift.next.opening, gift.next.figure).text);
      setGift(after.gifts.length ? { next: after.gifts[0], more: after.gifts.length - 1 } : null);
      setState("done");
      onClaimed();
    } catch (e) {
      setError(e instanceof Error ? e.message : "The gift couldn't be given. Please try again.");
      setState("ask");
    }
  };

  return (
    <div className={styles.card} role="region" aria-label="A gift of the sky" aria-live="polite">
      {state === "done" ? (
        <p className={styles.text}>Given - this hero holds the gift of {given} now. What it brings comes soon.</p>
      ) : gift && (
        <>
          <p className={styles.title}>✦ A gift waits{gift.more ? ` (${gift.more} more)` : ""}</p>
          <p className={styles.text}>
            For closing the wound of {constellationName(gift.next.region, gift.next.opening, gift.next.figure).text}. Give it to
            this hero? Each gift goes to one hero only.
          </p>
          {error && <p className={styles.error}>{error}</p>}
          <div className={styles.buttons}>
            <button type="button" className={`${styles.button} ${styles.lit}`} onClick={claim} disabled={state === "busy"}>
              {state === "busy" ? "Giving…" : "Give to this hero"}
            </button>
            <button type="button" className={styles.button} onClick={() => setState("away")}>
              Not now
            </button>
          </div>
        </>
      )}
    </div>
  );
}
