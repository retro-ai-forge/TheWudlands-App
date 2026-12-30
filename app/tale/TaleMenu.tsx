"use client";

// The menu behind the triangle (ARCHITECTURE.md "Settings during a story"),
// as a test run has it, the whole height of the screen: the scene's name for
// testers, the test party with the lead and each hero's gear - under its title
// the story's details, as the Library's card shows them. Its buttons sit on
// one band at the bottom, like a compass's (MenuDial.tsx, 2026-12-20): Break |
// Flee | Close | Pause, Close in the window when it opens; Flee (run away,
// where the story allows it) and Break (the thread) are held, Pause goes to the
// Library and the run waits. Flee and Break end the run, and its end offers
// End; only a run whose story was resubmitted meanwhile offers Restart here,
// beside that notice. No "who takes the checks": each check names who tries
// (2026-12-27, ARCHITECTURE.md "Skill checks").
// Its frame has a silver vine in each corner, and its buttons are night-blue
// plaques in silver frames with one word each (2026-12-19; tale.module.css).

import { useEffect, useRef, useState } from "react";
import fold from "@/app/styles/fold.module.css";
import h from "@/app/styles/headings.module.css";
import { plaqueFont } from "@/app/lib/plaqueFont";
import { ACCESS_LABELS, CharDots, DurationTube, GENRE_IDS, genreLabel, TierValue } from "@/app/library/StoryMarks";
import { MenuDial, type DialItem } from "./MenuDial";
import { RESUBMITTED, type TaleHero, type TaleStory, type TaleVariable, type TestRunView } from "./testRun";
import styles from "./tale.module.css";

/** `rune`: one bound to the soul, not an item carried. */
export type GearChange = ({ add: string } | { remove: string }) & { rune?: true };

/** Which of the menu's fold-outs are open: they stay so between its openings. */
export type MenuFolds = { story: boolean; jump: boolean; stats: boolean; party: boolean };

const EQUIPMENT_MAX = 64;
const RUNES_MAX = 10; // one for each place of the soul
const PLAQUE = styles.plaque;
const SMALL_PLAQUE = `${styles.plaque} ${styles.plaqueSmall}`;
// Remove and Add in a hero's gear: only their silver edge, no inner line or
// outer ring, and low, so the list stays short; the Add row as high as an item's.
const PLAIN_PLAQUE = `${styles.plaque} ${styles.plaqueSmall} ${styles.plaquePlain}`;
const LOW_PLAQUE = `${PLAIN_PLAQUE} ${styles.plaqueLow}`;

export function TaleMenu({
  view,
  title,
  story,
  scenes,
  folds,
  onFolds,
  busy,
  onClose,
  onLead,
  onGear,
  onJump,
  onVariable,
  showOdds,
  onShowOdds,
  onRunAway,
  onBreak,
  onStartAgain,
}: {
  view: TestRunView;
  title: string;
  /** The story's public details, when the run's opening brought them. */
  story: TaleStory | null;
  /** The scenes a jump may go to. */
  scenes: string[];
  folds: MenuFolds;
  onFolds: (folds: MenuFolds) => void;
  busy: boolean;
  onClose: () => void;
  onLead: (heroId: string) => void;
  /** Resolves with the server's reason when the change was refused. */
  onGear: (heroId: string, change: GearChange) => Promise<string | null>;
  /** Resolves with the server's reason when the jump was refused. */
  onJump: (scene: string) => Promise<string | null>;
  /** Sets a story variable; resolves with the server's reason when refused. */
  onVariable: (name: string, value: string) => Promise<string | null>;
  /** Show odds: the chance and the roll in the line after a check. */
  showOdds: boolean;
  onShowOdds: (on: boolean) => void;
  onRunAway: () => void;
  onBreak: () => void;
  onStartAgain: () => void;
}) {
  const active = view.status === "active";
  const [sheet, setSheet] = useState<string | null>(null);
  // The variable fields, here so a tap on the list can fill them.
  const [varName, setVarName] = useState("");
  const [varValue, setVarValue] = useState("");
  const close = useRef(onClose);
  close.current = onClose;

  // The band's order, left to right; Flee and Break only while the run goes on.
  const buttons: DialItem[] = [];
  if (active) {
    buttons.push({
      id: "break",
      label: "Break",
      ariaLabel: "Break: hold to break the thread",
      hold: true,
      disabled: busy,
      onAct: onBreak,
    });
    if (view.allowRunAway) {
      buttons.push({
        id: "flee",
        label: "Flee",
        ariaLabel: "Flee: hold to run away",
        hold: true,
        disabled: busy,
        onAct: onRunAway,
      });
    }
  }
  buttons.push(
    { id: "close", label: "Close", ariaLabel: "Close the menu", onAct: onClose },
    {
      id: "pause",
      label: "Pause",
      ariaLabel: active ? "Pause: back to the Library, the run waits" : "Pause: back to the Library",
      href: "/library",
    }
  );

  // Escape closes the menu; focus goes into it with Close in the band's window.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") close.current();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div className={styles.backdrop} onClick={onClose}>
      <div
        className={`${styles.menu} ${plaqueFont}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby="tale-menu-title"
        onClick={(event) => event.stopPropagation()}
      >
        {/* The title row stays put while the rest scrolls. */}
        <div className={styles.menuHead}>
          <h2 id="tale-menu-title" className={styles.menuTitle}>
            {title || "Test run"}
          </h2>
        </div>
        <div className={styles.menuBody}>
          {story && (
            <MenuFold title="Story" open={folds.story} onOpen={(open) => onFolds({ ...folds, story: open })}>
              <StoryFacts story={story} />
            </MenuFold>
          )}
          <p className={styles.hint}>
            Test run · scene <span className={styles.sceneName}>{view.sceneName}</span>
          </p>
          {/* Fold-outs (2026-12-21), all folded at first: Story above, then Jump
              to and Change stats while the run goes on, and Characters. */}
          {active && scenes.length > 0 && (
            <MenuFold title="Jump to" open={folds.jump} onOpen={(open) => onFolds({ ...folds, jump: open })}>
              <JumpField scenes={scenes} busy={busy} onJump={onJump} />
            </MenuFold>
          )}
          {active && (
            <MenuFold title="Change stats" open={folds.stats} onOpen={(open) => onFolds({ ...folds, stats: open })}>
              <VariableField
                name={varName}
                value={varValue}
                onName={setVarName}
                onValue={setVarValue}
                busy={busy}
                onVariable={onVariable}
              />
              {(view.variables ?? []).length > 0 && (
                <VariablesList
                  variables={view.variables ?? []}
                  onPick={(variable) => {
                    setVarName(variable.name);
                    setVarValue(variable.plain ? variable.value : "");
                    document.getElementById("tale-variable-value")?.focus();
                  }}
                />
              )}
            </MenuFold>
          )}

          <MenuFold title="Characters" open={folds.party} onOpen={(open) => onFolds({ ...folds, party: open })}>
            {/* Small column heads over the party: Lead, Name, and the backpack over Gear. */}
            <div className={styles.partyHead} aria-hidden="true">
              <span className={styles.leadCol}>Lead</span>
              <span className={styles.nameCol}>Name</span>
              <span className={styles.gearCol}>
                <BackpackIcon />
              </span>
            </div>
            <ul className={styles.party}>
              {view.party.map((hero) => (
                <li key={hero.id} className={styles.hero}>
                  <div className={styles.heroRow}>
                    {/* Who leads: one of the party, so a radio group, drawn as a
                      check box. Ticking another hero makes them the lead. */}
                    <label className={styles.leadPick}>
                      <span className={styles.leadCol}>
                        <input
                          type="radio"
                          name="tale-lead"
                          className={styles.leadBox}
                          checked={hero.id === view.leadId}
                          disabled={!active || busy || hero.fallen || view.needLead}
                          onChange={() => onLead(hero.id)}
                        />
                      </span>
                      <span className={styles.heroName}>
                        {hero.name}
                        {hero.fallen && <span className={styles.fallen}> · fallen</span>}
                        <span className={h.visuallyHidden}> leads</span>
                      </span>
                    </label>
                    <button
                      type="button"
                      className={`${SMALL_PLAQUE} ${styles.gearCol}`}
                      aria-expanded={sheet === hero.id}
                      aria-label={`${hero.name}'s gear, ${hero.equipment.length} items and ${hero.runes.length} runes`}
                      onClick={() => setSheet(sheet === hero.id ? null : hero.id)}
                    >
                      Gear
                    </button>
                  </div>
                  {sheet === hero.id && <HeroSheet hero={hero} active={active} busy={busy} onGear={onGear} />}
                </li>
              ))}
            </ul>
            {active && (
              <p className={styles.hint}>Tick who leads. A new lead and changed gear count from the next scene on.</p>
            )}
          </MenuFold>

          {/* Show odds (2026-12-29): off at first; most players like a check
              to stay a mystery, some want the numbers. Only after the roll. */}
          <label className={styles.oddsSwitch}>
            <input type="checkbox" checked={showOdds} onChange={(event) => onShowOdds(event.target.checked)} />
            <span>
              Show odds
              <span className={styles.hint}> · after a check, the roll and the chance it had</span>
            </span>
          </label>

          {view.resubmitted && (
            <div className={styles.deeds}>
              <p className={styles.notice}>{RESUBMITTED}</p>
              {/* Only here mid-run: this run plays an older version of the story.
                  A plain tap (2026-12-27): it only starts the new version. */}
              <button
                type="button"
                className={`${PLAQUE} ${styles.plaqueShort}`}
                onClick={onStartAgain}
                disabled={busy}
              >
                Restart
              </button>
            </div>
          )}
        </div>
        {/* The footer, under a fine line, still while the body scrolls: the
            line about holding, centred, then the band. It says 2 seconds, the
            hold takes 1 (2026-12-20): a finger held for the time it reads is
            sure to get there. */}
        <div className={styles.menuFoot}>
          {active && (
            <p className={`${styles.hint} ${styles.dialHint}`}>
              Hold 2 seconds to {view.allowRunAway ? "Flee or Break" : "Break"} free.
            </p>
          )}
          <MenuDial items={buttons} startId="close" autoFocus />
        </div>
      </div>
    </div>
  );
}

/** The story's details under the menu's title, as the Library's card shows
 *  them: the author, the weeks, the group, the tier, the scenes, the access,
 *  the genres and the description. */
function StoryFacts({ story }: { story: TaleStory }) {
  const meta = story.metadata ?? {};
  const access = meta.meta_access;
  return (
    <div className={styles.storyFacts}>
      {meta.meta_author && <p className={styles.storyAuthor}>by {meta.meta_author}</p>}
      <p className={styles.storyMarks}>
        {meta.meta_durationWeeks != null && (
          <span>
            <span className={styles.factName}>Weeks</span>
            <DurationTube weeks={meta.meta_durationWeeks} />
          </span>
        )}
        {meta.meta_maxCharNum != null && (
          <span>
            <span className={styles.factName}>{meta.meta_maxCharNum === 1 ? "Solo" : "Group"}</span>
            <CharDots count={meta.meta_maxCharNum} />
          </span>
        )}
        {meta.meta_adventureTier != null && (
          <span>
            <span className={styles.factName}>Tier</span>
            <TierValue tier={meta.meta_adventureTier} />
          </span>
        )}
        {story.sceneCount != null && (
          <span>
            <span className={styles.factName}>Scenes</span>
            {story.sceneCount}
          </span>
        )}
        {access && (
          <span>
            <span className={styles.factName}>Access</span>
            {ACCESS_LABELS[access] ?? access}
          </span>
        )}
      </p>
      {story.tags.length > 0 && (
        <p className={styles.storyGenres}>
          {story.tags.map((genre) => (
            <span key={genre} className={styles.storyGenre}>
              {GENRE_IDS.has(genre) && (
                // eslint-disable-next-line @next/next/no-img-element -- tiny fixed icons
                <img src={`/icons/tag-${genre}.png`} alt="" className={styles.genreIcon} />
              )}
              {genreLabel(genre)}
            </span>
          ))}
        </p>
      )}
      {meta.meta_description && <p className={styles.storyText}>{meta.meta_description}</p>}
    </div>
  );
}

/** Jump (test runs, 2026-12-20): a scene's name, with the scenes that match
 *  offered while typing; Jump takes only a scene of the story. The story's
 *  variables stay as they are, so the tester jumps first to the scenes that
 *  set what later ones need. */
function JumpField({
  scenes,
  busy,
  onJump,
}: {
  scenes: string[];
  busy: boolean;
  onJump: (scene: string) => Promise<string | null>;
}) {
  const [name, setName] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const typed = name.trim().toLowerCase();
  const scene = typed ? scenes.find((s) => s.toLowerCase() === typed) : undefined;
  const matches = typed && !scene ? scenes.filter((s) => s.toLowerCase().includes(typed)).slice(0, 8) : [];

  async function jump() {
    if (!scene) return;
    setProblem(null);
    const refused = await onJump(scene);
    if (refused) setProblem(refused);
  }

  return (
    <div className={styles.jump}>
      <form
        className={styles.addRow}
        onSubmit={(event) => {
          event.preventDefault();
          void jump();
        }}
      >
        <label htmlFor="tale-jump" className={h.visuallyHidden}>
          Scene to jump to
        </label>
        <input
          id="tale-jump"
          className={styles.field}
          value={name}
          onChange={(event) => {
            setName(event.target.value);
            setProblem(null);
          }}
          placeholder="Jump to scene"
          maxLength={300}
          autoComplete="off"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
        />
        <button type="submit" className={`${SMALL_PLAQUE} ${styles.gearCol}`} disabled={busy || !scene}>
          Jump
        </button>
      </form>
      {matches.length > 0 && (
        <ul className={styles.jumpMatches} aria-label="Scenes that match">
          {matches.map((match) => (
            <li key={match}>
              <button type="button" className={styles.jumpMatch} onClick={() => setName(match)}>
                {match}
              </button>
            </li>
          ))}
        </ul>
      )}
      {typed && !scene && matches.length === 0 && <p className={styles.problem}>No scene of that name.</p>}
      {problem && <p className={styles.problem}>{problem}</p>}
    </div>
  );
}

/** A story variable, new or overwritten (test runs, 2026-12-20): its name in
 *  one field, its value in the other - a number, true or false, or "text" in
 *  quotes (the server says so when it can't take one). It counts from the next
 *  click; the scene shown stays. A tap on the list of variables fills both. */
function VariableField({
  name,
  value,
  onName: setName,
  onValue: setValue,
  busy,
  onVariable,
}: {
  name: string;
  value: string;
  onName: (name: string) => void;
  onValue: (value: string) => void;
  busy: boolean;
  onVariable: (name: string, value: string) => Promise<string | null>;
}) {
  const [problem, setProblem] = useState<string | null>(null);

  async function send() {
    if (!name.trim() || !value.trim()) return;
    setProblem(null);
    const refused = await onVariable(name.trim(), value.trim());
    if (refused) setProblem(refused);
    else {
      setName("");
      setValue("");
    }
  }

  return (
    <div className={styles.jump}>
      <form
        className={styles.addRow}
        onSubmit={(event) => {
          event.preventDefault();
          void send();
        }}
      >
        <label htmlFor="tale-variable-name" className={h.visuallyHidden}>
          Variable
        </label>
        <input
          id="tale-variable-name"
          className={styles.field}
          value={name}
          onChange={(event) => {
            setName(event.target.value);
            setProblem(null);
          }}
          placeholder="$door"
          maxLength={101}
          autoComplete="off"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
        />
        <label htmlFor="tale-variable-value" className={h.visuallyHidden}>
          Its value: a number, true or false, or text in quotes
        </label>
        <input
          id="tale-variable-value"
          className={styles.field}
          value={value}
          onChange={(event) => {
            setValue(event.target.value);
            setProblem(null);
          }}
          placeholder='"open"'
          maxLength={1010}
          autoComplete="off"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
        />
        <button
          type="submit"
          className={`${SMALL_PLAQUE} ${styles.gearCol}`}
          disabled={busy || !name.trim() || !value.trim()}
        >
          Set
        </button>
      </form>
      {problem && <p className={styles.problem}>{problem}</p>}
      <p className={styles.hint}>A number, true or false, or &quot;text&quot;. Counts from the next click.</p>
    </div>
  );
}

/** One of the menu's fold-outs (2026-12-21): the site's fold-out, in the
 *  menu's silver; open or shut as the tester left it. */
function MenuFold({
  title,
  open,
  onOpen,
  children,
}: {
  title: string;
  open: boolean;
  onOpen: (open: boolean) => void;
  children: React.ReactNode;
}) {
  return (
    <details
      className={`${fold.fold} ${styles.menuFold}`}
      open={open}
      onToggle={(event) => onOpen(event.currentTarget.open)}
    >
      <summary className={`${fold.summary} ${styles.menuFoldSummary}`}>{title}</summary>
      <div className={styles.menuFoldBody}>{children}</div>
    </details>
  );
}

/** The story's variables (test runs, 2026-12-20), under the fields of Change
 *  stats, with no line of its own (2026-12-21): at the start those StoryInit
 *  set, in its order; then whatever the last click, jump or Set changed goes
 *  on top, marked. The tester's own are bold until the story changes them. A tap puts one into the fields, to
 *  change it. The platform's values (the party, $isEnding, $meta_...) aren't
 *  listed. */
function VariablesList({ variables, onPick }: { variables: TaleVariable[]; onPick: (variable: TaleVariable) => void }) {
  return (
    <div className={styles.varBody}>
      <ul className={styles.varList}>
        {variables.map((variable) => {
          const look = [
            styles.varRow,
            variable.mine ? styles.varMine : "",
            variable.changed ? styles.varChanged : "",
          ].join(" ");
          const text = (
            <>
              <span className={styles.varName}>{variable.name}</span> = {variable.value}
              {variable.changed && <span className={h.visuallyHidden}> (just changed)</span>}
              {variable.mine && <span className={h.visuallyHidden}> (set by you)</span>}
            </>
          );
          return (
            <li key={variable.name}>
              <button type="button" className={look} onClick={() => onPick(variable)}>
                {text}
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** A backpack, drawn in the menu's silver: the head of the Gear column. */
function BackpackIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      width="18"
      height="18"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M6 9a5 5 0 0 1 5-5h2a5 5 0 0 1 5 5v9a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2z" />
      <path d="M10 4V3a2 2 0 0 1 4 0v1" />
      <path d="M9 20v-4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v4" />
      <path d="M9 11h6" />
    </svg>
  );
}

/** A test hero's sheet: plain lists of the items they carry and the runes bound
 * to their soul, Remove beside each and Add below (an id with its tier, checked
 * by the server). */
function HeroSheet({ hero, active, busy, onGear }: {
  hero: TaleHero;
  active: boolean;
  busy: boolean;
  onGear: (heroId: string, change: GearChange) => Promise<string | null>;
}) {
  const [problem, setProblem] = useState<string | null>(null);

  async function change(what: GearChange) {
    setProblem(null);
    const refused = await onGear(hero.id, what);
    if (refused) setProblem(refused);
    return !refused;
  }

  return (
    <div className={styles.sheet}>
      <GearList
        id={`tale-add-${hero.id}`}
        label="Item to add, with its tier"
        example="rope_2"
        none="Carries nothing."
        items={hero.equipment}
        most={EQUIPMENT_MAX}
        active={active}
        busy={busy}
        onChange={change}
      />
      <GearList
        id={`tale-rune-${hero.id}`}
        label="Rune to bind, with its tier"
        example="rune_mind_3"
        none="No rune is bound to the soul."
        items={hero.runes}
        most={RUNES_MAX}
        active={active}
        busy={busy}
        onChange={(what) => change({ ...what, rune: true })}
      />
      {problem && <p className={styles.problem}>{problem}</p>}
      <p className={styles.hint}>
        An item id with its tier, like rope_2, from{" "}
        <a href="/create/tools#items" target="_blank" rel="noopener noreferrer" className={styles.inlineLink}>
          Items the Characters Carry ↗
        </a>
        , at most {EQUIPMENT_MAX}; a hunter&apos;s charm among them hangs at the neck. In the second list the runes bound to the soul, like rune_mind_3, one of each type: only
        there a rune helps a check, whatever Soul the hero has. Only this run changes, never the submitted story.
      </p>
    </div>
  );
}

/** One list of a hero's sheet, with its field to add to it. */
function GearList({ id, label, example, none, items, most, active, busy, onChange }: {
  id: string;
  label: string;
  example: string;
  none: string;
  items: string[];
  most: number;
  active: boolean;
  busy: boolean;
  /** Resolves to whether the server took it. */
  onChange: (change: GearChange) => Promise<boolean>;
}) {
  const [item, setItem] = useState("");

  return (
    <>
      {items.length === 0 ? (
        <p className={styles.hint}>{none}</p>
      ) : (
        <ul className={styles.items}>
          {items.map((name, i) => (
            <li key={`${name}-${i}`} className={styles.item}>
              <span className={styles.itemName}>{name}</span>
              {active && (
                <button
                  type="button"
                  className={`${LOW_PLAQUE} ${styles.gearCol}`}
                  disabled={busy}
                  aria-label={`Remove ${name}`}
                  onClick={() => void onChange({ remove: name })}
                >
                  Remove
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      {active && items.length < most && (
        <form
          className={styles.addRow}
          onSubmit={async (event) => {
            event.preventDefault();
            if (item.trim() && (await onChange({ add: item.trim() }))) setItem("");
          }}
        >
          <label htmlFor={id} className={h.visuallyHidden}>
            {label}
          </label>
          <input
            id={id}
            className={`${styles.field} ${styles.fieldLow}`}
            value={item}
            onChange={(event) => setItem(event.target.value)}
            placeholder={example}
            maxLength={80}
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
          />
          <button type="submit" className={`${LOW_PLAQUE} ${styles.gearCol}`} disabled={busy || !item.trim()}>
            Add
          </button>
        </form>
      )}
    </>
  );
}
