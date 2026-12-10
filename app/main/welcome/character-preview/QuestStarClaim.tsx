"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { loadGifts } from "@/app/lib/gifts";
import { claimStars, claimedStars, loadProgress, waitingStars } from "@/app/lib/tutorials";
import styles from "./QuestStarClaim.module.css";

// On a hero's star map (SkyDialog.tsx): the quest stars waiting for a hero
// (finished on the tutorial page, not yet claimed) can all be given to this hero
// at once (backend tutorials.claim_open_stars). Shown only when some wait and the
// hero lives; after a claim the map is drawn again (`onClaimed`) and the stars
// shine in this hero's sky. A key account no wallet has signed in for gives at most
// 16 in all (`Gifts.keyQuestStars`, decided 2026-12-11): the card says how many go
// now and that the rest wait for a wallet, with "x of 16 quest stars (connect a wallet
// to earn more)" under its title; with none left to give, it only says that.

export function QuestStarClaim({ heroId, alive, onClaimed }: {
  heroId: string;
  alive: boolean;
  onClaimed: () => void;
}) {
  const [waiting, setWaiting] = useState(0);
  /** For a key account: how many more it may give (null: a wallet, no limit). */
  const [room, setRoom] = useState<number | null>(null);
  const [limit, setLimit] = useState(0);
  const [added, setAdded] = useState({ claimed: 0, left: 0 });
  const [state, setState] = useState<"ask" | "busy" | "done" | "away">("ask");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!alive) return;
    let live = true;
    Promise.all([loadProgress(), loadGifts().catch(() => null)])
      .then(([p, g]) => {
        if (!live) return;
        setWaiting(waitingStars(p));
        if (g && !g.canClaim) {
          setLimit(g.keyQuestStars);
          setRoom(Math.max(0, g.keyQuestStars - claimedStars(p)));
        }
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [alive]);

  useEffect(() => {
    if (state !== "done") return;
    const timer = window.setTimeout(() => setState("away"), 5000);
    return () => window.clearTimeout(timer);
  }, [state]);

  if (!alive || state === "away" || (waiting === 0 && state !== "done")) return null;

  const claim = async () => {
    setState("busy");
    setError(null);
    try {
      const { claimed, left } = await claimStars(heroId);
      setAdded({ claimed: claimed.length, left: left ?? 0 });
      setState("done");
      if (claimed.length) onClaimed();
    } catch (e) {
      setError(e instanceof Error ? e.message : "The stars couldn't be added. Please try again.");
      setState("ask");
    }
  };

  const count = (n: number) => `${n} quest star${n === 1 ? "" : "s"}`;
  const walletLink = <Link href="/guide/wallet" className={styles.link}>Keep your heroes</Link>;
  const goNow = room === null ? waiting : Math.min(room, waiting);
  // A key account's count, "x of 16": shown under the title, and after a claim.
  const given = (extra: number) =>
    room === null ? null : (
      <p className={styles.count}>
        {limit - room + extra} of {limit} quest stars (
        <Link href="/guide/wallet" className={styles.link}>connect a wallet</Link> to earn more)
      </p>
    );
  const waitForWallet = waiting - goNow;

  return (
    <div className={styles.card} role="region" aria-label="Quest stars" aria-live="polite">
      {state === "done" ? (
        <>
          <p className={styles.text}>
            Added - the light of {count(added.claimed)} is in this hero&apos;s sky now.
            {added.left > 0 && <> {count(added.left)} wait for a wallet: {walletLink}.</>}
          </p>
          {given(added.claimed)}
        </>
      ) : goNow === 0 ? (
        <>
          <p className={styles.title}>✦ {count(waiting)} waiting</p>
          {given(0)}
          <p className={styles.text}>
            A free login gives {limit} quest stars to your heroes, and yours are given. With a wallet these join
            your sky too - none are lost: {walletLink}.
          </p>
          <div className={styles.buttons}>
            <button type="button" className={styles.button} onClick={() => setState("away")}>
              Not now
            </button>
          </div>
        </>
      ) : (
        <>
          <p className={styles.title}>✦ {count(waiting)} waiting</p>
          {given(0)}
          <p className={styles.text}>
            {waitForWallet > 0 ? (
              <>
                {goNow} go to this hero&apos;s sky - a free login gives {limit} in all. The other {waitForWallet} wait
                for a wallet: {walletLink}.
              </>
            ) : room !== null ? (
              <>All of them go to this hero&apos;s sky ({room - goNow} of {limit} left on a free login).</>
            ) : (
              "All of them go to this hero's sky."
            )}
          </p>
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
