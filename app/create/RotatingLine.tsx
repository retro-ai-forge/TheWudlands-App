"use client";

import { useEffect, useState } from "react";
import { bookFont } from "@/app/lib/initialFont";
import styles from "./page.module.css";

// The line under the Create page's headline: fades from one tagline to the next.
// The server sends only the first (search engines and readers without JavaScript
// see that one); the others join after loading, stacked in the same grid cell, so
// the tallest sets the height and nothing below jumps. It pauses while the pointer
// or keyboard focus is on it, and stays on the first line with reduced motion.
// Screen readers read the line shown and aren't told about each change.

const SHOW_MS = 4500;

export default function RotatingLine({ lines, className }: { lines: string[]; className?: string }) {
  const [mounted, setMounted] = useState(false);
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(false);
  const [still, setStill] = useState(true);

  useEffect(() => {
    setMounted(true);
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setStill(mq.matches);
    update();
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, []);

  useEffect(() => {
    if (still || paused || lines.length < 2) return;
    const timer = window.setInterval(() => setIndex((i) => (i + 1) % lines.length), SHOW_MS);
    return () => window.clearInterval(timer);
  }, [still, paused, lines.length]);

  const shown = mounted ? lines : lines.slice(0, 1);
  return (
    <p
      className={`${className ?? ""} ${styles.rotator} ${bookFont}`}
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
    >
      {shown.map((line, i) => (
        <span
          key={line}
          className={`${styles.rotatorLine} ${i === index ? "" : styles.rotatorHidden}`}
          aria-hidden={i === index ? undefined : true}
        >
          {line}
        </span>
      ))}
    </p>
  );
}
