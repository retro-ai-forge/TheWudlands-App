import { useEffect, useState, type FormEvent } from "react";
import storyGenres from "../../../../backend/data/story-genres.json";
import type { Sky, StoryStar } from "@/app/lib/sky";
import type { RecentRun } from "../types";
import styles from "./SkyTest.module.css";

// Below a hero's star map, for admins only (the server checks again): let this hero
// "live" a story, to try the map before adventures open. The same id updates the same
// star. Only the player's own map and the hero's record change - the hero doesn't die of it,
// nothing is won or lost (routes /me/sky/test); each Send uses one of the hero's 52 weeks,
// joins their last 13 runs and keeps how they ended the story (story_history); Clear tests
// takes all of it back (and, with only tests in the sky, its openings, and the gifts test
// stories earned). Fill the region: test stories with the chosen outcome take every free star
// of the large figures of the genre's region, so it opens (no weeks, no runs) - with Success
// every figure turns gold and earns a test gift.

const RESULTS = [["success", "Success"], ["alive", "Came back without success"], ["ran", "Ran away"], ["died", "Died there"]] as const;
const isTest = (story: StoryStar) => story.id.startsWith("test-");

export function SkyTest({ characterId, onChange }: {
  characterId: string;
  /** After a change, with the hero's weeks used and last runs as they are now. */
  onChange: (hero: { weeksUsed?: number; recentRuns?: RecentRun[] }) => void;
}) {
  const [admin, setAdmin] = useState(false);
  const [tests, setTests] = useState<StoryStar[]>([]);
  const [storyId, setStoryId] = useState("");
  const [genre, setGenre] = useState("adventure");
  const [result, setResult] = useState<string>("success");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [levels, setLevels] = useState<Record<string, number>>({});

  const read = (sky: Sky) => {
    setTests((sky.stories ?? []).filter(isTest));
    setLevels(sky.levels ?? {});
  };
  useEffect(() => {
    let left = false;
    (async () => {
      const ask = async (url: string) => {
        const res = await fetch(url, { credentials: "include" });
        return res.ok ? res.json() : null;
      };
      const roles = await ask("/api/auth/me/roles");
      if (left || !roles?.admin) return;
      setAdmin(true);
      const sky = await ask("/api/auth/me/sky");
      if (!left && sky) read(sky);
    })().catch(() => {});
    return () => {
      left = true;
    };
  }, []);

  const send = async (method: "POST" | "DELETE", fill = false) => {
    setBusy(true);
    setMessage("");
    try {
      const res = await fetch(fill ? "/api/auth/me/sky/test/fill" : "/api/auth/me/sky/test", {
        method,
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: method === "POST" ? JSON.stringify(fill ? { characterId, genre, result } : { characterId, storyId, genre, result }) : undefined,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "That didn't work");
      read(data);
      if (fill && typeof data.added === "number") {
        const opened = Object.entries((data.levels ?? {}) as Record<string, number>).some(([r, n]) => n > (levels[r] ?? 0));
        const added = `${data.added} test ${data.added === 1 ? "story" : "stories"}`;
        setMessage(opened ? `${added} filled the region: it opened.` : data.added ? `${added} added; the region didn't open.` : "No star was free: nothing added.");
      }
      onChange({
        weeksUsed: typeof data.weeksUsed === "number" ? data.weeksUsed : undefined,
        recentRuns: Array.isArray(data.recentRuns) ? data.recentRuns : undefined,
      });
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "That didn't work");
    } finally {
      setBusy(false);
    }
  };

  // The same id is the same star, whatever its case.
  const known = tests.some((s) => s.title.toLowerCase() === storyId.trim().toLowerCase());

  if (!admin) return null;
  return (
    <form
      className={styles.test}
      onSubmit={(e: FormEvent) => {
        e.preventDefault();
        void send("POST");
      }}
    >
      <p className={styles.heading}>Test the Sky of Souls (admins only)</p>
      <label>
        Story id
        <input value={storyId} required maxLength={100} list="sky-tests" placeholder="The Salt Bell" onChange={(e) => setStoryId(e.target.value)} />
      </label>
      <datalist id="sky-tests">
        {tests.map((s) => <option key={s.id} value={s.title} />)}
      </datalist>
      <label>
        Genre
        <select value={known ? "" : genre} disabled={known} onChange={(e) => setGenre(e.target.value)}>
          {known && <option value="">keeps its star</option>}
          {storyGenres.categories.map((c) => (
            <optgroup key={c.title} label={c.title}>
              {c.genres.map((g) => <option key={g.id} value={g.id}>{g.id}</option>)}
            </optgroup>
          ))}
        </select>
      </label>
      <label>
        Outcome
        <select value={result} onChange={(e) => setResult(e.target.value)}>
          {RESULTS.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select>
      </label>
      <div className={styles.buttons}>
        <button type="submit" disabled={busy}>Send</button>
        <button type="button" disabled={busy || known} onClick={() => void send("POST", true)}>Fill the region</button>
        <button type="button" disabled={busy || !tests.length} onClick={() => void send("DELETE")}>Clear tests</button>
      </div>
      {message && <p role="alert" className={styles.message}>{message}</p>}
    </form>
  );
}
