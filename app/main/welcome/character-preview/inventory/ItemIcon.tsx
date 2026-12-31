// An item's picture, and the icons of the places an item can move to.
import styles from "../CharacterTabs.module.css";
import shattered from "./ShatteredIcon.module.css";

const SHARDS = 13; // the pieces ShatteredIcon.module.css places

/** Every icon-rendering spot (ItemGrid's tile, BodyTab's equip slot,
 * ItemDetailPopup's larger image) shares this: an item with no icon
 * shows a dark "art coming soon" placeholder with a spinning loading ring,
 * rather than every call site duplicating the same check.
 *
 * The ring is a real SVG (viewBox-centered `<circle>`), not a CSS
 * border-trick div - a border-trick ring's usual centering technique
 * (`top/left: 50%` + a negative percentage `margin` to pull it back by
 * half its own size) is a known CSS quirk: percentage margins - even
 * margin-TOP/BOTTOM - always resolve against the containing block's
 * WIDTH, never its height, so it only happens to look centered in a
 * perfectly square box and drifts everywhere else (confirmed live in
 * both the equip slots and the grid tiles). A `<circle>` centered on its
 * own viewBox has no such quirk - it's centered by construction,
 * regardless of the box's aspect ratio. Its `stroke-width` is also in
 * SVG user units, which scale automatically with however large the
 * `<svg>` itself renders (no separate per-context override needed the
 * way a CSS border-width, which can't use a percentage at all, would
 * require - see the equip slots' own much larger range of sizes). */
export function ItemIcon({
  icon,
  alt,
  className,
  style,
  wreck = false,
}: {
  icon?: string | null;
  alt: string;
  className: string;
  style?: React.CSSProperties;
  /** Broken and only good for salvage (condition.ts isWreck): the picture as a shattered mirror. */
  wreck?: boolean;
}) {
  if (!icon) {
    return (
      <div role="img" aria-label={alt} className={`${className} ${styles.itemIconLoading}`} style={style}>
        <svg viewBox="0 0 32 32" className={styles.itemIconLoadingSpinner} aria-hidden="true">
          <circle cx="16" cy="16" r="12" className={styles.itemIconLoadingTrack} />
          <circle cx="16" cy="16" r="12" className={styles.itemIconLoadingArc} />
        </svg>
      </div>
    );
  }
  const picture = { backgroundImage: `url(${icon})` };
  if (wreck) {
    return (
      <div role="img" aria-label={`${alt}, broken`} className={className} style={style}>
        <span className={shattered.mirror}>
          {Array.from({ length: SHARDS }, (_, i) => (
            <span key={i} className={shattered.shard} style={picture} />
          ))}
        </span>
      </div>
    );
  }
  return (
    <div
      role="img"
      aria-label={alt}
      className={className}
      style={{ ...style, ...picture }}
    />
  );
}

// The item popup's own move-destination icons - one per carry location an
// item can end up in. Swapped in place of the old generic footer-tab icon
// (char-preview-inventory.png) previously reused here for "backpack".
// Exported so HomeView's own home-resources popup (ResourcePopup) can
// build the same "Backpack"/"Vault" destinations without a second copy of
// these paths.
export const BACKPACK_ACTION_ICON = "/images/character/backpack.png";

export const SADDLEPACK_ACTION_ICON = "/images/character/saddlebags.png";

export const VAULT_ACTION_ICON = "/images/character/vault.png";

export const HOME_ACTION_ICON = "/images/character/camp.png";

export const CAMP_ACTION_ICON = "/images/character/camp-inadventure.png";

export const MARKET_ACTION_ICON = "/images/character/market.png";

export const CART_ACTION_ICON = "/images/items/cart_t1.png";
