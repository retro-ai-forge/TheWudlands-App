// The ids in Creator Tools' Handbook (Handbook.tsx) that links point at: its six
// levels and their fold-outs. The Handbook used to sit on the quest page, so an
// old /create/tutorial#legend link is forwarded to /create/tools#legend
// (TutorialWorkspace). Kept apart so the quest page needn't load the Handbook.
export const HANDBOOK_ANCHORS: ReadonlySet<string> = new Set([
  "handbook",
  "level-1",
  "level-2",
  "level-3",
  "level-4",
  "level-5",
  "level-6",
  "world-history",
  "choices",
  "random-jumps",
  "text-and-pictures",
  "legend",
  "items",
  "pick-member",
  "skill-checks",
  "loot",
  "endings",
  "story-memory",
  "submit-check",
  "days-of-grace",
  "review",
]);
