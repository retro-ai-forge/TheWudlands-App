"use client";

// The menu behind the triangle (ARCHITECTURE.md "Settings during a story"),
// as a test run has it: the scene's name for testers, the test party with the
// lead and each hero's gear, Leave the screen, and apart at the bottom the
// deeds that need a hold - Run away where the story allows it, Break the
// thread, Start again. Who takes the checks comes with the checks.

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import h from "@/app/styles/headings.module.css";
import { HoldButton } from "./HoldButton";
import { RESUBMITTED, type TaleHero, type TestRunView } from "./testRun";
import styles from "./tale.module.css";

export type GearChange = { add: string } | { remove: string };

const EQUIPMENT_MAX = 64;

export function TaleMenu({
  view,
  title,
  busy,
  onClose,
  onLead,
  onGear,
  onRunAway,
  onBreak,
  onStartAgain,
}: {
  view: TestRunView;
  title: string;
  busy: boolean;
  onClose: () => void;
  onLead: (heroId: string) => void;
  /** Resolves with the server's reason when the change was refused. */
  onGear: (heroId: string, change: GearChange) => Promise<string | null>;
  onRunAway: () => void;
  onBreak: () => void;
  onStartAgain: () => void;
}) {
  const active = view.status === "active";
  const [sheet, setSheet] = useState<string | null>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const close = useRef(onClose);
  close.current = onClose;

  // Focus goes into the menu once, when it opens; Escape closes it.
  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") close.current();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div className={styles.backdrop} onClick={onClose}>
      <div
        className={styles.menu}
        role="dialog"
        aria-modal="true"
        aria-labelledby="tale-menu-title"
        onClick={(event) => event.stopPropagation()}
      >
        <div className={styles.menuHead}>
          <h2 id="tale-menu-title" className={styles.menuTitle}>
            {title || "Test run"}
          </h2>
          <button ref={closeRef} type="button" className={styles.close} onClick={onClose} aria-label="Close the menu">
            ✕
          </button>
        </div>
        <p className={styles.hint}>
          Test run · scene <span className={styles.sceneName}>{view.sceneName}</span>
        </p>

        <h3 className={styles.menuSub}>The test party</h3>
        <ul className={styles.party}>
          {view.party.map((hero) => (
            <li key={hero.id} className={styles.hero}>
              <div className={styles.heroRow}>
                <span className={styles.heroName}>{hero.name}</span>
                {hero.id === view.leadId ? (
                  <span className={styles.leadTag}>Leads</span>
                ) : (
                  active && (
                    <button type="button" className={styles.small} disabled={busy} onClick={() => onLead(hero.id)}>
                      Make lead
                    </button>
                  )
                )}
                <button
                  type="button"
                  className={styles.small}
                  aria-expanded={sheet === hero.id}
                  onClick={() => setSheet(sheet === hero.id ? null : hero.id)}
                >
                  Gear ({hero.equipment.length}) {sheet === hero.id ? "▴" : "▾"}
                </button>
              </div>
              {sheet === hero.id && <HeroSheet hero={hero} active={active} busy={busy} onGear={onGear} />}
            </li>
          ))}
        </ul>
        {active && <p className={styles.hint}>A new lead and changed gear count from the next scene on.</p>}

        <Link href="/library" className={styles.button}>
          Leave the screen
        </Link>
        <p className={styles.hint}>The test run waits as it is: it ends 7 days after your last click.</p>

        <div className={styles.deeds}>
          {view.resubmitted && <p className={styles.notice}>{RESUBMITTED}</p>}
          {active && view.allowRunAway && <HoldButton label="Hold to run away" onConfirm={onRunAway} disabled={busy} />}
          {active && <HoldButton label="Hold to break the thread" onConfirm={onBreak} disabled={busy} />}
          <HoldButton label="Hold to start again" onConfirm={onStartAgain} disabled={busy} />
        </div>
      </div>
    </div>
  );
}

/** A test hero's sheet: a plain list of what they carry, Remove beside each
 * item and Add below (an item id with its tier, checked by the server). */
function HeroSheet({
  hero,
  active,
  busy,
  onGear,
}: {
  hero: TaleHero;
  active: boolean;
  busy: boolean;
  onGear: (heroId: string, change: GearChange) => Promise<string | null>;
}) {
  const [item, setItem] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const field = `tale-add-${hero.id}`;

  async function change(what: GearChange) {
    setProblem(null);
    const refused = await onGear(hero.id, what);
    if (refused) setProblem(refused);
    else if ("add" in what) setItem("");
  }

  return (
    <div className={styles.sheet}>
      {hero.equipment.length === 0 ? (
        <p className={styles.hint}>Carries nothing.</p>
      ) : (
        <ul className={styles.items}>
          {hero.equipment.map((id, i) => (
            <li key={`${id}-${i}`} className={styles.item}>
              <span>{id}</span>
              {active && (
                <button type="button" className={styles.small} disabled={busy} onClick={() => change({ remove: id })}>
                  Remove
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      {active && hero.equipment.length < EQUIPMENT_MAX && (
        <form
          className={styles.addRow}
          onSubmit={(event) => {
            event.preventDefault();
            if (item.trim()) void change({ add: item.trim() });
          }}
        >
          <label htmlFor={field} className={h.visuallyHidden}>
            Item to add, with its tier
          </label>
          <input
            id={field}
            className={styles.field}
            value={item}
            onChange={(event) => setItem(event.target.value)}
            placeholder="rope_2"
            maxLength={80}
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
          />
          <button type="submit" className={styles.small} disabled={busy || !item.trim()}>
            Add
          </button>
        </form>
      )}
      {problem && <p className={styles.problem}>{problem}</p>}
      <p className={styles.hint}>
        An item id with its tier, like rope_2, from{" "}
        <a href="/create/tools#items" target="_blank" rel="noopener noreferrer" className={styles.inlineLink}>
          Items the Characters Carry ↗
        </a>
        . At most {EQUIPMENT_MAX}; only this run changes, never the submitted story.
      </p>
    </div>
  );
}
