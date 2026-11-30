import type { Metadata } from "next";
import { pageMetadata } from "../lib/seo";

// Metadata for the page (a client component, which can't export it itself).
export const metadata: Metadata = pageMetadata({
  title: "Make Them Remember: Write Dark Fantasy",
  description: "Write interactive dark fantasy for adult players: stories that change the characters who live them, and 80% of what players pay goes to you. How submission, revenue share and artwork work.",
  path: "/create",
});

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
