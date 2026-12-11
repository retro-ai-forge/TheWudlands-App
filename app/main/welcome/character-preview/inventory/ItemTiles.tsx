import styles from "../CharacterTabs.module.css";
import type { ResourceTierInfo } from "./types";
import { RAW_STACK_SIZE, PROCESSED_STACK_SIZE } from "./containers";
import { formatResourceLabel, getTierIndicator, sortResourceIds } from "./labels";
import { ItemIcon } from "./ItemIcon";
import { type QualityState, conditionColor } from "./condition";

/** One .itemGridCell tile per owned resource id, for embedding alongside
 * (PackedItemsRow) or instead of (HomeView's own home-resources strip)
 * item tiles in the same horizontally-scrolling row. Resources have no
 * catalog icon (they're raw/processed materials, not items - see
 * ResourceList's own getResourceIcon, which falls back to a plain emoji
 * for the exact same reason), so each tile shows a short text label
 * instead of .itemGridImg - just the last word of the resource's own name
 * (e.g. "Oak Wood" -> "Wood"), since the tier badge already disambiguates
 * which tier within that family this is. Clicking a tile hands its id to
 * `onSelect`, which the caller uses to open a ResourcePopup. */
export function ResourceTiles({
  balances,
  tierInfo,
  onSelect,
}: {
  balances: Record<string, number>;
  tierInfo: ResourceTierInfo;
  /** `tileCap` is how many units the SPECIFIC tile clicked represents (see
   * ItemGrid's identical expandedResourceIds) - the caller opens its own
   * ResourcePopup scoped to that amount, not the family's full balance. */
  onSelect: (id: string, tileCap: number) => void;
}) {
  // Same "one tile per backpack slot actually occupied" split as
  // ItemGrid's own expandedResourceIds - see its comment for why stack
  // size comes from category (RAW_STACK_SIZE/PROCESSED_STACK_SIZE), not a
  // per-family field.
  const expandedResourceIds: { key: string; id: string; displayCount: number; tileCap: number }[] = [];
  for (const id of sortResourceIds(balances, tierInfo)) {
    const category = tierInfo[id]?.category;
    const stackSize = category === "raw" ? RAW_STACK_SIZE : PROCESSED_STACK_SIZE;
    let remaining = balances[id] ?? 0;
    let i = 0;
    while (remaining > 0) {
      const inThisStack = Math.min(stackSize, remaining);
      expandedResourceIds.push({ key: `${id}#${i}`, id, displayCount: inThisStack, tileCap: inThisStack });
      remaining -= inThisStack;
      i += 1;
    }
  }
  return (
    <>
      {expandedResourceIds.map(({ key, id, displayCount, tileCap }) => {
        const info = tierInfo[id];
        const fullName = info?.name ?? formatResourceLabel(id);
        const label = fullName.split(" ").pop() ?? fullName;
        return (
          <button
            key={key}
            type="button"
            className={styles.itemGridCell}
            title={fullName}
            onClick={() => onSelect(id, tileCap)}
            onContextMenu={(e) => e.preventDefault()}
          >
            {/* See ItemGrid's identical branch - most resource families
                fall back to a name-on-black tile, but a handful (oil,
                arrow, bolt) carry real icon art. */}
            {info?.icon ? (
              <ItemIcon icon={info.icon} alt={fullName} className={styles.itemGridImg} />
            ) : (
              <span className={styles.itemGridResourceLabel}>{label}</span>
            )}
            {!!info?.tier && (
              <span className={styles.itemGridTierBadge}>
                {getTierIndicator(info.tier)}
              </span>
            )}
            {displayCount > 1 && <span className={styles.itemGridCountBadge}>{displayCount}</span>}
          </button>
        );
      })}
    </>
  );
}

/** One display-only item tile (icon, tier badge, condition corner, broken
 * tint) - the same look as ItemGrid's tiles, for places outside the
 * inventory, e.g. lost equipment on a foraging result (optionally
 * clickable). `condition` is null for items without one. */
export function ItemTile({
  icon,
  name,
  tier,
  condition,
  onClick,
}: {
  icon?: string | null;
  name: string;
  tier?: number;
  condition: QualityState | null;
  /** Makes the tile a button, e.g. to open an info popup. */
  onClick?: () => void;
}) {
  const isDamaged = condition === "broken";
  const Tag = onClick ? "button" : "div";
  return (
    <Tag
      {...(onClick ? { type: "button" as const, onClick } : {})}
      className={isDamaged ? `${styles.itemGridCell} ${styles.itemGridCellDamaged}` : styles.itemGridCell}
      title={name}
    >
      <ItemIcon icon={icon} alt={name} className={styles.itemGridImg} />
      {!!tier && <span className={styles.itemGridTierBadge}>{getTierIndicator(tier)}</span>}
      {condition !== null && (
        <div className={styles.itemGridConditionCorner} style={{ backgroundColor: conditionColor(condition) }} />
      )}
    </Tag>
  );
}
