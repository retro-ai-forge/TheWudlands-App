// Gifts of the sky (backend/gifts.py, ARCHITECTURE.md "Gifts of the sky"): a figure all
// gold on the player's sky earns one gift, which any living hero may claim. A key account
// can't claim and keeps a gift `keepDays` days (`expiresAt`), unless a wallet signs in first.

import { BIRTHSIGNS } from "@/app/lib/characterOptions";
import { figuresAt, regionIndex } from "@/app/lib/sky";

export interface Gift {
  /** Its constellation, "region:opening:figure": what a claim names. */
  id: string;
  region: string;
  opening: number;
  figure: number;
  earnedAt: string;
  /** Only a key account's: when it is lost. */
  expiresAt: string | null;
  /** Earned with the admins' test stories (Clear tests takes it back). */
  test: boolean;
}

export interface Gifts {
  /** Unclaimed, the one running out first first. */
  gifts: Gift[];
  /** False for a key account no wallet has signed in for. */
  canClaim: boolean;
  keepDays: number;
  /** How many gifts a key account holds at once; a figure filled beyond them earns none. */
  keyLimit: number;
  /** How many quest stars a key account may give its heroes; the rest wait for a wallet. */
  keyQuestStars: number;
}

export async function loadGifts(): Promise<Gifts | null> {
  const res = await fetch("/api/auth/me/gifts", { credentials: "include" });
  return res.ok ? res.json() : null;
}

export async function claimGift(giftId: string, characterId: string): Promise<Gifts> {
  const res = await fetch("/api/auth/me/gifts/claim", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ giftId, characterId }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The gift couldn't be given. Please try again.");
  return data;
}

/** A constellation as words: its name (a birth sign, a legend's figure), else "a figure in <region>". */
export function constellationName(region: string, opening: number, figure: number): { named: boolean; text: string } {
  const index = regionIndex(region);
  const f = index >= 0 ? figuresAt(index, opening, 0)[figure] : undefined;
  const name = f?.name ?? BIRTHSIGNS.find((b) => b.id === f?.birthsign)?.name;
  return name ? { named: true, text: `the ${name}` } : { named: false, text: `a figure in ${region}` };
}

/** Whole days left, at least 1 while it lasts. */
export const daysLeft = (expiresAt: string, now: number) => Math.max(1, Math.ceil((Date.parse(expiresAt) - now) / 86_400_000));
