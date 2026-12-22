"use client";

import { useState, useRef, useEffect } from "react";
import Link from "next/link";
import { PageVersionTag } from "../../main/PageVersionTag";
import styles from "../page.module.css";
import h from "@/app/styles/headings.module.css";
import fold from "@/app/styles/fold.module.css";
import ImageGallery from "../ImageGallery";
import PcOnlyLink from "../PcOnlyLink";
import { LEGEND_STATS } from "@/app/lib/legend";
import Embers from "@/app/main/embers/Embers";
import { initialParagraph } from "@/app/lib/initialFont";
// The World page's "On this page" box, its look shared rather than copied.
import world from "../world/page.module.css";
import Handbook from "./Handbook";
import SkillsAndGear from "./SkillsAndGear";
import hb from "./handbook.module.css";

// The integrated Twine editor, served under /twine/ in both dev (Next proxies to
// the vite dev server started by `npm run dev`) and production (static build).
const STORY_EDITOR_URL = "/twine/";

function randomizeText(text: string): string {
  return text.replace(/\{([^}]+)\}/g, (match) => {
    const options = match.slice(1, -1).split(' | ');
    return options[Math.floor(Math.random() * options.length)];
  });
}

const FLIRT_LINES = [
  "She wears a {crimson | deep wine | blood-red} {silk gown | satin robe | velvet dress} that clings to her skin like {rose petals | spilled wine | liquid shadow}, each breath she takes demanding the fabric's surrender.",
  "The fabric drapes loose and deliberate, unbuttoned at the throat to reveal the curve of her collarbone, while the scent of {rose petals | scattered silk scarves | perfumed oils} mingles with the warmth radiating from her skin.",
  "A {gold | silver | pearl} pendant hangs low at her collarbone, catching light from {multiple candles | brazier flames | hanging lanterns} and drawing your eye to where her pulse quickens.",
  "Her hair falls {unbound | loosely braided | tumbling past her shoulders}, damp at the nape, intertwined with {silk ribbons | golden threads | fresh flowers} that frame her face like an invitation."
];

// Your Legend: ten reputation axes, rows in pairs (the table frames each pair).
// Every character carries each name in lower case (in stories $lead.mercy),
// 0-100. Both names of a pair can be used; the engine keeps every pair as one
// scale, so only one side of it is ever above 0. Each row says what the name is
// and how it plays in a story (app/lib/legend.ts). This is the one place for what
// each name means: the Guide shows players only two heroes' bars (decided 2026-12-22).
const STORY_STATS = LEGEND_STATS;

// The folds in "On this page": the key ?section= opens, the id a #link opens.
const WRITING_SECTIONS = [
  { key: "guidelines", id: "story-guidelines", name: "Story Guidelines" },
  { key: "romance", id: "romance-and-minne", name: "Romance & Minne" },
  { key: "writing", id: "story-scenes", name: "Story scenes" },
  { key: "images", id: "image-sets", name: "Image sets" },
  { key: "skills", id: "skills-and-gear", name: "Skills and gear" },
  { key: "elements", id: "optional-elements", name: "Optional elements" },
];
const REFERENCE_SECTIONS = [
  { key: "storyimpact", id: "the-legend", name: "Your Legend" },
  { key: "echoes", id: "echoes", name: "Echoes of the Past" },
];

const LEGEND_PREVIEWS = [
  {
    heading: "No Reputation",
    image: "/images/create/legend-1.jpg",
    alt: "City gates, no stats",
    text: "The gate guards eye you like any other traveler and ask to pay a toll before entering the city.",
    choices: [
      { label: "Greet and walk to the front gate" },
      { label: "Walk to the west gate" },
    ],
  },
  {
    heading: "Obscurity known",
    image: "/images/create/legend-2.jpg",
    alt: "City gates, Obscurity known (Obscurity 30 or more)",
    text: "The gate guards eye you like any other traveler and ask to pay a toll before entering the city.",
    choices: [
      { label: "Greet and walk to the front gate" },
      { label: "Walk to the west gate" },
      { label: "Slip in through the smugglers' tunnel" },
    ],
  },
  {
    heading: "Fame or Infamy known",
    image: "/images/create/legend-3.jpg",
    alt: "City gates, Fame or Infamy known (30 or higher)",
    text: "The gate guards recognize you at once and wave you through with a salute.",
    choices: [
      { label: "Greet the guard and walk through the main gate" },
    ],
  },
];

export default function Storyteller() {
  const [showImageDimensionsPopup, setShowImageDimensionsPopup] = useState(false);


  const [legendSlide, setLegendSlide] = useState(0);
  const [openSection, setOpenSection] = useState<string | null>(null);

  const [randomFlirtLine, setRandomFlirtLine] = useState("");

  useEffect(() => {
    const generateRandomLine = () => {
      const randomIndex = Math.floor(Math.random() * FLIRT_LINES.length);
      setRandomFlirtLine(randomizeText(FLIRT_LINES[randomIndex]));
    };

    generateRandomLine();
    const interval = setInterval(generateRandomLine, 15000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    const interval = setInterval(() => {
      setLegendSlide((i) => (i + 1) % LEGEND_PREVIEWS.length);
    }, 10000);
    return () => clearInterval(interval);
  }, []);

  const guidelinesRef = useRef<HTMLDetailsElement>(null);
  const romanceRef = useRef<HTMLDetailsElement>(null);
  const writingRef = useRef<HTMLDetailsElement>(null);
  const imagesRef = useRef<HTMLDetailsElement>(null);
  const echoesRef = useRef<HTMLDetailsElement>(null);
  const storyimpactRef = useRef<HTMLDetailsElement>(null);
  const skillsRef = useRef<HTMLDetailsElement>(null);
  const elementsRef = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const section = params.get("section");
    if (section) setOpenSection(section);
    // A #link to a fold opens it: "On this page", the Handbook's #skills-and-gear, a shared address.
    const openFromHash = () => {
      const id = decodeURIComponent(window.location.hash.slice(1));
      const found = [...WRITING_SECTIONS, ...REFERENCE_SECTIONS].find((section) => section.id === id);
      if (found) setOpenSection(found.key);
    };
    openFromHash();
    window.addEventListener("hashchange", openFromHash);
    return () => window.removeEventListener("hashchange", openFromHash);
  }, []);

  useEffect(() => {
    const refs: { [key: string]: React.RefObject<HTMLDetailsElement | null> } = {
      guidelines: guidelinesRef,
      romance: romanceRef,
      writing: writingRef,
      images: imagesRef,
      echoes: echoesRef,
      storyimpact: storyimpactRef,
      skills: skillsRef,
      elements: elementsRef,
    };

    if (openSection && refs[openSection]?.current) {
      setTimeout(() => {
        refs[openSection]?.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 0);
    }
  }, [openSection]);
  return (
    <div className={`${styles.page} ${styles.sidesPage} ${hb.toolsPage}`}>
      <Embers />
      <section className={`${styles.guidelines} ${hb.toolsSection}`}>
        <h1 className={h.pageTitle}>Tools for Creators</h1>

        {/* From 1100px two halves on top: the opening words with their initial and what is
            folded below on the left, "On this page" and the editor button on the right; then
            the folds in two columns, each under its own engine picture and a few words -
            writing on the left (Story Guidelines to Optional elements), what stays with the
            hero on the right (Your Legend, Echoes, the Handbook). The Wudlands Engine picture
            that opened the page is the Create page's now (2026-12-22), not shown twice. On a
            phone one column in that order (handbook.module.css, .toolsTop, .toolsColumns). */}
        <div className={hb.toolsTop}>
        <div className={hb.toolsOpening}>
        <p className={`${styles.authorIntro} ${initialParagraph}`}>
          <strong>Imagine a world, create an immersive experience.</strong> Set its mood, sketch its dangers, map the
          choices that lead through it and gather the images that bring it to life. Feed it to the Wudlands engine,
          and wanderers will walk it with their own heroes and carry it with them forever.
        </p>

        <p className={styles.body}>
          Everything you need is folded below: first how to write your tale and dress it in pictures, then what it
          leaves on the heroes who walk it, and the Handbook, level by level. Open a fold when you need it.
        </p>
        </div>

        <div className={hb.toolsContents}>
        <nav className={`${world.toc} ${hb.toolsToc}`} aria-label="On this page">
          <p className={world.tocTitle}>On this page</p>
          <div className={hb.tocGroups}>
            <div>
              <p className={hb.tocGroup}>Writing</p>
              <ul className={world.tocList}>
                {WRITING_SECTIONS.map((section) => (
                  <li key={section.id}>
                    <a href={`#${section.id}`} className={world.tocLink} onClick={() => setOpenSection(section.key)}>
                      {section.name}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <p className={hb.tocGroup}>Reference</p>
              <ul className={world.tocList}>
                {REFERENCE_SECTIONS.map((section) => (
                  <li key={section.id}>
                    <a href={`#${section.id}`} className={world.tocLink} onClick={() => setOpenSection(section.key)}>
                      {section.name}
                    </a>
                  </li>
                ))}
                <li>
                  {/* The Handbook opens itself on #handbook (Handbook.tsx); a second click on
                      the same address fires no hashchange, so open it here too. */}
                  <a
                    href="#handbook"
                    className={world.tocLink}
                    onClick={() => {
                      const handbook = document.getElementById("handbook");
                      if (handbook instanceof HTMLDetailsElement) handbook.open = true;
                    }}
                  >
                    Handbook
                  </a>
                </li>
              </ul>
            </div>
          </div>
        </nav>

        <div className={styles.ctaRow}>
          <PcOnlyLink href={STORY_EDITOR_URL} what="story editor" newTab className={styles.editorCta}>
            Open full editor
          </PcOnlyLink>
        </div>
        </div>
        </div>

        <div className={hb.toolsColumns}>
        <div>
        <div className={styles.imageFrame}>
          <img
            src="/images/create/engine-beyond.jpg"
            alt="The Wudlands Engine"
            className={styles.sectionImage}
          />
        </div>
        <div className={hb.columnLead}>
          <h2 className={h.section}>Write your tale</h2>
          <p className={styles.body}>
            Dark, choice-driven fantasy in the spirit of the old gamebooks. Invent monsters, ruins and forbidden magic,
            anything that serves the story. Every choice leaves a mark, and every tale needs an ending and a way to run.
          </p>
        </div>

        <details id="story-guidelines" ref={guidelinesRef} className={fold.fold} style={{ scrollMarginTop: "4rem" }} open={openSection === "guidelines"}>
          <summary className={fold.summary} onClick={(e) => {
            e.preventDefault();
            setOpenSection(openSection === "guidelines" ? null : "guidelines");
          }}>Story Guidelines</summary>
          <div className={fold.body}>

        <div className={styles.imageFrame}>
          <img
            src="/images/create/createstory.jpg"
            alt="A magic book with a glowing red cover, open to a page with a quill pen poised above it. The text on the page reads: &apos;Create your own story in the Wudlands.&apos;"
            className={styles.sectionImage}
          />
        </div>

        <table className={styles.table}>
          <thead>
            <tr>
              <th>Topic</th>
              <th>Guideline</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Game Style</td>
              <td>Dark, choice-based fantasy adventure with an old-school dungeon crawling feel. Atmosphere and tension come first.</td>
            </tr>
            <tr>
              <td>Core Focus</td>
              <td>Every story must center on a clear, driven storyline. Open sandboxes without narrative direction are not accepted.</td>
            </tr>
            <tr>
              <td>Player Experience</td>
              <td>Dangerous, immersive, and sometimes deadly — but always meaningful. Failure should feel earned, not arbitrary.</td>
            </tr>
            <tr>
              <td>Choices Matter</td>
              <td>Every significant decision must lead to real consequences. Choices that change nothing undermine the experience.</td>
            </tr>
            <tr>
              <td>Story Structure</td>
              <td>Branching paths, loops, and various scene relationships are allowed and encouraged. Stories do not need to be linear.</td>
            </tr>
            <tr>
              <td>Adventure Dependencies</td>
              <td>Stories may require other adventures to be completed first. Finishing one adventure (reaching one of its own endings, not running away) can unlock one or more others, as declared by the creator.</td>
            </tr>
            <tr>
              <td>Default Entry</td>
              <td><span className={styles.code}>Start</span> is the scene id where every new session begins. It also acts as the non-error fallback when a requested scene cannot be resolved under normal conditions. It must exist in the scene map and must provide a path toward the retreat.</td>
            </tr>
            <tr>
              <td>Retreat</td>
              <td><span className={styles.code}>Retreat</span> is the primary voluntary exit. It can be a single scene marked <span className={styles.code}>{`<<set $isEnding to "failure">>`}</span>, or a story of its own that branches into several scenes with several endings, each of them a failure (<span className={styles.code}>{`"failure"`}</span> or a named one): running away is a failure like any other. It needs at least one ending and stays separate from the main story. Only the Run away button opens it: no scene may lead to it. Whether players can reach it is set by <span className={styles.code}>$meta_allowRunAway</span> (see Restricted).</td>
            </tr>
            <tr>
              <td>Combat Scenes</td>
              <td>In most combat scenes the player can still retreat, though the author may impose consequences — injury, lost items, narrative fallout — for choosing to flee. Taking the retreat away (see Restricted) is fair only when the story has clearly forewarned the danger through warnings, environmental cues, or an explicit threat of ambush, and the player had a chance to prepare or withdraw before the fight begins.</td>
            </tr>
            <tr>
              <td>Restricted</td>
              <td><span className={styles.code}>$meta_allowRunAway</span> controls the retreat button. It is required in <span className={styles.code}>StoryInit</span>, where <span className={styles.code}>$meta_allowRunAway: true</span> allows running away in every scene. A scene without a retreat sets <span className={styles.code}>{`<<set $meta_allowRunAway to false>>`}</span> in its own text, outside any <span className={styles.code}>{"<<if>>"}</span>, never from a click. That holds only for that scene: the next one offers Run away again by itself. Any scene may switch it off; a player held there can always leave by Break the thread.</td>
            </tr>
            <tr>
              <td>Missing Scene Fallback</td>
              <td>If a scene cannot be found, the engine redirects to the story&apos;s <span className={styles.code}>LastResort</span> scene. 
              It must be marked <span className={styles.code}>{`<<set $isEnding to "lastresort">>`}</span>, which gives the player the run back: only an ending of the main story (<span className={styles.code}>{`"success"`}</span> or <span className={styles.code}>{`"failure"`}</span>) counts as a playthrough.</td>
            </tr>
            <tr>
              <td>Survival</td>
              <td>Hunger, thirst, exhaustion, wounds, disease, and harsh weather may be used to deepen tension, never as busywork. They must serve the story.</td>
            </tr>
            <tr>
              <td>Shelter</td>
              <td>No base-building and no safe home inside a story: a cave against the storm or a barricaded inn may hold for a night, never for good.</td>
            </tr>

            <tr>
              <td>Creative Freedom</td>
              <td>Creators may invent anything — monsters, factions, magic systems, strange worlds — as long as it serves the adventure.</td>
            </tr>
            <tr>
              <td>Rule of Thumb</td>
              <td>If it does not strengthen the story, the tension, or the atmosphere, it should not be in the contribution.</td>
            </tr>
          </tbody>
        </table>

          </div>
        </details>

        <details id="romance-and-minne" ref={romanceRef} className={fold.fold} style={{ scrollMarginTop: "4rem" }} open={openSection === "romance"}>
          <summary className={fold.summary} onClick={(e) => {
            e.preventDefault();
            setOpenSection(openSection === "romance" ? null : "romance");
          }}>Romance &amp; Minne</summary>
          <div className={fold.body}>

        {/* ── Story Elements ─────────────────────────────────────── */}

        <p className={styles.body}>
          The Wudlands draws on the fantasy of the 1980s and 1990s: Fighting Fantasy, early D&amp;D modules, the
          illustrated gamebooks. Its gender roles and romantic archetypes come with it: mysterious seductresses, lone
          adventurers, power rooted in class or magic, as <span className={styles.highlight}>vintage atmosphere</span>{" "}
          with the charm and the limits of its era.
        </p>

        <div className={styles.imageFrame}>
          <img
            src="/images/create/minne.jpg"
            alt="A knight kneels before a noble lady in a candlelit castle hall — courtly love in the tradition of Minne."
            className={`${styles.sectionImage} ${styles.imageNoFilter}`}
          />
        </div>

        <p className={styles.body}>
          At its heart lies <span className={styles.highlight}>Minne</span>, the courtly love of the Minnesingers: a
          wandering hero pledges devotion to a noble lady, often unattainable, and undertakes trials in her name. She
          holds power through honour, favour and the withholding of affection. It is atmosphere, not instruction.
        </p>

        <p className={styles.body}>
          Romance may bring flirtation, seduction, courtly intrigue and morally ambiguous power. Give it weight: a kiss
          earned through three nights of danger means more than one handed out freely. Writers who prefer no romance
          are free to leave it out.
        </p>

          </div>
        </details>

        <details id="story-scenes" ref={writingRef} className={fold.fold} style={{ scrollMarginTop: "4rem" }} open={openSection === "writing"}>
          <summary className={fold.summary} onClick={(e) => {
            e.preventDefault();
            setOpenSection(openSection === "writing" ? null : "writing");
          }}>Story scenes</summary>

        {/* ── Story Elements ─────────────────────────────────────── */}
        <div className={fold.body}>
          <p className={styles.body}>
            Every story is a <span className={styles.code}>.twee</span> file of scenes and choices, with pictures that give
            them presence. Once submitted it waits seven Days of Grace, in which you can still change it; then a reviewer
            reads it, and once approved it goes on the shelf.
          </p>

          <ul className={styles.body}>
            <li>Every ending of the main story sets <span className={styles.code}>{`<<set $isEnding to "success">>`}</span> or <span className={styles.code}>{`"failure"`}</span>, optionally with a name (<span className={styles.code}>{`"success:dragon_slain"`}</span>), and at least one is a success.</li>
            <li>Every ending except <span className={styles.code}>LastResort</span> is listed once in <span className={styles.code}>StoryInit</span>: <span className={styles.code}>{`<<set $meta_endings to ["success:title:won_baron_title", "failure:ran_away"]>>`}</span>.</li>
            <li>A <span className={styles.code}>Retreat</span> can be a short story in itself but finally leads to a node with <span className={styles.code}>{`<<set $isEnding to "failure">>`}</span>; only the Run away button opens it, no scene may lead there.</li>
            <li>The <span className={styles.code}>LastResort</span> must be marked <span className={styles.code}>{`<<set $isEnding to "lastresort">>`}</span>.</li>
            <li>Every other scene must contain <span className={styles.code}>[[jumpTo]]</span> decisions.</li>
            <li>A scene with <span className={styles.code}>{`<<set $meta_allowRunAway to false>>`}</span> has no retreat option.</li>
          </ul>
        </div>
        </details>

        <details id="image-sets" ref={imagesRef} className={fold.fold} style={{ scrollMarginTop: "4rem" }} open={openSection === "images"}>
          <summary className={fold.summary} onClick={(e) => {
            e.preventDefault();
            setOpenSection(openSection === "images" ? null : "images");
          }}>Image sets</summary>
          <div className={fold.body}>

        <p className={styles.body}>
          Each scene may reference one image, displayed above the scene text. Not required for every scene,
          but they strongly reinforce atmosphere.
        </p>

        <h3 className={`${h.sub} ${h.muted}`}>Image Dimensions and Story Design</h3>

        <p className={styles.body}>
          The aspect ratio affects how much space remains for text and choices. Choose dimensions based on each scene&apos;s pacing.
        </p>

        <button
          onClick={() => setShowImageDimensionsPopup(true)}
          style={{
            marginBottom: "1.5rem",
            padding: "0.75rem 1.5rem",
            background: "var(--c-surface-2)",
            color: "var(--c-text)",
            border: "2px solid var(--c-muted)",
            cursor: "pointer",
            fontSize: "0.9rem",
            letterSpacing: "0.1em",
            transition: "all 0.2s",
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.background = "var(--c-muted)";
            e.currentTarget.style.color = "var(--c-bg)";
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.background = "var(--c-surface-2)";
            e.currentTarget.style.color = "var(--c-text)";
          }}
        >
          [ View image dimension preview ]
        </button>

        {showImageDimensionsPopup && (
          <div
            style={{
              position: "fixed",
              top: 0,
              left: 0,
              width: "100%",
              height: "100%",
              background: "rgba(0, 0, 0, 0.85)",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              zIndex: 1000,
              cursor: "pointer",
            }}
            onClick={() => setShowImageDimensionsPopup(false)}
          >
            <div
              style={{
                background: "var(--c-bg)",
                padding: "2rem",
                maxWidth: "90%",
                maxHeight: "90vh",
                overflow: "auto",
                border: "2px solid var(--c-accent)",
                cursor: "pointer",
              }}
              onClick={() => setShowImageDimensionsPopup(false)}
            >
              <img
                src="/images/create/ScreenImageSizes.jpg"
                alt="Diagram showing five different mobile phone screen layouts with different image aspect ratios: 16:9 (landscape), 3:2, 1:1 (square), 2:3 (portrait), and 4:5 (tall portrait). Green areas represent image space, gray areas represent space available for text and buttons."
                style={{ maxWidth: "100%", height: "auto" }}
              />
              <p
                style={{
                  textAlign: "center",
                  marginTop: "1rem",
                  color: "var(--c-muted)",
                  fontSize: "0.8rem",
                  letterSpacing: "0.1em",
                }}
              >
                click to close
              </p>
            </div>
          </div>
        )}

        <p className={styles.body}>
          <span className={styles.highlight}>Landscape (16:9, 3:2)</span> — best for narrative passages, complex choices, vast vistas.
          <span className={styles.highlight}> Portrait (1:1, 2:3, 4:5)</span> — prioritizes the image for character moments, close-ups, intimate encounters.
          Vary ratios throughout your story to pace the visual rhythm.
        </p>

        <p className={styles.body}>
          Use at least <span className={styles.code}>600 × 340 px</span> so a picture stays sharp. Dark and painterly,
          never a bright render or a photograph, and no text painted in.
        </p>

        <p className={styles.body}>
          <span className={styles.highlight}>The one exception is your story&apos;s cover</span>, the picture in{" "}
          <span className={styles.code}>StoryInit</span>: paint the title on it. The{" "}
          <Link href="/library" className={styles.inlineLink}>Library</Link> shows the cover alone, upright (3:4 or 2:3)
          fits best. Keep about <span className={styles.highlight}>100 px</span> free at the top and the bottom: the time left runs at the
          top, your wallet address stands at the bottom.
        </p>

        <table className={styles.fieldTable}>
          <thead>
            <tr><th>Type</th><th>Value</th><th>Notes</th></tr>
          </thead>
          <tbody>
            <tr><td>Format</td><td>.jpg / .webp / .png</td><td>Stored as WebP; other types not supported</td></tr>
            <tr><td>Width</td><td>600 px</td><td>Larger pictures are scaled down, smaller ones are not enlarged</td></tr>
            <tr><td>File size</td><td>No limit to worry about</td><td>The editor shrinks each picture to about 200 KB on upload</td></tr>
            <tr><td>Naming</td><td>scene_num.jpg / id.jpg</td><td>free naming choice</td></tr>
            <tr><td>Style</td><td>Dark fantasy art</td><td>Painterly, desaturated, atmospheric</td></tr>
            <tr><td>Required</td><td>No</td><td>Images are optional per scene but at least a title image is strongly recommended.</td></tr>
          </tbody>
        </table>


        {/* 2b — CSS Style Preview */}
        <h3 className={`${h.sub} ${h.muted}`}>CSS Image Style Preview</h3>

        <p className={styles.body}>
          Available <span className={styles.code}>image_style</span> presets applied to sample images.
          Click to enlarge. Use filters sparingly — a well-chosen image makes a scene memorable.
        </p>

        <ImageGallery />

          </div>
        </details>

        <details id="skills-and-gear" ref={skillsRef} className={fold.fold} style={{ scrollMarginTop: "4rem" }} open={openSection === "skills"}>
          <summary className={fold.summary} onClick={(e) => {
            e.preventDefault();
            setOpenSection(openSection === "skills" ? null : "skills");
          }}>Skills and gear</summary>
          <div className={fold.body}>
            <SkillsAndGear />
          </div>
        </details>

        {/* What stories may use, and what is still coming: a fold like the others (?section=elements). */}
        <details id="optional-elements" ref={elementsRef} className={fold.fold} style={{ scrollMarginTop: "4rem" }} open={openSection === "elements"}>
          <summary className={fold.summary} onClick={(e) => {
            e.preventDefault();
            setOpenSection(openSection === "elements" ? null : "elements");
          }}>Optional elements</summary>
          <div className={fold.body}>
          <p className={styles.body}>
            Here you find optional elements to enrich your stories. Only the active
            elements (marked with the <img src="/images/create/feature-active.png" alt="wax seal" title="active" style={{ height: "1.8rem", width: "auto", display: "inline", verticalAlign: "middle", marginLeft: "0.25rem", marginRight: "0.25rem" }} /> wax seal) are available for use in stories.
          </p>

          <div style={{ marginTop: "1.5rem", marginBottom: "1.5rem", display: "flex", flexDirection: "column", gap: "1rem" }}>

           <div style={{ display: "flex", gap: "1rem", alignItems: "flex-start" }}>
              <img src="/images/create/feature-active.png" alt="Idea" title="idea" style={{ height: "2rem", width: "auto", flexShrink: 0 }} />
              <div>
                <strong>Carrying capacity</strong><br /><span style={{ fontSize: "0.9rem", color: "var(--c-text-3)" }}>Slot based inventory system allowing characters to carry a limited number of items.</span>
              </div>
            </div>
            <div style={{ display: "flex", gap: "1rem", alignItems: "flex-start" }}>
              <img src="/images/create/feature-active.png" alt="Idea" title="idea" style={{ height: "2rem", width: "auto", flexShrink: 0 }} />
              <div>
                <strong>Random Scene Choices</strong><br /><span style={{ fontSize: "0.9rem", color: "var(--c-text-3)" }}>Random scene selection can create unique and unpredictable experiences for players. 
                  Some events only happen rarely. Others create a unique flow through the narrative.</span>
              </div>
            </div>
            <div style={{ display: "flex", gap: "1rem", alignItems: "flex-start" }}>
              <img src="/images/create/feature-progress.png" alt="Progress" title="progress" style={{ height: "2rem", width: "auto", flexShrink: 0 }} />
              <div>
                <strong>Foraging</strong><br /><span style={{ fontSize: "0.9rem", color: "var(--c-text-3)" }}>Foraging moves into your stories: a scene that fits can send the party out to gather raw materials for crafting. Each soul draws from its own sites that slowly run dry,
                  and nights outside bring weather, worn gear, and sometimes a surprise find.</span>
              </div>
            </div>
            <div style={{ display: "flex", gap: "1rem", alignItems: "flex-start" }}>
              <img src="/images/create/feature-active.png" alt="Progress" title="progress" style={{ height: "2rem", width: "auto", flexShrink: 0 }} />
              <div>
                <strong>Your Legend: Reputation</strong><br /><span style={{ fontSize: "0.9rem", color: "var(--c-text-3)" }}>Every deed is carved into the eternal record — your deeds shape how the world remembers you, from whispered legend to feared name</span>
              </div>
            </div>
            <div style={{ display: "flex", gap: "1rem", alignItems: "flex-start" }}>
              <img src="/images/create/feature-active.png" alt="Idea" title="idea" style={{ height: "2rem", width: "auto", flexShrink: 0 }} />
              <div>
                <strong>Market Trading</strong><br /><span style={{ fontSize: "0.9rem", color: "var(--c-text-3)" }}>Item selection and trading in markets, allowing adventurers to exchange goods</span>
              </div>
            </div>
            

            <hr style={{ border: "none", borderTop: "1px solid var(--c-line)", margin: "0" }} />

            <div style={{ display: "flex", gap: "1rem", alignItems: "flex-start" }}>
              <img src="/images/create/feature-progress.png" alt="Progress" title="progress" style={{ height: "2rem", width: "auto", flexShrink: 0 }} />
              <div>
                <strong>Echoes of the past</strong><br /><span style={{ fontSize: "0.9rem", color: "var(--c-text-3)" }}>Powerful figures bound to you by devotion and desire — lovers, rivals, sworn enemies in matters of passion</span>
              </div>
            </div>
            <div style={{ display: "flex", gap: "1rem", alignItems: "flex-start" }}>
              <img src="/images/create/feature-progress.png" alt="Idea" title="idea" style={{ height: "2rem", width: "auto", flexShrink: 0 }} />
              <div>
                <strong>Vital Status</strong><br /><span style={{ fontSize: "0.9rem", color: "var(--c-text-3)" }}>Track special conditions of characters throughout their journey</span>
              </div>
            </div>
            <div style={{ display: "flex", gap: "1rem", alignItems: "flex-start" }}>
              <img src="/images/create/feature-progress.png" alt="Idea" title="idea" style={{ height: "2rem", width: "auto", flexShrink: 0 }} />
              <div>
                <strong>Availability</strong><br /><span style={{ fontSize: "0.9rem", color: "var(--c-text-3)" }}>Track character status with countdown timers in character preview — free, ready, working, travelling, or imprisoned — showing when they are available again.</span>
              </div>
            </div>
            <div style={{ display: "flex", gap: "1rem", alignItems: "flex-start" }}>
              <img src="/images/create/feature-progress.png" alt="Idea" title="idea" style={{ height: "2rem", width: "auto", flexShrink: 0 }} />
              <div>
                <strong>Story Effects</strong><br /><span style={{ fontSize: "0.9rem", color: "var(--c-text-3)" }}>Local in-adventure values that exist only within the context of the running adventure, be it hunger, thirst, cold</span>
              </div>
            </div>

            <hr style={{ border: "none", borderTop: "1px solid var(--c-line)", margin: "0" }} />
            
            <div style={{ display: "flex", gap: "1rem", alignItems: "flex-start" }}>
              <img src="/images/create/feature-idea.png" alt="Idea" title="idea" style={{ height: "2rem", width: "auto", flexShrink: 0 }} />
              <div>
                <strong>Creatures</strong><br /><span style={{ fontSize: "0.9rem", color: "var(--c-text-3)" }}>Monsters, beasts, and NPCs that inhabit your stories — enemies to face, allies to befriend, and characters that shape the narrative</span>
              </div>
            </div>
            <div style={{ display: "flex", gap: "1rem", alignItems: "flex-start" }}>
              <img src="/images/create/feature-idea.png" alt="Idea" title="idea" style={{ height: "2rem", width: "auto", flexShrink: 0 }} />
              <div>
                <strong>Prove Your Abilities</strong><br /><span style={{ fontSize: "0.9rem", color: "var(--c-text-3)" }}>Skill and crafting checks that separate the lucky from the truly capable</span>
              </div>
            </div>
            <div style={{ display: "flex", gap: "1rem", alignItems: "flex-start" }}>
              <img src="/images/create/feature-idea.png" alt="Idea" title="idea" style={{ height: "2rem", width: "auto", flexShrink: 0 }} />
              <div>
                <strong>Forged together</strong><br /><span style={{ fontSize: "0.9rem", color: "var(--c-text-3)" }}>Legendary works built through cooperation, trust, and shared purpose — bridges, sky vessels, and sailships created by fellowships working together</span>
              </div>
            </div>
            <div style={{ display: "flex", gap: "1rem", alignItems: "flex-start" }}>
              <img src="/images/create/feature-idea.png" alt="Idea" title="idea" style={{ height: "2rem", width: "auto", flexShrink: 0 }} />
              <div>
                <strong>Magic</strong><br /><span style={{ fontSize: "0.9rem", color: "var(--c-text-3)" }}>Arcane forces, pagan rites, ancient spells, and forbidden lore waiting to reshape fate</span>
              </div>
            </div>
            <div style={{ display: "flex", gap: "1rem", alignItems: "flex-start" }}>
              <img src="/images/create/feature-idea.png" alt="Idea" title="idea" style={{ height: "2rem", width: "auto", flexShrink: 0 }} />
              <div>
                <strong>Saving Throws</strong><br /><span style={{ fontSize: "0.9rem", color: "var(--c-text-3)" }}>Moments of desperation where luck and will decide if you survive the impossible</span>
              </div>
            </div>
            <div style={{ display: "flex", gap: "1rem", alignItems: "flex-start" }}>
              <img src="/images/create/feature-idea.png" alt="Idea" title="idea" style={{ height: "2rem", width: "auto", flexShrink: 0 }} />
              <div>
                <strong>Classes</strong><br /><span style={{ fontSize: "0.9rem", color: "var(--c-text-3)" }}>Distinct paths that define your character — warrior, scholar, rogue, or beyond</span>
              </div>
            </div>
          </div>

          </div>
        </details>
        </div>

        <div>
        <div className={styles.imageFrame}>
          <img
            src="/images/create/wudland-engine2.jpg"
            alt="The Wudlands Engine"
            className={styles.sectionImage}
            style={{ border: "1px solid var(--c-muted)" }}
          />
        </div>
        <div className={hb.columnLead}>
          <h2 className={h.section}>What stays with the hero</h2>
          <p className={styles.body}>
            A tale doesn&apos;t end when it closes. It can move a hero&apos;s Legend, bring back a lover or a rival from
            an earlier story and test the skills they carry. The Handbook holds every rule, level by level.
          </p>
        </div>

        <details id="the-legend" ref={storyimpactRef} className={`${fold.fold} ${fold.crimson}`} style={{ scrollMarginTop: "4rem" }} open={openSection === "storyimpact"}>
          <summary className={fold.summary} onClick={(e) => {
            e.preventDefault();
            setOpenSection(openSection === "storyimpact" ? null : "storyimpact");
          }}>Your Legend</summary>
          <div className={fold.body}>

        <p className={styles.body}>
          Every decision leaves a mark that follows the hero from story to story. Ten pairs, a bright side and a dark
          one: what each name is, and how it plays out in a story.
        </p>

        <table className={`${styles.table} ${hb.legendTable}`}>
          <thead>
            <tr>
              <th>Stat</th>
              <th>What it is</th>
              <th>In-story Use</th>
            </tr>
          </thead>
          <tbody>
            {STORY_STATS.map((row, index) => (
              <tr key={row.stat} data-pair={Math.floor(index / 2)} className={hb.statRow}>
                <td className={styles.statName} style={{ whiteSpace: "nowrap" }}>
                  {row.stat}
                  <span className={styles.code} style={{ marginLeft: "0.75rem" }}>{row.stat.toLowerCase()}</span>
                </td>
                <td>{row.description}.</td>
                <td>{row.storyUse}.</td>
              </tr>
            ))}
          </tbody>
        </table>

        <p className={styles.body}>
          The legend follows a few simple rules:
        </p>

        <ul className={styles.body}>
          <li><strong>Opposites share one scale.</strong> Mercy and Cruelty are two ends of the same scale, so a character is never both: raising Cruelty first wears Mercy down to 0. Every pair works this way, Fame and Infamy too.</li>
          <li><strong>High values grow slowly.</strong> Up to 50 a change counts in full; above that it moves half as much, from 70 a third, from 90 a quarter. A step back toward 0 always counts in full: a name is built slowly and lost quickly.</li>
          <li><strong>Some deeds echo.</strong> A quarter of a change carries over: Fame and Infamy raise Renown, Cruelty raises Infamy, Treachery brings Shame, Corruption brings Heresy, Courage brings Fame. An echo never echoes again.</li>
          <li><strong>Focus, and no farming.</strong> A story changes at most two pairs (echoes don&apos;t count), each by at most 10 points per character over all its runs together; once those points are spent, replaying it changes nothing. Foraging only touches Wildkin, by 1 per trip, and never past 25.</li>
          <li><strong>Out of sight, out of mind.</strong> Renown fades slowly, about one point a week, unless new deeds feed it; once it is gone, Obscurity grows instead. Every adventure a hero sets out on adds 1 Renown.</li>
          <li><strong>Bands, not numbers.</strong> 10 whispered, 30 known, 50 heralded, 70 storied, 90 legendary, on either side of a scale.</li>
          <li><strong>Running away is free.</strong> Retreat costs no Legend by default. A story may set a small price there, for example 1 Cowardice; it counts like any other change.</li>
        </ul>

        <p className={styles.body}>
          Scenes read and change each character&apos;s values, such as <span className={styles.code}>$lead.mercy</span>,
          and can branch or gate choices on the bands. The <Link href="#legend" className={styles.inlineLink}>Handbook</Link> below shows how.
</p>

        <p className={styles.body}>
          The preview shows the same city gate for three different legends. Without a reputation the guards
          ask for the toll. With Obscurity known, a hidden way in appears: the smugglers&apos; tunnel. With Fame or
          Infamy known, the guards recognise you and wave you through. A choice that needs a level simply does not
          show until the character reaches it.
        </p>

        <h3 className={`${h.sub} ${h.muted}`}>Scene Preview: {LEGEND_PREVIEWS[legendSlide].heading}</h3>

        <div style={{ display: "grid", maxWidth: "500px", marginTop: "1.5rem" }}>
          {LEGEND_PREVIEWS.map((preview, i) => (
            <div
              key={preview.heading}
              aria-hidden={i !== legendSlide}
              style={{
                gridArea: "1 / 1",
                position: "relative",
                opacity: i === legendSlide ? 1 : 0,
                pointerEvents: i === legendSlide ? "auto" : "none",
                transition: "opacity 0.4s",
                border: "2px solid var(--c-muted)",
                background: "var(--c-surface-2)",
                padding: "2rem",
                color: "var(--c-text)",
                fontFamily: "Georgia, serif",
                lineHeight: "1.8"
              }}
            >

              <img
                src={preview.image}
                alt={preview.alt}
                style={{
                  width: "100%",
                  marginBottom: "1.5rem",
                  border: "1px solid var(--c-muted)"
                }}
              />

              <p style={{ marginBottom: "1.5rem" }}>
                {preview.text}
              </p>

              <div style={{ display: "flex", flexWrap: "wrap", gap: "1rem" }}>
                {preview.choices.map((choice) => (
                  <button
                    key={choice.label}
                    tabIndex={i === legendSlide ? 0 : -1}
                    onMouseEnter={(e) => {
                      e.currentTarget.style.background = "var(--c-muted)";
                      e.currentTarget.style.color = "var(--c-bg)";
                    }}
                    onMouseLeave={(e) => {
                      e.currentTarget.style.background = "var(--c-raised)";
                      e.currentTarget.style.color = "var(--c-text)";
                    }}
                    style={{
                      flex: preview.choices.length > 1 ? "1 1 45%" : 1,
                      padding: "1rem",
                      background: "var(--c-raised)",
                      border: "2px solid var(--c-muted)",
                      color: "var(--c-text)",
                      cursor: "pointer",
                      fontFamily: "Georgia, serif",
                      fontSize: "0.95rem",
                      transition: "all 0.2s"
                    }}
                  >
                    {choice.label}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>

        <div style={{ display: "flex", justifyContent: "center", gap: "0.5rem", marginTop: "1rem", maxWidth: "500px" }}>
          {LEGEND_PREVIEWS.map((preview, i) => (
            <span
              key={preview.heading}
              style={{
                width: "0.5rem",
                height: "0.5rem",
                borderRadius: "50%",
                background: i === legendSlide ? "var(--c-accent)" : "var(--c-line)"
              }}
            />
          ))}
        </div>

          </div>
        </details>

    <details id="echoes" ref={echoesRef} className={`${fold.fold} ${fold.crimson}`} open={openSection === "echoes"} style={{ scrollMarginTop: "4rem" }}>
          <summary className={fold.summary} onClick={(e) => {
            e.preventDefault();
            setOpenSection(openSection === "echoes" ? null : "echoes");
          }}>Echoes of the Past</summary>
          <div className={fold.body}>

        <p className={styles.body}>
          Relationships persist across adventures. When your story brings in an <strong>important character</strong> (a
          lord, a sorceress, a villain, a temptress), the platform looks into the player&apos;s history: someone of that
          standing they once charmed, scorned or wronged comes back, feelings and all, to whisper secrets or arrive at
          the worst possible moment. If none is found, a new person joins their history. Lean on generic roles to
          connect to the wider world; name your character for a clean slate.
        </p>

        <p className={styles.body}>
          Define <strong>matching requirements</strong> to reuse characters from previous adventures.
          Each criterion is a requirement (<span className={styles.code}>Standing: Legendary</span>)
          or exclusion (<span className={styles.code}>!Shadow</span>). More requirements mean a more specific match.
          <strong> Any criterion left undefined accepts all values.</strong>
          No match found? The role becomes a new person in the player&apos;s history.
        </p>

        <table className={styles.table}>
          <thead>
            <tr>
              <th>Topic</th>
              <th>Levels</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Relationship</td>
              <td>
                <strong>Love</strong> — romantic devotion; shapes decisions through emotion and personal connection.<br />
                <strong>Magic</strong> — arcane knowledge and mystical power; rare, potent, and transformative in action.<br />
                <strong>Warfare</strong> — martial skill and combat proficiency; earned through shared battles and tested valor.<br />
                <strong>Economic</strong> — money moves mountains; convert riches into influence and exclusive paths.<br />
                <strong>Bloodline</strong> — family ties and hereditary bonds; legacy and blood obligation run deeper than choice.<br />
                <strong>Prophecy</strong> — bound by fate itself; a shared prophecy or mystical connection ties your futures together.<br />
                <strong>Knowledge</strong> — information, secrets, and insight; shapes decisions through understanding and foresight.
              </td>
            </tr>
            <tr>
              <td>Gender</td>
              <td>
                <strong>Male</strong> — chivalric rivalry, martial honour, political alliance through strength.<br />
                <strong>Female</strong> — courtly love, inheritance intrigue, social manipulation.<br />
                <strong>Other</strong> — ambiguous, magical, or outside convention; the world does not read them easily.
              </td>
            </tr>
            <tr>
              <td>Race</td>
              <td>
                The bloodline that defines your character. 
                Choose <strong>Common, Mystical, Mixed,</strong> or <strong>Giants</strong> — or 
                specify a particular race like <strong>Tiefling, Human, Goliath </strong> or <strong>Lizardfolk</strong>. Explore the full range 
                 in <a href="/guide#race" style={{ color: "var(--c-accent)", textDecoration: "underline" }}>
                 Races</a> in the Guide.
              </td>
            </tr>
            <tr>
              <td>Morality</td>
              <td>
                <strong>Corrupt</strong> — love and hate are tools; acts only when it profits them.<br />
                <strong>Pragmatic</strong> — the feeling is real but so is caution; acts when the moment is right.<br />
                <strong>Bound</strong> — feeling translates directly into action; driven by code, oath, or unbreakable conviction.
              </td>
            </tr>
            <tr>
              <td>Wealth</td>
              <td>
                <strong>Poor</strong> — no material leverage; harm or help is personal and direct.<br />
                <strong>Comfortable</strong> — coin, shelter, skilled allies, minor bribes.<br />
                <strong>Rich</strong> — funds enemies, buys witnesses, hires soldiers, changes the player&apos;s circumstances entirely.
              </td>
            </tr>
            <tr>
              <td>Standing</td>
              <td>
                <strong>Commoner</strong> — local reach only.<br />
                <strong>Notable</strong> — guild officer, merchant, local lord; leverage across a town or province.<br />
                <strong>Legendary</strong> — noble, warlord, high clergy, royalty; their word reshapes the world.
              </td>
            </tr>
            <tr>
              <td>Affiliation</td>
              <td>
                <strong>Spiritual</strong> — church, arcane order, cult; wields faith and sacred authority.<br />
                <strong>Power</strong> — court, military, crown; commands soldiers, law, and political favour.<br />
                <strong>Shadow</strong> — guild, merchant network, criminal fraternity; controls trade, information, and coin.
              </td>
            </tr>
            <tr>
              <td>Faith</td>
              <td>
                <strong>Secular</strong> — religion plays no part in how they love or hate.<br />
                <strong>Observant</strong> — faith shapes judgement; doctrine justifies the feeling.<br />
                <strong>Fanatical</strong> — faith defines everything; can grant absolution or call for trial, exile, and holy war.
              </td>
            </tr>
          </tbody>
        </table>
        

        <h3 className={`${h.sub} ${h.muted}`}>VIP Example: Lady Isolde</h3>

        <p className={styles.body}>
          Lady Isolde — a <span className={styles.highlight}>Minne courtly love</span> whose affection must be earned through deeds.
          Her matching requirements ensure continuity across adventures. &apos;new&apos; parameters apply when no match exists.
          Use <span className={styles.code}>{'{vip.id-isolde.formal}'}</span> for randomly selected formal sentences.
          Options in <span className={styles.code}>{'{ x | y | z }'}</span> vary each time.
        </p>

        <h3 className={`${h.sub} ${h.muted}`}>Scene Preview</h3>

        <div style={{
          border: "2px solid var(--c-muted)",
          background: "var(--c-surface-2)",
          padding: "2rem",
          maxWidth: "500px",
          color: "var(--c-text)",
          fontFamily: "Georgia, serif",
          lineHeight: "1.8",
          marginTop: "1.5rem"
        }}>
          <img
            src="/images/create/isolde.jpg"
            alt="Lady Isolde"
            style={{
              width: "100%",
              marginBottom: "1.5rem",
              border: "1px solid var(--c-muted)"
            }}
          />

          <p style={{ marginBottom: "1rem" }}>As the first light touches the camp, her eyes open. 
            She sees you watching and rises slowly, Lady Isolde of Ashenvale expression shifting 
            from vulnerability to something deeper.</p>

          <p style={{
            background: "rgba(192,122,58,0.15)",
            borderLeft: "3px solid var(--c-accent)",
            padding: "1rem",
            margin: "1rem 0",
            fontStyle: "italic",
            fontSize: "0.95rem"
          }}>
            {randomFlirtLine}
          </p>

          <p style={{ marginBottom: "1.5rem" }}>She moves closer, and for a moment, the world holds still.</p>

          <div style={{ display: "flex", gap: "1rem" }}>
            <button
              onMouseEnter={(e) => {
                e.currentTarget.style.background = "var(--c-muted)";
                e.currentTarget.style.color = "var(--c-bg)";
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.background = "var(--c-raised)";
                e.currentTarget.style.color = "var(--c-text)";
              }}
              style={{
                flex: 1,
                padding: "1rem",
                background: "var(--c-raised)",
                border: "2px solid var(--c-muted)",
                color: "var(--c-text)",
                cursor: "pointer",
                fontFamily: "Georgia, serif",
                fontSize: "0.95rem",
                transition: "all 0.2s"
              }}
            >Reach for her hand</button>

            <button
              onMouseEnter={(e) => {
                e.currentTarget.style.background = "var(--c-muted)";
                e.currentTarget.style.color = "var(--c-bg)";
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.background = "var(--c-raised)";
                e.currentTarget.style.color = "var(--c-text)";
              }}
              style={{
                flex: 1,
                padding: "1rem",
                background: "var(--c-raised)",
                border: "2px solid var(--c-muted)",
                color: "var(--c-text)",
                cursor: "pointer",
                fontFamily: "Georgia, serif",
                fontSize: "0.95rem",
                transition: "all 0.2s"
              }}
            >Step back respectfully</button>
          </div>
        </div>

          </div>
        </details>

        <Handbook />
        </div>
        </div>
      </section>
      <PageVersionTag />
    </div>
  );
}
