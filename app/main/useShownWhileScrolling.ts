"use client";

import { useEffect, useState } from "react";

// The version tag shows when a page opens and while the reader scrolls, and
// fades out this long after the last scroll, so it doesn't sit over the text.
const SHOW_MS = 3000;

/** True for SHOW_MS after the page opens, after every scroll, and after
 *  `restart` changes (e.g. when something to show has just arrived). */
export function useShownWhileScrolling(active = true, restart?: unknown): boolean {
  const [shown, setShown] = useState(true);

  useEffect(() => {
    if (!active) return;
    setShown(true);
    let timer = window.setTimeout(() => setShown(false), SHOW_MS);
    // Captured on the document: scroll doesn't bubble, and the game scrolls
    // inside its own panels, not the page.
    const onScroll = () => {
      setShown(true);
      window.clearTimeout(timer);
      timer = window.setTimeout(() => setShown(false), SHOW_MS);
    };
    document.addEventListener("scroll", onScroll, { capture: true, passive: true });
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("scroll", onScroll, { capture: true });
    };
  }, [active, restart]);

  return shown;
}
