import { useEffect, useRef, useState } from "react";
import type { CSSProperties, ReactNode } from "react";
import styles from "./SoulPage.module.css";

/** A finger may tremble this far (in pixels) without breaking off the hold. */
const TREMBLE = 10;

/**
 * A button that answers to being held for `ms`, and with `onTap` also to a
 * short tap. While it is held a fill grows over it in that time. With the
 * keyboard: press Enter or Space for a tap, keep it down for the hold.
 *
 * The click a browser sends after the finger lifts from a finished hold is
 * swallowed by SoulPage: what was under the finger may be gone by then.
 */
export function HoldButton({
  ms,
  onHold,
  onTap,
  className,
  style,
  label,
  disabled = false,
  children,
}: {
  ms: number;
  onHold: () => void;
  onTap?: () => void;
  className: string;
  style?: CSSProperties;
  label?: string;
  disabled?: boolean;
  children: ReactNode;
}) {
  const [holding, setHolding] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  const from = useRef({ x: 0, y: 0 });
  useEffect(() => () => window.clearTimeout(timer.current), []);

  /** Breaks the hold off; true if one was running. */
  const stop = () => {
    const running = timer.current !== undefined;
    window.clearTimeout(timer.current);
    timer.current = undefined;
    setHolding(false);
    return running;
  };
  const start = () => {
    if (disabled) return;
    stop();
    setHolding(true);
    timer.current = window.setTimeout(() => {
      stop();
      onHold();
    }, ms);
  };

  return (
    <button
      type="button"
      className={`${styles.hold} ${holding ? styles.holding : ""} ${className}`}
      style={{ ...style, "--hold-ms": `${ms}ms` } as CSSProperties}
      aria-label={label}
      disabled={disabled}
      onPointerDown={(e) => {
        if (e.button !== 0) return;
        from.current = { x: e.clientX, y: e.clientY };
        start();
      }}
      onPointerMove={(e) => {
        if (Math.hypot(e.clientX - from.current.x, e.clientY - from.current.y) > TREMBLE) stop();
      }}
      onPointerUp={stop}
      onPointerLeave={stop}
      onPointerCancel={stop}
      onContextMenu={(e) => e.preventDefault()}
      onClick={(e) => {
        e.stopPropagation();
        onTap?.();
      }}
      onKeyDown={(e) => {
        if (e.key !== "Enter" && e.key !== " ") return;
        e.preventDefault();
        if (!e.repeat) start();
      }}
      onKeyUp={(e) => {
        if (e.key !== "Enter" && e.key !== " ") return;
        e.preventDefault();
        if (stop()) onTap?.();
      }}
      onBlur={stop}
    >
      <span className={styles.holdFill} aria-hidden="true" />
      <span className={styles.holdText}>{children}</span>
    </button>
  );
}
