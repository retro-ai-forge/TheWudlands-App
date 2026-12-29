"use client";

import { useEffect, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { PageVersionTag } from "../../main/PageVersionTag";
import styles from "../page.module.css";
import h from "@/app/styles/headings.module.css";
import { initialParagraph } from "@/app/lib/initialFont";
import { NOVA_BROWSER_ADDRESS, NOVA_WALLET_SITE } from "@/app/lib/wallet";
import WalletGuide from "../WalletGuide";
import KeyWords from "../KeyWords";
import Embers from "@/app/main/embers/Embers";

// "Keep your heroes" (strategy paper, /guide/wallet): a wallet keeps heroes for
// good. On a phone that is Nova Wallet, played inside its own Browser tab (phone
// browsers run no wallet add-ons); on a computer it is an add-on. In the Guide's look:
// the page fades from night blue to blood red (--bg-sides), so the device box high on
// it is noble and Moving your key, low, crimson.

const COMPUTER_WALLETS = [
  { name: "Talisman", icon: "/icons/wallets/talisman.svg", href: "https://www.talisman.xyz/", line: "A browser add-on made for Polkadot." },
  { name: "SubWallet", icon: "/icons/wallets/subwallet.svg", href: "https://www.subwallet.app/", line: "A browser add-on for Polkadot and more, also as a phone app." },
  { name: "Polkadot.js", icon: "/icons/wallets/polkadot-js.svg", href: "https://polkadot.js.org/extension/", line: "The original Polkadot add-on, plain and simple." },
];

type Device = "phone" | "computer";

export default function KeepYourHeroes() {
  const [device, setDevice] = useState<Device>("phone");

  // Pick the tab for the device in hand; the player can still switch.
  useEffect(() => {
    if (window.matchMedia("(hover: hover) and (pointer: fine)").matches) setDevice("computer");
  }, []);

  return (
    <div className={`${styles.page} ${styles.sidesPage}`}>
      <Embers />
      <section className={styles.guidelines}>
        <h1 className={h.pageTitle}>Keep your heroes</h1>

        <p className={`${styles.body} ${styles.walletOpening} ${initialParagraph}`}>
          A free login is kept while you visit within 30 days. A wallet keeps your heroes while you play, and what
          is magic for eternity. Paid stories, the market and your own stories need one.
        </p>

        <div className={`${styles.textCard} ${styles.walletBox}`}>
          <div className={styles.tabs} role="tablist" aria-label="Your device">
            {(["phone", "computer"] as const).map((d) => (
              <button
                key={d}
                type="button"
                role="tab"
                id={`tab-${d}`}
                aria-selected={device === d}
                aria-controls={`panel-${d}`}
                className={`${styles.tab} ${device === d ? styles.tabActive : ""}`}
                onClick={() => setDevice(d)}
              >
                {d === "phone" ? "On my phone" : "On my computer"}
              </button>
            ))}
          </div>

          {device === "phone" && (
            <div id="panel-phone" role="tabpanel" aria-labelledby="tab-phone">
              <p className={styles.body}>
                On a phone, the wallet is an app, and you play inside it: open Nova Wallet, tap its{" "}
                <strong>Browser</strong> tab and type <strong>{NOVA_BROWSER_ADDRESS}</strong>.
              </p>
              <p className={styles.novaRow}>
                <a href={NOVA_WALLET_SITE} target="_blank" rel="noopener noreferrer" className={styles.cta}>[ Get Nova Wallet ]</a>
                <span className={styles.novaNote}>For iPhone and Android.</span>
              </p>
              <WalletGuide />
            </div>
          )}

          {device === "computer" && (
            <div id="panel-computer" role="tabpanel" aria-labelledby="tab-computer">
              <p className={styles.body}>On a computer, the wallet is an add-on for your browser. Pick one:</p>
              <div className={styles.walletCards}>
                {COMPUTER_WALLETS.map((w) => (
                  <a key={w.name} href={w.href} target="_blank" rel="noopener noreferrer" className={styles.walletCard}>
                    <Image src={w.icon} alt="" width={40} height={40} className={styles.walletCardIcon} />
                    <span>
                      <span className={styles.walletCardName}>{w.name}</span>
                      <span className={styles.walletCardLine}>{w.line}</span>
                    </span>
                  </a>
                ))}
              </div>
              <p className={styles.body}>
                Then press <strong>Log in</strong> at the top of the page.
              </p>
            </div>
          )}
        </div>

        <div className={`${styles.textCard} ${styles.toneCrimson} ${styles.walletBox}`}>
          <h2 id="move-your-key" className={h.section}>Moving your key into a wallet</h2>
          <p className={styles.body}>
            Already playing on a free login? Put its key into the wallet, and the same heroes come with you.
          </p>
          <ol className={styles.moveSteps}>
            <li>Install the wallet ({device === "phone" ? "Nova Wallet" : "one of the add-ons"}).</li>
            <li>In the wallet, choose to import an account and type your 12 words.</li>
            <li>
              {device === "phone"
                ? <>In Nova, open the <strong>Browser</strong> tab and type <strong>{NOVA_BROWSER_ADDRESS}</strong>.</>
                : <>Come back here and press <strong>Log in</strong>.</>}
            </li>
          </ol>

          <KeyWords />
        </div>

        <p className={styles.body}>
          <Link href="/guide" className={styles.externalLink}>&larr; Back to the Guide</Link>
        </p>
      </section>
      <PageVersionTag />
    </div>
  );
}
