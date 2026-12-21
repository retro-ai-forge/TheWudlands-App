"use client";

/**
 * App-wide login state, for wallets and login keys.
 * The header's Log in / Log out button and the front page's plaque both log in
 * through `logIn` here, so they always do the same thing.
 *
 * No wallet? The wallet picker hands over to the login key popup (KeyPopup):
 * a newcomer gets a key and is in one tap later; a returning player is let in
 * with the key this browser kept (keyStore). The key's account signs the same
 * login challenge a wallet signs (app/lib/signIn.ts, backend.key_accounts).
 */

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import dynamic from "next/dynamic";
import { usePathname, useRouter } from "next/navigation";
import {
  enableSpecificWallet,
  getAccounts,
  getSignerForAddress,
  resetWalletState,
  type WalletAccount,
} from "@/app/lib/wallet";
import { forgetEditorAccount } from "@/app/lib/editorAccount";
import { signIn, SignInError } from "@/app/lib/signIn";
import { forgetSavedKey, readSavedKey, saveKey } from "@/app/lib/keyStore";
import { WalletSelectModal } from "./WalletSelectModal";
import type { KeyPopupView } from "./KeyPopup";

// Loaded only when a key is actually shown: it brings the key format with it.
const KeyPopup = dynamic(() => import("./KeyPopup"), { ssr: false });

/** What /api/auth/me says about an account started with a login key. */
export interface KeyAccountInfo {
  since: string;
  hasWallet: boolean;
  deleteAfterDaysAway: number;
}

/** Hooks into a login for the front page, which shows a full-screen wait
 *  while the backend answers (not while a wallet's own popup is open). */
export interface LogInSteps {
  /** A backend round-trip starts. */
  onPending?: () => void;
  /** That round-trip didn't log in; the login goes on (or stops) without it. */
  onPendingCancel?: () => void;
  /** No session and no saved key: the wallet picker opens next. */
  onNoWallet?: () => void;
}

interface WalletContextValue {
  account: WalletAccount | null;
  isConnecting: boolean;
  /** A wallet is signing the login challenge. */
  isSigning: boolean;
  connectError: string | null;
  /** True once the user has signed the challenge and the backend verified it. */
  verified: boolean;
  setVerified: (value: boolean) => void;
  /** Opens the wallet selection modal; resolves with the account on success, or null on failure/cancel. */
  connect: () => Promise<WalletAccount | null>;
  disconnect: () => void;
  /** Full sign-out: disconnects the wallet and clears the verified session. */
  logout: () => void;
  /** Logs in by whatever this browser has: a connected wallet signs; a
   *  session from another tab is taken over; a saved key logs in; otherwise
   *  the wallet picker opens (no wallet: the key popup). Resolves with the
   *  address, or null when the player stopped or the key popup took over;
   *  throws when the wallet's signature was not accepted. */
  logIn: (steps?: LogInSteps) => Promise<string | null>;
  /** The logged-in account started with a login key and has no wallet yet. */
  isKeyAccount: boolean;
  /** Opens the login key popup in the given view (the account menu uses "show"). */
  openKeyPopup: (view: KeyPopupView) => void;
  /** Logs in with the key this browser kept; false when there is none or it failed. */
  loginWithSavedKey: () => Promise<boolean>;
  /** After a wallet login: re-read the account, and offer to forget a key a wallet now holds. */
  afterLogin: (address: string) => Promise<void>;
  /** After a hero is made: once per account and device, "Did you write down your key?" */
  remindKeyAfterHero: () => void;
}

const WalletContext = createContext<WalletContextValue | null>(null);

/** The quest page: logging in is a step of Quest 1, so a login there doesn't lead away. */
const QUEST_PAGE = "/create/tutorial";
/** The tale pages: a tester whose session ran out logs in there and plays on. */
const TALE_PAGES = "/tale/";
const SIGN_IN_FAILED = "Could not sign in. Please try again.";

export function WalletProvider({ children }: { children: ReactNode }) {
  const [account, setAccount] = useState<WalletAccount | null>(null);
  const [isConnecting, setIsConnecting] = useState(false);
  const [isSigning, setIsSigning] = useState(false);
  const [connectError, setConnectError] = useState<string | null>(null);
  const [verified, setVerified] = useState(false);
  const [showModal, setShowModal] = useState(false);
  const broadcastChannelRef = useRef<BroadcastChannel | null>(null);

  // Login key popup state.
  const [keyView, setKeyView] = useState<KeyPopupView | null>(null);
  const [newKey, setNewKey] = useState<string | null>(null);
  const [keyBusy, setKeyBusy] = useState(false);
  const [keyError, setKeyError] = useState<string | null>(null);
  const [keyInfo, setKeyInfo] = useState<KeyAccountInfo | null>(null);
  const [savedKey, setSavedKey] = useState<string | null>(null);
  const router = useRouter();
  const pathname = usePathname();

  // Promise resolve/reject for the connect() caller while modal is open
  const connectResolveRef = useRef<((acct: WalletAccount | null) => void) | null>(null);

  const disconnect = useCallback(() => {
    resetWalletState();
    setAccount(null);
    setConnectError(null);
    setVerified(false);
    setKeyInfo(null);
  }, []);

  /** Reads /api/auth/me's key-account part for `address` and remembers this device's key for it. */
  const loadKeyInfo = useCallback(async (address: string, info?: KeyAccountInfo | null) => {
    let next = info;
    if (next === undefined) {
      try {
        const res = await fetch("/api/auth/me", { credentials: "include" });
        next = res.ok ? ((await res.json()).keyAccount ?? null) : null;
      } catch {
        next = null;
      }
    }
    setKeyInfo(next ?? null);
    const saved = readSavedKey();
    const mine = saved && saved.address === address ? saved.key : null;
    setSavedKey(mine);
    // The key's account now signs with a wallet: this device need not keep the key.
    if (next?.hasWallet && mine) setKeyView("forget");
    return mine;
  }, []);

  // Restore session on page reload — validate with backend using secure cookie.
  useEffect(() => {
    let address: string | null = null;
    try {
      address = localStorage.getItem("player_address");
    } catch {
      return;
    }
    if (!address) return;

    fetch("/api/auth/me", {
      credentials: "include",
    }).then(async (res) => {
      if (res.ok) {
        const me = await res.json().catch(() => ({}));
        const mine = await loadKeyInfo(address!, me.keyAccount ?? null);
        setAccount({ address: address!, meta: mine ? { name: "Free login", source: "key" } : { source: "restored" } });
        setVerified(true);
      } else {
        try {
          localStorage.removeItem("player_address");
        } catch {
          // Nothing to clean up if storage isn't reachable in the first place.
        }
      }
    }).catch(() => {
      try {
        localStorage.removeItem("player_address");
        sessionStorage.removeItem("user_id");
      } catch {
        // Same as above.
      }
    });
  }, [loadKeyInfo]);

  // Listen for logout events from other tabs.
  useEffect(() => {
    if (typeof window === "undefined") return;

    if ("BroadcastChannel" in window) {
      const channel = new BroadcastChannel("wallet_auth");
      broadcastChannelRef.current = channel;
      channel.onmessage = (event) => {
        if (event.data.type === "logout") {
          disconnect();
          try {
            localStorage.removeItem("player_address");
            sessionStorage.removeItem("user_id");
          } catch {
            // Storage unreachable.
          }
        }
      };
      return () => channel.close();
    } else {
      const handleStorageChange = (e: StorageEvent) => {
        if (e.key === "player_address" && e.newValue === null) {
          disconnect();
          try {
            sessionStorage.removeItem("user_id");
          } catch {
            // Same as above.
          }
        }
      };
      const win = window as Window;
      win.addEventListener("storage", handleStorageChange);
      return () => win.removeEventListener("storage", handleStorageChange);
    }
  }, [disconnect]);

  /** Logs in with a key (a fresh one, a typed one or the saved one). */
  const loginWithKey = useCallback(async (keyText: string): Promise<boolean> => {
    setKeyBusy(true);
    setKeyError(null);
    try {
      const { parseKey, formatKey, KeyError } = await import("@/app/lib/loginKey.mjs");
      let bytes: Uint8Array;
      try {
        bytes = parseKey(keyText);
      } catch (e) {
        if (e instanceof KeyError) {
          setKeyError(e.message);
          return false;
        }
        throw e;
      }
      const { accountFromKey, signLogin } = await import("@/app/lib/keyAccount.mjs");
      const pair = await accountFromKey(bytes);
      await signIn(pair.address, async (message) => signLogin(pair, message), { keyAccount: true });
      const key = formatKey(bytes);
      saveKey({ key, address: pair.address });
      setSavedKey(key);
      resetWalletState();
      setAccount({ address: pair.address, meta: { name: "Free login", source: "key" } });
      setVerified(true);
      setKeyView(null);
      setNewKey(null);
      void loadKeyInfo(pair.address);
      // "Enter the Wudlands": the game starts on the Play page. A player on a
      // quest stays with it, and one in a tale (app/tale) stays in the tale.
      if (pathname !== "/" && pathname !== QUEST_PAGE && !pathname.startsWith(TALE_PAGES)) router.push("/");
      return true;
    } catch (e) {
      setKeyError(e instanceof SignInError && e.status === 429 ? e.message : SIGN_IN_FAILED);
      return false;
    } finally {
      setKeyBusy(false);
    }
  }, [loadKeyInfo, pathname, router]);

  const loginWithSavedKey = useCallback(async (): Promise<boolean> => {
    const saved = readSavedKey();
    if (!saved) return false;
    const ok = await loginWithKey(saved.key);
    if (!ok) setKeyView("enter");
    return ok;
  }, [loginWithKey]);

  const openKeyPopup = useCallback((view: KeyPopupView) => {
    setKeyError(null);
    if (view !== "new") {
      setKeyView(view);
      return;
    }
    // One fresh key per visit: closing and reopening shows the same one.
    if (newKey) {
      setKeyView("new");
      return;
    }
    import("@/app/lib/loginKey.mjs").then(({ formatKey, newKeyBytes }) => {
      setNewKey(formatKey(newKeyBytes()));
      setKeyView("new");
    });
  }, [newKey]);

  /** No wallet in this browser (or the player picked "Use a key instead"). */
  const switchToKey = useCallback(async () => {
    setShowModal(false);
    setIsConnecting(false);
    connectResolveRef.current?.(null);
    connectResolveRef.current = null;
    // A player who was here before is let in by the saved key; only a newcomer sees the popup.
    if (!(await loginWithSavedKey()) && !readSavedKey()) openKeyPopup("new");
  }, [loginWithSavedKey, openKeyPopup]);

  const afterLogin = useCallback(async (address: string) => {
    await loadKeyInfo(address);
  }, [loadKeyInfo]);

  // The strategy paper's one reminder after the first hero: only for a key
  // account whose key this device keeps (the popup shows it again).
  const remindKeyAfterHero = useCallback(() => {
    const address = account?.address;
    if (!address || account?.meta.source !== "key" || !savedKey) return;
    const flag = `wudlands_key_reminded_${address}`;
    try {
      if (localStorage.getItem(flag)) return;
      localStorage.setItem(flag, "1");
    } catch {
      return; // no storage: better no reminder than one on every hero
    }
    setKeyError(null);
    setKeyView("remind");
  }, [account, savedKey]);

  /** Offline signature proving the wallet holds the key (no transaction);
   *  the session comes back as an HttpOnly cookie (app/lib/signIn.ts). */
  const signInWithWallet = async (acct: WalletAccount) => {
    setIsSigning(true);
    try {
      const signer = await getSignerForAddress();
      await signIn(
        acct.address,
        async (message) => (await signer.signRaw({ address: acct.address, data: message, type: "bytes" })).signature,
        { keyAccount: false },
      );
      setVerified(true);
      // A key account that now signs with a wallet: offer to forget the old key here.
      void afterLogin(acct.address);
    } finally {
      setIsSigning(false);
    }
  };

  const logIn = async (steps: LogInSteps = {}): Promise<string | null> => {
    const signWith = async (acct: WalletAccount) => {
      steps.onPending?.();
      try {
        await signInWithWallet(acct);
        return acct.address;
      } catch (e) {
        steps.onPendingCancel?.();
        throw e;
      }
    };

    // A wallet connected earlier that hasn't signed yet.
    if (account) return signWith(account);

    // A session from another tab of this browser.
    steps.onPending?.();
    try {
      const res = await fetch("/api/auth/me", { credentials: "include" });
      if (res.ok) {
        const me = await res.json();
        const address: string = me.address;
        try {
          localStorage.setItem("player_address", address);
        } catch {
          // The cookie still holds the session.
        }
        const mine = await loadKeyInfo(address, me.keyAccount ?? null);
        setAccount({ address, meta: mine ? { name: "Free login", source: "key" } : { source: "restored" } });
        setVerified(true);
        return address;
      }
    } catch {
      // No session: on to the key or the wallet.
    }

    // A player who came with a login key before: this browser kept it. On
    // failure the key popup asks for the written key.
    const saved = readSavedKey();
    if (saved) {
      const ok = await loginWithSavedKey();
      if (!ok) steps.onPendingCancel?.();
      return ok ? saved.address : null;
    }
    steps.onPendingCancel?.();

    // The wallet picker; without a wallet it hands over to the key popup.
    // No onPending while it is open: the wallet's own popup needs the page.
    steps.onNoWallet?.();
    const connected = await connect();
    return connected ? signWith(connected) : null;
  };

  const connect = (): Promise<WalletAccount | null> => {
    setIsConnecting(true);
    setShowModal(true);

    return new Promise<WalletAccount | null>((resolve) => {
      connectResolveRef.current = resolve;
    });
  };

  const handleWalletSelect = async (walletName: string) => {
    setShowModal(false);
    try {
      await enableSpecificWallet("TheWudlands", walletName);
      const accounts = await getAccounts();
      if (accounts.length === 0) {
        throw new Error("No accounts found in wallet");
      }
      setAccount(accounts[0]);
      setConnectError(null);
      setIsConnecting(false);
      connectResolveRef.current?.(accounts[0]);
      connectResolveRef.current = null;
    } catch {
      setConnectError("Select wallet in extension");
      setIsConnecting(false);
      connectResolveRef.current?.(null);
      connectResolveRef.current = null;
    }
  };

  const handleModalClose = () => {
    setShowModal(false);
    setIsConnecting(false);
    connectResolveRef.current?.(null);
    connectResolveRef.current = null;
  };

  const logout = async () => {
    try {
      await fetch("/api/auth/logout", {
        method: "POST",
        credentials: "include",
      });
    } catch (e) {
      console.error("Logout error:", e);
    }

    if (broadcastChannelRef.current) {
      broadcastChannelRef.current.postMessage({ type: "logout" });
    }

    disconnect();
    if (typeof window !== "undefined") {
      try {
        localStorage.removeItem("player_address");
        sessionStorage.removeItem("user_id");
      } catch {
        // Storage unreachable.
      }
      forgetEditorAccount();
    }
  };

  const isKeyAccount = account?.meta.source === "key" || (keyInfo !== null && !keyInfo.hasWallet);

  return (
    <WalletContext.Provider
      value={{
        account, isConnecting, isSigning, connectError, verified, setVerified, connect, disconnect, logout,
        logIn, isKeyAccount, openKeyPopup, loginWithSavedKey, afterLogin, remindKeyAfterHero,
      }}
    >
      {children}
      {showModal && (
        <WalletSelectModal
          onSelect={handleWalletSelect}
          onClose={handleModalClose}
          onNoWallets={switchToKey}
          onUseKey={switchToKey}
        />
      )}
      {keyView && (
        <KeyPopup
          view={keyView}
          setView={(view) => (view === "new" ? openKeyPopup("new") : (setKeyError(null), setKeyView(view)))}
          newKey={newKey}
          savedKey={savedKey}
          daysAway={keyInfo?.deleteAfterDaysAway ?? 30}
          busy={keyBusy}
          error={keyError}
          onEnter={(keyText) => void loginWithKey(keyText)}
          onSignOut={() => {
            forgetSavedKey();
            setSavedKey(null);
            setKeyView(null);
            void logout();
          }}
          onForget={() => {
            forgetSavedKey();
            setSavedKey(null);
            setKeyView(null);
          }}
          onClose={() => setKeyView(null)}
        />
      )}
    </WalletContext.Provider>
  );
}

export function useWallet(): WalletContextValue {
  const ctx = useContext(WalletContext);
  if (!ctx) {
    throw new Error("useWallet must be used within a WalletProvider");
  }
  return ctx;
}
