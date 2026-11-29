"use client";

import { useEffect, useState } from "react";
import { KeyError, keyToWords, parseKey } from "@/app/lib/loginKey.mjs";
import { readSavedKey } from "@/app/lib/keyStore";
import { useWallet } from "../main/WalletProvider";
import styles from "./page.module.css";

/**
 * The 12 words a wallet imports, worked out in this browser from a login key
 * (the same 16 bytes, app/lib/loginKey.mjs). Nothing is sent anywhere. A key
 * player on the device that keeps the key gets them behind one button; anyone
 * else can type the key they wrote down.
 */
export function WordList({ words }: { words: string }) {
  return (
    <>
      <ol className={styles.words}>
        {words.split(" ").map((w, i) => (
          <li key={i} className={styles.word}>{w}</li>
        ))}
      </ol>
      <p className={styles.warning}>
        Anyone with these words holds your heroes. Type them only into your wallet app.
      </p>
    </>
  );
}

export default function KeyWords() {
  const { account, verified } = useWallet();
  const [saved, setSaved] = useState<string | null>(null);
  const [words, setWords] = useState<string | null>(null);
  const [typed, setTyped] = useState("");
  const [error, setError] = useState<string | null>(null);

  // Only the key that belongs to the logged-in account (keyStore keeps its address).
  useEffect(() => {
    const key = readSavedKey();
    setSaved(verified && key && account && key.address === account.address ? key.key : null);
  }, [account, verified]);

  const reveal = (keyText: string) => {
    try {
      setWords(keyToWords(parseKey(keyText)));
      setError(null);
    } catch (e) {
      setWords(null);
      setError(e instanceof KeyError ? e.message : "This key can't be read. Check it and try again.");
    }
  };

  if (words) {
    return (
      <div className={styles.keyWords}>
        <WordList words={words} />
        <button type="button" className={styles.linkButton} onClick={() => setWords(null)}>Hide the words</button>
      </div>
    );
  }

  return (
    <div className={styles.keyWords}>
      {saved ? (
        <button type="button" className={styles.cta} onClick={() => reveal(saved)}>[ Show my 12 words ]</button>
      ) : (
        <form
          className={styles.keyForm}
          onSubmit={(e) => {
            e.preventDefault();
            if (typed.trim()) reveal(typed);
          }}
        >
          <label htmlFor="wallet-key-input" className={styles.body}>Type the key you wrote down to see its 12 words:</label>
          <input
            id="wallet-key-input"
            className={styles.keyInput}
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            placeholder="WUDLANDS-XXXX-XXXX-…"
            autoComplete="off"
            autoCorrect="off"
            autoCapitalize="characters"
            spellCheck={false}
          />
          <button type="submit" className={styles.cta} disabled={!typed.trim()}>[ Show the words ]</button>
        </form>
      )}
      {error && <p className={styles.keyError} role="alert">{error}</p>}
    </div>
  );
}
