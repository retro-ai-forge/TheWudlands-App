"use client";

/* Embers coming up from hell (decided 2026-12-06): quiet sparks rise in the
   lower half of the pages that end in blood red (--bg-sides), densest at the
   very bottom, thinning upwards and gone by the middle of the page.

   One canvas the size of the screen, fixed to it, draws the part of the lower
   half that is on screen - a canvas as tall as half a long page would cost
   tens of MB and a full redraw every frame. The sparks live in the page's own
   coordinates, so they scroll with it. Nothing runs while that part is off
   screen, in a hidden tab, or with reduced motion.

   Behind the content, without making the page a layer of its own (its
   lightboxes and overlays must stay above the header): the canvas is the
   page's first element, and its top-level blocks are drawn after it
   (.embersHost in globals.css, added to the parent here).

   Each spark is one small glow picture, drawn once, stamped with additive
   blending ("lighter"), so sparks that cross glow brighter. Colours from
   globals.css (--c-ember-core-rgb, --c-ember-rgb, --c-blood-hi-rgb). */

import { useEffect, useRef } from "react";
import styles from "./Embers.module.css";

/** Where the sparks are gone: this share of the page from the top. */
const FADE_TOP = 0.5;
/** Sparks per screen of the lower half: on a phone, on a computer. */
const FEW = 25;
const MANY = 50;
/** Every fourth spark is a deep red one. */
const DEEP_SHARE = 0.25;
/** At its brightest a spark shows this much (quiet embers). */
const BRIGHTNESS = 0.7;

type Spark = {
  x: number; // page px from the left
  y: number; // page px from the top
  vx: number;
  vy: number; // px per 1/60 s (negative: up)
  size: number;
  life: number;
  max: number;
  flick: number;
  deep: boolean;
  wait: number; // frames before it shows again (none found to spawn)
};

function rgbVar(name: string, fallback: string): string {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || fallback;
}

/** One spark's glow, drawn once: a bright core fading out to nothing. */
function glow(core: string, rim: string): HTMLCanvasElement {
  const c = document.createElement("canvas");
  c.width = c.height = 64;
  const g = c.getContext("2d")!;
  const r = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  r.addColorStop(0, `rgba(${core}, 1)`);
  r.addColorStop(0.25, `rgba(${rim}, 0.55)`);
  r.addColorStop(1, `rgba(${rim}, 0)`);
  g.fillStyle = r;
  g.beginPath();
  g.arc(32, 32, 32, 0, Math.PI * 2);
  g.fill();
  return c;
}

export default function Embers() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const host = canvas?.parentElement;
    const cx = canvas?.getContext("2d");
    if (!canvas || !host || !cx) return;
    host.classList.add("embersHost");

    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const k = Math.min(window.devicePixelRatio || 1, 1.5);
    const hot = glow(rgbVar("--c-ember-core-rgb", "255, 226, 176"), rgbVar("--c-ember-rgb", "255, 122, 30"));
    const deep = glow(rgbVar("--c-ember-rgb", "255, 122, 30"), rgbVar("--c-blood-hi-rgb", "255, 72, 60"));

    let width = 0;
    let height = 0;
    const size = () => {
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.round(width * k);
      canvas.height = Math.round(height * k);
    };
    size();

    const count = () => {
      const share = Math.min(1, Math.max(0, (width - 320) / (1280 - 320)));
      return Math.round(FEW + (MANY - FEW) * share);
    };
    const sparks: Spark[] = [];
    const resting = (): Spark => ({ x: 0, y: 0, vx: 0, vy: 0, size: 0, life: 1, max: 1, flick: 0, deep: false, wait: 30 });

    /** Up to the bottom of the page the sparks get denser: a place this far
     *  down the lower half (0 at the middle, 1 at the bottom) gets this share. */
    const weight = (down: number) => Math.pow(Math.max(0, Math.min(1, down)), 1.5);

    /** A new spark somewhere in the part of the lower half on screen,
     *  more often the lower it is; false when none was found there. */
    const spawn = (s: Spark, rect: DOMRect, scattered: boolean): boolean => {
      const bandTop = rect.height * FADE_TOP;
      const bandHeight = rect.height - bandTop;
      const from = Math.max(bandTop, -rect.top - 40);
      const to = Math.min(rect.height, height - rect.top + 40);
      if (to <= from || bandHeight <= 0) return false;
      for (let tries = 0; tries < 6; tries++) {
        const y = from + Math.random() * (to - from);
        if (Math.random() < weight((y - bandTop) / bandHeight)) {
          s.x = Math.random() * rect.width;
          s.y = y;
          s.vx = (Math.random() - 0.5) * 0.3;
          s.vy = -(0.25 + Math.random() * 0.55);
          s.size = 0.5 + Math.random() * 1.4;
          s.max = 150 + Math.random() * 250;
          s.life = scattered ? Math.random() * s.max : 0;
          s.flick = Math.random() * 6;
          s.deep = Math.random() < DEEP_SHARE;
          s.wait = 0;
          return true;
        }
      }
      return false;
    };

    let frame = 0;
    let last = 0;
    let shown = false;

    const show = (on: boolean) => {
      if (on === shown) return;
      shown = on;
      canvas.classList.toggle(styles.on, on);
      if (!on) cx.clearRect(0, 0, canvas.width, canvas.height);
    };

    /** The page's lower half on screen, or null. */
    const band = (): DOMRect | null => {
      const rect = host.getBoundingClientRect();
      const top = rect.top + rect.height * FADE_TOP;
      return top < height && rect.bottom > 0 && rect.width > 0 ? rect : null;
    };

    const draw = (now: number) => {
      frame = 0;
      const rect = band();
      if (!rect || document.hidden || motion.matches) {
        show(false);
        return;
      }
      show(true);
      const dt = last ? Math.min(3, (now - last) / (1000 / 60)) : 1;
      last = now;

      while (sparks.length < count()) {
        const s = resting();
        if (spawn(s, rect, true)) s.wait = 0;
        sparks.push(s);
      }
      sparks.length = Math.min(sparks.length, count());

      const bandTop = rect.height * FADE_TOP;
      const fadeSpan = (rect.height - bandTop) * 0.4;
      cx.setTransform(k, 0, 0, k, 0, 0);
      cx.clearRect(0, 0, width, height);
      cx.save();
      cx.beginPath();
      cx.rect(rect.left, rect.top, rect.width, rect.height);
      cx.clip();
      cx.globalCompositeOperation = "lighter";
      for (const s of sparks) {
        if (s.wait > 0) {
          s.wait -= dt;
          if (s.wait <= 0 && !spawn(s, rect, false)) s.wait = 30;
          continue;
        }
        s.life += dt;
        s.x += (s.vx + Math.sin((s.life + s.flick * 40) / 45) * 0.2) * dt;
        s.y += s.vy * dt;
        const viewY = rect.top + s.y;
        if (s.life > s.max || s.y < bandTop || viewY < -40 || viewY > height + 40) {
          if (!spawn(s, rect, false)) s.wait = 30;
          continue;
        }
        const t = s.life / s.max;
        const lived = t < 0.1 ? t * 10 : 1 - t;
        const flicker = 0.55 + 0.45 * Math.sin(s.life / 5 + s.flick);
        // Gone by the middle of the page: fades in over the top 40% of the lower half.
        const rise = Math.min(1, (s.y - bandTop) / fadeSpan);
        const alpha = BRIGHTNESS * Math.max(0, lived) * flicker * rise * rise;
        if (alpha < 0.003) continue;
        const d = s.size * 5;
        cx.globalAlpha = Math.min(1, alpha);
        cx.drawImage(s.deep ? deep : hot, rect.left + s.x - d, viewY - d, d * 2, d * 2);
      }
      cx.restore();
      cx.globalAlpha = 1;
      frame = requestAnimationFrame(draw);
    };

    const kick = () => {
      if (!frame && !document.hidden && !motion.matches && band()) {
        last = 0;
        frame = requestAnimationFrame(draw);
      } else if (!band()) {
        show(false);
      }
    };
    const resize = () => {
      size();
      kick();
    };

    window.addEventListener("scroll", kick, { passive: true });
    window.addEventListener("resize", resize);
    document.addEventListener("visibilitychange", kick);
    motion.addEventListener("change", kick);
    kick();

    return () => {
      if (frame) cancelAnimationFrame(frame);
      window.removeEventListener("scroll", kick);
      window.removeEventListener("resize", resize);
      document.removeEventListener("visibilitychange", kick);
      motion.removeEventListener("change", kick);
      host.classList.remove("embersHost");
    };
  }, []);

  return <canvas ref={canvasRef} className={styles.embers} aria-hidden="true" />;
}
