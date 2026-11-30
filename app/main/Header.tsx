"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import styles from "./Header.module.css";
import { plaqueFont } from "@/app/lib/plaqueFont";
import { useWallet } from "./WalletProvider";
import { useHeaderVisibility } from "./HeaderVisibilityProvider";

// Four links, one job each (strategy paper, "New site map"). `also` lists
// other pages a link stands for, when they live outside its own address.
const NAV = [
  { label: "Play",    href: "/",        also: [] },
  { label: "Guide",   href: "/guide",   also: [] },
  { label: "Create",  href: "/create",  also: [] },
  { label: "Library", href: "/library", also: [] },
];

function isActive(pathname: string | null, href: string, also: string[]): boolean {
  if (!pathname) return false;
  if (href === "/") return pathname === "/";
  return [href, ...also].some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

function shortenAddress(address: string): string {
  if (!address || address.length < 6) return address;
  return `${address.slice(0, 3)}..${address.slice(-3)}`;
}

export default function Header() {
  const pathname = usePathname();
  const navRef = useRef<HTMLElement>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  // Scrolled out of view (slid up) while the page scrolls down; back in on the
  // way up and at the top. No fading.
  const [tucked, setTucked] = useState(false);
  const [showConnectError, setShowConnectError] = useState(false);
  const [connectAttemptKey, setConnectAttemptKey] = useState(0);
  const lastScrollY = useRef(0);
  const menuOpenRef = useRef(false);
  const { account: connectedAccount, isConnecting, isSigning, connectError, verified, logIn, logout, isKeyAccount, openKeyPopup } =
    useWallet();
  const loggedIn = verified && connectedAccount !== null;
  // Logged in, the button slides into the right edge after 3 s, leaving its
  // green diamond. Only a click on what is left brings it back for another 3 s
  // (it never logs out from there) - not scrolling, unlike the version tag. A
  // pointer resting on the full button keeps it out.
  const [showAgain, setShowAgain] = useState(0);
  const [held, setHeld] = useState(false);
  const [shownByTime, setShownByTime] = useState(true);
  useEffect(() => {
    if (!loggedIn) return;
    setShownByTime(true);
    const timer = setTimeout(() => setShownByTime(false), 3000);
    return () => clearTimeout(timer);
  }, [loggedIn, showAgain]);
  const walletTucked = loggedIn && !shownByTime && !held;
  // The wallet refused or the signature wasn't accepted: said for 2 seconds.
  const [loginFailed, setLoginFailed] = useState(false);

  useEffect(() => {
    if (!loginFailed) return;
    const timer = setTimeout(() => setLoginFailed(false), 2000);
    return () => clearTimeout(timer);
  }, [loginFailed]);
  const { hidden } = useHeaderVisibility();
  const errorText = loggedIn || isConnecting
    ? null
    : showConnectError ? connectError : loginFailed ? "Log in failed" : null;

  // Auto-dismiss the connect error hint after 2 seconds.
  // Depend on connectAttemptKey so the effect re-triggers on each new attempt.
  useEffect(() => {
    if (connectError) {
      setShowConnectError(true);
      const timer = setTimeout(() => setShowConnectError(false), 2000);
      return () => clearTimeout(timer);
    } else {
      setShowConnectError(false);
    }
  }, [connectError, connectAttemptKey]);

  // Keep ref in sync; an open menu keeps the header in view.
  useEffect(() => {
    menuOpenRef.current = menuOpen;
    if (menuOpen) setTucked(false);
  }, [menuOpen]);

  useEffect(() => {
    lastScrollY.current = window.scrollY;

    const handleScroll = () => {
      const currentY = window.scrollY;
      const delta = currentY - lastScrollY.current;
      if (Math.abs(delta) < 5) return;
      if (currentY <= 0) {
        setTucked(false);
      } else if (delta > 0) {
        // Scrolling down: slide out, unless the menu is open.
        if (!menuOpenRef.current) setTucked(true);
      } else {
        // Scrolling up: slide back in.
        setTucked(false);
      }
      lastScrollY.current = currentY;
    };

    window.addEventListener("scroll", handleScroll, { passive: true });
    return () => window.removeEventListener("scroll", handleScroll);
  }, []);

  // Close menu on navigation.
  useEffect(() => {
    setMenuOpen(false);
    const nav = navRef.current;
    if (!nav) return;
    const active = nav.querySelector(`.${styles.linkActive}`) as HTMLElement | null;
    // Keep the active link in view inside the menu when the menu scrolls
    // sideways - by scrolling the menu only. scrollIntoView on a link in this
    // sticky header also scrolled the page back to the top, which broke every
    // jump to a #section after a link click.
    if (active && nav.scrollWidth > nav.clientWidth) {
      const offset = active.getBoundingClientRect().left - nav.getBoundingClientRect().left;
      nav.scrollTo({ left: nav.scrollLeft + offset - (nav.clientWidth - active.offsetWidth) / 2, behavior: "smooth" });
    }
  }, [pathname]);

  // Log in / log out, the same login as the front page's plaque (WalletProvider.logIn).
  const handleButtonClick = () => {
    if (isConnecting || isSigning) return;
    if (walletTucked) {
      setShowAgain(k => k + 1);
      return;
    }
    if (loggedIn) {
      // A key account's button opens "Your key" (with Log out there): logging
      // out removes the key from this device, so it is never one tap away.
      if (isKeyAccount) openKeyPopup("show");
      else logout();
      return;
    }
    // Increment the key so the effect re-runs even if connectError is the same.
    setConnectAttemptKey(k => k + 1);
    setLoginFailed(false);
    logIn().catch(() => setLoginFailed(true));
  };

  // Left half of header → toggle menu. Right half → wallet action.
  // Real interactive elements (nav links, wallet button) handle themselves.
  const handleHeaderClick = (e: React.MouseEvent<HTMLElement>) => {
    if ((e.target as HTMLElement).closest("a, button")) return;
    const rect = e.currentTarget.getBoundingClientRect();
    if (e.clientX < rect.left + rect.width / 2) {
      setMenuOpen(o => !o);
    } else {
      setMenuOpen(false);
      handleButtonClick();
    }
  };

  const currentPage = NAV.find(({ href, also }) => isActive(pathname, href, also));
  const currentLabel = currentPage?.label ?? "The Wudlands";

  return (
    <>
    {menuOpen && (
      <div className={styles.menuBackdrop} onClick={() => setMenuOpen(false)} />
    )}
    <header
      className={`${styles.header} ${hidden ? styles.headerHidden : tucked ? styles.headerTucked : ""}`}
      onClick={hidden ? undefined : handleHeaderClick}
    >

      {/* Desktop nav — hidden below 1000px */}
      <nav ref={navRef} className={styles.nav}>
        {NAV.map(({ label, href, also }) => {
          const active = isActive(pathname, href, also);
          return (
            <Link
              key={href}
              href={href}
              className={`${styles.link} ${active ? styles.linkActive : ""}`}
            >
              {label}
            </Link>
          );
        })}
      </nav>

      {/* Mobile hamburger icon — hidden above 1000px; clicking anywhere on the
          left half of the header also toggles the menu via handleHeaderClick */}
      <button
        className={styles.hamburger}
        onClick={() => setMenuOpen(o => !o)}
        aria-label="Toggle navigation"
        aria-expanded={menuOpen}
      >
        {menuOpen ? "✕" : "☰"}
      </button>

      {/* Mobile current page title — hidden above 1000px */}
      <span className={styles.mobilePageTitle}>{currentLabel}</span>

      {/* Log in / log out — pinned to the top-right corner. Logged in it shows
          which account: the short wallet address, or "Key account". */}
      <div className={styles.walletArea}>
        <button
          className={`${styles.walletButton} ${styles.walletButtonPlaque} ${plaqueFont} ${
            errorText ? styles.walletButtonError : ""
          } ${walletTucked ? styles.walletButtonTucked : ""}`}
          onClick={handleButtonClick}
          // Keeps the full button out while a pointer rests on it (not when it
          // only passes over the diamond: that click must not log out).
          onMouseMove={() => { if (!walletTucked && !held) setHeld(true); }}
          onMouseLeave={() => {
            if (!held) return;
            setHeld(false);
            setShowAgain(k => k + 1);
          }}
          // Reached by the keyboard: out at once, so Enter never logs out unseen.
          onFocus={(e) => { if (walletTucked && e.currentTarget.matches(":focus-visible")) setShowAgain(k => k + 1); }}
          disabled={isConnecting || isSigning}
          title={
            walletTucked
              ? "Show my account"
              : loggedIn
              ? isKeyAccount ? "Key account: show my key, or log out" : "Log out"
              : "Log in"
          }
          aria-label={
            walletTucked
              ? "Show my account"
              : loggedIn
              ? isKeyAccount ? "Key account: show my key, or log out" : `Log out of ${shortenAddress(connectedAccount.address)}`
              : undefined
          }
        >
          <span className={`${styles.statusGem} ${loggedIn ? styles.statusGemOn : ""}`} aria-hidden="true" />
          {isConnecting ? "Connecting…" : isSigning ? "Signing…" : errorText ? errorText : loggedIn ? (
            <>
              {/* Both words in one cell, the resting one the wider (it sets the
                  width, so no empty room beside it); a mouse over it shows what a
                  click does, and the button keeps its width. */}
              <span className={styles.swap}>
                <span className={`${styles.swapRest} ${isKeyAccount ? "" : styles.walletAddress}`}>
                  {isKeyAccount ? "Key account" : shortenAddress(connectedAccount.address)}
                </span>
                <span className={styles.swapHover}>{isKeyAccount ? "Your key" : "Log out"}</span>
              </span>
            </>
          ) : "Log in"}
        </button>
      </div>

      {/* Mobile dropdown — full-width second row, hidden above 1000px */}
      {menuOpen && (
        <nav className={styles.mobileMenu}>
          {NAV.map(({ label, href, also }) => {
            const active = isActive(pathname, href, also);
            return (
              <Link
                key={href}
                href={href}
                className={`${styles.mobileMenuLink} ${active ? styles.mobileMenuLinkActive : ""}`}
                onClick={() => setMenuOpen(false)}
              >
                {label}
              </Link>
            );
          })}
        </nav>
      )}

    </header>
    </>
  );
}
