"use client";

import { useState } from "react";
import styles from "./page.module.css";

// A text a quest gives to paste into the editor (Quest 6's Start, Quest 20's test hero), copied
// with one click; shown below the button too, for reading or copying by hand.

export default function CopyText({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState<"yes" | "failed" | null>(null);
  return (
    <>
      <div className={styles.promptActions}>
        <button
          type="button"
          className={styles.copyPrompt}
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(text);
              setCopied("yes");
            } catch {
              setCopied("failed");
            }
          }}
        >
          {copied === "yes" ? "Copied" : label}
        </button>
        {copied === "failed" && (
          <span className={styles.promptNote}>Your browser didn&apos;t allow copying - select the text below instead.</span>
        )}
      </div>
      <pre className={styles.copyText}>{text}</pre>
    </>
  );
}
