import styles from "../CharacterTabs.module.css";

export const TRANSFER_AMOUNTS = [1, 2, 5, 10, 20, 50] as const;

// Tools' own quantity row keeps the full TRANSFER_AMOUNTS (drawing from a
// shared pool that can hold hundreds of units), but every resource/
// processed-material move (Party's Resources' own row, and a single
// packed/home-stored resource's popup - see ResourcePopup) drops 50 - at
// typical backpack/home quantities it's rarely reachable anyway, and the
// shorter row reads cleaner.
// Raw/processed materials and stackable itemBalances rows alike - a
// genuine resource/itemBalance row always pairs with a destinationIcon
// (see TransferButtons' own comment), so the ∞ button is redundant there
// and gets swapped for a plain "40" instead (a full raw-material backpack
// slot's worth - see the README's own Stacking Limits table), rather than
// showing two buttons that both mean "move everything".
export const RAW_RESOURCE_AMOUNTS = [1, 5, 10, 50] as const;

/** The row of quick-transfer quantity buttons revealed under a clicked resource/tool row. */
export function TransferButtons({
  owned,
  pending,
  onPick,
  destinationIcon,
  destinationLabel = "Backpack",
  amounts = TRANSFER_AMOUNTS,
  showInfinity = true,
  showHalf = false,
}: {
  owned: number;
  pending: boolean;
  onPick: (amount: number) => void;
  destinationIcon?: string;
  destinationLabel?: string;
  amounts?: readonly number[];
  showInfinity?: boolean;
  showHalf?: boolean;
}) {
  return (
    <div className={styles.transferButtons}>
      <div className={styles.transferLineBreak} />
      {amounts.map((amount) => (
        <button
          key={amount}
          type="button"
          className={styles.transferButton}
          disabled={pending || amount > owned}
          onClick={(e) => {
            e.stopPropagation();
            onPick(amount);
          }}
        >
          {amount}
        </button>
      ))}
      {showHalf && (
        <button
          type="button"
          className={styles.transferButton}
          disabled={pending || owned < 2}
          onClick={(e) => {
            e.stopPropagation();
            onPick(Math.floor(owned / 2));
          }}
        >
          <span style={{ fontSize: "1.15rem" }}>½</span>
        </button>
      )}
      {destinationIcon && (
        <button
          type="button"
          aria-label={destinationLabel}
          title={destinationLabel}
          className={styles.transferDestinationIcon}
          style={{ backgroundImage: `url(${destinationIcon})` }}
          disabled={pending || owned <= 0}
          onClick={(e) => {
            e.stopPropagation();
            onPick(owned);
          }}
        />
      )}
      {showInfinity && (
        <button
          type="button"
          className={styles.transferButton}
          disabled={pending || owned <= 0}
          onClick={(e) => {
            e.stopPropagation();
            onPick(owned);
          }}
        >
          <span className={styles.itemPopupInfinityGlyph}>∞</span>
        </button>
      )}
    </div>
  );
}
