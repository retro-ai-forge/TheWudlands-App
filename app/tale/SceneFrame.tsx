"use client";

// The scene in its sealed frame (sceneFrame.ts): the frame's page is made once
// per story version, then each scene is put into it, so a click doesn't flash
// an empty page. Clicks on choices and cycles are read here, from the page:
// nothing runs inside the frame.

import { useEffect, useMemo, useRef, useState } from "react";
import {
  FRAME_SANDBOX,
  frameDocument,
  frameHit,
  readPicks,
  setWaiting,
  showCheckNames,
  setSolo,
  showScene,
  showStylesheet,
  turnCycle,
  type TaleChoice,
  type TaleInput,
} from "./sceneFrame";
import styles from "./tale.module.css";

export function SceneFrame({
  title,
  imageBase,
  stylesheet,
  html,
  sceneVersion,
  choices,
  inputs,
  waiting,
  solo,
  onChoice,
  checkNames,
  onCheck,
  onCheckWho,
}: {
  title: string;
  imageBase: string;
  stylesheet: string;
  html: string;
  /** Changes whenever a new scene (or the same one again) comes from the server. */
  sceneVersion: number;
  choices: TaleChoice[];
  inputs: TaleInput[];
  /** A click is on its way: the choices are greyed out and take no clicks. */
  waiting: boolean;
  /** Only one hero can act: the checks show no mark of who takes them. */
  solo: boolean;
  onChoice: (choice: TaleChoice, picks: string[]) => void;
  /** Who tries each `pick` check, by its place: shown as text by its button. */
  checkNames: Record<number, string>;
  /** A skill check's button, by its place in the scene's checks. */
  onCheck: (place: number) => void;
  /** The name by a `pick` check: choose who tries. */
  onCheckWho: (place: number) => void;
}) {
  const frameRef = useRef<HTMLIFrameElement>(null);
  const [doc, setDoc] = useState<Document | null>(null);
  const srcDoc = useMemo(() => frameDocument(imageBase), [imageBase]);
  // The listeners stay on the frame's page; they read the scene as it is now.
  const latest = useRef({ choices, inputs, waiting, onChoice, onCheck, onCheckWho });
  latest.current = { choices, inputs, waiting, onChoice, onCheck, onCheckWho };
  // Each page of the frame gets its listeners once: twice would send each click twice.
  const wired = useRef(new WeakSet<Document>());

  function handleLoad() {
    const page = frameRef.current?.contentDocument;
    if (!page || !page.getElementById("passages") || wired.current.has(page)) return;
    wired.current.add(page);

    // A click on a choice or a cycle; true when the click was one of them.
    const act = (target: EventTarget | null): boolean => {
      const hit = frameHit(target);
      if (!hit) return false;
      const now = latest.current;
      if (now.waiting) return true;
      if ("check" in hit) {
        now.onCheck(hit.check);
      } else if ("checkWho" in hit) {
        now.onCheckWho(hit.checkWho);
      } else if ("cycle" in hit) {
        turnCycle(hit.cycle, now.inputs[hit.input]);
      } else if (now.choices[hit.choice]) {
        now.onChoice(now.choices[hit.choice], readPicks(page, now.inputs));
      }
      return true;
    };
    page.addEventListener("click", (event) => {
      if (act(event.target)) event.preventDefault();
    });
    // Links and cycles aren't buttons: Enter and Space work them here (a
    // button's own Enter and Space already end in a click).
    page.addEventListener("keydown", (event) => {
      const target = event.target as Element | null;
      if ((event.key !== "Enter" && event.key !== " ") || !target || target.tagName === "BUTTON") return;
      if (act(target)) event.preventDefault();
    });
    setDoc(page);
  }

  useEffect(() => {
    if (doc) showStylesheet(doc, stylesheet);
  }, [doc, stylesheet]);

  useEffect(() => {
    if (doc) showScene(doc, html);
    // sceneVersion: the same HTML again is still a new scene (fresh inputs, at the top).
  }, [doc, html, sceneVersion]);

  // After the scene: showScene put the names back as the engine drew them.
  useEffect(() => {
    if (doc) showCheckNames(doc, checkNames);
  }, [doc, html, sceneVersion, checkNames]);

  useEffect(() => {
    if (doc) setWaiting(doc, waiting);
  }, [doc, waiting]);

  useEffect(() => {
    if (doc) setSolo(doc, solo);
  }, [doc, solo]);

  return (
    <iframe
      ref={frameRef}
      className={styles.frame}
      title={title || "The scene"}
      sandbox={FRAME_SANDBOX}
      srcDoc={srcDoc}
      onLoad={handleLoad}
    />
  );
}
