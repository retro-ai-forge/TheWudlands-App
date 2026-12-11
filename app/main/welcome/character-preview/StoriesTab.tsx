import { useEffect, useRef, useState } from "react";
import storyGenres from "../../../../backend/data/story-genres.json";
import styles from "./CharacterTabs.module.css";
import type { RawPlayerData } from "./inventory/types";
import type { SlotCharacterSummary } from "../types";
import { ForagingSection } from "./ForagingSection";

// Try runs (backend routes/sky.py try_my_story, open to every player for a while): name a
// made-up story, pick its genre (its region in the sky) and whether it is free, Start
// Adventure, then end it - Success, Failure (came back), Ran away or Died (a red star; the
// hero doesn't really die). The end gives the story its star through the real sky record:
// openings, gifts, the free-story rule (one star per player ever), a week used and a run dot.
// The same name is the same story again. scripts/reset_try_runs.py takes it all back.

const BLOCKED_FLASH_MS = 2500;
const ENDINGS = [
  ["success", "Success"],
  ["alive", "Failure"],
  ["ran", "Ran away"],
  ["died", "Died"],
] as const;
type Ending = (typeof ENDINGS)[number][0];
const SHOWS: Record<Ending, string> = {
  success: "shines gold",
  alive: "is silver - you came back",
  ran: "is silver with a black dot - you ran",
  died: "is red - a death there (only on the map)",
};

/** The story being tried, kept for this browser tab so a reload or another tab of the page keeps it. */
interface TryStory { title: string; genre: string; free: boolean }
const tryKey = (characterId: string) => `wudlands-try-story-${characterId}`;
function readTry(characterId: string): TryStory {
  try {
    const saved = JSON.parse(sessionStorage.getItem(tryKey(characterId)) ?? "null");
    if (saved && typeof saved.title === "string") return { title: saved.title, genre: saved.genre || "adventure", free: !!saved.free };
  } catch {
    // no storage
  }
  return { title: "", genre: "adventure", free: false };
}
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
  const [story, setStory] = useState<TryStory>(() => readTry(character.id));
  const [told, setTold] = useState<string | null>(null);
  const [tried, setTried] = useState<string[]>([]);
  useEffect(() => {
    try {
      sessionStorage.setItem(tryKey(character.id), JSON.stringify(story));
    } catch {
      // no storage: kept while the page is open
    }
  }, [character.id, story]);
  // The names of the stories tried before: picked again, the same star.
  useEffect(() => {
    let live = true;
    fetch("/api/auth/me/sky", { credentials: "include" })
      .then((res) => (res.ok ? res.json() : null))
      .then((sky) => live && sky && setTried(
        (sky.stories ?? []).filter((s: { id: string }) => s.id.startsWith("test-")).map((s: { title: string }) => s.title),
      ))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [told]);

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

  const endAdventure = async (ending: Ending) => {
    if (pending) return;
    const title = story.title.trim();
    if (!title) {
      flashBlocked("Name the story first.");
      return;
    }
    setPending(true);
    setTold(null);
    try {
      const res = await fetch(`/api/auth/me/characters/${character.id}/in-adventure`, {
        method: "PATCH",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ inAdventure: false, reason: ending === "ran" ? "run_away" : "stop" }),
      });
      if (!res.ok) {
        flashBlocked("The adventure couldn't end. Please try again.");
        return;
      }
      onRestingChange(false);
      const run = await fetch("/api/auth/me/sky/try", {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ characterId: character.id, title, genre: story.genre, result: ending, free: story.free }),
      });
      const data = await run.json().catch(() => ({}));
      if (!run.ok) {
        setTold(typeof data.detail === "string" ? data.detail : "The run couldn't be recorded.");
      } else if (data.star === false) {
        setTold(`"${title}" is free and gave you its one star already: the run counts, but no new star.`);
      } else {
        setTold(`"${title}" ${SHOWS[ending]}. Open the star map beside the portrait to see it.`);
      }
      await refreshAfterToggle();
    } finally {
      setPending(false);
    }
  };

  const startAdventure = async () => {
    if (pending) return;
    if (!story.title.trim()) {
      flashBlocked("Name the story first.");
      return;
    }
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
        Try an adventure: name a story, start it, and end it the way you like - its star lights up in the
        sky. The same name is the same story again.
      </p>
      <div className={styles.tryStory}>
        <label>
          Story name
          <input
            value={story.title}
            maxLength={100}
            list={`try-stories-${character.id}`}
            placeholder="The Salt Bell"
            disabled={inAdventure || pending}
            onChange={(e) => setStory({ ...story, title: e.target.value })}
          />
        </label>
        <datalist id={`try-stories-${character.id}`}>
          {tried.map((t) => <option key={t} value={t} />)}
        </datalist>
        <label>
          Genre
          <select value={story.genre} disabled={inAdventure || pending} onChange={(e) => setStory({ ...story, genre: e.target.value })}>
            {storyGenres.categories.map((c) => (
              <optgroup key={c.title} label={c.title}>
                {c.genres.map((g) => <option key={g.id} value={g.id}>{g.id}</option>)}
              </optgroup>
            ))}
          </select>
        </label>
        <label className={styles.tryFree}>
          <input type="checkbox" checked={story.free} disabled={pending} onChange={(e) => setStory({ ...story, free: e.target.checked })} />
          Free story (one star per player, ever)
        </label>
      </div>
      <div className={styles.adventureToggleWrap}>
        {inAdventure ? (
          <div className={styles.adventureButtonPair}>
            {ENDINGS.map(([ending, label]) => (
              <button
                key={ending}
                type="button"
                className={`${styles.adventureToggleButton} ${ending === "ran" || ending === "died" ? styles.adventureToggleButtonRun : styles.adventureToggleButtonOn}`}
                onClick={() => void endAdventure(ending)}
                disabled={pending}
              >
                {label}
              </button>
            ))}
          </div>
        ) : (
          <button
            type="button"
            className={`${styles.adventureToggleButton} ${styles.adventureToggleButtonOff}`}
            onClick={() => void startAdventure()}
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
        {told && <p className={styles.tryTold} role="status">{told}</p>}
      </div>
      <p className={styles.placeholderNote}>
        Adventures {character.firstName} can enter will be listed here once story selection
        is wired up to the character sheet.
      </p>
      <ForagingSection character={character} isCrafting={isCrafting} onCharacterChanged={refreshAfterToggle} />
    </div>
  );
}
