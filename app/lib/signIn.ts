/**
 * The login, for a wallet and for a login key alike: ask the backend for a
 * challenge, have it signed, send it back. Only the signing differs - a
 * wallet's signRaw, or the key's account in this browser (keyAccount.mjs).
 * The session comes back as an HttpOnly cookie.
 */

export type SignMessage = (message: string) => Promise<string>;

export class SignInError extends Error {
  /** HTTP status of the refusal; 429 = no new keys from this network today. */
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "SignInError";
    this.status = status;
  }
}

async function requestChallenge(address: string): Promise<{ message: string; nonce: string }> {
  const ask = () =>
    fetch("/api/auth/challenge", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ address }),
    });
  // Retry once: Nova Wallet's in-app browser can drop the very first fetch
  // after launch (WebView network warm-up).
  let res = await ask();
  if (!res.ok) {
    await new Promise((r) => setTimeout(r, 800));
    res = await ask();
  }
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new SignInError(detail || `Challenge failed (${res.status})`, res.status);
  }
  return res.json();
}

export async function signIn(
  address: string,
  sign: SignMessage,
  { keyAccount }: { keyAccount: boolean },
): Promise<void> {
  const { message, nonce } = await requestChallenge(address);
  const signature = await sign(message);
  const res = await fetch("/api/auth/verify", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify({ address, message, signature, nonce, keyAccount }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new SignInError(err.detail || "Signature verification failed", res.status);
  }
  try {
    localStorage.setItem("player_address", address);
  } catch {
    // Storage unreachable: the cookie session still works for this visit.
  }
}
