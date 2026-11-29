import type { Metadata } from "next";
import { pageMetadata } from "../lib/seo";

// Metadata for the page (a client component, which can't export it itself).
export const metadata: Metadata = pageMetadata({
  title: "Library",
  description: "The stories of The Wudlands on their way to the shelf: submissions in their days of grace, before the reviewers, and returned.",
  path: "/library",
  // Kept out of search results while it only lists submissions (some returned,
  // with the reason); the shelf of live stories will change that.
  noIndex: true,
});

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
