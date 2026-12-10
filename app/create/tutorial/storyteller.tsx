import styles from "./page.module.css";
import type { TutorialText } from "./easyPeasy";

// The words of the Storyteller tutorials (Set 2, from Quest 9), per tutorial
// and step id, as in easyPeasy.tsx: backend/data/tutorials.json holds the ids,
// titles and checks; `body` never repeats the step's title.

const code = (text: string) => <span className={styles.code}>{text}</span>;

const away = (href: string, text: string) => (
  <a className={styles.inlineLink} href={href} target="_blank" rel="noopener noreferrer">
    {text}
  </a>
);

export const STORYTELLER: Record<string, TutorialText> = {
  pictures: {
    intro: (
      <>A picture says at a glance what a page of words can&apos;t. Bring your own into the story - and let players click them.</>
    ),
    steps: {
      upload: {
        body: (
          <>
            <p className={styles.body}>
              Any story of yours will do - the one from Merging is fine. Open it, double-click a scene and click{" "}
              <strong>Images</strong> in its window: the story&apos;s Images list. Click <strong>Upload image</strong>{" "}
              and pick a picture from your computer (.jpg, .png or .webp).
            </p>
            <p className={styles.body}>
              The editor makes it 600 px wide and small enough to load fast on a phone, so pictures of at least
              600 × 340 px stay sharp. Sizes and styles that suit the Wudlands are in{" "}
              {away("/create/tools?section=images", "Creator Tools")}. Every story has its own Images list: a picture
              uploaded here belongs to this story only.
            </p>
            <p className={styles.body}>Press <strong>[Quest check]</strong>.</p>
          </>
        ),
      },
      "show-picture": {
        body: (
          <>
            <p className={styles.body}>
              In the Images list, click your picture&apos;s name: that copies it as{" "}
              {code("[img[yourpicture.webp]]")}. Open <strong>Start</strong> and paste it at the top, above the words.
            </p>
            <p className={styles.body}>
              The scene window now shows the picture above the text. <strong>Build &gt; Test</strong> shows it as
              players see it: across the whole width, the words below.
            </p>
            <p className={styles.body}>Press <strong>[Quest check]</strong>.</p>
          </>
        ),
      },
      card: {
        body: (
          <>
            <p className={styles.body}>
              Look at <strong>Start</strong>&apos;s card on the map: it shows the scene&apos;s first picture, so you
              find your picture scenes at a glance. A Small card has no room for it - the picture pushes the name and
              the first words out.
            </p>
            <p className={styles.body}>
              Open <strong>Start</strong>, click <strong>Size</strong> and choose <strong>Tall</strong> (the size new
              scenes get), or <strong>Large</strong> for a bigger picture. Then press <strong>[Quest check]</strong>.
            </p>
          </>
        ),
      },
      "picture-link": {
        body: (
          <>
            <p className={styles.body}>
              A picture can be a way on too. Add a scene called <strong>Gate</strong> with a sentence in it (
              <strong>Passage &gt; + New</strong>, then Rename). In <strong>Start</strong> write the picture, then the
              scene it leads to in brackets of its own:
            </p>
            <p className={styles.body}>{code("[img[yourpicture.webp][Gate]]")}</p>
            <p className={styles.body}>
              Turn the picture from the last step into the link, or upload a second one. Twine reads only{" "}
              {code("[[links]]")}: for a picture link it draws no arrow on the map and makes no scene, so keep track
              of it yourself. Test it - click the picture.
            </p>
            <p className={styles.body}>Press <strong>[Quest check]</strong>.</p>
          </>
        ),
      },
      cover: {
        body: (
          <>
            <p className={styles.body}>
              The Library shows every story by its cover: the one picture in the scene <strong>StoryInit</strong>.
              Players never see StoryInit itself - it sets the story up before <strong>Start</strong> - so the
              picture there stands alone.
            </p>
            <p className={styles.body}>
              If your story has no StoryInit yet, add a scene and rename it {code("StoryInit")}. Upload a picture for
              the cover and put it in: {code("[img[yourcover.webp]]")} - one picture, on its own, not a link.
            </p>
            <p className={styles.body}>
              Paint the title onto the cover: the Library writes nothing over it. Upright pictures (3:4 or 2:3) fit
              best; keep about 100 px free at the top and the bottom, where the time left and your wallet address
              stand.
            </p>
            <p className={styles.body}>Press <strong>[Quest check]</strong>.</p>
          </>
        ),
      },
    },
  },
  hotspots: {
    intro: (
      <>Let players touch the picture itself: a door, a path, a face - each a way on.</>
    ),
    steps: {
      "first-area": {
        body: (
          <>
            <p className={styles.body}>
              Open <strong>Gate</strong> from Quest 9 and put a picture at the top, on its own - one with places worth
              clicking. Upload a new one if you like.
            </p>
            <p className={styles.body}>
              Click <strong>Hotspot</strong> in Gate&apos;s window. Drag a box on the picture, then choose where it
              leads: <strong>+ New scene…</strong> makes a scene for it. Click <strong>Edit scene</strong> beside the
              area, rename the new scene - Courtyard, say - and write a line into it.
            </p>
            <p className={styles.body}>
              The editor writes the area into Gate as {code("<<area 0.10 0.20 0.30 0.40 [[Courtyard]]>>")}: left,
              top, width and height, as parts of the picture - 0.50 is halfway. So the area keeps its place at every
              screen size.
            </p>
            <p className={styles.body}>Press <strong>[Quest check]</strong>.</p>
          </>
        ),
      },
      "two-areas": {
        body: (
          <>
            <p className={styles.body}>
              Draw a second box on another part of the picture, to another new scene, and write into that one too.
              Drag a box to move it, the small square at its corner to change its size.
            </p>
            <p className={styles.body}>
              Keep the boxes apart: where two overlap, a tap opens only one of them.
            </p>
            <p className={styles.body}>Press <strong>[Quest check]</strong>.</p>
          </>
        ),
      },
      outlines: {
        body: (
          <>
            <p className={styles.body}>
              Players see only the picture: the areas are invisible, but they can be clicked. To see them yourself,
              switch on <strong>Debug</strong> in Gate&apos;s window and click <strong>Run here</strong>: each area
              has a light outline. Click one.
            </p>
            <p className={styles.body}>Switch Debug off again, then press <strong>[Finish]</strong>.</p>
          </>
        ),
      },
      phone: {
        body: (
          <>
            <p className={styles.body}>
              A picture with areas always fills the scene&apos;s width, and the areas stay on the same parts of it at
              every size. Look at Gate at phone width, as in Playtesting: the browser&apos;s device toolbar (F12),
              or the Run here tab dragged into a narrow window.
            </p>
            <p className={styles.body}>
              A finger is bigger than a mouse pointer: an area that is easy to click may be hard to tap. Make yours
              big enough for a thumb, then press <strong>[Finish]</strong>.
            </p>
          </>
        ),
      },
    },
  },
};
