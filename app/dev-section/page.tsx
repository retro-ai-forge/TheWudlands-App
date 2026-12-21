import type { Metadata } from "next";
import { pageMetadata } from "../lib/seo";
import styles from "./page.module.css";
import h from "@/app/styles/headings.module.css";
import { APP_VERSION } from "../main/appVersion";
import Embers from "@/app/main/embers/Embers";

export const metadata: Metadata = pageMetadata({
  title: "Developers",
  description: "The Wudlands is open source: technical docs, GitHub, Telegram and the development roadmap.",
  path: "/dev-section",
});

// The latest updates, newest first (moved here from the soul slots screen, 2026-12-17).
// Add a line with each update worth telling; keep only the last few.
const NEWS: { date: string; text: string }[] = [
  { date: "2026-12-21", text: "Beta 2.0 is here" },
  { date: "2026-12-21", text: "Reviewers can help with a story during its 7 days of grace; its author loads their version or keeps their own" },
  { date: "2026-12-19", text: "Play test added: authors and reviewers play a submitted story on our server and see the real screen of play" },
  { date: "2026-12-03", text: "Sky of Souls added" },
];

/** "3 December 2026", the same on the server and in every time zone. */
function newsDay(date: string): string {
  return new Date(`${date}T12:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
}

type Status = "done" | "now" | "next";

const STATUS_MARK: Record<Status, string> = { done: "✓", now: "◐", next: "▸" };
const STATUS_LABEL: Record<Status, string> = { done: "Done", now: "In progress", next: "Planned" };

// The roadmap. Beta 1.0 and 2.0 are out, the site runs 2.0 (the version now:
// APP_VERSION in app/main/appVersion.ts), the releases are planned. What a
// released beta still lacks stays in its list. Keep each item's status true to
// what players can use today.
const PHASES: { name: string; when: string; current?: boolean; warning?: string; items: [Status, string][] }[] = [
  {
    name: "Beta 1.0",
    when: "Released August 2026",
    items: [
      ["done", "Wallet login"],
      ["done", "Character creation"],
      ["done", "Starter blueprints"],
      ["done", "Crafting system"],
      ["done", "XP for crafting"],
      ["done", "Data storage"],
      ["done", "Gathering feedback"],
      ["now", "Rewards for participation"],
      ["now", "Single-player adventures - limited content"],
      ["done", "Free to play"],
    ],
  },
  {
    name: "Beta 2.0",
    when: "Released December 2026 - now " + APP_VERSION,
    current: true,
    warning: "Major upgrades during the beta may reset progress.",
    items: [
      ["done", "Integrated story editor"],
      ["done", "Tutorial for creators"],
      ["done", "Submit stories & review"],
      ["done", "Play test for authors & reviewers"],
      ["done", "Sky of Souls - star map"],
      ["done", "Free login - play without a wallet"],
      ["done", "Equip items"],
      ["done", "Carrying capacity"],
      ["done", "Companions - pets, mounts"],
      ["next", "Foraging inside adventures"],
      ["done", "Food and healing"],
      ["done", "Item wear and condition"],
      ["done", "Salvage worn-out items"],
      ["done", "Trade market - barter between players"],
      ["now", "Your Legend - shown, stories will change it"],
      ["now", "First submitted stories go live"],
      ["now", "Weapon and armor stats"],
      ["next", "Soul Attunement - bind runes"],
      ["done", "Free to play"],
    ],
  },
  {
    name: "Release 1.0",
    when: "Planned February 2027",
    items: [
      ["next", "DOT / WUD token payments"],
      ["next", "Adventure entry fees"],
      ["next", "Revenue share for writers"],
      ["next", "On-chain character progression"],
      ["next", "Persistent wallet integration"],
      ["next", "Character classes through stories"],
      ["next", "Adventure statistics and ranking"],
      ["next", "Adventure group mode"],
    ],
  },
  {
    name: "Release 2.0",
    when: "Planned end of 2027",
    items: [
      ["next", "Adventure multiplayer"],
      ["next", "The Wudlands NFT"],
      ["next", "WUD Universe show corner"],
      ["next", "Market for Wudlands items (NFT)"],
      ["next", "Party member rentals"],
      ["next", "Wudlands mobile app"],
    ],
  },
];

export default function DevSection() {
  return (
    <div className={`${styles.page} ${styles.sidesPage}`}>
      <Embers />
      <section className={styles.guidelines}>
        <h1 className={h.pageTitle}>Developers</h1>

        <p className={styles.body}>
          The Wudlands is open source. Full technical docs live in the{" "}
          <a
            href="https://github.com/retro-ai-forge/TheWudlands-App#readme"
            target="_blank"
            rel="noopener noreferrer"
            className={styles.link}
          >
            GitHub README
          </a>.
        </p>

        <p className={styles.body}>
          Connect with us and explore the project on our community platforms:
        </p>

        <div className={styles.socialLinks}>
          <div className={styles.socialItem}>
            <div className={styles.socialLabel}>The Wudlands repo</div>
            <a href="https://github.com/retro-ai-forge/TheWudlands-App" target="_blank" rel="noopener noreferrer">
              <img src="/icons/github-icon.webp" alt="GitHub" className={styles.socialIcon} />
            </a>
          </div>
          <div className={styles.socialItem}>
            <div className={styles.socialLabel}>TG FAQ channel</div>
            <a href="https://t.me/+GNokB3Y-FllhNjBi" target="_blank" rel="noopener noreferrer">
              <img src="/icons/telegram-icon.webp" alt="Telegram" className={styles.socialIcon} />
            </a>
          </div>
        </div>

        <div id="news" className={styles.newsSection}>
          <h2 className={h.section}>Latest updates</h2>
          <ul className={styles.newsList}>
            {NEWS.map((n) => (
              <li key={n.date + n.text}>
                <time dateTime={n.date} className={styles.newsDate}>{newsDay(n.date)}</time> {n.text}
              </li>
            ))}
          </ul>
        </div>

        <div id="roadmap" className={styles.roadmapSection}>
          <h2 className={h.section}>Development Roadmap</h2>
          <p className={styles.roadmapKey}>
            <span className={styles.done}>✓</span> done · <span className={styles.now}>◐</span> in progress ·{" "}
            <span className={styles.next}>▸</span> planned
          </p>

          <div className={styles.timelineContainer}>
            <div className={styles.timelineLine}></div>

            <div className={styles.roadmapPhases}>
              {PHASES.map((phase) => (
                <div key={phase.name} className={`${styles.roadmapPhase} ${phase.current ? styles.phaseCurrent : ""}`}>
                  <div className={styles.phaseName}>{phase.name}</div>
                  <div className={styles.phaseWhen}>{phase.when}</div>
                  {phase.warning && <p className={styles.phaseWarning}>{phase.warning}</p>}
                  <ul className={styles.phaseDetails}>
                    {phase.items.map(([status, text]) => (
                      <li key={text} className={styles[status]}>
                        <span className={styles.mark} aria-label={STATUS_LABEL[status]}>{STATUS_MARK[status]}</span>
                        <span className={styles.itemText}>{text}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </div>
        </div>

      </section>
    </div>
  );
}
