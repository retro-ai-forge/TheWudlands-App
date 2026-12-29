"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import HelpCard from "../HelpCard";
import styles from "./page.module.css";
import h from "@/app/styles/headings.module.css";
import { useWallet } from "@/app/main/WalletProvider";
import {
  ALL_TUTORIALS,
  FINISH_KINDS,
  RESULT_MESSAGE,
  STEP_MESSAGE,
  TUTORIAL_SETS,
  attemptStep,
  loadProgress,
  resetTutorial,
  type SeenStory,
  type StepAttempt,
  type Tutorial,
  type TutorialProgress,
} from "@/app/lib/tutorials";
import { QUEST_TEXTS } from "./questTexts";
import TutorialConstellation from "./TutorialConstellation";
import WelcomeWriter from "./WelcomeWriter";
import { loadGifts } from "@/app/lib/gifts";
import { HANDBOOK_ANCHORS } from "../tools/handbookAnchors";

// The tutorial page. On a computer (950 px and wider) one tutorial sits in a
// panel on the left and the story editor fills the rest of the page, so a
// player reads a step and does it at once; the panel folds away and a
// "Tutorial" tab brings it back. Narrower, everything is a readable page under
// a "Better on a computer" note. The server renders that page (for search
// engines and phones); a wide screen switches after loading.
//
// The selector lists the tutorials (app/lib/tutorials.ts, by set: Easy Peasy
// first), done in order - a later one can be read, greyed, until the earlier
// ones are finished. The Handbook that followed them is in Creator Tools now
// (app/create/tools/Handbook.tsx); its old #links here are forwarded there.
// Earning needs a login: the server checks every step (backend/tutorials/).
// Steps the page can finish have a Finish button; the others are checked by
// the editor's Tutorial check, which tells this page the answer (postMessage).

type Pick = { kind: "tutorial"; id: string };

// Also in page.module.css (.contentPending, .editorLoading): change both together.
const MIN_WIDTH = 950;
const STORE_KEY = "wudlands_tutorial_pick";
/** Steps of kind "told" done before logging in, as "tutorial/step"; sent once logged in. */
const TOLD_KEY = "wudlands_tutorial_told";
const LOGGED_IN_MESSAGE = "wudlands-tutorial-logged-in";
const LOGIN_REQUEST_MESSAGE = "wudlands-tutorial-login";

const FIRST: Pick = { kind: "tutorial", id: ALL_TUTORIALS[0].tutorial.id };

const pickKey = (p: Pick) => `t:${p.id}`;

/** A stored pick; an old Handbook one ("h:2") or a quest that's gone gives null. */
function parsePick(key: string | null): Pick | null {
  if (key?.startsWith("t:") && ALL_TUTORIALS.some((t) => t.tutorial.id === key.slice(2))) return { kind: "tutorial", id: key.slice(2) };
  return null;
}

function readTold(): string[] {
  try {
    const value = JSON.parse(localStorage.getItem(TOLD_KEY) || "[]");
    return Array.isArray(value) ? value.filter((v) => typeof v === "string") : [];
  } catch {
    return [];
  }
}

function writeTold(told: string[]) {
  try {
    if (told.length) localStorage.setItem(TOLD_KEY, JSON.stringify(told));
    else localStorage.removeItem(TOLD_KEY);
  } catch {
    // Without storage a step done before logging in is simply done again.
  }
}

function Notice() {
  const [copied, setCopied] = useState(false);
  return (
    <div className={styles.pcNotice}>
      <p className={styles.pcNoticeTitle}>Better on a computer</p>
      <p className={styles.body}>
        The tutorial opens beside the story editor, which needs a computer with a wide screen. Open this page on your
        PC; you can read it here meanwhile.
      </p>
      <button
        type="button"
        className={styles.downloadButton}
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(window.location.href.split("#")[0]);
            setCopied(true);
          } catch {
            setCopied(false);
          }
        }}
      >
        {copied ? "Copied" : "Copy link"}
      </button>
    </div>
  );
}

/** A tutorial as plain reading (phones, search engines): every step, no buttons. */
function TutorialReading({ tutorial, index }: { tutorial: Tutorial; index: number }) {
  const text = QUEST_TEXTS[tutorial.id];
  return (
    <section id={`tutorial-${tutorial.id}`} className={styles.level} aria-labelledby={`tutorial-${tutorial.id}-title`}>
      <h2 id={`tutorial-${tutorial.id}-title`} className={h.section}>Quest {index + 1}: {tutorial.title}</h2>
      {text && <p className={styles.body}>{text.intro}</p>}
      {tutorial.steps.map((step, i) => (
        <div key={step.id} className={styles.stepReading}>
          <h3 className={`${h.sub} ${h.muted}`}>Step {i + 1}: {step.title}</h3>
          {text?.steps[step.id] && (
            <>
              {text.steps[step.id].body}
            </>
          )}
        </div>
      ))}
    </section>
  );
}

/** "abcd…wxyz" for a long id, with the whole id on hover: three columns must fit the panel. */
function ShortId({ id, className = "" }: { id: string; className?: string }) {
  return <span className={`${styles.code} ${className}`} title={id}>{id.length > 10 ? `${id.slice(0, 4)}…${id.slice(-4)}` : id || "-"}</span>;
}

// The import lesson's before and after: secret id and IFID of each story it saw.
// One row per step of the import lesson, growing with it: step 1 shows only the
// first row, each later step adds its own.
function SecretIds({ seen, upTo }: { seen: Record<string, SeenStory>; upTo: number }) {
  const rows: [string, SeenStory | undefined][] = (
    [
      ["Before", seen.export],
      ["Import over", seen["import-over"]],
      ["Delete+Import", seen["delete-import"]],
    ] as [string, SeenStory | undefined][]
  ).slice(0, upTo + 1);
  return (
    <table className={`${styles.table} ${styles.idTable}`}>
      {upTo === 0 && <caption className={styles.idCaption}>Here are the secret_id and the public IFID of your story.</caption>}
      <thead>
        <tr><th>Story</th><th>Secret_id</th><th>IFID</th></tr>
      </thead>
      <tbody>
        {rows.map(([label, story]) => (
          <tr key={label}>
            {/* "Delete+" over "Import" in a narrow panel. */}
            <td>{label === "Delete+Import" ? <>Delete+<wbr />Import</> : label}</td>
            <td>
              {/* Delete+Import: the new secret_id, the lesson's point, in red. */}
              {story ? <ShortId id={story.storyId} className={label === "Delete+Import" ? styles.newId : ""} /> : "-"}
            </td>
            <td>{story ? <ShortId id={story.ifid} /> : "-"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Quest 2's Reset, under the ids table on steps 2 and 3, where a story that doesn't fit shows:
 * starts the lesson over at step 1 (backend tutorials.reset), for a player who exported the wrong
 * story or lost it - otherwise Import Over It could never pass. Asks first; its own state, so
 * leaving the step forgets the question. */
function ResetLesson({ busy, onReset }: { busy: boolean; onReset: () => void }) {
  const [asking, setAsking] = useState(false);
  if (!asking) {
    return (
      <div className={`${styles.stepActions} ${styles.stepActionsEnd}`}>
        <button type="button" className={styles.stepButton} onClick={() => setAsking(true)}>
          Reset
        </button>
      </div>
    );
  }
  return (
    <div className={styles.stepActions}>
      <p className={styles.stepHint}>
        Start this quest over at step 1? Its ticked steps and the ids in the table are forgotten; your stories stay as they are.
      </p>
      <div className={`${styles.stepActionsEnd} ${styles.resetButtons}`}>
        <button type="button" className={styles.stepButton} onClick={() => setAsking(false)} disabled={busy}>
          Cancel
        </button>
        <button type="button" className={`${styles.stepButton} ${styles.stepButtonLit}`} onClick={onReset} disabled={busy}>
          {busy ? "Resetting…" : "Reset"}
        </button>
      </div>
    </div>
  );
}

/** A check that didn't pass: its problems, shown under the step it was for. "Step done" and
 * "Quest finished" are read from the progress, so they show however the step was earned. */
type Answer = { tutorial: string; step: string; lines: string[] };

export default function TutorialWorkspace({ intro }: { intro: React.ReactNode }) {
  const { verified, logIn } = useWallet();
  const [wide, setWide] = useState<boolean | null>(null);
  const [pick, setPick] = useState<Pick>(FIRST);
  const [stepAt, setStepAt] = useState<Record<string, number>>({});
  const [panelOpen, setPanelOpen] = useState(true);
  const [headerHeight, setHeaderHeight] = useState(46);
  const [progress, setProgress] = useState<TutorialProgress | null>(null);
  const [told, setTold] = useState<string[]>([]);
  const [answer, setAnswer] = useState<Answer | null>(null);
  /** How many answers have come: each one is scrolled into view, below a long step's text. */
  const [answers, setAnswers] = useState(0);
  const answerRef = useRef<HTMLDivElement>(null);
  const [busy, setBusy] = useState(false);
  /** The whole step list instead of the one-step window. */
  const [allSteps, setAllSteps] = useState(false);
  /** How often the editor frame has loaded (it reloads itself after a login). */
  const [frameLoads, setFrameLoads] = useState(0);
  const panelRef = useRef<HTMLDivElement>(null);
  const frameRef = useRef<HTMLIFrameElement>(null);
  const syncing = useRef(false);

  useEffect(() => {
    const mq = window.matchMedia(`(min-width: ${MIN_WIDTH}px)`);
    // Only on the way up (2026-12-29): a page opened narrow turns into the editor once
    // the window is wide enough, but an open editor stays when the window narrows, since
    // the readable page would drop the editor's frame and reload it from scratch.
    const update = () => setWide((was) => was === true || mq.matches);
    update();
    mq.addEventListener("change", update);
    const header = document.querySelector("header");
    if (header) setHeaderHeight(Math.round(header.getBoundingClientRect().height));
    setTold(readTold());
    return () => mq.removeEventListener("change", update);
  }, []);

  // The player's progress, read again at every login.
  useEffect(() => {
    if (!verified) {
      setProgress(null);
      return;
    }
    setAnswer(null); // "You're not logged in yet" no longer holds
    let live = true;
    loadProgress().then((p) => live && setProgress(p)).catch(() => undefined);
    return () => {
      live = false;
    };
  }, [verified]);

  // A key account's limits, for the n/16 in the constellation's corner (quest stars given of
  // the 16 a key may give) and its popup (the gifts held): read at every login and when a
  // quest is finished. Null for a wallet.
  const [keyStars, setKeyStars] = useState<{ limit: number } | null>(null);
  const finishedCount = progress
    ? Object.values(progress.tutorials).filter((t) => t.finishedAt).length
    : 0;
  useEffect(() => {
    if (!verified) {
      setKeyStars(null);
      return;
    }
    let live = true;
    loadGifts()
      .then(
        (g) =>
          live &&
          setKeyStars(
            g && !g.canClaim
              ? { limit: g.keyQuestStars }
              : null,
          ),
      )
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [verified, finishedCount]);

  const done = useCallback(
    (tutorialId: string): Set<string> => {
      const steps = Object.keys(progress?.tutorials[tutorialId]?.steps ?? {});
      // Also right after a login, until they are sent: the step shown mustn't jump back meanwhile.
      const local = told.filter((t) => t.startsWith(`${tutorialId}/`)).map((t) => t.split("/")[1]);
      return new Set([...steps, ...local]);
    },
    [progress, told],
  );

  const finished = useCallback((tutorialId: string) => Boolean(progress?.tutorials[tutorialId]?.finishedAt), [progress]);

  /** The earlier tutorial still to finish, if any - across the sets too (backend _blocking_tutorial). */
  const blocking = useCallback(
    (index: number) => ALL_TUTORIALS.slice(0, index).find(({ tutorial }) => !finished(tutorial.id))?.tutorial ?? null,
    [finished],
  );

  // The page never moves on by itself: a passed step stays shown with "Step done" (the last
  // one "Quest finished") and Next step / Next quest pulses until the player clicks it.
  const take = useCallback((attempt: StepAttempt) => {
    if (attempt.progress) setProgress(attempt.progress);
    setAnswers((n) => n + 1);
    setAnswer((a) =>
      !attempt.passed
        ? { tutorial: attempt.tutorial, step: attempt.step, lines: attempt.problems }
        : a && a.tutorial === attempt.tutorial && a.step === attempt.step
          ? null
          : a,
    );
  }, []);

  useEffect(() => {
    if (answers > 0) answerRef.current?.scrollIntoView({ block: "nearest" });
  }, [answers]);

  // Once logged in: send what was done before (told steps). The login step itself waits for
  // its Finish like any other, or the page would move on alone. Each step is tried once per
  // visit, so a refusal can't start a loop.
  const tried = useRef(new Set<string>());
  useEffect(() => {
    if (!verified || !progress || syncing.current) return;
    const pending = told.map((t) => t.split("/") as [string, string]);
    const fresh = pending.filter(([t, s]) => !tried.current.has(`${t}/${s}`));
    if (fresh.length === 0) {
      // All tried this visit already (a logout and login again): nothing left to send.
      if (told.length) {
        setTold([]);
        writeTold([]);
      }
      return;
    }
    fresh.forEach(([t, s]) => tried.current.add(`${t}/${s}`));
    syncing.current = true;
    (async () => {
      for (const [tutorialId, stepId] of fresh) {
        try {
          take(await attemptStep(tutorialId, stepId));
        } catch {
          break;
        }
      }
      setTold([]);
      writeTold([]);
      syncing.current = false;
    })();
  }, [verified, progress, told, take]);

  // The Handbook moved to Creator Tools: an old link to one of its sections lands there.
  useEffect(() => {
    const id = decodeURIComponent(window.location.hash.slice(1));
    if (HANDBOOK_ANCHORS.has(id)) window.location.replace(`/create/tools#${encodeURIComponent(id)}`);
  }, []);

  // Where to start on a computer: what was open here last.
  useEffect(() => {
    if (!wide) return;
    try {
      const saved = parsePick(localStorage.getItem(STORE_KEY));
      if (saved) setPick(saved);
    } catch {
      // Without storage the page starts at the first tutorial.
    }
  }, [wide]);

  const choose = useCallback((next: Pick) => {
    setPick(next);
    setAnswer(null);
    try {
      localStorage.setItem(STORE_KEY, pickKey(next));
    } catch {
      // Without storage the page simply starts at the first tutorial next time.
    }
    panelRef.current?.scrollTo({ top: 0 });
  }, []);

  const current = ALL_TUTORIALS.find((t) => t.tutorial.id === pick.id) ?? ALL_TUTORIALS[0];
  const nextQuest = current ? ALL_TUTORIALS[ALL_TUTORIALS.indexOf(current) + 1] ?? null : null;

  // The step shown: the one chosen, else the next open one.
  const stepIndex = useMemo(() => {
    if (!current) return 0;
    const chosen = stepAt[current.tutorial.id];
    if (chosen !== undefined) return chosen;
    const doneHere = done(current.tutorial.id);
    const next = current.tutorial.steps.findIndex((s) => !doneHere.has(s.id));
    return next < 0 ? current.tutorial.steps.length - 1 : next;
  }, [current, stepAt, done]);

  const step = current?.tutorial.steps[stepIndex] ?? null;

  // "The next open one" would move on each time a step is passed, so once the progress it
  // comes from is known (logged in, the steps done before the login sent) the step is pinned.
  // Logged out, a Finish pins it (finish below); a login then never jumps either.
  useEffect(() => {
    if (!current || !verified || !progress || told.length > 0) return;
    const id = current.tutorial.id;
    setStepAt((s) => (id in s ? s : { ...s, [id]: stepIndex }));
  }, [current, verified, progress, told, stepIndex]);

  // Tell the editor which step is shown (its Tutorial check sends it along), and that we're logged in.
  useEffect(() => {
    const frame = frameRef.current?.contentWindow;
    if (!frame || frameLoads === 0) return;
    frame.postMessage(
      { type: STEP_MESSAGE, tutorial: current?.tutorial.id ?? null, step: step?.id ?? null },
      window.location.origin,
    );
  }, [current, step, frameLoads]);

  useEffect(() => {
    const frame = frameRef.current?.contentWindow;
    if (frame && frameLoads > 0 && verified) frame.postMessage({ type: LOGGED_IN_MESSAGE }, window.location.origin);
  }, [verified, frameLoads]);

  // The editor's answers and its login button.
  useEffect(() => {
    const listener = (event: MessageEvent) => {
      if (event.origin !== window.location.origin || event.source !== frameRef.current?.contentWindow) return;
      if (event.data?.type === RESULT_MESSAGE && event.data.result) take(event.data.result as StepAttempt);
      if (event.data?.type === LOGIN_REQUEST_MESSAGE) logIn().catch(() => undefined);
    };
    window.addEventListener("message", listener);
    return () => window.removeEventListener("message", listener);
  }, [take, logIn]);

  const finish = useCallback(async () => {
    if (!current || !step) return;
    const tutorialId = current.tutorial.id;
    // Whatever comes back, this step stays shown.
    setStepAt((s) => ({ ...s, [tutorialId]: stepIndex }));
    const show = (lines: string[]) => {
      setAnswer({ tutorial: tutorialId, step: step.id, lines });
      setAnswers((n) => n + 1);
    };
    if (step.check.kind === "told") {
      // The page checks what it can: the editor is past its welcome card.
      const doc = frameRef.current?.contentDocument;
      if (!doc || doc.querySelector(".welcome-route") || !doc.querySelector("#root > *")) {
        show(["The editor still shows its welcome card - click Skip there first."]);
        return;
      }
      if (!verified) {
        const key = `${tutorialId}/${step.id}`;
        const next = told.includes(key) ? told : [...told, key];
        setTold(next);
        writeTold(next);
        setAnswer(null);
        setAnswers((n) => n + 1);
        return;
      }
    }
    if (!verified) {
      show(["You're not logged in yet. Click Log in at the top right of this page, then press Finish again."]);
      return;
    }
    setBusy(true);
    try {
      take(await attemptStep(tutorialId, step.id));
    } catch (e) {
      show([e instanceof Error ? e.message : "The check didn't answer. Please try again."]);
    } finally {
      setBusy(false);
    }
  }, [current, step, stepIndex, verified, told, take]);

  const resetQuest = useCallback(async () => {
    if (!current || !step) return;
    const tutorialId = current.tutorial.id;
    setBusy(true);
    try {
      setProgress(await resetTutorial(tutorialId));
      setStepAt((s) => ({ ...s, [tutorialId]: 0 }));
      setAnswer(null);
    } catch (e) {
      setAnswer({
        tutorial: tutorialId,
        step: step.id,
        lines: [e instanceof Error ? e.message : "The reset didn't go through. Please try again."],
      });
    } finally {
      setBusy(false);
    }
  }, [current, step]);

  if (!wide) {
    // The readable page: server-rendered, and on phones under the note. Until the width
    // is known (wide === null: the server's HTML and the first render) a wide screen sees
    // only a loading line instead, by CSS alone, so the page doesn't flash before the
    // editor; the words stay in the HTML for search engines (2026-12-29).
    return (
      <>
      {wide === null && (
        <p className={styles.editorLoading} role="status">
          The quill is cut and the ink is mixed: the story editor opens in a moment.
        </p>
      )}
      <div className={`${styles.content} ${wide === null ? styles.contentPending : ""}`}>
        {intro}
        {wide === false && <Notice />}
        {ALL_TUTORIALS.map(({ tutorial, index }) => (
          <TutorialReading key={tutorial.id} tutorial={tutorial} index={index} />
        ))}
        <HelpCard />
      </div>
      </>
    );
  }

  const selector = (
    <label className={styles.levelPick}>
      <span className={h.visuallyHidden}>Tutorial</span>
      <select
        id="tutorial-level"
        value={pickKey(pick)}
        onChange={(e) => choose(parsePick(e.target.value) ?? FIRST)}
      >
        {TUTORIAL_SETS.map((set) => (
          <optgroup key={set.id} label={`Quests: ${set.title}`}>
            {ALL_TUTORIALS.filter((q) => q.set === set).map(({ tutorial: t, index: i }) => (
              <option key={t.id} value={`t:${t.id}`}>
                {`${i + 1}. ${t.title}${finished(t.id) ? " ★" : blocking(i) ? " (later)" : ""}`}
              </option>
            ))}
          </optgroup>
        ))}
      </select>
    </label>
  );

  // The constellation: as many gold stars as quests finished, those claimed by a hero hollow.
  const litCount = ALL_TUTORIALS.filter(({ tutorial }) => finished(tutorial.id)).length;
  const claimedCount = ALL_TUTORIALS.filter(({ tutorial }) => progress?.tutorials[tutorial.id]?.claimedBy).length;

  let content: React.ReactNode;
  if (current && step) {
    const { tutorial, index } = current;
    const text = QUEST_TEXTS[tutorial.id];
    const doneHere = done(tutorial.id);
    const locked = blocking(index);
    const stepText = text?.steps[step.id];
    const steps = tutorial.steps;
    const start = stepIndex;
    const doneCount = steps.filter((s) => doneHere.has(s.id)).length;
    const windowed = !allSteps && steps.length > 1;
    const failed = answer && answer.tutorial === tutorial.id && answer.step === step.id ? answer : null;
    const doneNote = failed
      ? null
      : stepIndex === steps.length - 1 && finished(tutorial.id)
        ? `Quest finished - "${tutorial.starTitle}" is yours, for a hero to claim on their star map.`
        : doneHere.has(step.id)
          ? index === 0 && stepIndex === 0
            ? // The very first step of all: a newcomer is told where to go on.
              <>Step done, continue with <span className={styles.btn}>Next Step</span> below</>
            : "Step done."
          : null;
    // Also while the steps done before the login are being sent: the next one is refused until then.
    const checking = busy || (verified && told.length > 0);
    // The step shown is done and the next isn't yet: Next step calls (pulses).
    const stepDone = doneHere.has(step.id) && !doneHere.has(tutorial.steps[stepIndex + 1]?.id ?? "");
    content = (
      <section className={styles.level} aria-labelledby="tutorial-title">
        <TutorialConstellation className={styles.constellation} litCount={litCount} claimedCount={claimedCount} loggedIn={verified} keyStars={keyStars} />
        <h2 id="tutorial-title" className={`${h.section} ${styles.questTitle}`}>Quest {index + 1}: {tutorial.title}</h2>
        {locked && (
          <p className={styles.lockedNote}>
            Please do the quests in order: finish &quot;{locked.title}&quot; first. You can read this one meanwhile.
          </p>
        )}
        <div className={locked ? styles.greyed : undefined}>
          <p className={styles.tutorialIntro}>
            {text?.intro}
            {!verified && <> Log in to earn its star.</>}
          </p>
          {/* One step at a time - the one shown - unless the whole list is open; a finished
              step slides up and out (the list moves, the window stays). With one step shown,
              its row and the step box are one card: one frame, one gradient. */}
          {steps.length > 1 && (
            <button type="button" className={styles.stepsToggle} onClick={() => setAllSteps(!allSteps)} aria-expanded={allSteps}>
              {allSteps ? "Show fewer" : `${doneCount ? `✓ ${doneCount} done · ` : ""}show all ${steps.length} steps`}
            </button>
          )}
          <div className={windowed ? styles.stepCard : undefined}>
            <div className={`${styles.steps} ${windowed ? styles.stepsJoined : ""}`}>
              <div className={windowed ? styles.stepWindow : undefined}>
                <ol
                  className={styles.stepList}
                  style={windowed ? ({ "--start": start } as React.CSSProperties) : undefined}
                >
                  {tutorial.steps.map((s, i) => {
                    const hidden = windowed && i !== start;
                    return (
                      <li key={s.id} inert={hidden} aria-hidden={hidden || undefined}>
                        <button
                          type="button"
                          className={[
                            styles.stepItem,
                            i === stepIndex ? styles.stepCurrent : "",
                            doneHere.has(s.id) ? styles.stepDone : "",
                          ].join(" ")}
                          aria-current={i === stepIndex ? "step" : undefined}
                          onClick={() => {
                            setStepAt((at) => ({ ...at, [tutorial.id]: i }));
                            setAnswer(null);
                          }}
                        >
                          <span className={styles.stepMark} aria-hidden="true">{doneHere.has(s.id) ? "✓" : i + 1}</span>
                          <span className={styles.stepTitle}>{s.title}</span>
                          {doneHere.has(s.id) && <span className={h.visuallyHidden}> (done)</span>}
                        </button>
                      </li>
                    );
                  })}
                </ol>
              </div>
            </div>
            <div className={styles.stepNow}>
              <p className={styles.levelNum}>Step {stepIndex + 1} of {tutorial.steps.length}</p>
              {stepText?.body}
              {tutorial.id === "imports" && (
                <SecretIds seen={progress?.tutorials[tutorial.id]?.seen ?? {}} upTo={stepIndex} />
              )}
              {/* Only before the quest is finished: a finished one keeps its ids and its star. */}
              {tutorial.id === "imports" &&
                stepIndex > 0 &&
                verified &&
                !finished(tutorial.id) &&
                (doneCount > 0 || Object.keys(progress?.tutorials[tutorial.id]?.seen ?? {}).length > 0) && (
                  <ResetLesson busy={busy} onReset={resetQuest} />
                )}
              {!locked && (
                // A step the page finishes has its button; one the editor checks says so in its own
                // text, so only a player still logged out gets a word here.
                FINISH_KINDS.has(step.check.kind) ? (
                  <div className={`${styles.stepActions} ${styles.stepActionsEnd}`}>
                    {step.check.kind === "login" && verified && !doneHere.has(step.id) && (
                      <p className={styles.stepHint} role="status">Logged in</p>
                    )}
                    <button type="button" className={`${styles.stepButton} ${styles.stepButtonLit}`} onClick={finish} disabled={checking}>
                      {checking ? "Checking…" : "Finish"}
                    </button>
                  </div>
                ) : (
                  !verified && (
                    <div className={styles.stepActions}>
                      <p className={styles.stepHint}>Log in first, then press <span className={styles.btn}>Quest check</span> in the editor.</p>
                    </div>
                  )
                )
              )}
              {failed && (
                <div ref={answerRef} className={`${styles.answer} ${styles.answerNo}`} role="status">
                  {failed.lines.map((line) => <p key={line}>{line}</p>)}
                </div>
              )}
              {doneNote && (
                <div ref={answerRef} className={`${styles.answer} ${styles.answerOk}`} role="status">
                  <p>{doneNote}</p>
                </div>
              )}
            </div>
          </div>
          <div className={styles.levelNav}>
            <button
              type="button"
              className={styles.stepButton}
              disabled={stepIndex === 0}
              onClick={() => {
                setStepAt((at) => ({ ...at, [tutorial.id]: stepIndex - 1 }));
                setAnswer(null);
              }}
            >
              &larr; Back
            </button>
            {stepIndex === tutorial.steps.length - 1 && nextQuest ? (
              // On the last step the way on is the next quest (the selector above follows);
              // its letters pulse once this quest is done.
              <button
                type="button"
                className={`${styles.stepButton} ${finished(tutorial.id) ? styles.nextQuestReady : ""}`}
                onClick={() => choose({ kind: "tutorial", id: nextQuest.tutorial.id })}
              >
                Next quest &rarr;
              </button>
            ) : (
              <button
                type="button"
                className={`${styles.stepButton} ${stepDone ? styles.nextQuestReady : ""}`}
                disabled={stepIndex === tutorial.steps.length - 1}
                onClick={() => {
                  setStepAt((at) => ({ ...at, [tutorial.id]: stepIndex + 1 }));
                  setAnswer(null);
                }}
              >
                Next step &rarr;
              </button>
            )}
          </div>
        </div>
      </section>
    );
  }

  return (
    <div
      className={`${styles.workspace} ${panelOpen ? "" : styles.workspaceFolded}`}
      style={{ top: headerHeight }}
    >
      <h1 className={h.visuallyHidden}>Story Editor Tutorial</h1>
      {panelOpen ? (
        <aside className={styles.panel} aria-label="Tutorial">
          <div className={styles.panelBar}>
            {selector}
            <button type="button" className={styles.foldButton} onClick={() => setPanelOpen(false)} aria-label="Fold the tutorial away">
              &laquo;
            </button>
          </div>
          <div ref={panelRef} className={styles.panelScroll}>
            {content}
            <HelpCard iconAtEnd />
          </div>
        </aside>
      ) : (
        <button type="button" className={styles.reopenTab} onClick={() => setPanelOpen(true)}>
          Tutorial
        </button>
      )}
      <iframe
        ref={frameRef}
        src="/twine/?tutorial=1"
        title="Story editor"
        className={styles.editorFrame}
        onLoad={() => setFrameLoads((n) => n + 1)}
      />
      <WelcomeWriter />
    </div>
  );
}

