import styles from "./handbook.module.css";
import h from "@/app/styles/headings.module.css";
import { LOOT_PLACES } from "./lootPlaces";

// The Handbook's "Loot": what a writer writes and what the game does. ARCHITECTURE.md
// "Loot"; the tables: backend/data/loot-tables.json (docs/balance/loot-tables.md); the
// story check's rules: docs/STORY-RULES.md "Loot".

const LOOT_EXAMPLE = `:: Coffin
The lid grinds aside. Something glints between the bones.
<<loot crypt medium>>
[[Climb back up->Graveyard]]`;

const END_EXAMPLE = `:: The last chamber
<<set $isEnding to "success:tomb_opened">>
The seal breaks, and the king's hoard lies before you.
<<loot ruined_temple epic>>`;

export default function Loot() {
  return (
    <>
      <p className={styles.soon}>
        <span className={styles.soonLabel}>Coming soon:</span> loot in real adventures. Play on server already rolls it
        for your test characters, and nothing of it reaches a real hero.
      </p>
      <p className={styles.body}>
        A coffin, a wrecked hull, a bandit&apos;s chest: some places hold more than words. Name the place and how rich the
        find is. The game rolls what lies there when the party gets to the scene, and shows it to the player.
      </p>
      <pre className={styles.codeBlock}>{LOOT_EXAMPLE}</pre>
      <p className={styles.body}>
        Loot is always random. You never hand out an item, and you don&apos;t know what drops, so let your words promise
        nothing: &quot;something glints&quot;, not &quot;you find a sword&quot;. What your tale itself needs, the key or the dragon&apos;s
        blade, is a value of your own story, not loot: see{" "}
        <a href="#story-memory" className={styles.inlineLink}>Remembering Earlier Runs</a>.
      </p>

      <h5 className={`${h.sub} ${h.muted}`}>How rich</h5>
      <table className={styles.table}>
        <thead>
          <tr><th>Level</th><th>Loot points</th><th>What to expect</th></tr>
        </thead>
        <tbody>
          <tr>
            <td className={styles.highlight}>low</td>
            <td>1</td>
            <td>Everyday things: raw materials, food, torches, arrows. The most raw materials for its points.</td>
          </tr>
          <tr>
            <td className={styles.highlight}>medium</td>
            <td>2</td>
            <td>Often something better: worked materials, a full purse, a trophy. Rarely a treasure.</td>
          </tr>
          <tr>
            <td className={styles.highlight}>high</td>
            <td>3</td>
            <td>Always something better, and now and then a treasure: a locked container or a blueprint chip.</td>
          </tr>
          <tr>
            <td className={styles.highlight}>epic</td>
            <td>none</td>
            <td>The reward of a success: a treasure, and never a broken thing. Only in a scene that ends the story in a success, once.</td>
          </tr>
        </tbody>
      </table>

      <h5 className={`${h.sub} ${h.muted}`}>Where</h5>
      <p className={styles.body}>
        The place decides what kind of things lie there, never how much they are worth: a high crypt is as rich as a high
        market. Take the one that comes closest to your scene, written like this:
      </p>
      <table className={styles.table}>
        <tbody>
          {LOOT_PLACES.map(({ group, places }) => (
            <tr key={group}>
              <td>{group}</td>
              <td className={styles.highlight}>{places.join(", ")}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h5 className={`${h.sub} ${h.muted}`}>What you decide, and what the game does</h5>
      <ul className={styles.ruleList}>
        <li>
          A run pays out 8 loot points. A find comes in full while any point is left; after that only a few old coins
          lie there, and in the end nothing. So put loot on every road of your story if you like: each player only takes
          what their own road gives.
        </li>
        <li>
          Each place and level in a scene gives once per run. A scene the player comes back to has been searched already.
        </li>
        <li>
          Things are of your story&apos;s tier, now and then one tier higher while the story is fresh.
        </li>
        <li>
          The more often a player has looted your story, the less is left, whichever hero they send, and more of it is one
          tier lower. The first runs bring the best.
        </li>
        <li>
          Want it behind a choice? Lead to a scene of its own, like the coffin above. For the reward of a skill check, put
          it in the success scene. It may also stand inside an <span className={styles.code}>&lt;&lt;if&gt;&gt;</span>.
        </li>
        <li>
          Weapons and armour come from beaten enemies, later, with the fights. A place holds one only very rarely, though
          broken pieces to salvage lie about more often.
        </li>
        <li>
          In the editor&apos;s Test, Run here and Play a small note shows where loot drops:{" "}
          <span className={styles.code}>✦ Loot: crypt, medium</span>. Players never see it. Play on server rolls for real.
        </li>
      </ul>
      <pre className={styles.codeBlock}>{END_EXAMPLE}</pre>
    </>
  );
}
