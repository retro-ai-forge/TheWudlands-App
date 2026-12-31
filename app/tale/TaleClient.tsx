"use client";

// The tale page for a test run (ARCHITECTURE.md "The tale page" and "Test
// runs"): only the scene, full screen, in its sealed frame; the small
// triangle in the lower-left corner opens the menu; at the end a summary of
// what the run would have done. Opening the page with no test run of the
// story yet starts one (the link was the wish to play), and a reload shows the
// run where it is. The server checks every click; the page only shows.

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { DUNGEON_FLAVOR_LINES } from "@/app/dungeonFlavorText";
import { useHeaderVisibility } from "@/app/main/HeaderVisibilityProvider";
import { useWallet } from "@/app/main/WalletProvider";
import h from "@/app/styles/headings.module.css";
import { SceneFrame } from "./SceneFrame";
import { TaleEnd } from "./TaleEnd";
import { LootFound } from "./TaleLoot";
import { TaleMenu, type GearChange, type MenuFolds } from "./TaleMenu";
import type { TaleChoice } from "./sceneFrame";
import {
  LONG_WAIT,
  NO_ANSWER,
  SHOW_ODDS_KEY,
  STALE,
  checkHasImpact,
  detailOf,
  heroImpact,
  oddsLine,
  type TaleCheckResult,
  type TaleHero,
  type TaleStory,
  type TestRunView,
} from "./testRun";
import styles from "./tale.module.css";

type Phase = "loading" | "run" | "login" | "error";
type Answer = { status: number; data: unknown };
/** Each run keeps its look: the title, the story's stylesheet, its picture folder,
 *  and the story's details and scene names for the menu. */
type Look = { title: string; stylesheet: string; imageBase: string; story: TaleStory | null; scenes: string[] };

// While a click is on its way (decided 2026-12-18): at once the choices grey
// out; after about 1.5 s the waiting lines; after about 8 s a plain line too.
const LINES_AFTER_MS = 1500;
const LONG_AFTER_MS = 8000;
const LINE_EVERY_MS = 2600;

export default function TaleClient({ owner, storyId }: { owner: string; storyId: string }) {
  const [phase, setPhase] = useState<Phase>("loading");
  const [fatal, setFatal] = useState<{ message: string; retry: boolean } | null>(null);
  const [view, setView] = useState<TestRunView | null>(null);
  const [look, setLook] = useState<Look>({ title: "", stylesheet: "", imageBase: "", story: null, scenes: [] });
  const [sceneVersion, setSceneVersion] = useState(0);
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  const [waitStage, setWaitStage] = useState(0);
  const waitTimers = useRef<number[]>([]);
  const [band, setBand] = useState<{ text: string; error: boolean } | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [asking, setAsking] = useState(false);
  // The menu's fold-outs stay open or shut between openings of the menu.
  const [folds, setFolds] = useState<MenuFolds>({ story: false, jump: false, stats: false, party: false });
  const handleRef = useRef<HTMLButtonElement>(null);
  // Skill checks: whom the player picked for each `pick` check of this scene
  // (the lead at first, nothing kept), the open pick list, the result line.
  const [picked, setPicked] = useState<Record<number, string>>({});
  const [pickFor, setPickFor] = useState<number | null>(null);
  const [lineOpen, setLineOpen] = useState(false);
  const [lineClosedAt, setLineClosedAt] = useState<number | null>(null);
  const [lootClosedAt, setLootClosedAt] = useState<number | null>(null);
  const [showOdds, setShowOdds] = useState(false);
  const { verified } = useWallet();
  const { setHidden } = useHeaderVisibility();
  const router = useRouter();

  // Only the scene: no header, and the page itself doesn't scroll (the frame does).
  useEffect(() => {
    setHidden(true);
    const root = document.documentElement;
    const before = root.dataset.view;
    root.dataset.view = "tale";
    return () => {
      setHidden(false);
      if (before === undefined) delete root.dataset.view;
      else root.dataset.view = before;
    };
  }, [setHidden]);

  useEffect(() => {
    try {
      setShowOdds(window.localStorage.getItem(SHOW_ODDS_KEY) === "on");
    } catch {
      // Storage may be off: the odds stay hidden.
    }
  }, []);

  const changeShowOdds = useCallback((on: boolean) => {
    setShowOdds(on);
    try {
      window.localStorage.setItem(SHOW_ODDS_KEY, on ? "on" : "off");
    } catch {
      // Kept for this visit only.
    }
  }, []);

  // A new scene: every pick check starts with the lead again.
  useEffect(() => {
    setPicked({});
    setPickFor(null);
    setLineOpen(false);
  }, [sceneVersion]);

  const request = useCallback(
    async (path: string, method = "GET", body?: unknown): Promise<Answer> => {
      const res = await fetch(
        `/api/auth/me/test-runs/${encodeURIComponent(owner)}/${encodeURIComponent(storyId)}${path}`,
        {
          method,
          credentials: "include",
          headers: body === undefined ? undefined : { "Content-Type": "application/json" },
          body: body === undefined ? undefined : JSON.stringify(body),
        }
      );
      return { status: res.status, data: await res.json().catch(() => null) };
    },
    [owner, storyId]
  );

  /** Shows a run as the server sent it; `scene`: its scene is (again) a new one. */
  const show = useCallback((next: unknown, scene: boolean): boolean => {
    const run = next as TestRunView | null;
    if (!run || typeof run.seq !== "number" || !Array.isArray(run.party)) return false;
    if (run.title !== undefined || run.stylesheet !== undefined || run.imageBase !== undefined) {
      setLook((was) => ({
        title: run.title ?? was.title,
        stylesheet: run.stylesheet ?? was.stylesheet,
        imageBase: run.imageBase ?? was.imageBase,
        story: run.story ?? was.story,
        scenes: run.scenes ?? was.scenes,
      }));
    }
    setView(run);
    if (scene) setSceneVersion((n) => n + 1);
    setPhase("run");
    return true;
  }, []);

  const beginWait = useCallback(() => {
    setWaitStage(0);
    waitTimers.current = [
      window.setTimeout(() => setWaitStage(1), LINES_AFTER_MS),
      window.setTimeout(() => setWaitStage(2), LONG_AFTER_MS),
    ];
  }, []);

  const endWait = useCallback(() => {
    waitTimers.current.forEach((timer) => window.clearTimeout(timer));
    waitTimers.current = [];
    setWaitStage(0);
  }, []);

  useEffect(() => endWait, [endWait]);

  // One opening at a time (React runs the first effect twice in development):
  // two would start two runs, the second replacing the first.
  const opening = useRef(false);

  const load = useCallback(async () => {
    if (opening.current) return;
    opening.current = true;
    setPhase("loading");
    setFatal(null);
    try {
      let answer = await request("");
      if (answer.status === 404) {
        // No test run of this story yet: start one (the engine's first scene).
        beginWait();
        try {
          answer = await request("", "POST");
        } finally {
          endWait();
        }
      }
      if (answer.status === 200 && show(answer.data, true)) return;
      if (answer.status === 401) {
        setPhase("login");
        return;
      }
      setFatal({
        message: detailOf(answer.data) ?? `The test run couldn't be opened (error ${answer.status}).`,
        retry: answer.status >= 500,
      });
      setPhase("error");
    } catch {
      setFatal({ message: "No connection to the server.", retry: true });
      setPhase("error");
    } finally {
      opening.current = false;
    }
  }, [request, show, beginWait, endWait]);

  useEffect(() => {
    void load();
  }, [load]);

  // Logged in from this page (the session had run out): open the run again.
  useEffect(() => {
    if (verified && phase === "login") void load();
  }, [verified, phase, load]);

  /**
   * One deed on the run. `engine`: it waits for the story engine (the waiting
   * lines); `scene`: the answer shows a new scene. Resolves with the server's
   * reason when it was refused, or null; `inline` keeps that reason for the
   * caller instead of the band under the scene.
   */
  const act = useCallback(
    async (
      path: string,
      body: unknown,
      { engine, scene, inline = false }: { engine: boolean; scene: boolean; inline?: boolean }
    ): Promise<string | null> => {
      if (busyRef.current) return "Wait for the answer to the last one.";
      busyRef.current = true;
      setBusy(true);
      setBand(null);
      if (engine) beginWait();
      let refused: string | null = null;
      try {
        const answer = await request(path, "POST", body);
        if (answer.status === 200 && show(answer.data, scene)) return null;
        const current = (answer.data as { detail?: { view?: unknown } } | null)?.detail?.view;
        if (answer.status === 409 && current && show(current, true)) {
          setBand({ text: STALE, error: false });
          return STALE;
        }
        if (answer.status === 401) {
          setPhase("login");
          return "Log in again.";
        }
        refused = detailOf(answer.data) ?? `Something went wrong (error ${answer.status}).`;
      } catch {
        refused = NO_ANSWER;
      } finally {
        if (engine) endWait();
        busyRef.current = false;
        setBusy(false);
      }
      if (!inline) setBand({ text: refused, error: true });
      return refused;
    },
    [request, show, beginWait, endWait]
  );

  function choose(choice: TaleChoice, picks: string[]) {
    if (!view || view.status !== "active") return;
    const named = choice.label !== undefined ? { label: choice.label } : { handle: choice.handle };
    void act("/step", { seq: view.seq, choice: named, picks }, { engine: true, scene: true });
  }

  /** Who tries a pick check when the player picked nobody: the lead the scene
   *  was shown with (its name stands by the button), unless fallen. */
  function firstPick(run: TestRunView): TaleHero | undefined {
    const lead = run.shownLeadId ?? run.leadId;
    return run.party.find((hero) => hero.id === lead && !hero.fallen) ?? run.party.find((hero) => !hero.fallen);
  }

  function takeCheck(place: number) {
    if (!view || view.status !== "active" || view.needLead) return;
    const check = view.checks[place];
    if (!check) return;
    setPickFor(null);
    const heroId = check.who === "pick" ? (picked[place] ?? firstPick(view)?.id) : undefined;
    void act("/check", { seq: view.seq, label: check.label, heroId }, { engine: true, scene: true });
  }

  // Only one hero can act: lead, pick and party are the same, so no marks.
  const solo = (view?.party.filter((hero) => !hero.fallen).length ?? 0) < 2;

  const checkNames = useMemo(() => {
    const names: Record<number, string> = {};
    for (const [place, heroId] of Object.entries(picked)) {
      const hero = view?.party.find((h) => h.id === heroId);
      if (hero) names[Number(place)] = hero.name;
    }
    return names;
  }, [picked, view]);

  const closeMenu = useCallback(() => {
    setMenuOpen(false);
    handleRef.current?.focus();
  }, []);

  /** End (2026-12-20): the ended run is deleted - one gone already counts too -
   *  and the Library opens, where Play on server starts a new one. */
  async function endRun() {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setBand(null);
    let refused: string | null = null;
    try {
      const answer = await request("", "DELETE");
      if (answer.status === 200 || answer.status === 404) {
        router.push("/library");
        // Busy until the Library is there: a second click has nothing to end.
        return;
      }
      const current = (answer.data as { detail?: { view?: unknown } } | null)?.detail?.view;
      if (answer.status === 409 && current && show(current, true)) refused = STALE;
      else if (answer.status === 401) setPhase("login");
      else refused = detailOf(answer.data) ?? `Something went wrong (error ${answer.status}).`;
    } catch {
      refused = NO_ANSWER;
    }
    busyRef.current = false;
    setBusy(false);
    if (refused) setBand({ text: refused, error: refused !== STALE });
  }

  async function startAgain() {
    setMenuOpen(false);
    if ((await act("", undefined, { engine: true, scene: true })) === null) setAsking(false);
  }

  async function breakThread() {
    if (!view) return;
    setMenuOpen(false);
    if ((await act("/break", { seq: view.seq }, { engine: false, scene: false })) === null) setAsking(true);
  }

  async function runAway() {
    if (!view) return;
    setMenuOpen(false);
    await act("/run-away", { seq: view.seq }, { engine: true, scene: true });
  }

  /** Jump to a scene (test runs): the menu closes once the run is there; a
   *  refusal stays in the menu, by the field. */
  async function jumpTo(scene: string): Promise<string | null> {
    if (!view || view.status !== "active") return null;
    const refused = await act("/jump", { seq: view.seq, scene }, { engine: true, scene: true, inline: true });
    if (refused === null) setMenuOpen(false);
    return refused;
  }

  async function sendAnswers(answer: string, note: string): Promise<string | null> {
    try {
      const sent = await request("/break/answers", "POST", { answer, note: note || null });
      if (sent.status === 200) return null;
      return detailOf(sent.data) ?? `Not sent (error ${sent.status}).`;
    } catch {
      return "No connection to the server: not sent.";
    }
  }

  return (
    <div className={styles.tale}>
      <h1 className={h.visuallyHidden}>{look.title ? `Test run: ${look.title}` : "Test run"}</h1>

      {phase === "run" && view && (
        <SceneFrame
          title={look.title}
          imageBase={look.imageBase}
          stylesheet={look.stylesheet}
          html={view.html}
          sceneVersion={sceneVersion}
          choices={view.status === "active" ? view.choices : []}
          inputs={view.inputs}
          waiting={busy || view.needLead}
          solo={solo}
          onChoice={choose}
          checkNames={checkNames}
          onCheck={takeCheck}
          onCheckWho={(place) => view.status === "active" && !view.needLead && !solo && setPickFor(place)}
        />
      )}

      {phase === "run" && view && pickFor !== null && view.checks[pickFor]?.who === "pick" && (
        <div className={styles.picker} role="dialog" aria-labelledby="tale-pick-title">
          <p id="tale-pick-title" className={styles.pickerTitle}>
            Who tries? <span className={styles.pickerCheck}>{view.checks[pickFor].label}</span>
          </p>
          <div className={styles.pickerList}>
            {view.party
              .filter((hero) => !hero.fallen)
              .map((hero) => (
                <button
                  key={hero.id}
                  type="button"
                  className={styles.pickerHero}
                  aria-pressed={(picked[pickFor] ?? firstPick(view)?.id) === hero.id}
                  onClick={() => {
                    setPicked((was) => ({ ...was, [pickFor]: hero.id }));
                    setPickFor(null);
                  }}
                >
                  {hero.name}
                </button>
              ))}
          </div>
          <button type="button" className={styles.close} onClick={() => setPickFor(null)} aria-label="Close">
            ✕
          </button>
        </div>
      )}

      {phase === "run" && view && view.status === "active" && view.needLead && (
        <div className={styles.leadPanel} role="dialog" aria-modal="true" aria-labelledby="tale-new-lead">
          <h2 id="tale-new-lead" className={styles.leadPanelTitle}>
            The lead has fallen
          </h2>
          {view.checkResult && (
            <ul className={styles.checkLines}>
              {view.checkResult.heroes.map((hero) => {
                const said = heroImpact(hero);
                return said ? <li key={hero.id}>{said}</li> : null;
              })}
            </ul>
          )}
          <p>Who leads the others on? The next scene follows the new lead.</p>
          <div className={styles.pickerList}>
            {view.party
              .filter((hero) => !hero.fallen)
              .map((hero) => (
                <button
                  key={hero.id}
                  type="button"
                  className={styles.pickerHero}
                  disabled={busy}
                  onClick={() =>
                    void act("/check/lead", { seq: view.seq, heroId: hero.id }, { engine: true, scene: true })
                  }
                >
                  {hero.name}
                </button>
              ))}
          </div>
        </div>
      )}

      {phase === "run" && view && view.found.length > 0 && lootClosedAt !== view.seq && !busy && !menuOpen && (
        <LootFound
          key={view.seq}
          found={view.found}
          points={view.lootPoints}
          top={view.status === "ended"}
          onClose={() => setLootClosedAt(view.seq)}
        />
      )}

      {phase === "loading" && (
        <div className={styles.center} role="status" aria-live="polite">
          <p>Opening the tale…</p>
          {waitStage > 0 && <WaitLines long={waitStage > 1} />}
        </div>
      )}

      {phase === "login" && (
        <div className={styles.center}>
          <LoginBox />
        </div>
      )}

      {phase === "error" && fatal && (
        <div className={styles.center}>
          <p className={styles.problem}>{fatal.message}</p>
          <div className={styles.endActions}>
            {fatal.retry && (
              <button type="button" className={styles.button} onClick={() => void load()}>
                Try again
              </button>
            )}
            <Link href="/library" className={styles.button}>
              Back to the Library
            </Link>
          </div>
        </div>
      )}

      {phase === "run" && view && (waitStage > 0 || band) && (
        <div
          className={view.status === "ended" ? `${styles.band} ${styles.top}` : styles.band}
          role="status"
          aria-live="polite"
        >
          {waitStage > 0 ? (
            <WaitLines long={waitStage > 1} />
          ) : (
            band && (
              <>
                <p className={band.error ? styles.problem : undefined}>{band.text}</p>
                <button type="button" className={styles.close} onClick={() => setBand(null)} aria-label="Dismiss">
                  ✕
                </button>
              </>
            )
          )}
        </div>
      )}

      {phase === "run" &&
        view?.checkResult &&
        !view.needLead &&
        waitStage === 0 &&
        !band &&
        lineClosedAt !== view.seq &&
        (showOdds || checkHasImpact(view.checkResult)) && (
          <CheckLine
            result={view.checkResult}
            showOdds={showOdds}
            open={lineOpen}
            top={view.status === "ended"}
            onToggle={() => setLineOpen((was) => !was)}
            onClose={() => setLineClosedAt(view.seq)}
          />
        )}

      {phase === "run" && view?.status === "ended" && (
        <TaleEnd
          key={`${sceneVersion}`}
          view={view}
          asking={asking}
          busy={busy}
          onAnswers={sendAnswers}
          onAsked={() => setAsking(false)}
          onEnd={() => void endRun()}
        />
      )}

      {phase === "run" && view && (
        <button
          ref={handleRef}
          type="button"
          className={styles.handle}
          aria-label="Open the menu"
          aria-haspopup="dialog"
          aria-expanded={menuOpen}
          onClick={() => setMenuOpen(true)}
        >
          <span className={styles.handleMark} aria-hidden="true" />
        </button>
      )}

      {menuOpen && view && (
        <TaleMenu
          view={view}
          title={look.title}
          story={look.story}
          scenes={look.scenes}
          folds={folds}
          onFolds={setFolds}
          busy={busy}
          onClose={closeMenu}
          onLead={(heroId) => void act("/lead", { heroId }, { engine: false, scene: false })}
          onGear={(heroId, change: GearChange) =>
            act("/equipment", { heroId, ...change }, { engine: false, scene: false, inline: true })
          }
          onJump={jumpTo}
          onVariable={(name, value) =>
            act("/variable", { name, value }, { engine: false, scene: false, inline: true })
          }
          showOdds={showOdds}
          onShowOdds={changeShowOdds}
          onRunAway={() => void runAway()}
          onBreak={() => void breakThread()}
          onStartAgain={() => void startAgain()}
        />
      )}
    </div>
  );
}

/** What the last skill check came to, beside the menu's triangle: who lost what,
 *  who died, a deed's Legend, and with Show odds the roll against the chance.
 *  One line; a tap shows all of it. It never blocks the scene. */
function CheckLine({
  result,
  showOdds,
  open,
  top,
  onToggle,
  onClose,
}: {
  result: TaleCheckResult;
  showOdds: boolean;
  open: boolean;
  top: boolean;
  onToggle: () => void;
  onClose: () => void;
}) {
  const parts = result.heroes.map(heroImpact).filter((part): part is string => part !== null);
  if (showOdds) parts.push(oddsLine(result));
  const mark = result.passed ? "✓" : "✗";
  return (
    <div className={`${styles.band} ${styles.checkLine} ${top ? styles.top : ""}`} role="status" aria-live="polite">
      <button type="button" className={styles.checkLineText} aria-expanded={open} onClick={onToggle}>
        <span className={result.passed ? styles.checkPassed : styles.checkFailed} aria-hidden="true">
          {mark}
        </span>{" "}
        <span className={h.visuallyHidden}>{result.passed ? "Passed: " : "Failed: "}</span>
        <span className={styles.checkLabel}>{result.label}</span>
        {open ? (
          <ul className={styles.checkLines}>
            {parts.map((part) => (
              <li key={part}>{part}</li>
            ))}
          </ul>
        ) : (
          parts.length > 0 && <> · {parts.join(" · ")}</>
        )}
      </button>
      <button type="button" className={styles.close} onClick={onClose} aria-label="Dismiss">
        ✕
      </button>
    </div>
  );
}

/** The loading lines of the pending view, one at a time, and after about 8 s a plain line. */
function WaitLines({ long }: { long: boolean }) {
  const [at, setAt] = useState(() => Math.floor(Math.random() * DUNGEON_FLAVOR_LINES.length));
  useEffect(() => {
    const timer = window.setInterval(() => {
      if (document.hidden) return;
      setAt((was) => (was + 1 + Math.floor(Math.random() * (DUNGEON_FLAVOR_LINES.length - 1))) % DUNGEON_FLAVOR_LINES.length);
    }, LINE_EVERY_MS);
    return () => window.clearInterval(timer);
  }, []);
  return (
    <div className={styles.wait}>
      <p className={styles.waitLine}>{DUNGEON_FLAVOR_LINES[at]}</p>
      {long && <p>{LONG_WAIT}</p>}
    </div>
  );
}

/** The session ran out: log in here, and the run opens again where it was. */
function LoginBox() {
  const { logIn, isConnecting, isSigning } = useWallet();
  const [problem, setProblem] = useState<string | null>(null);
  return (
    <>
      <p>Log in to play this test run: only the tale&apos;s storyteller and the reviewers can.</p>
      <button
        type="button"
        className={styles.button}
        disabled={isConnecting || isSigning}
        onClick={() => {
          setProblem(null);
          logIn().catch(() => setProblem("Log in failed. Please try again."));
        }}
      >
        Log in
      </button>
      {problem && <p className={styles.problem}>{problem}</p>}
    </>
  );
}
