import type { RecentRun } from "../types";

// Only for trying the stats page: the Stories tab's Start Adventure, Stop Adventure and Run
// Away buttons add a week, and Stop and Run Away a run dot too, here in this browser tab
// (sessionStorage) - never on the server. The stats page adds them to what the server sends.

const weeksKey = (characterId: string) => `wudlands-try-weeks-${characterId}`;
const runsKey = (characterId: string) => `wudlands-try-runs-${characterId}`;

export function tryWeeks(characterId: string): number {
  try {
    return Number(sessionStorage.getItem(weeksKey(characterId))) || 0;
  } catch {
    return 0;
  }
}

export function addTryWeek(characterId: string) {
  try {
    sessionStorage.setItem(weeksKey(characterId), String(tryWeeks(characterId) + 1));
  } catch {
    // Storage off: the bar just doesn't move.
  }
}

export function tryRuns(characterId: string): RecentRun[] {
  try {
    const runs = JSON.parse(sessionStorage.getItem(runsKey(characterId)) ?? "[]");
    return Array.isArray(runs) ? runs : [];
  } catch {
    return [];
  }
}

/** Stop: the hero stood to the end (back without success); Run Away: ran. */
export function addTryRun(characterId: string, result: RecentRun["result"]) {
  try {
    const runs = [...tryRuns(characterId), { result, at: new Date().toISOString(), test: true }].slice(-10);
    sessionStorage.setItem(runsKey(characterId), JSON.stringify(runs));
  } catch {
    // Storage off: the dots just don't move.
  }
}
