"use client";

// A button that acts only when held for a second, like "Hold to unmake": on
// a phone a stray tap must never end a run (ARCHITECTURE.md "Settings during
// a story"). Pointer and keyboard both hold; letting go early does nothing.

import { useEffect, useRef, useState } from "react";
import styles from "./tale.module.css";

const HOLD_MS = 1000;

export function HoldButton({
  label,
  onConfirm,
  disabled = false,
}: {
  label: string;
  onConfirm: () => void;
  disabled?: boolean;
}) {
  const [progress, setProgress] = useState(0);
  const startedAt = useRef<number | null>(null);
  const frame = useRef<number | null>(null);

  function stop() {
    if (frame.current !== null) cancelAnimationFrame(frame.current);
    frame.current = null;
    startedAt.current = null;
    setProgress(0);
  }

  useEffect(() => stop, []);

  function start() {
    if (disabled || startedAt.current !== null) return;
    startedAt.current = performance.now();
    const tick = () => {
      if (startedAt.current === null) return;
      const done = Math.min(1, (performance.now() - startedAt.current) / HOLD_MS);
      setProgress(done);
      if (done >= 1) {
        stop();
        onConfirm();
        return;
      }
      frame.current = requestAnimationFrame(tick);
    };
    frame.current = requestAnimationFrame(tick);
  }

  const holding = (key: string) => key === " " || key === "Enter";

  return (
    <button
      type="button"
      className={styles.hold}
      disabled={disabled}
      onPointerDown={(event) => {
        if (event.button !== 0) return;
        event.currentTarget.setPointerCapture(event.pointerId);
        start();
      }}
      onPointerUp={stop}
      onPointerCancel={stop}
      onKeyDown={(event) => {
        if (!holding(event.key)) return;
        event.preventDefault();
        if (!event.repeat) start();
      }}
      onKeyUp={(event) => {
        if (holding(event.key)) stop();
      }}
      onBlur={stop}
      onContextMenu={(event) => event.preventDefault()}
    >
      <span className={styles.holdFill} style={{ transform: `scaleX(${progress})` }} aria-hidden="true" />
      <span className={styles.holdLabel}>{label}</span>
    </button>
  );
}
