// What a rune is and does, read from the rune lists in
// backend/data/skill-checks.json (ARCHITECTURE.md "Runes"), so the item card
// and the soul page follow them when a skill moves. The recipe viewer writes
// the card's two lines too (public/craft/build-recipe-viewer.py).
import checks from "@/backend/data/skill-checks.json";

type RuneEntry = { id: string; name: string; skills: string[]; place?: number };

/** Great runes fit one place of the soul, general and scratched ones any. */
export type RuneKind = "great" | "general" | "scratched";

const GREAT = checks.runes as RuneEntry[];

const RUNES = new Map<string, RuneEntry & { kind: RuneKind }>(
  (
    [
      ["great", GREAT],
      ["general", checks.generalRunes as RuneEntry[]],
      ["scratched", checks.scratchedRunes as RuneEntry[]],
    ] as const
  ).flatMap(([kind, runes]) => runes.map((rune) => [rune.id, { ...rune, kind }] as const)),
);

/** A skill id as players read it: keep_mind -> keep mind. */
const skillLabel = (id: string) => id.replace(/_/g, " ");

/** The skills a rune family helps with, as players read them. */
export const runeSkills = (familyId: string): string =>
  (RUNES.get(familyId)?.skills ?? []).map(skillLabel).join(", ");

/** The "Rune place" and "Helps with" lines of a rune family, none for any other item. */
export function runeLines(familyId: string | undefined): string[] {
  const rune = familyId ? RUNES.get(familyId) : undefined;
  if (!rune) return [];
  const place =
    rune.place != null
      ? `Rune place: ${rune.name}`
      : "Rune place: any";
  return [place, `Helps with: ${runeSkills(rune.id)}`];
}

/** A rune by its item id (rune_mind_3), undefined for anything else. */
export function runeOf(itemId: string) {
  const match = /^(rune_.+)_(\d+)$/.exec(itemId);
  const rune = match && RUNES.get(match[1]);
  return rune ? { ...rune, tier: Number(match[2]) } : undefined;
}

/** The great rune at home in a place of the soul. */
export const greatRuneOf = (place: number): RuneEntry => GREAT.find((rune) => rune.place === place)!;

/** How many lines hold a rune in `place`: those that reach another filled
 *  place, as they glow on the soul page. Two vines wound together are one line. */
export function runeConnections(place: number, filled: Set<number>): number {
  return checks.runeLines.filter((ends) => ends.includes(place) && ends.some((other) => other !== place && filled.has(other))).length;
}
