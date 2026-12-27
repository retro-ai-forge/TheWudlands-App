import type { CSSProperties } from "react";

// The tools on a card's back (the press, and the writer's own live stories),
// dark under them: the states' colours read on the cloth of a story without a
// picture too.
export const toolsBox: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: "0.7rem",
  padding: "0.7rem",
  border: "1px dashed var(--c-muted)",
  background: "rgba(var(--c-bg-rgb), 0.7)",
  cursor: "auto",
};

// A button among a card's tools, in the look of the Library's review buttons.
export const cardButton = (accent: string): CSSProperties => ({
  alignSelf: "flex-start",
  background: "none",
  border: `1px solid ${accent}`,
  padding: "0.6rem 0.9rem",
  cursor: "pointer",
  fontFamily: "'Courier New', Courier, monospace",
  color: accent,
  textTransform: "uppercase",
  letterSpacing: "0.1em",
  fontSize: "0.7rem",
});

// A way into the story editor from a card.
export const editorLink: CSSProperties = {
  alignSelf: "flex-start",
  fontFamily: "'Courier New', Courier, monospace",
  color: "var(--c-muted)",
  fontSize: "0.8rem",
  letterSpacing: "0.08em",
  textTransform: "uppercase",
  textDecoration: "none",
};

/**
 * A writer's way back into their own story (2026-12-27), while it waits for
 * review or once it is live: the editor opens it, or brings back the
 * platform's version when it was deleted there (twinejs-integrated
 * src/routes/mine-load).
 */
export function OwnStoryLink({ storyId }: { storyId: string }) {
  return (
    <a
      href={`/twine/#/mine/${encodeURIComponent(storyId)}`}
      target="_blank"
      rel="noopener noreferrer"
      style={editorLink}
    >
      Open in editor ↗
    </a>
  );
}
