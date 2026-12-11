// The catalog and player shapes the inventory views share.
import type { SlotCharacterSummary } from "../../types";

export type BlueprintTierInfo = Record<
  string,
  {
    tier: number;
    familyId: string;
    kind: string;
    name?: string;
    armorClass?: number | null;
    /** Per-tier art path (item-catalog only) - "" when this family/tier has no dedicated art yet. */
    icon?: string;
    /** Family-level stack size (item-catalog only) - 1 means never stacked, so the grid hides its owned-count badge. */
    stackSize?: number;
    /** Per-tier flavor text (item-catalog only) - "" when this family/tier has no dedicated text yet. */
    description?: string;
    /** Family-level backpack slot-cost bucket (item-catalog only), e.g. "tiny"/"light"/"medium". */
    sizeClass?: string;
    /** Family-level - alternative full slot-groups valid for one equip action (item-catalog only), e.g. [["Left Hand"],["Right Hand"]] for a sword or [["Left Hand","Right Hand"],["Mount"]] for a portable station. Non-empty only for needsItemDefinition:true families. */
    equipSlots?: string[][];
    /** Family-level (item-catalog only) - whether a move-to-backpack action applies at all. */
    backpackable?: boolean;
    /** Family-level (item-catalog only) - raw materials this family grants a foraging/gathering bonus for, e.g. ["ore","stone","crystal"] for a pickaxe. */
    gatheringBonuses?: string[];
    /** Per-tier (item-catalog only) - slot capacity of a backpack/saddlepack/cart tier, 0 for anything else. */
    capacitySlots?: number;
    /** Per-tier (item-catalog only) - mount/companion carry capacity (slot-weight limit), 0 otherwise. */
    carryCapacity?: number;
    /** Per-tier creature size (Medium/Heavy/Huge/Colossal) for mounts, empty otherwise. */
    size?: string;
    /** Food only (item-catalog): "ration" | "preserved" | "fresh" - see backend/food.py. */
    foodKind?: string;
    /** Food only (item-catalog): the group it heals, "body" | "soul" - empty for rations. */
    feeds?: string;
    /** Item-catalog only: condition-tracked (one instance per piece, has a condition), never a stacked count. */
    tracked?: boolean;
  }
>;

export type ResourceTierInfo = Record<
  string,
  { tier: number; family: string; category: "raw" | "processed"; name?: string; icon?: string; description?: string }
>;

// The raw shape returned by /me/characters and every check-in/check-out
// transfer endpoint (backend.players.Player.to_dict()) - enough to refresh
// the whole roster after a transfer. The vault is now per-character and
// lives inside each SlotCharacterSummary as character.vault.
export type RawPlayerData = {
  characters: SlotCharacterSummary[];
};
