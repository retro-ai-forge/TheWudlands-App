import type { Metadata } from "next";
import { pageMetadata } from "../../lib/seo";
import Link from "next/link";
import { PageVersionTag } from "../../main/PageVersionTag";
import styles from "./page.module.css";
import h from "@/app/styles/headings.module.css";
import TutorialWorkspace from "./TutorialWorkspace";

export const metadata: Metadata = pageMetadata({
  title: "Story Editor Tutorial",
  description: "Learn the Wudlands story editor step by step: short quests that light a star in your sky.",
  path: "/create/tutorial",
});

// The quest page: the quests beside the story editor (TutorialWorkspace, words in
// easyPeasy.tsx and storyteller.tsx, one file per set). The Handbook that followed the quests moved to Creator Tools
// (app/create/tools/Handbook.tsx, decided 2026-12-10).
export default function Tutorial() {
  // The intro's picture, on the readable page (phones, search engines).
  const banner = (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src="/images/tutorial/groupline.jpg"
      alt="A party of adventurers setting out on the road"
      className={styles.banner}
    />
  );

  const intro = (
    <>
        <h1 className={h.pageTitle}>Story Editor Tutorial</h1>

        <p className={styles.intro}>
          Learn the Wudlands story editor step by step, in short quests. Each
          quest you finish lights a star of the constellation - and one in
          your own sky. The full rules, from your first scene to submitting a
          finished story, are in the Handbook in{" "}
          <Link href="/create/tools#handbook" className={styles.inlineLink}>Creator Tools</Link>.
        </p>

        {banner}
    </>
  );

  return (
    <div className={styles.page}>
      <TutorialWorkspace intro={intro} />
      <PageVersionTag />
    </div>
  );
}
