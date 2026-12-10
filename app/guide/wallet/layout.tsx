import type { Metadata } from "next";
import { pageMetadata } from "../../lib/seo";

// Metadata for the page (a client component, which can't export it itself).
export const metadata: Metadata = pageMetadata({
  title: "Keep your heroes",
  description: "Keep your Wudlands heroes for good with a wallet: Nova Wallet on your phone, Talisman, SubWallet or Polkadot.js on your computer - and how to move a free login into it.",
  path: "/guide/wallet",
});

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
