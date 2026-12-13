import styles from "./CharacterTabs.module.css";
import sheet from "./StatsSheet.module.css";
import { getPortraitCropImgStyle } from "@/app/lib/portraitCrop";
import { RACES, BIRTHSIGNS, GENDERS } from "@/app/lib/characterOptions";
import { getDisplayedAge } from "@/app/lib/ageScaling";
import { Fragment, useCallback, useEffect, useMemo, useState } from "react";
import { formatRemainingCompactLong, useCraftCountdown } from "../craftTimer";
import type { RecentRun, SlotCharacterSummary } from "../types";
import { SkyThumb } from "../SkyMap";
import { SkyDialog } from "./SkyDialog";
import { ProfessionsDialog } from "./ProfessionsDialog";
import { VitalBars } from "./VitalBars";
import { LegendBars } from "./LegendBars";
import { IdList } from "./inventory/ItemLists";
import type { BlueprintTierInfo, RawPlayerData } from "./inventory/types";
import { getBlueprintCatalog } from "./catalogCache";

// A hero's page, drawn more than listed: under the name race, age and the gender's icon in
// one line; on the portrait a seal per vital state, under it a ribbon (ready or busy); beside it
// three picture buttons (Sky of Souls, Professions, the birth sign card); then the deeds
// as tiles, the last 13 runs, the Legend folded, the year's weeks (the weeks left at its
// end), Body and Soul folded, the burden.

// Vital status -> its color class (same colors as the guide / world pages) and its seal.
const VITAL: Record<string, { className?: string; mark: string }> = {
  alive: { className: styles.vitalAlive, mark: "♥" },
  dead: { className: styles.vitalDead, mark: "✝" },
  vampire: { className: styles.vitalVampire, mark: "▾" },
  undead: { className: styles.vitalVampire, mark: "☠" },
  soulless: { className: styles.vitalSoulless, mark: "○" },
  magicless: { className: styles.vitalMagicless, mark: "◇" },
  cursed: { className: styles.vitalCursed, mark: "✶" },
  petrified: { className: styles.vitalPetrified, mark: "▲" },
  incorporal: { className: styles.vitalIncorporal, mark: "◌" },
};

// Drawn until there are pictures for the deeds.
const ICON = {
  map: <path d="M4 8l8-3 8 3 8-3v19l-8 3-8-3-8 3zM12 5v19M20 8v19" />,
  hammer: <path d="M6 26l11-11M14 8l6-3 7 7-3 6-4-4-3 3-3-3 3-3zM4 28h12" />,
  scroll: <path d="M8 6h16v18a3 3 0 0 1-3 3H8M8 6a3 3 0 0 0 0 6h3M8 27a3 3 0 0 1 0-6h13M14 11h7M14 15h7" />,
  chest: <path d="M5 13h22v13H5zM5 13a6 6 0 0 1 6-6h10a6 6 0 0 1 6 6M14 16h4v4h-4zM5 18h9M18 18h9" />,
  blades: <path d="M6 6l16 16M26 6L10 22M19 25l6-6M7 19l6 6M5 27l3-3M27 27l-3-3" />,
  grave: <path d="M9 27V12a7 7 0 0 1 14 0v15M5 27h22M16 11v8M13 14h6" />,
  shield: <path d="M16 4l10 4v7c0 7-4.5 11-10 13C10.5 26 6 22 6 15V8zM16 4v24M6 14h20" />,
  flight: <path d="M4 10h10M3 16h12M4 22h10M18 8l8 8-8 8M15 16h11" />,
  block: <path d="M5 21h22v6H5zM9 21v6M23 21v6M14 21l7-15M18 5l6 3-2 4-6-3z" />,
};

/** Too heavy to move above 130% of what the hero can carry (backend items_catalog);
 *  the gauge runs to 150%. */
const HEAVY_AT = 1.3;
const GAUGE_TOP = 1.5;

/** The runs shown as dots, and how each ended (told on hover and to screen readers). */
const RECENT_RUNS = 13;
const RUN_WORD: Record<RecentRun["result"], string> = {
  success: "success",
  alive: "back without success",
  ran: "ran away",
  died: "died",
};

/** Adventure weeks in a hero's year, shown as 13 moons of 4 weeks. */
const WEEKS = 52;
const MOON = 4;

/** Days until the hero's year ends and the weeks are full again: a year runs from the day the
 *  hero was made (ARCHITECTURE.md "52 adventure weeks per character year"). */
function daysToNewYear(createdAt: string): number {
  const now = Date.now();
  const next = new Date(createdAt);
  next.setUTCFullYear(new Date(now).getUTCFullYear());
  if (next.getTime() <= now) next.setUTCFullYear(next.getUTCFullYear() + 1);
  return Math.ceil((next.getTime() - now) / 86_400_000);
}

function raceName(id: string): string {
  return RACES.find((r) => r.id === id)?.name ?? id;
}

function Deed({ icon, n, label, onClick, open }: { icon: keyof typeof ICON; n: number; label: string; onClick?: () => void; open?: boolean }) {
  const inner = (
    <>
      <svg viewBox="0 0 32 32" aria-hidden="true">{ICON[icon]}</svg>
      <b>{n}</b>
      <span>{label}</span>
    </>
  );
  return onClick ? (
    <button type="button" className={`${sheet.deed} ${open ? sheet.deedOpen : ""}`} onClick={onClick} aria-expanded={open}>
      {inner}
    </button>
  ) : (
    <div className={sheet.deed}>{inner}</div>
  );
}

/** Preview page: the hero sheet. */
export function StatsTab({
  character,
  onEditPortrait,
  onOpenBirthsign,
  onPlayerDataUpdated,
}: {
  character: SlotCharacterSummary;
  onEditPortrait?: () => void;
  onOpenBirthsign?: () => void;
  onPlayerDataUpdated?: (data: RawPlayerData) => void;
}) {
  const birthsign = BIRTHSIGNS.find((b) => b.id === character.birthsign) ?? null;
  const gender = GENDERS.find((g) => g.id === character.gender);

  const craftRemainingSeconds = useCraftCountdown(character.crafting.activeCraft?.readyAt);
  // Out foraging (see ForagingSection) - counts down to the trip's return;
  // 0 means back but not yet collected.
  const forageRemainingSeconds = useCraftCountdown(character.foraging?.activeForage?.readyAt);
  // Temporary attribute losses (backend.condition): current vs maximum.
  const attrNow = character.attrNow ?? character.attr;
  const healSeconds = useCraftCountdown(character.nextHealAt);
  const hasLoss = Object.values(character.attrLost ?? {}).some((n) => (n ?? 0) > 0);
  const inAdventure = character.availability.inAdventure;

  const [blueprintTierInfo, setBlueprintTierInfo] = useState<BlueprintTierInfo>({});
  const [blueprintsOpen, setBlueprintsOpen] = useState(false);
  // The Sky of Souls, opened by the small map beside the portrait; read again after a test outcome.
  const [skyOpen, setSkyOpen] = useState(false);
  const [skyVersion, setSkyVersion] = useState(0);
  // The admins' sky test buttons use weeks too: their answer shows at once.
  const [testWeeks, setTestWeeks] = useState<number | undefined>(undefined);
  const [testRuns, setTestRuns] = useState<RecentRun[] | undefined>(undefined);
  const [runsTold, setRunsTold] = useState(false);
  const [weeksTold, setWeeksTold] = useState(false);
  // A portrait that doesn't load (not a picture, or gone) shows as none.
  const [failedPortrait, setFailedPortrait] = useState<string | null>(null);
  const portraitUrl = character.portraitUrl !== failedPortrait ? character.portraitUrl : "";
  const closeSky = useCallback(() => setSkyOpen(false), []);
  // The professions, opened by the picture button beside the star map.
  const [professionsOpen, setProfessionsOpen] = useState(false);
  const closeProfessions = useCallback(() => setProfessionsOpen(false), []);
  const alive = !character.vitalStatus.includes("dead");
  const hero = useMemo(
    () => ({ id: character.id, birthsign: character.birthsign, alive }),
    [character.id, character.birthsign, alive],
  );
  const [burdenTold, setBurdenTold] = useState(false);

  useEffect(() => {
    getBlueprintCatalog().then(setBlueprintTierInfo).catch(() => setBlueprintTierInfo({}));
  }, []);

  // The ribbon across the portrait: ready, or what keeps the hero busy.
  const ribbon = craftRemainingSeconds
    ? { text: `Crafting · ${formatRemainingCompactLong(craftRemainingSeconds)}`, className: sheet.ribbonBusy }
    : forageRemainingSeconds
    ? { text: `Foraging · ${formatRemainingCompactLong(forageRemainingSeconds)}`, className: sheet.ribbonBusy }
    : forageRemainingSeconds === 0
    ? { text: "Back from foraging", className: sheet.ribbonReady }
    : inAdventure
    ? { text: "On the road", className: sheet.ribbonAway }
    : { text: "Ready", className: sheet.ribbonReady };

  const capacity = character.gear.carryWeightCapacity ?? 10 + Math.floor((character.attr.migh + character.attr.endu) / 3);
  const carried = character.gear.carryWeightUsed ?? 0;
  const burden = character.gear.encumbranceState === "immobile"
    ? { word: "Crushed", className: sheet.crushed }
    : character.gear.encumbranceState === "encumbered"
    ? { word: "Encumbered", className: sheet.encumbered }
    : { word: "Light", className: sheet.light };
  const gaugeTop = Math.max(capacity, 1) * GAUGE_TOP;

  // Stood and Ran count every run, replays too; Adventures the different stories.
  const stood = character.stats?.adventureFinished ?? 0;
  const ran = character.stats?.adventureRunAway ?? 0;
  const adventures = character.stats?.adventureStories ?? 0;
  const salvaged = character.stats?.salvaged ?? 0;
  const blueprints = character.blueprints?.length ?? 0;
  const weeksUsed = Math.min(WEEKS, Math.max(0, (testWeeks ?? character.weeksUsed ?? 0)));
  const weeksLeft = WEEKS - weeksUsed;
  const resetDays = daysToNewYear(character.createdAt);
  const runs = (testRuns ?? character.recentRuns ?? []).slice(-RECENT_RUNS);
  const ranRuns = runs.filter((r) => r.result === "ran").length;
  // Only running away counts against the hero: a death counts as standing (decided 2026-12-04).
  const lean = runs.length === 0 ? null : ranRuns * 2 > runs.length ? "craven" : "stalwart";

  return (
    <div className={styles.panel}>
      <p className={sheet.who}>
        {raceName(character.race)} · {getDisplayedAge(character.age_month, character.race)} years
        {gender && (
          <>
            {" · "}
            <span className={sheet.gender} role="img" aria-label={gender.name} title={gender.name}>{gender.symbol}</span>
          </>
        )}
      </p>
      <div className={styles.statsLayout}>
        <div className={styles.portraitStatsGroup}>
          <div className={styles.faceWrap}>
            <div className={sheet.portraitBox}>
              <button
                type="button"
                className={styles.faceFrame}
                onClick={onEditPortrait}
                title="Edit portrait"
                aria-label="Edit portrait"
              >
                {portraitUrl ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={portraitUrl}
                    alt={character.firstName}
                    style={character.portraitFaceArea
                      ? getPortraitCropImgStyle(character.portraitFaceArea)
                      : { width: "100%", height: "100%", objectFit: "cover" }}
                    onError={() => setFailedPortrait(portraitUrl)}
                  />
                ) : (
                  <span className={styles.noPortraitPlaceholder} aria-label="No portrait">
                    no
                    <br />
                    portrait
                  </span>
                )}
              </button>
              {/* [life state, ...conditions], e.g. alive and soulless: a seal each. */}
              <ul className={sheet.seals} aria-label="Vital">
                {character.vitalStatus.map((status) => (
                  <li key={status} className={`${sheet.seal} ${VITAL[status]?.className ?? ""}`} title={status}>
                    <span aria-hidden="true">{VITAL[status]?.mark ?? status.charAt(0).toUpperCase()}</span>
                    <span className={sheet.srOnly}>{status}</span>
                  </li>
                ))}
              </ul>
              <span className={`${sheet.ribbon} ${ribbon.className}`}>{ribbon.text}</span>
            </div>
            {/* Beside the portrait, never on it. */}
            <div className={styles.faceButtons}>
              <button
                type="button"
                className={styles.skyThumb}
                onClick={() => setSkyOpen(true)}
                aria-haspopup="dialog"
                aria-label="Open the Sky of Souls"
                title="Sky of Souls"
              >
                <SkyThumb birthsign={character.birthsign} alive={alive} />
                <span className={styles.faceButtonLabel}>Sky</span>
              </button>
              <button
                type="button"
                className={styles.professionsButton}
                onClick={() => setProfessionsOpen(true)}
                aria-haspopup="dialog"
                aria-label="Open the professions"
                title="Professions"
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src="/images/character/crafting.png" alt="" />
                <span className={styles.faceButtonLabel}>Guild</span>
              </button>
              {birthsign && (
                <button
                  type="button"
                  className={`${styles.professionsButton} ${sheet.signButton}`}
                  onClick={onOpenBirthsign}
                  aria-label={`Open the birth sign card: ${birthsign.name}`}
                  title={birthsign.name}
                >
                  {/* The sign itself, square: its picture's title stays outside the frame. */}
                  <span className={sheet.signFrame}>
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img src={birthsign.image} alt="" />
                  </span>
                  {/* Each word on its own line. */}
                  <span className={styles.faceButtonLabel}>
                    {birthsign.name.split(" ").map((word, i) => <Fragment key={i}>{i > 0 && <br />}{word}</Fragment>)}
                  </span>
                </button>
              )}
            </div>
          </div>

          <section className={sheet.deeds} aria-labelledby="deeds-title">
            <h3 id="deeds-title" className={sheet.label}>Deeds</h3>
            <div className={sheet.deedTiles}>
              <Deed icon="map" n={adventures} label="Adventures" />
              <Deed icon="shield" n={stood} label="Stood" />
              <Deed icon="flight" n={ran} label="Ran" />
              <Deed icon="hammer" n={0} label="Crafted" />
              <Deed icon="block" n={salvaged} label="Salvaged" />
              <Deed
                icon="scroll"
                n={blueprints}
                label="Blueprints"
                onClick={blueprints ? () => setBlueprintsOpen((o) => !o) : undefined}
                open={blueprintsOpen}
              />
              <Deed icon="chest" n={character.gear?.items?.length ?? 0} label="Items" />
              <Deed icon="blades" n={0} label="Slain" />
              <Deed icon="grave" n={0} label="Deaths" />
            </div>
            {blueprintsOpen && blueprints > 0 && (
              <div className={sheet.blueprints}>
                <IdList
                  ids={character.blueprints}
                  emptyLabel=""
                  tierInfo={blueprintTierInfo}
                  sortByTier
                  textColor="#7eb8ff"
                  dividerClassName={styles.toolsResourceDivider}
                />
              </div>
            )}
          </section>
        </div>

        <div className={styles.identityColumn}>
          {/* The last 13 runs, oldest first: bronze where the hero stood (any ending, a death
              too), ash where they ran away; the word and the row's tint say how the hero stands
              now: Craven when more than half of them ran. */}
          <button
            type="button"
            className={`${sheet.runs} ${lean ? sheet[lean] : ""}`}
            onClick={() => setRunsTold((t) => !t)}
            aria-expanded={runsTold}
          >
            <span className={sheet.label}>{lean === "craven" ? "Craven" : lean === "stalwart" ? "Stalwart" : "Untested"}</span>
            <span className={sheet.runDots} role="img" aria-label={runs.length ? `Last runs: ${runs.map((r) => RUN_WORD[r.result]).join(", ")}` : "No runs yet"}>
              {Array.from({ length: RECENT_RUNS }, (_, i) => (
                <i key={i} className={runs[i] ? (runs[i].result === "ran" ? sheet.ran : sheet.stood) : undefined} title={runs[i] ? RUN_WORD[runs[i].result] : undefined} />
              ))}
            </span>
          </button>
          {runsTold && (
            <p className={sheet.runsTold}>
              {runs.length
                ? lean === "craven"
                  ? <>Ran {ranRuns} of {runs.length}. The taverns talk. </>
                  : <>Stood {runs.length - ranRuns} of {runs.length}. Steadfast, they say. </>
                : <>No runs yet. </>}
              Bronze: stood to the end, ash with a black dot: ran away.
            </p>
          )}

          <LegendBars legend={character.legend} />

          {/* The year's 52 adventure weeks as 13 moons of 4 weeks, showing the weeks still free
              (sky blue, the colour of time): all full with 52 free, each week spent empties a
              quarter moon from the left, so what is left sits on the right. A click tells
              how many are left, as the runs' row does. */}
          <button
            type="button"
            className={sheet.weeks}
            onClick={() => setWeeksTold((t) => !t)}
            aria-expanded={weeksTold}
          >
            <span className={sheet.label}>Weeks</span>
            <span className={sheet.moons} role="img" aria-label={`${WEEKS - weeksUsed} of ${WEEKS} weeks left this year`}>
              {Array.from({ length: WEEKS / MOON }, (_, m) => (
                <span key={m} className={sheet.pill}>
                  <i className={sheet.weeksLeft} style={{ width: `${((MOON - Math.min(MOON, Math.max(0, weeksUsed - m * MOON))) / MOON) * 100}%` }} />
                </span>
              ))}
            </span>
            <span aria-hidden="true">{WEEKS - weeksUsed}</span>
          </button>
          {weeksTold && (
            <p className={sheet.runsTold}>
              {weeksLeft} {weeksLeft === 1 ? "week" : "weeks"} left, resets in {resetDays} {resetDays === 1 ? "day" : "days"}.
            </p>
          )}

          <VitalBars max={character.attr} now={attrNow}>
            {character.nextHealAt && healSeconds !== null
              ? `Next point heals in ${formatRemainingCompactLong(healSeconds)}`
              : !character.nextHealAt && hasLoss && character.vitalStatus.length === 1 && character.vitalStatus[0] === "alive"
              ? "Heals only while free (not foraging, crafting or adventuring)."
              : null}
          </VitalBars>

          <button
            type="button"
            className={sheet.burden}
            onClick={() => setBurdenTold((t) => !t)}
            aria-expanded={burdenTold}
          >
            <span className={sheet.label}>Burden</span>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/images/items/backpack_t1.png" alt="" />
            <span className={sheet.pill} aria-hidden="true">
              <i className={burden.className} style={{ width: `${Math.min(1, carried / gaugeTop) * 100}%` }} />
              <s style={{ left: `${(100 / GAUGE_TOP).toFixed(2)}%` }} />
              <s style={{ left: `${((100 * HEAVY_AT) / GAUGE_TOP).toFixed(2)}%` }} />
            </span>
            <span className={`${sheet.burdenWord} ${burden.className}`}>
              {carried}/{capacity} {burden.word}
            </span>
          </button>
          {burdenTold && (
            <p className={sheet.runsTold}>
              {capacity} = 10 + (might {character.attr.migh} + endur {character.attr.endu})/3.
              Heavy above {capacity}, too heavy to move above {Math.floor(capacity * HEAVY_AT)}.
            </p>
          )}
        </div>
      </div>

      {skyOpen && (
        <SkyDialog
          hero={hero}
          version={skyVersion}
          onTested={({ weeksUsed: weeks, recentRuns }) => {
            setSkyVersion((v) => v + 1);
            if (weeks !== undefined) setTestWeeks(weeks);
            setTestRuns(recentRuns ?? (weeks === 0 ? (character.recentRuns ?? []).filter((r) => !r.test) : testRuns));
          }}
          onClose={closeSky}
        />
      )}
      {professionsOpen && (
        <ProfessionsDialog
          character={character}
          onPlayerDataUpdated={onPlayerDataUpdated}
          onClose={closeProfessions}
        />
      )}
    </div>
  );
}
