import { Fragment, useContext, useEffect, useLayoutEffect, useRef, useState } from "react";
import styles from "../CharacterTabs.module.css";
import type { BlueprintTierInfo, ResourceTierInfo, RawPlayerData } from "./types";
import { formatResourceLabel, stripBlueprintPrefix, getTierIndicator, sortResourceIds, burnLine, formatSlotLabel, healedText } from "./labels";
import { ItemIcon, BACKPACK_ACTION_ICON, SADDLEPACK_ACTION_ICON, HOME_ACTION_ICON, CAMP_ACTION_ICON, CART_ACTION_ICON, VAULT_ACTION_ICON } from "./ItemIcon";
import { ITEM_TILE_PX, PACKED_ROW_GAP_PX, CARD_FOOTER_MARGIN_PX, CONTAINER_ICON_PX, ICON_MIN_VISIBLE_PX } from "./tileLayout";
import { conditionOf, conditionColor, isCreature, isWreck, wreckText, type QualityState, CONDITION_LABEL, HEALTH_LABEL } from "./condition";
import { ResourceTiles } from "./ItemTiles";
import { ResourcePopup } from "./ResourcePopup";
import { RAW_RESOURCE_AMOUNTS, TransferButtons } from "./TransferButtons";
import { type PostJsonResult, postJson, ITEM_POPUP_FLASH_MS, transferFailureMessage } from "./moves";
import { ItemInfoBody } from "./ItemInfoCard";
import { CHIPS_PER_BLUEPRINT, ChipAction, OpenHeroContext } from "./ChipAction";
import { TOME_ATTRIBUTES, TomeAction, tomeOf } from "./TomeAction";

/** Single-row, horizontally-scrolling strip of tiles - what a worn
 * backpack's own popup shows packed inside it (see ItemDetailPopup's
 * packedItems prop). Same 100px tile/icon/tier-badge/count-badge/
 * condition-corner-and-broken-tint look as ItemGrid's own tiles (deliberately
 * duplicated rather than shared - ItemGrid's own tiles measure/fill the
 * whole remaining viewport height, which makes no sense embedded in a
 * popup card's own fixed-size row). Clicking a tile opens a SECOND
 * ItemDetailPopup on top, for that one packed item - its own overlay
 * closes just itself (back to this backpack's popup, not both at once)
 * on an outside click or a successful move, the same way any other
 * popup already closes itself - see ItemDetailPopup's own handleClick. */
/** What a worn bag holds, in the shape ItemGrid takes (containers.ts). */
type PackedContents = {
  ids: string[];
  tierInfo: BlueprintTierInfo;
  balances: Record<string, number>;
  lookupIds: Record<string, string>;
  instanceQuality: Record<string, number | null>;
  resourceBalances: Record<string, number>;
  resourceTierInfo: ResourceTierInfo;
};

function PackedItemsRow({
  ids,
  tierInfo,
  balances,
  lookupIds,
  instanceQuality,
  resourceBalances,
  resourceTierInfo,
  hasBackpackEquipped,
  hasSaddlepackEquipped,
  hasMountEquipped = false,
  hasCompanionEquipped = false,
  cartCapacity,
  cartSlotsUsed,
  inAdventure,
  storageType = "home" as "home" | "camp",
  characterId,
  onPlayerDataUpdated,
  location = "backpack",
}: {
  ids: string[];
  tierInfo: BlueprintTierInfo;
  balances: Record<string, number>;
  lookupIds: Record<string, string>;
  instanceQuality: Record<string, number | null>;
  /** gear.itemBalances.backpack - raw/processed materials loaded from home
   * or camp (backend.storage.load_balance_from_storage). Shown as
   * ResourceTiles after the item tiles; a tap opens ResourcePopup to move
   * them on. Kept apart from `ids`/`balances` - resources use their own tier
   * lookup (resourceTierInfo), not BlueprintTierInfo. */
  resourceBalances: Record<string, number>;
  resourceTierInfo: ResourceTierInfo;
  hasBackpackEquipped: boolean;
  hasSaddlepackEquipped: boolean;
  hasMountEquipped?: boolean;
  hasCompanionEquipped?: boolean;
  cartCapacity?: number;
  cartSlotsUsed?: number;
  inAdventure: boolean;
  storageType?: "home" | "camp";
  characterId: string;
  onPlayerDataUpdated?: (data: RawPlayerData) => void;
  location?: "backpack" | "saddlepack" | "cart";
}) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  // See ItemGrid's identical selectedTileCap comment - which specific
  // tile's own quantity (not the family's full total) the popup should
  // scope its "Owned"/quantity-buttons/move-all to.
  const [selectedTileCap, setSelectedTileCap] = useState<number>(0);
  const [selectedResourceId, setSelectedResourceId] = useState<string | null>(null);
  // Same idea, for a resource tile (see ResourceTiles' own tileCap).
  const [selectedResourceTileCap, setSelectedResourceTileCap] = useState<number>(0);

  // How many full tile rows fit between the matrix's own top (wherever
  // the popup's layout puts it - icon/name/tier badge above vary in
  // height) and the fixed footer bar, which must stay visible below the
  // whole popup (not just not-clip the matrix - the backpack card itself
  // is capped there too, see the card.style.maxHeight write below; no
  // scrolling either way, so everything has to actually fit).
  //
  // Probes ONCE at 1 row to measure "belowMatrix" - the space
  // description/gathering/meta/the movable-buttons block below the
  // matrix actually need - rather than iteratively re-probing at each
  // candidate row count: that space is driven entirely by THOSE
  // siblings, not by the matrix's own height, so it's the same number
  // regardless of how many rows the matrix ends up with, and measuring
  // it once avoids any risk of a large intermediate guess distorting the
  // reading (e.g. via flex-shrink on some OTHER element if the guess
  // temporarily overflows). Rounds DOWN so a row that would only be
  // partially visible is never shown - one fewer full row instead of a
  // cut-off one. useLayoutEffect (not useEffect) so this resolves before
  // the browser ever paints the 1-row probe state.
  const packedRowsRef = useRef<HTMLDivElement>(null);
  const [packedRows, setPackedRows] = useState<number>(2);
  useLayoutEffect(() => {
    const measure = () => {
      const el = packedRowsRef.current;
      if (!el) return;
      const card = el.closest(`.${styles.itemPopupCard}`) as HTMLElement | null;
      if (!card) return;

      const footer = document.querySelector('[data-role="character-preview-topbar"]');
      const footerHeight = footer ? footer.getBoundingClientRect().height : 0;
      const ceiling = window.innerHeight - footerHeight - CARD_FOOTER_MARGIN_PX;

      // Backpack popup: rows are maximised first; icon fills the rest.
      // Non-backpack popup: original fixed-icon measurement.
      const iconEl = card.classList.contains(styles.backpackPopupCard)
        ? (card.querySelector(`.${styles.itemPopupImg}`) as HTMLElement | null)
        : null;

      if (iconEl) {
        // Collapse icon so the probe measures only fixed overhead.
        iconEl.style.height = "0";
      }

      el.style.gridTemplateRows = `repeat(1, ${ITEM_TILE_PX}px)`;
      const probeBottom = el.getBoundingClientRect().bottom;

      if (iconEl) {
        // Space below matrix occupied by fixed content (description, meta,
        // buttons, bottom padding) - excludes position:fixed/absolute
        // children (nested item popups opened from inside the backpack).
        const cardStyle = getComputedStyle(card);
        const cardGap = parseFloat(cardStyle.gap) || PACKED_ROW_GAP_PX;
        const cardPaddingBottom = parseFloat(cardStyle.paddingBottom);
        const matrixIdx = Array.from(card.children).indexOf(el);
        const belowMatrix = Array.from(card.children)
          .slice(matrixIdx + 1)
          .filter((s) => {
            const pos = getComputedStyle(s as HTMLElement).position;
            return pos !== "fixed" && pos !== "absolute";
          })
          .reduce(
            (sum, s) => sum + cardGap + (s as HTMLElement).getBoundingClientRect().height,
            cardPaddingBottom
          );

        // rowBudget = room available for extra rows + icon (above the 1-row
        // probe that's already positioned at probeBottom).
        const rowBudget = ceiling - probeBottom - belowMatrix;

        // Fixed 3 items per column; extra items add new columns that scroll
        // horizontally. Never allocate more rows than tiles exist.
        const tileCount = el.children.length;
        const maxNeededRows = Math.min(3, Math.max(1, tileCount));
        const extraRows = Math.max(0, Math.floor(rowBudget / (ITEM_TILE_PX + PACKED_ROW_GAP_PX)));
        const rows = Math.min(1 + extraRows, maxNeededRows);
        el.style.gridTemplateRows = `repeat(${rows}, ${ITEM_TILE_PX}px)`;
        setPackedRows(rows);

        // Icon (priority 2) stays at CONTAINER_ICON_PX - same as the empty
        // popup - and only shrinks once the rows leave less room than
        // that, capped at the card's own client width so the square icon
        // never overflows sideways. Hidden entirely when too small to read
        // as art.
        const actualExtraRows = rows - 1;
        const matrixExtraHeight = actualExtraRows * (ITEM_TILE_PX + PACKED_ROW_GAP_PX);
        const iconSize = Math.max(0, Math.min(CONTAINER_ICON_PX, card.clientWidth, rowBudget - matrixExtraHeight));
        if (iconSize < ICON_MIN_VISIBLE_PX) {
          iconEl.style.display = "none";
          // Cogwheel button is position:absolute; top:0.5rem; height:~2rem -
          // without the icon the headline starts flush with the card top and
          // overlaps it. Add a spacer so the headline clears the button.
          const prevPadTop = parseFloat(getComputedStyle(card).paddingTop);
          card.style.paddingTop = "2.5rem";
          const newPadTop = parseFloat(getComputedStyle(card).paddingTop);
          const netExtra = Math.max(0, newPadTop - prevPadTop - cardGap);
          if (netExtra > 0) {
            const shrunk = Math.max(1, rows - Math.ceil(netExtra / (ITEM_TILE_PX + PACKED_ROW_GAP_PX)));
            el.style.gridTemplateRows = `repeat(${shrunk}, ${ITEM_TILE_PX}px)`;
            setPackedRows(shrunk);
          }
        } else {
          iconEl.style.display = "";
          iconEl.style.width = `${iconSize}px`;
          iconEl.style.height = `${iconSize}px`;
          card.style.paddingTop = "";
        }
      } else {
        // Original logic: icon is fixed by CSS; measure how many rows fit
        // between matrix top and footer with the space below the matrix.
        const tileCount = el.children.length;
        const maxNeededRows = Math.max(1, tileCount);
        const matrixTop = el.getBoundingClientRect().top;
        const belowMatrix = card.getBoundingClientRect().bottom - probeBottom;
        const matrixBudget = ceiling - matrixTop - belowMatrix;
        const rows = Math.min(maxNeededRows, Math.max(1, Math.floor((matrixBudget + PACKED_ROW_GAP_PX) / (ITEM_TILE_PX + PACKED_ROW_GAP_PX))));
        el.style.gridTemplateRows = `repeat(${rows}, ${ITEM_TILE_PX}px)`;
        setPackedRows(rows);
      }

      const naturalBottom = card.scrollHeight + card.getBoundingClientRect().top;
      if (naturalBottom > ceiling) {
        card.style.maxHeight = `${Math.max(0, ceiling - card.getBoundingClientRect().top)}px`;
      } else {
        card.style.maxHeight = "";
      }
    };
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, []);

  const sortedResourceIds = sortResourceIds(resourceBalances, resourceTierInfo);
  if (ids.length === 0 && sortedResourceIds.length === 0) {
    return <p className={styles.packedItemsEmpty}>Nothing packed in it yet.</p>;
  }
  const idsExcludingResources = ids.filter((id) => !resourceTierInfo[lookupIds[id] ?? id]);
  const sortedIds = [...idsExcludingResources].sort((a, b) => {
    const infoA = tierInfo[lookupIds[a] ?? a];
    const infoB = tierInfo[lookupIds[b] ?? b];
    return (infoB?.tier ?? 0) - (infoA?.tier ?? 0);
  });
  // See ItemGrid's identical expandedIds comment - one tile per backpack
  // slot a flat itemBalance row actually occupies (one per unit at
  // stackSize<=1, no count; up to stackSize per tile otherwise, each
  // showing its OWN count, not the family's full total).
  const expandedIds: { key: string; id: string; displayCount: number | null; tileCap: number }[] = [];
  for (const id of sortedIds) {
    const info = tierInfo[lookupIds[id] ?? id];
    const isInstance = lookupIds[id] !== undefined;
    const stackSize = info?.stackSize ?? 1;
    const owned = balances[id] ?? 0;
    if (isInstance) {
      expandedIds.push({ key: id, id, displayCount: null, tileCap: 1 });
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
  return (
    <>
      {(ids.length > 0 || sortedResourceIds.length > 0) && (
      <div
        ref={packedRowsRef}
        className={styles.packedItemsRow}
        style={{ gridTemplateRows: `repeat(${packedRows}, ${ITEM_TILE_PX}px)` }}
      >
        {expandedIds.map(({ key, id, displayCount, tileCap }) => {
          const info = tierInfo[lookupIds[id] ?? id];
          const name = info?.name ? stripBlueprintPrefix(info.name) : formatResourceLabel(lookupIds[id] ?? id);
          const quality = lookupIds[id] !== undefined ? instanceQuality[id] : null;
          const cond = conditionOf(quality);
          const wreck = isWreck(info, quality);
          const isDamaged = cond === "broken" && !wreck;
          return (
            <button
              key={key}
              type="button"
              className={isDamaged ? `${styles.itemGridCell} ${styles.itemGridCellDamaged}` : styles.itemGridCell}
              title={name}
              onClick={() => {
                setSelectedId(id);
                setSelectedTileCap(tileCap);
              }}
              onContextMenu={(e) => e.preventDefault()}
            >
              <ItemIcon icon={info?.icon} alt={name} className={styles.itemGridImg} wreck={wreck} />
              {!!info?.tier && (
                <span className={styles.itemGridTierBadge}>
                  {getTierIndicator(info.tier)}
                </span>
              )}
              {displayCount !== null && displayCount > 1 && <span className={styles.itemGridCountBadge}>{displayCount}</span>}
              {cond !== null && (
                <div
                  className={styles.itemGridConditionCorner}
                  style={{ backgroundColor: conditionColor(cond) }}
                />
              )}
            </button>
          );
        })}
        <ResourceTiles
          balances={resourceBalances}
          tierInfo={resourceTierInfo}
          onSelect={(id, tileCap) => {
            setSelectedResourceId(id);
            setSelectedResourceTileCap(tileCap);
          }}
        />
      </div>
      )}
      {selectedResourceId && (
        <ResourcePopup
          resourceId={selectedResourceId}
          tierInfo={resourceTierInfo}
          owned={selectedResourceTileCap}
          characterId={characterId}
          onPlayerDataUpdated={onPlayerDataUpdated}
          onClose={() => setSelectedResourceId(null)}
          urlPrefix={`/api/auth/me/characters/${characterId}/item-balances/${selectedResourceId}`}
          destinations={
            location === "cart"
              ? [
                  { key: "storage", icon: inAdventure && storageType === "camp" ? CAMP_ACTION_ICON : HOME_ACTION_ICON, label: inAdventure && storageType === "camp" ? "Camp" : "Home", endpoint: `cart-to-${inAdventure ? storageType : "home"}` },
                  ...(hasBackpackEquipped
                    ? [{ key: "backpack", icon: BACKPACK_ACTION_ICON, label: "Backpack", endpoint: "cart-to-backpack" }]
                    : []),
                  ...(hasSaddlepackEquipped
                    ? [{ key: "saddlepack", icon: SADDLEPACK_ACTION_ICON, label: "Saddlepack", endpoint: "cart-to-saddlepack" }]
                    : []),
                ]
              : location === "saddlepack"
              ? [
                  { key: "storage", icon: inAdventure && storageType === "camp" ? CAMP_ACTION_ICON : HOME_ACTION_ICON, label: inAdventure && storageType === "camp" ? "Camp" : "Home", endpoint: `saddlepack-to-${inAdventure ? storageType : "home"}` },
                  ...(hasBackpackEquipped
                    ? [{ key: "backpack", icon: BACKPACK_ACTION_ICON, label: "Backpack", endpoint: "saddlepack-to-backpack" }]
                    : []),
                  ...((cartCapacity ?? 0) > 0
                    ? [{ key: "cart", icon: CART_ACTION_ICON, label: "Cart", endpoint: "saddlepack-to-cart" }]
                    : []),
                ]
              : [
                  { key: "storage", icon: inAdventure && storageType === "camp" ? CAMP_ACTION_ICON : HOME_ACTION_ICON, label: inAdventure && storageType === "camp" ? "Camp" : "Home", endpoint: `backpack-to-${inAdventure ? storageType : "home"}` },
                  ...(hasSaddlepackEquipped
                    ? [{ key: "saddlepack", icon: SADDLEPACK_ACTION_ICON, label: "Saddlepack", endpoint: "backpack-to-saddlepack" }]
                    : []),
                  ...((cartCapacity ?? 0) > 0
                    ? [{ key: "cart", icon: CART_ACTION_ICON, label: "Cart", endpoint: "backpack-to-cart" }]
                    : []),
                ]
          }
        />
      )}
      {selectedId && (
        <ItemDetailPopup
          info={tierInfo[lookupIds[selectedId] ?? selectedId]}
          fallbackName={formatResourceLabel(lookupIds[selectedId] ?? selectedId)}
          owned={selectedTileCap}
          isInstance={lookupIds[selectedId] !== undefined}
          movable
          quality={instanceQuality[selectedId] ?? null}
          moveId={selectedId}
          location={location}
          source="character"
          hasBackpackEquipped={hasBackpackEquipped}
          hasSaddlepackEquipped={hasSaddlepackEquipped}
          hasMountEquipped={hasMountEquipped}
          hasCompanionEquipped={hasCompanionEquipped}
          cartCapacity={cartCapacity}
          cartSlotsUsed={cartSlotsUsed}
          inAdventure={inAdventure}
          storageType={storageType}
          characterId={characterId}
          onPlayerDataUpdated={onPlayerDataUpdated}
          onClose={() => setSelectedId(null)}
        />
      )}
    </>
  );
}

export function ItemDetailPopup({
  info,
  fallbackName,
  owned,
  isInstance,
  movable,
  quality,
  ownedConditions,
  moveId,
  location,
  source = "vault",
  hasBackpackEquipped,
  hasSaddlepackEquipped,
  hasMountEquipped = false,
  hasCompanionEquipped = false,
  inAdventure = false,
  duplicateContainer = false,
  currentSlots,
  characterId,
  characterFirstName,
  storageType = "home",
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
  onPlayerDataUpdated,
  onClose,
  iconOverride,
}: {
  info: BlueprintTierInfo[string] | undefined;
  fallbackName: string;
  /** How many of this id the shared pool currently holds - 1 for an item instance row. */
  owned: number;
  /** Whether `moveId` is a real item-instance id (character.items[].instanceId) rather than a flat itemBalances/resources concrete id. */
  isInstance: boolean;
  /** False for ammo (arrow/bolt/oil) - no working move-to-backpack path exists yet, so no action buttons show. */
  movable: boolean;
  /** This exact instance's condition level 4..1 (isInstance rows only) - shown as "Condition: New/Used/Damaged/Broken". */
  quality: number | null;
  /** Catalog popups (not isInstance) only - the condition levels of the
   * pieces the character owns, e.g. the crafting page's tool popup; shown
   * as "Condition: Used" or "Condition: 1 New, 2 Broken". */
  ownedConditions?: number[];
  /** The row id itself - an instanceId (isInstance) or a concrete itemBalances/resource id. */
  moveId: string;
  /** source:"character" instance rows only - "backpack", "home", "camp", "saddlepack", "cart", or "body" - decides which move actions are offered. */
  location?: "backpack" | "body" | "home" | "camp" | "saddlepack" | "cart";
  /** "vault" (default): `moveId` lives in the player's shared pool. "character": `moveId` is this character's own (backpack/body instance, or itemBalances row) - see ItemGrid's identical prop for what changes. */
  source?: "vault" | "character";
  storageType?: "home" | "camp";
  /** Whether this character currently has a backpack worn - greys out any "Move to backpack" button instead of letting the click fail server-side with "No backpack equipped". */
  hasBackpackEquipped: boolean;
  /** Whether this character's mount currently has a saddlepack worn (see items_catalog.has_saddlepack_equipped) - any "Move to saddlepack" button is hidden entirely (not just greyed) when false, since there's no mount slot to blame the way a missing backpack gets a "No backpack equipped" message. */
  hasSaddlepackEquipped: boolean;
  hasMountEquipped?: boolean;
  hasCompanionEquipped?: boolean;
  /** Whether this character is out on an adventure (Character.availability.inAdventure): the vault is out of reach then. */
  inAdventure?: boolean;
  duplicateContainer?: boolean;
  /** location:"body" rows only - the slot(s) this instance currently occupies (its own slotRef) - used to exclude that same group from the reslot button list below (equipToSlots), since re-clicking your own current slot(s) would be a no-op. */
  currentSlots?: string[];
  characterId: string;
  /** source:"vault" only - named in the "on the road" notice that replaces the whole action row while inAdventure is true. */
  characterFirstName?: string;
  /** A worn bag's contents (BodyTab), shown in its popup between the name
   * and the description: the character's gear.items at that bag's location
   * plus its itemBalances - character-level, not tied to the bag instance.
   * Omitted for anything else, and for a bag lying at home or in the vault,
   * which holds nothing. */
  packedItems?: PackedContents;
  saddlepackPackedItems?: PackedContents;
  cartPackedItems?: PackedContents;
  backpackSlotsUsed?: number;
  backpackCapacity?: number;
  saddlepackSlotsUsed?: number;
  saddlepackCapacity?: number;
  cartSlotsUsed?: number;
  cartCapacity?: number;
  mountCarryWeightUsed?: number;
  onPlayerDataUpdated?: (data: RawPlayerData) => void;
  onClose: () => void;
  iconOverride?: string;
}) {
  // Health only for the creatures themselves (slot Mount or Companion);
  // their gear - saddle, barding, bridle, saddlepack, cart, charms - and
  // everything else shows Condition.
  const creature = isCreature(info);
  const stackSize = info?.stackSize ?? 1;
  const name = info?.name ? stripBlueprintPrefix(info.name) : fallbackName;
  const displayName = stackSize > 1 ? `${owned} ${name}` : name;
  const inStorage = location === "home" || location === "camp";
  const storageAccessible = (storageType === "home" && !inAdventure) || storageType === "camp";
  const storageLabel = storageType === "camp" ? "Camp" : "Home";
  const storageIcon = storageType === "camp" ? CAMP_ACTION_ICON : HOME_ACTION_ICON;

  const [pending, setPending] = useState(false);
  // Replaces the description text for ITEM_POPUP_FLASH_MS after a failed
  // move/equip, then reverts on its own - see the render below, which
  // prefers this over info.description whenever it's set.
  const [flashMessage, setFlashMessage] = useState<string | null>(null);
  const flashTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => {
    if (flashTimeoutRef.current) clearTimeout(flashTimeoutRef.current);
  }, []);

  const fail = (detail: string | null) => {
    if (flashTimeoutRef.current) clearTimeout(flashTimeoutRef.current);
    setFlashMessage(transferFailureMessage(detail));
    flashTimeoutRef.current = setTimeout(() => setFlashMessage(null), ITEM_POPUP_FLASH_MS);
    setPending(false);
  };

  // Preserved food in reach - the active storage's own rows (no instance
  // location) or a bag's rows - can be eaten (POST .../eat, backend/food.py).
  const eatLocation =
    info?.foodKind === "preserved" && source === "character" && !isInstance
      ? location === "backpack" || location === "saddlepack" || location === "cart"
        ? location
        : location === undefined
          ? storageType
          : null
      : null;

  const eat = async () => {
    if (!eatLocation) return;
    setPending(true);
    setFlashMessage(null);
    const result = await postJson(`/api/auth/me/characters/${characterId}/eat`, { itemId: moveId, location: eatLocation });
    if (!result.ok) return fail(result.detail);
    onPlayerDataUpdated?.(result.data);
    setPending(false);
    if (owned <= 1) return onClose();
    const meal = (result.data?.characters as Array<{ id: string; meals?: { last?: { healed?: Record<string, number> } } }> | undefined)
      ?.find((c) => c.id === characterId)?.meals?.last;
    if (flashTimeoutRef.current) clearTimeout(flashTimeoutRef.current);
    setFlashMessage(`Eaten - ${healedText(meal?.healed) || "nothing left to heal"}`);
    flashTimeoutRef.current = setTimeout(() => setFlashMessage(null), ITEM_POPUP_FLASH_MS);
  };

  const finish = async (result: PostJsonResult) => {
    if (!result.ok) return fail(result.detail);
    if (result.data?.characters) {
      onPlayerDataUpdated?.(result.data);
    } else {
      const res = await fetch(`/api/auth/me/characters/${characterId}/full`, { credentials: "include" });
      if (res.ok) {
        const char = await res.json();
        onPlayerDataUpdated?.({ characters: [char] });
      } else {
        onPlayerDataUpdated?.({ characters: [] });
      }
    }
    onClose();
  };

  // `amount` is only meaningful for a stackable itemBalance row (isInstance
  // rows are always exactly one unit) - a TransferButtons row's own onPick
  // (see this popup's stackSize > 1 render below) fires this straight away
  // with the clicked amount, no separate select-then-confirm step.
  // Vault -> home, one backend call (backend.storage.check_out_item_instance
  // / check_out_item_balance).
  const moveToHome = async (amount: number) => {
    setPending(true);
    setFlashMessage(null);
    if (isInstance) {
      return finish(await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/vault-to-home`));
    }
    finish(
      await postJson(`/api/auth/me/characters/${characterId}/item-balances/${moveId}/vault-to-home`, {
        amount,
      })
    );
  };

  // Each equipSlots entry is already one full alternative slot-group (e.g.
  // both hands together for a two-handed item, or a single named slot for
  // an ordinary one) - one button per group, matching what equip_item
  // itself will accept.
  const MOUNT_SUB_SLOTS = new Set(["Bridle", "Saddle", "Barding", "Saddlepack", "Hitch"]);
  const COMPANION_SUB_SLOTS = new Set(["Charm", "Rune"]);
  // Broken for good, it goes into no slot any more.
  const wreck = isInstance ? wreckText(info, quality) : null;
  // A second bag of a kind stays in the vault, but a broken one may go home to the chopping block.
  const blockedBag = duplicateContainer && !wreck;
  const slotGroups: string[][] = (!wreck && info?.equipSlots?.length ? info.equipSlots : []).filter((group) => {
    if (!hasMountEquipped && group.some((s) => MOUNT_SUB_SLOTS.has(s))) return false;
    if (!hasCompanionEquipped && group.some((s) => COMPANION_SUB_SLOTS.has(s))) return false;
    return true;
  });

  // location:"body" rows only - every OTHER group this family could be
  // equipped into, for the reslot buttons below (swap hands, move a dagger
  // to its Girdle slot, ...). Excludes whichever group matches this
  // instance's own currentSlots - clicking your own current slot(s) would
  // be a no-op, so it's left off the list entirely rather than shown
  // disabled.
  const sameSlotGroup = (a: string[], b: string[]) =>
    a.length === b.length && [...a].sort().join("|") === [...b].sort().join("|");
  const otherSlotGroups = currentSlots ? slotGroups.filter((group) => !sameSlotGroup(group, currentSlots)) : slotGroups;

  const stowToBackpack = async () => {
    setPending(true);
    setFlashMessage(null);
    finish(await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/${storageType}-to-backpack`));
  };

  const stowToStorage = async () => {
    setPending(true);
    setFlashMessage(null);
    finish(await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/backpack-to-${storageType}`));
  };

  const stowToVault = async () => {
    setPending(true);
    setFlashMessage(null);
    finish(await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/to-vault`));
  };

  const stowToSaddlepackFromStorage = async () => {
    setPending(true);
    setFlashMessage(null);
    finish(await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/${storageType}-to-saddlepack`));
  };

  const stowToCartFromStorage = async () => {
    setPending(true);
    setFlashMessage(null);
    finish(await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/${storageType}-to-cart`));
  };

  const stowToCartFromBackpack = async () => {
    setPending(true);
    setFlashMessage(null);
    finish(await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/backpack-to-cart`));
  };

  const stowToCartFromSaddlepack = async () => {
    setPending(true);
    setFlashMessage(null);
    finish(await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/saddlepack-to-cart`));
  };

  const stowToSaddlepack = async () => {
    setPending(true);
    setFlashMessage(null);
    finish(await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/backpack-to-saddlepack`));
  };

  const saddlepackToBackpack = async () => {
    setPending(true);
    setFlashMessage(null);
    finish(await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/saddlepack-to-backpack`));
  };

  const saddlepackToStorage = async () => {
    setPending(true);
    setFlashMessage(null);
    finish(await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/saddlepack-to-${storageType}`));
  };

  const cartToStorage = async () => {
    setPending(true);
    setFlashMessage(null);
    finish(await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/cart-to-${storageType}`));
  };

  const cartToBackpack = async () => {
    setPending(true);
    setFlashMessage(null);
    finish(await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/cart-to-backpack`));
  };

  const cartToSaddlepack = async () => {
    setPending(true);
    setFlashMessage(null);
    finish(await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/cart-to-saddlepack`));
  };

  // source:"character", NOT isInstance, location:"home" only (a flat
  // gear.itemBalances.home row, e.g. crafted goods like potions/food, or
  // ammo living in resources instead - see nonMovableIds) - home -> this
  // same character's backpack, `amount` units at a time (one TransferButtons
  // row's own onPick - see this popup's itemBalances render block below).
  // The itemBalances equivalent of stowToBackpack above - same backend.
  // players.load_item_balance_to_backpack endpoint the Vault tab's own
  // moveToBackpack already uses for a non-instance row.
  const stowBalanceToBackpack = async (amount: number) => {
    setPending(true);
    setFlashMessage(null);
    finish(
      await postJson(`/api/auth/me/characters/${characterId}/item-balances/${moveId}/${storageType}-to-backpack`, {
        amount,
      })
    );
  };

  const stowBalanceToVault = async (amount: number) => {
    setPending(true);
    setFlashMessage(null);
    finish(
      await postJson(`/api/auth/me/characters/${characterId}/item-balances/${moveId}/to-vault`, { amount })
    );
  };

  const unloadBalanceToStorage = async (amount: number) => {
    setPending(true);
    setFlashMessage(null);
    finish(
      await postJson(`/api/auth/me/characters/${characterId}/item-balances/${moveId}/backpack-to-${storageType}`, {
        amount,
      })
    );
  };

  const stowBalanceToSaddlepack = async (amount: number) => {
    setPending(true);
    setFlashMessage(null);
    finish(
      await postJson(`/api/auth/me/characters/${characterId}/item-balances/${moveId}/${storageType}-to-saddlepack`, {
        amount,
      })
    );
  };

  const unloadBalanceFromSaddlepack = async (amount: number) => {
    setPending(true);
    setFlashMessage(null);
    finish(
      await postJson(`/api/auth/me/characters/${characterId}/item-balances/${moveId}/saddlepack-to-${storageType}`, {
        amount,
      })
    );
  };

  const moveBalanceBackpackToSaddlepack = async (amount: number) => {
    setPending(true);
    setFlashMessage(null);
    finish(
      await postJson(`/api/auth/me/characters/${characterId}/item-balances/${moveId}/backpack-to-saddlepack`, {
        amount,
      })
    );
  };

  const moveBalanceSaddlepackToBackpack = async (amount: number) => {
    setPending(true);
    setFlashMessage(null);
    finish(
      await postJson(`/api/auth/me/characters/${characterId}/item-balances/${moveId}/saddlepack-to-backpack`, {
        amount,
      })
    );
  };

  const stowBalanceToCart = async (amount: number) => {
    setPending(true);
    setFlashMessage(null);
    finish(
      await postJson(`/api/auth/me/characters/${characterId}/item-balances/${moveId}/${storageType}-to-cart`, {
        amount,
      })
    );
  };

  const moveBalanceBackpackToCart = async (amount: number) => {
    setPending(true);
    setFlashMessage(null);
    finish(
      await postJson(`/api/auth/me/characters/${characterId}/item-balances/${moveId}/backpack-to-cart`, {
        amount,
      })
    );
  };

  const moveBalanceSaddlepackToCart = async (amount: number) => {
    setPending(true);
    setFlashMessage(null);
    finish(
      await postJson(`/api/auth/me/characters/${characterId}/item-balances/${moveId}/saddlepack-to-cart`, {
        amount,
      })
    );
  };

  const unloadBalanceFromCart = async (amount: number) => {
    setPending(true);
    setFlashMessage(null);
    finish(
      await postJson(`/api/auth/me/characters/${characterId}/item-balances/${moveId}/cart-to-${storageType}`, {
        amount,
      })
    );
  };
  const moveBalanceCartToBackpack = async (amount: number) => {
    setPending(true);
    setFlashMessage(null);
    finish(
      await postJson(`/api/auth/me/characters/${characterId}/item-balances/${moveId}/cart-to-backpack`, {
        amount,
      })
    );
  };
  const moveBalanceCartToSaddlepack = async (amount: number) => {
    setPending(true);
    setFlashMessage(null);
    finish(
      await postJson(`/api/auth/me/characters/${characterId}/item-balances/${moveId}/cart-to-saddlepack`, {
        amount,
      })
    );
  };

  // source:"character", location:"body" rows' explicit destination icons
  const unequipToBackpack = async () => {
    setPending(true);
    setFlashMessage(null);
    finish(
      await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/unequip`, { destination: "backpack" })
    );
  };
  const unequipToSaddlepack = async () => {
    setPending(true);
    setFlashMessage(null);
    finish(
      await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/unequip`, { destination: "saddlepack" })
    );
  };
  const unequipToStorage = async () => {
    setPending(true);
    setFlashMessage(null);
    finish(
      await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/unequip`, { destination: storageType })
    );
  };
  const unequipToStorageAmount = async (amount: number) => {
    setPending(true);
    setFlashMessage(null);
    finish(
      await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/unequip`, { destination: storageType, amount })
    );
  };
  const unequipToCart = async () => {
    setPending(true);
    setFlashMessage(null);
    finish(
      await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/unequip`, { destination: "cart" })
    );
  };

  // source:"character" rows only - equip into `slots`, from wherever this
  // instance currently is: backpack/home/saddlepack -> body (the missing
  // other half of the unequip* actions above, without which a
  // character-owned item that's ever moved off the body had no way back
  // onto it except a manual database fix), OR body -> body (reslotting an
  // already-equipped instance into a DIFFERENT one of its own family's
  // equip_slots groups - swap hands, move a dagger to its Girdle slot,
  // ... - see backend.equipment.equip_item's reslot note and the
  // otherSlotGroups render guard below).
  const equipToSlots = async (slots: string[], amount?: number) => {
    setPending(true);
    setFlashMessage(null);
    finish(await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/equip`, { slots, ...(amount != null ? { amount } : {}), ...(location ? { location } : {}) }));
  };

  const equipFromPool = async (slots: string[], amount?: number) => {
    setPending(true);
    setFlashMessage(null);
    finish(await postJson(`/api/auth/me/characters/${characterId}/items/${moveId}/equip-from-pool`, { slots, ...(amount != null ? { amount } : {}) }));
  };

  // Blueprint chips (loot): five of a station put together, at home, at camp or from a bag.
  const isChip = !!info?.familyId?.startsWith("chip_");
  const openHero = useContext(OpenHeroContext);
  const [joined, setJoined] = useState(false);
  const tome = info?.familyId?.startsWith("tome_") ? tomeOf(moveId) : null;
  const [readTome, setReadTome] = useState(false);
  // The finger may still be down when the chips are joined: the click it ends in closes nothing.
  const pressed = useRef(true);

  const handleClick = (e: React.MouseEvent<HTMLElement>) => {
    e.stopPropagation();
    const target = e.target as HTMLElement;
    if (target.closest("button") || !pressed.current) return;
    onClose();
  };
  // A worn bag's popup shows what it holds (PackedItemsRow, a double-row
  // scrollable matrix) - taller than a plain item's icon/description/meta
  // stack, so it gets a near-zero top gap and a relaxed max-height (even
  // past the fixed footer - see .backpackPopupOverlay/.backpackPopupCard).
  // A bag lying at home or in the vault holds nothing: a plain popup.
  const isBackpack = info?.familyId === "backpack";
  const isSaddlepack = info?.familyId === "saddlepack";
  const isCart = info?.familyId === "cart";
  const isContainer = isBackpack || isSaddlepack || isCart;
  const activePackedItems = isCart ? cartPackedItems : isSaddlepack ? saddlepackPackedItems : packedItems;
  const showsContents = isContainer && !!activePackedItems;
  const containerTitle = name;

  const [confirmMove, setConfirmMove] = useState<{ label: string; action: () => void } | null>(null);

  if (readTome && tome) {
    return (
      <div className={styles.itemPopupOverlay} onClick={handleClick} onPointerDown={() => { pressed.current = true; }}>
        <div className={styles.itemPopupCard} role="status">
          {!!info?.tier && <span className={styles.itemPopupTierBadge}>{getTierIndicator(info.tier)}</span>}
          <ItemIcon icon={info?.icon} alt="" className={styles.itemPopupImg} />
          <h3 className={styles.itemPopupName}>{name}</h3>
          <p className={styles.itemPopupDescription}>
            The last page turns, and what was written stays. {openHero?.character.firstName ?? "This hero"}&apos;s{" "}
            {TOME_ATTRIBUTES[tome.group]} rise by {tome.points} each, for good.
          </p>
        </div>
      </div>
    );
  }

  if (joined) {
    return (
      <div className={styles.itemPopupOverlay} onClick={handleClick} onPointerDown={() => { pressed.current = true; }}>
        <div className={styles.itemPopupCard} role="status">
          {!!info?.tier && <span className={styles.itemPopupTierBadge}>{getTierIndicator(info.tier)}</span>}
          <ItemIcon icon={info?.icon} alt="" className={styles.itemPopupImg} />
          <h3 className={styles.itemPopupName}>Blueprint: {name.replace(/ Chip$/, "")}</h3>
          <p className={styles.itemPopupDescription}>
            {CHIPS_PER_BLUEPRINT} pieces, one plan: bound to {openHero?.character.firstName ?? "this hero"}&apos;s soul and
            ready to craft from. The chips are used up.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div
      className={`${styles.itemPopupOverlay} ${showsContents ? styles.backpackPopupOverlay : ""}`}
      onClick={handleClick}
    >
      <div
        className={`${styles.itemPopupCard} ${showsContents ? styles.backpackPopupCard : ""}`}
      >
          <>
            <ItemInfoBody
              info={info}
              name={name}
              heading={isContainer ? containerTitle : displayName}
              iconOverride={iconOverride}
              afterName={
                <>
                  {showsContents && (
                    <PackedItemsRow
                      {...activePackedItems}
                      hasBackpackEquipped={hasBackpackEquipped}
                      hasSaddlepackEquipped={hasSaddlepackEquipped}
                      hasMountEquipped={hasMountEquipped}
                      hasCompanionEquipped={hasCompanionEquipped}
                      cartCapacity={cartCapacity}
                      cartSlotsUsed={cartSlotsUsed}
                      inAdventure={inAdventure}
                      storageType={storageType}
                      characterId={characterId}
                      onPlayerDataUpdated={onPlayerDataUpdated}
                      location={isCart ? "cart" : isSaddlepack ? "saddlepack" : "backpack"}
                    />
                  )}
                </>
              }
              description={flashMessage ?? undefined}
              descriptionClassName={flashMessage ? styles.itemPopupFlash : undefined}
              wreck={wreck}
              meta={
                <>
                  {!wreck && info?.armorClass != null && info.armorClass > 0 && (() => {
                    const maxAC = info.armorClass * (info.tier ?? 1);
                    const cond = isInstance ? conditionOf(quality) : null;
                    if (cond === null) {
                      return <span>AC: {maxAC}</span>;
                    }
                    const reduction = cond === "damaged" ? 0.5 : cond === "used" ? 0.2 : 0;
                    const currentAC = Math.max(0, Math.floor(maxAC * (1 - reduction)));
                    return <span>AC: {currentAC}/{maxAC}</span>;
                  })()}
                  {isInstance && conditionOf(quality) !== null && (
                    creature ? (
                      <span>Health: {HEALTH_LABEL[conditionOf(quality) as QualityState]}</span>
                    ) : (
                      <span>Condition: {CONDITION_LABEL[conditionOf(quality) as QualityState]}</span>
                    )
                  )}
                  {!isInstance && !!ownedConditions?.length && (() => {
                    const labels = creature ? HEALTH_LABEL : CONDITION_LABEL;
                    const counts = new Map<QualityState, number>();
                    for (const level of ownedConditions) {
                      const state = conditionOf(level);
                      if (state) counts.set(state, (counts.get(state) ?? 0) + 1);
                    }
                    const parts = (["new", "used", "damaged", "broken"] as QualityState[])
                      .filter((state) => counts.has(state))
                      .map((state) => (ownedConditions.length === 1 ? labels[state] : `${counts.get(state)} ${labels[state]}`));
                    return parts.length ? <span>{creature ? "Health" : "Condition"}: {parts.join(", ")}</span> : null;
                  })()}
                  {(() => {
                    const burn = wreck ? null : burnLine(info?.familyId, info?.tier);
                    return burn ? <span>{burn}</span> : null;
                  })()}
                  {/* Every container shows its own tier's maximum, wherever
                      the popup opens (home, vault, body, crafting page). */}
                  {!wreck && (info?.familyId === "backpack" || info?.familyId === "saddlepack" || info?.familyId === "cart") && !!info.capacitySlots && (
                    <span>Capacity: {info.capacitySlots} slots</span>
                  )}
                  {/* How full the character's own container is - only when
                      one is in use (capacity 0 = none, "0/0" says nothing). */}
                  {!wreck && info?.familyId === "backpack" && backpackSlotsUsed != null && !!backpackCapacity && (
                    <span>Filled: {backpackSlotsUsed}/{backpackCapacity}</span>
                  )}
                  {!wreck && info?.familyId === "saddlepack" && saddlepackSlotsUsed != null && !!saddlepackCapacity && (
                    <span>Filled: {saddlepackSlotsUsed}/{saddlepackCapacity}</span>
                  )}
                  {!wreck && info?.familyId === "cart" && cartSlotsUsed != null && !!cartCapacity && (
                    <span>Filled: {cartSlotsUsed}/{cartCapacity}</span>
                  )}
                  {source !== "vault" && info?.kind === "mount" && info?.carryCapacity != null && info.carryCapacity > 0 && mountCarryWeightUsed != null && (
                    <span>Carry: {mountCarryWeightUsed}/{info.carryCapacity}</span>
                  )}
                  {source === "vault" && info?.kind === "mount" && info?.carryCapacity != null && info.carryCapacity > 0 && (
                    <span>Carry: 0/{info.carryCapacity}</span>
                  )}
                </>
              }
            />
            {eatLocation && (
              <div className={styles.itemPopupActions}>
                <button type="button" className={styles.itemPopupActionButton} disabled={pending} onClick={eat}>
                  Eat ({info?.feeds === "soul" ? "heals Soul" : "heals Body"})
                </button>
              </div>
            )}
            {isChip && movable && (source === "character" ? (
              <ChipAction
                itemId={moveId}
                onPending={setPending}
                onPlayerDataUpdated={onPlayerDataUpdated}
                onJoined={() => {
                  pressed.current = false;
                  setJoined(true);
                }}
              />
            ) : (
              <p className={styles.itemPopupGathering}>Put together at home or at camp.</p>
            ))}
            {tome && movable && (source === "character" ? (
              <TomeAction
                itemId={moveId}
                onPending={setPending}
                onPlayerDataUpdated={onPlayerDataUpdated}
                onRead={() => {
                  pressed.current = false;
                  setReadTome(true);
                }}
              />
            ) : (
              <p className={styles.itemPopupGathering}>Read at home or at camp.</p>
            ))}
            {movable && source === "vault" && blockedBag && (
              <p className={styles.itemPopupAwayNotice}>Already equipped</p>
            )}
            {movable && source === "vault" && !blockedBag && (
              inAdventure ? (
                <p className={styles.itemPopupAwayNotice}>
                  {characterFirstName ? `${characterFirstName} is on the road` : "On the road"}
                </p>
              ) : (
                <>
                  {!!slotGroups.length && (
                    <div className={styles.itemPopupActions}>
                      {slotGroups.map((slots) => (
                        <button
                          key={slots.join("+")}
                          type="button"
                          className={styles.itemPopupActionButton}
                          disabled={pending}
                          onClick={() => equipFromPool(slots, stackSize > 1 ? owned : undefined)}
                        >
                          {slots.map((slot, i) => (
                            <Fragment key={slot}>
                              {i > 0 && " + "}
                              {formatSlotLabel(slot)}
                            </Fragment>
                          ))}
                        </button>
                      ))}
                    </div>
                  )}
                  {(stackSize > 1 || (!isInstance && owned > 1)) ? (
                    <TransferButtons
                      owned={owned}
                      pending={pending}
                      onPick={moveToHome}
                      destinationIcon={storageIcon}
                      destinationLabel={storageLabel}
                      amounts={RAW_RESOURCE_AMOUNTS}
                      showHalf
                      showInfinity={false}
                    />
                  ) : (
                    <div className={styles.itemPopupActions}>
                      <button
                        type="button"
                        className={styles.itemPopupBackpackButton}
                        disabled={pending}
                        onClick={() => moveToHome(1)}
                        aria-label={`Move to ${storageLabel}`}
                        title={`Move to ${storageLabel}`}
                      >
                        <div
                          role="img"
                          aria-label={storageLabel}
                          className={styles.itemPopupBackpackIcon}
                          style={{ backgroundImage: `url(${storageIcon})` }}
                        />
                      </button>
                    </div>
                  )}
                </>
              )
            )}
            {movable && source === "character" && isInstance && location === "body" && (
              (isContainer || info?.familyId?.endsWith("_mount") || info?.familyId?.endsWith("_companion")) ? (
                <div className={styles.itemPopupActions}>
                  {isContainer && otherSlotGroups.map((slots) => (
                    <button
                      key={slots.join("+")}
                      type="button"
                      className={styles.itemPopupActionButton}
                      disabled={pending}
                      onClick={() => equipToSlots(slots)}
                    >
                      {slots.map((slot, i) => (
                        <Fragment key={slot}>
                          {i > 0 && " + "}
                          {formatSlotLabel(slot)}
                        </Fragment>
                      ))}
                    </button>
                  ))}
                  {storageAccessible && (
                    <button
                      type="button"
                      className={styles.itemPopupBackpackButton}
                      disabled={pending}
                      onClick={isContainer
                        ? () => setConfirmMove({ label: storageLabel, action: unequipToStorage })
                        : unequipToStorage}
                      aria-label={`Move to ${storageLabel}`}
                      title={`Move to ${storageLabel}`}
                    >
                      <div role="img" aria-label={storageLabel} className={styles.itemPopupBackpackIcon} style={{ backgroundImage: `url(${storageIcon})` }} />
                    </button>
                  )}
                </div>
              ) : (
                <div className={styles.itemPopupActions}>
                  {otherSlotGroups.map((slots) => (
                    <button
                      key={slots.join("+")}
                      type="button"
                      className={styles.itemPopupActionButton}
                      disabled={pending}
                      onClick={() => equipToSlots(slots)}
                    >
                      {slots.map((slot, i) => (
                        <Fragment key={slot}>
                          {i > 0 && " + "}
                          {formatSlotLabel(slot)}
                        </Fragment>
                      ))}
                    </button>
                  ))}
                  {info?.backpackable && hasBackpackEquipped && (
                    <button type="button" className={styles.itemPopupBackpackButton} disabled={pending} onClick={unequipToBackpack} aria-label="Move to backpack" title="Move to backpack">
                      <div role="img" aria-label="Backpack" className={styles.itemPopupBackpackIcon} style={{ backgroundImage: `url(${BACKPACK_ACTION_ICON})` }} />
                    </button>
                  )}
                  {info?.backpackable && hasSaddlepackEquipped && (
                    <button type="button" className={styles.itemPopupBackpackButton} disabled={pending} onClick={unequipToSaddlepack} aria-label="Move to saddlepack" title="Move to saddlepack">
                      <div role="img" aria-label="Saddlepack" className={styles.itemPopupBackpackIcon} style={{ backgroundImage: `url(${SADDLEPACK_ACTION_ICON})` }} />
                    </button>
                  )}
                  {(cartCapacity ?? 0) > 0 && !isContainer && !info?.familyId?.endsWith("_mount") && !info?.familyId?.endsWith("_companion") && (
                    <button type="button" className={styles.itemPopupBackpackButton} disabled={pending} onClick={unequipToCart} aria-label="Move to cart" title="Move to cart">
                      <div role="img" aria-label="Cart" className={styles.itemPopupBackpackIcon} style={{ backgroundImage: `url(${CART_ACTION_ICON})` }} />
                    </button>
                  )}
                  {storageAccessible && stackSize > 1 && owned > 1 && (
                    <TransferButtons owned={owned} pending={pending}
                      onPick={unequipToStorageAmount}
                      destinationIcon={storageIcon} destinationLabel={storageLabel} amounts={RAW_RESOURCE_AMOUNTS} showHalf showInfinity={false} />
                  )}
                  {storageAccessible && !(stackSize > 1 && owned > 1) && (
                    <button type="button" className={styles.itemPopupBackpackButton} disabled={pending} onClick={unequipToStorage} aria-label={`Move to ${storageLabel}`} title={`Move to ${storageLabel}`}>
                      <div role="img" aria-label={storageLabel} className={styles.itemPopupBackpackIcon} style={{ backgroundImage: `url(${storageIcon})` }} />
                    </button>
                  )}
                </div>
              )
            )}
            {movable && source === "character" && isInstance && location !== "body" && (
              <div className={styles.itemPopupActions}>
                {slotGroups.map((slots) => (
                  <button
                    key={slots.join("+")}
                    type="button"
                    className={styles.itemPopupActionButton}
                    disabled={pending}
                    onClick={() => equipToSlots(slots)}
                  >
                    {slots.map((slot, i) => (
                      <Fragment key={slot}>
                        {i > 0 && " + "}
                        {formatSlotLabel(slot)}
                      </Fragment>
                    ))}
                  </button>
                ))}
                {storageAccessible && !inStorage && (
                  <button type="button" className={styles.itemPopupBackpackButton} disabled={pending}
                    onClick={location === "backpack" ? stowToStorage : location === "saddlepack" ? saddlepackToStorage : cartToStorage}
                    aria-label={`Move to ${storageLabel}`} title={`Move to ${storageLabel}`}>
                    <div role="img" aria-label={storageLabel} className={styles.itemPopupBackpackIcon} style={{ backgroundImage: `url(${storageIcon})` }} />
                  </button>
                )}
                {location !== "backpack" && info?.backpackable && hasBackpackEquipped && (
                  <button type="button" className={styles.itemPopupBackpackButton} disabled={pending}
                    onClick={inStorage ? stowToBackpack : location === "saddlepack" ? saddlepackToBackpack : cartToBackpack}
                    aria-label="Move to backpack" title="Move to backpack">
                    <div role="img" aria-label="Backpack" className={styles.itemPopupBackpackIcon} style={{ backgroundImage: `url(${BACKPACK_ACTION_ICON})` }} />
                  </button>
                )}
                {location !== "saddlepack" && info?.backpackable && hasSaddlepackEquipped && (
                  <button type="button" className={styles.itemPopupBackpackButton} disabled={pending}
                    onClick={inStorage ? stowToSaddlepackFromStorage : location === "backpack" ? stowToSaddlepack : cartToSaddlepack}
                    aria-label="Move to saddlepack" title="Move to saddlepack">
                    <div role="img" aria-label="Saddlepack" className={styles.itemPopupBackpackIcon} style={{ backgroundImage: `url(${SADDLEPACK_ACTION_ICON})` }} />
                  </button>
                )}
                {location !== "cart" && (cartCapacity ?? 0) > 0 && !isContainer && !info?.familyId?.endsWith("_mount") && !info?.familyId?.endsWith("_companion") && (
                  <button type="button" className={styles.itemPopupBackpackButton} disabled={pending}
                    onClick={inStorage ? stowToCartFromStorage : location === "backpack" ? stowToCartFromBackpack : stowToCartFromSaddlepack}
                    aria-label="Move to cart" title="Move to cart">
                    <div role="img" aria-label="Cart" className={styles.itemPopupBackpackIcon} style={{ backgroundImage: `url(${CART_ACTION_ICON})` }} />
                  </button>
                )}
                {!inAdventure && inStorage && (
                  <button type="button" className={styles.itemPopupBackpackButton} disabled={pending}
                    onClick={stowToVault}
                    aria-label="Move to vault" title="Move to vault">
                    <div role="img" aria-label="Vault" className={styles.itemPopupBackpackIcon} style={{ backgroundImage: `url(${VAULT_ACTION_ICON})` }} />
                  </button>
                )}
              </div>
            )}
            {movable && source === "character" && !isInstance && (inStorage || location === "backpack" || location === "saddlepack" || location === "cart") && (
              (stackSize > 1 || (!isInstance && owned > 1)) ? (
                <>
                  {!!slotGroups.length && (
                    <div className={styles.itemPopupActions}>
                      {slotGroups.map((slots) => (
                        <button
                          key={slots.join("+")}
                          type="button"
                          className={styles.itemPopupActionButton}
                          disabled={pending}
                          onClick={() => equipToSlots(slots, owned)}
                        >
                          {slots.map((slot, i) => (
                            <Fragment key={slot}>
                              {i > 0 && " + "}
                              {formatSlotLabel(slot)}
                            </Fragment>
                          ))}
                        </button>
                      ))}
                    </div>
                  )}
                  {storageAccessible && !inStorage && (
                    <TransferButtons owned={owned} pending={pending}
                      onPick={location === "backpack" ? unloadBalanceToStorage : location === "saddlepack" ? unloadBalanceFromSaddlepack : unloadBalanceFromCart}
                      destinationIcon={storageIcon} destinationLabel={storageLabel} amounts={RAW_RESOURCE_AMOUNTS} showHalf showInfinity={false} />
                  )}
                  {location !== "backpack" && hasBackpackEquipped && (
                    <TransferButtons owned={owned} pending={pending}
                      onPick={inStorage ? stowBalanceToBackpack : location === "saddlepack" ? moveBalanceSaddlepackToBackpack : moveBalanceCartToBackpack}
                      destinationIcon={BACKPACK_ACTION_ICON} destinationLabel="Backpack" amounts={RAW_RESOURCE_AMOUNTS} showHalf showInfinity={false} />
                  )}
                  {location !== "saddlepack" && hasSaddlepackEquipped && (
                    <TransferButtons owned={owned} pending={pending}
                      onPick={inStorage ? stowBalanceToSaddlepack : location === "backpack" ? moveBalanceBackpackToSaddlepack : moveBalanceCartToSaddlepack}
                      destinationIcon={SADDLEPACK_ACTION_ICON} destinationLabel="Saddlepack" amounts={RAW_RESOURCE_AMOUNTS} showHalf showInfinity={false} />
                  )}
                  {location !== "cart" && (cartCapacity ?? 0) > 0 && !isContainer && !info?.familyId?.endsWith("_mount") && !info?.familyId?.endsWith("_companion") && (
                    <TransferButtons owned={owned} pending={pending}
                      onPick={inStorage ? stowBalanceToCart : location === "backpack" ? moveBalanceBackpackToCart : moveBalanceSaddlepackToCart}
                      destinationIcon={CART_ACTION_ICON} destinationLabel="Cart" amounts={RAW_RESOURCE_AMOUNTS} showHalf showInfinity={false} />
                  )}
                  {!inAdventure && inStorage && (
                    <TransferButtons owned={owned} pending={pending}
                      onPick={stowBalanceToVault}
                      destinationIcon={VAULT_ACTION_ICON} destinationLabel="Vault" amounts={RAW_RESOURCE_AMOUNTS} showHalf showInfinity={false} />
                  )}
                </>
              ) : (
                <div className={styles.itemPopupActions}>
                  {slotGroups.map((slots) => (
                    <button
                      key={slots.join("+")}
                      type="button"
                      className={styles.itemPopupActionButton}
                      disabled={pending}
                      onClick={() => equipToSlots(slots)}
                    >
                      {slots.map((slot, i) => (
                        <Fragment key={slot}>
                          {i > 0 && " + "}
                          {formatSlotLabel(slot)}
                        </Fragment>
                      ))}
                    </button>
                  ))}
                  {storageAccessible && !inStorage && (
                    <button type="button" className={styles.itemPopupBackpackButton} disabled={pending}
                      onClick={() => (location === "backpack" ? unloadBalanceToStorage : location === "saddlepack" ? unloadBalanceFromSaddlepack : unloadBalanceFromCart)(1)}
                      aria-label={`Move to ${storageLabel}`} title={`Move to ${storageLabel}`}>
                      <div role="img" aria-label={storageLabel} className={styles.itemPopupBackpackIcon} style={{ backgroundImage: `url(${storageIcon})` }} />
                    </button>
                  )}
                  {location !== "backpack" && hasBackpackEquipped && (
                    <button type="button" className={styles.itemPopupBackpackButton} disabled={pending}
                      onClick={() => (inStorage ? stowBalanceToBackpack : location === "saddlepack" ? moveBalanceSaddlepackToBackpack : moveBalanceCartToBackpack)(1)}
                      aria-label="Move to backpack" title="Move to backpack">
                      <div role="img" aria-label="Backpack" className={styles.itemPopupBackpackIcon} style={{ backgroundImage: `url(${BACKPACK_ACTION_ICON})` }} />
                    </button>
                  )}
                  {location !== "saddlepack" && hasSaddlepackEquipped && (
                    <button type="button" className={styles.itemPopupBackpackButton} disabled={pending}
                      onClick={() => (inStorage ? stowBalanceToSaddlepack : location === "backpack" ? moveBalanceBackpackToSaddlepack : moveBalanceCartToSaddlepack)(1)}
                      aria-label="Move to saddlepack" title="Move to saddlepack">
                      <div role="img" aria-label="Saddlepack" className={styles.itemPopupBackpackIcon} style={{ backgroundImage: `url(${SADDLEPACK_ACTION_ICON})` }} />
                    </button>
                  )}
                  {location !== "cart" && (cartCapacity ?? 0) > 0 && !isContainer && !info?.familyId?.endsWith("_mount") && !info?.familyId?.endsWith("_companion") && (
                    <button type="button" className={styles.itemPopupBackpackButton} disabled={pending}
                      onClick={() => (inStorage ? stowBalanceToCart : location === "backpack" ? moveBalanceBackpackToCart : moveBalanceSaddlepackToCart)(1)}
                      aria-label="Move to cart" title="Move to cart">
                      <div role="img" aria-label="Cart" className={styles.itemPopupBackpackIcon} style={{ backgroundImage: `url(${CART_ACTION_ICON})` }} />
                    </button>
                  )}
                  {!inAdventure && inStorage && (
                    <button type="button" className={styles.itemPopupBackpackButton} disabled={pending}
                      onClick={() => stowBalanceToVault(1)}
                      aria-label="Move to vault" title="Move to vault">
                      <div role="img" aria-label="Vault" className={styles.itemPopupBackpackIcon} style={{ backgroundImage: `url(${VAULT_ACTION_ICON})` }} />
                    </button>
                  )}
                </div>
              )
            )}
          </>
        {confirmMove && (
          <div className={styles.containerMoveConfirm} onClick={(e) => e.stopPropagation()}>
            <p className={styles.containerMoveConfirmText}>
              Move all to {confirmMove.label} and unpack everything?
            </p>
            <div className={styles.containerMoveConfirmButtons}>
              <button
                type="button"
                className={`${styles.itemPopupActionButton} ${styles.containerMoveCancel}`}
                onClick={() => setConfirmMove(null)}
              >
                Cancel
              </button>
              <button
                type="button"
                className={`${styles.itemPopupActionButton} ${styles.containerMoveGo}`}
                disabled={pending}
                onClick={() => { setConfirmMove(null); confirmMove.action(); }}
              >
                Move
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
