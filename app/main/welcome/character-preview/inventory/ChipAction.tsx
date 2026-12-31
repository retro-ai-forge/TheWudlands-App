import { createContext, useContext, useEffect, useState } from "react";
import lootRules from "@/backend/data/loot-rules.json";
import type { SlotCharacterSummary } from "../../types";
import { HoldButton } from "../soul/HoldButton";
import styles from "../CharacterTabs.module.css";
import { postJson } from "./moves";
import type { RawPlayerData } from "./types";

/** How many chips of one station make a blueprint (backend/chips.py). */
export const CHIPS_PER_BLUEPRINT = lootRules.chipsPerBlueprint;
const TOP_TIER = 6;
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
 * The higher chips that fill up a set of `own` chips of tier `tier`, the lowest
 * first, as the server takes them (backend/chips.py chip_set), and the best
 * blueprint the higher chips at hand would make without it (0 for none).
 */
function fillUp(own: number, tier: number, heldOf: (tier: number) => number) {
  const higher: { tier: number; count: number }[] = [];
  let missing = Math.max(0, CHIPS_PER_BLUEPRINT - own);
  for (let t = tier + 1; t <= TOP_TIER && missing > 0; t++) {
    const count = Math.min(heldOf(t), missing);
    if (count > 0) higher.push({ tier: t, count });
    missing -= count;
  }
  let better = 0;
  for (let t = TOP_TIER, sum = 0; t > tier && !better; t--) {
    sum += heldOf(t);
    if (heldOf(t) > 0 && sum >= CHIPS_PER_BLUEPRINT) better = t;
  }
  return { higher, better };
}

/**
 * In a blueprint chip's popup, at home, at camp or in a bag: how many of the
 * five are at hand, and once they are, the button to hold that puts them
 * together into the blueprint (docs/GAME-SYSTEMS.md "Loot items"). Chips of a
 * higher tier fill up the set, with a warning that names them: they are used up
 * for the lower blueprint.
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
  const heldOf = (t: number) => ([storage, "backpack", "saddlepack", "cart"] as const)
    .reduce((sum, where) => sum + (where ? (character.gear.itemBalances[where]?.[`chip_${station}_${t}`] ?? 0) : 0), 0);
  const own = heldOf(Number(tier));
  const { higher, better } = fillUp(own, Number(tier), heldOf);
  const filled = higher.reduce((sum, { count }) => sum + count, 0);
  const atHand = own + filled;

  const join = async () => {
    setPending(true);
    onPending(true);
    setError(null);
    const result = await postJson(`/api/auth/me/characters/${character.id}/blueprints/join-chips`, {
      itemId,
      higher: Object.fromEntries(higher.map((chips) => [`chip_${station}_${chips.tier}`, chips.count])),
    })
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
      : !storageLoaded && own < CHIPS_PER_BLUEPRINT
        ? "Counting the chips…"
        : atHand < CHIPS_PER_BLUEPRINT
          ? `${atHand} of ${CHIPS_PER_BLUEPRINT} chips at ${storage} and in the bags. Chips of a higher tier count too.`
          : null);
  return (
    <div className={styles.chipAction}>
      {note ?? (
        <>
          <span>
            Uses up {CHIPS_PER_BLUEPRINT} chips. The tier {tier} blueprint is bound to {character.firstName}&apos;s soul for good.
          </span>
          {filled > 0 && (
            <span className={styles.itemPopupFlash}>
              Careful: only {own} of them {own === 1 ? "is" : "are"} tier {tier}. You also lose{" "}
              {higher.map((chips) => `${chips.count} of tier ${chips.tier}`).join(" and ")}, and the blueprint stays tier {tier}.
              {better > 0 && ` Your higher chips alone make the tier ${better} blueprint, which covers this one too.`}
            </span>
          )}
          <HoldButton ms={HOLD_MS} onHold={join} disabled={pending} className={styles.chipHold}>
            {filled > 0 ? "Hold to use them anyway" : "Hold to put them together"}
          </HoldButton>
        </>
      )}
      {error && <span className={styles.itemPopupFlash} role="alert">{error}</span>}
    </div>
  );
}
