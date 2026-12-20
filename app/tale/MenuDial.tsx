"use client";

// The menu's buttons on one band, like a compass's (2026-12-20): Break | Flee |
// Close | Pause, one word each. Only the word in the plaque window in the middle
// acts; three quarters of each neighbouring button show at the sides, dim
// (2026-12-20), the rest is out of sight. A tap on a neighbour brings it into
// the window without pressing it, and so does a swipe - one word per swipe, so
// Break, two away from Close, takes two - a mouse drag and the arrow keys. The menu opens with Close in the
// window. Flee and Break are still held (HoldButton): a finger that starts to
// swipe lets go of the hold. A screen reader reaches every word: one that gets
// focus or is pressed away from the middle comes into the window first.

import Link from "next/link";
import {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type KeyboardEvent,
  type PointerEvent as ReactPointerEvent,
} from "react";
import { HoldButton } from "./HoldButton";
import styles from "./tale.module.css";

export type DialItem = {
  id: string;
  /** The one word on the band. */
  label: string;
  /** What a screen reader says, the word first ("Flee: hold to run away"). */
  ariaLabel: string;
  disabled?: boolean;
  /** Acts only when held for a second, like Flee and Break. */
  hold?: boolean;
  /** A link there, like Pause. */
  href?: string;
  onAct?: () => void;
};

/** A sideways move this far (px) is a swipe; less is a tap. */
const SWIPE_START = 6;
/** How far a swipe goes, as a share of one word's step, to bring the next one in. */
const SWIPE_SHARE = 0.22;
/** Or how fast (px per ms): a quick short flick brings it in too. */
const FLICK_SPEED = 0.35;
/** The click a swipe ends in is no press. */
const AFTER_SWIPE_MS = 400;

export function MenuDial({ items, startId, autoFocus = false }: { items: DialItem[]; startId: string; autoFocus?: boolean }) {
  const [centerId, setCenterId] = useState(startId);
  const found = items.findIndex((item) => item.id === centerId);
  const at = found >= 0 ? found : Math.max(0, items.findIndex((item) => item.id === startId));
  const last = items.length - 1;

  const dialRef = useRef<HTMLDivElement>(null);
  const tapeRef = useRef<HTMLDivElement>(null);
  const swipedAt = useRef(-Infinity);
  const focusAfter = useRef(autoFocus);
  const live = useRef({ at, last, items });
  live.current = { at, last, items };
  const dropSwipe = useRef<(() => void) | null>(null);

  // Focus follows the window when the keys moved it, and goes to it once on opening.
  useEffect(() => {
    if (!focusAfter.current) return;
    focusAfter.current = false;
    (tapeRef.current?.children[at]?.firstElementChild as HTMLElement | null | undefined)?.focus();
  }, [at]);

  useEffect(() => () => dropSwipe.current?.(), []);

  function moveTo(i: number, focus: boolean) {
    const { at: now, last: end, items: list } = live.current;
    const next = Math.max(0, Math.min(end, i));
    if (next === now) return;
    focusAfter.current = focus;
    setCenterId(list[next].id);
  }

  /** Where the band follows a finger dx px along: at most one word, and past
   *  either end only a third as far, as if it resisted. */
  function follow(dx: number, step: number) {
    const { at: now, last: end } = live.current;
    const pastEnd = (dx > 0 && now === 0) || (dx < 0 && now === end);
    const most = pastEnd ? step / 3 : step;
    return Math.max(-most, Math.min(most, pastEnd ? dx / 3 : dx));
  }

  function onPointerDown(event: ReactPointerEvent<HTMLDivElement>) {
    if (!event.isPrimary || event.button !== 0) return;
    const dial = dialRef.current;
    const tape = tapeRef.current;
    if (!dial || !tape) return;
    dropSwipe.current?.();
    const { pointerId } = event;
    const x0 = event.clientX;
    const y0 = event.clientY;
    const t0 = performance.now();
    const step = stepOf(tape);
    let state: "tap" | "swipe" | "off" = "tap";

    const onMove = (e: PointerEvent) => {
      if (e.pointerId !== pointerId || state === "off") return;
      const dx = e.clientX - x0;
      if (state === "tap") {
        const dy = e.clientY - y0;
        if (Math.max(Math.abs(dx), Math.abs(dy)) < SWIPE_START) return;
        if (Math.abs(dy) > Math.abs(dx)) {
          state = "off";
          return;
        }
        state = "swipe";
        // The band takes the pointer: a held Flee or Break lets go (HoldButton
        // stops when it loses it), and the click a swipe ends in lands here.
        try {
          dial.setPointerCapture(pointerId);
        } catch {
          // The pointer is already gone.
        }
        tape.style.transition = "none";
      }
      tape.style.setProperty("--drag", `${follow(dx, step)}px`);
    };
    const stopListening = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onEnd);
      window.removeEventListener("pointercancel", onEnd);
      dropSwipe.current = null;
    };
    const onEnd = (e: PointerEvent) => {
      if (e.pointerId !== pointerId) return;
      stopListening();
      if (state !== "swipe") return;
      swipedAt.current = performance.now();
      tape.style.transition = "";
      tape.style.setProperty("--drag", "0px");
      const dx = e.clientX - x0;
      const fast = Math.abs(dx) / Math.max(1, swipedAt.current - t0) > FLICK_SPEED;
      if (e.type === "pointerup" && (Math.abs(dx) > step * SWIPE_SHARE || fast)) {
        // Focus that was on the band follows the window.
        moveTo(live.current.at + (dx < 0 ? 1 : -1), dial.contains(document.activeElement));
      }
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onEnd);
    window.addEventListener("pointercancel", onEnd);
    dropSwipe.current = stopListening;
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    let to: number;
    if (event.key === "ArrowLeft") to = at - 1;
    else if (event.key === "ArrowRight") to = at + 1;
    else if (event.key === "Home") to = 0;
    else if (event.key === "End") to = last;
    else return;
    event.preventDefault();
    moveTo(to, true);
  }

  return (
    <div
      ref={dialRef}
      className={styles.dial}
      role="group"
      aria-label="The menu's buttons: swipe sideways or use the arrow keys for the others"
      onPointerDown={onPointerDown}
      onKeyDown={onKeyDown}
      onClickCapture={(event) => {
        if (performance.now() - swipedAt.current < AFTER_SWIPE_MS) {
          event.preventDefault();
          event.stopPropagation();
        }
      }}
    >
      <span className={`${styles.plaque} ${styles.dialWindow}`} aria-hidden="true" />
      <div ref={tapeRef} className={styles.dialTape} style={{ "--at": at } as CSSProperties}>
        {items.map((item, i) => {
          const center = i === at;
          const className = center ? `${styles.dialItem} ${styles.dialLive}` : styles.dialItem;
          const tabIndex = center ? 0 : -1;
          const onFocus = () => {
            if (i !== live.current.at) moveTo(i, false);
          };
          return (
            // A press on a word beside the window gives it no focus (a tap's
            // focus comes before its click, and would bring the word in so the
            // click pressed it): only the click brings it in.
            <span
              key={item.id}
              className={styles.dialSlot}
              onMouseDown={center ? undefined : (event) => event.preventDefault()}
            >
              {item.hold ? (
                <HoldButton
                  label={item.label}
                  ariaLabel={item.ariaLabel}
                  className={className}
                  fillClassName={styles.dialHoldFill}
                  onConfirm={() => item.onAct?.()}
                  disabled={item.disabled}
                  tabIndex={tabIndex}
                  onFocus={onFocus}
                  holdable={center}
                  onClick={() => {
                    if (!center) moveTo(i, true);
                  }}
                />
              ) : item.href ? (
                <Link
                  href={item.href}
                  className={className}
                  aria-label={item.ariaLabel}
                  tabIndex={tabIndex}
                  draggable={false}
                  onFocus={onFocus}
                  onClick={(event) => {
                    if (center) return;
                    event.preventDefault();
                    moveTo(i, true);
                  }}
                >
                  {item.label}
                </Link>
              ) : (
                <button
                  type="button"
                  className={className}
                  aria-label={item.ariaLabel}
                  tabIndex={tabIndex}
                  disabled={item.disabled}
                  onFocus={onFocus}
                  onClick={() => (center ? item.onAct?.() : moveTo(i, true))}
                >
                  {item.label}
                </button>
              )}
            </span>
          );
        })}
      </div>
    </div>
  );
}

/** One word's step along the band: its width and the gap to the next. */
function stepOf(tape: HTMLElement) {
  const [first, second] = Array.from(tape.children) as HTMLElement[];
  if (!first) return 1;
  return second ? second.offsetLeft - first.offsetLeft : first.offsetWidth;
}
