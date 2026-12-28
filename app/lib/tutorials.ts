// The tutorials (backend/data/tutorials.json, checked by backend/tutorials/):
// sets by difficulty hold tutorials done in order, each made of steps done in
// order. Only a whole tutorial earns something: a star in the player's sky,
// recorded like a story run under the id "tutorial-<id>".
import data from "../../backend/data/tutorials.json";

export type CheckKind =
  | "told" | "login" | "newStory" | "openStory" | "sceneNamed" | "linksFrom" | "sceneAccepted" | "importedScenes" | "sceneApart" | "linkedTo" | "linkedInto" | "linkForms" | "sceneTagged" | "sceneSize" | "allSmall" | "renamed" | "fanOut" | "sceneClean" | "clickSets" | "blankTop" | "sceneCommands" | "inRow" | "startAt" | "deleted" | "mergeFrom" | "mergeWithMemory" | "rememberStory" | "sameStory" | "reimported" | "imageUploaded" | "pictureShown" | "cardShows" | "pictureLink" | "coverSet" | "hotspots" | "ownLook" | "sideBySide" | "styledArea" | "noBrokenLinks" | "noScript" | "fontSize" | "gutterZero" | "ownInset" | "revealText" | "fancyCss" | "latticeFrom" | "latticeMemory" | "loopFrom" | "loopCounter" | "diceRoll" | "clickRoll" | "randomJump" | "dangerGrows" | "choiceInputs" | "pickRead" | "duplicated" | "versionChanged" | "storyTagged" | "templateImported" | "metaText" | "metaGenres" | "questMarked" | "initValid" | "endingNamed" | "endingsListed" | "retreatStory" | "endingsValid" | "testParty" | "includeUsed" | "frameUsed" | "widgetCall" | "nothingRefused" | "nothingWaits" | "walletLinked";

export interface TutorialStep {
  id: string;
  title: string;
  check: {
    kind: CheckKind;
    name?: string;
    scene?: string;
    after?: string;
    count?: number;
    from?: string;
    to?: string;
    linkedFrom?: string;
    width?: number;
    height?: number;
    ways?: number;
    scenes?: string[];
    linked?: string;
    start?: string;
    apart?: boolean;
    inputs?: string[];
    ending?: string;
    min?: number;
    max?: number;
    reads?: string;
    legend?: boolean;
  };
}

export interface Tutorial {
  id: string;
  title: string;
  starTitle: string;
  steps: TutorialStep[];
}

export interface TutorialSet {
  id: string;
  title: string;
  tutorials: Tutorial[];
}

export const TUTORIAL_SETS = data.sets as unknown as TutorialSet[];

/** Every tutorial in the order they are done, across the sets; `index` + 1 is its quest number (Quest 9 opens Storyteller). */
export const ALL_TUTORIALS = TUTORIAL_SETS.flatMap((set) => set.tutorials.map((tutorial) => ({ set, tutorial }))).map(
  (entry, index) => ({ ...entry, index }),
);

export const STAR_PREFIX = "tutorial-";

/** Steps the browser reports and the page's Finish button sends; the others are the editor's Tutorial check. */
export const FINISH_KINDS: ReadonlySet<CheckKind> = new Set(["told", "login", "newStory", "walletLinked"]);

/** A story the editor shows: its name and both of its ids. */
export interface SeenStory {
  storyId: string;
  name: string;
  ifid: string;
}

/** GET /api/auth/me/tutorials */
export interface TutorialProgress {
  tutorials: Record<string, {
    steps: Record<string, string>;
    seen: Record<string, SeenStory>;
    finishedAt: string | null;
    star: boolean;
    /** The hero the quest's star went to, once claimed on a hero's star map. */
    claimedBy: string | null;
  }>;
}

/** Quest stars waiting for a hero: finished, in the sky, not yet claimed. */
export function waitingStars(progress: TutorialProgress | null): number {
  return Object.values(progress?.tutorials ?? {}).filter((t) => t.star && !t.claimedBy).length;
}

/** Quest stars a hero has claimed (a key account gives at most 16, `Gifts.keyQuestStars`). */
export function claimedStars(progress: TutorialProgress | null): number {
  return Object.values(progress?.tutorials ?? {}).filter((t) => t.star && t.claimedBy).length;
}

/** Gives every waiting quest star to this hero at once (backend tutorials.claim_open_stars);
 *  a key account only up to its limit - `left` stay waiting for a wallet. */
export async function claimStars(characterId: string): Promise<{ claimed: string[]; left: number; progress: TutorialProgress }> {
  const res = await fetch("/api/auth/me/tutorials/claim", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ characterId }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The stars couldn't be added. Please try again.");
  return data;
}

/** The answer to a step attempt (tutorials.attempt). */
export interface StepAttempt {
  tutorial: string;
  step: string;
  passed: boolean;
  credited: boolean;
  done: boolean;
  problems: string[];
  story: SeenStory | null;
  finished: boolean;
  star: boolean;
  progress?: TutorialProgress;
}

/** "Quest 2" for a tutorial's star (its quest number; players see tutorials as quests), or null for any other story. */
export function tutorialStarLabel(storyId: string): string | null {
  if (!storyId.startsWith(STAR_PREFIX)) return null;
  const id = storyId.slice(STAR_PREFIX.length);
  const quest = ALL_TUTORIALS.find(({ tutorial }) => tutorial.id === id);
  return quest ? `Quest ${quest.index + 1}` : "Quest";
}

/** Asks the server to check a step (and earn it if it is the player's next). */
export async function attemptStep(tutorialId: string, stepId: string, storyId?: string): Promise<StepAttempt> {
  const res = await fetch(
    `/api/auth/me/tutorials/${encodeURIComponent(tutorialId)}/steps/${encodeURIComponent(stepId)}`,
    {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(storyId ? { storyId } : {}),
    },
  );
  if (!res.ok) {
    throw new Error(
      res.status === 401
        ? "Log in first."
        : res.status === 404
          ? // The page knows a quest the server doesn't: the server runs an older version.
            "The server doesn't know this quest step yet - it's running an older version. Please try again later."
          : "The check didn't answer. Please try again.",
    );
  }
  return res.json();
}

/** Starts an unfinished tutorial over: its steps, remembered story and ids are forgotten (backend tutorials.reset). */
export async function resetTutorial(tutorialId: string): Promise<TutorialProgress> {
  const res = await fetch(`/api/auth/me/tutorials/${encodeURIComponent(tutorialId)}/reset`, {
    method: "POST",
    credentials: "include",
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(
      res.status === 401 ? "Log in first." : typeof data.detail === "string" ? data.detail : "The reset didn't go through. Please try again.",
    );
  }
  return data;
}

export async function loadProgress(): Promise<TutorialProgress | null> {
  const res = await fetch("/api/auth/me/tutorials", { credentials: "include" });
  return res.ok ? res.json() : null;
}

// The tutorial page and the editor in its frame talk by postMessage (same origin only):
/** page -> editor: the step the page shows, sent with the editor's Tutorial check. */
export const STEP_MESSAGE = "wudlands-tutorial-step";
/** editor -> page: the answer of a Tutorial check made with a step. */
export const RESULT_MESSAGE = "wudlands-tutorial-result";
