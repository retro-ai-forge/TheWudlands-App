import data from "../../../backend/data/tutorials.json";
import CopyText from "./CopyText";
import styles from "./page.module.css";
import { freshStory, type TutorialText } from "./easyPeasy";

// Quest 20's hero to copy (tutorials.json "testHero": the check's messages give the same one).
const TEST_HERO = JSON.stringify(data.testHero, null, 2);

// The words of the Ready for Wudlands tutorials (Set 3, Quests 17-23), per
// tutorial and step id, as in easyPeasy.tsx: backend/data/tutorials.json holds
// the ids, titles and checks; `body` never repeats the step's title. From Quest
// 18 these quests turn the starter template into a story the submit check
// accepts, and their checks read the submit check's own words. Quest 23 moves a
// login key into a wallet: Set 4 starts with a real submit, which needs one, so
// Quests 18-22 end with what a wallet opens (`walletNote`).

const code = (text: string) => <span className={styles.code}>{text}</span>;
// A button or menu item to press, in a small frame (styles.btn).
const btn = (text: string) => <span className={styles.btn}>{text}</span>;

const away = (href: string, text: string) => (
  <a className={styles.inlineLink} href={href} target="_blank" rel="noopener noreferrer">
    {text}
  </a>
);

const pressCheck = (
  <>
    Press {btn("Quest check")}.
  </>
);

const check = <p className={styles.body}>{pressCheck}</p>;

// The end of Quests 18-22: what a wallet opens (the user, 2026-12-11).
const walletNote = (
  <div className={styles.tryIt}>
    <span className={styles.tryItLabel}>With a wallet</span>
    <div className={styles.tryItText}>
      Submit puts this practice story in the Library, &quot;Quest&quot; across its cover, for everyone to see in its 7
      days of grace. A free login can&apos;t submit: Quest 23 moves your key into a wallet, and Set 4 starts with your
      first submit.
    </div>
  </div>
);

export const READY: Record<string, TutorialText> = {
  "new-version": {
    intro: (
      <>
        Once a story is live on the Wudlands it never changes again - players&apos; runs and Legends hang on it. A
        better version goes out as a new story. Make one, and keep the two apart.
      </>
    ),
    steps: {
      duplicate: {
        body: (
          <>
            {freshStory(
              <>
                Give it two ways on, each to a scene with a line of its own: {code("[[Go north|North]]")}{" "}
                {code("[[Go south|South]]")}.
              </>
            )}
            <p className={styles.body}>
              Then go back to the editor&apos;s library, select this story and click{" "}
              <span className={styles.menu}>{btn("Story")} › {btn("Duplicate")}</span>.
            </p>
            <p className={styles.body}>
              The copy gets the same name with a number at the end, a new secret id and a new IFID: to the Wudlands
              it is another story. Its pictures are copied with it, so the copy can change them without touching the
              old one. Open the copy and press {btn("Quest check")}.
            </p>
          </>
        ),
      },
      "change-copy": {
        body: (
          <>
            <p className={styles.body}>
              Change something in the copy: a new line in a scene, or a new scene. Then open the old story - it is
              just as it was.
            </p>
            <p className={styles.body}>
              That is how a live story gets better: you write the new version in a copy, submit it as a new story,
              and the old one stays playable until it is replaced. Press {btn("Quest check")}.
            </p>
          </>
        ),
      },
      "tag-versions": {
        body: (
          <>
            <p className={styles.body}>
              With many versions, names blur. In the library, select the old story and click{" "}
              <span className={styles.menu}>{btn("Story")} › {btn("Tag")}</span>: give it {code("v1")}. Give the copy {code("v2")}.
            </p>
            <p className={styles.body}>
              These story tags are yours alone: they sort your library and never reach players. A story&apos;s
              genres are something else - {code("$meta_genres")} in StoryInit, which a later quest shows. Press{" "}
              {btn("Quest check")}.
            </p>
          </>
        ),
      },
      filter: {
        body: (
          <>
            <p className={styles.body}>
              In the library&apos;s {btn("View")} tab, click {btn("Show Tags")} and pick{" "}
              {code("v2")}: only the new version is left. <span className={styles.menu}>{btn("Library")} › {btn("Story Tags")}</span> gives each tag a
              colour. Show all stories again, then press {btn("Finish")}.
            </p>
          </>
        ),
      },
    },
  },
  "real-story": {
    intro: (
      <>
        From here on you build a story the Wudlands would take. It starts from the starter template, whose
        StoryInit holds everything the Library shows about a story.
      </>
    ),
    steps: {
      template: {
        body: (
          <>
            <p className={styles.body}>
              Download the starter template from {away("/create/tools#level-1", "Creator Tools")} (the
              Handbook&apos;s first level): a {code(".twee")} file. In the editor&apos;s library click{" "}
              <span className={styles.menu}>{btn("Library")} › {btn("Import")}</span> and pick it. Rename the story to a name of your own, then open
              it.
            </p>
            <p className={styles.body}>
              It holds the scenes every story needs: <strong>StoryInit</strong> with the story&apos;s values,{" "}
              <strong>Start</strong>, two endings, <strong>Retreat</strong> - where the Run away button leads - and{" "}
              <strong>LastResort</strong>, where the platform sends a run when something breaks. The lines in{" "}
              {code("<!-- -->")} are notes for you; players never see them.
            </p>
            {check}
          </>
        ),
      },
      title: {
        body: (
          <>
            <p className={styles.body}>Open StoryInit. Three values say what your story is and who wrote it:</p>
            <p className={styles.body}>
              {code("<<set $meta_title to 'The Salt Road'>>")}
              <br />
              {code("<<set $meta_description to 'A caravan, a storm, and a debt to pay.'>>")}
              <br />
              {code("<<set $meta_author to 'Ash Wren'>>")}
            </p>
            <p className={styles.body}>
              Write your own in quotes. The title is what players see: letters, digits, spaces and{" "}
              {code("- ? ! & '")}, at most 80 characters. The description is one or two sentences that tease
              without giving the story away; the author is your pen name.
            </p>
            {check}
          </>
        ),
      },
      genres: {
        body: (
          <>
            <p className={styles.body}>
              {code("$meta_genres")} tells players what kind of story it is - the Library sorts by it, and a
              story&apos;s star lands in the sky region of its first genre. Pick 1 to 5 from the{" "}
              {away("/create#story-tags", "Story Tags on the Create page")}:
            </p>
            <p className={styles.body}>{code('<<set $meta_genres to ["travel", "survival"]>>')}</p>
            <p className={styles.body}>
              Each genre in quotes, each once. These are not Twine&apos;s tags - those stay yours, for sorting.
            </p>
            {check}
          </>
        ),
      },
      practice: {
        body: (
          <>
            <p className={styles.body}>This story is practice. Say so in StoryInit:</p>
            <p className={styles.body}>{code("<<set $meta_quest to true>>")}</p>
            <p className={styles.body}>
              A practice story is never published. Submitted, it shows &quot;Quest&quot; across its cover in the
              Library, never counts as your one free story, and is deleted by itself when its 7 days of grace end.
              A real story leaves this line out - if you forget it there, the story can&apos;t be approved until
              you set it to {code("false")} and submit again.
            </p>
            {check}
          </>
        ),
      },
      cover: {
        body: (
          <>
            <p className={styles.body}>
              The cover is the story&apos;s face in the Library. Upload a picture into this story&apos;s Images
              list and put it into StoryInit on its own: {code("[img[mycover.webp]]")}.
            </p>
            <p className={styles.body}>
              The Library shows the picture alone, so paint the title onto it. Sizes that suit it are in{" "}
              {away("/create/tools?section=images", "Creator Tools")}. A story without a cover gets a drawn one.
            </p>
            {check}
          </>
        ),
      },
      values: {
        body: (
          <>
            <p className={styles.body}>The other values say how the story is played:</p>
            <ul className={styles.body}>
              <li>
                {code("$meta_maxCharNum")} - the largest party, 1 to 4. {code("$meta_adventureTier")} - the level,
                1 to 6. {code("$meta_durationWeeks")} - the adventure weeks it costs a hero, 1 to 4.
              </li>
              <li>
                {code("$meta_access")} - {code("'free'")} (played as often as anyone likes; one per author),{" "}
                {code("'trial'")} (one free run, then bought) or {code("'paid'")}.
              </li>
              <li>{code("$meta_allowRunAway")} stays {code("true")}: every adventure starts with Run away.</li>
            </ul>
            <p className={styles.body}>
              Set them for your story. The check reads every value as a real submit would.
            </p>
            {check}
            {walletNote}
          </>
        ),
      },
    },
  },
  endings: {
    intro: (
      <>
        Every run ends somewhere, and the Wudlands remember where: a hero&apos;s endings unlock follow-up stories and
        go into their record. Name yours, list them, and give running away a story of its own.
      </>
    ),
    steps: {
      success: {
        body: (
          <>
            <p className={styles.body}>
              An ending is a scene that leads nowhere and sets {code("$isEnding")}. The template&apos;s{" "}
              <strong>Arrival</strong> sets a plain {code('"success"')}. Give it a name after a colon:
            </p>
            <p className={styles.body}>{code('<<set $isEnding to "success:found_the_well">>')}</p>
            <p className={styles.body}>
              A name is a word or two joined by {code("_")} or {code("-")}, starting with a letter. A group may come
              first - {code('"success:caravan:found_the_well"')} - so a follow-up story can ask for any success of
              the caravan. Set it in the scene&apos;s own text, never on a click. {pressCheck}
            </p>
          </>
        ),
      },
      failure: {
        body: (
          <>
            <p className={styles.body}>
              Name a failure the same way, in <strong>Lost</strong>:{" "}
              {code('<<set $isEnding to "failure:lost_in_the_storm">>')}.
            </p>
            <p className={styles.body}>
              A failure still finishes the story: the hero lived it, and it counts as played. Every story needs at
              least one success, and may have as many failures as it likes. {pressCheck}
            </p>
          </>
        ),
      },
      list: {
        body: (
          <>
            <p className={styles.body}>
              StoryInit lists every success and failure your scenes set, in {code("$meta_endings")}:
            </p>
            <p className={styles.body}>
              {code('<<set $meta_endings to ["success:found_the_well", "failure:lost_in_the_storm", "failure:ran_away"]>>')}
            </p>
            <p className={styles.body}>
              Words only, no sentences: the list is how the Wudlands know your endings before anyone plays. One
              listed that no scene sets is only a note. {pressCheck}
            </p>
          </>
        ),
      },
      retreat: {
        body: (
          <>
            <p className={styles.body}>
              <strong>Retreat</strong> is where the Run away button leads - from any scene that doesn&apos;t switch it off. No scene of
              yours may link there. Running away is a failure, so every ending it reaches is one.
            </p>
            <p className={styles.body}>
              It can be a small story of its own. Give Retreat two ways on,{" "}
              {code("[[Flee into the dunes|Dunes]] [[Hide in the wreck|Wreck]]")}, and end both with{" "}
              {code('<<set $isEnding to "failure:ran_away">>')} or a failure named in your list.
            </p>
            {check}
          </>
        ),
      },
      "all-endings": {
        body: (
          <>
            <p className={styles.body}>
              Last, <strong>LastResort</strong>: when something breaks, the platform sends the run there and gives
              the player their run back. Leave it as the template has it - no links, and{" "}
              {code('<<set $isEnding to "lastresort">>')}, which no other scene sets.
            </p>
            <p className={styles.body}>
              The check now reads everything the submit check says about endings. {pressCheck}
            </p>
            {walletNote}
          </>
        ),
      },
    },
  },
  "test-party": {
    intro: (
      <>
        In a real adventure the Wudlands bring the players&apos; heroes in. To test your story, bring your own: a
        test party the editor plays with, and the server too once you submit.
      </>
    ),
    steps: {
      "one-hero": {
        body: (
          <>
            <p className={styles.body}>
              The starter template brings one: its <strong>TestCharacters</strong> scene holds Grimjaw. If
              your story has no such scene, add one ({btn("+ New")}), rename it TestCharacters and copy this
              hero into it:
            </p>
            <CopyText text={TEST_HERO} label="Copy the hero" />
            <p className={styles.body}>
              A test hero is checked like a real one at creation: name rules, attributes within the budgets, real
              items. Now let Start read him - {code("$char")} is the party, {code("$char[0]")} its first hero:
            </p>
            <p className={styles.body}>
              {code('$char[0].name looks around. <<if $char[0].equipment.includes("rope")>>A rope!<<else>>No rope.<</if>>')}
            </p>
            <p className={styles.body}>
              {code('"rope"')} asks for any rope; {code('"rope_2"')} for one of tier 2 or better. Test it: the editor
              checks the hero first and plays with him. The TestCharacters scene never becomes part of the story.
              {" "}
              {pressCheck}
            </p>
          </>
        ),
      },
      party: {
        body: (
          <>
            <p className={styles.body}>
              A party has two to four heroes, leader first. Set {code("<<set $meta_maxCharNum to 3>>")} in StoryInit
              - the largest party your story takes - and add a second hero to TestCharacters: copy Grimjaw&apos;s{" "}
              {code("{ ... }")}, put a comma between the two and change the name.
            </p>
            <p className={styles.body}>
              {code("<<for _i, _c range $char>>_c.name nods. <</for>>$lead.name leads the way.")}
            </p>
            <p className={styles.body}>
              {code("<<for>>")} goes through every hero, {code("_c")} being one after the other.{" "}
              {code("$lead")} is short for the leader, {code("$char[0]")}; {code("$char.length")} says how many came.
              A story never knows who will come: write it for one hero and for four. {pressCheck}
            </p>
          </>
        ),
      },
      legend: {
        body: (
          <>
            <p className={styles.body}>
              Back to one hero: take the second out of TestCharacters, and give Grimjaw a Legend value -{" "}
              {code('"mercy": 30')} after his equipment, with a comma. Whole numbers from 0 to 100; in a pair like
              mercy and cruelty only one side is above 0.
            </p>
            <p className={styles.body}>
              {code("<<if $lead.mercy gt 20>>You spare him.<<set $lead.mercy += 2>><<else>>You strike.<<set $lead.cruelty += 2>><</if>>")}
            </p>
            <p className={styles.body}>
              A story may change two Legend pairs, at most 10 points each, with {code("+=")} and {code("-=")}. In
              Test the change carries on to the next scene; anything else written into {code("$lead")} is gone
              there. A real run moves the numbers less: high values grow slowly, and a story&apos;s points are
              spent once per hero. {pressCheck}
            </p>
            {walletNote}
          </>
        ),
      },
    },
  },
  "write-once": {
    intro: (
      <>
        A line that belongs in many scenes is written once. Before the check reads your story, the server pastes
        it in wherever you use it - and players play the story pasted that way.
      </>
    ),
    steps: {
      include: {
        body: (
          <>
            <p className={styles.body}>
              Add a scene called <strong>Party</strong> with a line or two, such as{" "}
              {code("Your companions follow you in silence.")} No link leads there. Then pull it into two scenes
              where it fits:
            </p>
            <p className={styles.body}>{code('<<include "Party">>')}</p>
            <p className={styles.body}>
              A scene that is only pulled in, and that nothing leads to, is a part of others: it needs no way on and
              no ending. Test it - Party&apos;s lines show where the include stands. {pressCheck}
            </p>
          </>
        ),
      },
      frame: {
        body: (
          <>
            <p className={styles.body}>
              Two scenes are pulled in everywhere by themselves: <strong>PassageHeader</strong> before and{" "}
              <strong>PassageFooter</strong> after every scene the player sees, Retreat and LastResort too. Add a
              PassageFooter with one line, such as {code("The wind howls over the moor.")}
            </p>
            <p className={styles.body}>
              Keep links out of them: a link there is a way on from every scene, your endings too - and an ending
              must lead nowhere. {pressCheck}
            </p>
          </>
        ),
      },
      widget: {
        body: (
          <>
            <p className={styles.body}>
              A widget is a command of your own. Add a scene, give it the tag {code("widget")} ({btn("+ Tag")})
              and define it there - the scene holds nothing else:
            </p>
            <p className={styles.body}>{code('<<widget "hurt">>You lose _args[0] torches.<</widget>>')}</p>
            <p className={styles.body}>
              Call it in two scenes with the value written out: {code("<<hurt 2>>")}. Inside the widget,{" "}
              {code("_args[0]")} is the first value, {code("_args[1]")} the second. Written out means a number,{" "}
              {code('"quoted text"')}, {code("true")} or {code("false")}: a value held in a variable (
              {code("<<hurt $n>>")}) can&apos;t be pasted, and the story waits.
            </p>
            <p className={styles.body}>
              Up to 3 deep - a widget that calls a widget that pulls in a scene - and never calling itself. With
              everything pasted in, a scene holds at most 64 KB and the story 512 KB. {pressCheck}
            </p>
            {walletNote}
          </>
        ),
      },
    },
  },
  "full-check": {
    intro: (
      <>
        Before your first submit, the whole check: what refuses a story, what makes it wait, and what is only a
        note.
      </>
    ),
    steps: {
      refusals: {
        body: (
          <>
            <p className={styles.body}>
              The Quest check now runs the full submit check on your story, its pictures included - everything a
              submit reads except your account&apos;s own rules (one free story, the review window).
            </p>
            <p className={styles.body}>
              A refusal means a submit won&apos;t go through. The answer lists the first five word for word: fix
              them, check again, until nothing is refused. {pressCheck}
            </p>
          </>
        ),
      },
      waiting: {
        body: (
          <>
            <p className={styles.body}>
              A story can pass and still wait: for JavaScript, a command the rules don&apos;t read, or something the
              platform can&apos;t play yet. It reaches the reviewers but can&apos;t go live until there are rules
              for it - a long wait.
            </p>
            <p className={styles.body}>
              Notes never hold a story; leave them if they are what you meant. Make nothing wait, and your story
              is quick to review. {pressCheck}
            </p>
            {walletNote}
          </>
        ),
      },
    },
  },
  "key-to-wallet": {
    intro: (
      <>
        Set 4 starts with your first real submit, and a submit needs a wallet. On a free login, move your key into one
        now: your heroes, stories and stars come along. With a wallet already, press {btn("Finish")} twice.
      </>
    ),
    steps: {
      words: {
        body: (
          <>
            <p className={styles.body}>
              Open {away("/guide/wallet", "Keep your heroes")}. Under <strong>Moving your key</strong> it shows your
              key&apos;s 12 words: a wallet imports them as an account with the very same address, so everything
              you made stays yours.
            </p>
            <p className={styles.body}>
              Write the words down, put them into a wallet, then press {btn("Finish")}.
            </p>
          </>
        ),
      },
      signed: {
        body: (
          <>
            <p className={styles.body}>
              Log out (top right), log in with the wallet&apos;s account and press {btn("Finish")}.
            </p>
            <p className={styles.body}>
              With a wallet you can submit, trade in the market and give the gifts of the sky to your heroes - a free
              login gives none away. The quest stars past your first 16 join your heroes&apos; skies too: open a
              hero&apos;s star map to give them.
            </p>
          </>
        ),
      },
    },
  },
};
