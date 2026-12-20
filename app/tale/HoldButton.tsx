"use client";

// A button that acts only when held for a second, like "Hold to unmake": on
// a phone a stray tap must never end a run (ARCHITECTURE.md "Settings during
// a story"). Pointer and keyboard both hold; letting go early does nothing, and
// neither does a hold whose pointer something else takes (the menu's dial, when
// the finger starts to swipe: MenuDial.tsx).

import { useEffect, useRef, useState } from "react";
import styles from "./tale.module.css";

const HOLD_MS = 1000;

export function HoldButton({
  label,
  onConfirm,
  disabled = false,
  ariaLabel,
  className,
  fillClassName,
  tabIndex,
  onFocus,
  holdable = true,
  onClick,
}: {
  label: string;
  onConfirm: () => void;
  disabled?: boolean;
  /** What a screen reader says, the word first ("Flee: hold to run away"). */
  ariaLabel?: string;
  /** Its look, in place of the end screen's (styles.hold). */
  className?: string;
  /** Added to the fill that grows while it is held. */
  fillClassName?: string;
  /** For a roving focus (the menu's dial): -1 keeps it out of the Tab order. */
  tabIndex?: number;
  onFocus?: () => void;
  /** False where it must not be held (the dial's words beside its window): a
   *  press is then only a click. */
  holdable?: boolean;
  onClick?: () => void;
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
    if (disabled || !holdable || startedAt.current !== null) return;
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
      className={`${styles.holdBase} ${className ?? styles.hold}`}
      aria-label={ariaLabel}
      disabled={disabled}
      tabIndex={tabIndex}
      onPointerDown={(event) => {
        if (event.button !== 0) return;
        event.currentTarget.setPointerCapture(event.pointerId);
        start();
      }}
      onPointerUp={stop}
      onPointerCancel={stop}
      onLostPointerCapture={stop}
      onKeyDown={(event) => {
        if (!holdable || !holding(event.key)) return;
        event.preventDefault();
        if (!event.repeat) start();
      }}
      onKeyUp={(event) => {
        if (holding(event.key)) stop();
      }}
      onBlur={stop}
      onFocus={onFocus}
      onClick={onClick}
      onContextMenu={(event) => event.preventDefault()}
    >
      <span
        className={`${styles.holdFill} ${fillClassName ?? ""}`}
        style={{ transform: `scaleX(${progress})` }}
        aria-hidden="true"
      />
      <span className={styles.holdLabel}>{label}</span>
    </button>
  );
}
