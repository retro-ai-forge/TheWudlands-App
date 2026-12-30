import { createContext, useContext, useEffect, useState } from "react";
import lootRules from "@/backend/data/loot-rules.json";
import type { SlotCharacterSummary } from "../../types";
import { HoldButton } from "../soul/HoldButton";
import styles from "../CharacterTabs.module.css";
import { postJson } from "./moves";
import type { RawPlayerData } from "./types";

/** How many chips of one kind make a blueprint (backend/chips.py). */
export const CHIPS_PER_BLUEPRINT = lootRules.chipsPerBlueprint;
const HOLD_MS = 1000;

/** The hero whose page is open, for what an item popup asks about more than its own tile. */
export type OpenHero = {
  character: SlotCharacterSummary;
  /** Where chips are put together: home, the camp while resting, null on the road. */
  storage: "home" | "camp" | null;
  /** Whether that storage is in `character` yet: it loads once a view needs it. */
  storageLoaded: boolean;
  /** Asks for the storage while something on screen counts what is in it. */
  needStorage: (needed: boolean) => void;
};
export const OpenHeroContext = createContext<OpenHero | null>(null);

/** Why this hero can put no chips together right now, null if they can (the server decides, backend/chips.py). */
function closedReason({ character, storage }: OpenHero): string | null {
  const [life, ...conditions] = character.vitalStatus;
  if (life !== "alive") return "The dead learn nothing new.";
  if (conditions.includes("soulless")) return "There is no soul to bind a blueprint to. The chips wait until it returns.";
  if (!storage) return "Chips are put together at home or at camp.";
  return null;
}

/**
 * In a blueprint chip's popup, at home, at camp or in a bag: how many of the
 * five are at hand, and once they are, the button to hold that puts them
 * together into the blueprint (docs/GAME-SYSTEMS.md "Loot items").
 */
export function ChipAction({ itemId, onPending, onPlayerDataUpdated, onJoined }: {
  /** The chip's id, chip_anvil_3. */
  itemId: string;
  onPending: (pending: boolean) => void;
  onPlayerDataUpdated?: (data: RawPlayerData) => void;
  onJoined: () => void;
}) {
  const hero = useContext(OpenHeroContext);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const needStorage = hero?.needStorage;
  useEffect(() => {
    needStorage?.(true);
    return () => needStorage?.(false);
  }, [needStorage]);
  if (!hero) return null;

  const { character, storage, storageLoaded } = hero;
  const [, station, tier] = /^chip_(.+)_(\d)$/.exec(itemId) ?? [];
  const known = character.blueprints.some((id) => {
    const [, family, own] = /^blueprint_(.+)_(\d)$/.exec(id) ?? [];
    return family === station && Number(own) >= Number(tier);
  });
  const atHand = ([storage, "backpack", "saddlepack", "cart"] as const)
    .reduce((sum, where) => sum + (where ? (character.gear.itemBalances[where]?.[itemId] ?? 0) : 0), 0);

  const join = async () => {
    setPending(true);
    onPending(true);
    setError(null);
    const result = await postJson(`/api/auth/me/characters/${character.id}/blueprints/join-chips`, { itemId })
      .catch(() => ({ ok: false as const, detail: null }));
    setPending(false);
    onPending(false);
    if (!result.ok) {
      setError(typeof result.detail === "string" ? result.detail : "The chips could not be put together.");
      return;
    }
    onPlayerDataUpdated?.(result.data);
    onJoined();
  };

  const note = closedReason(hero)
    ?? (known
      ? `${character.firstName} already knows this blueprint, or a better one.`
      : !storageLoaded && atHand < CHIPS_PER_BLUEPRINT
        ? "Counting the chips…"
        : atHand < CHIPS_PER_BLUEPRINT
          ? `${atHand} of ${CHIPS_PER_BLUEPRINT} chips at ${storage} and in the bags.`
          : null);
  return (
    <div className={styles.chipAction}>
      {note ?? (
        <>
          <span>
            Uses up {CHIPS_PER_BLUEPRINT} of {atHand} chips. The blueprint is bound to {character.firstName}&apos;s soul for good.
          </span>
          <HoldButton ms={HOLD_MS} onHold={join} disabled={pending} className={styles.chipHold}>
            Hold to put them together
          </HoldButton>
        </>
      )}
      {error && <span className={styles.itemPopupFlash} role="alert">{error}</span>}
    </div>
  );
}
