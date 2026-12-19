"use client";

// The menu behind the triangle (ARCHITECTURE.md "Settings during a story"),
// as a test run has it: the scene's name for testers, the test party with the
// lead and each hero's gear - under its title the story's details, as the
// Library's card shows them - then Flee (run away, where the story allows it)
// and Break (the thread), both held; Pause - an arrow back floating at the lower
// right, the rest scrolling under it - goes to the
// Library. Start again is on the end screen: Flee and Break end the run - only a
// run whose story was resubmitted meanwhile offers it here, beside that notice.
// Who takes the checks comes with the checks.
// Its frame has a silver vine in each corner, and its buttons are night-blue
// plaques in silver frames with one word each (2026-12-19; tale.module.css).

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import h from "@/app/styles/headings.module.css";
import { plaqueFont } from "@/app/lib/plaqueFont";
import { ACCESS_LABELS, CharDots, DurationTube, GENRE_IDS, genreLabel, TierValue } from "@/app/library/StoryMarks";
import { HoldButton } from "./HoldButton";
import { RESUBMITTED, type TaleHero, type TaleStory, type TestRunView } from "./testRun";
import styles from "./tale.module.css";

export type GearChange = { add: string } | { remove: string };

const EQUIPMENT_MAX = 64;
const PLAQUE = styles.plaque;
const SMALL_PLAQUE = `${styles.plaque} ${styles.plaqueSmall}`;

export function TaleMenu({
  view,
  title,
  story,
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
  /** The story's public details, when the run's opening brought them. */
  story: TaleStory | null;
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
        className={`${styles.menu} ${plaqueFont}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby="tale-menu-title"
        onClick={(event) => event.stopPropagation()}
      >
        {/* The title row stays put while the rest scrolls, with the ✕ that only
            closes the menu. */}
        <div className={styles.menuHead}>
          <h2 id="tale-menu-title" className={styles.menuTitle}>
            {title || "Test run"}
          </h2>
          <button ref={closeRef} type="button" className={styles.close} onClick={onClose} aria-label="Close the menu">
            ✕
          </button>
        </div>
        <div className={styles.menuBody}>
          {story && <StoryFacts story={story} />}
          <p className={styles.hint}>
            Test run · scene <span className={styles.sceneName}>{view.sceneName}</span>
          </p>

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
                        disabled={!active || busy}
                        onChange={() => onLead(hero.id)}
                      />
                    </span>
                    <span className={styles.heroName}>
                      {hero.name}
                      <span className={h.visuallyHidden}> leads</span>
                    </span>
                  </label>
                  <button
                    type="button"
                    className={`${SMALL_PLAQUE} ${styles.gearCol}`}
                    aria-expanded={sheet === hero.id}
                    aria-label={`${hero.name}'s gear, ${hero.equipment.length} items`}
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

          {(active || view.resubmitted) && (
            <div className={styles.deeds}>
              {view.resubmitted && (
                <>
                  <p className={styles.notice}>{RESUBMITTED}</p>
                  {/* Only here mid-run: this run plays an older version of the story. */}
                  <HoldButton
                    label="Restart"
                    ariaLabel="Restart: hold to start again"
                    className={`${PLAQUE} ${styles.plaqueShort}`}
                    fillClassName={styles.plaqueHoldFill}
                    onConfirm={onStartAgain}
                    disabled={busy}
                  />
                </>
              )}
              {active && (
                <div className={styles.deedRow}>
                  {view.allowRunAway && (
                    <HoldButton
                      label="Flee"
                      ariaLabel="Flee: hold to run away"
                      className={PLAQUE}
                      fillClassName={styles.plaqueHoldFill}
                      onConfirm={onRunAway}
                      disabled={busy}
                    />
                  )}
                  <HoldButton
                    label="Break"
                    ariaLabel="Break: hold to break the thread"
                    className={PLAQUE}
                    fillClassName={styles.plaqueHoldFill}
                    onConfirm={onBreak}
                    disabled={busy}
                  />
                </div>
              )}
              {active && (
                <p className={styles.hint}>
                  {view.allowRunAway
                    ? "Hold Flee to run away, or Break to end the run and say what frayed the thread. "
                    : "Hold Break to end the run and say what frayed the thread. "}
                  The arrow goes back to the Library and leaves the run waiting as it is: it ends 7 days
                  after your last click.
                </p>
              )}
            </div>
          )}
        </div>
        {/* Pause: an arrow back floating at the lower right, in a shadow; the
            body scrolls under it and has room at its end to clear it. */}
        <Link
          href="/library"
          className={`${PLAQUE} ${styles.arrowButton} ${styles.floatingArrow}`}
          aria-label="Pause: back to the Library, the run waits"
          title="Pause: back to the Library, the run waits"
        >
          <ArrowBackIcon />
        </Link>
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

/** An arrow pointing back, in the menu's silver: Pause, back to the Library. */
function ArrowBackIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      width="22"
      height="22"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M19 12H5" />
      <path d="M11 6l-6 6 6 6" />
    </svg>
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
                <button
                  type="button"
                  className={`${SMALL_PLAQUE} ${styles.gearCol}`}
                  disabled={busy}
                  aria-label={`Remove ${id}`}
                  onClick={() => change({ remove: id })}
                >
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
          <button type="submit" className={`${SMALL_PLAQUE} ${styles.gearCol}`} disabled={busy || !item.trim()}>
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
