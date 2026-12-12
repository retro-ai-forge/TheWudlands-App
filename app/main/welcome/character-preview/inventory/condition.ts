// Item condition (backend/item_condition.py): an instance's `quality` is a
// level 4..1 - new, used, damaged, broken - the same for every tier; below
// broken the item is gone. Stacked items have no condition (null).
export type QualityState = "new" | "used" | "damaged" | "broken";

const CONDITION_BY_LEVEL: Record<number, QualityState> = { 4: "new", 3: "used", 2: "damaged", 1: "broken" };

/** The condition of a stored quality level (4..1) - null for a stack (no quality). */
export function conditionOf(quality: number | null | undefined): QualityState | null {
  return quality == null ? null : CONDITION_BY_LEVEL[quality];
}

export const CONDITION_LABEL: Record<QualityState, string> = {
  new: "New",
  used: "Used",
  damaged: "Damaged",
  broken: "Broken",
};

/** Mounts and companions themselves (slot Mount / Companion) show the same four levels as health. */
export const HEALTH_LABEL: Record<QualityState, string> = {
  new: "Good",
  used: "Tired",
  damaged: "Exhausted",
  broken: "Dying",
};

const QUALITY_STATE_COLORS: Record<QualityState, string> = {
  new: "rgb(64, 158, 37)",
  used: "rgb(214, 178, 58)",
  damaged: "rgb(168, 29, 16)",
  broken: "rgb(168, 29, 16)",
};

/** The corner triangle's color for a condition (green, yellow, red, red). */
export function conditionColor(state: QualityState): string {
  return QUALITY_STATE_COLORS[state];
}
