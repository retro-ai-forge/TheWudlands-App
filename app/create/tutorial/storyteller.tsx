import styles from "./page.module.css";
import { freshStory, type TutorialText } from "./easyPeasy";

// The words of the Storyteller tutorials (Set 2, from Quest 9), per tutorial
// and step id, as in easyPeasy.tsx: backend/data/tutorials.json holds the ids,
// titles and checks; `body` never repeats the step's title.

const code = (text: string) => <span className={styles.code}>{text}</span>;
// A button or menu item to press, in a small frame (styles.btn).
const btn = (text: string) => <span className={styles.btn}>{text}</span>;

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
            {freshStory("Write a sentence into it.")}
            <p className={styles.body}>
              Click {btn("Images")} in Start&apos;s window: the story&apos;s Images list. Click {btn("Upload image")}{" "}
              and pick a picture from your computer (.jpg, .png or .webp).
            </p>
            <p className={styles.body}>
              The editor makes it 600 px wide and small enough to load fast on a phone, so pictures of at least
              600 × 340 px stay sharp. Sizes and styles that suit the Wudlands are in{" "}
              {away("/create/tools?section=images", "Creator Tools")}. Every story has its own Images list: a picture
              uploaded here belongs to this story only.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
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
              The scene window now shows the picture above the text. <span className={styles.menu}>{btn("Build")} › {btn("Test")}</span> shows it as
              players see it: across the whole width, the words below.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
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
              Open <strong>Start</strong>, click {btn("Size")} and choose {btn("Tall")} (the size new
              scenes get), or {btn("Large")} for a bigger picture. Then press {btn("Quest check")}.
            </p>
          </>
        ),
      },
      "picture-link": {
        body: (
          <>
            <p className={styles.body}>
              A picture can be a way on too. Add a scene called <strong>Gate</strong> with a sentence in it (
              <span className={styles.menu}>{btn("Passage")} › {btn("+ New")}</span>, then Rename). In <strong>Start</strong> write the picture, then the
              scene it leads to in brackets of its own:
            </p>
            <p className={styles.body}>{code("[img[yourpicture.webp][Gate]]")}</p>
            <p className={styles.body}>
              Turn the picture from the last step into the link, or upload a second one. Twine reads only{" "}
              {code("[[links]]")}: for a picture link it draws no arrow on the map and makes no scene, so keep track
              of it yourself. Test it - click the picture.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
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
            <p className={styles.body}>Press {btn("Quest check")}.</p>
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
            {freshStory(<>Write a sentence and {code("[[Gate]]")} into it: Twine makes the scene.</>)}
            <p className={styles.body}>
              Open <strong>Gate</strong> and put a picture at the top, on its own - one with places worth clicking.
              This story&apos;s Images list is still empty: upload it there first, as in Quest 9.
            </p>
            <p className={styles.body}>
              Click {btn("Hotspot")} in Gate&apos;s window. Drag a box on the picture, then choose where it
              leads: {btn("+ New scene…")} makes a scene for it. Click {btn("Edit scene")} beside the
              area, rename the new scene - Courtyard, say - and write a line into it.
            </p>
            <p className={styles.body}>
              The editor writes the area into Gate as {code("<<area 0.10 0.20 0.30 0.40 [[Courtyard]]>>")}: left,
              top, width and height, as parts of the picture - 0.50 is halfway. So the area keeps its place at every
              screen size.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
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
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      outlines: {
        body: (
          <>
            <p className={styles.body}>
              Players see only the picture: the areas are invisible, but they can be clicked. To see them yourself,
              switch on {btn("Debug")} in Gate&apos;s window and click {btn("Run here")}: each area
              has a light outline. Click one.
            </p>
            <p className={styles.body}>Switch {btn("Debug")} off again, then press {btn("Finish")}.</p>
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
              big enough for a thumb, then press {btn("Finish")}.
            </p>
          </>
        ),
      },
    },
  },
  "story-tab": {
    intro: (
      <>Inside a story the Story tab holds what belongs to the whole story: its look, its numbers, and a few things to leave alone.</>
    ),
    steps: {
      "own-look": {
        body: (
          <>
            {freshStory("Write a sentence into it.")}
            <p className={styles.body}>
              Every scene starts with the platform&apos;s look: pictures across the whole width, the text 20 px in
              from both edges. Make it your story&apos;s own: click <span className={styles.menu}>{btn("Story")} › {btn("Stylesheet")}</span> and write
            </p>
            <p className={styles.body}>{code(".passage { color: #e8d9b0; font-family: Georgia, serif; }")}</p>
            <p className={styles.body}>
              {code(".passage")} is the scene: its colour, its font, its background. Test it to see the change. The
              text&apos;s size and how far it sits from the edges come in the next quest, Text and Width.
            </p>
            <p className={styles.body}>
              Fonts and pictures from the web are refused: {code("url(...)")}, {code("@import")} and{" "}
              {code("@font-face")} would load something from outside the story. Fonts every device has, such as
              Georgia or serif, always work.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      "side-by-side": {
        body: (
          <>
            <p className={styles.body}>
              Pictures stand one under the other. To show two side by side, put them in one element with a class of
              your own - in a scene with two pictures from its Images list (or one twice):
            </p>
            <p className={styles.body}>{code('<div class="row">[img[left.webp]][img[right.webp]]</div>')}</p>
            <p className={styles.body}>and in the Story Stylesheet:</p>
            <p className={styles.body}>{code(".row { display: flex; gap: 8px; } .row img { width: 50%; margin: 0; }")}</p>
            <p className={styles.body}>
              Style your own classes, never the platform&apos;s parts of the page ({code(".wud-...")} and the like):
              the check refuses those.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      "glowing-areas": {
        body: (
          <>
            <p className={styles.body}>
              A tale can be told in pictures alone: a comic where the reader decides, each choice a spot to touch
              on the panel, hardly a word needed. The{" "}
              {away("https://vanrydergames.com/collections/gna", "Graphic Novel Adventures")} books are made that
              way - look there for ideas.
            </p>
            <p className={styles.body}>
              But the areas of Quest 10 are invisible: players find them only by touching the picture. Give one a
              glow that calls to be touched.
            </p>
            <p className={styles.body}>
              Make a scene with one of this story&apos;s pictures on its own at the top - Gate, say - and draw an
              area on it to a new scene with a line in it, as in Quest 10. In the {btn("Hotspot")} window, type{" "}
              {code("glow")} into the class field beside the area. The editor writes it after the link:
            </p>
            <p className={styles.body}>{code('<<area 0.10 0.20 0.30 0.40 [[Courtyard]] "glow">>')}</p>
            <p className={styles.body}>and in the Story Stylesheet:</p>
            <p className={styles.body}>
              {code(".glow { border-radius: 6px; box-shadow: 0 0 8px 2px rgba(255, 225, 150, 0.35); animation: glow 4s ease-in-out infinite; }")}
            </p>
            <p className={styles.body}>
              {code("@keyframes glow { 50% { box-shadow: 0 0 18px 6px rgba(255, 225, 150, 0.6); } }")}
            </p>
            <p className={styles.body}>
              Test it: the area breathes a soft light. The look is yours, its place and size stay the
              platform&apos;s, so the area never slips off its spot. Players who turn motion down in their
              device&apos;s settings see the glow without the pulse.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      details: {
        body: (
          <>
            <p className={styles.body}>
              <span className={styles.menu}>{btn("Story")} › {btn("Details")}</span> counts your story: characters, words, scenes, links - and broken
              links, which lead to a scene that doesn&apos;t exist. A broken link is a dead end for the player, and
              the story check refuses it.
            </p>
            <p className={styles.body}>
              If Details counts any, fix each: make the scene, point the link at one that exists, or remove it. The
              map draws a broken link as a short red line from the card&apos;s lower right corner, ending in a no-entry sign.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      "find-replace": {
        body: (
          <>
            <p className={styles.body}>
              <span className={styles.menu}>{btn("Story")} › {btn("Find and Replace")}</span> searches every scene at once, and the map lights up the
              scenes that match. Find a word you used, say a name: {btn("Replace In All Passages")} changes
              it everywhere. With {btn("Include Passage Names")} it renames scenes too - careful, links are
              text like any other.
            </p>
            <p className={styles.body}>
              <span className={styles.menu}>{btn("Story")} › {btn("Passage Tags")}</span> lists every tag of the story: rename one there and it changes
              on every scene, or give it another colour.
            </p>
            <p className={styles.body}>Try both, then press {btn("Finish")}.</p>
          </>
        ),
      },
      "no-javascript": {
        body: (
          <>
            <p className={styles.body}>
              <span className={styles.menu}>{btn("Story")} › {btn("JavaScript")}</span> is for program code. In the Wudlands it stays empty: the server
              plays your story, and it can&apos;t follow what JavaScript does - a story with JavaScript waits for a
              long review instead of going live. What the platform needs, such as {code("<<area>>")}, it adds
              itself.
            </p>
            <p className={styles.body}>
              Open it and make sure it is empty - even a comment counts. Then press {btn("Quest check")}.
            </p>
          </>
        ),
      },
    },
  },
  "text-width": {
    intro: (
      <>How big the text is, how far from the edges it sits, where its lines break - and a touch of ornament.</>
    ),
    steps: {
      "font-size": {
        body: (
          <>
            {freshStory("Write a few sentences into it.")}
            <p className={styles.body}>
              Click <span className={styles.menu}>{btn("Story")} › {btn("Stylesheet")}</span> and give the scene a
              text size and some room between the lines:
            </p>
            <p className={styles.body}>{code(".passage { font-size: 1.15em; line-height: 1.6; }")}</p>
            <p className={styles.body}>
              {code("em")} counts from the size the player&apos;s browser reads at, so 1.15em is a little bigger on
              every device. Most players read on a phone: test it at phone width, as in Playtesting, before you go
              much smaller.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      flush: {
        body: (
          <>
            <p className={styles.body}>
              The platform sets the text 20 px in from both edges, while pictures reach over it to the edges. That
              inset is a value of your story: {code("--scene-gutter")}, anything from 0 to 48 px. Set it back to
              nothing:
            </p>
            <p className={styles.body}>{code(":root { --scene-gutter: 0px; }")}</p>
            <p className={styles.body}>
              Test it: the text now touches the edges, and the pictures stay as wide as before. A picture with
              clickable areas always fills the whole width.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      "own-inset": {
        body: (
          <>
            <p className={styles.body}>
              With the platform&apos;s inset gone, set your own - where you want it, as much as you want, not only
              up to 48 px. Put a scene&apos;s text in an element with a class of yours:
            </p>
            <p className={styles.body}>{code('<div class="text">The river is wide and slow.</div>')}</p>
            <p className={styles.body}>and give the class room in the Story Stylesheet:</p>
            <p className={styles.body}>{code(".text { padding: 0 24px; }")}</p>
            <p className={styles.body}>
              A letter or a song can have its own class and sit further in than the rest - {code(".letter { padding: 0 48px; font-style: italic; }")}.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      "new-lines": {
        body: (
          <>
            <p className={styles.body}>
              A scene shows its lines as you wrote them: every line break in the scene is a line break on the
              screen, and an empty line leaves an empty line. Within a line, {code("<br>")} breaks it too.
            </p>
            <p className={styles.body}>
              For real paragraphs with space between them, write {code("<p>")} ... {code("</p>")} around each and
              style the gap in the Story Stylesheet: {code(".passage p { margin: 0 0 1em; }")}.
            </p>
            <p className={styles.body}>
              After a picture you need no empty line: a picture is a block of its own. Try line breaks, empty lines
              and {code("<p>")} in a scene and test them, then press {btn("Finish")}.
            </p>
          </>
        ),
      },
      reveal: {
        body: (
          <>
            <p className={styles.body}>
              Some words should wait for a curious reader: an inscription, what lies under the altar cloth. A
              fold-out shows a few words to click, and its text appears at once, in the player&apos;s own browser,
              with no wait for the server:
            </p>
            <p className={styles.body}>
              {code('<details class="reveal"><summary>Examine the altar</summary>Old blood has dried in its grooves.</details>')}
            </p>
            <p className={styles.body}>
              On its own it looks like a fold-out with a small triangle. Three rules in the Story Stylesheet turn it
              into a link that gives way to its text:
            </p>
            <p className={styles.body}>{code(".reveal summary { list-style: none; color: #68d; cursor: pointer; }")}</p>
            <p className={styles.body}>{code(".reveal summary::-webkit-details-marker { display: none; }")}</p>
            <p className={styles.body}>{code(".reveal[open] summary { display: none; }")}</p>
            <p className={styles.body}>
              Leave out the last rule and the words stay: one click opens the text, the next closes it. SugarCube
              writers know this as {code("<<linkreplace>>")}, which the server can&apos;t play - this is the
              Wudlands&apos; way.
            </p>
            <p className={styles.body}>
              What a fold-out holds is in the page before it opens, and anyone can read it there. Keep secrets in
              the next scene, behind a link. Test it, then press {btn("Quest check")}.
            </p>
          </>
        ),
      },
      fancy: {
        body: (
          <>
            <p className={styles.body}>
              Now some ornament. A large first letter, as in old books - in a scene{" "}
              {code('<p class="opening">Long ago, the river ran the other way.</p>')} and in the Story Stylesheet
            </p>
            <p className={styles.body}>
              {code(".opening::first-letter { float: left; font-size: 3em; line-height: 1; margin-right: 6px; }")}
            </p>
            <p className={styles.body}>
              Other touches the check accepts: {code("text-transform: uppercase")} for words in capitals,{" "}
              {code("font-variant: small-caps")}, {code("letter-spacing: 0.1em")}, {code("text-shadow")}. Use one
              of them on {code(".passage")} or on a class of your own that a scene uses.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
    },
  },
  "both-ways": {
    intro: (
      <>Two ways part, two ways go on - and every way leads to both. Four journeys from four scenes, not eight.</>
    ),
    steps: {
      "two-pairs": {
        body: (
          <>
            {freshStory()}
            <p className={styles.body}>
              Give <strong>Start</strong> two choices:
            </p>
            <p className={styles.body}>{code("[[Take the forest path|Forest]] [[Climb the hills|Hills]]")}</p>
            <p className={styles.body}>
              Write a line into each, and give <strong>both</strong> the same two links on:
            </p>
            <p className={styles.body}>{code("[[Wade the ford|Ford]] [[Head for the tower|Tower]]")}</p>
            <p className={styles.body}>
              Write into <strong>Ford</strong> and <strong>Tower</strong> too. On the map the arrows cross: from
              each of the first two scenes to each of the next two. Lay them out in two rows so you can see it.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      "no-copies": {
        body: (
          <>
            <p className={styles.body}>
              A player who reached the ford through the forest should hear about it. You could copy Ford into
              &quot;Ford after the forest&quot; and &quot;Ford after the hills&quot; - and Tower too, four scenes
              for two, eight once the next pair comes. Let a value remember the way instead.
            </p>
            <p className={styles.body}>
              In <strong>Forest</strong> write {code('<<set $path to "forest">>')}, in <strong>Hills</strong>{" "}
              {code('<<set $path to "hills">>')}. Then let <strong>Ford</strong> and <strong>Tower</strong> both
              ask:
            </p>
            <p className={styles.body}>
              {code('<<if $path is "forest">>Pine needles cling to your cloak.<<else>>Your legs ache from the climb.<</if>>')}
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      "four-journeys": {
        body: (
          <>
            <p className={styles.body}>
              Switch on {btn("Debug")}, click <span className={styles.menu}>{btn("Build")} › {btn("Test")}</span> and watch {code("$path")}{" "}
              in the Debug Bar. Take all four journeys - forest to ford, forest to tower, hills to ford, hills to
              tower - and see each scene answer the way you came.
            </p>
            <p className={styles.body}>
              The next pair after this one makes eight journeys from six scenes, with no copy anywhere. Switch Debug
              off again, then press {btn("Finish")}.
            </p>
          </>
        ),
      },
    },
  },
  loops: {
    intro: (
      <>A maze, a guard who paces, a night that comes again: some ways go round - and some never let go.</>
    ),
    steps: {
      ring: {
        body: (
          <>
            {freshStory()}
            <p className={styles.body}>
              Give <strong>Start</strong> a way in:{" "}
              {code("[[Enter the maze|Hall]]")}. Then make a ring of three scenes, each with a line of its own:
            </p>
            <p className={styles.body}>
              {code("[[Go left|Stairs]]")} in <strong>Hall</strong>, {code("[[Go down|Cellar]]")} in{" "}
              <strong>Stairs</strong>, {code("[[Go up|Hall]]")} in <strong>Cellar</strong>.
            </p>
            <p className={styles.body}>
              On the map the arrows go round. Click <span className={styles.menu}>{btn("Build")} › {btn("Test")}</span> and walk it: round and round,
              the same three scenes every time.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      "count-rounds": {
        body: (
          <>
            <p className={styles.body}>
              The story needs to know how often the player came round. A story value ({code("$")}) stays from scene
              to scene; a temporary one ({code("_")}) is forgotten the moment the scene changes, so {code("_rounds")}{" "}
              would be 1 every time.
            </p>
            <p className={styles.body}>
              In <strong>Start</strong>, before the link: {code("<<set $rounds to 0>>")}. In <strong>Hall</strong>:
            </p>
            <p className={styles.body}>
              {code("<<set $rounds += 1>>")}
              <br />
              {code("<<if $rounds gt 1>>Your torch marks are on the wall.<</if>>")}
            </p>
            <p className={styles.body}>
              Or count without a value: {code('visited("Hall")')} says how often Hall was shown, as in{" "}
              {code('<<if visited("Hall") gt 1>>')}.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      "out-or-never": {
        body: (
          <>
            <p className={styles.body}>
              A ring can let players go after a few rounds. In <strong>Cellar</strong>:
            </p>
            <p className={styles.body}>{code("<<if $rounds gte 3>>[[Squeeze through the crack|Daylight]]<</if>>")}</p>
            <p className={styles.body}>
              Or never: an endless corridor, a curse, a night that always comes again can be the story itself. The
              story check doesn&apos;t look for a way out - a ring is yours to write. A player caught for good can always
              leave, but a story that traps its players may be taken from the shelf.
            </p>
            <p className={styles.body}>
              Switch on {btn("Debug")}, Test, and watch {code("$rounds")} go up in the Debug Bar each time
              round. Switch {btn("Debug")} off again, then press {btn("Finish")}.
            </p>
          </>
        ),
      },
    },
  },
  dice: {
    intro: (
      <>The rope may hold, the door may hide gold or a trap. Let chance into your story - and let the danger grow.</>
    ),
    steps: {
      roll: {
        body: (
          <>
            {freshStory()}
            <p className={styles.body}>
              Give <strong>Start</strong> a way to <strong>Bridge</strong>, and write into
              Bridge, with a way on:
            </p>
            <p className={styles.body}>
              {code("<<set $roll to random(1, 6)>>You roll $roll.")}
              <br />
              {code("<<if $roll gte 4>>The rope holds.<<else>>A plank snaps under you.<</if>>")}
            </p>
            <p className={styles.body}>
              {code("random(1, 6)")} picks a whole number from 1 to 6, like a die. Test it a few times. This roll
              is made as the scene is shown, so the player reads how it went before choosing. On Wudlands a scene
              keeps its roll: shown again, it shows the same - no rolling again by reloading.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      "click-roll": {
        body: (
          <>
            <p className={styles.body}>
              Sometimes the player should choose first and learn later. Put the roll into a button, in Bridge:
            </p>
            <p className={styles.body}>
              {code('<<button "Jump the gap">><<if random(1, 6) gte 4>><<goto "Far Side">><<else>><<goto "Fall">><</if>><</button>>')}
            </p>
            <p className={styles.body}>
              Twine draws no arrow for a {code("<<goto>>")} and makes no scene for it. Click {btn("+ New")}{" "}
              and rename the new scene to <strong>Far Side</strong>, then again for <strong>Fall</strong>, each with a
              line. Place them right beside Bridge, so the map still shows what belongs together.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      fate: {
        body: (
          <>
            <p className={styles.body}>
              Let fate pick the scene itself. {code("either()")} picks one of the scenes it lists, each as likely:
            </p>
            <p className={styles.body}>
              {code('<<button "Open a door">><<goto `either("Treasure", "Trap", "Empty")`>><</button>>')}
            </p>
            <p className={styles.body}>
              Mind the backquotes {code("`")} around {code("either(...)")}. Make <strong>Treasure</strong>,{" "}
              <strong>Trap</strong> and <strong>Empty</strong> with + New and place them together. For many doors,{" "}
              {code('<<goto `"Door" + random(1, 5)`>>')} reaches Door1 to Door5.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      danger: {
        body: (
          <>
            <p className={styles.body}>
              A roll can get harder each time. In <strong>Start</strong>: {code("<<set $danger to 0>>")}. In a scene
              the player comes back to - a ring like the last quest&apos;s:
            </p>
            <p className={styles.body}>
              {code("<<set $danger += 1>>")}
              <br />
              {code("<<if random(1, 6) gt $danger>>You slip past the guard.<<else>>The guard turns.<</if>>")}
            </p>
            <p className={styles.body}>
              The first time five rolls in six get past; the sixth time none does. Set {code("$danger")} only once,
              in Start: set back to 0 where it is counted, it would never grow. Press {btn("Quest check")}.
            </p>
          </>
        ),
      },
    },
  },
  "choice-lists": {
    intro: (
      <>Not every choice is a way on. Let players pick a path, a weapon or a stance from a list - and let the story remember it.</>
    ),
    steps: {
      radio: {
        body: (
          <>
            {freshStory()}
            <p className={styles.body}>
              Give <strong>Start</strong> a way to <strong>Crossroads</strong>, and write
              into Crossroads:
            </p>
            <p className={styles.body}>
              {code('<label><<radiobutton "$path" "north">> North</label>')}
              <br />
              {code('<label><<radiobutton "$path" "south">> South</label>')}
            </p>
            <p className={styles.body}>
              Radio buttons that store into the same value are one group: picking one clears the others. The quoted
              word after the value is what it stores. Each sits inside its own {code("<label>")} with plain words as
              its text - the words players tap, and what comes back to the Wudlands as their pick.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      checkbox: {
        body: (
          <>
            <p className={styles.body}>A checkbox is a yes or no. Add one to Crossroads:</p>
            <p className={styles.body}>{code('<label><<checkbox "$careful" false true>> Move carefully</label>')}</p>
            <p className={styles.body}>
              {code("$careful")} is {code("false")} until the box is ticked, then {code("true")}. Every text a
              player can pick stands once in a scene - links, buttons, labels and options together - so no label
              may say what a link says.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      lists: {
        body: (
          <>
            <p className={styles.body}>
              A drop-down folds its options away; a cycle shows one and changes at each tap. Add both:
            </p>
            <p className={styles.body}>
              {code('<<listbox "$weapon">><<option "Sword" "sword">><<option "Bow" "bow">><</listbox>>')}
              <br />
              {code('<<cycle "$stance">><<option "Defensive" "defensive">><<option "Bold" "bold">><</cycle>>')}
            </p>
            <p className={styles.body}>
              Each {code("<<option>>")} gives the text players see, then what it stores. The options are always
              written out: {code("<<optionsfrom>>")} isn&apos;t accepted, as its texts would come from a value
              nobody can check. For options that change, put radio buttons in an {code("<<if>>")}.
            </p>
            <p className={styles.body}>
              Test it: the first option is picked until the player changes it. Press{" "}
              {btn("Quest check")}.
            </p>
          </>
        ),
      },
      "read-pick": {
        body: (
          <>
            <p className={styles.body}>
              A pick only matters once the story reads it. Give Crossroads a way on, {code("[[Set out|Road]]")}, and
              write into <strong>Road</strong>:
            </p>
            <p className={styles.body}>
              {code('<<if $path is "north">>The wind bites.<<else>>The sun warms your back.<</if>>')}
              <br />
              {code("<<if $careful>>You watch every step.<</if>> Your $weapon is ready.")}
            </p>
            <p className={styles.body}>
              The values are stored the moment the player picks, so the next scene knows them. A radio group
              nobody picked from stays as it was - start {code("$path")} in Start if you need a default. Test it,
              then press {btn("Quest check")}.
            </p>
          </>
        ),
      },
    },
  },
};
