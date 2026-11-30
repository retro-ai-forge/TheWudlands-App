'use client';

/**
 * The front page's gate plaque: logs in exactly as the header's Log in button
 * does (WalletProvider.logIn: a connected wallet signs, a session from another
 * tab is taken over, a saved key logs in, otherwise the wallet picker - and
 * without a wallet the key popup). Once logged in, the effect below enters.
 */

import { useEffect, useRef, useState } from 'react';
import { useWallet } from '../WalletProvider';
import { readSavedKey } from '@/app/lib/keyStore';
import { plaqueFont } from '@/app/lib/plaqueFont';
import styles from './EnterWudlandsButton.module.css';

// The plaque's words. A new visitor gets one of these, picked once per visit;
// a player this browser knows (a saved key, an earlier login, a connected
// wallet) is greeted as returning.
const NEW_LABELS = [
  'Begin your legend',
  'I take the challenge',
  'Walk the road',
  'Make your choice',
  'Open the gate',
  'Heed the call',
  'Enter the Wudlands',
];
const RETURNING_LABEL = 'Continue your legend';

/** One diamond at the plaque's edge, with its two glints (pale and blood). */
function Gem({ side }: { side: 'left' | 'right' }) {
  return (
    <span className={`${styles.gemSpot} ${styles[side]}`} aria-hidden="true">
      <i className={styles.gem} />
      <i className={`${styles.glint} ${styles.pale}`} />
      <i className={`${styles.glint} ${styles.blood}`} />
    </span>
  );
}

export interface EnterWudlandsButtonProps {
  onEnter?: (address: string) => void;
  onError?: (error: string) => void;
  onNoWallet?: () => void;
  /** Fired once a wallet account is available and a backend round-trip is
   * about to start — lets the parent switch to a full-screen pending view,
   * since the backend/DB call can occasionally take a while. NOT fired while
   * merely waiting on the wallet extension's own popup (connect/sign), since
   * that needs the page's hint text to stay visible/interactive. */
  onPending?: () => void;
  /** Fired if a pending backend call didn't pan out (e.g. no existing
   * session) and the flow falls back to the wallet-connect path — lets the
   * parent revert out of the pending view back to the normal landing page. */
  onPendingCancel?: () => void;
  disabled?: boolean;
}

export function EnterWudlandsButton({
  onEnter,
  onError,
  onNoWallet,
  onPending,
  onPendingCancel,
  disabled = false,
}: EnterWudlandsButtonProps) {
  const { account, isConnecting, isSigning, connectError, verified, logIn } = useWallet();
  const [showErrorHint, setShowErrorHint] = useState(false);
  const [attemptKey, setAttemptKey] = useState(0);
  // Chosen after the first render: the server can't know the visitor, and a
  // random pick there would differ from the browser's. Until then the words
  // stay invisible (the plaque keeps its size), then fade in.
  const [visitLabel, setVisitLabel] = useState<string | null>(null);

  useEffect(() => {
    let known = false;
    try {
      known = readSavedKey() !== null || localStorage.getItem('player_address') !== null;
    } catch {
      // No storage (private mode): a new visitor.
    }
    setVisitLabel(known ? RETURNING_LABEL : NEW_LABELS[Math.floor(Math.random() * NEW_LABELS.length)]);
  }, []);

  // Auto-dismiss the error hint after 2 seconds.
  // Depend on attemptKey so the effect re-triggers on each new attempt even if
  // connectError is the same string both times.
  useEffect(() => {
    if (connectError) {
      setShowErrorHint(true);
      const timer = setTimeout(() => setShowErrorHint(false), 2000);
      return () => clearTimeout(timer);
    } else {
      setShowErrorHint(false);
    }
  }, [connectError, attemptKey]);

  // This button's own login enters itself (handleClick); the effect below
  // must not enter a second time.
  const enteredRef = useRef(false);

  // Auto-enter when a login happened elsewhere while this button is on the
  // page (the header's Log in, the key popup, a restored session).
  useEffect(() => {
    if (verified && account && !disabled && !enteredRef.current) {
      enteredRef.current = true;
      onPending?.();
      onEnter?.(account.address);
    }
  }, [verified, account, disabled, onEnter, onPending]);

  const handleClick = async () => {
    if (isSigning || isConnecting) return;
    // Increment attemptKey so the effect re-runs even if connectError is the same.
    setAttemptKey(k => k + 1);
    try {
      const address = await logIn({ onPending, onPendingCancel, onNoWallet });
      // Enter here, not through the effect above: onPending swaps the landing
      // page for the full-screen wait, which unmounts this button, so its
      // effect would never run and the wait would never end.
      if (address && !enteredRef.current) {
        enteredRef.current = true;
        onEnter?.(address);
      }
    } catch (err: unknown) {
      onError?.(err instanceof Error ? err.message : 'Authentication failed');
    }
  };

  const notConnected = !account;
  const showHint = showErrorHint && notConnected && !isConnecting && !isSigning;

  const label = isSigning
    ? 'Signing…'
    : isConnecting
    ? 'Connecting…'
    : showHint
    ? 'Select wallet in extension'
    : verified
    ? 'Entering…'
    : account
    ? RETURNING_LABEL
    : visitLabel ?? NEW_LABELS[0];

  return (
    <div className={styles.container}>
      <button
        className={`${styles.plaque} ${plaqueFont} ${showHint ? styles.plaqueHint : ''}`}
        onClick={handleClick}
        disabled={disabled || isSigning || isConnecting}
        title={notConnected ? 'Begin — your progress is saved forever' : 'Sign to enter The Wudlands'}
      >
        <Gem side="left" />
        <span className={`${styles.plaqueLabel} ${visitLabel || account ? '' : styles.plaqueLabelWaiting}`}>
          {label}
        </span>
        <Gem side="right" />
      </button>

    </div>
  );
}
