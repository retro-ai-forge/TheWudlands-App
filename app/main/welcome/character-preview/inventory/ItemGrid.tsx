import { useCallback, useEffect, useRef, useState } from "react";
import styles from "../CharacterTabs.module.css";
import type { BlueprintTierInfo, ResourceTierInfo, RawPlayerData } from "./types";
import { RAW_STACK_SIZE, PROCESSED_STACK_SIZE } from "./containers";
import { formatResourceLabel, stripBlueprintPrefix, getTierIndicator, sortResourceIds } from "./labels";
import { ItemIcon } from "./ItemIcon";
import { ITEM_TILE_PX, SCROLLBAR_OVERLAP_PX, PACKED_ROW_GAP_PX, MIN_GRID_COLUMNS, GRID_PADDING_LEFT_PX } from "./tileLayout";
import { conditionOf, conditionColor } from "./condition";
import { type ResourcePopupDestination, ResourcePopup } from "./ResourcePopup";
import { ItemDetailPopup } from "./ItemDetailPopup";

/** The Party's Vault tab's Items view - a horizontally-scrollable row of
 * 100x100 icon tiles (tier badge upper-left, owned-count badge lower-
 * right) replacing the old name/tier/quantity table. No name column and
 * no New/Used/Broken condition label - the icon alone identifies the
 * item, and quality/condition isn't shown here anymore. */
export function ItemGrid({
  ids,
  emptyLabel,
  tierInfo,
  balances,
  lookupIds,
  instanceQuality,
  instanceLocations,
  nonMovableIds,
  source = "vault",
  hasBackpackEquipped,
  hasSaddlepackEquipped,
  hasMountEquipped = false,
  hasCompanionEquipped = false,
  hasCartEquipped = false,
  inAdventure = false,
  storageType = "home" as "home" | "camp",
  characterId,
  characterFirstName,
  onPlayerDataUpdated,
  reserveBottomPx = 0,
  hideScrollbar = false,
  packedItems,
  saddlepackPackedItems,
  cartPackedItems,
  backpackSlotsUsed,
  backpackCapacity,
  saddlepackSlotsUsed,
  saddlepackCapacity,
  cartSlotsUsed,
  cartCapacity,
  mountCarryWeightUsed,
  resourceBalances,
  resourceTierInfo,
  resourceDestinations,
  iconOverrides,
  selectMode,
  selectBusy,
  selectedIds,
  onLongPressItem,
  onToggleSelectItem,
  onLongPressResource,
  onToggleSelectResource,
  skipResourceStackSplit = false,
  skipItemStackSplit = false,
  resourceUrlPrefix,
}: {
  ids: string[];
  emptyLabel: string;
  tierInfo: BlueprintTierInfo;
  balances: Record<string, number>;
  /** When given, row id -> the id `tierInfo` should actually be looked up by - see IdList's identical prop. */
  lookupIds?: Record<string, string>;
  /** Row id (instanceId) -> that specific instance's current quality, for rows lookupIds resolves to a real item instance. */
  instanceQuality?: Record<string, number | null>;
  /** Row id (instanceId) -> "backpack" | "body" | "home" - source:"character" only, decides whether the popup offers Unequip or Equip(+Check-in-to-vault) ("backpack" and "home" both get the equip view - see check_in_item_instance/equip_item, which treat the two the same). Unused for source:"vault" (every pool row is location:"pool" by definition). */
  instanceLocations?: Record<string, "backpack" | "body" | "home" | "camp">;
  /** Row ids with no working move-to-backpack/equip path yet (ammo living in resources, not items/itemBalances) - the popup shows info only, no action buttons, for these. */
  nonMovableIds?: Set<string>;
  /** "vault" (default): rows live in the player's shared pool - the popup's move actions are equip-from-pool/move-to-backpack, salvage/destroy target the shared vault. "character": rows are this character's own backpack/body items or itemBalances - the popup's move actions are Unequip(-to-vault)/Move-to-backpack for a worn row, Equip/Check-in-to-vault for a backpacked one; salvage/destroy target this character's own holdings instead. */
  source?: "vault" | "character";
  /** Whether this character currently has a backpack worn - greys out the popup's "Move to backpack" button instead of letting the click fail server-side with "No backpack equipped". */
  hasBackpackEquipped: boolean;
  /** Whether this character's mount currently has a saddlepack worn - hides the popup's "Move to saddlepack" button entirely when false (see ItemDetailPopup's identical prop). */
  hasSaddlepackEquipped: boolean;
  hasMountEquipped?: boolean;
  hasCompanionEquipped?: boolean;
  hasCartEquipped?: boolean;
  /** source:"character" only - hides the popup's "Check in to vault" button while true, since there's no path back to the shared vault mid-adventure (see ItemDetailPopup's identical prop). */
  inAdventure?: boolean;
  storageType?: "home" | "camp";
  characterId: string;
  /** source:"vault" only - passed straight through to ItemDetailPopup's identical prop. */
  characterFirstName?: string;
  onPlayerDataUpdated?: (data: RawPlayerData) => void;
  /** Extra px subtracted off the fill-to-bottom height measurement below,
   * for a caller (HomeView's campfire) that reserves its own fixed-height
   * region below this grid instead of letting it fill all the way down to
   * the footer bar the way the plain Vault tab usage does. */
  reserveBottomPx?: number;
  /** Hides the scroll container's own horizontal scrollbar track (still
   * scrolls via drag/touch/trackpad, just no visible bar) - off by
   * default so the Vault tab's own usage is unaffected; HomeView opts in. */
  hideScrollbar?: boolean;
  /** source:"character" only - passed straight through to every tile's
   * own ItemDetailPopup (see its identical props) so a family:"backpack"
   * row - worn (BodyTab doesn't use ItemGrid) or sitting unequipped in
   * home (HomeView does) - can show what's packed inside/how full it is.
   * Character-level (see computeBackpackContents), so the SAME values
   * apply no matter which row/instance was actually clicked - HomeView
   * computes this once per render and hands it to every tile alike. */
  packedItems?: {
    ids: string[];
    tierInfo: BlueprintTierInfo;
    balances: Record<string, number>;
    lookupIds: Record<string, string>;
    instanceQuality: Record<string, number | null>;
    resourceBalances: Record<string, number>;
    resourceTierInfo: ResourceTierInfo;
  };
  saddlepackPackedItems?: {
    ids: string[];
    tierInfo: BlueprintTierInfo;
    balances: Record<string, number>;
    lookupIds: Record<string, string>;
    instanceQuality: Record<string, number | null>;
    resourceBalances: Record<string, number>;
    resourceTierInfo: ResourceTierInfo;
  };
  cartPackedItems?: {
    ids: string[];
    tierInfo: BlueprintTierInfo;
    balances: Record<string, number>;
    lookupIds: Record<string, string>;
    instanceQuality: Record<string, number | null>;
    resourceBalances: Record<string, number>;
    resourceTierInfo: ResourceTierInfo;
  };
  backpackSlotsUsed?: number;
  backpackCapacity?: number;
  saddlepackSlotsUsed?: number;
  saddlepackCapacity?: number;
  cartSlotsUsed?: number;
  cartCapacity?: number;
  mountCarryWeightUsed?: number;
  /** Raw/processed materials sitting loose at this same location (e.g.
   * HomeView's own gear.itemBalances.home) - rendered as their own tiles
   * (see ResourceTiles) INSIDE this same wrapping grid, alongside the
   * item/itemBalance tiles above, rather than in a separate horizontally-
   * scrolling row of their own (they used to get one - see HomeView's own
   * history - but that read as a second, disconnected section instead of
   * "everything sitting here", which is what this grid is for). Omitted
   * entirely (no tiles, no popup) for a caller with nothing of this kind
   * to show, e.g. the plain Vault tab's own ItemGrid usage. */
  resourceBalances?: Record<string, number>;
  resourceTierInfo?: ResourceTierInfo;
  /** Passed straight through to the ResourcePopup opened by clicking one of
   * this grid's own resource tiles - see ResourcePopup's identical prop
   * for why this varies by caller (a home resource can reach both backpack
   * and vault; a packed one only ever reaches one of the two). */
  resourceDestinations?: ResourcePopupDestination[];
  iconOverrides?: Record<string, string>;
  selectMode?: boolean;
  selectBusy?: boolean;
  selectedIds?: Set<string>;
  onLongPressItem?: (id: string) => void;
  onToggleSelectItem?: (id: string) => void;
  onLongPressResource?: (id: string) => void;
  onToggleSelectResource?: (id: string) => void;
  skipResourceStackSplit?: boolean;
  skipItemStackSplit?: boolean;
  resourceUrlPrefix?: (id: string) => string;
}) {
  // How tall the scroll container is allowed to be, measured against the
  // real remaining viewport space below it rather than a guessed vh
  // percentage - this is what lets the grid below (grid-template-rows:
  // repeat(auto-fill, 64px)) compute how many full rows actually fit
  // on screen right now. Re-measured on mount and on resize (a rotated
  // phone or a resized browser window changes how much space is left).
  const scrollRef = useRef<HTMLDivElement>(null);
  const [gridHeight, setGridHeight] = useState<number>(ITEM_TILE_PX);
  const [gridWidth, setGridWidth] = useState<number>(0);
  useEffect(() => {
    const measure = () => {
      const el = scrollRef.current;
      if (!el || el.offsetParent === null) return;
      const footer = document.querySelector('[data-role="character-preview-topbar"]');
      const footerHeight = footer ? footer.getBoundingClientRect().height : 0;
      const available =
        window.innerHeight - el.getBoundingClientRect().top - footerHeight - 16 + SCROLLBAR_OVERLAP_PX - reserveBottomPx;
      setGridHeight(Math.max(ITEM_TILE_PX, available));
      setGridWidth(el.clientWidth);
    };
    // Defer the initial measure to the next animation frame so that any
    // parent-level scroll-to-top effects (CharacterPreview scrolls the wizard
    // back to 0 when switching tabs) finish before we read getBoundingClientRect.
    // React flushes child effects before parent effects, so calling measure()
    // synchronously here would read a stale scroll offset and produce a tiny
    // available height, collapsing the grid to a single row.
    const rafId = requestAnimationFrame(measure);
    window.addEventListener("resize", measure);
    const el = scrollRef.current;
    let ro: ResizeObserver | undefined;
    if (el) {
      ro = new ResizeObserver(measure);
      ro.observe(el);
      if (el.parentElement) ro.observe(el.parentElement);
    }
    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("resize", measure);
      ro?.disconnect();
    };
  }, [reserveBottomPx]);

  // The clicked tile's own row id (not its lookupIds-resolved concrete id -
  // the detail popup needs the SAME id back to re-read `balances`/`name`
  // for whichever exact row was clicked).
  const [selectedId, setSelectedId] = useState<string | null>(null);
  // How many units the SPECIFIC tile just clicked represents (see
  // expandedIds below) - a family split across several tiles (18 oil at
  // stackSize 10 is a "10" tile and an "8" tile) now opens the popup
  // scoped to just that one tile's own amount, not the family's full
  // total, so "Owned: X" and every quantity button/move-all in there only
  // ever act on what's actually sitting in the slot the player clicked.
  const [selectedTileCap, setSelectedTileCap] = useState<number>(0);
  // Same idea, for a resource tile (see below) - a separate id/popup since
  // a resource opens ResourcePopup, not ItemDetailPopup.
  const [selectedResourceId, setSelectedResourceId] = useState<string | null>(null);
  // Same idea as selectedTileCap above, for a resource tile.
  const [selectedResourceTileCap, setSelectedResourceTileCap] = useState<number>(0);

  const longPressTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const longPressFiredRef = useRef(false);
  const longPressStartPos = useRef<{ x: number; y: number } | null>(null);

  const cancelLongPress = useCallback(() => {
    if (longPressTimerRef.current) {
      clearTimeout(longPressTimerRef.current);
      longPressTimerRef.current = null;
    }
  }, []);

  const startLongPress = useCallback(
    (id: string, isResource: boolean, e: React.PointerEvent) => {
      longPressFiredRef.current = false;
      if (selectMode) return;
      longPressStartPos.current = { x: e.clientX, y: e.clientY };
      longPressTimerRef.current = setTimeout(() => {
        longPressFiredRef.current = true;
        longPressTimerRef.current = null;
        if (isResource) onLongPressResource?.(id);
        else onLongPressItem?.(id);
      }, 500);
    },
    [selectMode, onLongPressItem, onLongPressResource]
  );

  const handlePointerMove = useCallback(
    (e: React.PointerEvent) => {
      if (!longPressStartPos.current || !longPressTimerRef.current) return;
      const dx = e.clientX - longPressStartPos.current.x;
      const dy = e.clientY - longPressStartPos.current.y;
      if (dx * dx + dy * dy > 100) cancelLongPress();
    },
    [cancelLongPress]
  );

  const resourceIds = resourceBalances && resourceTierInfo ? sortResourceIds(resourceBalances, resourceTierInfo) : [];

  // Do NOT early-return here — scrollRef must always be in the DOM so the
  // measure effect can read getBoundingClientRect() before items arrive.
  // The empty label renders inside the container instead.

  // Same "one tile per backpack slot actually occupied" split as
  // expandedIds above, for raw/processed resources - stack size comes
  // from the family's own category (RAW_STACK_SIZE/PROCESSED_STACK_SIZE),
  // not a per-family field the way itemBalances has one, since every raw
  // family shares one stack size and every processed family shares the
  // other (see backend.items_catalog).
  const expandedResourceIds: { key: string; id: string; displayCount: number; tileCap: number }[] = [];
  for (const id of resourceIds) {
    const qty = resourceBalances?.[id] ?? 0;
    if (skipResourceStackSplit) {
      expandedResourceIds.push({ key: `${id}#0`, id, displayCount: qty, tileCap: qty });
    } else {
      const category = resourceTierInfo?.[id]?.category;
      const stackSize = category === "raw" ? RAW_STACK_SIZE : PROCESSED_STACK_SIZE;
      let remaining = qty;
      let i = 0;
      while (remaining > 0) {
        const inThisStack = Math.min(stackSize, remaining);
        expandedResourceIds.push({ key: `${id}#${i}`, id, displayCount: inThisStack, tileCap: inThisStack });
        remaining -= inThisStack;
        i += 1;
      }
    }
  }

  const idsExcludingResources = resourceTierInfo ? ids.filter((id) => !resourceTierInfo[lookupIds?.[id] ?? id]) : ids;
  const kindSortOrder: Record<string, number> = {
    weapon: 0, armor: 1, shield: 2, tool: 3, food: 4,
    potion: 5, adventuring_gear: 6, essentials: 7, companion: 8, mount: 9,
  };
  const sortedIds = [...idsExcludingResources].sort((a, b) => {
    const infoA = tierInfo[lookupIds?.[a] ?? a];
    const infoB = tierInfo[lookupIds?.[b] ?? b];
    const tierDiff = (infoA?.tier ?? 0) - (infoB?.tier ?? 0);
    if (tierDiff !== 0) return tierDiff;
    const kindA = kindSortOrder[infoA?.kind ?? ""] ?? 99;
    const kindB = kindSortOrder[infoB?.kind ?? ""] ?? 99;
    if (kindA !== kindB) return kindA - kindB;
    const acA = infoA?.armorClass ?? 0;
    const acB = infoB?.armorClass ?? 0;
    if (acA !== acB) return acA - acB;
    return (infoA?.familyId ?? "").localeCompare(infoB?.familyId ?? "");
  });

  // A flat itemBalance row is split into one grid tile PER BACKPACK SLOT
  // it actually occupies (see backend.items_catalog.backpack_slots_used's
  // own ceil(qty/stackSize) math) instead of one shared tile for the whole
  // balance - a family with no real stack (stackSize <= 1 - whetstone,
  // bedroll, crowbar, ...) gets one tile per owned unit, no count badge on
  // any of them (each already reads as exactly one); a family that DOES
  // batch (stackSize > 1 - oil, arrows, potions, ...) gets ceil(owned /
  // stackSize) tiles, each capped at stackSize and showing ITS OWN count,
  // not the family's full total - 18 oil at stackSize 10 is 2 tiles (10,
  // then 8), matching the 2 backpack slots it actually uses, not 1 tile
  // claiming "18" the way a single slot never could. A real item instance
  // (lookupIds resolves) is already its own row, one tile each, untouched
  // by this. The synthetic per-tile `key` is ONLY for React's own list
  // identity - every other use below (click, tierInfo lookups) still
  // reads the real `id`, so every tile of the same family opens the exact
  // same popup showing the whole family's balance the way it used to,
  // NOT anymore now that selectedTileCap exists (see below) - `id` is
  // still what tierInfo/name/icon are looked up by, but the popup's own
  // "owned" quantity is now this specific tile's own `tileCap`, not the
  // family's raw total. `displayCount` (null for an instance or a
  // stackSize<=1 unit tile) is what the count badge actually shows;
  // `tileCap` (always a real number - 1 for those same null-badge cases)
  // is what clicking this exact tile scopes the popup to.
  const expandedIds: { key: string; id: string; displayCount: number | null; tileCap: number }[] = [];
  for (const id of sortedIds) {
    const info = tierInfo[lookupIds?.[id] ?? id];
    const isInstance = lookupIds?.[id] !== undefined;
    const stackSize = info?.stackSize ?? 1;
    const owned = balances[id] ?? 0;
    if (isInstance) {
      expandedIds.push({ key: id, id, displayCount: null, tileCap: 1 });
    } else if (skipItemStackSplit) {
      expandedIds.push({ key: `${id}#0`, id, displayCount: owned > 1 ? owned : null, tileCap: owned });
    } else if (stackSize <= 1) {
      const cap = Math.min(owned, 500);
      for (let i = 0; i < cap; i++) {
        expandedIds.push({ key: `${id}#${i}`, id, displayCount: null, tileCap: 1 });
      }
    } else {
      let remaining = owned;
      let i = 0;
      while (remaining > 0 && i < 500) {
        const inThisStack = Math.min(stackSize, remaining);
        expandedIds.push({ key: `${id}#${i}`, id, displayCount: inThisStack, tileCap: inThisStack });
        remaining -= inThisStack;
        i += 1;
      }
    }
  }

  let scrollClass = hideScrollbar ? `${styles.itemGridScroll} ${styles.itemGridScrollNoBar}` : styles.itemGridScroll;
  if (selectBusy) scrollClass += ` ${styles.itemGridScrollBusy}`;

  // Fill row by row - as many columns as fit the width, never fewer than
  // MIN_GRID_COLUMNS - while every tile still fits in the rows on screen;
  // only once they don't, switch to columns (top to bottom) that scroll
  // sideways. The scrollbar slack below the last row doesn't count here.
  const tileCount = expandedIds.length + expandedResourceIds.length;
  const tileStep = ITEM_TILE_PX + PACKED_ROW_GAP_PX;
  const rowsOnScreen = Math.max(1, Math.floor((gridHeight - SCROLLBAR_OVERLAP_PX + PACKED_ROW_GAP_PX) / tileStep));
  const columnsOnScreen = Math.max(
    MIN_GRID_COLUMNS,
    Math.floor((gridWidth - GRID_PADDING_LEFT_PX + PACKED_ROW_GAP_PX) / tileStep),
  );
  const fillRows = tileCount <= rowsOnScreen * columnsOnScreen;

  return (
    <div
      ref={scrollRef}
      className={scrollClass}
      style={{ height: gridHeight }}
    >
      {expandedIds.length === 0 && expandedResourceIds.length === 0 ? (
        <p className={styles.inventoryEmpty}>{emptyLabel}</p>
      ) : null}
      <div
        className={fillRows ? styles.itemGridRow : styles.itemGrid}
        style={fillRows ? { gridTemplateColumns: `repeat(${columnsOnScreen}, ${ITEM_TILE_PX}px)` } : undefined}
      >
        {expandedIds.map(({ key, id, displayCount, tileCap }) => {
          const info = tierInfo[lookupIds?.[id] ?? id];
          const name = info?.name ? stripBlueprintPrefix(info.name) : formatResourceLabel(lookupIds?.[id] ?? id);
          // Only a real item instance has a condition - a stackable balance
          // row gets no corner at all. A broken one also gets the red tile.
          const cond = lookupIds?.[id] !== undefined ? conditionOf(instanceQuality?.[id]) : null;
          const isDamaged = cond === "broken";
          const isSelected = selectMode && selectedIds?.has(key);
          let cellClass = styles.itemGridCell;
          if (isDamaged) cellClass += ` ${styles.itemGridCellDamaged}`;
          if (isSelected) cellClass += ` ${styles.itemGridCellSelected}`;
          return (
            <button
              key={key}
              type="button"
              className={cellClass}
              title={name}
              onClick={() => {
                if (longPressFiredRef.current) { longPressFiredRef.current = false; return; }
                if (selectMode) { onToggleSelectItem?.(key); return; }
                setSelectedId(id);
                setSelectedTileCap(tileCap);
              }}
              onPointerDown={(e) => startLongPress(key, false, e)}
              onPointerUp={cancelLongPress}
              onPointerCancel={cancelLongPress}
              onPointerLeave={cancelLongPress}
              onPointerMove={handlePointerMove}
              onContextMenu={(e) => e.preventDefault()}
            >
              <ItemIcon icon={iconOverrides?.[lookupIds?.[id] ?? id] ?? info?.icon} alt={name} className={styles.itemGridImg} />
              {!!info?.tier && (
                <span className={styles.itemGridTierBadge}>
                  {getTierIndicator(info.tier)}
                </span>
              )}
              {displayCount !== null && displayCount > 1 && <span className={styles.itemGridCountBadge}>{displayCount}</span>}
              {isSelected && <span className={styles.itemGridCheckmark}>&#x2713;</span>}
              {cond !== null && (
                <div
                  className={styles.itemGridConditionCorner}
                  style={{ backgroundColor: conditionColor(cond) }}
                />
              )}
            </button>
          );
        })}
        {expandedResourceIds.map(({ key, id, displayCount, tileCap }) => {
          const info = resourceTierInfo?.[id];
          const fullName = info?.name ?? formatResourceLabel(id);
          const label = fullName.split(" ").pop() ?? fullName;
          const resKey = `res:${key}`;
          const isResSelected = selectMode && selectedIds?.has(resKey);
          return (
            <button
              key={key}
              type="button"
              className={`${styles.itemGridCell}${isResSelected ? ` ${styles.itemGridCellSelected}` : ""}`}
              title={fullName}
              onClick={() => {
                if (longPressFiredRef.current) { longPressFiredRef.current = false; return; }
                if (selectMode) { onToggleSelectResource?.(key); return; }
                setSelectedResourceId(id);
                setSelectedResourceTileCap(tileCap);
              }}
              onPointerDown={(e) => startLongPress(key, true, e)}
              onPointerUp={cancelLongPress}
              onPointerCancel={cancelLongPress}
              onPointerLeave={cancelLongPress}
              onPointerMove={handlePointerMove}
              onContextMenu={(e) => e.preventDefault()}
            >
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
              {isResSelected && <span className={styles.itemGridCheckmark}>&#x2713;</span>}
            </button>
          );
        })}
      </div>
      {selectedResourceId && resourceTierInfo && (
        <ResourcePopup
          resourceId={selectedResourceId}
          tierInfo={resourceTierInfo}
          owned={selectedResourceTileCap}
          characterId={characterId}
          onPlayerDataUpdated={onPlayerDataUpdated}
          onClose={() => setSelectedResourceId(null)}
          destinations={resourceDestinations ?? []}
          urlPrefix={resourceUrlPrefix?.(selectedResourceId)}
        />
      )}
      {selectedId && (
        <ItemDetailPopup
          info={tierInfo[lookupIds?.[selectedId] ?? selectedId]}
          fallbackName={formatResourceLabel(lookupIds?.[selectedId] ?? selectedId)}
          owned={selectedTileCap}
          isInstance={lookupIds?.[selectedId] !== undefined}
          movable={!nonMovableIds?.has(selectedId)}
          quality={instanceQuality?.[selectedId] ?? null}
          moveId={selectedId}
          location={instanceLocations?.[selectedId]}
          source={source}
          hasBackpackEquipped={hasBackpackEquipped}
          hasSaddlepackEquipped={hasSaddlepackEquipped}
          hasMountEquipped={hasMountEquipped}
          hasCompanionEquipped={hasCompanionEquipped}
          inAdventure={inAdventure}
          storageType={storageType}
          duplicateContainer={(() => {
            const fam = tierInfo[lookupIds?.[selectedId] ?? selectedId]?.familyId;
            if (!fam) return false;
            if (fam === "backpack" && hasBackpackEquipped) return true;
            if (fam === "saddlepack" && hasSaddlepackEquipped) return true;
            if (fam === "cart" && hasCartEquipped) return true;
            return false;
          })()}
          characterId={characterId}
          characterFirstName={characterFirstName}
          packedItems={packedItems}
          saddlepackPackedItems={saddlepackPackedItems}
          cartPackedItems={cartPackedItems}
          backpackSlotsUsed={backpackSlotsUsed}
          backpackCapacity={backpackCapacity}
          saddlepackSlotsUsed={saddlepackSlotsUsed}
          saddlepackCapacity={saddlepackCapacity}
          cartSlotsUsed={cartSlotsUsed}
          cartCapacity={cartCapacity}
          mountCarryWeightUsed={mountCarryWeightUsed}
          onPlayerDataUpdated={onPlayerDataUpdated}
          onClose={() => setSelectedId(null)}
          iconOverride={iconOverrides?.[lookupIds?.[selectedId] ?? selectedId]}
        />
      )}
    </div>
  );
}
