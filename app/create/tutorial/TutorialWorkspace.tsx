"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import HelpCard from "../HelpCard";
import styles from "./page.module.css";
import h from "@/app/styles/headings.module.css";

// The tutorial as levels (strategy paper, step 6). On a computer (950 px and
// wider) one level sits in a panel on the left and the story editor fills the
// rest of the page, so a writer reads a step and does it at once; the panel
// folds away and a "Tutorial" tab brings it back. Narrower, the levels are a
// readable page under a "Better on a computer" note. The server renders that
// page (for search engines and phones); a wide screen switches after loading.

export interface Level {
  id: string;
  title: string;
  goal: string;
  tryIt: React.ReactNode;
  body: React.ReactNode;
  /** The #sections inside this level, so a link to one opens this level. */
  anchors: string[];
}

const MIN_WIDTH = 950;
const STORE_KEY = "wudlands_tutorial_level";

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

function LevelView({ level, index, picture }: { level: Level; index: number; picture?: React.ReactNode }) {
  return (
    <section id={level.id} className={styles.level} aria-labelledby={`${level.id}-title`}>
      <p className={styles.levelNum}>Level {index + 1}</p>
      <h2 id={`${level.id}-title`} className={h.section}>{level.title}</h2>
      <p className={styles.goal}>{level.goal}</p>
      <div className={styles.tryIt}>
        <span className={styles.tryItLabel}>Try it</span>
        <div className={styles.tryItText}>{level.tryIt}</div>
      </div>
      {picture}
      {level.body}
    </section>
  );
}

/** The level holding a #section (a level id, or one of its anchors). */
function levelOf(hash: string, levels: Level[]): number {
  const id = decodeURIComponent(hash.replace(/^#/, ""));
  if (!id) return -1;
  return levels.findIndex((l) => l.id === id || l.anchors.includes(id));
}

/** Open the fold-out a #section sits in (or is), and bring it into view. */
function reveal(id: string, root: HTMLElement | null) {
  const target = root?.querySelector<HTMLElement>(`[id="${CSS.escape(id)}"]`);
  if (!target) return;
  for (let el: HTMLElement | null = target; el && el !== root; el = el.parentElement) {
    if (el instanceof HTMLDetailsElement) el.open = true;
  }
  target.scrollIntoView({ block: "start" });
}

export default function TutorialWorkspace({
  intro,
  levels,
  banner,
}: {
  intro: React.ReactNode;
  levels: Level[];
  /** The intro's picture, shown beside the editor after level 1's Try it. */
  banner?: React.ReactNode;
}) {
  const [wide, setWide] = useState<boolean | null>(null);
  const [active, setActive] = useState(0);
  const [panelOpen, setPanelOpen] = useState(true);
  const [headerHeight, setHeaderHeight] = useState(46);
  const readRef = useRef<HTMLDivElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const mq = window.matchMedia(`(min-width: ${MIN_WIDTH}px)`);
    const update = () => setWide(mq.matches);
    update();
    mq.addEventListener("change", update);
    const header = document.querySelector("header");
    if (header) setHeaderHeight(Math.round(header.getBoundingClientRect().height));
    return () => mq.removeEventListener("change", update);
  }, []);

  // Where to start on a computer: a #section in the address, else the level last
  // open here. A later #section (a link inside a level, or typed) opens its level too.
  useEffect(() => {
    if (!wide) return;
    const openHash = () => {
      const index = levelOf(window.location.hash, levels);
      if (index < 0) return false;
      setActive(index);
      setPanelOpen(true);
      const id = decodeURIComponent(window.location.hash.slice(1));
      // After React has drawn that level.
      requestAnimationFrame(() => requestAnimationFrame(() => reveal(id, panelRef.current)));
      return true;
    };
    if (!openHash()) {
      try {
        const saved = levels.findIndex((l) => l.id === localStorage.getItem(STORE_KEY));
        if (saved >= 0) setActive(saved);
      } catch {
        // Without storage the tutorial starts at level 1.
      }
    }
    window.addEventListener("hashchange", openHash);
    return () => window.removeEventListener("hashchange", openHash);
  }, [wide, levels]);

  // A #section opened in read mode (phone): unfold it there.
  useEffect(() => {
    if (wide !== false || !window.location.hash) return;
    reveal(decodeURIComponent(window.location.hash.slice(1)), readRef.current);
  }, [wide]);

  const go = useCallback((index: number) => {
    setActive(index);
    try {
      localStorage.setItem(STORE_KEY, levels[index].id);
    } catch {
      // Without storage the tutorial simply starts at level 1 next time.
    }
    panelRef.current?.scrollTo({ top: 0 });
  }, [levels]);

  if (!wide) {
    // The readable page: server-rendered, and on phones under the note.
    return (
      <div ref={readRef} className={styles.content}>
        {intro}
        {wide === false && <Notice />}
        {levels.map((level, i) => <LevelView key={level.id} level={level} index={i} />)}
        <HelpCard />
      </div>
    );
  }

  const level = levels[active];
  return (
    <div
      className={`${styles.workspace} ${panelOpen ? "" : styles.workspaceFolded}`}
      style={{ top: headerHeight }}
    >
      <h1 className={h.visuallyHidden}>Story Editor Tutorial</h1>
      {panelOpen ? (
        <aside className={styles.panel} aria-label="Tutorial">
          <div className={styles.panelBar}>
            <label className={styles.levelPick}>
              <span className={h.visuallyHidden}>Level</span>
              <select id="tutorial-level" value={active} onChange={(e) => go(Number(e.target.value))}>
                {levels.map((l, i) => (
                  <option key={l.id} value={i}>{`${i + 1}. ${l.title}`}</option>
                ))}
              </select>
            </label>
            <button type="button" className={styles.foldButton} onClick={() => setPanelOpen(false)} aria-label="Fold the tutorial away">
              &laquo;
            </button>
          </div>
          <div ref={panelRef} className={styles.panelScroll}>
            <LevelView level={level} index={active} picture={active === 0 ? banner : undefined} />
            <div className={styles.levelNav}>
              <button type="button" className={styles.downloadButton} disabled={active === 0} onClick={() => go(active - 1)}>
                &larr; Back
              </button>
              <button
                type="button"
                className={styles.downloadButton}
                disabled={active === levels.length - 1}
                onClick={() => go(active + 1)}
              >
                Next step &rarr;
              </button>
            </div>
            <HelpCard iconAtEnd />
          </div>
        </aside>
      ) : (
        <button type="button" className={styles.reopenTab} onClick={() => setPanelOpen(true)}>
          Tutorial
        </button>
      )}
      <iframe src="/twine/" title="Story editor" className={styles.editorFrame} />
    </div>
  );
}
