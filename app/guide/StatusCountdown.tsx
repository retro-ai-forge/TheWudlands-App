"use client";

import { useEffect, useState } from "react";
import styles from "./page.module.css";

// A character's busy status with a live countdown, as the game shows it
// (moved from the former The World page into the Guide's "Know the road").
const DONE_WORD: Record<string, string> = { crafting: "ready", foraging: "back", travelling: "arrived", imprisoned: "released" };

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
  // When the timer runs out it says how it ended: a craft is "ready" and a
  // foraging trip is "back" (the game's own words), a journey has "arrived",
  // a prisoner is "released".
  if (remaining === 0) return <span className={styles.statusReady}>{DONE_WORD[status] ?? "ready"}</span>;
  const statusClass =
    status === "crafting" ? styles.statusCrafting
    : status === "foraging" ? styles.statusForaging
    : status === "travelling" ? styles.statusTravelling
    : styles.statusImprisoned;
  const days = Math.floor(remaining / 86400);
  const hours = Math.floor((remaining % 86400) / 3600);
  const minutes = Math.floor((remaining % 3600) / 60);
  const seconds = remaining % 60;
  return (
    <span className={statusClass}>
      {status} [<span style={{ fontVariantNumeric: "tabular-nums" }}>
        {(showDays || days > 0) && `${String(days).padStart(2, "0")}d `}
        {String(hours).padStart(2, "0")}:{String(minutes).padStart(2, "0")}:{String(seconds).padStart(2, "0")}
      </span>]
    </span>
  );
}
