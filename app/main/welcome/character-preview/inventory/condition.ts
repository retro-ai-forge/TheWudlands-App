// Item condition (backend/item_condition.py): an instance's `quality` is a
// level 4..1 - new, used, damaged, broken - the same for every tier. Broken is
// broken for good (isWreck), except for a creature, which is gone only below
// it. Stacked items have no condition (null).
export type QualityState = "new" | "used" | "damaged" | "broken";

const CONDITION_BY_LEVEL: Record<number, QualityState> = { 4: "new", 3: "used", 2: "damaged", 1: "broken" };

/** The condition of a stored quality level (4..1) - null for a stack (no quality). */
export function conditionOf(quality: number | null | undefined): QualityState | null {
  return quality == null ? null : CONDITION_BY_LEVEL[quality];
}

/** What goes into these slots still works when broken: creatures
 * (item-conditions.json "brokenStillWorks", tests/test_broken_items.py). */
const STILL_WORKS_SLOTS = ["Mount", "Companion"];

/** What is said of a broken thing instead of its own description, by family or
 * kind (tool: the crafting stations), WRECK_DEFAULT for all others. */
const WRECK_TEXT: Record<string, string> = {
  weapon: "Its last fight broke it. It can't be wielded any more and helps with nothing: salvage is all it is good for.",
  armor: "Torn open where it mattered most. It can't be worn any more and helps with nothing: salvage is all it is good for.",
  shield: "Split by the last blow it stopped. It can't be carried into a fight any more and helps with nothing: salvage is all it is good for.",
  tool: "One job too many cracked it through. It can't be worked at any more and helps with nothing: salvage is all it is good for.",
  backpack: "Its seams gave way under the load. It can't be worn any more and holds nothing: salvage is all it is good for.",
  saddlepack: "Its straps tore on the road. It can't be strapped on any more and holds nothing: salvage is all it is good for.",
  cart: "Its axle snapped on the road. It can't be hitched any more and holds nothing: salvage is all it is good for.",
};
const WRECK_DEFAULT = "The road wore it out for good. It can't be used any more and helps with nothing: salvage is all it is good for.";

type Kinded = { kind: string; familyId: string; equipSlots?: string[][] };

/** A mount or companion itself, whose condition is its health - not its gear or charm. */
export function isCreature(info: Kinded | undefined): boolean {
  return !!info?.equipSlots?.some((group) => group.some((slot) => STILL_WORKS_SLOTS.includes(slot)));
}

/** The text of a broken thing that is only good for salvage, null for anything that still works. */
export function wreckText(info: Kinded | undefined, quality: number | null | undefined): string | null {
  if (!info || conditionOf(quality) !== "broken" || isCreature(info)) return null;
  return WRECK_TEXT[info.familyId] ?? WRECK_TEXT[info.kind] ?? WRECK_DEFAULT;
}

/** Broken for good: no slot, no help, no combat stats, only salvage (backend item_condition.is_wreck). */
export function isWreck(info: Kinded | undefined, quality: number | null | undefined): boolean {
  return wreckText(info, quality) !== null;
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
