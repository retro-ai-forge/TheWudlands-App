import type { Metadata } from "next";
import { pageMetadata } from "../lib/seo";

// Metadata for the page (a client component, which can't export it itself).
export const metadata: Metadata = pageMetadata({
  title: "Library",
  description: "Every story of The Wudlands: live stories on the shelf by genre, and new ones at the press - in their days of grace or before the reviewers.",
  path: "/library",
});

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
