import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import styles from "../CharacterTabs.module.css";
import type { RawPlayerData } from "./types";
import type { PostJsonResult } from "./moves";

const DESTROY_HOLD_MS = 1000;

// The fill's own solid color at hold-progress `t` (0-1) - gold deepening
// through the app's own red (#c0453a) to blood red right as the hold
// completes, matching .tabRowButtonActive's gold glow (#e6b85c) at the
// start. A live color swap on one growing bar, not a fixed gradient image
// revealed underneath it - see the render below.
function destroyFillColor(t: number): string {
  const GOLD: [number, number, number] = [230, 184, 92];
  const RED: [number, number, number] = [192, 69, 58];
  const BLOOD_RED: [number, number, number] = [107, 0, 0];
  const clamped = Math.min(1, Math.max(0, t));
  const [from, to, localT] =
    clamped <= 0.55 ? [GOLD, RED, clamped / 0.55] : [RED, BLOOD_RED, (clamped - 0.55) / 0.45];
  const [r, g, b] = from.map((c, i) => Math.round(c + (to[i] - c) * localT));
  return `rgb(${r}, ${g}, ${b})`;
}

// The salvage hold bar's own fill (the Salvage All popup, ChopBlockPopup) - same
// gold start as destroyFillColor, but deepening into the app's own
// "healthy/recovered" green (the color family of QUALITY_STATE_COLORS.new)
// instead of red, so a beneficial action never reads as a warning.
function salvageFillColor(t: number): string {
  const GOLD: [number, number, number] = [230, 184, 92];
  const GREEN: [number, number, number] = [90, 156, 74];
  const clamped = Math.min(1, Math.max(0, t));
  const [r, g, b] = GOLD.map((c, i) => Math.round(c + (GREEN[i] - c) * clamped));
  return `rgb(${r}, ${g}, ${b})`;
}

/** A standalone hold-to-confirm popup - "Burn All"/"Move all to backpack"
 * on the home page (see HomeView.tsx's campfire_lit.png/dropped.png).
 * Reuses ItemDetailPopup's exact hold-bar visual language (label +
 * progress track/fill + icon, same DESTROY_HOLD_MS duration) rather than
 * a second copy of that mechanic - just standalone instead of nested
 * inside one item's own salvage/destroy view, and the icon is an actual
 * image (the same one that opened this popup) instead of an emoji. */
export function HoldActionPopup({
  headline,
  children,
  overlayClassName,
  cardClassName,
  iconClassName,
  label,
  subtitle,
  icon,
  tone,
  disabled = false,
  characterId,
  onConfirm,
  onPlayerDataUpdated,
  onClose,
}: {
  headline: string;
  /** Extra content between the headline and the hold bar - e.g. the
   * chopping block's own scrollable checklist of what's about to be
   * salvaged (see HomeView.tsx's ChopBlockPopup). Scrolls internally
   * inside its own flex-grown wrapper if it's tall enough to need to
   * (see the children wrapper's own inline flex styling below) - the
   * hold bar/icon below it always stays on screen either way, never
   * pushed off by a long list. */
  children?: ReactNode;
  /** Extra class appended to .itemPopupOverlay - HomeView's own
   * ChopBlockPopup passes .chopBlockOverlay to shrink the usual top/
   * bottom screen margin, since its own scrollable checklist benefits
   * from using as much of the viewport as possible. */
  overlayClassName?: string;
  /** Extra class appended to .itemPopupCard - paired with
   * overlayClassName above (HomeView's own .chopBlockCard raises the
   * card's own max-height to match the shrunk overlay margin). */
  cardClassName?: string;
  /** Extra class appended to .holdActionIcon - HomeView's own
   * ChopBlockPopup passes .chopBlockIcon to size the chopping block
   * icon down from the other two popups' shared default. */
  iconClassName?: string;
  /** The hold bar's own label, e.g. "Hold to cast things into flames". */
  label: string;
  /** Short helper text shown between the progress bar and the icon. */
  subtitle?: string;
  /** Image shown inside the hold bar - HomeView passes the same
   * campfire_lit.png/dropped.png icon the player just clicked. Sized to
   * fill the same width as the progress bar above it (see
   * .holdActionIcon) - a real icon reads better big here than a small
   * one would, unlike .destroyIcon's own single-glyph emoji. */
  icon: string;
  /** "destroy": red-deepening fill (destroyFillColor), shown on a
   * permanent, unrecoverable action. "salvage": gold-to-green fill
   * (salvageFillColor), shown on a beneficial one. */
  tone: "destroy" | "salvage" | "move";
  /** Prevents starting the hold at all (e.g. the chopping block's own
   * checklist hasn't loaded yet, or nothing on it is checked) - the icon
   * stays visible but dimmed, same as ItemDetailPopup's own disabled
   * buttons elsewhere, rather than hiding it outright. */
  disabled?: boolean;
  /** When set, a lightweight {ok:true} response triggers a single-char
   * re-fetch via /full instead of passing the raw payload through. */
  characterId?: string;
  /** Fires once the hold completes - same PostJsonResult shape postJson
   * returns, so the caller can just wrap its own fetch in that helper. */
  onConfirm: () => Promise<PostJsonResult>;
  onPlayerDataUpdated?: (data: RawPlayerData) => void;
  onClose: () => void;
}) {
  const [progress, setProgress] = useState(0);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const rafRef = useRef<number | null>(null);

  const reset = () => {
    if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
    rafRef.current = null;
    setProgress(0);
  };
  useEffect(() => reset, []);

  const run = async () => {
    setPending(true);
    const result = await onConfirm();
    if (!result.ok) {
      setPending(false);
      setError(
        tone === "destroy"
          ? "Couldn't burn that."
          : tone === "move"
            ? "Nothing to move."
            : "Couldn't salvage that.",
      );
      reset();
      return;
    }
    if (result.data?.characters) {
      onPlayerDataUpdated?.(result.data);
    } else if (characterId) {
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

  const tick = (startedAt: number) => {
    const next = Math.min(1, (performance.now() - startedAt) / DESTROY_HOLD_MS);
    setProgress(next);
    if (next >= 1) {
      run();
      return;
    }
    rafRef.current = requestAnimationFrame(() => tick(startedAt));
  };

  const startHold = () => {
    if (pending || disabled) return;
    setError(null);
    const startedAt = performance.now();
    rafRef.current = requestAnimationFrame(() => tick(startedAt));
  };
  const cancelHold = () => {
    if (pending) return;
    reset();
  };

  // Unlike ItemDetailPopup's own destroy/salvage bar (where the whole
  // .destroySection - label, track, and icon together - is the hold
  // target), only the icon itself starts/holds the fill here - a plain
  // click anywhere else on the card, including the label/track, dismisses
  // the popup instead.
  const handleClick = (e: React.MouseEvent<HTMLElement>) => {
    e.stopPropagation();
    if ((e.target as HTMLElement).closest(`.${styles.holdActionIcon}`)) return;
    onClose();
  };

  return (
    <div
      className={overlayClassName ? `${styles.itemPopupOverlay} ${overlayClassName}` : styles.itemPopupOverlay}
      onClick={handleClick}
    >
      <div
        className={
          cardClassName
            ? `${styles.itemPopupCard} ${styles.salvageDestroyCard} ${cardClassName}`
            : `${styles.itemPopupCard} ${styles.salvageDestroyCard}`
        }
      >
        <h3 className={styles.itemPopupName}>{headline}</h3>
        {/* stopPropagation, not another handleClick exemption - `children`
            can hold arbitrary interactive content (ChopBlockPopup's own
            checkbox list), so a click anywhere in there - checking a box,
            selecting text, whatever - should just do its own thing rather
            than bubbling up and being treated as a dismiss click. flex
            column + flex:1/min-height:0 so whichever of children's own
            elements wants to grow and scroll (ChopBlockPopup's own
            .chopBlockList) actually can, within whatever room
            .itemPopupCard's own max-height leaves once the headline/hold
            bar/error above and below it are accounted for. */}
        {children && (
          <div
            style={{ width: "100%", display: "flex", flexDirection: "column", flex: "1 1 auto", minHeight: 0 }}
            onClick={(e) => e.stopPropagation()}
          >
            {children}
          </div>
        )}
        <div className={styles.destroySection}>
          <p className={styles.destroyLabel}>{label}</p>
          <div className={styles.destroyProgressTrack}>
            <div
              className={styles.destroyProgressFill}
              style={{
                width: `${progress * 100}%`,
                backgroundColor: tone === "destroy" ? destroyFillColor(progress) : salvageFillColor(progress),
              }}
            />
          </div>
          {subtitle && <p className={styles.destroyLabel} style={{ fontSize: "0.7rem", marginTop: "0.2rem", color: "#d4a060" }}>{subtitle}</p>}
          <div
            role="button"
            tabIndex={0}
            title={label}
            aria-label={label}
            className={[
              styles.holdActionIcon,
              iconClassName,
              disabled ? styles.holdActionIconDisabled : "",
            ]
              .filter(Boolean)
              .join(" ")}
            style={{ backgroundImage: `url(${icon})` }}
            onPointerDown={(e) => {
              e.preventDefault();
              startHold();
            }}
            onPointerUp={cancelHold}
            onPointerLeave={cancelHold}
            onPointerCancel={cancelHold}
            onContextMenu={(e) => e.preventDefault()}
          />
        </div>
        {error && <p className={styles.destroyError}>{error}</p>}
      </div>
    </div>
  );
}
