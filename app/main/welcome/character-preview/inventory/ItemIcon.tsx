// An item's picture, and the icons of the places an item can move to.
import styles from "../CharacterTabs.module.css";

// No dedicated art yet for every item family - most still fall back to
// this generic placeholder (matches item-inventory-properties.json's own
// former family-level default before per-tier art started landing there).
// Exported so BodyTab's equip-slot icons fall back to the exact same
// placeholder instead of duplicating the path.
const FALLBACK_ITEM_ICON = "/images/items/xxx.png";

/** Every icon-rendering spot (ItemGrid's tile, BodyTab's equip slot,
 * ItemDetailPopup's larger image) shares this: a family with no real art
 * yet (icon missing, or still FALLBACK_ITEM_ICON's own generic image)
 * shows a dark "art coming soon" placeholder with a spinning loading ring
 * instead of that generic picture, rather than every call site
 * duplicating the same check.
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
}: {
  icon?: string | null;
  alt: string;
  className: string;
  style?: React.CSSProperties;
}) {
  if (!icon || icon === FALLBACK_ITEM_ICON) {
    return (
      <div role="img" aria-label={alt} className={`${className} ${styles.itemIconLoading}`} style={style}>
        <svg viewBox="0 0 32 32" className={styles.itemIconLoadingSpinner} aria-hidden="true">
          <circle cx="16" cy="16" r="12" className={styles.itemIconLoadingTrack} />
          <circle cx="16" cy="16" r="12" className={styles.itemIconLoadingArc} />
        </svg>
      </div>
    );
  }
  return (
    <div
      role="img"
      aria-label={alt}
      className={className}
      style={{ ...style, backgroundImage: `url(${icon})` }}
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
