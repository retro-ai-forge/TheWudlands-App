"use client";

import { useState } from "react";
import { cardButton } from "./OwnStoryLink";

type Raised = "trial" | "paid";

// One step at a time, never back (decided 2026-12-27).
const NEXT: Record<string, Raised> = { free: "trial", trial: "paid" };

// What the next price means for players, said before it is final.
const MEANING: Record<Raised, string> = {
  trial: "Each player gets one free run, then buys more once payments open.",
  paid: "Players buy every run once payments open.",
};

const text = { fontFamily: "'Courier New', Courier, monospace", fontSize: "0.8rem", color: "var(--c-text)" };

/**
 * Its writer raises their live story's price one step on its shelf card
 * (2026-12-27): free to trial, trial to paid, never back. The server writes
 * it into the story itself, the `$meta_access` line in StoryInit (backend
 * routes/reviews.py upgrade_live_access). Asked inline first, like the
 * review buttons.
 */
export function PriceUpgrade({
  storyId,
  title,
  access,
  onUpgraded,
}: {
  storyId: string;
  title: string;
  access?: string;
  onUpgraded: (access: Raised) => void;
}) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const next = access ? NEXT[access] : undefined;

  if (!next) return null;

  async function upgrade(to: Raised) {
    setBusy(true);
    setError(undefined);
    try {
      const res = await fetch(`/api/auth/me/twine-live/${encodeURIComponent(storyId)}/access`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ to }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : `Failed (${res.status})`);
      setAsking(false);
      onUpgraded(data.access === "paid" ? "paid" : "trial");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!asking) {
    return (
      <button type="button" style={cardButton("var(--c-accent)")} onClick={() => setAsking(true)}>
        Upgrade to {next}
      </button>
    );
  }
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
      <span style={text}>
        Upgrade &ldquo;{title}&rdquo; to {next}? {MEANING[next]} It never goes back.
      </span>
      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
        <button type="button" style={cardButton("var(--c-accent)")} disabled={busy} onClick={() => upgrade(next)}>
          {busy ? "Upgrading…" : `Upgrade to ${next}`}
        </button>
        <button type="button" style={cardButton("var(--c-muted)")} disabled={busy} onClick={() => setAsking(false)}>
          Cancel
        </button>
      </div>
      {error && <span style={{ ...text, color: "var(--c-danger)" }}>{error}</span>}
    </div>
  );
}
