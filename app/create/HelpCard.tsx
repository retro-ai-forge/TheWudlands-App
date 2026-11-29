import Image from "next/image";
import { SOCIAL_LINKS } from "@/app/lib/seo";
import styles from "./page.module.css";

// "Stuck? Ask the storytellers" (strategy paper, Create and Tutorial): the
// Telegram icon as on the developer page, a plain link, and the QR code only on
// a computer - a phone can't scan its own screen. The code sits on light grey,
// dark squares on light, so phones read it.
export default function HelpCard() {
  return (
    <aside className={styles.helpCard} aria-label="Help from other writers">
      <a href={SOCIAL_LINKS.telegram} target="_blank" rel="noopener noreferrer" className={styles.helpIconLink}>
        <Image src="/icons/telegram-icon.webp" alt="" width={72} height={72} className={styles.helpIcon} />
      </a>
      <div className={styles.helpText}>
        <p className={styles.helpTitle}>Stuck? Ask the storytellers</p>
        <p className={styles.helpLine}>
          Questions about the editor, a rule or an idea: other writers help on{" "}
          <a href={SOCIAL_LINKS.telegram} target="_blank" rel="noopener noreferrer" className={styles.inlineLink}>Telegram</a>.
        </p>
      </div>
      <a href={SOCIAL_LINKS.telegram} target="_blank" rel="noopener noreferrer" className={styles.helpQrLink}>
        {/* Made from SOCIAL_LINKS.telegram; served as is, so the code stays sharp. */}
        <Image
          src="/images/create/telegram-qr.png"
          width={148}
          height={148}
          alt="QR code to join the storytellers on Telegram"
          className={styles.helpQr}
          unoptimized
        />
      </a>
    </aside>
  );
}
