// Calling the item endpoints and wording a refused move.
import type { RawPlayerData } from "./types";

/** Exported so HomeView.tsx's own bulk home actions (HoldActionPopup's
 * onConfirm) can share the exact same fetch/error-shape handling. */
export type PostJsonResult =
  | { ok: true; data: RawPlayerData }
  | { ok: false; detail: string | null };

export async function postJson(url: string, body?: object): Promise<PostJsonResult> {
  const res = await fetch(url, {
    method: "POST",
    credentials: "include",
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const detail = await res.json().then((b) => b?.detail ?? null).catch(() => null);
    return { ok: false, detail };
  }
  return { ok: true, data: await res.json() };
}

// How long a failed move/equip's message replaces the description text
// before reverting - long enough to read, short enough not to feel stuck.
export const ITEM_POPUP_FLASH_MS = 3000;

// "No backpack equipped" / "Backpack is full" / "No saddlepack equipped"
// (raised by backend/storage.py's moves and backend/equipment.py's
// unequip_item) get their own specific wording; anything
// else falls back to a generic message. Shared between ItemDetailPopup and
// ResourcePopup so a failed move reads the same regardless of which one it
// happened in.
export function transferFailureMessage(detail: string | null): string {
  if (!detail || typeof detail !== "string") return "Couldn't move that.";
  if (detail === "No backpack equipped") return "No backpack found, equip one.";
  if (detail === "Backpack is full") return "Backpack full - remove items first.";
  if (detail === "No saddlepack equipped") return "No saddlepack found, equip one.";
  if (detail === "Saddlepack is full") return "Saddlepack full - remove items first.";
  if (detail.startsWith("You already have a ")) return detail;
  if (detail === "Equip a mount first") return detail;
  if (detail.startsWith("Broken: ")) return `${detail}.`;
  if (detail === "Equip a companion first") return detail;
  if (detail === "Stackable items cannot be equipped") return detail;
  if (detail === "No matching instance on that character, or slot(s) occupied") return "Slot already occupied.";
  if (detail === "Character is out on an adventure - no reaching the shared vault") {
    return "Out on an adventure - the shared vault isn't reachable.";
  }
  // Another request kept changing the same things (backend.db.TransactionConflict).
  if (detail.endsWith("please try again.")) return detail;
  return "Couldn't move that.";
}
