"use client";

import { useEffect } from "react";
import { useSound } from "./SoundProvider";

// How long a loop takes to fade to silence before it pauses: whatever stops it (the
// sound switched off, another loop in its place, its screen left) never cuts it off
// mid-note.
const FADE_MS = 600;
const FADE_STEPS = 12;

function fadeOut(audio: HTMLAudioElement) {
  const from = audio.volume;
  let step = 0;
  const timer = setInterval(() => {
    step += 1;
    if (step >= FADE_STEPS) {
      clearInterval(timer);
      audio.pause();
      return;
    }
    audio.volume = from * (1 - step / FADE_STEPS);
  }, FADE_MS / FADE_STEPS);
}

const FIRST_TOUCH = ["pointerdown", "keydown"] as const;

/** A sound that loops while the component using it is shown and the game's sound is on
 *  (SoundProvider): home's campfire, the star map. A new `src` fades the old one out.
 *  A browser that won't play sound before the player has touched the page (a screen
 *  that opens by itself after a reload) starts it at the first touch or key. */
export function useAmbientLoop(src: string, volume = 1) {
  const { muted } = useSound();

  useEffect(() => {
    if (muted) return;
    const audio = new Audio(src);
    audio.loop = true;
    audio.volume = volume;
    let stopped = false;
    const onFirstTouch = () => {
      FIRST_TOUCH.forEach((name) => window.removeEventListener(name, onFirstTouch));
      audio.play().catch(() => {});
    };
    audio.play().catch(() => {
      if (!stopped) FIRST_TOUCH.forEach((name) => window.addEventListener(name, onFirstTouch));
    });
    return () => {
      stopped = true;
      FIRST_TOUCH.forEach((name) => window.removeEventListener(name, onFirstTouch));
      fadeOut(audio);
    };
  }, [src, volume, muted]);
}
