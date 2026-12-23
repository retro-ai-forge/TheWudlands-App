"use client";

import { useEffect, useState } from "react";
import styles from "./page.module.css";

// A character's busy status with a live countdown, as the game shows it
// (moved from the former The World page into the Guide; in the fold On the road since 2026-12-23).
const DONE_WORD: Record<string, string> = { crafting: "ready", travelling: "arrived", imprisoned: "released" };

export default function StatusCountdown({
  status,
  initialSeconds,
  showDays = false,
}: {
  status: string;
  initialSeconds: number;
  showDays?: boolean;
}) {
  const [remaining, setRemaining] = useState(initialSeconds);
  useEffect(() => {
    const timer = setInterval(() => setRemaining((prev) => (prev > 0 ? prev - 1 : 0)), 1000);
    return () => clearInterval(timer);
  }, []);
  // When the timer runs out it says how it ended: a craft is "ready" (the
  // game's own word), a journey has "arrived", a prisoner is "released".
  if (remaining === 0) return <span className={styles.statusReady}>{DONE_WORD[status] ?? "ready"}</span>;
  const statusClass =
    status === "crafting" ? styles.statusCrafting
    : status === "travelling" ? styles.statusTravelling
    : styles.statusImprisoned;
  const days = Math.floor(remaining / 86400);
  const hours = Math.floor((remaining % 86400) / 3600);
  const minutes = Math.floor((remaining % 3600) / 60);
  const seconds = remaining % 60;
  // One piece on a line: "imprisoned [00d 00:09:29]" never breaks inside its brackets.
  return (
    <span className={statusClass} style={{ whiteSpace: "nowrap" }}>
      {status} [<span style={{ fontVariantNumeric: "tabular-nums" }}>
        {(showDays || days > 0) && `${String(days).padStart(2, "0")}d `}
        {String(hours).padStart(2, "0")}:{String(minutes).padStart(2, "0")}:{String(seconds).padStart(2, "0")}
      </span>]
    </span>
  );
}
