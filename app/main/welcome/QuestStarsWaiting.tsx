"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { loadGifts } from "@/app/lib/gifts";
import { claimedStars, loadProgress, waitingStars } from "@/app/lib/tutorials";
import styles from "./GiftTimer.module.css";

// On the sky of all heroes (SkyMap.tsx), beside the gifts' chip: the quest stars waiting for
// a hero (finished on the quest page, not yet claimed). They are given on a hero's own
// full-screen map (QuestStarClaim.tsx), so this only says they wait and where to go; a tap
// explains. A key account past its 16 is told the rest wait for a wallet. Nothing shows
// while none wait.

export function QuestStarsWaiting({ canGive }: {
  /** A living hero could take them (none yet, or all dead: a new hero first). */
  canGive: boolean;
}) {
  const [waiting, setWaiting] = useState(0);
  /** For a key account: how many more it may give (null: a wallet, no limit). */
  const [room, setRoom] = useState<number | null>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let live = true;
    Promise.all([loadProgress(), loadGifts().catch(() => null)])
      .then(([p, g]) => {
        if (!live) return;
        setWaiting(waitingStars(p));
        setRoom(g && !g.canClaim ? Math.max(0, g.keyQuestStars - claimedStars(p)) : null);
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, []);

  if (waiting === 0) return null;
  const goNow = room === null ? waiting : Math.min(room, waiting);
  const stars = `${waiting} quest star${waiting === 1 ? "" : "s"}`;
  const walletLink = <Link href="/guide/wallet">Keep your heroes</Link>;

  return (
    <div className={styles.spot}>
      <button
        type="button"
        className={styles.chip}
        aria-expanded={open}
        onClick={(e) => {
          e.stopPropagation(); // not a tap on the sky
          setOpen((o) => !o);
        }}
      >
        <span aria-hidden="true">✦ </span>{stars} waiting
      </button>
      {open && (
        <div className={styles.about} onClick={(e) => e.stopPropagation()}>
          <p>
            The light of your finished quests hangs beyond the sky, waiting for a hero to carry it in: {stars} not yet
            given.
          </p>
          {goNow === 0 ? (
            <p>A free login gives its heroes {waiting === 1 ? "no more" : "none of these"}: with a wallet they join your sky, none lost - {walletLink}.</p>
          ) : !canGive ? (
            <p>Make a hero first: the stars go to a living hero.</p>
          ) : (
            <p>
              Open a hero&apos;s star map (Sky, beside their portrait) to give {waiting === 1 ? "it" : "them all"} to that hero.
              {goNow < waiting && <> {goNow} can go now; the other {waiting - goNow} wait for a wallet: {walletLink}.</>}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
