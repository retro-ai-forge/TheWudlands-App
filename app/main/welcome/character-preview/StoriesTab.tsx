import styles from "./CharacterTabs.module.css";
import type { SlotCharacterSummary } from "../types";

// The hero's stories. Adventures are started by the control layer (ARCHITECTURE.md "Order
// of work"); until the play screen lists the stories a hero can enter, this tab only says so.
// The dev toggle (Start Adventure, rest) and the try runs were removed on 2026-12-17.

export function StoriesTab({ character }: { character: SlotCharacterSummary }) {
  return (
    <div className={styles.panel}>
      <p className={styles.placeholderNote}>
        Adventures {character.firstName} can enter will be listed here once story selection
        is wired up to the character sheet.
      </p>
    </div>
  );
}
