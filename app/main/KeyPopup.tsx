"use client";

/**
 * "No wallet? No problem." - the login key popup (strategy paper, onboarding).
 *
 * Views:
 *   new     - a fresh key for a newcomer, Copy / Save as picture / Print, Enter
 *   enter   - type a key written down earlier
 *   show    - the account menu's "Show my key"
 *   words   - "Move to a wallet": the key's 12 words, which a wallet imports
 *   remind  - once, after a hero is made: "Did you write down your key?"
 *   signout - signing out of a key account removes the key from this device
 *   forget  - the account now has a wallet; offer to forget the old key here
 * The key is never put into a web address, a QR code, an email or a log.
 */

import { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { keyToWords, parseKey } from "@/app/lib/loginKey.mjs";
import { NOVA_WALLET_SITE } from "@/app/lib/wallet";
import styles from "./KeyPopup.module.css";

export type KeyPopupView = "new" | "enter" | "show" | "words" | "remind" | "signout" | "forget";

const WALLET_GUIDE = "/guide/wallet";

interface KeyPopupProps {
  view: KeyPopupView;
  setView: (view: KeyPopupView) => void;
  /** The fresh key offered in the "new" view. */
  newKey: string | null;
  /** The key this device keeps for the logged-in account, if any. */
  savedKey: string | null;
  daysAway: number;
  busy: boolean;
  error: string | null;
  /** Log in with this key (the new one, or one typed in). */
  onEnter: (keyText: string) => void;
  onSignOut: () => void;
  onForget: () => void;
  onClose: () => void;
}

function KeyText({ value }: { value: string }) {
  // WUDLANDS-XXXX-... broken after the third group so it never runs off a phone.
  const parts = value.split("-");
  return (
    <p className={styles.key} aria-label={`Your key: ${parts.join(" ")}`}>
      <span>{parts.slice(0, 4).join("-")}-</span>
      <span>{parts.slice(4).join("-")}</span>
    </p>
  );
}

/** The Telegram QR code (public/icons/telegram-icon.webp, the storytellers' group):
 *  never the key. The site's address is printed beside it as text. */
const QR_SRC = "/icons/telegram-icon.webp";
const QR_LINE = "Scan for help on Telegram · thewudlands.eu";

function loadImage(src: string): Promise<HTMLImageElement | null> {
  return new Promise((resolve) => {
    const img = new window.Image();
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = src;
  });
}

/** The saved key picture. The QR code under the text opens the Telegram group;
 *  without it (failed to load) the card is drawn without it. */
async function drawKeyCard(key: string, daysAway: number): Promise<string> {
  const qr = await loadImage(QR_SRC);
  const canvas = document.createElement("canvas");
  canvas.width = 1000;
  canvas.height = qr ? 720 : 540;
  const ctx = canvas.getContext("2d");
  if (!ctx) return "";
  // A canvas can't read CSS variables (color("--c-bg") is ignored and the colour
  // stays black), so take each colour's value from the page.
  const page = getComputedStyle(document.documentElement);
  const color = (name: string) => page.getPropertyValue(name).trim() || "#d4c9a8";
  ctx.fillStyle = color("--c-bg");
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.strokeStyle = color("--c-muted");
  ctx.lineWidth = 4;
  ctx.strokeRect(24, 24, canvas.width - 48, canvas.height - 48);
  ctx.textAlign = "center";
  ctx.fillStyle = color("--c-accent");
  ctx.font = "bold 34px 'Courier New', Courier, monospace";
  ctx.fillText("THE WUDLANDS", 500, 100);
  ctx.fillStyle = color("--c-text");
  ctx.font = "26px 'Courier New', Courier, monospace";
  ctx.fillText("Your key", 500, 150);
  const parts = key.split("-");
  ctx.fillStyle = color("--c-accent-hi");
  ctx.font = "bold 46px 'Courier New', Courier, monospace";
  ctx.fillText(`${parts.slice(0, 4).join("-")}-`, 500, 240);
  ctx.fillText(parts.slice(4).join("-"), 500, 305);
  ctx.fillStyle = color("--c-text");
  ctx.font = "24px 'Courier New', Courier, monospace";
  ctx.fillText("Write it down. It is your way back in.", 500, 385);
  ctx.fillStyle = color("--c-text-2");
  ctx.font = "20px 'Courier New', Courier, monospace";
  ctx.fillText(`Key account: kept while you visit within ${daysAway} days.`, 500, 425);
  if (qr) {
    // A white frame: the code stays dark on light, whatever the picture's background.
    const size = 170;
    const x = 500 - size / 2;
    const y = 460;
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(x - 8, y - 8, size + 16, size + 16);
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(qr, x, y, size, size);
    ctx.fillStyle = color("--c-text-2");
    ctx.font = "20px 'Courier New', Courier, monospace";
    ctx.fillText(QR_LINE, 500, 680);
  } else {
    ctx.fillText("thewudlands.eu", 500, 480);
  }
  return canvas.toDataURL("image/png");
}

/** Prints only the key card (globals.css hides the rest while html.printingKey is set). */
function printKeyCard() {
  const root = document.documentElement;
  root.classList.add("printingKey");
  window.addEventListener("afterprint", () => root.classList.remove("printingKey"), { once: true });
  window.print();
}

function KeyActions({ value, daysAway }: { value: string; daysAway: number }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      window.getSelection()?.selectAllChildren(document.querySelector(`.${styles.key}`) as Node);
    }
  };
  const savePicture = async () => {
    const url = await drawKeyCard(value, daysAway);
    if (!url) return;
    const link = document.createElement("a");
    link.href = url;
    link.download = "wudlands-key.png";
    link.click();
  };
  return (
    <div className={styles.actions}>
      <button type="button" className={styles.smallButton} onClick={copy}>{copied ? "Copied" : "Copy"}</button>
      <button type="button" className={styles.smallButton} onClick={savePicture}>Save as picture</button>
      <button type="button" className={styles.smallButton} onClick={printKeyCard}>Print</button>
    </div>
  );
}

export default function KeyPopup({
  view, setView, newKey, savedKey, daysAway, busy, error, onEnter, onSignOut, onForget, onClose,
}: KeyPopupProps) {
  const titleId = useId();
  const [typed, setTyped] = useState("");
  const mainButton = useRef<HTMLButtonElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (view === "enter") input.current?.focus();
    else mainButton.current?.focus();
  }, [view]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !busy) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [busy, onClose]);

  const walletLink = (
    <a className={styles.link} href={WALLET_GUIDE} onClick={onClose}>Use a wallet instead</a>
  );
  const printedKey = view === "new" ? newKey : savedKey;

  return (
    <div className={styles.overlay} onClick={busy ? undefined : onClose}>
      <div
        className={styles.modal}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onClick={(e) => e.stopPropagation()}
      >
        {view === "new" && newKey && (
          <>
            <h2 id={titleId} className={styles.title}>No wallet? No problem.</h2>
            <KeyText value={newKey} />
            <KeyActions value={newKey} daysAway={daysAway} />
            <p className={styles.line}>Write it down. It is your way back in.</p>
            <button ref={mainButton} type="button" className={styles.enter} disabled={busy} onClick={() => onEnter(newKey)}>
              {busy ? "[ ENTERING… ]" : "[ ENTER THE WUDLANDS ]"}
            </button>
            {error && <p className={styles.error} role="alert">{error}</p>}
            <p className={styles.links}>
              <button type="button" className={styles.link} onClick={() => setView("enter")}>I have a key</button>
              {walletLink}
            </p>
          </>
        )}

        {view === "enter" && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (typed.trim()) onEnter(typed);
            }}
          >
            <h2 id={titleId} className={styles.title}>Type your key.</h2>
            <label className={styles.line} htmlFor="wud-key-input">Dashes, spaces and small letters are fine.</label>
            <textarea
              id="wud-key-input"
              ref={input}
              className={styles.input}
              rows={2}
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              onKeyDown={(e) => {
                // One line of text for the player: Enter submits, it never adds a line.
                if (e.key === "Enter") {
                  e.preventDefault();
                  e.currentTarget.form?.requestSubmit();
                }
              }}
              placeholder="WUDLANDS-XXXX-XXXX-…"
              autoComplete="off"
              autoCorrect="off"
              autoCapitalize="characters"
              spellCheck={false}
            />
            {error && <p className={styles.error} role="alert">{error}</p>}
            <button type="submit" className={styles.enter} disabled={busy || !typed.trim()}>
              {busy ? "[ ENTERING… ]" : "[ ENTER THE WUDLANDS ]"}
            </button>
            <p className={styles.links}>
              <button type="button" className={styles.link} onClick={() => setView("new")}>I need a new key</button>
              {walletLink}
            </p>
          </form>
        )}

        {view === "show" && (
          <>
            <h2 id={titleId} className={styles.title}>Your key</h2>
            {savedKey ? (
              <>
                <KeyText value={savedKey} />
                <KeyActions value={savedKey} daysAway={daysAway} />
              </>
            ) : (
              <p className={styles.line}>This device no longer keeps your key. Use the one you wrote down.</p>
            )}
            <p className={styles.line}>Key account: kept while you visit within {daysAway} days.</p>
            <div className={styles.row}>
              <button type="button" className={styles.secondary} onClick={() => setView("words")}>Move to a wallet</button>
              <button ref={mainButton} type="button" className={styles.secondary} onClick={onClose}>Close</button>
            </div>
            <p className={styles.links}>
              <button type="button" className={styles.link} onClick={() => setView("signout")}>Sign out</button>
            </p>
          </>
        )}

        {view === "words" && (
          <>
            <h2 id={titleId} className={styles.title}>Move to a wallet</h2>
            {savedKey ? (
              <>
                <p className={styles.line}>A wallet keeps your heroes for good. Import these 12 words into it:</p>
                <ol className={styles.words}>
                  {keyToWords(parseKey(savedKey)).split(" ").map((w, i) => <li key={i}>{w}</li>)}
                </ol>
                <p className={styles.error}>Anyone with these words holds your heroes. Type them only into your wallet app.</p>
              </>
            ) : (
              <p className={styles.line}>
                This device no longer keeps your key. Type the one you wrote down on the Keep your heroes page.
              </p>
            )}
            <p className={styles.links}>
              <a className={styles.link} href={NOVA_WALLET_SITE} target="_blank" rel="noopener noreferrer">Get Nova Wallet</a>
              <a className={styles.link} href={WALLET_GUIDE} onClick={onClose}>How it works</a>
            </p>
            <button ref={mainButton} type="button" className={styles.secondary} onClick={() => setView("show")}>Back</button>
          </>
        )}

        {view === "remind" && savedKey && (
          <>
            <h2 id={titleId} className={styles.title}>Did you write down your key?</h2>
            <p className={styles.line}>Your hero lives in this account. The key is the only way back to it.</p>
            <KeyText value={savedKey} />
            <KeyActions value={savedKey} daysAway={daysAway} />
            <button ref={mainButton} type="button" className={styles.enter} onClick={onClose}>
              [ YES, IT&apos;S WRITTEN DOWN ]
            </button>
          </>
        )}

        {view === "signout" && (
          <>
            <h2 id={titleId} className={styles.title}>Sign out?</h2>
            <p className={styles.line}>
              This removes the key from this device. To come back, you need the key you wrote down.
            </p>
            {savedKey && <KeyText value={savedKey} />}
            <div className={styles.row}>
              <button ref={mainButton} type="button" className={styles.secondary} onClick={() => setView("show")}>Cancel</button>
              <button type="button" className={styles.danger} disabled={busy} onClick={onSignOut}>Sign out</button>
            </div>
          </>
        )}

        {view === "forget" && (
          <>
            <h2 id={titleId} className={styles.title}>Your heroes are in your wallet now.</h2>
            <p className={styles.line}>This device still keeps the old key. Forget it?</p>
            <div className={styles.row}>
              <button type="button" className={styles.secondary} onClick={onClose}>Keep it</button>
              <button ref={mainButton} type="button" className={styles.danger} onClick={onForget}>Forget the key</button>
            </div>
          </>
        )}

        {/* The print card sits directly in <body>, so printing can drop the
            whole page around it (globals.css) and print one sheet. */}
        {printedKey && (view === "new" || view === "show" || view === "remind") && createPortal(
          <div className={styles.printCard} data-key-print="" aria-hidden="true">
            <p>THE WUDLANDS</p>
            <p>Your key</p>
            <p className={styles.printKey}>
              {printedKey.split("-").slice(0, 4).join("-")}-<br />
              {printedKey.split("-").slice(4).join("-")}
            </p>
            <p>Write it down. It is your way back in.</p>
            <p>Key account: kept while you visit within {daysAway} days.</p>
            {/* eslint-disable-next-line @next/next/no-img-element -- plain and eager: it must be
                loaded before the print dialog, and print the code exactly as drawn */}
            <img className={styles.printQr} src={QR_SRC} alt="" width={120} height={120} />
            <p>{QR_LINE}</p>
          </div>,
          document.body,
        )}
      </div>
    </div>
  );
}
