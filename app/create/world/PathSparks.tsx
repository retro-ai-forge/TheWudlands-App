"use client";

import { useEffect, useRef } from "react";
import styles from "./PathSparks.module.css";
import { watchSeen } from "./seen";

// A faint spark that travels the painted arrows of a picture: along one from
// its tail to its head, gone, a pause, then along another - gold or dark red,
// with a short fading trail. The arrows come from scripts/trace_picture_paths.py
// (x, y pairs in the picture's pixels). One spark at a time, none while the
// picture is out of sight or the tab hidden, none at all for reduced motion;
// nothing re-renders, only the dots' transform and opacity change.

/** The head and its trail: how far behind (screen px), how big and how bright. */
const TRAIL = [
  { behind: 0, size: 1, glow: 1 },
  { behind: 5, size: 0.7, glow: 0.5 },
  { behind: 10, size: 0.5, glow: 0.28 },
  { behind: 15, size: 0.35, glow: 0.14 },
];
const PEAK = 0.9;              // the head's opacity at its brightest
const MS_PER_PIXEL = 1000 / 80; // speed along the picture, plus...
const MS_BASE = 1000;          // ...a little more for every arrow
const GAP_MS = [1200, 3200];   // the pause between two sparks, at random
const AVOID_RECENT = 4;        // not one of the last few arrows again

type Track = { x: number[]; y: number[]; at: number[]; length: number };

function toTrack(flat: number[]): Track {
  const x: number[] = [];
  const y: number[] = [];
  const at: number[] = [];
  for (let i = 0; i + 1 < flat.length; i += 2) {
    const n = x.length;
    x.push(flat[i]);
    y.push(flat[i + 1]);
    at.push(n ? at[n - 1] + Math.hypot(flat[i] - x[n - 1], flat[i + 1] - y[n - 1]) : 0);
  }
  return { x, y, at, length: at[at.length - 1] ?? 0 };
}

function pointAt(t: Track, d: number): [number, number] {
  if (d <= 0) return [t.x[0], t.y[0]];
  let i = 1;
  while (i < t.at.length - 1 && t.at[i] < d) i++;
  const span = t.at[i] - t.at[i - 1] || 1;
  const f = Math.min(1, (d - t.at[i - 1]) / span);
  return [t.x[i - 1] + (t.x[i] - t.x[i - 1]) * f, t.y[i - 1] + (t.y[i] - t.y[i - 1]) * f];
}

export default function PathSparks({ paths, width }: { paths: number[][]; width: number }) {
  const layer = useRef<HTMLDivElement>(null);
  const dotRefs = useRef<(HTMLElement | null)[]>([]);

  useEffect(() => {
    const box = layer.current;
    const dots = dotRefs.current.filter((d): d is HTMLElement => d !== null);
    if (!box || dots.length !== TRAIL.length) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const tracks = paths.map(toTrack).filter((t) => t.length > 0);
    if (!tracks.length) return;

    // Picture pixels to screen pixels; the spark is 13-22px across.
    let scale = 1;
    const measure = () => {
      scale = box.clientWidth / width || 1;
      const size = Math.max(13, Math.min(22, 27 * scale));
      dots.forEach((dot, k) => {
        const s = size * TRAIL[k].size;
        dot.style.width = dot.style.height = `${s}px`;
        dot.style.margin = `${-s / 2}px 0 0 ${-s / 2}px`;
      });
    };
    measure();
    const resize = new ResizeObserver(measure);
    resize.observe(box);

    let inView = false;
    let waiting = true;
    let frame = 0;
    let timer = 0;
    let run: { track: Track; start: number; ms: number } | null = null;
    const recent: number[] = [];

    const hide = () => dots.forEach((dot) => (dot.style.opacity = "0"));

    const end = () => {
      run = null;
      hide();
      const [lo, hi] = GAP_MS;
      timer = window.setTimeout(begin, lo + Math.random() * (hi - lo));
    };

    const step = (now: number) => {
      frame = 0;
      if (!run) return;
      if (!inView) {
        end();
        return;
      }
      const t = Math.min(1, (now - run.start) / run.ms);
      const eased = 0.5 - Math.cos(Math.PI * t) / 2;
      const d = eased * run.track.length;
      const fade = Math.max(0, Math.min(1, t / 0.15, (1 - t) / 0.25)) * PEAK;
      dots.forEach((dot, k) => {
        const [x, y] = pointAt(run!.track, d - TRAIL[k].behind / scale);
        dot.style.transform = `translate3d(${x * scale}px, ${y * scale}px, 0)`;
        dot.style.opacity = String(fade * TRAIL[k].glow);
      });
      if (t < 1) frame = requestAnimationFrame(step);
      else end();
    };

    function begin() {
      timer = 0;
      if (!inView) {
        waiting = true;
        return;
      }
      waiting = false;
      const free = tracks.map((_, i) => i).filter((i) => !recent.includes(i));
      const pick = free.length ? free[Math.floor(Math.random() * free.length)] : 0;
      recent.push(pick);
      if (recent.length > Math.min(AVOID_RECENT, tracks.length - 1)) recent.shift();
      box!.dataset.tone = Math.random() < 0.5 ? "gold" : "red";
      const track = tracks[pick];
      run = { track, start: performance.now(), ms: MS_BASE + track.length * MS_PER_PIXEL };
      frame = requestAnimationFrame(step);
    }

    const stop = watchSeen(box, (seen) => {
      inView = seen;
      if (seen && waiting && !timer) timer = window.setTimeout(begin, 1200);
    });

    return () => {
      window.clearTimeout(timer);
      cancelAnimationFrame(frame);
      stop();
      resize.disconnect();
    };
  }, [paths, width]);

  return (
    <div ref={layer} className={styles.sparks} aria-hidden="true">
      {TRAIL.map((_, k) => (
        <i key={k} ref={(el) => { dotRefs.current[k] = el; }} className={styles.dot} />
      ))}
    </div>
  );
}
