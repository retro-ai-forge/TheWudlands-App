import { useState, type MouseEvent } from "react";
import { createPortal } from "react-dom";
import { PROFESSIONS, PROFESSION_RAW_FAMILIES } from "@/app/lib/characterOptions";
import baseLevelsData from "../../../../backend/data/base-levels.json";
import type { SlotCharacterSummary } from "../types";
import type { RawPlayerData } from "./inventory/types";
import { useModal } from "./useModal";
import styles from "./ProfessionsDialog.module.css";

// A hero's professions over the whole screen, opened by the picture button beside the
// portrait (StatsTab): a card each - its seal, level and XP toward the next level, the raw
// materials it works, and making it the prime one. A click anywhere but on Make prime, or
// Escape, closes it; the Close button shows only when the keyboard reaches it. The seals are drawn initials until there are pictures.

type Slot = "prof1" | "prof2" | "prof3";

const LEVELS = baseLevelsData.levels;

const SLOTS: [Slot, "lvl1" | "lvl2" | "lvl3", "exp1" | "exp2" | "exp3"][] = [
  ["prof1", "lvl1", "exp1"],
  ["prof2", "lvl2", "exp2"],
  ["prof3", "lvl3", "exp3"],
];

function familyName(id: string) {
  return id.split("_").map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(" ");
}

/** How far toward the next level (0-1) and that level's XP; null at the top level. */
function progress(lvl: number, exp: number): { share: number; next: number | null } {
  const here = LEVELS.find((l) => l.level === lvl)?.XP ?? 0;
  const next = LEVELS.find((l) => l.level === lvl + 1)?.XP;
  if (next === undefined) return { share: 1, next: null };
  return { share: Math.min(1, Math.max(0, (exp - here) / (next - here))), next };
}

export function ProfessionsDialog({ character, onPlayerDataUpdated, onClose }: {
  character: SlotCharacterSummary;
  onPlayerDataUpdated?: (data: RawPlayerData) => void;
  onClose: () => void;
}) {
  const box = useModal<HTMLDivElement>(onClose);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  const p = character.profession;
  const prime: Slot = (["prof1", "prof2", "prof3"] as string[]).includes(p.prime) ? (p.prime as Slot) : "prof1";
  const cards = SLOTS
    .flatMap(([slot, lvl, exp]) => {
      const info = PROFESSIONS.find((x) => x.id === p[slot]);
      return info ? [{ slot, info, lvl: p[lvl], exp: p[exp] }] : [];
    })
    .sort((a, b) => Number(b.slot === prime) - Number(a.slot === prime));
  const classes = [
    { name: character.classes.class1, lvl: character.classes.lvl1 },
    { name: character.classes.class2, lvl: character.classes.lvl2 },
  ].filter((c) => c.name && c.name !== "none");

  const makePrime = async (slot: Slot) => {
    if (busy) return;
    setBusy(true);
    setFailed(false);
    try {
      const res = await fetch(`/api/auth/me/characters/${character.id}/profession/prime`, {
        method: "PATCH",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ slot }),
      });
      if (!res.ok) throw new Error(String(res.status));
      onPlayerDataUpdated?.(await res.json());
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  };

  const onClick = (e: MouseEvent<HTMLDivElement>) => {
    if (!(e.target as Element).closest("[data-keep-open]")) onClose();
  };

  return createPortal(
    <div ref={box} className={styles.backdrop} role="dialog" aria-modal="true" aria-labelledby="professions-title" tabIndex={-1} onClick={onClick}>
      <div className={styles.page}>
        <button type="button" className={styles.close} onClick={onClose}>Close</button>
        <h2 id="professions-title" className={styles.title}>Professions</h2>
        <p className={styles.intro}>
          Earn profession XP by producing goods made with the materials listed on its card. Your
          selected <b>prime</b> profession also gets the bonus XP when you finish an item from a
          blueprint.
        </p>
        {failed && <p className={styles.error} role="alert">That didn&apos;t work - please try again.</p>}
        <div className={styles.cards}>
          {cards.map(({ slot, info, lvl, exp }) => {
            const { share, next } = progress(lvl, exp);
            const isPrime = slot === prime;
            return (
              <article key={slot} className={isPrime ? `${styles.card} ${styles.prime}` : styles.card}>
                <span className={styles.seal} aria-hidden="true">{info.name.charAt(0)}</span>
                <div className={styles.head}>
                  <h3 className={styles.name}>{info.name}</h3>
                  {isPrime ? (
                    <span className={styles.primeTag}>Prime</span>
                  ) : (
                    <button type="button" className={styles.makePrime} data-keep-open disabled={busy} onClick={() => makePrime(slot)}>
                      Make prime
                    </button>
                  )}
                </div>
                <div className={styles.level}>
                  <span>Lvl {lvl}</span>
                  <span
                    className={styles.xpBar}
                    role="img"
                    aria-label={next === null ? "Highest level" : `${Math.floor(share * 100)}% of the way to level ${lvl + 1}`}
                  >
                    <i style={{ width: `${share * 100}%` }} />
                  </span>
                  <span className={styles.xp}>
                    {exp.toLocaleString()}{next !== null && <> / {next.toLocaleString()}</>} XP
                  </span>
                </div>
                <ul className={styles.raws} aria-label="Raw materials">
                  {(PROFESSION_RAW_FAMILIES[info.id] ?? []).map((family) => (
                    <li key={family}>
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={`/images/items/${family}_t1.png`} alt="" />
                      <span>{familyName(family)}</span>
                    </li>
                  ))}
                </ul>
                <p className={styles.text}>{info.description}</p>
              </article>
            );
          })}
          {classes.map((c) => (
            <article key={c.name} className={styles.card}>
              <span className={styles.seal} aria-hidden="true">{c.name.charAt(0).toUpperCase()}</span>
              <div className={styles.head}>
                <h3 className={styles.name}>{c.name}</h3>
                <span className={styles.classTag}>Class</span>
              </div>
              <div className={styles.level}><span>Lvl {c.lvl}</span></div>
            </article>
          ))}
        </div>
      </div>
    </div>,
    document.body,
  );
}
