import type { Metadata } from "next";
import { SITE_NAME } from "@/app/lib/seo";
import TaleClient from "../../../TaleClient";

// A submitted tale played on the server by its storyteller or a reviewer, with
// its test party (ARCHITECTURE.md "Test runs"). Behind a login and kept out of
// search results.
export const metadata: Metadata = {
  title: { absolute: `Test run | ${SITE_NAME}` },
  description: "A submitted tale played on the server with its test party.",
  robots: { index: false, follow: false },
};

function decoded(part: string): string {
  try {
    return decodeURIComponent(part);
  } catch {
    return part;
  }
}

export default async function TestRunPage({ params }: { params: Promise<{ owner: string; storyId: string }> }) {
  const { owner, storyId } = await params;
  return <TaleClient owner={decoded(owner)} storyId={decoded(storyId)} />;
}
