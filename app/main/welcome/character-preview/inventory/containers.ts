// What a character's backpack, saddlepack and cart hold, and how much room
// things take in them.
import type { ItemInstance } from "../../types";
import type { BlueprintTierInfo } from "./types";

// Backpack/home stack sizes for raw vs processed materials (their families'
// stackSize in backend/data/item-inventory-properties.json - the same 40/20
// the "40" button above and RAW_RESOURCE_AMOUNTS' own comment already
// reference) - used to split a
// resource's owned quantity into one grid tile per backpack slot it
// actually occupies (see ItemGrid/ResourceTiles' own expandedResourceIds),
// the same principle an itemBalance's own per-family stackSize already
// gets (see ItemGrid's own expandedIds).
export const RAW_STACK_SIZE = 40;

export const PROCESSED_STACK_SIZE = 20;

const SLOT_COST_BY_SIZE: Record<string, number> = {
  tiny: 1, light: 1, medium: 2, heavy: 4, xLarge: 16,
};

export function stripStackSuffix(key: string): string {
  const hash = key.lastIndexOf("#");
  return hash === -1 ? key : key.slice(0, hash);
}

export function selectionWeight(
  selectedIds: Set<string>,
  tierInfo: BlueprintTierInfo,
  balances: Record<string, number>,
  lookupIds?: Record<string, string>,
): number {
  let total = 0;
  for (const raw of selectedIds) {
    if (raw.startsWith("res:")) {
      total += 1;
    } else {
      const id = stripStackSuffix(raw);
      const info = tierInfo[lookupIds?.[id] ?? id];
      const slotCost = SLOT_COST_BY_SIZE[info?.sizeClass ?? "tiny"] ?? 1;
      const isInstance = lookupIds?.[id] !== undefined;
      if (isInstance) {
        total += slotCost;
      } else {
        // A marked tile is the whole stack (the grids don't split stacks):
        // tiny items cost one slot per full stack, bigger ones per item.
        const stackSize = Math.max(1, info?.stackSize ?? 1);
        const qty = balances[id] ?? 0;
        const sizeClass = info?.sizeClass ?? "tiny";
        total += sizeClass === "tiny"
          ? Math.ceil(qty / stackSize) * slotCost
          : qty * slotCost;
      }
    }
  }
  return total;
}

/** What's actually packed into a character's backpack storage - flat
 * gear.itemBalances.backpack rows plus individually-tracked gear.items
 * instances at location:"backpack", combined the same way HomeView's own
 * homeCombined merges the "home" equivalents. Character-level (backpack
 * storage isn't tied to which specific backpack instance is worn - see
 * Character.gear's own docstring), so BodyTab (the worn backpack's own
 * popup) and HomeView (a home-located backpack's popup) both call this
 * the same way to feed ItemDetailPopup's packedItems/backpackSlotsUsed/
 * backpackCapacity props. Doesn't include tierInfo - each caller already
 * has its own independently-fetched item-catalog map to pair with this.
 * resourceBalances is the gear.itemBalances.backpack bucket (raw/
 * processed materials loaded from home or camp) - kept apart from
 * `balances` since resources use their own id space and tier lookup
 * (resourceTierInfo, not itemCatalogTierInfo) and their own tiles
 * (ResourceTiles). */
type ContainerContents = {
  ids: string[];
  balances: Record<string, number>;
  lookupIds: Record<string, string>;
  instanceQuality: Record<string, number | null>;
  resourceBalances: Record<string, number>;
};

type ContainerCharacterGear = {
  gear: {
    items: ItemInstance[];
    itemBalances: { backpack: Record<string, number>; saddlepack: Record<string, number>; cart: Record<string, number>; home: Record<string, number> };
  };
};

function computeContainerContents(
  character: ContainerCharacterGear,
  location: "backpack" | "saddlepack" | "cart"
): ContainerContents {
  const itemBalances = character.gear.itemBalances[location];
  const instances = character.gear.items.filter((instance) => instance.location === location);
  const lookupIds: Record<string, string> = {};
  const instanceRowBalances: Record<string, number> = {};
  const instanceQuality: Record<string, number | null> = {};
  for (const instance of instances) {
    lookupIds[instance.instanceId] = instance.itemId;
    instanceRowBalances[instance.instanceId] = 1;
    instanceQuality[instance.instanceId] = instance.quality;
  }
  const balances: Record<string, number> = { ...itemBalances, ...instanceRowBalances };
  const ids = Object.keys(balances).filter((id) => balances[id] > 0);
  return { ids, balances, lookupIds, instanceQuality, resourceBalances: character.gear.itemBalances[location] };
}

export function computeBackpackContents(character: ContainerCharacterGear): ContainerContents {
  return computeContainerContents(character, "backpack");
}

export function computeSaddlepackContents(character: ContainerCharacterGear): ContainerContents {
  return computeContainerContents(character, "saddlepack");
}

export function computeCartContents(character: ContainerCharacterGear): ContainerContents {
  return computeContainerContents(character, "cart");
}
