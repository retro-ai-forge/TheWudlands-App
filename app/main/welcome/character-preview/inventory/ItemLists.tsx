import styles from "../CharacterTabs.module.css";
import type { ResourceTierInfo, BlueprintTierInfo } from "./types";
import { formatResourceLabel, getTierIndicator, isProcessedResource, getResourceIcon, stripBlueprintPrefix, getKindIcon } from "./labels";

export function ResourceList({
  balances,
  emptyLabel,
  tierInfo,
}: {
  balances: Record<string, number>;
  emptyLabel: string;
  tierInfo?: ResourceTierInfo;
}) {
  const entries = Object.entries(balances).filter(([, qty]) => qty > 0);
  if (entries.length === 0) {
    return <p className={styles.inventoryEmpty}>{emptyLabel}</p>;
  }

  // Split into processed and raw, group each by family
  const groupByFamilyAndType = (items: Array<[string, number]>) => {
    const familyGroups: Record<string, Array<[string, number]>> = {};
    const highestTierByFamily: Record<string, number> = {};

    for (const [id, qty] of items) {
      const tierData = tierInfo?.[id];
      const tier = tierData?.tier ?? 0;
      const family = tierData?.family ?? id;

      if (!familyGroups[family]) familyGroups[family] = [];
      familyGroups[family].push([id, qty]);

      if (tier > (highestTierByFamily[family] ?? 0)) {
        highestTierByFamily[family] = tier;
      }
    }

    // Sort families by highest tier ascending
    const sortedFamilies = Object.keys(familyGroups).sort((a, b) => {
      const tierA = highestTierByFamily[a] ?? 0;
      const tierB = highestTierByFamily[b] ?? 0;
      if (tierA !== tierB) return tierA - tierB;
      return a.localeCompare(b);
    });

    return { familyGroups, highestTierByFamily, sortedFamilies };
  };

  // Separate processed and raw
  const processedItems = entries.filter(([id]) => isProcessedResource(id, tierInfo));
  const rawItems = entries.filter(([id]) => !isProcessedResource(id, tierInfo));

  const processedData = groupByFamilyAndType(processedItems);
  const rawData = groupByFamilyAndType(rawItems);

  const renderGroup = (familyGroups: Record<string, Array<[string, number]>>, highestTierByFamily: Record<string, number>, sortedFamilies: string[]) => {
    return (
      <table className={styles.inventoryTable}>
        <tbody>
          {sortedFamilies.flatMap((family) => {
            const familyItems = familyGroups[family].sort((a, b) => {
              const tierA = tierInfo?.[a[0]]?.tier ?? 0;
              const tierB = tierInfo?.[b[0]]?.tier ?? 0;
              return tierA - tierB;
            });

            return familyItems.map(([id, qty]) => {
              const icon = getResourceIcon(id, tierInfo);
              const tierData = tierInfo?.[id];
              const tier = tierData?.tier ?? 0;
              const isGreyed = tier > 0 && highestTierByFamily[family] > tier;
              return (
                <tr key={id}>
                  <td style={isGreyed ? { color: "#665b42" } : undefined}>{icon}</td>
                  <td><span className={styles.tierSymbol}>{getTierIndicator(tier)}</span></td>
                  <td style={isGreyed ? { color: "#665b42" } : undefined}>{tierData?.name ?? formatResourceLabel(id)}</td>
                  <td>{qty}</td>
                </tr>
              );
            });
          })}
        </tbody>
      </table>
    );
  };

  const hasProcessed = processedData.sortedFamilies.length > 0;
  const hasRaw = rawData.sortedFamilies.length > 0;

  return (
    <>
      {renderGroup(processedData.familyGroups, processedData.highestTierByFamily, processedData.sortedFamilies)}
      {hasProcessed && hasRaw && <div className={styles.resourceDivider} />}
      {renderGroup(rawData.familyGroups, rawData.highestTierByFamily, rawData.sortedFamilies)}
    </>
  );
}

export function IdList({
  ids,
  emptyLabel,
  tierInfo,
  sortByTier,
  textColor,
  fixedIcon,
  balances,
  quantityHiddenIds,
  lookupIds,
  dividerClassName,
}: {
  ids: string[];
  emptyLabel: string;
  /** When given, prefixes each entry with "T1: "/"T2: "/... tier numbers. */
  tierInfo?: BlueprintTierInfo;
  /** Sort by tier descending (highest first) - requires `tierInfo`. */
  sortByTier?: boolean;
  /** Optional text color for item labels. */
  textColor?: string;
  /** When given, used as every row's icon instead of looking one up from `tierInfo`'s kind - for lists (like Tools) that are homogeneous by construction. */
  fixedIcon?: string;
  /** When given, adds a quantity column (like ResourceList's) looked up per id - for stackable owned counts (e.g. Tools), unlike Blueprints which are just owned/not. */
  balances?: Record<string, number>;
  /** When given, these ids skip the quantity column entirely - for individually-tracked item instances (needsItemDefinition:true), which never stack, so a bare "1" reads as a strange, meaningless count rather than useful information. */
  quantityHiddenIds?: Set<string>;
  /** When given, row id -> the id `tierInfo` should actually be looked up by - for a list where each row is its own uniquely-keyed thing (e.g. one row per item instanceId) but several rows can share the same underlying catalog entry (itemId). Defaults to each row using its own id, as before. */
  lookupIds?: Record<string, string>;
  /** Divider style between the item/tool split (see below) - defaults to the gold .resourceDivider; Blueprints Known passes the blue .toolsResourceDivider to match its own blue text color. */
  dividerClassName?: string;
}) {
  if (ids.length === 0) return <p className={styles.inventoryEmpty}>{emptyLabel}</p>;

  // Find highest tier for each family, both to grey out lower tiers and to
  // order families themselves (highest-tier family first) - same ordering
  // ResourceList's groupByFamilyAndType uses, so a family's tiers (e.g.
  // Ash Loom then Pine Loom) stay grouped together rather than interleaved
  // with other families at the same tier.
  const highestTierByFamily: Record<string, number> = {};
  if (tierInfo) {
    for (const id of ids) {
      const info = tierInfo[lookupIds?.[id] ?? id];
      if (info) {
        const current = highestTierByFamily[info.familyId] ?? 0;
        highestTierByFamily[info.familyId] = Math.max(current, info.tier);
      }
    }
  }

  const familyOrder = Object.keys(highestTierByFamily).sort((a, b) => {
    const tierDiff = highestTierByFamily[b] - highestTierByFamily[a];
    return tierDiff !== 0 ? tierDiff : a.localeCompare(b);
  });
  const familyIndex: Record<string, number> = {};
  familyOrder.forEach((familyId, index) => { familyIndex[familyId] = index; });

  const sortedIds = sortByTier && tierInfo
    ? [...ids].sort((a, b) => {
        const infoA = tierInfo[lookupIds?.[a] ?? a];
        const infoB = tierInfo[lookupIds?.[b] ?? b];
        if (!infoA || !infoB) return 0;
        // Tools last
        const aIsTool = infoA.kind === "tool";
        const bIsTool = infoB.kind === "tool";
        if (aIsTool !== bIsTool) return aIsTool ? 1 : -1;
        // Group non-tools by kind (armor together, shield together, etc.)
        if (infoA.kind !== infoB.kind) return infoA.kind.localeCompare(infoB.kind);
        // Then group by family (highest-tier family first)
        const familyDiff = familyIndex[infoA.familyId] - familyIndex[infoB.familyId];
        if (familyDiff !== 0) return familyDiff;
        // Then by tier descending within the family (highest first)
        return infoB.tier - infoA.tier;
      })
    : ids;

  const renderRow = (id: string) => {
    const info = tierInfo?.[lookupIds?.[id] ?? id];
    const isGreyed = info && highestTierByFamily[info.familyId] > info.tier;
    const icon = fixedIcon ?? (info?.kind ? getKindIcon(info.kind) : "");
    const owned = balances?.[id] ?? 0;
    return (
      <tr key={id}>
        <td>{icon}</td>
        <td><span className={styles.tierSymbol}>{info?.tier ? getTierIndicator(info.tier) : null}</span></td>
        <td style={{
          textAlign: "left",
          color: "#d4c9a8",
          ...(isGreyed ? { color: "#665b42" } : {}),
          ...(textColor && !isGreyed ? { color: textColor } : {}),
        }}>
          {info?.name ? stripBlueprintPrefix(info.name) : formatResourceLabel(lookupIds?.[id] ?? id)}
        </td>
        {balances && (
          <td>{quantityHiddenIds?.has(id) ? "" : owned}</td>
        )}
      </tr>
    );
  };

  // Mixed lists (blueprints: items then tools) get split into two tables
  // with a divider, mirroring ResourceList's processed/raw split. A
  // homogeneous list (e.g. Tools, all one kind) just renders as one table.
  if (tierInfo) {
    const nonToolIds = sortedIds.filter((id) => tierInfo[lookupIds?.[id] ?? id]?.kind !== "tool");
    const toolIds = sortedIds.filter((id) => tierInfo[lookupIds?.[id] ?? id]?.kind === "tool");
    return (
      <>
        {nonToolIds.length > 0 && (
          <table className={styles.inventoryTable}><tbody>{nonToolIds.map(renderRow)}</tbody></table>
        )}
        {nonToolIds.length > 0 && toolIds.length > 0 && (
          <div className={dividerClassName ?? styles.resourceDivider} />
        )}
        {toolIds.length > 0 && (
          <table className={styles.inventoryTable}><tbody>{toolIds.map(renderRow)}</tbody></table>
        )}
      </>
    );
  }

  return (
    <table className={styles.inventoryTable}>
      <tbody>{sortedIds.map(renderRow)}</tbody>
    </table>
  );
}
