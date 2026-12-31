// Names, icons and short texts for items, resources and blueprints.
import type { ReactNode } from "react";
import styles from "../CharacterTabs.module.css";
import burnHoursData from "../../../../../backend/data/light-source-burn-hours.json";
import type { ResourceTierInfo } from "./types";
import { BODY_ATTRIBUTES, SOUL_ATTRIBUTES } from "@/app/lib/characterOptions";

// Hours one unit of a light burns, by family and tier - the same file
// foraging burns light by (backend.foraging). "lantern" is the glass
// lantern; a lit lantern burns as long as the lower of its own and its
// oil's hours.
const BURN_HOURS = burnHoursData as unknown as Record<string, Record<string, number>>;

function hoursLabel(hours: number): string {
  return `${hours} ${hours === 1 ? "hour" : "hours"}`;
}

/** The item popup's burn line for a light or its fuel, or null. */
export function burnLine(familyId: string | undefined, tier: number | undefined): string | null {
  if (!familyId || tier == null) return null;
  const hoursOf = (key: string) => BURN_HOURS[key]?.[String(tier)];
  if (familyId === "candle" || familyId === "torch") {
    const hours = hoursOf(familyId);
    return hours ? `Burns: ${hoursLabel(hours)}` : null;
  }
  if (familyId === "oil") {
    const hours = hoursOf("oil");
    return hours ? `Burns: ${hoursLabel(hours)} in a lantern` : null;
  }
  if (familyId === "glass_lantern") {
    const hours = hoursOf("lantern");
    return hours ? `Oil burns: up to ${hoursLabel(hours)}` : null;
  }
  return null;
}

// Fallback for ids with no catalog name wired up (currently just Tools) -
// mechanically formats the id itself for reading. The "blueprint_" prefix
// is dropped since whichever list a blueprint id shows up in is already
// headed "Blueprints Known"/"Starter Blueprints Known".
export function formatResourceLabel(id: string): string {
  return id
    .replace(/^blueprint_/, "")
    .split("_")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

// Same "the headline already says Blueprint(s)" reasoning as
// formatResourceLabel's id-prefix strip, applied to a real catalog name
// (e.g. "Blueprint: Cotton Cloth" -> "Cotton Cloth").
export function stripBlueprintPrefix(name: string): string {
  return name.replace(/^Blueprint:\s*/, "");
}

/**
 * Empty-grid text for the "All" (A) filter of vault, home and camp. "All"
 * leaves out tools and raw/processed materials - they have their own 🔧 and
 * 🪨 buttons - so a storage holding only those would otherwise read as
 * empty. When something is hidden, point at the filter that shows it.
 */
export function allFilterEmptyLabel(emptyLabel: string, hasTools: boolean, hasResources: boolean, hasOtherHidden: boolean): string {
  if (hasTools && hasResources) return "Only tools and materials here - use 🔧 or 🪨 above to see them.";
  if (hasTools) return "Only tools here - use 🔧 above to see them.";
  if (hasResources) return "Only materials here - use 🪨 above to see them.";
  if (hasOtherHidden) return "Use the filters above to find all items.";
  return emptyLabel;
}

export function getKindIcon(kind: string): string {
  switch (kind) {
    case "tool":
      return "🔧";
    case "weapon":
      return "⚔️";
    case "armor":
      return "🥋";
    case "shield":
      return "🛡️";
    case "food":
      return "🍖";
    case "potion":
      return "🧪";
    case "adventuring_gear":
      return "🎒";
    case "essentials":
      return "📦";
    case "companion":
      return "🐾";
    case "mount":
      return "🐴";
    case "rune":
      return "🔮";
    case "tome":
      return "📖";
    case "loot":
      return "💰";
    default:
      return "";
  }
}

export function getTierIndicator(tier: number): ReactNode {
  if (tier < 1 || tier > 6) return null;
  return <img src={`/icons/t${tier}.png`} alt={`T${tier}`} className={styles.tierIcon} draggable={false} />;
}

// Reads the real category from /resource-catalog (fetched into
// resourceTierInfo) rather than guessing from the id string - a
// resource's actual raw/processed split lives in
// resources_catalog.py/processed_catalog.py, and hand-maintaining a
// pattern list here just means every new processed material (carcass
// among them) silently shows up misclassified until someone notices.
// Defaults to "raw" only in the brief window before the catalog fetch
// resolves, or if it fails.
export function isProcessedResource(id: string, tierInfo?: ResourceTierInfo): boolean {
  return tierInfo?.[id]?.category === "processed";
}

export function getResourceIcon(id: string, tierInfo?: ResourceTierInfo): string {
  return isProcessedResource(id, tierInfo) ? "⚒️" : "🪨";
}

// No dedicated hand icon asset exists - a plain emoji glyph fits the same
// convention every other icon in this file already uses (getKindIcon's
// ⚔️/🛡️/🥋, getTierIndicator's SVG tier icons), no image needed. No "Left"/"Right"
// text at all - the glyph alone flipped horizontally (scaleX(-1), matching
// BodyTab.tsx's own EquipSlotIcon mirroring) for "Right Hand" is what tells
// the two apart, read as a mirrored pair rather than two identical icons.
export function formatSlotLabel(slot: string): ReactNode {
  if (/\bHand\b/.test(slot)) {
    const isRight = slot.startsWith("Right");
    return <span style={isRight ? { display: "inline-block", transform: "scaleX(-1)" } : undefined}>✋</span>;
  }
  if (slot === "Hitch") return <span>⛓️</span>;
  return slot;
}

// Highest tier first, same ordering PackedItemsRow's own item tiles use.
export function sortResourceIds(balances: Record<string, number>, tierInfo: ResourceTierInfo): string[] {
  return Object.keys(balances)
    .filter((id) => (balances[id] ?? 0) > 0 && !!tierInfo[id])
    .sort((a, b) => (tierInfo[a]?.tier ?? 0) - (tierInfo[b]?.tier ?? 0));
}

const ATTRIBUTE_NAMES: Record<string, string> = Object.fromEntries(
  [...BODY_ATTRIBUTES, ...SOUL_ATTRIBUTES].map((a) => [a.id, a.name])
);

/** What a food is for (backend/food.py) - one line in the item popup. */
export function foodLine(kind: string, feeds?: string): string {
  const group = feeds === "soul" ? "Soul" : "Body";
  if (kind === "ration") return "Ration - provisions for an adventure, rarely used up";
  if (kind === "preserved") return `Preserved - feeds the ${group}, eat any time; used up after an adventure`;
  return `Fresh dish - feeds the ${group}, eaten when cooked (each dish once a day)`;
}

/** "Might +1, Will +1" from a meal's {attr: n}. */
export function healedText(healed: Record<string, number> | undefined): string {
  return Object.entries(healed ?? {})
    .map(([key, n]) => `${ATTRIBUTE_NAMES[key] ?? key} +${n}`)
    .join(", ");
}
