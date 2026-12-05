"use client";

import React, { useState, useEffect } from "react";
import Image from "next/image";
import Link from "next/link";
import styles from "./characters.module.css";
import g from "../page.module.css";
import h from "@/app/styles/headings.module.css";
import fold from "@/app/styles/fold.module.css";
import { PageVersionTag } from "../../main/PageVersionTag";
import {
  GENDERS,
  racesByCategory,
  professionsByCategory,
  professionRawFamiliesLabel,
  professionCategoryLabel,
  BODY_ATTRIBUTES,
  SOUL_ATTRIBUTES,
} from "@/app/lib/characterOptions";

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
      <section className={`${g.guidelines} ${g.wide}`}>
        <h1 className={h.pageTitle}>Origins</h1>

        <div className={g.topic}>
          <div className={styles.silhouette}>
            <Image
              src="/images/character/char_placeholder_silhouette.png"
              alt="The outline of a hero, not yet chosen"
              width={500}
              height={750}
              sizes="16rem"
              priority
              className={styles.silhouetteImage}
            />
          </div>
          <div className={g.topicText}>
            <p className={g.body}>
              You were born into the Wudlands with bare hands. Your blood marks you: the race that flows through
              your veins. Your upbringing shaped you: the stone you broke, the words you wrote, the apprenticeships
              you served, the trade your hands learned. This is who you are, before the road.
            </p>
            <p className={g.body}>
              Your trade comes with you onto the road: every hero starts with a profession, and one who has lived
              longer may start with two or three. A blacksmith master knows the way your hands work iron. A guild
              knows the cut of your work. What you become from there is up to the road.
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
              Before adventure, there was a life. A craft learned, a trade practiced, a way of moving through the
              world. That knowledge does not vanish when you pick up a weapon or a travelling cloak: it travels with
              you, shaping what comes naturally and what costs you effort.
            </p>
            <p className={styles.panelNote}>
              A former blacksmith still knows how iron behaves. A former herbalist still reads the forest floor.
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

        <div className={g.plain}>
          <h2 className={h.section}>What a hero is made of</h2>

          <details id="gender" className={`${fold.fold} ${fold.ash} ${styles.anchor}`}>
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

          <details id="race" className={`${fold.fold} ${fold.ash} ${styles.anchor}`}>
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

          <details id="profession" className={`${fold.fold} ${fold.ash} ${styles.anchor}`}>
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

          <p className={styles.back}>
            <Link href="/guide" className={g.externalLink}>&larr; Back to the Guide</Link>
          </p>
        </div>
      </section>
      <PageVersionTag />
    </div>
  );
}
