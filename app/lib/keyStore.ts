/**
 * The login key this browser keeps, so a returning player gets in with one tap.
 * Browser storage, never a cookie: it is never sent to the server. Safari may
 * clear it after 7 days away, which is why the key on paper matters.
 */

const STORAGE_KEY = "wudlands_login_key";

export interface SavedKey {
  /** WUDLANDS-XXXX-... */
  key: string;
  /** The account the key opens, to tell whether it belongs to the logged-in player. */
  address: string;
}

export function readSavedKey(): SavedKey | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const saved = JSON.parse(raw) as Partial<SavedKey>;
    return typeof saved.key === "string" && typeof saved.address === "string"
      ? { key: saved.key, address: saved.address }
      : null;
  } catch {
    return null;
  }
}

export function saveKey(saved: SavedKey): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(saved));
  } catch {
    // Storage unreachable (private window): the player relies on the written key.
  }
}

export function forgetSavedKey(): void {
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch {
    // Nothing to remove.
  }
}
