"use client";

import { useEffect } from "react";
import { useSound } from "./SoundProvider";

// How long a loop takes to fade to silence before it stops: whatever stops it (the
// sound switched off, another loop in its place, its screen left) never cuts it off
// mid-note.
const FADE_SECONDS = 0.6;

const FIRST_TOUCH = ["pointerdown", "keydown"] as const;

// The page's one audio graph, made with the first loop. A loop's volume is a gain in it,
// not the audio element's own volume: iPhones and iPads ignore that one, and it can't go
// above 1.
let graph: AudioContext | undefined;

/** Plays `src` in a loop at `volume` (1 = the file's own level, above 1 louder) until the
 *  returned function fades it out. A browser that won't play sound before the player has
 *  touched the page (a screen that opens by itself after a reload) starts it at the first
 *  touch or key. */
function startLoop(src: string, volume: number): () => void {
  const audio = new Audio(src);
  audio.loop = true;
  // Only a browser older than 2021 has no graph: there the element's own volume.
  const context = typeof AudioContext === "undefined" ? undefined : (graph ??= new AudioContext());
  const source = context?.createMediaElementSource(audio);
  const gain = context?.createGain();
  if (context && source && gain) {
    gain.gain.value = volume;
    source.connect(gain).connect(context.destination);
  } else {
    audio.volume = Math.min(volume, 1);
  }

  let stopped = false;
  const play = () => {
    context?.resume().catch(() => {});
    return audio.play();
  };
  const onFirstTouch = () => {
    FIRST_TOUCH.forEach((name) => window.removeEventListener(name, onFirstTouch));
    play().catch(() => {});
  };
  const waitForTouch = () => {
    if (!stopped) FIRST_TOUCH.forEach((name) => window.addEventListener(name, onFirstTouch));
  };
  // Refused, or playing into a graph the browser keeps asleep: the first touch wakes both.
  play().then(() => {
    if (context && context.state !== "running") waitForTouch();
  }, waitForTouch);

  return () => {
    stopped = true;
    FIRST_TOUCH.forEach((name) => window.removeEventListener(name, onFirstTouch));
    if (!context || !source || !gain) {
      audio.pause();
      return;
    }
    const now = context.currentTime;
    gain.gain.cancelScheduledValues(now);
    gain.gain.setValueAtTime(gain.gain.value, now);
    gain.gain.linearRampToValueAtTime(0, now + FADE_SECONDS);
    window.setTimeout(() => {
      audio.pause();
      source.disconnect();
      gain.disconnect();
    }, FADE_SECONDS * 1000);
  };
}

/** A sound that loops while the component using it is shown and the game's sound is on
 *  (SoundProvider): home's campfire, the star map. A new `src` or `volume` fades the old
 *  one out. */
export function useAmbientLoop(src: string, volume = 1) {
  const { muted } = useSound();
  useEffect(() => (muted ? undefined : startLoop(src, volume)), [src, volume, muted]);
}
