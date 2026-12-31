// A test run as the tale page gets it (backend/test_runs.py `_view`, the
// routes in backend/routes/test_runs.py), and the page's words for it.

import type { StoryMetadata } from "@/app/library/StoryCover";
import type { TaleChoice, TaleInput } from "./sceneFrame";

export interface TaleHero {
  id: string;
  name: string;
  /** Item ids with their tier, as the TestCharacters list has them (rope_2). */
  equipment: string[];
  /** The runes bound to the hero's soul, item ids with their tier (rune_mind_3): only checks read them. */
  runes: string[];
  /** No Body left: can't lead or take checks (a failed check took it). */
  fallen: boolean;
}

/** A skill check the scene shows (ARCHITECTURE.md "Skill checks"): its text, and
 *  who takes it - the lead, one the player picks, or the whole party. */
export interface TaleCheck {
  label: string;
  who: "lead" | "pick" | "party";
}

/** What came of the last skill check, for each hero who tried. */
export interface TaleCheckHero {
  id: string;
  name: string;
  /** Points lost, by attribute (might, agility...). */
  lost: Record<string, number>;
  /** The deed's own Legend (comfort: mercy 1), counted once per hero and skill. */
  legend: Record<string, number>;
  died: boolean;
  lostSoul: boolean;
}

export interface TaleCheckResult {
  label: string;
  level: string;
  who: TaleCheck["who"];
  passed: boolean;
  /** The chance in percent and the roll, 1 to 100 (at or under the chance passes):
   *  shown only with Show odds on, and only after the check. */
  odds: number;
  roll: number;
  heroes: TaleCheckHero[];
}

/** One thing found, a stack or a single piece with its condition. */
export interface TaleThing {
  id: string;
  name: string;
  icon: string;
  tier: number;
  amount: number;
  condition: "new" | "used" | "damaged" | "broken" | null;
}

/** What one <<loot>> of the scene gave (ARCHITECTURE.md "Loot"). */
export interface TaleFind {
  place: string;
  level: string;
  things: TaleThing[];
  /** The run's loot points were used up before: a few coins at most were left. */
  spent: boolean;
}

/** The run's loot points: how many finds used up so far, and how many there are. */
export interface TaleLootPoints {
  used: number;
  of: number;
}

export interface TaleSummary {
  ending: { kind: string; value: string | null } | null;
  ranAway: boolean;
  /** Each hero's Legend changes, summed as the story wrote them. */
  legend: { heroId: string; name: string; changes: Record<string, number> }[];
  scenesSeen: number;
  scenesInStory: number | null;
  /** What the engine said when the run went to LastResort. */
  problem: { status: string; message: string | null } | null;
  /** The tester jumped between scenes: no path a player can take. */
  jumped: boolean;
  /** How many story variables the tester set in the menu. */
  variablesSet: number;
  /** Everything found in the run, the same things together. */
  loot: TaleThing[];
  lootPoints: TaleLootPoints;
}

/** The story's public details, as the Library's card shows them (the menu, under its title). */
export interface TaleStory {
  metadata: StoryMetadata;
  /** Its genres ($meta_genres). */
  tags: string[];
  sceneCount: number | null;
}

/** A story variable as the menu lists it (test runs). */
export interface TaleVariable {
  /** With its $: "$door". */
  name: string;
  /** Its value as text, like the field takes it: "open" in quotes, 50, true. */
  value: string;
  /** The last click, jump or Set changed it. */
  changed: boolean;
  /** The tester set it, and the story hasn't changed it since: bold. */
  mine: boolean;
  /** A number, true or false, or text: the field can set it again as it is. */
  plain: boolean;
}

export interface TestRunView {
  owner: string;
  storyId: string;
  /** The step counter: a click names it, so a stale click changes nothing. */
  seq: number;
  status: "active" | "ended";
  sceneName: string;
  html: string;
  choices: TaleChoice[];
  inputs: TaleInput[];
  allowRunAway: boolean;
  leadId: string;
  /** The lead the scene was shown with (a new lead counts from the next scene). */
  shownLeadId: string;
  party: TaleHero[];
  /** The skill checks the scene shows, in the order of their data-check places. */
  checks: TaleCheck[];
  /** The last check's result, shown with the scene it led to. */
  checkResult: TaleCheckResult | null;
  /** The lead fell in a check: the run waits for a new lead. */
  needLead: boolean;
  /** What the scene gave the first time the run got to it. */
  found: TaleFind[];
  lootPoints: TaleLootPoints;
  summary: TaleSummary | null;
  /** The story variables the tester set in this run, as written ($door, "open"). */
  variablesSet: { name: string; value: string }[];
  /** The story's variables, the latest changed first (not the platform's). */
  variables?: TaleVariable[];
  /** The story was submitted again after this run began. */
  resubmitted: boolean;
  /** Only when the run is opened or started: the same for the whole run. */
  title?: string;
  stylesheet?: string;
  imageBase?: string;
  story?: TaleStory;
  /** The scenes the menu may jump to (test runs). */
  scenes?: string[];
}

export const STALE = "The tale had moved on: this is where it stands now.";
export const NO_ANSWER = "No answer from the server: your choice may not have been woven. Try again.";
export const LONG_WAIT = "This one takes longer. Still waiting for the story's answer: up to half a minute.";
export const RESUBMITTED =
  "The tale was rewoven since you began: its author or a reviewer changed it. Start again to play the new version.";
/** The same on the end's summary, where End and Play on server start the new version. */
export const RESUBMITTED_AT_END =
  "The tale was rewoven since you began: its author or a reviewer changed it. End, and Play on server plays the new version.";

/** Break the thread's question (ARCHITECTURE.md, the answers of the live stories' log). */
export const BREAK_ANSWERS: { id: string; title: string; plain: string }[] = [
  { id: "walls", title: "Walls on every side", plain: "no way on, or a path that circles forever" },
  { id: "dead_word", title: "A dead word", plain: "a choice did nothing, or led somewhere it shouldn't" },
  { id: "torn_pages", title: "Torn pages", plain: "text or pictures were broken or missing" },
  { id: "false_promise", title: "A false promise", plain: "the story wasn't what it claimed to be" },
  { id: "other", title: "Something else", plain: "" },
];
export const BREAK_NOTE_MAX = 300;

export function endingHeadline(summary: TaleSummary): string {
  if (summary.ranAway) return "You turned back: a failure, ran away";
  switch (summary.ending?.kind) {
    case "success":
      return "The thread holds: a success";
    case "failure":
      return "The thread frays: a failure";
    case "lastresort":
      return "The story broke: the run went to LastResort";
    case "broke":
      return "You broke the thread";
    case "abandoned":
      return "Left alone for 7 days: the run ended";
    case "fallen":
      return "The whole party has fallen: the thread is cut";
    default:
      return "The tale has ended";
  }
}

// The engine's statuses (APP_INTEGRATION_HEADLESS.md "The engine's API") and
// the backend's own, in plain words for the storyteller.
const PROBLEMS: Record<string, string> = {
  story_error: "the story's code failed",
  time_limit: "a scene took longer than the engine allows",
  too_large: "a scene or the story's saved state grew too large",
  version_mismatch: "the engine was updated while the run waited",
  unknown_snapshot: "the engine couldn't find the story",
  bad_answer: "the engine's answer couldn't be read",
  step_refused: "the engine went where the story's links don't lead",
};

export function problemText(status: string): string {
  return PROBLEMS[status] ?? `the engine answered "${status}"`;
}

export function legendChanges(changes: Record<string, number>): string {
  return Object.entries(changes)
    .map(([field, delta]) => `${field} ${delta > 0 ? "+" : ""}${delta}`)
    .join(", ");
}

/** The server's reason, from FastAPI's `detail` (a text, or {message, view} for a conflict). */
export function detailOf(data: unknown): string | null {
  const detail = (data as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  const message = (detail as { message?: unknown } | null)?.message;
  return typeof message === "string" ? message : null;
}

/** "crypt, medium": where a find lay, as the writer named it. */
export function findPlace(find: TaleFind): string {
  return `${find.place.replaceAll("_", " ")}, ${find.level}`;
}

/** Show odds (2026-12-29): off unless the player turns it on; kept in this browser. */
export const SHOW_ODDS_KEY = "wud-show-odds";

const ATTRIBUTE_NAMES: Record<string, string> = {
  might: "Might", agility: "Agility", endurance: "Endurance", precision: "Precision",
  will: "Will", insight: "Insight", lore: "Lore", presence: "Presence",
};

function legendName(name: string): string {
  return name.charAt(0).toUpperCase() + name.slice(1);
}

/** A check cost or gave something: the line under the scene shows it. */
export function checkHasImpact(result: TaleCheckResult): boolean {
  return result.heroes.some(
    (hero) => hero.died || hero.lostSoul || Object.keys(hero.lost).length > 0 || Object.keys(hero.legend).length > 0
  );
}

/** What one hero got from a check, in a few words: "Grimjaw Ironfoot: Agility -3,
 *  Endurance -2, died". Null when nothing happened to them. */
export function heroImpact(hero: TaleCheckHero): string | null {
  const parts = [
    ...Object.entries(hero.lost).map(([name, points]) => `${ATTRIBUTE_NAMES[name] ?? name} -${points}`),
    ...Object.entries(hero.legend).map(([name, points]) => `${legendName(name)} ${points > 0 ? "+" : ""}${points}`),
  ];
  if (hero.died) parts.push("died");
  if (hero.lostSoul) parts.push("lost the soul");
  return parts.length ? `${hero.name}: ${parts.join(", ")}` : null;
}

/** "Passed: rolled 75 of 85% chance" (Show odds). */
export function oddsLine(result: TaleCheckResult): string {
  return `${result.passed ? "Passed" : "Failed"}: rolled ${result.roll} of ${result.odds}% chance`;
}
