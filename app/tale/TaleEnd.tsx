"use client";

// The end of a test run (ARCHITECTURE.md "Test runs", for testers only): a
// bar over the bottom of the last scene with how it ended, opening to what the
// run would have done - its ending, each hero's Legend changes, the scenes
// visited, and what broke when the engine failed. After Break the thread its
// question comes first, and may be skipped. Its one button is End (2026-12-20):
// the run is deleted and the Library opens, where Play on server starts a new
// one.

import { useEffect, useState } from "react";
import {
  BREAK_ANSWERS,
  BREAK_NOTE_MAX,
  RESUBMITTED_AT_END,
  endingHeadline,
  legendChanges,
  problemText,
  type TestRunView,
} from "./testRun";
import { ThingList } from "./TaleLoot";
import styles from "./tale.module.css";

export function TaleEnd({
  view,
  asking,
  busy,
  onAnswers,
  onAsked,
  onEnd,
}: {
  view: TestRunView;
  /** Break the thread was held just now: its question comes first. */
  asking: boolean;
  busy: boolean;
  /** Resolves with the server's reason when the answer wasn't taken. */
  onAnswers: (answer: string, note: string) => Promise<string | null>;
  onAsked: () => void;
  /** Deletes the run and goes to the Library. */
  onEnd: () => void;
}) {
  // Open at once when there is nothing to read above it, or a question to ask.
  const [open, setOpen] = useState(asking || !view.html);
  const [logged, setLogged] = useState(false);
  useEffect(() => {
    if (asking) setOpen(true);
  }, [asking]);

  const summary = view.summary;
  if (!summary) return null;

  return (
    <section className={styles.end} aria-label="How the test run ended">
      <button type="button" className={styles.endBar} aria-expanded={open} onClick={() => setOpen(!open)}>
        <span>{endingHeadline(summary)}</span>
        <span aria-hidden="true">{open ? "▾" : "▴"}</span>
      </button>
      {open && (
        <div className={styles.endBody}>
          {asking ? (
            <BreakQuestion
              onAnswers={onAnswers}
              onAsked={(sent) => {
                setLogged(sent);
                onAsked();
              }}
            />
          ) : (
            <>
              <div className={styles.summary}>
                {logged && <p className={styles.notice}>Your answer is in the test log.</p>}
                {summary.ending?.value && summary.ending.value !== summary.ending.kind && (
                  <p>
                    Ending: <span className={styles.sceneName}>{summary.ending.value}</span>
                  </p>
                )}
                {(summary.jumped || summary.variablesSet > 0) && (
                  <p>
                    {summary.jumped && summary.variablesSet > 0
                      ? "You jumped between scenes and set variables"
                      : summary.jumped
                        ? "You jumped between scenes"
                        : "You set variables"}
                    : this run is no path a player can take.
                  </p>
                )}
                <p>
                  Scenes visited: {summary.scenesSeen}
                  {summary.scenesInStory ? ` of ${summary.scenesInStory}` : ""}
                </p>
                {summary.legend.length === 0 ? (
                  <p>No Legend changed.</p>
                ) : (
                  <ul className={styles.legend}>
                    {summary.legend.map((line) => (
                      <li key={line.heroId}>
                        {line.name}: {legendChanges(line.changes)}
                      </li>
                    ))}
                  </ul>
                )}
                {summary.loot.length === 0 ? (
                  <p>No loot found.</p>
                ) : (
                  <div>
                    <p>
                      Loot found, with {summary.lootPoints.used} of {summary.lootPoints.of} loot points used:
                    </p>
                    <ThingList things={summary.loot} />
                  </div>
                )}
                {summary.problem && (
                  <div>
                    <p>What broke: {problemText(summary.problem.status)}.</p>
                    {summary.problem.message && <pre className={styles.message}>{summary.problem.message}</pre>}
                  </div>
                )}
                {view.resubmitted && <p className={styles.notice}>{RESUBMITTED_AT_END}</p>}
                <p className={styles.hint}>
                  Legend as the story wrote it: a real run moves it less. A test run has no effects: no Legend,
                  items, injuries or plays reach a hero.
                </p>
              </div>
              <div className={styles.endActions}>
                <button type="button" className={styles.button} onClick={onEnd} disabled={busy}>
                  End
                </button>
              </div>
            </>
          )}
        </div>
      )}
    </section>
  );
}

function BreakQuestion({
  onAnswers,
  onAsked,
}: {
  onAnswers: (answer: string, note: string) => Promise<string | null>;
  /** sent: the answer went into the test log (false: skipped). */
  onAsked: (sent: boolean) => void;
}) {
  const [answer, setAnswer] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [sending, setSending] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function send() {
    if (!answer) return;
    setSending(true);
    setProblem(null);
    const refused = await onAnswers(answer, note.trim());
    setSending(false);
    if (refused) setProblem(refused);
    else onAsked(true);
  }

  return (
    <form
      className={styles.question}
      onSubmit={(event) => {
        event.preventDefault();
        void send();
      }}
    >
      <fieldset className={styles.answers}>
        <legend className={styles.menuSub}>What frayed the thread?</legend>
        {BREAK_ANSWERS.map((option) => (
          <label key={option.id} className={styles.answer}>
            <input
              type="radio"
              name="frayed"
              value={option.id}
              checked={answer === option.id}
              onChange={() => setAnswer(option.id)}
            />
            <span>
              <strong>{option.title}</strong>
              {option.plain && `: ${option.plain}`}
            </span>
          </label>
        ))}
      </fieldset>
      <label htmlFor="tale-break-note" className={styles.hint}>
        Anything to add? Up to {BREAK_NOTE_MAX} characters, for the test log.
      </label>
      <textarea
        id="tale-break-note"
        className={styles.field}
        value={note}
        onChange={(event) => setNote(event.target.value)}
        maxLength={BREAK_NOTE_MAX}
        rows={3}
      />
      {problem && <p className={styles.problem}>{problem}</p>}
      <div className={styles.endActions}>
        <button type="submit" className={styles.button} disabled={!answer || sending}>
          {sending ? "Sending…" : "Send"}
        </button>
        <button type="button" className={styles.button} disabled={sending} onClick={() => onAsked(false)}>
          Skip
        </button>
      </div>
    </form>
  );
}
