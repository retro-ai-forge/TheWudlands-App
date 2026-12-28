import type { ReactNode } from "react";
import Link from "next/link";
import { TELEGRAM_URL } from "../../main/Footer";
import AiPromptCopy from "./AiPromptCopy";
import CopyText from "./CopyText";
import styles from "./page.module.css";

// The words of the Easy Peasy tutorials, per tutorial and step id
// (backend/data/tutorials.json holds the ids, titles and checks). `body` says
// how, and what to press when done. It never starts by saying the step's title
// again: beside the editor the step list right above it names the step.

export interface StepText {
  body: ReactNode;
}

export interface TutorialText {
  intro: ReactNode;
  steps: Record<string, StepText>;
}

const code = (text: string) => <span className={styles.code}>{text}</span>;
// A button or menu item to press, in a small frame (styles.btn).
const btn = (text: string) => <span className={styles.btn}>{text}</span>;

const away = (href: string, text: string) => (
  <a className={styles.inlineLink} href={href} target="_blank" rel="noopener noreferrer">
    {text}
  </a>
);

// Step 1 of Quests 4-17: each quest starts a story of its own (2026-12-15); `more` adds what the quest needs in it.
export const freshStory = (more?: ReactNode) => (
  <p className={styles.body}>
    A fresh story for this quest: in the editor choose{" "}
    <span className={styles.menu}>{btn("Back")} › {btn("Story")} › {btn("+ New")}</span> and give it a name of your own. It opens
    with a single scene: double-click it, click {btn("Rename")} and call it {code("Start")}.{more ? <> {more}</> : null}
  </p>
);

export const EASY_PEASY: Record<string, TutorialText> = {
  "getting-around": {
    intro: (
      <>Learn your way around Twine - and free the sky.</>
    ),
    steps: {
      twine: {
        body: (
          <>
            <p className={styles.body}>Hey, you opened Twine - a powerful editor for interactive fiction.</p>
            <p className={styles.body}>
              The first time, Twine greets you with a &quot;Hi!&quot; card. Click {btn("Skip")} (or{" "}
              {btn("Tell Me More")} for its own short tour).
            </p>
            <p className={styles.body}>
              Now you see the editor on the right, with its menu at the top: {btn("Story")} ·{" "}
              {btn("Library")} · {btn("Build")} · {btn("View")} · {btn("Twine")}.
            </p>
            <p className={styles.body}>Press {btn("Finish")} when you see it.</p>
          </>
        ),
      },
      login: {
        body: (
          <>
            <p className={styles.body}>
              Without a login the editor says &quot;Stories are only saved in this browser&quot;. Click the{" "}
              {btn("Log in")} button at the top right of this page - with a wallet, or with a free login if
              you have none. From then on every story is saved for you while you write, and you can earn this
              quest&apos;s star.
            </p>
            <p className={styles.body}>Press {btn("Finish")} once you&apos;re logged in.</p>
          </>
        ),
      },
      "first-story": {
        body: (
          <>
            <p className={styles.body}>
              In the editor&apos;s {btn("Story")} tab click {btn("+ New")} and give your story a name of
              your own. You can change it later with{" "}
              <span className={styles.menu}>{btn("Back")} › {btn("Rename")}</span>.
            </p>
            <p className={styles.body}>Saving to the cloud might take some time!</p>
            <p className={styles.body}>Press {btn("Finish")} in 15 seconds.</p>
          </>
        ),
      },
      "open-story": {
        body: (
          <>
            <p className={styles.body}>
              Your new story is open on its map, with a single scene. If it isn&apos;t, double-click it in the
              editor&apos;s library (or select it and click {btn("Edit")}).
            </p>
            <p className={styles.body}>
              You should see a small green rocket connected to a box named &quot;Untitled Passage&quot;.
            </p>
            <p className={styles.body}>
              At the top of the editor you see the blue {btn("Quest check")} button. From here on it
              finishes every step.
            </p>
            <p className={styles.body}>Press {btn("Quest check")} now.</p>
          </>
        ),
      },
      "rename-scene": {
        body: (
          <>
            <p className={styles.body}>
              We call the boxes in the editor <em>scenes</em> (Twine says passages). Double-click the only one. A
              window opens: click {btn("Rename")} and call it {code("Start")} - where your story begins, as in
              the Wudlands starter template.
            </p>
            <p className={styles.body}>Then press {btn("Quest check")} at the top of the editor.</p>
          </>
        ),
      },
      "add-scene": {
        body: (
          <>
            <p className={styles.body}>
              Double-click the <strong>Start</strong> scene again. In the field that says &quot;Enter the body
              text of your passage here&quot; write a sentence of your story, then a link to the next scene:{" "}
              {code("You wake in a dark cave. [[Next]]")}. A second scene is created, and an arrow points from{" "}
              <strong>Start</strong> to <strong>Next</strong>. Any sentence works, and any name in the brackets.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
    },
  },
  imports: {
    intro: (
      <>Every story has a secret id: it decides which story a submission is. Watch it stay - and change.</>
    ),
    steps: {
      export: {
        body: (
          <>
            <p className={styles.body}>
              Click your story and choose <span className={styles.menu}>{btn("Build")} › {btn("Export As Twee")}</span>. Open the file in a text editor:
              on Windows right-click it, <span className={styles.menu}>{btn("Open with")} › {btn("Notepad")}</span>; on a Mac <span className={styles.menu}>{btn("Open With")} › {btn("TextEdit")}</span>; on Linux any text editor. Near the top, under {code(":: StoryData")}, you find{" "}
              {code("ifid")} - the id anyone can see.
            </p>
            <p className={styles.body}>
              We continue in the editor: double-click your story in the <strong>Library</strong> to open it. The{" "}
              {btn("Quest check")} button is only there while a story is open.
            </p>
            <p className={styles.body}>
              Press {btn("Quest check")}: the table below shows the secret id the server got.
            </p>
          </>
        ),
      },
      "import-over": {
        body: (
          <>
            <p className={styles.body}>
              In the editor choose <span className={styles.menu}>{btn("Back")} › {btn("Library")} › {btn("Import")}</span>. Pick the exported .twee file. Twine asks
              &quot;Choose which stories to import:&quot; - tick your story (Twine warns that the story with the same
              name in your library will be replaced) and click {btn("Import Selected Files")}.
            </p>
            <p className={styles.body}>
              Double-click the story to open it and press {btn("Quest check")}: the secret id is the same. An import over a
              story of the same name replaces its text and keeps the story.
            </p>
          </>
        ),
      },
      "delete-import": {
        body: (
          <>
            <p className={styles.body}>
              In the editor choose {btn("Back")}, click your story and choose{" "}
              <span className={styles.menu}>{btn("Story")} › {btn("Delete")}</span>. Then import the file once more with{" "}
              <span className={styles.menu}>{btn("Library")} › {btn("Import")}</span>, double-click the story to open it and
              press {btn("Quest check")}.
            </p>
            <p className={styles.body}>
              Same name, same ifid - and a new secret id. It&apos;s a new story, and every file you uploaded for
              it, like pictures or audio, stays with the old one.
            </p>
            <p className={styles.body}>
              <strong>You own the secret_id!</strong> Nobody can bring it back.
            </p>
            <div className={styles.tryIt}>
              <span className={styles.tryItLabel}>Remember</span>
              <div className={styles.tryItText}>
                You can update a submitted story as long as it stays in your Twine library. Delete it, and no import
                brings it back: it returns as a new story, even if it looks the same. And nobody else can submit over
                your story - their import of your file becomes their own new story.
              </div>
            </div>
          </>
        ),
      },
    },
  },
  help: {
    intro: (
      <>Nobody writes alone. Know where to look - and let an AI help without breaking the rules.</>
    ),
    steps: {
      "twine-help": {
        body: (
          <>
            <p className={styles.body}>
              The {btn("?")} at the top right of the editor opens Twine&apos;s own reference in a new tab: the
              editor&apos;s buttons, and how stories, scenes and links work.
            </p>
            <p className={styles.body}>
              It describes the newest Twine. Ours is Twine 2.12 with a few additions of its own - Images, Hotspot,
              Run here and the Quest check - so now and then a button there looks a little different here.
            </p>
            <p className={styles.body}>Open it once, then press {btn("Finish")}.</p>
          </>
        ),
      },
      "sugarcube-docs": {
        body: (
          <>
            <p className={styles.body}>
              Wudlands stories are written in SugarCube. Its documentation is easy to miss:{" "}
              {away("https://www.motoslave.net/sugarcube/2/docs/", "SugarCube's docs")}. Every command a scene can use
              is described there.
            </p>
            <p className={styles.body}>
              The docs always describe the newest SugarCube. Wudlands runs <strong>SugarCube 2.37.3</strong>: once a
              newer one comes out, some of what they show may not work here. Name the version whenever you ask for
              help.
            </p>
            <p className={styles.body}>
              Guides such as {away("https://manonamora.itch.io/twine-sugarcube-guide", "manonamora's SugarCube guide")}{" "}
              teach all of SugarCube. Wudlands accepts only part of it: stories run on our server, so no JavaScript,
              nothing loaded from outside and no typing by players. What is accepted is in the Handbook at the end
              of <Link className={styles.inlineLink} href="/create/tools">Creator Tools</Link>.
            </p>
            <p className={styles.body}>Press {btn("Finish")}.</p>
          </>
        ),
      },
      people: {
        body: (
          <>
            <p className={styles.body}>
              For questions about Wudlands - its rules, the quests, your story - ask us on{" "}
              {away(TELEGRAM_URL, "Telegram")}. You find the link at the bottom of every page of this site too.
            </p>
            <p className={styles.body}>
              For Twine and SugarCube, the {away("https://intfiction.org/c/authoring/twine", "Twine forum")} and the
              Twine Discord (linked from {away("https://twinery.org/", "twinery.org")}) are full of friendly people.
              Say that you use SugarCube 2.37.3, and that your story can&apos;t use JavaScript.
            </p>
            <p className={styles.body}>Press {btn("Finish")}.</p>
          </>
        ),
      },
      "ai-chat": {
        body: (
          <>
            <p className={styles.body}>
              Your story gets a new scene next: write it yourself or let an AI help. Writing it yourself? Then just
              press {btn("Finish")}.
            </p>
            <p className={styles.body}>
              AI chats know Twine, but mostly other story formats and full SugarCube. This text tells them what
              Wudlands accepts:
            </p>
            <AiPromptCopy />
            <p className={styles.body}>
              Paste it into any AI chat and replace its last line with the scene you want - say, a ferryman who
              wants a coin. The AI answers with scenes, each under a line starting with {code("::")}.
            </p>
            <p className={styles.body}>Keep the chat open, then press {btn("Finish")}.</p>
          </>
        ),
      },
      "ask-ai": {
        body: (
          <>
            <p className={styles.body}>
              Open the story with a double-click. In your story add a scene (<span className={styles.menu}>{btn("Passage")} › {btn("+ New")}</span>) and rename it {code("Helper")}.
            </p>
            <p className={styles.body}>
              Its text goes into the big field that says &quot;Enter the body text of your passage here&quot;. Write at
              least a sentence yourself, or copy one of the AI&apos;s scenes into it - the lines under its{" "}
              {code("::")} line, not that line. Twine adds an empty scene for each of its links; keep them or delete
              them.
            </p>
            <p className={styles.body}>
              Press {btn("Quest check")}. If it lists problems, fix them yourself or paste them back into the chat
              for the AI to fix, and try again.
            </p>
            <div className={styles.tryIt}>
              <span className={styles.tryItLabel}>Remember</span>
              <div className={styles.tryItText}>
                An AI is a quick helper, not the judge: the check has the last word. And it&apos;s your story - read
                what the AI writes before you keep it.
              </div>
            </div>
          </>
        ),
      },
      "five-scenes": {
        body: (
          <>
            <p className={styles.body}>
              Now a whole small story at once: <strong>five scenes</strong>. Ask the AI for them in the same chat, or
              write them yourself.
            </p>
            <p className={styles.body}>
              Choose <span className={styles.menu}>{btn("Build")} › {btn("Export As Twee")}</span>, open the file in a
              text editor and paste the five scenes at the end, each with its {code(":: Name")} line - none called{" "}
              <strong>Start</strong>, your story has one. Save the file.
            </p>
            <p className={styles.body}>
              Choose <span className={styles.menu}>{btn("Back")} › {btn("Library")} › {btn("Import")}</span>, pick the
              file, tick your story and click {btn("Import Selected Files")}.
            </p>
            <p className={styles.body}>
              Open the story and drag the new scenes apart: they land on top of each other, top left. Press{" "}
              {btn("Quest check")}. If it lists anything, paste it back into the chat or fix it yourself.
            </p>
          </>
        ),
      },
      "import-scenes": {
        body: (
          <>
            <p className={styles.body}>
              Next time, tell the AI to add coordinates to each scene, like{" "}
              {code(':: Ferry {"position":"300,100"}')}, and they come in spread out.
            </p>
            <p className={styles.body}>
              Now connect your scenes with links, beginning with the <strong>Start</strong> scene: a link such as{" "}
              {code("[[Onward|Ferry]]")} in <strong>Start</strong> leads to the first new scene, a link there to the
              next. In the end a player can reach at least five of them from <strong>Start</strong>.
            </p>
            <p className={styles.body}>
              Press {btn("Quest check")}. If it lists anything, paste it back into the chat or fix it yourself.
            </p>
          </>
        ),
      },
    },
  },
  "scene-window": {
    intro: (
      <>The scene window is where you write. Link, tag, size and rename - and keep a big map readable.</>
    ),
    steps: {
      "cut-link": {
        body: (
          <>
            {freshStory()}
            <p className={styles.body}>
              In <strong>Start</strong> add a link: {code("[[Enter the cave|Cave]]")}. The text before the{" "}
              {code("|")} is what the player clicks, the name after it the scene it leads to. Twine makes the scene{" "}
              <strong>Cave</strong> at once and draws an arrow to it. Double-click <strong>Cave</strong> and write a
              sentence into it.
            </p>
            <p className={styles.body}>
              Now delete the link in <strong>Start</strong>. Its arrow goes, and <strong>Cave</strong> stays on the
              map, unconnected.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      "write-link": {
        body: (
          <>
            <p className={styles.body}>
              Type the link into <strong>Start</strong> again: {code("[[Enter the cave|Cave]]")}. The arrow is back,
              and <strong>Cave</strong> is part of the story again: a scene nothing links to is one no player ever
              reaches.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      "link-forms": {
        body: (
          <>
            <p className={styles.body}>
              A link can be written five ways. Type {code("[[Signpost]]")} into <strong>Start</strong>, open the new
              scene <strong>Signpost</strong> and write all five into it, each on its own line (or just copy and
              paste all five):
            </p>
            <ul className={styles.body}>
              <li>
                {code("[[Cave]]")} - the text is the scene&apos;s name: the player reads it, and renaming the
                scene changes it.
              </li>
              <li>
                {code("[[Go swimming|Lake]]")} - the text, then the scene.
              </li>
              <li>
                {code("[[Walk on->Ruins]]")} - the same, the arrow pointing to the scene.
              </li>
              <li>
                {code("[[Shrine<-Keep going]]")} - the arrow the other way: the scene first.
              </li>
              <li>
                {code("[[Rest a while|Meadow][$rested to true]]")} - a link that also sets a value when clicked
                (more in Choices).
              </li>
            </ul>
            <p className={styles.body}>
              Pick the form you like - they all lead the same way. Every link in a scene needs its own text. And
              no link leads back to <strong>Start</strong>: it is only where the story begins. Press{" "}
              {btn("Quest check")}.
            </p>
          </>
        ),
      },
      tag: {
        body: (
          <>
            <p className={styles.body}>
              Tags are your own labels: a place, a mood, a part of the story still to write. In the window of{" "}
              <strong>Cave</strong> click {btn("Tags")}, type a word such as {code("dark")} and click{" "}
              {btn("Add")}. The tag shows on the scene&apos;s card on the map, in a colour Twine picks from
              its name.
            </p>
            <p className={styles.body}>
              Click the tag in the window and choose another colour. Give every place its own colour, and a big map
              stays readable at a glance.
            </p>
            <p className={styles.body}>
              Tags are never the genres players find your story by - those come later, in {code("StoryInit")}.
              Press {btn("Quest check")}.
            </p>
          </>
        ),
      },
      size: {
        body: (
          <>
            <p className={styles.body}>
              A new scene is <strong>Tall</strong>: room on its card for the thumbnail of a picture. A scene of
              only text needs less. In the window of <strong>Cave</strong> click {btn("Size")} and choose{" "}
              {btn("Small")}.
            </p>
            <p className={styles.body}>
              Large and Wide are there too - for a hub many scenes lead to, or a gateway to another part of the
              story. Press {btn("Quest check")}.
            </p>
          </>
        ),
      },
      "all-small": {
        body: (
          <>
            <p className={styles.body}>
              One scene is one click. For every scene of a story at once, change its file. Use a story with at least{" "}
              <strong>Start</strong> and 3 other scenes. Choose{" "}
              <span className={styles.menu}>{btn("Build")} › {btn("Export As Twee")}</span> and open the file in a
              text editor. Each scene begins with a line such as{" "}
              {code(':: Cave [dark] {...,"size":"100,200"}')}: its last part is the scene&apos;s
              size.
            </p>
            <p className={styles.body}>
              At every scene change {code('"size":"100,200"')} to {code('"size":"100,100"')} - your text
              editor&apos;s Replace All does them at once. Save the file.
            </p>
            <p className={styles.body}>
              In the editor choose{" "}
              <span className={styles.menu}>{btn("Back")} › {btn("Library")} › {btn("Import")}</span>, pick the file,
              tick your story (it will be replaced) and click {btn("Import Selected Files")}. Open the story: every
              scene is Small now. Press {btn("Quest check")}.
            </p>
          </>
        ),
      },
      "two-arrows": {
        body: (
          <>
            <p className={styles.body}>
              Make two scenes and link both to a third one: now there should be two arrows pointing to it.
            </p>
            <p className={styles.body}>
              For example type {code("[[Left]] [[Right]]")} into <strong>Start</strong>: the editor makes both scenes.
              Open <strong>Left</strong> and type {code("[[Cave]]")}, then open <strong>Right</strong> and type{" "}
              {code("[[Cave]]")} too. Any names work.
            </p>
            <p className={styles.body}>
              Two arrows now lead into <strong>Cave</strong>. Press {btn("Quest check")}.
            </p>
          </>
        ),
      },
      rename: {
        body: (
          <>
            <p className={styles.body}>
              Double-click the scene the two arrows lead into, such as <strong>Cave</strong>. In its window click{" "}
              {btn("Rename")} and call it {code("Dark Cave")}. Every link to it changes with it:
              open the scenes the arrows come from and look - their links now lead to{" "}
              <strong>Dark Cave</strong>, whatever their form.
            </p>
            <p className={styles.body}>
              Typing a new name into a link instead would make a new, empty scene.
            </p>
            <p className={styles.body}>
              Several scene windows can be open at once, stacked: the scene you opened last in front, the others dimmed behind
              it. Click one of them to bring it forward. Press {btn("Quest check")}.
            </p>
          </>
        ),
      },
    },
  },
  choices: {
    intro: (
      <>A story lives from its choices. Give the player three roads - and make one of them count.</>
    ),
    steps: {
      "three-ways": {
        body: (
          <>
            {freshStory(<>Write a sentence and {code("[[Dark Cave]]")} into it: Twine makes the scene.</>)}
            <p className={styles.body}>
              Open <strong>Dark Cave</strong> and give it three ways on, each to a scene of its own:
            </p>
            <p className={styles.body}>
              {code("[[Go deeper|Tunnel]]")} {code("[[Climb the ledge|Ledge]]")} {code("[[Turn back|Signpost]]")}
            </p>
            <p className={styles.body}>
              One scene with several ways on is a fork: the player picks. A way back to an earlier scene counts
              too - except to <strong>Start</strong>, where the story only begins.
              Press {btn("Quest check")}.
            </p>
          </>
        ),
      },
      "texts-once": {
        body: (
          <>
            <p className={styles.body}>
              The player&apos;s choice reaches the server as the text they clicked, never as where it leads. So every
              link and button a scene shows needs its own text.
            </p>
            <p className={styles.body}>
              Try it: change {code("[[Climb the ledge|Ledge]]")} to {code("[[Go deeper|Ledge]]")} and press{" "}
              {btn("Quest check")} - read what the check says. Then give the link its own text back and
              press {btn("Quest check")} again.
            </p>
            <p className={styles.body}>
              The same text is fine only in different branches of one {code("<<if>>")}, where the player never sees
              both at once.
            </p>
          </>
        ),
      },
      "button-sets": {
        body: (
          <>
            <p className={styles.body}>
              A button can do something before the story moves on. Replace the way to <strong>Tunnel</strong> with
              a button that also remembers a value:
            </p>
            <p className={styles.body}>{code("<<button [[Take the torch|Tunnel]]>><<set $torch to true>><</button>>")}</p>
            <p className={styles.body}>
              The link inside draws the arrow on the map; the {code("<<set>>")} runs when the player clicks.{" "}
              {code("$torch")} is a story value: it keeps its value for the whole story. A shorter way to write the
              same: {code("[[Take the torch|Tunnel][$torch to true]]")}.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
    },
  },
  testing: {
    intro: (
      <>See your story running - and look behind the scenes while it runs.</>
    ),
    steps: {
      "test-play": {
        body: (
          <>
            {freshStory("Write a sentence into it.")}
            <p className={styles.body}>Two ways to run your story, each in a tab of its own:</p>
            <ul className={styles.body}>
              <li>
                <span className={styles.menu}>{btn("Build")} › {btn("Test")}</span> - from the start scene (the
                green rocket).
              </li>
              <li>
                {btn("Run here")} in a scene&apos;s window - from that scene, to try one part quickly.
              </li>
            </ul>
            <p className={styles.body}>
              We don&apos;t use <span className={styles.menu}>{btn("Build")} › {btn("Play")}</span>.
            </p>
            <p className={styles.body}>
              Text or a link right at the top is hard to see, because it sits below the <strong>&gt;</strong> sign.
              Add one or more empty lines at the top of the scene, before it, and try again.
            </p>
            <p className={styles.body}>
              Try both, then come back to this tab and press {btn("Quest check")}.
            </p>
          </>
        ),
      },
      "show-value": {
        body: (
          <>
            <p className={styles.body}>Open the <strong>Start</strong> scene and copy this text into it:</p>
            <CopyText
              text={"A cold wind breathes from the mountain. Two ways lead into the dark.\n<<set $torch to false>>\n[[Dark Cave]]\n[[Tunnel]]"}
              label="Copy the text"
            />
            <p className={styles.body}>Twine makes both scenes. The story begins without a torch.</p>
            <p className={styles.body}>
              Open <strong>Dark Cave</strong> and give it the button that lights your torch:
            </p>
            <p className={styles.body}>{code("<<button [[Take the torch|Tunnel]]>><<set $torch to true>><</button>>")}</p>
            <p className={styles.body}>
              Now let another scene use it. Open <strong>Tunnel</strong> and
              write:
            </p>
            <p className={styles.body}>{code("<<if $torch>>Your torch lights the walls.<<else>>It is pitch dark.<</if>>")}</p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      "step-back": {
        body: (
          <>
            <p className={styles.body}>
              Run the story twice from Start with{" "}
              <span className={styles.menu}>{btn("Build")} › {btn("Test")}</span>: once through{" "}
              <strong>Dark Cave</strong> with the torch, once straight to <strong>Tunnel</strong> without it.
            </p>
            <p className={styles.body}>
              The faint <strong>&gt;</strong> sign top left is a button: click it.
              SugarCube&apos;s side bar opens, and the arrows at its top step back and forth through this run. Go
              back to <strong>Start</strong> and take the way straight to <strong>Tunnel</strong>: it is pitch dark
              now, because going back forgot the torch. Click <strong>&lt;</strong> to close the bar.
            </p>
            <p className={styles.body}>
              That&apos;s for you only: players can&apos;t go back. And going back runs a scene&apos;s commands
              again, so a value may look different than it would in a real run. Press {btn("Quest check")}.
            </p>
          </>
        ),
      },
      "debug-bar": {
        body: (
          <>
            <p className={styles.body}>
              Open the <strong>Start</strong> scene, switch on {btn("Debug")} in its window and click{" "}
              {btn("Run here")}. Bottom right, SugarCube&apos;s Debug Bar appears; click it open.
            </p>
            <ul className={styles.body}>
              <li>
                <strong>Watch all:</strong> show all active variables.
              </li>
              <li>
                <strong>Watch:</strong> add {code("$torch")}, click the torch button, and see the value change.
              </li>
              <li>
                <strong>Turn:</strong> jump back to any earlier moment of this run at once, where the arrows of
                the step before go one at a time.
              </li>
              <li>
                <strong>Passage</strong> and <strong>Play:</strong> jump to any scene at once.
              </li>
            </ul>
            <p className={styles.body}>
              Switch Debug off again for a clean view, then press {btn("Quest check")}.
            </p>
          </>
        ),
      },
      phone: {
        body: (
          <>
            <p className={styles.body}>
              Most players read on a phone. In the tab where your story runs press <strong>F12</strong> and click
              the phone-and-tablet icon at the top of the panel: the page shrinks to a phone&apos;s width. Pictures
              and long words show at once whether they fit.
            </p>
            <p className={styles.body}>
              Does the story fill only the upper left corner, small, with scrollbars? That is the browser, not
              your story: in the bar above the page choose <strong>Responsive</strong>, set the zoom to{" "}
              <strong>100%</strong> (not Fit to window) and <strong>DPR</strong> to <strong>1</strong> (no DPR there?
              the bar&apos;s <strong>⋮</strong> › Add device pixel ratio).
            </p>
            <p className={styles.body}>
              Or drag the story&apos;s tab out of the browser into a window of its own and make it narrow.
              Press {btn("Quest check")}.
            </p>
          </>
        ),
      },
      proof: {
        body: (
          <>
            <p className={styles.body}>
              <span className={styles.menu}>{btn("Build")} › {btn("Proof")}</span> shows every scene as plain text, one after another - the whole
              story to read through, print or check for typos, without clicking.
            </p>
            <p className={styles.body}>Open it once, then press {btn("Quest check")}.</p>
          </>
        ),
      },
    },
  },
  "story-map": {
    intro: (
      <>A story grows to dozens of scenes. Keep its map in order - and find your way around it.</>
    ),
    steps: {
      row: {
        body: (
          <>
            {freshStory(
              <>
                Write {code("[[Dark Cave]]")} into it, and into Dark Cave {code("[[Go deeper|Tunnel]]")}{" "}
                {code("[[Climb the ledge|Ledge]]")}.
              </>
            )}
            <p className={styles.body}>
              New scenes land below the scene that links to them, so a story grows downward. Move all scenes into one
              row and order them from left to right: <strong>Start</strong>, <strong>Dark Cave</strong>,{" "}
              <strong>Tunnel</strong>, <strong>Ledge</strong>.
            </p>
            <p className={styles.body}>
              Move several scenes at once: click <strong>Dark Cave</strong>, then <strong>Ctrl</strong>-click (or{" "}
              <strong>Shift</strong>-click) <strong>Tunnel</strong> and <strong>Ledge</strong>, or drag a box around
              all three on an empty part of the map. Drag one of them, and all three move. Put them right of <strong>Start</strong>, at its height.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      "go-to-zoom": {
        body: (
          <>
            <p className={styles.body}>
              <span className={styles.menu}>{btn("Passage")} › {btn("Go To")}</span> finds a scene by name and jumps to it - quicker than scrolling once
              a story is big.
            </p>
            <p className={styles.body}>
              The zoom buttons top right show the map in three ways: names and the first words of each scene, names
              only, or only the structure - small boxes and arrows, the whole story at a glance.
            </p>
            <p className={styles.body}>Try both, then press {btn("Finish")}.</p>
          </>
        ),
      },
      undo: {
        body: (
          <>
            <p className={styles.body}>
              Moved a scene by mistake? The undo button top right takes the move back, redo brings it again.
              What you type into a scene it leaves alone: there <strong>Ctrl+Z</strong> (<strong>Cmd+Z</strong> on a
              Mac) takes your typing back, a deleted link too.
            </p>
            <p className={styles.body}>
              Drag a scene somewhere, undo, redo, and undo again. Then press {btn("Finish")}.
            </p>
          </>
        ),
      },
      "start-here": {
        body: (
          <>
            <p className={styles.body}>
              <span className={styles.menu}>{btn("Build")} › {btn("Test")}</span> starts at the scene with the green rocket. Select{" "}
              <strong>Dark Cave</strong> and click <span className={styles.menu}>{btn("Passage")} › {btn("Start Story Here")}</span>: the rocket moves,
              and every Test now starts there.
            </p>
            <p className={styles.body}>
              A submitted story always begins at <strong>Start</strong>: the rocket must stand on the Start scene
              before you submit, or the story check refuses it.
            </p>
            <p className={styles.body}>
              {btn("Run here")} is different: it starts from a scene once, and the rocket stays where it is.
              Press {btn("Quest check")}.
            </p>
          </>
        ),
      },
      delete: {
        body: (
          <>
            <p className={styles.body}>
              Select <strong>Ledge</strong> and click <span className={styles.menu}>{btn("Passage")} › {btn("Delete")}</span>. The link to it in{" "}
              <strong>Dark Cave</strong> stays and now leads nowhere: a broken link, shown on the map. Open{" "}
              <strong>Dark Cave</strong> and remove it - or give the player another way instead.
            </p>
            <p className={styles.body}>
              Then put the rocket back: select <strong>Start</strong> and click {btn("Start Story Here")}.
              Press {btn("Quest check")}.
            </p>
          </>
        ),
      },
    },
  },
  merging: {
    intro: (
      <>Not every choice needs its own story. Let the ways part - and meet again, each remembered.</>
    ),
    steps: {
      "fresh-story": {
        body: (
          <>
            {freshStory()}
            <p className={styles.body}>Then press {btn("Quest check")} at the top of the editor.</p>
          </>
        ),
      },
      "ways-meet": {
        body: (
          <>
            <p className={styles.body}>
              Give <strong>Start</strong> three choices, each to a scene of its own:
            </p>
            <p className={styles.body}>
              {code("[[Take the bridge|Bridge]]")} {code("[[Wade the river|River]]")} {code("[[Take the ferry|Ferry]]")}
            </p>
            <p className={styles.body}>
              Then write a line into each of the three, and end each with the same link:{" "}
              {code("[[Go on|Camp]]")}. Three ways part at <strong>Start</strong> and meet again at{" "}
              <strong>Camp</strong> - the player still feels they chose, and you write one story on from there, not
              three.
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      "remember-way": {
        body: (
          <>
            <p className={styles.body}>
              At <strong>Camp</strong> all three ways look the same. Let the story remember which one was taken:
              in <strong>River</strong> write {code("<<set $way to \"river\">>")}, and likewise{" "}
              {code("\"bridge\"")} and {code("\"ferry\"")} in the other two.
            </p>
            <p className={styles.body}>Now <strong>Camp</strong> can tell them apart:</p>
            <p className={styles.body}>
              {code("<<if $way is \"river\">>Your boots are still wet.<<elseif $way is \"ferry\">>You paid the ferryman.<<else>>The bridge held.<</if>>")}
            </p>
            <p className={styles.body}>Press {btn("Quest check")}.</p>
          </>
        ),
      },
      "watch-it": {
        body: (
          <>
            <p className={styles.body}>
              Switch on {btn("Debug")} in a scene&apos;s window and click <span className={styles.menu}>{btn("Build")} › {btn("Test")}</span>.
              Open the Debug Bar, add {code("$way")} to {btn("Watch")}, and take each of the three ways:
              the value changes, and <strong>Camp</strong> says something different each time.
            </p>
            <p className={styles.body}>
              Switch Debug off again, then press {btn("Quest check")}.
            </p>
          </>
        ),
      },
    },
  },
};
