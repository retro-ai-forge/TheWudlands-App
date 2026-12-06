import Link from "next/link";
import styles from "./Footer.module.css";

// The site footer, quieter than the header. The header slides away while
// scrolling down, so the footer carries the main sections too: a reader at
// the bottom of a long page gets on without scrolling back up.
const SECTIONS = [
  { label: "Home",    href: "/" },
  { label: "Guide",   href: "/guide" },
  { label: "Create",  href: "/create" },
  { label: "Library", href: "/library" },
];

const MORE = [
  { label: "Developers", href: "/dev-section" },
  { label: "Terms",      href: "/gtc" },
];

/** The community's Telegram group (also offered by the help quest). */
export const TELEGRAM_URL = "https://t.me/+GNokB3Y-FllhNjBi";

const EXTERNAL = [
  { label: "Telegram", href: TELEGRAM_URL },
  { label: "GitHub",   href: "https://github.com/retro-ai-forge/TheWudlands-App" },
];

export default function Footer() {
  return (
    <footer className={styles.footer}>
      <nav className={styles.nav} aria-label="Site">
        <div className={styles.row}>
          {SECTIONS.map(({ label, href }) => (
            <Link key={href} href={href} className={styles.link}>
              {label}
            </Link>
          ))}
        </div>
        <div className={styles.row}>
          {MORE.map(({ label, href }) => (
            <Link key={href} href={href} className={`${styles.link} ${styles.quiet}`}>
              {label}
            </Link>
          ))}
          {EXTERNAL.map(({ label, href }) => (
            <a
              key={href}
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className={`${styles.link} ${styles.quiet}`}
            >
              {label}
            </a>
          ))}
        </div>
      </nav>
      <p className={styles.copy}>&copy; {new Date().getFullYear()} The Wudlands</p>
      <p className={`${styles.copy} ${styles.motto}`}>Open source, built to outlast us all.</p>
    </footer>
  );
}
