import Image from "next/image";
import { SOCIAL_LINKS } from "@/app/lib/seo";
import styles from "./page.module.css";

// "Stuck? Ask the storytellers" (strategy paper, Create and Tutorial): the
// Telegram icon, which is itself a QR code of the link (scans from the screen),
// and a plain link. `iconAtEnd` (the tutorial's narrow panel beside the
// editor): the words first, then the icon larger.
export default function HelpCard({ iconAtEnd = false }: { iconAtEnd?: boolean }) {
  const icon = (
    <a href={SOCIAL_LINKS.telegram} target="_blank" rel="noopener noreferrer" className={styles.helpIconLink}>
      <Image
        src="/icons/telegram-icon.webp"
        alt="QR code to join the storytellers on Telegram"
        width={iconAtEnd ? 128 : 72}
        height={iconAtEnd ? 128 : 72}
        className={iconAtEnd ? styles.helpIconLarge : styles.helpIcon}
      />
    </a>
  );
  return (
    <aside className={`${styles.helpCard} ${iconAtEnd ? styles.helpCardStacked : ""}`} aria-label="Help from other writers">
      {!iconAtEnd && icon}
      <div className={styles.helpText}>
        <p className={styles.helpTitle}>Stuck? Ask the storytellers</p>
        <p className={styles.helpLine}>
          Questions about the editor, a rule or an idea: other writers help on{" "}
          <a href={SOCIAL_LINKS.telegram} target="_blank" rel="noopener noreferrer" className={styles.inlineLink}>Telegram</a>.
        </p>
      </div>
      {iconAtEnd && icon}
    </aside>
  );
}
