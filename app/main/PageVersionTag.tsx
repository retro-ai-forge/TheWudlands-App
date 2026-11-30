"use client";

import { APP_VERSION } from "./appVersion";
import { useWallet } from "./WalletProvider";
import { useShownWhileScrolling } from "./useShownWhileScrolling";
import styles from "./PageVersionTag.module.css";

// The version on a website page for a logged-in player. Logged out, the
// layout's VersionBadge shows it in the same place, so this one stays away.
export function PageVersionTag() {
  const { verified } = useWallet();
  const shown = useShownWhileScrolling(verified);
  if (!verified) return null;
  return <div className={`${styles.tag} ${shown ? "" : styles.hidden}`}>{APP_VERSION}</div>;
}
