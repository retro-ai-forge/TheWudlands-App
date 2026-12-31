"use client";

import React, { useRef, useState } from "react";
import fold from "@/app/styles/fold.module.css";
import g from "./page.module.css";
import styles from "./HeroFolds.module.css";
import {
  GENDERS,
  racesByCategory,
  professionsByCategory,
  professionRawFamiliesLabel,
  professionCategoryLabel,
  BODY_ATTRIBUTES,
  SOUL_ATTRIBUTES,
} from "@/app/lib/characterOptions";

// The hero's folds in the Guide's Rules of the road: who a hero is at birth - race, gender, body and soul,
// profession, blueprints (body and soul moved up after gender, 2026-12-23) - then the
// class a story may grant later. Moved here from Origins (decided 2026-12-22), the texts shortened; old
// /guide/origins#race links land here (next.config.ts, the Guide's hash effect). From 900px in two
// columns of three (2026-12-23), each its own stack, so an open fold lengthens only its column.

// GET /api/auth/profession-blueprints - lore/reference data, not player-specific:
// every blueprint each profession can start with, each family with its tiers 1-6.
// Asked for the first time the Blueprints fold opens, not on every visit to the Guide.
type BlueprintItem = { id: string; name: string; tier: number };
type BlueprintFamily = { name: string; kind: string; items: BlueprintItem[] };
type ProfessionBlueprints = {
  families: Record<string, BlueprintFamily>;
  professions: { id: string; category: string; blueprints: string[] }[];
};

function tierIcon(tier: number): React.ReactNode {
  if (tier < 1 || tier > 6) return null;
  // eslint-disable-next-line @next/next/no-img-element -- small tier icons
  return <img src={`/icons/t${tier}.png`} alt={`T${tier}`} className={styles.tierIcon} draggable={false} />;
}

function kindIcon(kind: string): string {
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
    case "loot":
    case "item":
      return "📦";
    case "rune":
      return "🔮";
    case "tome":
      return "📖";
    case "processed":
      return "🧪";
    default:
      return "";
  }
}

const FOLD = `${fold.fold} ${fold.crimson} ${g.anchor}`;

export default function HeroFolds() {
  // null until asked, then the lists, or "failed".
  const [blueprints, setBlueprints] = useState<ProfessionBlueprints | "failed" | null>(null);
  const asked = useRef(false);

  const loadBlueprints = (event: React.SyntheticEvent<HTMLDetailsElement>) => {
    if (!event.currentTarget.open || asked.current) return;
    asked.current = true;
    fetch("/api/auth/profession-blueprints")
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error(String(res.status)))))
      .then((data: ProfessionBlueprints) => setBlueprints(data))
      .catch(() => {
        // Closing and opening the fold asks again.
        asked.current = false;
        setBlueprints("failed");
      });
  };

  const loaded = blueprints && blueprints !== "failed" ? blueprints : null;

  return (
    <div className={styles.columns}>
      <div className={styles.column}>
        <details id="race" className={FOLD}>
          <summary className={fold.summary}>Race</summary>
          <div className={fold.body}>
            <p className={styles.intro}>
              Your blood marks you for good: your natural gifts and resistances, and how the world reads you before you
              have said a word. Chosen once, never changed.
            </p>
            {Object.entries(racesByCategory).map(([category, races]) => (
              <details key={category} className={`${fold.fold} ${fold.inner}`}>
                <summary className={fold.summary}>{category}</summary>
                <div className={styles.entries}>
                  {races.map((race) => (
                    <div key={race.id} className={styles.entry}>
                      <p className={styles.entryName}>{race.name}</p>
                      <p className={styles.entryText}>{race.description}</p>
                    </div>
                  ))}
                </div>
              </details>
            ))}
          </div>
        </details>

        <details id="gender" className={FOLD}>
          <summary className={fold.summary}>Gender</summary>
          <div className={fold.body}>
            <p className={styles.intro}>
              Love runs deep in the Wudlands: a warlord who should be your enemy, a noblewoman who risks her title for
              one night. Most stories welcome <strong>M</strong> and <strong>D</strong>, or <strong>F</strong> and{" "}
              <strong>D</strong> alike; rarer ones are written for one kind.
            </p>
            <div className={styles.entries}>
              {GENDERS.map((gender) => (
                <div key={gender.id} className={styles.entry}>
                  <p className={styles.entryName}>{gender.symbol} {gender.name}</p>
                  <p className={styles.entryText}>{gender.description}</p>
                </div>
              ))}
            </div>
          </div>
        </details>

        <details id="attributes" className={FOLD}>
          <summary className={fold.summary}>Body and soul</summary>
          <div className={fold.body}>
            <p className={styles.intro}>
              Body and Soul draw from the same well: strengthen one and the other yields, so no hero is strong
              everywhere. Four attributes make up each half.
            </p>
            <p className={styles.note}>
              Might and Endurance decide what you can carry.
            </p>
            {([
              ["Body", BODY_ATTRIBUTES],
              ["Soul", SOUL_ATTRIBUTES],
            ] as const).map(([half, attributes]) => (
              <details key={half} className={`${fold.fold} ${fold.inner}`}>
                <summary className={fold.summary}>{half}</summary>
                <div className={styles.entries}>
                  {attributes.map((attr) => (
                    <div key={attr.id} className={styles.entry}>
                      <p className={styles.entryName}>{attr.name}</p>
                      <p className={styles.entryText}>{attr.description}</p>
                    </div>
                  ))}
                </div>
              </details>
            ))}
          </div>
        </details>
      </div>

      <div className={styles.column}>
        <details id="profession" className={FOLD}>
          <summary className={fold.summary}>Profession</summary>
          <div className={fold.body}>
            <p className={styles.intro}>
              Before the road there was a trade, and your hands still know it: a blacksmith how iron behaves, a hunter
              the forest floor. Every hero starts with one profession; one who starts older with two (from 51) or three
              (from 61).
            </p>
            {Object.entries(professionsByCategory).map(([category, professions]) => (
              <details key={category} className={`${fold.fold} ${fold.inner}`}>
                <summary className={fold.summary}>{professionCategoryLabel(category)}</summary>
                <div className={styles.entries}>
                  {professions.map((profession) => (
                    <div key={profession.id} className={styles.entry}>
                      <p className={styles.entryName}>{profession.name}</p>
                      <p className={styles.entryText}>{profession.description}</p>
                      {professionRawFamiliesLabel(profession.id) && (
                        <p className={styles.raws}>Raw materials: {professionRawFamiliesLabel(profession.id)}</p>
                      )}
                    </div>
                  ))}
                </div>
              </details>
            ))}
          </div>
        </details>

        <details id="blueprints" className={FOLD} onToggle={loadBlueprints}>
          <summary className={fold.summary}>Blueprints</summary>
          <div className={fold.body}>
            <p className={styles.intro}>
              Every trade has its plans for the tools and wares it works with; a new hero picks one of their
              profession&apos;s. What one trade makes, another needs: a sword wants a potter&apos;s kiln, a mason&apos;s
              furnace and a smith&apos;s anvil before the blade is forged.
            </p>
            <table className={styles.kinds}>
              <tbody>
                <tr>
                  <td>🔧</td>
                  <td>Tool</td>
                </tr>
                <tr>
                  <td>📦</td>
                  <td>Item (weapon, armor, shield, food, potion, gear)</td>
                </tr>
                <tr>
                  <td>🔮</td>
                  <td>Rune (carved stone, to be bound to a hero&apos;s soul)</td>
                </tr>
                <tr>
                  <td>🧪</td>
                  <td>Material another trade needs (lacquer)</td>
                </tr>
              </tbody>
            </table>
            <div className={styles.tiers}>
              <p className={styles.tiersText}>Blueprint strength, chosen at soul creation:</p>
              <div className={styles.tierOptions}>
                {(["one starting profession", "two starting professions", "three starting professions"] as const).map(
                  (caption, index) => (
                    <div key={caption} className={styles.tierOption}>
                      {tierIcon(index + 1)}
                      <span>{caption}</span>
                    </div>
                  )
                )}
              </div>
            </div>
            {blueprints === "failed" ? (
              <p className={styles.intro}>The blueprints could not be loaded. Close this and open it again to retry.</p>
            ) : !loaded ? (
              <p className={styles.intro}>Unrolling the plans…</p>
            ) : (
              Object.entries(professionsByCategory).map(([category, professions]) => {
                const trades = professions.map((profession) => ({
                  profession,
                  families: loaded.professions.find((entry) => entry.id === profession.id)?.blueprints ?? [],
                }));
                const familyCount = new Set(trades.flatMap((trade) => trade.families)).size;
                return (
                  <details key={category} className={`${fold.fold} ${fold.inner}`}>
                    <summary className={fold.summary}>
                      {professionCategoryLabel(category)} ({familyCount})
                    </summary>
                    <div className={styles.entries}>
                      {trades.map(({ profession, families }) => (
                        <div key={profession.id} className={styles.entry}>
                          <p className={styles.entryName}>{profession.name}</p>
                          {families.length === 0 ? (
                            <p className={styles.entryText}>No blueprints to start with.</p>
                          ) : (
                            families.map((familyId) => {
                              const family = loaded.families[familyId];
                              if (!family) return null;
                              return (
                                <p key={familyId} className={styles.blueprint}>
                                  {tierIcon(1)}
                                  <span className={styles.blueprintName}>
                                    {kindIcon(family.kind)} {family.items[0]?.name.replace("Blueprint: ", "") ?? family.name}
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
              })
            )}
          </div>
        </details>

        <details id="classes" className={FOLD}>
          <summary className={fold.summary}>Classes</summary>
          <div className={fold.body}>
            <p className={styles.intro}>
              A class is earned, never given at birth. Thirty years at the anvil still make a blacksmith, not a Paladin.
              A class (Paladin, Ranger, Rogue, Cleric) begins when someone notices you: a guild master, a wandering
              mentor, a god who calls.
            </p>
            <p className={styles.intro}>
              And someone only notices you inside a story. Until storytellers write those doors, there are crafts, not
              classes. Seek out teachers, join guilds, find mentors: the path opens as the tales are woven.
            </p>
          </div>
        </details>
      </div>
    </div>
  );
}
