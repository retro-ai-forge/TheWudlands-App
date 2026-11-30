"use client";

import { useEffect, useRef, useState } from "react";
import styles from "./page.module.css";

// The tutorial and the story editor need a wide screen (strategy paper, Create).
// Under 950 px a tap opens a note instead: "Open this page on your PC", with
// Copy link and Back. The button carries a small "PC only" tag unless
// showTag is false (the editor button says what it opens on its own).
const MIN_WIDTH = 950;

export default function PcOnlyLink({
  href,
  what,
  newTab = false,
  showTag = true,
  className,
  children,
}: {
  href: string;
  /** What the button opens ("tutorial", "story editor"): named in the note. */
  what: string;
  newTab?: boolean;
  showTag?: boolean;
  className?: string;
  children: React.ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const backButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    backButton.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  const url = typeof window === "undefined" ? href : new URL(href, window.location.origin).toString();

  return (
    <>
      <a
        href={href}
        className={className}
        target={newTab ? "_blank" : undefined}
        rel={newTab ? "noopener noreferrer" : undefined}
        onClick={(e) => {
          if (window.innerWidth < MIN_WIDTH) {
            e.preventDefault();
            setCopied(false);
            setOpen(true);
          }
        }}
      >
        {children}
        {showTag && <> <span className={styles.pcTag}>PC only</span></>}
      </a>
      {open && (
        <div className={styles.pcOverlay} onClick={() => setOpen(false)}>
          <div className={styles.pcNote} role="dialog" aria-modal="true" aria-labelledby="pc-note-title" onClick={(e) => e.stopPropagation()}>
            <h2 id="pc-note-title" className={styles.pcNoteTitle}>Better on a computer</h2>
            <p className={styles.body}>
              The {what} needs a computer with a wide screen. Open this page on your PC.
            </p>
            <p className={styles.pcUrl}>{url}</p>
            <div className={styles.pcButtons}>
              <button
                type="button"
                className={styles.pcButton}
                onClick={async () => {
                  try {
                    await navigator.clipboard.writeText(url);
                    setCopied(true);
                  } catch {
                    setCopied(false);
                  }
                }}
              >
                {copied ? "Copied" : "Copy link"}
              </button>
              <button ref={backButton} type="button" className={styles.pcButton} onClick={() => setOpen(false)}>Back</button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
