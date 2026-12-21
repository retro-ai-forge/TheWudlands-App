import styles from "./CharacterTabs.module.css";
import type { SlotCharacterSummary } from "../types";

// The hero's chronicle, to come with the tale page for players (ARCHITECTURE.md, "A hero's
// Stories tab becomes their chronicle"): their tales, the latest first. Until then it only says so.

export function StoriesTab({ character }: { character: SlotCharacterSummary }) {
  return (
    <div className={styles.panel}>
      <p className={styles.placeholderNote}>
        {character.firstName}&apos;s chronicle is still unwritten. Once tales can be walked, each one is kept
        here, the latest first: what happened last, how it ended and the rewards it brought.
      </p>
    </div>
  );
}
