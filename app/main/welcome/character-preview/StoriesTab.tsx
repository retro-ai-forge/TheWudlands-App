import { useEffect, useRef, useState } from "react";
import styles from "./CharacterTabs.module.css";
import type { RawPlayerData } from "./VaultTab";
import type { SlotCharacterSummary } from "../types";
import { ForagingSection } from "./ForagingSection";
import { addTryRun, addTryWeek } from "./tryOut";

const BLOCKED_FLASH_MS = 2500;
export const REST_LOCATIONS = ["cave", "forest", "prairie", "ruin", "dungeon"] as const;

export function StoriesTab({
  character,
  onPlayerDataUpdated,
  resting,
  onRestingChange,
  restLocation,
  onRestLocationChange,
}: {
  character: SlotCharacterSummary;
  onPlayerDataUpdated?: (data: RawPlayerData) => void;
  resting: boolean;
  onRestingChange: (resting: boolean) => void;
  restLocation: string;
  onRestLocationChange: (location: string) => void;
}) {
  const [pending, setPending] = useState(false);
  const [blockedFlash, setBlockedFlash] = useState<string | null>(null);
  const flashTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => {
    if (flashTimeoutRef.current) clearTimeout(flashTimeoutRef.current);
  }, []);

  const inAdventure = character.availability.inAdventure;
  const isCrafting =
    !!character.crafting.activeCraft &&
    new Date(character.crafting.activeCraft.readyAt).getTime() > Date.now();
  const activeForage = character.foraging?.activeForage ?? null;
  // Out on a trip (timer still running, or back but not yet collected) -
  // adventures and foraging exclude each other, see ForagingSection.
  const isForaging = !!activeForage;

  const flashBlocked = (message: string) => {
    if (flashTimeoutRef.current) clearTimeout(flashTimeoutRef.current);
    setBlockedFlash(message);
    flashTimeoutRef.current = setTimeout(() => setBlockedFlash(null), BLOCKED_FLASH_MS);
  };

  const refreshAfterToggle = async () => {
    const res = await fetch(`/api/auth/me/characters/${character.id}/full`, { credentials: "include" });
    if (res.ok) {
      const data = await res.json();
      onPlayerDataUpdated?.({ characters: [data] });
    }
  };

  const endAdventure = async (reason: "stop" | "run_away") => {
    if (pending) return;
    setPending(true);
    try {
      const res = await fetch(`/api/auth/me/characters/${character.id}/in-adventure`, {
        method: "PATCH",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ inAdventure: false, reason }),
      });
      if (res.ok) {
        onRestingChange(false);
        await refreshAfterToggle();
      }
    } finally {
      setPending(false);
    }
  };

  const startAdventure = async () => {
    if (pending) return;
    if (isCrafting) {
      flashBlocked("Still crafting \u2014 can't start a story yet.");
      return;
    }
    if (isForaging) {
      flashBlocked("Out foraging \u2014 collect the finds before starting a story.");
      return;
    }
    setPending(true);
    try {
      const res = await fetch(`/api/auth/me/characters/${character.id}/in-adventure`, {
        method: "PATCH",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ inAdventure: true }),
      });
      if (res.ok) {
        await refreshAfterToggle();
      } else if (res.status === 400) {
        const detail = (await res.json().catch(() => null))?.detail;
        flashBlocked(typeof detail === "string" ? detail : "Can't start a story right now.");
      }
    } finally {
      setPending(false);
    }
  };

  const toggleResting = async () => {
    if (pending) return;
    const newResting = !resting;
    setPending(true);
    try {
      const res = await fetch(`/api/auth/me/characters/${character.id}/resting`, {
        method: "PATCH",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ resting: newResting, location: newResting ? restLocation : null }),
      });
      if (res.ok) {
        onRestingChange(newResting);
        await refreshAfterToggle();
      }
    } finally {
      setPending(false);
    }
  };

  return (
    <div className={styles.panel}>
      <p className={styles.placeholderNote}>
        Enter and leave adventures to test items in home.
      </p>
      <div className={styles.adventureToggleWrap}>
        {inAdventure ? (
          <div className={styles.adventureButtonPair}>
            <button
              type="button"
              className={`${styles.adventureToggleButton} ${styles.adventureToggleButtonOn}`}
              onClick={() => { addTryWeek(character.id); addTryRun(character.id, "alive"); endAdventure("stop"); }}
              disabled={pending}
            >
              Stop Adventure
            </button>
            <button
              type="button"
              className={`${styles.adventureToggleButton} ${styles.adventureToggleButtonRun}`}
              onClick={() => { addTryWeek(character.id); addTryRun(character.id, "ran"); endAdventure("run_away"); }}
              disabled={pending}
            >
              Run Away
            </button>
          </div>
        ) : (
          <button
            type="button"
            className={`${styles.adventureToggleButton} ${styles.adventureToggleButtonOff}`}
            onClick={() => { addTryWeek(character.id); startAdventure(); }}
            disabled={pending}
          >
            Start Adventure
          </button>
        )}
        <button
          type="button"
          className={`${styles.adventureToggleButton} ${styles.restButton} ${resting ? styles.restButtonOn : ""} ${inAdventure && !resting ? styles.restButtonActive : ""}`}
          disabled={!inAdventure || pending}
          onClick={toggleResting}
        >
          {resting ? "End Rest" : "Start Rest"}
        </button>
        <div className={`${styles.restLocationGroup} ${resting ? styles.restLocationGroupActive : ""}`}>
          {REST_LOCATIONS.map((loc) => (
            <label key={loc} className={`${styles.restRadioLabel} ${restLocation === loc && resting ? styles.restRadioLabelSelected : ""}`}>
              <input
                type="radio"
                name="restLocation"
                className={styles.restRadioInput}
                value={loc}
                checked={restLocation === loc}
                disabled={!resting}
                onChange={(e) => onRestLocationChange(e.target.value)}
              />
              {loc.charAt(0).toUpperCase() + loc.slice(1)}
            </label>
          ))}
        </div>
        {blockedFlash && (
          <p className={styles.inAdventureToggleFlash} role="status">
            {blockedFlash}
          </p>
        )}
      </div>
      <p className={styles.placeholderNote}>
        Adventures {character.firstName} can enter will be listed here once story selection
        is wired up to the character sheet.
      </p>
      <ForagingSection character={character} isCrafting={isCrafting} onCharacterChanged={refreshAfterToggle} />
    </div>
  );
}
