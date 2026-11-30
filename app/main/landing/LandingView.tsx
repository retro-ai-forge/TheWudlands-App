import Image from "next/image";
import Link from "next/link";
import styles from "../../page.module.css";
import h from "@/app/styles/headings.module.css";
import { EnterWudlandsButton } from "./EnterWudlandsButton";
import { useWallet } from "../WalletProvider";

// The Play page (strategy paper, "Page by page"): pictures and a few teaser
// sentences above the fold, at most 40 words per section, one action per screen.

interface LandingViewProps {
  status: string;
  joining: boolean;
  onEnter: (address: string) => void;
  onError: (error: string) => void;
  onPending: () => void;
  onPendingCancel: () => void;
}

// The same three pictures, one line each (at most 12 words).
const STEPS = [
  {
    num: "1",
    icon: "/icons/front-1.jpg",
    title: "Step into the world",
    text: "Make a hero and pick a story.",
  },
  {
    num: "2",
    icon: "/icons/front-2.jpg",
    title: "Make choices that matter",
    text: "Read the scene, decide, and live with what happens.",
  },
  {
    num: "3",
    icon: "/icons/front-3.jpg",
    title: "Your legend follows you",
    text: "Your hero and their legend go on to the next story.",
  },
];

export function LandingView({ status, joining, onEnter, onError, onPending, onPendingCancel }: LandingViewProps) {
  const { openKeyPopup } = useWallet();

  const cta = (
    <div className={styles.ctaGroup}>
      <p className={styles.status}>{status}</p>
      <EnterWudlandsButton
        onEnter={onEnter}
        onError={onError}
        onPending={onPending}
        onPendingCancel={onPendingCancel}
        disabled={joining}
      />
      <p className={styles.freeLine}>
        Free to play. No wallet needed to start.{" "}
        <button type="button" className={styles.keyLink} onClick={() => openKeyPopup("enter")}>
          I have a key
        </button>
      </p>
    </div>
  );

  return (
    <div className={styles.landing}>
      {/* 1 — HERO (above the fold): the slideshow and the button. The slides
          carry their own teaser lines, so no text goes over them. */}
      <section className={styles.hero}>
        <div className={styles.heroCta}>
          <h1 className={h.visuallyHidden}>The Wudlands: Old-School Fantasy RPG</h1>
          {cta}
          <span className={styles.scrollHint}><span className={styles.scrollTriangle}>▾</span> many authors, one world</span>
        </div>
      </section>

      {/* 2 — MANY AUTHORS, ONE WORLD */}
      <section className={styles.section}>
        <h2 className={h.section}>Many authors, one world</h2>
        <p className={styles.sectionBody}>
          Old-school adventure in the spirit of Fighting Fantasy and Lone Wolf.
          Every story is written by a different author. Pick one, choose, and live with it.
        </p>
      </section>

      {/* 3 — HOW IT WORKS */}
      <section className={styles.section}>
        <h2 className={h.section}>How it works</h2>
        <ol className={styles.steps}>
          {STEPS.map((s) => (
            <li key={s.num} className={styles.step}>
              <Image src={s.icon} alt={s.title} width={160} height={160} className={styles.stepIcon} />
              <span className={styles.stepTitle}>{s.title}</span>
              <span className={styles.stepText}>{s.text}</span>
            </li>
          ))}
        </ol>
      </section>

      {/* 4 — PLAYER AND AUTHOR */}
      <section className={styles.section}>
        <h2 className={h.section}>Don&apos;t like how it ends?</h2>
        <Link href="/create" className={styles.writeCta}>[ Write your own ]</Link>
      </section>

      {/* 4b — TELEGRAM: computers only (a phone can't scan its own screen).
          The code opens the storytellers' Telegram group. */}
      <section className={`${styles.section} ${styles.phoneSection}`}>
        <div className={styles.phoneBox}>
          <Image
            src="/icons/telegram-icon.webp"
            alt="QR code to join the Wudlands on Telegram"
            width={140}
            height={140}
            className={styles.phoneQr}
          />
          <p className={styles.phoneText}>
            <span className={styles.stepTitle}>Join us on Telegram</span>
            <br />
            Scan with your phone&apos;s camera.
          </p>
        </div>
      </section>

      {/* 5 — FINAL CTA */}
      <section className={styles.finalCta}>
        <h2 className={h.section}>Step into the Wudlands</h2>
        <p className={styles.ledgerLine}>
          Open source and written in the eternal ledger. The Wudlands is built to outlast us all.
        </p>
        {cta}
      </section>
    </div>
  );
}
