// The tale page's sealed frame (ARCHITECTURE.md "What the player receives"):
// the scene's cleaned HTML in an iframe, styled as the editor publishes a
// story - SugarCube's own look, the Wudlands defaults, the story's stylesheet,
// the Wudlands platform rules (frameCss.generated.ts) - so a scene on the
// server looks as it does in the editor's Play.
//
// The editor's frame (twinejs-integrated src/util/replace-dom.ts) runs the
// story's code, so it gets an empty origin of its own. This one runs no script
// at all: sandboxed without allow-scripts, but with allow-same-origin, so the
// page itself reads the clicks and what is picked in the scene's inputs. The
// HTML was cleaned twice on the way (the engine, then backend/scene_html.py),
// and the frame's content rules let it load nothing but the story's own
// pictures: no script, form, font or style from anywhere else.

import { SUGARCUBE_CSS, WUDLANDS_DEFAULT_CSS, WUDLANDS_PLATFORM_CSS } from "./frameCss.generated";

/** Scripts, forms, popups, modals and navigating the page all stay off. */
export const FRAME_SANDBOX = "allow-same-origin";

export interface TaleChoice {
  label?: string;
  handle?: string;
}

export type TaleInput =
  | { kind: "radio"; labels: string[]; picked: string | null }
  | { kind: "checkbox"; label: string; checked: boolean }
  | { kind: "listbox" | "cycle"; options: string[]; picked: string | null };

// The page's own rules, after the platform's: room under the scene so the
// menu's handle never covers its last choice, the choices greyed out while a
// click is on its way, and a check's mark and name hidden for a hero alone (.wud-... is the platform's: no story may style it).
const FRAME_CSS = `
.wud-room { display: block !important; height: 76px !important; }
html.wud-waiting [data-choice],
html.wud-waiting [data-input],
html.wud-waiting [data-check],
html.wud-waiting [data-check-who] { opacity: 0.45 !important; pointer-events: none !important; }
[data-check-who] { cursor: pointer !important; }
html.wud-solo .wud-check-mark,
html.wud-solo [data-check-who] { display: none !important; }
`;

// A skill check's mark (wudlands-runtime.ts draws the same placeholders in the
// editor): the engine's cleaning drops every <svg>, so the page draws it into
// the empty span the check keeps. Made here, never taken from the scene.
const SVG = "http://www.w3.org/2000/svg";
const CHECK_MARKS: Record<string, [string, Record<string, string>][]> = {
  lead: [["path", { d: "M6 3v18M6 4h11l-3 4 3 4H6", fill: "none", stroke: "currentColor", "stroke-width": "2" }]],
  party: [
    ["circle", { cx: "12", cy: "8", r: "3.2", fill: "currentColor" }],
    ["circle", { cx: "5", cy: "11", r: "2.6", fill: "currentColor" }],
    ["circle", { cx: "19", cy: "11", r: "2.6", fill: "currentColor" }],
    ["path", { d: "M6 21c0-4 3-7 6-7s6 3 6 7M0 21c0-3 2-5 5-5M24 21c0-3-2-5-5-5", fill: "none", stroke: "currentColor", "stroke-width": "1.8" }],
  ],
};

function drawCheckMarks(passages: Element): void {
  const doc = passages.ownerDocument;
  for (const [kind, shapes] of Object.entries(CHECK_MARKS)) {
    passages.querySelectorAll(`.wud-check-mark-${kind}`).forEach((mark) => {
      const svg = doc.createElementNS(SVG, "svg");
      svg.setAttribute("viewBox", "0 0 24 24");
      for (const [tag, attributes] of shapes) {
        const el = doc.createElementNS(SVG, tag);
        for (const [name, value] of Object.entries(attributes)) el.setAttribute(name, value);
        svg.appendChild(el);
      }
      mark.replaceChildren(svg);
      mark.setAttribute("aria-hidden", "true");
    });
  }
}

// A plain https folder address: nothing that could end the rule or the attribute.
const IMAGE_BASE = /^https:\/\/[A-Za-z0-9.-]+\/[A-Za-z0-9._~%/-]*\/$/;

/** The frame's content rules: pictures only from the story's own folder. */
export function frameContentRules(imageBase: string): string {
  return [
    "default-src 'none'",
    "style-src 'unsafe-inline'",
    `img-src ${IMAGE_BASE.test(imageBase) ? imageBase : "'none'"}`,
    "form-action 'none'",
    "base-uri 'none'",
  ].join("; ");
}

/** The frame's page, still empty: its content rules first, then the layers of
 * styles, the story's own left empty (filled as text by showStylesheet). */
export function frameDocument(imageBase: string): string {
  return (
    '<!doctype html><html><head><meta charset="utf-8">' +
    `<meta http-equiv="Content-Security-Policy" content="${frameContentRules(imageBase)}">` +
    `<style>${SUGARCUBE_CSS}</style>` +
    `<style>${WUDLANDS_DEFAULT_CSS}</style>` +
    "<style data-story></style>" +
    `<style>${WUDLANDS_PLATFORM_CSS}</style>` +
    `<style>${FRAME_CSS}</style>` +
    '</head><body><div id="story" role="main"><div id="passages"></div></div>' +
    '<div class="wud-room" aria-hidden="true"></div></body></html>'
  );
}

/** The story's stylesheet, between the defaults and the platform rules. */
export function showStylesheet(doc: Document, css: string): void {
  const style = doc.querySelector("style[data-story]");
  if (style) style.textContent = css;
}

/** Puts a scene into the frame: radio buttons grouped by their input (the
 * cleaning takes their names), choices reachable by keyboard, and the scene
 * fading in as SugarCube shows it (it arrives with SugarCube's passage-in). */
export function showScene(doc: Document, html: string): void {
  const passages = doc.getElementById("passages");
  if (!passages) return;
  passages.innerHTML = html;
  passages.querySelectorAll<HTMLInputElement>('input[type="radio"][data-input]').forEach((radio) => {
    radio.name = `wud-input-${radio.getAttribute("data-input")}`;
  });
  passages.querySelectorAll<HTMLElement>("[data-choice], a.macro-cycle[data-input], [data-check-who]").forEach((el) => {
    if (el.tagName !== "BUTTON") {
      el.setAttribute("tabindex", "0");
      el.setAttribute("role", "button");
    }
  });
  drawCheckMarks(passages);
  const passage = passages.querySelector<HTMLElement>(".passage-in");
  if (passage) {
    // Styles first, so taking the class away runs SugarCube's fade.
    void passage.offsetWidth;
    passage.classList.remove("passage-in");
  }
  doc.defaultView?.scrollTo(0, 0);
}

export function setWaiting(doc: Document, waiting: boolean): void {
  doc.documentElement.classList.toggle("wud-waiting", waiting);
}

/** Only one hero can act: lead, pick and party are the same there, so a
 *  check shows no mark and no name, just its button and level. */
export function setSolo(doc: Document, solo: boolean): void {
  doc.documentElement.classList.toggle("wud-solo", solo);
}

function normalize(text: string | null | undefined): string {
  return String(text ?? "").replace(/\s+/g, " ").trim();
}

function labelText(input: Element): string {
  const label = input.closest("label");
  return label ? normalize(label.textContent) : "";
}

/** The text as the server sent it: the scene's texts are unique without
 * regard to case (the story check), so a case slip still names one. */
export function knownText(text: string, known: string[]): string {
  if (known.includes(text)) return text;
  const lower = text.toLowerCase();
  return known.find((k) => k.toLowerCase() === lower) ?? text;
}

/** What is picked in the scene's inputs, as the texts they show (the step's
 * `picks`): the checked radio button's label, each checked checkbox's label,
 * the drop-down's option and the cycle's current option. */
export function readPicks(doc: Document, inputs: TaleInput[]): string[] {
  const picks: string[] = [];
  inputs.forEach((input, i) => {
    const own = `[data-input="${i}"]`;
    if (input.kind === "radio") {
      const radios = Array.from(doc.querySelectorAll<HTMLInputElement>(`input[type="radio"]${own}`));
      const checked = radios.find((radio) => radio.checked);
      if (checked) picks.push(knownText(labelText(checked), input.labels));
    } else if (input.kind === "checkbox") {
      const box = doc.querySelector<HTMLInputElement>(`input[type="checkbox"]${own}`);
      if (box?.checked) picks.push(knownText(labelText(box), [input.label]));
    } else if (input.kind === "listbox") {
      const select = doc.querySelector<HTMLSelectElement>(`select${own}`);
      const option = select && select.selectedIndex >= 0 ? select.options[select.selectedIndex] : null;
      if (option) picks.push(knownText(normalize(option.textContent), input.options));
    } else {
      const cycle = doc.querySelector(`a.macro-cycle${own}`);
      if (cycle) picks.push(knownText(normalize(cycle.textContent), input.options));
    }
  });
  return picks;
}

/** A cycle shows its next option when clicked, as SugarCube's does. */
export function turnCycle(cycle: Element, input: TaleInput | undefined): void {
  if (!input || input.kind !== "cycle" || input.options.length === 0) return;
  const at = input.options.indexOf(knownText(normalize(cycle.textContent), input.options));
  cycle.textContent = input.options[(at + 1) % input.options.length];
}

/** The name of who tries each `pick` check, as text (never from the scene's HTML):
 *  the lead's at first, then whom the player picked. */
export function showCheckNames(doc: Document, names: Record<number, string>): void {
  for (const [place, name] of Object.entries(names)) {
    const who = doc.querySelector(`[data-check-who="${place}"]`);
    if (who) {
      who.textContent = `${name} \u21c4`;
      who.setAttribute("aria-label", `${name} tries: change who`);
    }
  }
}

export type FrameHit =
  | { choice: number }
  | { cycle: Element; input: number }
  | { check: number }
  | { checkWho: number };

/** What a click in the frame landed on: a choice (its place in `choices`) or
 * a cycle (its place in `inputs`). The frame's nodes come from another window,
 * so they are recognised by what they can do, not by instanceof. */
export function frameHit(target: EventTarget | null): FrameHit | null {
  let node = target as (Node & Partial<Element>) | null;
  if (node && node.nodeType === 3) node = node.parentElement as (Node & Partial<Element>) | null;
  if (!node || typeof node.closest !== "function") return null;
  const el = node.closest("[data-choice], a.macro-cycle[data-input], [data-check], [data-check-who]");
  if (!el) return null;
  const check = el.getAttribute("data-check");
  if (check !== null) return /^\d{1,4}$/.test(check) ? { check: Number(check) } : null;
  const who = el.getAttribute("data-check-who");
  if (who !== null) return /^\d{1,4}$/.test(who) ? { checkWho: Number(who) } : null;
  const choice = el.getAttribute("data-choice");
  if (choice !== null) return /^\d{1,4}$/.test(choice) ? { choice: Number(choice) } : null;
  const input = el.getAttribute("data-input") ?? "";
  return /^\d{1,4}$/.test(input) ? { cycle: el, input: Number(input) } : null;
}
