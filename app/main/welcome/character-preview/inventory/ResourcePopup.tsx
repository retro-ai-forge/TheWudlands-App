import { useEffect, useRef, useState } from "react";
import styles from "../CharacterTabs.module.css";
import type { ResourceTierInfo, RawPlayerData } from "./types";
import { RAW_RESOURCE_AMOUNTS, TransferButtons } from "./TransferButtons";
import { formatResourceLabel, getTierIndicator } from "./labels";
import { ItemIcon } from "./ItemIcon";
import { postJson, ITEM_POPUP_FLASH_MS, transferFailureMessage } from "./moves";

/** One quantity-picker row's target for ResourcePopup below - endpoint is
 * the last path segment under .../resources/{resourceId}/... */
export type ResourcePopupDestination = { key: string; icon: string; label: string; endpoint: string };

/** Opened by clicking a packed/home-stored resource tile (see PackedItemsRow and
 * HomeView's own resource strip) - a deliberately stripped-down sibling of
 * ItemDetailPopup: no cogwheel/salvage-destroy view (raw/processed
 * materials have no recipe of their own to salvage - they're what
 * salvaging something else already hands back), just a tier/name header
 * and one quantity-picker row (same as Party's Resources' own) per
 * available move destination. A backpack resource only ever has ONE
 * reachable destination at a time (vault OR home, whichever inAdventure
 * allows - see PackedItemsRow's own call), while a home resource can have
 * BOTH at once (backpack if equipped, vault if not inAdventure - see
 * HomeView's own call) - `destinations` covers either shape without the
 * component needing to know which popup it's in. */
export function ResourcePopup({
  resourceId,
  tierInfo,
  owned,
  characterId,
  onPlayerDataUpdated,
  onClose,
  destinations,
  urlPrefix,
}: {
  resourceId: string;
  tierInfo: ResourceTierInfo;
  owned: number;
  characterId: string;
  onPlayerDataUpdated?: (data: RawPlayerData) => void;
  onClose: () => void;
  destinations: ResourcePopupDestination[];
  urlPrefix?: string;
}) {
  const [pending, setPending] = useState(false);
  // Same failed-move flash as ItemDetailPopup's own (see
  // transferFailureMessage) - e.g. "Backpack full - remove items first."
  // when a home->backpack move can't fit, instead of just silently
  // re-enabling the row with no explanation.
  const [flashMessage, setFlashMessage] = useState<string | null>(null);
  const flashTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => {
    if (flashTimeoutRef.current) clearTimeout(flashTimeoutRef.current);
  }, []);
  const info = tierInfo[resourceId];
  const name = info?.name ?? formatResourceLabel(resourceId);

  const handlePick = async (endpoint: string, amount: number) => {
    setPending(true);
    setFlashMessage(null);
    const result = await postJson(
      `${urlPrefix ?? `/api/auth/me/characters/${characterId}/resources/${resourceId}`}/${endpoint}`,
      { amount }
    );
    if (result.ok) {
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
      return;
    }
    if (flashTimeoutRef.current) clearTimeout(flashTimeoutRef.current);
    setFlashMessage(transferFailureMessage(result.detail));
    flashTimeoutRef.current = setTimeout(() => setFlashMessage(null), ITEM_POPUP_FLASH_MS);
    setPending(false);
  };

  // Same stopPropagation reasoning as ItemDetailPopup's own handleClick -
  // this popup opens nested inside a backpack/home's own ItemDetailPopup
  // (via PackedItemsRow/HomeView), so an unguarded click here would bubble
  // up and close that one too.
  const handleClick = (e: React.MouseEvent<HTMLElement>) => {
    e.stopPropagation();
    if ((e.target as HTMLElement).closest("button")) return;
    onClose();
  };

  return (
    <div className={styles.itemPopupOverlay} onClick={handleClick}>
      <div className={styles.itemPopupCard}>
        {!!info?.tier && (
          <span className={styles.itemPopupTierBadge}>
            {getTierIndicator(info.tier)}
          </span>
        )}
        {/* Most resource families have no per-unit art and stay text-only
            (see ItemGrid's own resource tiles) - a handful (oil, arrow,
            bolt) carry real icon art and get the same treatment
            ItemDetailPopup gives a real item. */}
        {info?.icon && <ItemIcon icon={info.icon} alt={name} className={styles.itemPopupImg} />}
        <h3 className={styles.itemPopupName}>{owned} {name}</h3>
        <p className={`${styles.itemPopupDescription} ${flashMessage ? styles.itemPopupFlash : ""}`}>
          {flashMessage ?? (info?.description || "")}
        </p>
        {destinations.map((dest) => (
          <TransferButtons
            key={dest.key}
            owned={owned}
            pending={pending}
            onPick={(amount) => handlePick(dest.endpoint, amount)}
            destinationIcon={dest.icon}
            destinationLabel={dest.label}
            amounts={RAW_RESOURCE_AMOUNTS}
            showHalf
            showInfinity={false}
          />
        ))}
      </div>
    </div>
  );
}
