"use client";

import { useEffect, useRef, useState } from "react";
import { detectWallets, type DetectedWallet } from "@/app/lib/wallet";
import styles from "./WalletSelectModal.module.css";

const WALLET_META: Record<string, { label: string; icon: string }> = {
  "polkadot-js":  { label: "Polkadot.js",  icon: "/icons/wallets/polkadot-js.svg" },
  "nova-wallet":  { label: "Nova Wallet",   icon: "/icons/wallets/nova.svg" },
  "talisman":     { label: "Talisman",      icon: "/icons/wallets/talisman.svg" },
  "subwallet-js": { label: "SubWallet",     icon: "/icons/wallets/subwallet.svg" },
};

interface WalletSelectModalProps {
  onSelect: (walletName: string) => void;
  onClose: () => void;
  /** No wallet in this browser: the login key popup takes over. */
  onNoWallets: () => void;
  /** "Use a free login instead", for a player with a wallet installed who came in with a key. */
  onUseKey: () => void;
}

export function WalletSelectModal({ onSelect, onClose, onNoWallets, onUseKey }: WalletSelectModalProps) {
  const [wallets, setWallets] = useState<DetectedWallet[] | null>(null);
  const handedOver = useRef(false);

  useEffect(() => {
    detectWallets("TheWudlands").then(({ wallets: detected }) => {
      setWallets(detected);
    }).catch(() => {
      setWallets([]);
    });
  }, []);

  // No wallet? No problem: hand over to the key popup instead of a dead end.
  useEffect(() => {
    if (wallets?.length === 0 && !handedOver.current) {
      handedOver.current = true;
      onNoWallets();
    }
  }, [wallets, onNoWallets]);

  useEffect(() => {
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [onClose]);

  return (
    <div className={styles.overlay} onClick={onClose}>
      <div className={styles.modal} onClick={(e) => e.stopPropagation()}>
        <p className={styles.title}>Select Wallet</p>

        {wallets === null ? (
          <div className={styles.spinner}>Detecting wallets...</div>
        ) : wallets.length === 0 ? (
          <div className={styles.spinner}>No wallet found…</div>
        ) : (
          <div className={styles.walletList}>
            {wallets.map((w) => {
              const meta = WALLET_META[w.name];
              const label = meta?.label ?? w.name;
              const icon = w.icon ?? meta?.icon;
              return (
                <button
                  key={w.name}
                  className={styles.walletButton}
                  onClick={() => onSelect(w.name)}
                >
                  {icon ? (
                    <img src={icon} alt={label} className={styles.walletIcon} />
                  ) : (
                    <span className={styles.walletIconFallback}>
                      {label.charAt(0).toUpperCase()}
                    </span>
                  )}
                  <span className={styles.walletInfo}>
                    <span className={styles.walletName}>{label}</span>
                    {w.version && <span className={styles.walletVersion}>v{w.version}</span>}
                  </span>
                </button>
              );
            })}
          </div>
        )}

        {wallets !== null && wallets.length > 0 && (
          <button type="button" className={styles.keyLink} onClick={onUseKey}>
            Use a free login instead
          </button>
        )}

        <button className={styles.closeButton} onClick={onClose}>
          Cancel
        </button>
      </div>
    </div>
  );
}
