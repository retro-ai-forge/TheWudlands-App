"use client";

import { useEffect, useState } from "react";
import styles from "./page.module.css";

// The opening text for AI chats (public/downloads/wudlands-ai-prompt.txt; its
// example passes the story check, tests/test_ai_prompt.py), for the help quest:
// copied with one click or downloaded to attach to a chat. Loaded when shown,
// so the click itself copies: Safari refuses a copy that waits for the network.

export const AI_PROMPT_URL = "/downloads/wudlands-ai-prompt.txt";

export default function AiPromptCopy() {
  const [text, setText] = useState<string | null>(null);
  const [copied, setCopied] = useState<"yes" | "failed" | null>(null);

  useEffect(() => {
    let live = true;
    fetch(AI_PROMPT_URL)
      .then((r) => (r.ok ? r.text() : Promise.reject(new Error(String(r.status)))))
      .then((t) => live && setText(t))
      .catch(() => live && setText(null));
    return () => {
      live = false;
    };
  }, []);

  return (
    <div className={styles.promptActions}>
      <button
        type="button"
        className={styles.copyPrompt}
        disabled={text === null}
        onClick={async () => {
          if (text === null) return;
          try {
            await navigator.clipboard.writeText(text);
            setCopied("yes");
          } catch {
            setCopied("failed");
          }
        }}
      >
        {copied === "yes" ? "Copied" : "Copy the AI text"}
      </button>
      <a className={styles.inlineLink} href={AI_PROMPT_URL} download>
        Download it as a file
      </a>
      {copied === "failed" && (
        <span className={styles.promptNote}>Your browser didn&apos;t allow copying - download the file instead.</span>
      )}
    </div>
  );
}
