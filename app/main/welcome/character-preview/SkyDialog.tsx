import type { MouseEvent } from "react";
import { createPortal } from "react-dom";
import { DISC_SHARE, SkyMap } from "../SkyMap";
import { SkyTest } from "./SkyTest";
import { useModal } from "./useModal";
import type { RecentRun } from "../types";
import styles from "./SkyDialog.module.css";

// The Sky of Souls over the whole screen, opened by the small map beside a hero's
// portrait - the only way to it from a hero's page. A click outside the blue discs, or
// Escape, closes it; what is clicked on the discs (a star, a figure) stays with the map.
// Admins find their test buttons below it.

export function SkyDialog({ hero, version, onTested, onClose }: {
  hero: { id: string; birthsign: string; alive: boolean };
  version: number;
  onTested: (hero: { weeksUsed?: number; recentRuns?: RecentRun[] }) => void;
  onClose: () => void;
}) {
  const box = useModal<HTMLDivElement>(onClose);

  const onClick = (e: MouseEvent<HTMLDivElement>) => {
    const target = e.target as Element;
    if (target.closest("[data-keep-open]")) return;
    const disc = target.closest("[data-disc]");
    if (disc) {
      const b = disc.getBoundingClientRect();
      const far = Math.hypot(e.clientX - (b.left + b.width / 2), e.clientY - (b.top + b.height / 2));
      if (far <= (b.width / 2) * DISC_SHARE) return;
    }
    onClose();
  };

  return createPortal(
    <div ref={box} className={styles.backdrop} role="dialog" aria-modal="true" aria-labelledby="sky-title" tabIndex={-1} onClick={onClick}>
      <button type="button" className={styles.close} onClick={onClose}>Close</button>
      <SkyMap hero={hero} version={version} full />
      <div data-keep-open className={styles.tests}>
        <SkyTest characterId={hero.id} onChange={onTested} />
      </div>
    </div>,
    document.body,
  );
}
