import { createPortal } from "react-dom";
import { plaqueFont } from "@/app/lib/plaqueFont";
import { GemGlints } from "../../GemGlints";
import { SkyMap } from "../SkyMap";
import { GiftClaim } from "./GiftClaim";
import { QuestStarClaim } from "./QuestStarClaim";
import { SkyTest } from "./SkyTest";
import { useModal } from "./useModal";
import type { RecentRun } from "../types";
import styles from "./SkyDialog.module.css";

// The Sky of Souls over the whole screen, opened by the small map beside a hero's
// portrait - the only way to it from a hero's page. Its Close plaque, or Escape, closes
// it; a click anywhere else stays with the map. Admins find their test buttons below it.

/** One of Close's diamonds, as on the front page's gate plaque. */
function Gem({ side }: { side: "left" | "right" }) {
  return (
    <span className={`${styles.gemSpot} ${styles[side]}`} aria-hidden="true">
      <i className={styles.gem} />
      <GemGlints />
    </span>
  );
}

export function SkyDialog({ hero, version, onTested, onClose }: {
  hero: { id: string; birthsign: string; alive: boolean };
  version: number;
  onTested: (hero: { weeksUsed?: number; recentRuns?: RecentRun[] }) => void;
  onClose: () => void;
}) {
  const box = useModal<HTMLDivElement>(onClose);

  return createPortal(
    <div ref={box} className={styles.backdrop} role="dialog" aria-modal="true" aria-labelledby="sky-title" tabIndex={-1}>
      <SkyMap hero={hero} version={version} full>
        <div className={styles.closeSpot}>
          <button type="button" className={`${styles.close} ${plaqueFont}`} onClick={onClose}>
            <Gem side="left" />
            Close
            <Gem side="right" />
          </button>
        </div>
      </SkyMap>
      {/* Quest stars waiting for a hero (the tutorial page): all of them to this one; a gift
          of the sky (a filled constellation): one to this hero. The map is drawn again after,
          as after a test. */}
      <div className={styles.cards}>
        <QuestStarClaim heroId={hero.id} alive={hero.alive} onClaimed={() => onTested({})} />
        <GiftClaim heroId={hero.id} alive={hero.alive} version={version} onClaimed={() => onTested({})} />
      </div>
      <div className={styles.tests}>
        <SkyTest characterId={hero.id} onChange={onTested} />
      </div>
    </div>,
    document.body,
  );
}
