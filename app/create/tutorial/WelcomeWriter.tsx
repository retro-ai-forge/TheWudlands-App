"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import styles from "./page.module.css";

// The welcome on the quest page's wide layout (decided 2026-12-29): the intro and
// its picture (groupline.jpg) only show on the readable page, so on a wide screen a
// newcomer meets them here, once. Closing it is remembered in this browser; where
// the browser keeps nothing (private mode, blocked storage) it comes back next time.
const SEEN_KEY = "wud_tutorial_welcome_seen";

function seenBefore(): boolean {
  try {
    return window.localStorage.getItem(SEEN_KEY) === "1";
  } catch {
    return false;
  }
}

export default function WelcomeWriter() {
  // Shown only after mounting, so the server's page and the first render agree.
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!seenBefore()) setOpen(true);
  }, []);

  const close = useCallback(() => {
    try {
      window.localStorage.setItem(SEEN_KEY, "1");
    } catch {
      // Nothing kept: it shows again on the next visit.
    }
    setOpen(false);
  }, []);

  useEffect(() => {
    if (!open) return;
    button.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, close]);

  if (!open) return null;
  return (
    <div className={styles.welcomeOverlay} onClick={close}>
      <div
        className={styles.welcomeBox}
        role="dialog"
        aria-modal="true"
        aria-labelledby="welcome-writer-title"
        onClick={(e) => e.stopPropagation()}
      >
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src="/images/tutorial/groupline.jpg"
          alt="A party of adventurers setting out on the road"
          className={styles.welcomePicture}
        />
        <div className={styles.welcomeText}>
          <h2 id="welcome-writer-title" className={styles.welcomeTitle}>Welcome, dreamweaver</h2>
          <p>
            You have set foot on the road into the Wudlands. Here you learn to weave threads and tales in the real
            story editor, beside you on the left, one short quest at a time.
          </p>
          <p>
            Each quest you finish lights a star of its constellation and one in your own sky. At the end of the road
            your own story can join the Library, for other players to live.
          </p>
          <button ref={button} type="button" className={styles.welcomeButton} onClick={close}>
            [ Set out ]
          </button>
        </div>
      </div>
    </div>
  );
}
