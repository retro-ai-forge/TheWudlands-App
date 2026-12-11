import { useCallback, useEffect, useMemo, useState } from "react";
import styles from "./CharacterTabs.module.css";
import type { SlotCharacterSummary, ItemInstance } from "../types";
import { getResourceCatalog, getToolCatalog, getItemCatalog } from "./catalogCache";
import type { BlueprintTierInfo, ResourceTierInfo, RawPlayerData } from "./inventory/types";
import { stripStackSuffix, selectionWeight } from "./inventory/containers";
import { allFilterEmptyLabel, getKindIcon, getTierIndicator } from "./inventory/labels";
import { ItemGrid } from "./inventory/ItemGrid";
import { HOME_ACTION_ICON } from "./inventory/ItemIcon";
import { postJson } from "./inventory/moves";

/** The Vault tab: the party's shared vault as one grid of item and resource
 * tiles, with a select mode for moving several of them home at once. */
export function VaultTab({
  character,
  playerResourceBalances,
  playerTools,
  playerItemBalances,
  playerItems,
  onPlayerDataUpdated,
}: {
  character: SlotCharacterSummary;
  playerResourceBalances: Record<string, number>;
  playerTools: Record<string, number>;
  /** Flat-count crafted goods in the player's shared vault (potions, food, misc trinkets - never equipped, never degrade). */
  playerItemBalances: Record<string, number>;
  /** Individually-tracked crafted items in the player's shared vault (weapons, armor, shields, ...), each its own instance with its own quality. */
  playerItems: ItemInstance[];
  /** Called with the fresh roster/vault/pool after a successful check-in/check-out transfer. */
  onPlayerDataUpdated?: (data: RawPlayerData) => void;
}) {
  // Resource tier info: id -> tier (for displaying tier indicators on resources)
  const [resourceTierInfo, setResourceTierInfo] = useState<ResourceTierInfo>({});

  // Tool tier info: id -> tier/family (for displaying tier indicators on tools)
  const [toolTierInfo, setToolTierInfo] = useState<BlueprintTierInfo>({});

  // Tier/family info for every concrete id belonging to an
  // item-inventory-properties.json family (all 118) - gives the Items grid
  // real tier/family sorting the same way blueprints/resources/tools
  // already get. Ammo (arrow/bolt/oil) crafts straight into itemBalances
  // like any other item now, so there's no separate resources-reclassifying
  // step needed here anymore.
  const [itemCatalogTierInfo, setItemCatalogTierInfo] = useState<BlueprintTierInfo>({});
  const [catalogsLoaded, setCatalogsLoaded] = useState(false);

  useEffect(() => {
    Promise.all([
      getResourceCatalog().then(setResourceTierInfo).catch(() => setResourceTierInfo({})),
      getToolCatalog().then(setToolTierInfo).catch(() => setToolTierInfo({})),
      getItemCatalog().then(setItemCatalogTierInfo).catch(() => setItemCatalogTierInfo({})),
    ]).then(() => setCatalogsLoaded(true));
  }, []);

  const mergedCatalogTierInfo = useMemo<BlueprintTierInfo>(
    () => ({ ...itemCatalogTierInfo, ...toolTierInfo }),
    [itemCatalogTierInfo, toolTierInfo]
  );

  // Top-level accordion within the Vault tab (Blueprints Known/this
  // character's own Crafting stock/the party's shared Tools/the party's
  // shared Resources) - any number can be open at once, toggled
  const [vaultKindFilter, setVaultKindFilter] = useState<string[]>([]);
  const [vaultTierFilter, setVaultTierFilter] = useState<number[]>([]);
  const [vaultSpecialFilter, setVaultSpecialFilter] = useState<"tools" | "resources" | null>(null);
  const toggleKindFilter = (kind: string) => {
    setVaultSpecialFilter(null);
    setVaultKindFilter((prev) =>
      prev.includes(kind) ? prev.filter((k) => k !== kind) : [...prev, kind]
    );
  };
  const toggleTierFilter = (tier: number) =>
    setVaultTierFilter((prev) =>
      prev.includes(tier) ? prev.filter((t) => t !== tier) : [...prev, tier]
    );
  const toggleSpecialFilter = (mode: "tools" | "resources") => {
    setVaultKindFilter([]);
    setVaultSpecialFilter((prev) => (prev === mode ? null : mode));
  };

  const [vaultSelectMode, setVaultSelectMode] = useState(false);
  const [vaultSelectedIds, setVaultSelectedIds] = useState<Set<string>>(new Set());
  const [vaultBatchBusy, setVaultBatchBusy] = useState(false);
  const [vaultConfirmDestroy, setVaultConfirmDestroy] = useState(false);

  const exitVaultSelectMode = useCallback(() => {
    setVaultSelectMode(false);
    setVaultSelectedIds(new Set());
  }, []);

  const toggleVaultSelectItem = useCallback((id: string) => {
    setVaultSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }, []);

  const enterVaultSelectMode = useCallback((id: string) => {
    setVaultSelectMode(true);
    setVaultSelectedIds(new Set([id]));
  }, []);

  const enterVaultSelectResource = useCallback((key: string) => {
    setVaultSelectMode(true);
    setVaultSelectedIds(new Set([`res:${key}`]));
  }, []);

  const toggleVaultSelectResource = useCallback((key: string) => {
    const resKey = `res:${key}`;
    setVaultSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(resKey)) next.delete(resKey);
      else next.add(resKey);
      return next;
    });
  }, []);

  // Crafted-item instances in the player's shared vault - one row PER
  // PHYSICAL INSTANCE, not aggregated by concrete id: each one has its own
  // quality and its own instanceId, so two Iron Battle Axes at different
  // wear levels are two separate rows, not one row with a count of 2.
  // instanceId is the row's own id (unique); lookupIds maps it back to the
  // concrete itemId for name/tier/kind lookups in tierInfo, which is keyed
  // by itemId, not instanceId.
  const { playerItemLookupIds, playerItemRowQuality, playerItemsCombined } = useMemo(() => {
    const lookupIds: Record<string, string> = {};
    const rowBalances: Record<string, number> = {};
    const rowQuality: Record<string, number | null> = {};
    for (const instance of playerItems) {
      lookupIds[instance.instanceId] = instance.itemId;
      rowBalances[instance.instanceId] = 1;
      rowQuality[instance.instanceId] = instance.quality;
    }
    const combined: Record<string, number> = { ...playerItemBalances, ...playerTools, ...rowBalances };
    return { playerItemLookupIds: lookupIds, playerItemRowQuality: rowQuality, playerItemsCombined: combined };
  }, [playerItems, playerItemBalances, playerTools]);

  // Whether this character currently has a physical backpack worn -
  // mirrors backend.items_catalog.has_backpack_available - also counts a
  // home-located backpack, not just a worn one (unequip_item's "home"
  // destination never empties its storage bucket, so it's still a real
  // place to add more into). Checked by familyId, not by "Back"/"Side" in
  // slotRef - bolt_girdle/quiver/ladder also list "Side" as one of their
  // OWN alternative equip_slots groups, so an equipped bolt_girdle sitting
  // in "Side" must not count as a backpack. "Move to backpack" only makes
  // sense with one available, so both the vault and character item popups
  // grey that button out otherwise instead of letting the click fail
  // server-side with "No backpack equipped".
  const hasBackpackEquipped = character.gear.items.some(
    (instance) => (instance.location === "body" || instance.location === "home") && instance.familyId === "backpack"
  );
  const hasSaddlepackEquipped = character.gear.items.some(
    (instance) => (instance.location === "body" || instance.location === "home") && instance.familyId === "saddlepack"
  );
  const hasMountEquipped = character.gear.items.some(
    (instance) => instance.location === "body" && instance.slotRef?.includes("Mount")
  );
  const hasCompanionEquipped = character.gear.items.some(
    (instance) => instance.location === "body" && instance.slotRef?.includes("Companion")
  );

  const hasCartInBodyOrHome = character.gear.items.some(
    (instance) => (instance.location === "body" || instance.location === "home") && instance.familyId === "cart"
  );

  const vaultSelectionHasDuplicateContainer = useMemo(() => {
    if (vaultSelectedIds.size === 0) return false;
    const existing: Record<string, boolean> = {
      backpack: hasBackpackEquipped,
      saddlepack: hasSaddlepackEquipped,
      cart: hasCartInBodyOrHome,
    };
    for (const id of vaultSelectedIds) {
      const baseId = stripStackSuffix(id);
      let fam: string | undefined;
      if (playerItemLookupIds[baseId] !== undefined) {
        fam = playerItems.find((i) => i.instanceId === baseId)?.familyId;
      } else {
        fam = mergedCatalogTierInfo[baseId]?.familyId;
      }
      if (fam && existing[fam]) return true;
    }
    return false;
  }, [vaultSelectedIds, playerItemLookupIds, playerItems, mergedCatalogTierInfo, hasBackpackEquipped, hasSaddlepackEquipped, hasCartInBodyOrHome]);


  const batchMoveVault = useCallback(
    async (destination: "backpack" | "saddlepack" | "cart" | "home") => {
      if (vaultBatchBusy || vaultSelectedIds.size === 0) return;
      setVaultBatchBusy(true);
      const instanceIds: string[] = [];
      const balanceTotals = new Map<string, number>();
      for (const raw of vaultSelectedIds) {
        const isRes = raw.startsWith("res:");
        const stripped = isRes ? raw.slice(4) : raw;
        const id = stripStackSuffix(stripped);
        if (isRes) {
          const qty = playerResourceBalances[id] ?? 0;
          if (qty > 0) balanceTotals.set(id, (balanceTotals.get(id) ?? 0) + qty);
        } else if (playerItemLookupIds[id] !== undefined) {
          if (!balanceTotals.has(id)) instanceIds.push(id);
        } else {
          // The grid shows a whole stack as ONE tile (skipItemStackSplit), so a
          // marked tile means all of it, not just one stack-size's worth.
          const itemsInTile = playerItemsCombined[id] ?? 0;
          if (itemsInTile > 0) balanceTotals.set(id, (balanceTotals.get(id) ?? 0) + itemsInTile);
        }
      }
      const balances = Array.from(balanceTotals, ([id, amount]) => ({ id, amount }));
      const r = await postJson(
        `/api/auth/me/characters/${character.id}/vault/bulk-move`,
        { destination, instanceIds, balances }
      );
      if (r.ok) onPlayerDataUpdated?.(r.data);
      setVaultBatchBusy(false);
      exitVaultSelectMode();
    },
    [vaultBatchBusy, vaultSelectedIds, playerItemLookupIds, playerItemsCombined, playerResourceBalances, character.id, onPlayerDataUpdated, exitVaultSelectMode]
  );

  const batchDestroyVault = useCallback(async () => {
    if (vaultBatchBusy || vaultSelectedIds.size === 0) return;
    setVaultBatchBusy(true);
    let lastResult: RawPlayerData | null = null;
    const instancesSeen = new Set<string>();
    const balanceTotals = new Map<string, number>();
    for (const raw of vaultSelectedIds) {
      const isRes = raw.startsWith("res:");
      const stripped = isRes ? raw.slice(4) : raw;
      const id = stripStackSuffix(stripped);
      if (isRes) {
        const qty = playerResourceBalances[id] ?? 0;
        if (qty > 0) balanceTotals.set(id, (balanceTotals.get(id) ?? 0) + qty);
      } else if (playerItemLookupIds[id] !== undefined) {
        instancesSeen.add(id);
      } else {
        // The grid shows a whole stack as ONE tile (skipItemStackSplit), so a
        // marked tile means all of it, not just one stack-size's worth.
        const itemsInTile = playerItemsCombined[id] ?? 0;
        if (itemsInTile > 0) balanceTotals.set(id, (balanceTotals.get(id) ?? 0) + itemsInTile);
      }
    }
    for (const id of instancesSeen) {
      const r = await postJson(`/api/auth/me/characters/${character.id}/items/${id}/destroy`);
      if (r.ok) lastResult = r.data;
    }
    for (const [id, amount] of balanceTotals) {
      const r = await postJson(
        `/api/auth/me/characters/${character.id}/item-balances/${id}/destroy`,
        { amount }
      );
      if (r.ok) lastResult = r.data;
    }
    if (lastResult) onPlayerDataUpdated?.(lastResult);
    setVaultBatchBusy(false);
    exitVaultSelectMode();
  }, [vaultBatchBusy, vaultSelectedIds, playerItemLookupIds, playerItemsCombined, playerResourceBalances, character.id, onPlayerDataUpdated, exitVaultSelectMode]);

  return (
    <div className={`${styles.panel} ${styles.panelNoScroll}`} onContextMenu={(e) => e.preventDefault()}>
      {!catalogsLoaded && (
        <p className={styles.inventoryEmpty}>Loading vault&hellip;</p>
      )}

      {catalogsLoaded && (() => {
        const allVaultIds = Object.keys(playerItemsCombined).filter((id) => playerItemsCombined[id] > 0);
        // "tool", "raw_resource", "processed" have dedicated special-filter buttons — exclude from kind chips
        const kindOrder = ["weapon", "armor", "shield", "food", "potion", "adventuring_gear", "essentials", "companion", "mount"];
        const _specialKinds = new Set(["tool", "raw_resource", "processed"]);
        const kindsInVault = new Set(
          allVaultIds
            .map((id) => mergedCatalogTierInfo[playerItemLookupIds[id] ?? id]?.kind)
            .filter((k): k is string => !!k && !_specialKinds.has(k))
        );
        const hasTools = allVaultIds.some((id) => mergedCatalogTierInfo[playerItemLookupIds[id] ?? id]?.kind === "tool");
        const hasResources = Object.values(playerResourceBalances).some((qty) => qty > 0);
        const hasKindFilter = vaultKindFilter.length > 0;
        const hasTierFilter = vaultTierFilter.length > 0;
        const allActive = !hasKindFilter && !hasTierFilter && !vaultSpecialFilter;
        const matchesKind = (info: BlueprintTierInfo[string] | undefined): boolean => {
          if (!info) return false;
          return !!(info.kind && vaultKindFilter.includes(info.kind));
        };
        const filteredIds = vaultSpecialFilter === "tools"
          ? allVaultIds.filter((id) => {
              const info = mergedCatalogTierInfo[playerItemLookupIds[id] ?? id];
              if (info?.kind !== "tool") return false;
              if (hasTierFilter && (!info.tier || !vaultTierFilter.includes(info.tier))) return false;
              return true;
            })
          : vaultSpecialFilter === "resources"
          ? []
          : allActive
          ? allVaultIds.filter((id) => {
              const kind = mergedCatalogTierInfo[playerItemLookupIds[id] ?? id]?.kind;
              return !kind || !_specialKinds.has(kind);
            })
          : allVaultIds.filter((id) => {
              const info = mergedCatalogTierInfo[playerItemLookupIds[id] ?? id];
              if (!hasKindFilter && !vaultSpecialFilter) {
                const kind = info?.kind;
                if (kind && _specialKinds.has(kind)) return false;
              }
              if (hasKindFilter && !matchesKind(info)) return false;
              if (hasTierFilter && (!info?.tier || !vaultTierFilter.includes(info.tier))) return false;
              return true;
            });
        const vaultResourceBalances = vaultSpecialFilter === "resources"
          ? (hasTierFilter
            ? Object.fromEntries(Object.entries(playerResourceBalances).filter(([id]) => {
                const t = resourceTierInfo[id]?.tier;
                return t !== undefined && vaultTierFilter.includes(t);
              }))
            : playerResourceBalances)
          : undefined;
        const vaultResourceTierInfo = vaultSpecialFilter === "resources" ? resourceTierInfo : undefined;
        return (
          <>
            {(allVaultIds.length > 0 || hasResources) && (
              vaultSelectMode ? (
                <div className={styles.selectionBar}>
                  <div className={styles.selectionBarActions}>
                    {!character.availability.inAdventure && (
                      <button
                        type="button"
                        className={styles.selectionBarBtn}
                        title="Move to home"
                        disabled={vaultBatchBusy || vaultSelectedIds.size === 0 || vaultSelectionHasDuplicateContainer}
                        onClick={() => batchMoveVault("home")}
                      >
                        <div className={styles.selectionBarIcon} style={{ backgroundImage: `url(${HOME_ACTION_ICON})` }} />
                      </button>
                    )}
                    <div className={styles.selectionBarGap} />
                    <button
                      type="button"
                      className={styles.selectionBarBtn}
                      title="Destroy selected"
                      disabled={vaultBatchBusy || vaultSelectedIds.size === 0}
                      onClick={() => setVaultConfirmDestroy(true)}
                    >
                      <div className={styles.selectionBarIcon} style={{ backgroundImage: `url(/images/character/campfire_lit.png)` }} />
                    </button>
                  </div>
                  <span className={styles.selectionBarWeight}>
                    W: {selectionWeight(vaultSelectedIds, mergedCatalogTierInfo, playerItemsCombined, playerItemLookupIds)}
                  </span>
                  <button
                    type="button"
                    className={`${styles.selectionBarBtn} ${styles.selectionBarClose}`}
                    title="Select all"
                    onClick={() => {
                      const all = new Set<string>();
                      for (const id of filteredIds) {
                        if ((playerItemsCombined[id] ?? 0) <= 0) continue;
                        const isInstance = playerItemLookupIds[id] !== undefined;
                        if (isInstance) {
                          all.add(id);
                        } else {
                          all.add(`${id}#0`);
                        }
                      }
                      if (vaultResourceBalances) {
                        for (const resId of Object.keys(vaultResourceBalances)) {
                          const qty = vaultResourceBalances[resId] ?? 0;
                          if (qty <= 0 || !resourceTierInfo[resId]) continue;
                          all.add(`res:${resId}#0`);
                        }
                      }
                      setVaultSelectedIds(all);
                    }}
                  >
                    A
                  </button>
                  <button
                    type="button"
                    className={`${styles.selectionBarBtn} ${styles.selectionBarClose}`}
                    title="Cancel selection"
                    onClick={exitVaultSelectMode}
                  >
                    &#x2715;
                  </button>
                </div>
              ) : (
                <div className={styles.vaultFilterBar}>
                  <div className={styles.vaultFilterGroup}>
                    <button
                      type="button"
                      className={`${styles.vaultFilterBtn} ${allActive ? styles.vaultFilterBtnActive : ""}`}
                      onClick={() => { setVaultKindFilter([]); setVaultTierFilter([]); setVaultSpecialFilter(null); }}
                      title="All"
                    >A</button>
                    {[1, 2, 3, 4, 5, 6].map((tier) => (
                      <button
                        key={`t${tier}`}
                        type="button"
                        className={`${styles.vaultFilterBtn} ${styles[`vaultFilterT${tier}` as keyof typeof styles] ?? ""} ${vaultTierFilter.includes(tier) ? styles.vaultFilterBtnActive : ""}`}
                        onClick={() => toggleTierFilter(tier)}
                        title={`Tier ${tier}`}
                      ><span>{getTierIndicator(tier)}</span></button>
                    ))}
                    <button
                      type="button"
                      className={`${styles.vaultFilterBtn} ${styles.vaultFilterBtnTools} ${vaultSpecialFilter === "tools" ? styles.vaultFilterBtnActive : ""}`}
                      onClick={() => toggleSpecialFilter("tools")}
                      title="Tools"
                      style={!hasTools ? { opacity: 0.3 } : undefined}
                    >🔧</button>
                    <button
                      type="button"
                      className={`${styles.vaultFilterBtn} ${styles.vaultFilterBtnResources} ${vaultSpecialFilter === "resources" ? styles.vaultFilterBtnActive : ""}`}
                      onClick={() => toggleSpecialFilter("resources")}
                      title="Resources"
                      style={!hasResources ? { opacity: 0.3 } : undefined}
                    >🪨</button>
                  </div>
                  {kindOrder.map((kind) => (
                    <button
                      key={kind}
                      type="button"
                      className={`${styles.vaultFilterBtn} ${vaultKindFilter.includes(kind) ? styles.vaultFilterBtnActive : ""}`}
                      onClick={() => toggleKindFilter(kind)}
                      title={kind.replace(/_/g, " ")}
                      style={!kindsInVault.has(kind) ? { opacity: 0.3 } : undefined}
                    >{getKindIcon(kind)}</button>
                  ))}
                </div>
              )
            )}
            {vaultConfirmDestroy && (
              <div className={styles.confirmDestroyOverlay} onClick={() => setVaultConfirmDestroy(false)}>
                <div className={styles.confirmDestroyCard} onClick={(e) => e.stopPropagation()}>
                  <p className={styles.confirmDestroyText}>
                    Destroy {vaultSelectedIds.size} selected?
                  </p>
                  <div className={styles.confirmDestroyButtons}>
                    <button
                      type="button"
                      className={styles.confirmDestroyCancel}
                      onClick={() => setVaultConfirmDestroy(false)}
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      className={styles.confirmDestroyConfirm}
                      onClick={() => { setVaultConfirmDestroy(false); batchDestroyVault(); }}
                    >
                      Destroy
                    </button>
                  </div>
                </div>
              </div>
            )}
            {vaultBatchBusy && (
              <div className={styles.batchLoadingOverlay}>
                <div className={styles.batchSpinner} />
              </div>
            )}
            <ItemGrid
              ids={filteredIds}
              emptyLabel={vaultSpecialFilter === "tools" ? "No tools owned." : vaultSpecialFilter === "resources" ? "No resources owned." : allActive ? allFilterEmptyLabel("Shared Vault empty.", hasTools, hasResources, allVaultIds.length > 0) : "No items match."}
              tierInfo={mergedCatalogTierInfo}
              balances={playerItemsCombined}
              lookupIds={playerItemLookupIds}
              instanceQuality={playerItemRowQuality}
              source="vault"
              hasBackpackEquipped={hasBackpackEquipped}
              hasSaddlepackEquipped={hasSaddlepackEquipped}
              hasMountEquipped={hasMountEquipped}
              hasCompanionEquipped={hasCompanionEquipped}
              hasCartEquipped={hasCartInBodyOrHome}
              inAdventure={character.availability.inAdventure}
              characterId={character.id}
              characterFirstName={character.firstName}
              cartSlotsUsed={character.gear.cartSlotsUsed}
              cartCapacity={character.gear.cartCapacity}
              onPlayerDataUpdated={onPlayerDataUpdated}
              selectMode={vaultSelectMode}
              selectBusy={vaultBatchBusy}
              selectedIds={vaultSelectedIds}
              onLongPressItem={enterVaultSelectMode}
              onToggleSelectItem={toggleVaultSelectItem}
              resourceBalances={vaultResourceBalances}
              resourceTierInfo={vaultResourceTierInfo}
              resourceUrlPrefix={(id) => `/api/auth/me/characters/${character.id}/item-balances/${id}`}
              resourceDestinations={character.availability.inAdventure ? [] : [
                { key: "home", icon: HOME_ACTION_ICON, label: "Home", endpoint: "vault-to-home" },
              ]}
              onLongPressResource={enterVaultSelectResource}
              onToggleSelectResource={toggleVaultSelectResource}
              skipResourceStackSplit
              skipItemStackSplit
            />
          </>
        );
      })()}
    </div>
  );
}
