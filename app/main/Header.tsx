"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import styles from "./Header.module.css";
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
  const { account: connectedAccount, isConnecting, connectError, verified, connect, disconnect, logout, isKeyAccount, openKeyPopup } =
    useWallet();
  const { hidden } = useHeaderVisibility();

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

  const handleButtonClick = () => {
    if (isConnecting) return;
    if (connectedAccount) {
      // A key account's button opens "Your key" (with Sign out there): signing
      // out removes the key from this device, so it is never one tap away.
      if (verified && isKeyAccount) openKeyPopup("show");
      else if (verified) logout();
      else disconnect();
    } else {
      // Increment the key so the effect re-runs even if connectError is the same.
      setConnectAttemptKey(k => k + 1);
      connect();
    }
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

      {/* Wallet connect button — pinned to top-right corner */}
      <div className={styles.walletArea}>
        <button
          className={`${styles.walletButton} ${
            connectedAccount
              ? verified ? styles.walletButtonVerified : styles.walletButtonConnected
              : ""
          } ${showConnectError && !connectedAccount && !isConnecting ? styles.walletButtonError : ""}`}
          onClick={handleButtonClick}
          disabled={isConnecting}
          title={
            connectedAccount
              ? verified
                ? isKeyAccount ? "Key account — show my key" : "Verified — click to disconnect"
                : "Click to disconnect"
              : "Connect wallet"
          }
        >
          {connectedAccount ? (
            verified ? (
              <><span className={styles.verifiedDot} /> {isKeyAccount ? "Key" : shortenAddress(connectedAccount.address)}</>
            ) : (
              shortenAddress(connectedAccount.address)
            )
          ) : isConnecting ? "Connecting…" : showConnectError ? connectError : "Connect"}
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
