import type { RuneKind } from "@/app/lib/runes";
import { runeOf } from "@/app/lib/runes";
import styles from "./SoulPage.module.css";

// What each kind sits in (ARCHITECTURE.md "The look of the soul page with
// runes"): the stone's and the holder's width in percent of the page, the
// stone's middle in percent of the holder's picture, and that picture's shape.
const HOLDERS: Record<RuneKind, { back: string; front: string; stone: number; width: number; x: number; y: number; shape: string }> = {
  scratched: { back: "witch_binding", front: "witch_binding", stone: 20, width: 28.7, x: 51.2, y: 46.5, shape: "301 / 443" },
  general: { back: "ribcage_back", front: "ribcage_front", stone: 20, width: 28.9, x: 58.2, y: 47.6, shape: "306 / 431" },
  great: { back: "silver_thorns_back", front: "silver_thorns_front", stone: 25, width: 34.8, x: 43.4, y: 40.9, shape: "309 / 465" },
};

// Some stones are drawn smaller than the rest: enlarged, so all look alike.
const EVEN: Record<string, number> = {
  rune_life_5: 1.18,
  rune_shadow_5: 1.15,
  rune_motion_6: 1.14,
  rune_motion_5: 1.12,
  rune_shadow_6: 1.12,
  rune_force_6: 1.1,
  rune_force_5: 1.09,
  rune_mind_6: 1.09,
  rune_mind_5: 1.08,
  rune_life_6: 1.08,
  rune_craft_6: 1.08,
};

/** A rune in its holder over a place of the soul page: the holder's back, the
 *  stone, the holder's front, so the claws grip it. `faint`: only tried. */
export function BoundRune({ itemId, icon, top, left, faint = false }: {
  itemId: string;
  icon: string | undefined;
  top: number;
  left: number;
  faint?: boolean;
}) {
  const rune = runeOf(itemId);
  if (!rune) return null;
  const { back, front, stone, width, x, y, shape } = HOLDERS[rune.kind];
  return (
    <div
      className={`${styles.holder} ${faint ? styles.faint : ""}`}
      style={{ top: `${top}%`, left: `${left}%`, width: `${width}%`, aspectRatio: shape, transform: `translate(-${x}%, -${y}%)` }}
      aria-hidden="true"
    >
      {/* eslint-disable @next/next/no-img-element -- small layered pictures */}
      <img src={`/images/rune/holder/${back}.png`} alt="" />
      {icon && (
        <img
          src={icon}
          alt=""
          className={styles.stone}
          style={{ left: `${x}%`, top: `${y}%`, width: `${(stone / width) * 100 * (EVEN[itemId] ?? 1)}%` }}
        />
      )}
      <img src={`/images/rune/holder/${front}.png`} alt="" />
      {/* eslint-enable @next/next/no-img-element */}
    </div>
  );
}
