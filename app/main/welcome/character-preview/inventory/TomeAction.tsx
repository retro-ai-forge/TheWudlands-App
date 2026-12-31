import { useContext, useState } from "react";
import tomeRules from "@/backend/data/tome-rules.json";
import { HoldButton } from "../soul/HoldButton";
import styles from "../CharacterTabs.module.css";
import { OpenHeroContext, type OpenHero } from "./ChipAction";
import { postJson } from "./moves";
import type { RawPlayerData } from "./types";

const HOLD_MS = 1000;
const DAY_MS = 24 * 60 * 60 * 1000;

export type TomeGroup = "body" | "soul";

/** What a tome of each group raises (backend/tomes.py). */
export const TOME_ATTRIBUTES: Record<TomeGroup, string> = {
  body: "Might, Agility, Endurance and Precision",
  soul: "Will, Insight, Lore and Presence",
};

/** The group and the points per attribute of a tome id, tome_soul_2; null for any other item. */
export function tomeOf(itemId: string): { group: TomeGroup; points: number } | null {
  const [, group, tier] = /^tome_(body|soul)_(\d)$/.exec(itemId) ?? [];
  if (!group) return null;
  const points = (tomeRules.pointsPerAttribute as Record<string, number>)[tier];
  return points ? { group: group as TomeGroup, points } : null;
}

/** When this hero can read a tome of the group again, null if now (the server decides). */
function nextReading(character: OpenHero["character"], group: TomeGroup): Date | null {
  const last = character.tomesRead?.[group];
  if (!last) return null;
  const due = new Date(Date.parse(last) + tomeRules.daysBetween * DAY_MS);
  return due.getTime() > Date.now() ? due : null;
}

/** Why this hero can't read the tome right now, null if they can. */
function closedReason({ character, storage }: OpenHero, group: TomeGroup): string | null {
  const [life, ...conditions] = character.vitalStatus;
  if (group === "body" && life === "dead") return "The dead turn no pages of the body. A Soul tome they can still read.";
  if (group === "soul" && conditions.includes("soulless")) return "There is no soul left to take it in. A Body tome still can be read.";
  const due = nextReading(character, group);
  if (due) {
    const date = due.toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
    return `The mind still holds the last ${group === "body" ? "Body" : "Soul"} tome. Again from ${date}.`;
  }
  if (!storage) return "There is no quiet on the road. A tome is read at home or at camp.";
  return null;
}

/**
 * In a tome's popup, at home, at camp or in a bag: what it gives and the button
 * to hold that reads it (docs/GAME-SYSTEMS.md "Loot items"): each attribute of
 * its group rises for good, one tome of each group a year.
 */
export function TomeAction({ itemId, onPending, onPlayerDataUpdated, onRead }: {
  /** The tome's id, tome_body_2. */
  itemId: string;
  onPending: (pending: boolean) => void;
  onPlayerDataUpdated?: (data: RawPlayerData) => void;
  onRead: () => void;
}) {
  const hero = useContext(OpenHeroContext);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const tome = tomeOf(itemId);
  if (!hero || !tome) return null;
  const { character } = hero;

  const read = async () => {
    setPending(true);
    onPending(true);
    setError(null);
    const result = await postJson(`/api/auth/me/characters/${character.id}/read-tome`, { itemId })
      .catch(() => ({ ok: false as const, detail: null }));
    setPending(false);
    onPending(false);
    if (!result.ok) {
      setError(typeof result.detail === "string" ? result.detail : "The tome could not be read.");
      return;
    }
    onPlayerDataUpdated?.(result.data);
    onRead();
  };

  const note = closedReason(hero, tome.group);
  return (
    <div className={styles.chipAction}>
      {note ?? (
        <>
          <span>
            Raises {character.firstName}&apos;s {TOME_ATTRIBUTES[tome.group]} by {tome.points} each, for good. The tome is
            used up, and the next {tome.group === "body" ? "Body" : "Soul"} tome can be read in a year.
          </span>
          <HoldButton ms={HOLD_MS} onHold={read} disabled={pending} className={styles.chipHold}>
            Hold to read it
          </HoldButton>
        </>
      )}
      {error && <span className={styles.itemPopupFlash} role="alert">{error}</span>}
    </div>
  );
}
