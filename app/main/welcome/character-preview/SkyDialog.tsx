import { createPortal } from "react-dom";
import { plaqueFont } from "@/app/lib/plaqueFont";
import { GemGlints } from "../../GemGlints";
import { SkyMap } from "../SkyMap";
import { GiftClaim } from "./GiftClaim";
import { QuestStarClaim } from "./QuestStarClaim";
import { useModal } from "./useModal";
import styles from "./SkyDialog.module.css";

// The Sky of Souls over the whole screen, opened by the small map beside a hero's
// portrait - the only way to it from a hero's page. Its Close plaque, or Escape, closes
// it; a click anywhere else stays with the map.

/** One of Close's diamonds, as on the front page's gate plaque. */
function Gem({ side }: { side: "left" | "right" }) {
  return (
    <span className={`${styles.gemSpot} ${styles[side]}`} aria-hidden="true">
      <i className={styles.gem} />
      <GemGlints />
    </span>
  );
}

export function SkyDialog({ hero, version, onClaimed, onClose }: {
  hero: { id: string; birthsign: string; alive: boolean };
  version: number;
  /** After a quest star or a gift was claimed: the map is drawn again. */
  onClaimed: () => void;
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
          of the sky (a filled constellation): one to this hero. The map is drawn again after. */}
      <div className={styles.cards}>
        <QuestStarClaim heroId={hero.id} alive={hero.alive} onClaimed={onClaimed} />
        <GiftClaim heroId={hero.id} alive={hero.alive} version={version} onClaimed={onClaimed} />
      </div>
    </div>,
    document.body,
  );
}
