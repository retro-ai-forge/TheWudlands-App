import type { ReactNode } from "react";
import styles from "../CharacterTabs.module.css";
import { burnLine, formatResourceLabel, getTierIndicator, foodLine } from "./labels";
import type { BlueprintTierInfo } from "./types";
import { ItemIcon } from "./ItemIcon";
import { runeLines } from "@/app/lib/runes";

/**
 * The display part of an item popup - tier badge, image, name, description,
 * what it helps gather, its slots and the size/AC meta row - without any of
 * ItemDetailPopup's inventory actions. Shared by ItemDetailPopup and the Soul
 * Creation blueprint preview so both show an item the same way. `meta`
 * replaces the default AC (full, by tier) and light-burn spans after Size.
 */
export function ItemInfoBody({
  info,
  name,
  heading,
  iconOverride,
  afterName,
  description,
  descriptionClassName,
  meta,
  wreck,
}: {
  info: BlueprintTierInfo[string] | undefined;
  /** Accessible name of the image. */
  name: string;
  /** The heading text - defaults to `name`. */
  heading?: ReactNode;
  iconOverride?: string;
  /** Rendered between the heading and the description. */
  afterName?: ReactNode;
  /** Replaces info.description. */
  description?: ReactNode;
  descriptionClassName?: string;
  meta?: ReactNode;
  /** Broken and only good for salvage: this text (condition.ts wreckText)
   * instead of its description, and no line about what it helps with, its slots or its armor class. */
  wreck?: string | null;
}) {
  const burn = wreck ? null : burnLine(info?.familyId, info?.tier);
  return (
    <>
      {!!info?.tier && <span className={styles.itemPopupTierBadge}>{getTierIndicator(info.tier)}</span>}
      {/* background-image div, not a real <img> - see ItemGrid's tile
          icon for why (mobile's native "save/share image" long-press
          menu targets the <img> tag itself). */}
      <ItemIcon icon={iconOverride ?? info?.icon} alt={name} className={styles.itemPopupImg} wreck={!!wreck} />
      <h3 className={styles.itemPopupName}>{heading ?? name}</h3>
      {afterName}
      <p className={`${styles.itemPopupDescription} ${descriptionClassName ?? ""}`}>
        {description ?? wreck ?? (info?.description || "")}
      </p>
      {!wreck && !!info?.gatheringBonuses?.length && (
        <p className={styles.itemPopupGathering}>
          Helps gather: {info.gatheringBonuses.map(formatResourceLabel).join(", ")}
        </p>
      )}
      {!wreck && !!info?.equipSlots?.length && (
        <p className={styles.itemPopupGathering}>
          Slot{info.equipSlots[0].length > 1 ? "s" : ""}: {info.equipSlots.map((g) => g.join(" + ")).join(" / ")}
        </p>
      )}
      {!!info?.foodKind && <p className={styles.itemPopupGathering}>{foodLine(info.foodKind, info.feeds)}</p>}
      {runeLines(info?.familyId).map((line) => (
        <p key={line} className={styles.itemPopupGathering}>
          {line}
        </p>
      ))}
      <div className={styles.itemPopupMeta}>
        <span>Size: {info?.sizeClass ?? "tiny"}</span>
        {meta ?? (
          <>
            {info?.armorClass != null && info.armorClass > 0 && <span>AC: {info.armorClass * (info.tier ?? 1)}</span>}
            {burn && <span>{burn}</span>}
          </>
        )}
      </div>
    </>
  );
}

/**
 * An item shown in place rather than as an overlay - the same card, size and
 * body (ItemInfoBody) as ItemDetailPopup, plus optional extra info lines
 * under it. Used by Soul Creation to preview what a starting blueprint makes.
 */
export function ItemInfoCard({
  extraLines,
  ...body
}: Parameters<typeof ItemInfoBody>[0] & { extraLines?: string[] }) {
  return (
    <div className={`${styles.itemPopupCard} ${styles.itemInfoCardInline}`}>
      <ItemInfoBody {...body} />
      {extraLines?.map((line) => (
        <p key={line} className={styles.itemPopupGathering}>
          {line}
        </p>
      ))}
    </div>
  );
}
