"use client";

import { useEffect, useState } from "react";
import { claimStars, loadProgress, waitingStars } from "@/app/lib/tutorials";
import styles from "./QuestStarClaim.module.css";

// On a hero's star map (SkyDialog.tsx): the quest stars waiting for a hero
// (finished on the tutorial page, not yet claimed) can all be given to this hero
// at once (backend tutorials.claim_open_stars). Shown only when some wait and the
// hero lives; after a claim the map is drawn again (`onClaimed`) and the stars
// shine in this hero's sky.

export function QuestStarClaim({ heroId, alive, onClaimed }: {
  heroId: string;
  alive: boolean;
  onClaimed: () => void;
}) {
  const [waiting, setWaiting] = useState(0);
  const [state, setState] = useState<"ask" | "busy" | "done" | "away">("ask");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!alive) return;
    let live = true;
    loadProgress()
      .then((p) => live && setWaiting(waitingStars(p)))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [alive]);

  useEffect(() => {
    if (state !== "done") return;
    const timer = window.setTimeout(() => setState("away"), 4000);
    return () => window.clearTimeout(timer);
  }, [state]);

  if (!alive || state === "away" || (waiting === 0 && state !== "done")) return null;

  const claim = async () => {
    setState("busy");
    setError(null);
    try {
      const { claimed } = await claimStars(heroId);
      setWaiting(claimed.length);
      setState("done");
      onClaimed();
    } catch (e) {
      setError(e instanceof Error ? e.message : "The stars couldn't be added. Please try again.");
      setState("ask");
    }
  };

  const stars = `${waiting} quest star${waiting === 1 ? "" : "s"}`;
  return (
    <div className={styles.card} role="region" aria-label="Quest stars" aria-live="polite">
      {state === "done" ? (
        <p className={styles.text}>Added - the light of {stars} is in this hero&apos;s sky now.</p>
      ) : (
        <>
          <p className={styles.title}>✦ {stars} waiting</p>
          <p className={styles.text}>All of them go to this hero&apos;s sky.</p>
          {error && <p className={styles.error}>{error}</p>}
          <div className={styles.buttons}>
            <button type="button" className={`${styles.button} ${styles.lit}`} onClick={claim} disabled={state === "busy"}>
              {state === "busy" ? "Adding…" : "Add to this hero"}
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
