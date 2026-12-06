"use client";

import React, { useState, useEffect } from "react";
import Image from "next/image";
import Link from "next/link";
import styles from "./characters.module.css";
import g from "../page.module.css";
import h from "@/app/styles/headings.module.css";
import fold from "@/app/styles/fold.module.css";
import { PageVersionTag } from "../../main/PageVersionTag";
import { initialParagraph } from "@/app/lib/initialFont";
import {
  GENDERS,
  racesByCategory,
  professionsByCategory,
  professionRawFamiliesLabel,
  professionCategoryLabel,
  BODY_ATTRIBUTES,
  SOUL_ATTRIBUTES,
} from "@/app/lib/characterOptions";
import { LEGEND_LEVELS, LEGEND_PAIRS, LEGEND_STATS } from "@/app/lib/legend";
import Embers from "@/app/main/embers/Embers";

// GET /api/auth/profession-blueprints - lore/reference data, not player-specific:
// every blueprint each profession can start with, each family with its tiers 1-6.
type BlueprintItem = { id: string; name: string; tier: number };
type BlueprintFamily = { name: string; kind: string; items: BlueprintItem[] };
type ProfessionBlueprints = {
  families: Record<string, BlueprintFamily>;
  professions: { id: string; category: string; blueprints: string[] }[];
};

function getTierIndicator(tier: number): React.ReactNode {
  if (tier < 1 || tier > 6) return null;
  return <img src={`/icons/t${tier}.png`} alt={`T${tier}`} className={styles.tierIcon} draggable={false} />;
}

function getKindIcon(kind: string): string {
  switch (kind) {
    case "tool":
      return "🔧";
    case "weapon":
    case "armor":
    case "shield":
    case "essentials":
    case "food":
    case "potion":
    case "mount":
    case "adventuring_gear":
    case "item":
      return "📦";
    case "processed":
      return "🧪";
    default:
      return "";
  }
}

export default function Characters() {
  const [professionBlueprints, setProfessionBlueprints] = useState<ProfessionBlueprints | null>(null);

  useEffect(() => {
    fetch("/api/auth/profession-blueprints")
      .then((res) => (res.ok ? res.json() : null))
      .then((data: ProfessionBlueprints | null) => setProfessionBlueprints(data))
      .catch(() => setProfessionBlueprints(null));
  }, []);

  // A link to a section (/guide/origins#race) opens its fold and scrolls to it.
  useEffect(() => {
    const id = decodeURIComponent(window.location.hash.slice(1));
    if (!id) return;
    const element = document.getElementById(id);
    if (!(element instanceof HTMLDetailsElement)) return;
    element.open = true;
    const timer = window.setTimeout(() => element.scrollIntoView({ behavior: "smooth", block: "start" }), 100);
    return () => window.clearTimeout(timer);
  }, []);

  return (
    <div className={`${g.page} ${g.sidesPage}`}>
      <Embers />
      <section className={`${g.guidelines} ${g.wide}`}>
        <h1 className={h.pageTitle}>Origins</h1>

        <div className={g.topic}>
          <div className={styles.heroes}>
            <Image
              src="/images/character/adventure-group.webp"
              alt="Three adventurers drawn in pale lines: a young warrior with sword and shield, an old wizard with a staff and a heavy pack, a dwarf with an axe and a lantern."
              width={700}
              height={467}
              sizes="(max-width: 899px) 100vw, 620px"
              priority
              className={styles.heroesImage}
            />
          </div>
          <div className={g.topicText}>
            <p className={`${g.body} ${initialParagraph}`}>
              You were born into the Wudlands with bare hands. Your blood marks you, your upbringing shaped you, and
              your hands learned a trade: every hero starts with a profession, one who has lived longer with two or
              three. This is who you are before the road. What you become is up to the road.
            </p>
          </div>
        </div>

        <div className={styles.panels}>
          <article className={styles.panel}>
            <h2 className={h.section}>Race</h2>
            <p className={styles.panelLabel}>Foundation</p>
            <p className={styles.panelText}>
              Your race determines your natural aptitudes, resistances, and how the world perceives you before you
              have said a word. It is the ground you stand on: not a ceiling, but a starting point that quietly
              influences everything else.
            </p>
          </article>

          <article className={styles.panel}>
            <h2 className={h.section}>Former profession</h2>
            <p className={styles.panelLabel}>Background</p>
            <p className={styles.panelText}>
              Before adventure, there was a life: a craft learned, a trade practised. That knowledge travels with you
              onto the road, shaping what comes naturally and what costs you effort.
            </p>
            <p className={styles.panelNote}>
              A blacksmith still knows how iron behaves; a herbalist still reads the forest floor.
            </p>
          </article>

          <article className={styles.panel}>
            <h2 className={h.section}>Class</h2>
            <p className={styles.panelLabel}>Earned in play</p>
            <p className={styles.panelText}>
              There are no classes at creation. A class is something you grow into: discovered in a guild hall,
              taught by a wandering master, or unlocked through deeds that draw the right eyes to you. Until then,
              you are simply who you are.
            </p>
            <p className={styles.panelNote}>Seek out teachers, join guilds, find mentors. The path will open.</p>
          </article>
        </div>

        {/* From 900px the fold-outs two in a row. Crimson, as boxes take the
            colour of where they sit: low on the page, where it has turned red. */}
        <div className={styles.heroParts}>
          <h2 className={h.section}>What a hero is made of</h2>
          <div className={styles.heroFolds}>

            <details id="gender" className={`${fold.fold} ${fold.crimson} ${styles.anchor}`}>
              <summary className={fold.summary}>Gender</summary>
              <div className={fold.body}>
                <p className={styles.sectionIntro}>
                  Love is not a side note in the Wudlands: it is one of its deepest currents. You may lose your heart
                  to a warlord who should be your enemy. A noblewoman may risk her title for a single night in your
                  company. A bond forged in darkness may outlast every sword and oath. These are not small things.
                  They are the moments that define a life in the Wudlands.
                </p>
                <p className={styles.sectionIntro}>
                  Gender is the key that unlocks them. It is what the world reads before you have spoken a word, and
                  what story writers use to craft immersive, believable relationships that feel earned. A great love
                  story needs to know who it is written for. Most adventures are crafted to welcome{" "}
                  <strong>M</strong> and <strong>D</strong>, or <strong>F</strong> and <strong>D</strong> alike.
                  Some, rarer ones, are written for a single kind. What you carry here shapes every story that reaches
                  for you.
                </p>
                {GENDERS.map((gender) => (
                  <details key={gender.id} className={`${fold.fold} ${fold.inner}`}>
                    <summary className={fold.summary}>{gender.symbol} {gender.name}</summary>
                    <div className={styles.entries}>
                      <div className={styles.raceEntry}>
                        <p className={styles.raceDescription}>{gender.description}</p>
                      </div>
                    </div>
                  </details>
                ))}
              </div>
            </details>

            <details id="race" className={`${fold.fold} ${fold.crimson} ${styles.anchor}`}>
              <summary className={fold.summary}>Race</summary>
              <div className={fold.body}>
                <p className={styles.sectionIntro}>Your blood marks you: choose the foundation of who you are.</p>
                {Object.entries(racesByCategory).map(([category, races]) => (
                  <details key={category} className={`${fold.fold} ${fold.inner}`}>
                    <summary className={fold.summary}>{category}</summary>
                    <div className={styles.entries}>
                      {races.map((race) => (
                        <div key={race.id} className={styles.raceEntry}>
                          <p className={styles.raceName}>{race.name}</p>
                          <p className={styles.raceDescription}>{race.description}</p>
                        </div>
                      ))}
                    </div>
                  </details>
                ))}
              </div>
            </details>

            <details id="profession" className={`${fold.fold} ${fold.crimson} ${styles.anchor}`}>
              <summary className={fold.summary}>Profession</summary>
              <div className={fold.body}>
                <p className={styles.sectionIntro}>Your craft and upbringing shape what comes naturally to you.</p>
                {Object.entries(professionsByCategory).map(([category, professions]) => (
                  <details key={category} className={`${fold.fold} ${fold.inner}`}>
                    <summary className={fold.summary}>{professionCategoryLabel(category)}</summary>
                    <div className={styles.entries}>
                      {professions.map((profession) => (
                        <div key={profession.id} className={styles.raceEntry}>
                          <p className={styles.raceName}>{profession.name}</p>
                          <p className={styles.raceDescription}>{profession.description}</p>
                          {professionRawFamiliesLabel(profession.id) && (
                            <p className={styles.professionRaws}>
                              <span className={styles.professionRawsLabel}>Raw materials:</span>{" "}
                              {professionRawFamiliesLabel(profession.id)}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  </details>
                ))}
              </div>
            </details>

            <details id="blueprints" className={`${fold.fold} ${fold.crimson} ${styles.anchor}`}>
              <summary className={fold.summary}>Blueprints</summary>
              <div className={fold.body}>
                <p className={styles.sectionIntro}>
                  Every trade has its blueprints: the plans for the tools and wares it works with. Each profession
                  lists every blueprint it can start with; a new character picks one of them. What one trade makes,
                  another needs: a sword wants a potter&apos;s kiln, a mason&apos;s furnace and a smith&apos;s anvil
                  before the blade is ever forged.
                </p>
                <table className={styles.legendTable}>
                  <tbody>
                    <tr>
                      <td><strong>🔧</strong></td>
                      <td>Tool</td>
                    </tr>
                    <tr>
                      <td><strong>📦</strong></td>
                      <td>Item (weapon, armor, shield, food, potion, gear)</td>
                    </tr>
                    <tr>
                      <td><strong>🧪</strong></td>
                      <td>Material another trade needs (lacquer)</td>
                    </tr>
                  </tbody>
                </table>
                <div className={styles.tierLegend}>
                  <p className={styles.tierLegendText}>Select your blueprint strength at soul creation</p>
                  <div className={styles.tierLegendOptions}>
                    {(["one starting profession", "two starting professions", "three starting professions"] as const).map(
                      (caption, index) => (
                        <div key={caption} className={styles.tierLegendOption}>
                          {getTierIndicator(index + 1)}
                          <span>{caption}</span>
                        </div>
                      )
                    )}
                  </div>
                </div>
                {Object.entries(professionsByCategory).map(([category, professions]) => {
                  const trades = professions.map((profession) => ({
                    profession,
                    blueprints:
                      professionBlueprints?.professions.find((entry) => entry.id === profession.id)?.blueprints ?? [],
                  }));
                  const familyCount = new Set(trades.flatMap((trade) => trade.blueprints)).size;
                  return (
                    <details key={category} className={`${fold.fold} ${fold.inner}`}>
                      <summary className={fold.summary}>
                        {professionCategoryLabel(category)} ({familyCount})
                      </summary>
                      <div className={styles.entries}>
                        {trades.map(({ profession, blueprints }) => (
                          <div key={profession.id} className={styles.raceEntry}>
                            <p className={styles.raceName}>{profession.name}</p>
                            {blueprints.length === 0 ? (
                              <p className={styles.raceDescription}>No blueprints to start with.</p>
                            ) : (
                              blueprints.map((familyId) => {
                                const family = professionBlueprints?.families[familyId];
                                if (!family) return null;
                                return (
                                  <p key={familyId} className={styles.blueprintItemLine}>
                                    {getTierIndicator(1)}
                                    <span className={styles.blueprintItemName}>
                                      {getKindIcon(family.kind)} {family.items[0]?.name.replace("Blueprint: ", "") ?? family.name}
                                    </span>
                                  </p>
                                );
                              })
                            )}
                          </div>
                        ))}
                      </div>
                    </details>
                  );
                })}
              </div>
            </details>

            <details id="attributes" className={`${fold.fold} ${fold.crimson} ${styles.anchor}`}>
              <summary className={fold.summary}>Attributes</summary>
              <div className={fold.body}>
                <p className={styles.sectionIntro}>
                  Every character is shaped by two forces, Body and Soul, and both draw from the same well. Strengthen
                  one and the other yields: there is no character who is strong everywhere. Four attributes make up
                  each half, and together the eight decide what comes naturally to you and what costs you effort.
                </p>
                <p className={styles.panelNote}>
                  Sum of Might and Endurance decides how much gear you can carry: 12 - Light armor (Cloth, Leather) ·
                  24 - Medium armor (Chainmail, Chitin, Ebony, Iron) · 48 - Heavy armor (Darksteel, Meteoric Iron)
                </p>
                {([
                  ["Body", BODY_ATTRIBUTES],
                  ["Soul", SOUL_ATTRIBUTES],
                ] as const).map(([category, attributes]) => (
                  <details key={category} className={`${fold.fold} ${fold.inner}`}>
                    <summary className={fold.summary}>{category}</summary>
                    <div className={styles.entries}>
                      {attributes.map((attr) => (
                        <div key={attr.id} className={styles.raceEntry}>
                          <p className={styles.raceName}>{attr.name}</p>
                          <p className={styles.raceDescription}>{attr.description}</p>
                        </div>
                      ))}
                    </div>
                  </details>
                ))}
              </div>
            </details>

            <details id="classes" className={`${fold.fold} ${fold.crimson} ${styles.anchor}`}>
              <summary className={fold.summary}>Classes</summary>
              <div className={fold.body}>
                <p className={styles.sectionIntro}>
                  A class is not given: it is earned through stories and recognition.
                </p>
                <p className={styles.sectionIntro}>
                  You begin with craft. Your hands know stone, or fire, or steel, or words. But craft alone does not
                  make you a Master of those hands. A blacksmith swinging a hammer for thirty years is still a
                  blacksmith. A farmer tilling the same fields their whole life is still a farmer. To reach a class -
                  Paladin, Ranger, Rogue, Cleric - you need something more than skill. You need{" "}
                  <strong>a story that recognizes your growth.</strong>
                </p>
                <p className={styles.sectionIntro}>
                  Every class begins when someone notices you. A guild master sees the way you move. A wandering mentor
                  hears your name in taverns and comes looking. A god or calling speaks and you answer. But being
                  noticed requires a story. Without stories woven into the Wudlands - without{" "}
                  <strong>story writers and narrators building the world around you</strong> - no one ever notices. No
                  guilds exist to find you. No mentors come. No miracles happen. You remain what you were at birth:
                  skilled hands, capable mind, a person living a life.
                </p>
                <p className={styles.sectionIntro}>
                  The path to mastery requires doors to open. And doors only open when someone writes them. This is
                  why we need story writers. Without them, there are only craftspeople, not classes. Without
                  narrative, there is only skill, not destiny. Your journey to something greater depends on the world
                  choosing to witness it, and that choice belongs to those who tell the stories the Wudlands lives by.
                </p>
              </div>
            </details>

          </div>

          {/* Your Legend for players: how it feels to grow honored or feared, and
              how to read it (writers find theirs on Create and in Creator Tools). */}
          <section id="legend" className={`${styles.legend} ${styles.anchor}`}>
            <h2 className={h.section}>Your Legend</h2>
            <p className={styles.legendText}>
              The road remembers. Spare a beaten foe or cut them down, keep your oath or sell it: every choice moves
              your Legend, and the next story reads it before you have said a word. There is no right side. A hero
              toasted in every hall and a name mothers use to frighten their children are both worth becoming.
            </p>

            {/* As the Guide's Know the road card: on a phone each picture with its
                words below it; from 700px the tower above the pit on the left, a
                line, each side's words beside its picture. Crimson: it sits low
                on the page, in the red. */}
            <div className={styles.sidesCard}>
              <div className={styles.sidePicture}>
                <Image
                  src="/images/create/honored-lvl.jpg"
                  width={1024}
                  height={1024}
                  sizes="(max-width: 699px) 100vw, 256px"
                  alt="A tower of ten floors grown round an oak, rising into the sunset: Wildkin, Purity, Favour, Courage, Mercy, Loyalty, Honor, Faith, Renown, and a beacon at the top, Fame."
                  className={styles.sideImage}
                />
              </div>
              <div className={styles.sideText}>
                <h3 className={`${h.sub} ${styles.honored}`}>Honored</h3>
                <p className={styles.sideBody}>
                  Keep faith with the weak and the world opens up. Villagers share their bread and their secrets,
                  soldiers follow your banner, holy relics answer your touch. Fame, mercy, loyalty and courage climb
                  the tower floor by floor, and the higher you stand, the more people expect of you.
                </p>
              </div>
              <div className={`${styles.sidePicture} ${styles.sidePictureLow}`}>
                <Image
                  src="/images/create/feared-lvl.jpg"
                  width={1024}
                  height={1024}
                  sizes="(max-width: 699px) 100vw, 256px"
                  alt="A pit of ten circles dug beneath a moonlit wood: Despoiler, Corruption, Disgrace, Cowardice, Cruelty, Treachery, Shame, Heresy, Obscurity, and frozen at the bottom, Infamy."
                  className={styles.sideImage}
                />
              </div>
              <div className={styles.sideText}>
                <h3 className={`${h.sub} ${styles.feared}`}>Feared</h3>
                <p className={styles.sideBody}>
                  Take what you want and the world learns to step aside. Enemies kneel before the blow lands, the
                  desperate bring you their dark work, vampires call you kin. Infamy, cruelty, treachery and
                  corruption dig the pit circle by circle, and the deeper you go, the fewer will ever plead for you.
                </p>
              </div>
            </div>

            <p className={styles.legendText}>
              Each pair is one scale: a step toward mercy is a step away from cruelty, so no hero is both - and no
              hero is famous and infamous at once. The higher a quality, the slower it grows, while a step back always counts
              in full: a name is built over years and lost much faster. Renown fades by about a point a week while nobody hears of you, and once it is gone you sink into obscurity. Every adventure you set out on adds a point of Renown.
              Your hero&apos;s page shows it all: one bar per pair, leaning toward the side your deeds have chosen,
              and one word for how the world sees you, from Celestial through Grey to Abyssal.
            </p>

            <div className={styles.heroFolds}>
              <details id="legend-pairs" className={`${fold.fold} ${fold.crimson} ${styles.anchor}`}>
                <summary className={fold.summary}>The ten pairs</summary>
                <div className={styles.entries}>
                  {LEGEND_PAIRS.map((pair) => {
                    const [bright, dark] = pair.map((name) => LEGEND_STATS.find((s) => s.stat.toLowerCase() === name));
                    if (!bright || !dark) return null;
                    return (
                      <div key={bright.stat} className={styles.raceEntry}>
                        <p className={styles.raceName}>{bright.stat} · {dark.stat}</p>
                        {[bright, dark].map((side) => (
                          <p key={side.stat} className={styles.pairSide}>
                            <strong className={side === bright ? styles.brightWord : styles.darkWord}>{side.stat}:</strong>{" "}
                            {side.description}. {side.storyUse}.
                          </p>
                        ))}
                      </div>
                    );
                  })}
                </div>
              </details>

              <details id="legend-levels" className={`${fold.fold} ${fold.crimson} ${styles.anchor}`}>
                <summary className={fold.summary}>How far your name carries</summary>
                <div className={styles.entries}>
                  {LEGEND_LEVELS.filter((level) => level.name !== "none").reverse().map((level) => (
                    <div key={level.name} className={styles.raceEntry}>
                      <p className={styles.raceName}>{level.name} · from {level.min}</p>
                      <p className={styles.raceDescription}>{level.meaning}</p>
                    </div>
                  ))}
                </div>
              </details>
            </div>
          </section>

          <p className={styles.back}>
            <Link href="/guide" className={g.externalLink}>&larr; Back to the Guide</Link>
          </p>
        </div>
      </section>
      <PageVersionTag />
    </div>
  );
}
