"use client";

import h from "@/app/styles/headings.module.css";
import GenreSky from "./GenreSky";
import styles from "./StoryTags.module.css";

// "Story Tags" on the Create page (/create#story-tags, linked from the tutorial, the
// Handbook and the story check), before the Creator Tools: every genre a story may list in
// its $meta_genres (backend/data/story-genres.json, which the submit check reads too; icons
// at /icons/tag-<id>.png). Moved from the end of the Library on 2026-12-23; the same day the
// groups went onto the star map (GenreSky.tsx): each lies in the region its genres send a
// story's star to. Grey (ash): a genre is neither good nor evil, it can be both.

export const STORY_TAGS_ANCHOR = "story-tags";

export default function StoryTags() {
  return (
    <section id={STORY_TAGS_ANCHOR} className={styles.card} aria-labelledby={`${STORY_TAGS_ANCHOR}-title`}>
      <h2 id={`${STORY_TAGS_ANCHOR}-title`} className={`${h.section} ${styles.title}`}>Story Tags</h2>
      <p className={styles.intro}>
        Tell players what kind of tale awaits: add 1 to 5 of these genres to the StoryInit scene, like{" "}
        <span className={styles.code}>{`<<set $meta_genres to ["adventure", "mystery"]>>`}</span>. Each lies in
        its region of the star map, and the first one sends your story&apos;s star there. Tap a tag to see what it
        stands for.
      </p>
      <GenreSky />
    </section>
  );
}
