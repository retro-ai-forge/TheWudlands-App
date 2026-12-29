// What a rune's item card says beside its description: where it can be
// placed and which skill checks it helps with, read from the rune lists in
// backend/data/skill-checks.json (ARCHITECTURE.md "Runes"), so the card
// follows them when a skill moves. The recipe viewer writes the same two
// lines (public/craft/build-recipe-viewer.py).
import checks from "@/backend/data/skill-checks.json";

type RuneEntry = { id: string; name: string; skills: string[]; place?: number };

const GREAT = checks.runes as RuneEntry[];
const OTHERS = [...checks.generalRunes, ...checks.scratchedRunes] as RuneEntry[];

const RUNES = new Map<string, RuneEntry>([...GREAT, ...OTHERS].map((rune) => [rune.id, rune]));

/** A skill id as players read it: keep_mind -> keep mind. */
const skillLabel = (id: string) => id.replace(/_/g, " ");

/** The "Rune place" and "Helps with" lines of a rune family, none for any other item. */
export function runeLines(familyId: string | undefined): string[] {
  const rune = familyId ? RUNES.get(familyId) : undefined;
  if (!rune) return [];
  const place =
    rune.place != null
      ? `Rune place: ${rune.name}`
      : "Rune place: any";
  return [place, `Helps with: ${rune.skills.map(skillLabel).join(", ")}`];
}
