"use client";

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import styles from "../soul-creation/SoulCreation.module.css";
import tabStyles from "./CharacterTabs.module.css";
import { useHeaderVisibility } from "@/app/main/HeaderVisibilityProvider";
import type { SlotCharacterSummary } from "../types";
import { PortraitEditor, type PortraitEditorValue } from "../PortraitEditor";
import { BIRTHSIGNS } from "@/app/lib/characterOptions";
import { StatsTab } from "./StatsTab";
import { BodyTab } from "./BodyTab";
import { StoriesTab } from "./StoriesTab";
import { VaultTab } from "./VaultTab";
import type { ItemInstance } from "../types";
import type { RawPlayerData } from "./inventory/types";
import { type OpenHero, OpenHeroContext } from "./inventory/ChipAction";
import { HomeView } from "./HomeView";
import { CraftingView, useCraftAutoFinish } from "./CraftingView";
import { MarketView, type MarketSelection } from "./MarketView";
import { TabErrorBoundary } from "./TabErrorBoundary";

export type TabKey = "stats" | "body" | "home" | "vault" | "stories";

const ICON_BASE = "/images/character/char-preview-";

// Stable module-level fallbacks — avoids creating new object references on
// every render, which would bust useMemo/useEffect dependency caches in child
// components that receive these as props.
const EMPTY_VAULT: { items: ItemInstance[]; itemBalances: Record<string, number> } = { items: [], itemBalances: {} };
const EMPTY_HOME_BALANCES: Record<string, number> = {};
const EMPTY_HOME: { items: ItemInstance[]; itemBalances: Record<string, number> } = { items: [], itemBalances: {} };

type StorageData = { items: ItemInstance[]; itemBalances: Record<string, number> };

/** Vault / home / camp contents, loaded from `url` the first time `needed`
 * turns true. Bumping `version` (after a move) reloads them in the
 * background: what's on screen stays until the new contents arrive and
 * replace it - only the tiles that changed redraw, nothing flashes empty.
 * Returns null until the first load; `drop` forgets them (a camp that's
 * gone). */
function useStorageData(url: string, needed: boolean, version: number) {
  const [state, setState] = useState<{ url: string; version: number; data: StorageData } | null>(null);
  const requested = useRef<string | null>(null);
  const current = state?.url === url ? state : null;

  useEffect(() => {
    if (!needed || (current && current.version === version)) return;
    const key = `${url}#${version}`;
    if (requested.current === key) return; // already on its way
    requested.current = key;
    fetch(url, { credentials: "include" })
      .then((res) => (res.ok ? res.json() : null))
      .catch(() => null)
      .then((data: StorageData | null) => {
        setState((prev) => {
          const same = prev?.url === url ? prev : null;
          if (same && same.version > version) return prev; // a newer load already landed
          // A failed reload keeps what's shown rather than emptying it.
          return { url, version, data: data ?? same?.data ?? EMPTY_HOME };
        });
      });
  }, [url, needed, version, current]);

  const drop = useCallback(() => {
    requested.current = null;
    setState(null);
  }, []);
  return [current?.data ?? null, drop] as const;
}

const TABS: { key: TabKey; label: string; icon: string; secondIcon?: string; emojiIcon?: string; lightenWhenActive?: boolean }[] = [
  { key: "stats", label: "Stats", icon: `${ICON_BASE}stats.png` },
  { key: "body", label: "Body & Soul", icon: `${ICON_BASE}body.png`, secondIcon: `${ICON_BASE}soul.png`, lightenWhenActive: true },
  { key: "home", label: "Home", icon: "/images/character/camp.png" },
  { key: "vault", label: "Vault", icon: "/images/character/vault.png" },
  { key: "stories", label: "Stories", icon: `${ICON_BASE}adventure.png`, lightenWhenActive: true },
];

// Opened by clicking an active soul slot's character. Five subpages - Stats
// (attributes + face), Body (equipment slots + soul equipment),
// Home (this character's home items), Vault (the player's shared vault),
// and Stories (story selection) - reached by tapping one of TABS' icons,
// laid out in a row above the character's name; the current one is
// highlighted, the rest greyed out. Close sits fixed top-right, always
// visible regardless of which page is showing. Delete only shows on Stats,
// fixed bottom-left.
export function CharacterPreview({
  character,
  onClose,
  onDeleted,
  onPortraitSaved,
  onPlayerDataUpdated,
  openCraftingSectionByDefault = false,
}: {
  character: SlotCharacterSummary;
  onClose: () => void;
  onDeleted: () => void;
  onPortraitSaved: (character: SlotCharacterSummary) => void;
  /** Called with the fresh roster/vault/pool after a resource/tool transfer on the Vault tab. */
  onPlayerDataUpdated?: (data: RawPlayerData) => void;
  /** Opens the crafting page right away, for a soul slot click that came
   * in with an active timer showing - where the character can craft: at
   * home, or at the camp while resting. Leaving it goes to that home or
   * camp, as when the workbench was opened there. */
  openCraftingSectionByDefault?: boolean;
}) {
  const { setHidden: setHeaderHidden } = useHeaderVisibility();
  const inAdventure = character.availability.inAdventure;
  // Resting at a camp on an adventure: set by the adventure, never by this page.
  const resting = !!character.availability.resting;
  // Crafting works at home, or at the camp while resting (backend/crafting.py).
  const openOnCrafting = openCraftingSectionByDefault && (!inAdventure || resting);
  const [activeTab, setActiveTab] = useState<TabKey>(openOnCrafting ? "home" : "stats");
  // Opened via the home button on the Body tab (see BodyTab.tsx's
  // onOpenHome) - replaces the normal per-tab content below the name
  // heading rather than being its own TABS entry, and (like the Vault
  // tab) suspends .wizard's own vertical scroll so only its item grid
  // scrolls, horizontally. Cleared by switching to any of the 5 real tabs.
  const [showHome, setShowHome] = useState(false);
  // The crafting page, opened from the workbench in the home camp -
  // shown instead of the home view while true, back to it on exit.
  // Opened straight away when the soul slot clicked was busy crafting.
  const [showCrafting, setShowCrafting] = useState(openOnCrafting);
  // The trade market page, opened from the home's selection bar with the
  // goods picked there (empty = just browsing). Home only, never on an
  // adventure (backend.market refuses it too).
  const [marketSelection, setMarketSelection] = useState<MarketSelection | null>(null);
  const showMarket = marketSelection !== null && !inAdventure;
  // A full page shown in place of the tabs' content (crafting, market).
  const showPage = showCrafting || showMarket;

  // Lazy-loaded supplemental data — fetched on demand the first time the
  // relevant view is opened (null until then), and reloaded in place after
  // every change (storageVersion) - see useStorageData.
  const [storageVersion, setStorageVersion] = useState(0);
  // The soul page (the back of the Body tab's portrait) takes runes from home, or from the camp while resting.
  const [soulShown, setSoulShown] = useState(false);
  // A blueprint chip's popup, from a bag too, counts the chips there as well (ChipAction).
  const [storageAsked, setStorageAsked] = useState(false);
  const besideStorage = showCrafting || soulShown || storageAsked;
  // The home view, and the crafting and soul pages and a chip's popup when not on an adventure.
  const needsHome = showHome || (activeTab === "home" && !resting) || (besideStorage && !inAdventure) || showMarket;
  // The camp while resting on an adventure (home tab, crafting or soul page, a chip's popup).
  const needsCamp = (activeTab === "home" && resting) || (besideStorage && inAdventure && resting);
  const [homeData] = useStorageData(`/api/auth/me/characters/${character.id}/home`, needsHome, storageVersion);
  const [campData, dropCampData] = useStorageData(`/api/auth/me/characters/${character.id}/camp`, needsCamp, storageVersion);
  const [vaultData] = useStorageData("/api/auth/me/vault", activeTab === "vault", storageVersion);

  // When the character leaves for an adventure, rests or comes back home while
  // this page is open: off the pages that are gone. Only on a real change, not
  // when the page opens (or React's Strict Mode runs this twice), so a page it
  // opens on, such as the home under the crafting page, stays.
  const lastPlace = useRef({ inAdventure, resting });
  useEffect(() => {
    if (lastPlace.current.inAdventure === inAdventure && lastPlace.current.resting === resting) return;
    lastPlace.current = { inAdventure, resting };
    if (inAdventure && !resting && activeTab === "home") {
      setActiveTab("stories");
    }
    if (inAdventure && (activeTab === "vault")) {
      setActiveTab("stories");
    }
    if (!inAdventure) {
      // The camp is gone once back home - forget it, don't reload it.
      dropCampData();
      if (activeTab === "home" || activeTab === "vault") {
        setActiveTab("stories");
      }
      setShowHome(false);
    }
    if (inAdventure) {
      setShowCrafting(false);
      setMarketSelection(null);
    }
  }, [inAdventure, resting, activeTab, dropCampData]);

  const handlePlayerDataUpdated = useCallback((data: RawPlayerData) => {
    setStorageVersion((version) => version + 1);
    onPlayerDataUpdated?.(data);
  }, [onPlayerDataUpdated]);

  // Merge lazily-loaded data back into the character prop so child tabs
  // see the real data without needing their own fetches.
  const augmentedCharacter: SlotCharacterSummary = {
    ...character,
    vault: vaultData ?? character.vault ?? EMPTY_VAULT,
    gear: {
      ...character.gear,
      items: [
        ...character.gear.items.filter((i) => i.location !== "home" && i.location !== "camp"),
        ...(homeData?.items ?? []),
        ...(campData?.items ?? []),
      ],
      itemBalances: {
        ...character.gear.itemBalances,
        home: homeData?.itemBalances ?? character.gear.itemBalances?.home ?? EMPTY_HOME_BALANCES,
        camp: campData?.itemBalances ?? character.gear.itemBalances?.camp ?? EMPTY_HOME_BALANCES,
      },
    },
  };
  const storageLoaded = (inAdventure ? campData : homeData) !== null;
  const openHero: OpenHero = {
    character: augmentedCharacter,
    storage: !inAdventure ? "home" : resting ? "camp" : null,
    storageLoaded,
    needStorage: setStorageAsked,
  };
  // A finished craft is collected as soon as its timer runs out, on any
  // page of this view (the crafting page shows what came out).
  const { lastCraftResult, clearLastCraftResult } = useCraftAutoFinish(character, handlePlayerDataUpdated);
  // Pages that fill the viewport themselves (no outer scroll, no padding).
  const fillsViewport = !showPage && (showHome || activeTab === "home" || activeTab === "vault");

  const [isDeleting, setIsDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [showDeleteWarning, setShowDeleteWarning] = useState(false);

  // Delete (Stats page only, see below) starts barely visible and inert,
  // only lighting up once the player has actually scrolled this page's
  // content down to its end - deliberate friction against an accidental tap
  // on a permanent, unconfirmed-by-anything-else destructive action.
  // .wizard (ref'd here) is the actual scrolling element (.wizardScrollable
  // sets its own overflow-y:auto), not .mainColumn or .sheet.
  const wizardScrollRef = useRef<HTMLDivElement>(null);
  const [isScrolledToEnd, setIsScrolledToEnd] = useState(false);

  function checkScrolledToEnd() {
    const el = wizardScrollRef.current;
    if (!el) return;
    setIsScrolledToEnd(el.scrollTop + el.clientHeight >= el.scrollHeight - 4);
  }

  // Re-check on every tab switch too - a short page (nothing to scroll)
  // should start unlocked rather than stuck on whatever the previous page's
  // scroll position implied.
  useEffect(() => {
    checkScrolledToEnd();
  }, [activeTab]);

  // Every tab (and the home/crafting views) opens at the top, not wherever
  // the previous one was scrolled to - useLayoutEffect resets it before the
  // browser paints, so there's no flash of the old position. The page
  // itself is reset too, for layouts where the window scrolls instead.
  useLayoutEffect(() => {
    wizardScrollRef.current?.scrollTo(0, 0);
    window.scrollTo(0, 0);
  }, [activeTab, showHome, showCrafting, showMarket]);

  // Standalone portrait editor, opened by clicking the face portrait on the
  // Stats tab. The draft lives in a ref rather than state - PortraitEditor's
  // onChange fires on every drag/zoom frame, and this component doesn't need
  // to re-render for those, only to read the latest value once, on Save.
  const [editingPortrait, setEditingPortrait] = useState(false);
  const [isSavingPortrait, setIsSavingPortrait] = useState(false);
  const [portraitError, setPortraitError] = useState<string | null>(null);
  const portraitDraftRef = useRef<PortraitEditorValue | null>(null);
  // Mirrors the draft's own `ready` flag into real state (unlike the rest of
  // the draft, this needs to trigger a re-render, to disable Save while a
  // freshly-pasted image hasn't loaded yet - see PortraitEditor's own
  // isPortraitReady comment for why saving in that window would stretch it).
  const [isPortraitReady, setIsPortraitReady] = useState(true);

  // Birthsign popup, opened by clicking the Birthsign row on the Stats tab.
  // Rendered as a sibling of .stage below (not nested inside StatsTab) so it
  // sits in the same stacking context as the fixed corner buttons and
  // correctly covers them - .sheet establishes its own stacking context
  // (position:relative + z-index:2), so an overlay nested inside it can
  // never outrank their z-index:6 no matter what z-index it's given.
  const [showBirthsignPopup, setShowBirthsignPopup] = useState(false);
  const [birthsignFlipped, setBirthsignFlipped] = useState(false);
  const birthsignInfo = BIRTHSIGNS.find((b) => b.id === character.birthsign) ?? null;

  useEffect(() => {
    setHeaderHidden(true);
    return () => setHeaderHidden(false);
  }, [setHeaderHidden]);


  // .wizard is a fixed full-viewport overlay, but the page behind it
  // (header + welcomeScreen + footer) can still exceed 100vh and scroll
  // underneath it, showing a second scrollbar alongside .wizardScrollable's
  // own. Some browsers scroll the html element rather than body, so both
  // need to be locked while this preview is mounted - same fix as the
  // wizard's own SoulCreation.tsx.
  useEffect(() => {
    const html = document.documentElement;
    const previousHtmlOverflow = html.style.overflow;
    const previousBodyOverflow = document.body.style.overflow;
    html.style.overflow = "hidden";
    document.body.style.overflow = "hidden";
    return () => {
      html.style.overflow = previousHtmlOverflow;
      document.body.style.overflow = previousBodyOverflow;
    };
  }, []);

  async function handleSavePortrait() {
    const draft = portraitDraftRef.current;
    if (!draft || isSavingPortrait || !draft.ready) return;

    setPortraitError(null);
    setIsSavingPortrait(true);
    try {
      const res = await fetch(`/api/auth/me/characters/${character.id}/portrait`, {
        method: "PATCH",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          portraitUrl: draft.portraitUrl.trim(),
          portraitZoom: draft.portraitZoom,
          portraitPan: draft.portraitPan,
          portraitFrameArea: draft.portraitFrameArea,
          portraitFaceArea: draft.portraitFaceArea,
        }),
      });
      if (!res.ok) {
        // 400 says why (a portrait that isn't an https address); anything else: try again.
        const detail = res.status === 400 ? (await res.json().catch(() => null))?.detail : null;
        setPortraitError(typeof detail === "string" ? detail : "Could not save the portrait. Please try again.");
        return;
      }
      setEditingPortrait(false);
      onPortraitSaved({
        ...character,
        portraitUrl: draft.portraitUrl.trim(),
        portraitZoom: draft.portraitZoom,
        portraitPan: draft.portraitPan,
        portraitFrameArea: draft.portraitFrameArea,
        portraitFaceArea: draft.portraitFaceArea,
      });
    } catch {
      setPortraitError("Could not save the portrait. Please try again.");
    } finally {
      setIsSavingPortrait(false);
    }
  }

  function handleDeleteClick() {
    if (isDeleting) return;
    setDeleteError(null);
    setShowDeleteWarning(true);
  }

  async function handleConfirmDelete() {
    if (isDeleting) return;
    setDeleteError(null);
    setIsDeleting(true);
    try {
      const res = await fetch(`/api/auth/me/characters/${character.id}`, {
        method: "DELETE",
        credentials: "include",
      });
      if (!res.ok) throw new Error("Failed to delete character");
      setShowDeleteWarning(false);
      onDeleted();
    } catch {
      setDeleteError("Could not delete this character. Please try again.");
      setIsDeleting(false);
    }
  }

  return (
    <div
      className={`${styles.wizard} ${
        fillsViewport ? "" : styles.wizardScrollable
      }`}
      ref={wizardScrollRef}
      onScroll={checkScrolledToEnd}
    >
      {!showHome && (
        <div className={tabStyles.topBar} data-role="character-preview-topbar">
          <div className={tabStyles.topBarBackground}>
            <div className={tabStyles.topBarRow}>
              <nav className={tabStyles.tabRow}>
                {TABS.map((tab) => {
                  const locked = (tab.key === "vault" && inAdventure) || (tab.key === "home" && inAdventure && !resting);
                  const icon = tab.key === "home" && inAdventure ? "/images/character/camp-inadventure.png" : tab.icon;
                  return (
                  <button
                    key={tab.key}
                    type="button"
                    className={[
                      tabStyles.tabRowButton,
                      activeTab === tab.key ? tabStyles.tabRowButtonActive : tabStyles.tabRowButtonInactive,
                      activeTab === tab.key && tab.lightenWhenActive ? tabStyles.tabRowButtonActiveLighten : "",
                      locked ? tabStyles.tabRowButtonLocked : "",
                    ]
                      .filter(Boolean)
                      .join(" ")}
                    onClick={() => {
                      if (locked) return;
                      setShowCrafting(false);
                      setMarketSelection(null);
                      setActiveTab(tab.key);
                    }}
                    aria-pressed={activeTab === tab.key}
                    aria-disabled={locked || undefined}
                    title={locked ? `${tab.label} (unavailable during adventure)` : tab.label}
                    aria-label={tab.label}
                  >
                    {tab.emojiIcon ? (
                      <span className={tabStyles.tabIconEmoji}>{tab.emojiIcon}</span>
                    ) : tab.secondIcon ? (
                      <span className={tabStyles.tabIconComposite}>
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img src={tab.secondIcon} alt="" className={`${tabStyles.tabIcon} ${tabStyles.tabIconBack}`} />
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img src={icon} alt="" className={`${tabStyles.tabIcon} ${tabStyles.tabIconFront}`} />
                      </span>
                    ) : (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img src={icon} alt="" className={tabStyles.tabIcon} />
                    )}
                  </button>
                  );
                })}
              </nav>

              <button type="button" className={tabStyles.closeButton} onClick={onClose} title="Close" aria-label="Close">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src="/images/character/char-preview-close.png" alt="" className={tabStyles.closeArrowIcon} />
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Storage views (vault, home, camp) sit tighter under the tab bar -
          more room for their selection icons and item matrix. */}
      <div
        className={
          !showPage && (showHome || activeTab === "home" || activeTab === "vault")
            ? `${tabStyles.sheet} ${tabStyles.sheetCompact}`
            : tabStyles.sheet
        }
      >
        {deleteError && <p className={styles.submitError}>{deleteError}</p>}

        {/* No headline on the storage views (vault, home, camp) - the space
            goes to their selection buttons and item matrix. */}
        {(showPage || !(showHome || activeTab === "home" || activeTab === "vault")) && (
          <div className={tabStyles.nameRow}>
            <h1 className={tabStyles.name}>
              {showCrafting
                ? `${character.firstName}'s Crafting`
                : showMarket
                  ? `${character.firstName}'s Market`
                  : `${character.firstName} ${character.lastName}`}
            </h1>
          </div>
        )}

        {/* The market page runs nearly edge to edge - its boxes carry their own padding. */}
        <OpenHeroContext.Provider value={openHero}>
        <div className={fillsViewport || showMarket ? tabStyles.mainColumn : `${tabStyles.mainColumn} ${tabStyles.mainColumnPadded}`}>
          {showCrafting ? (
            <CraftingView
              character={augmentedCharacter}
              onPlayerDataUpdated={handlePlayerDataUpdated}
              storageType={inAdventure ? "camp" : "home"}
              lastCraftResult={lastCraftResult}
              onCraftStarted={clearLastCraftResult}
              onExit={() => setShowCrafting(false)}
            />
          ) : showMarket && marketSelection ? (
            <MarketView
              character={augmentedCharacter}
              selection={marketSelection}
              onSelectionUsed={() => setMarketSelection({ instanceIds: [], balances: {} })}
              onPlayerDataUpdated={handlePlayerDataUpdated}
              onExit={() => setMarketSelection(null)}
            />
          ) : showHome ? (
            <HomeView
              character={augmentedCharacter}
              onPlayerDataUpdated={handlePlayerDataUpdated}
              onExitHome={() => setShowHome(false)}
              onOpenCrafting={() => setShowCrafting(true)}
              onOpenMarket={setMarketSelection}
            />
          ) : (
            <>
          {activeTab === "stats" && (
            <StatsTab
              character={augmentedCharacter}
              onEditPortrait={() => setEditingPortrait(true)}
              onOpenBirthsign={() => {
                setBirthsignFlipped(false);
                setShowBirthsignPopup(true);
              }}
              onPlayerDataUpdated={handlePlayerDataUpdated}
            />
          )}
          {activeTab === "body" && (
            <BodyTab
              character={augmentedCharacter}
              onPlayerDataUpdated={handlePlayerDataUpdated}
              resting={resting}
              onSoulShown={setSoulShown}
              storageLoaded={storageLoaded}
            />
          )}
          {activeTab === "vault" && (
            <TabErrorBoundary>
              <VaultTab
                character={augmentedCharacter}
                playerResourceBalances={augmentedCharacter.vault.itemBalances}
                playerTools={augmentedCharacter.vault.itemBalances}
                playerItemBalances={augmentedCharacter.vault.itemBalances}
                playerItems={augmentedCharacter.vault.items}
                onPlayerDataUpdated={handlePlayerDataUpdated}
              />
            </TabErrorBoundary>
          )}
          {activeTab === "stories" && (
            <StoriesTab character={augmentedCharacter} />
          )}
          {activeTab === "home" && !resting && (
            <HomeView
              character={augmentedCharacter}
              onPlayerDataUpdated={handlePlayerDataUpdated}
              onExitHome={() => setActiveTab("body")}
              onOpenCrafting={() => setShowCrafting(true)}
              onOpenMarket={setMarketSelection}
              footerVisible
            />
          )}
          {activeTab === "home" && resting && (
            <HomeView
              character={augmentedCharacter}
              onPlayerDataUpdated={handlePlayerDataUpdated}
              onExitHome={() => setActiveTab("body")}
              onOpenCrafting={() => setShowCrafting(true)}
              footerVisible
              storageType="camp"
            />
          )}
            </>
          )}
        </div>
        </OpenHeroContext.Provider>
      </div>

      {!showHome && !showCrafting && activeTab === "stats" && isScrolledToEnd && (
        <button
          type="button"
          className={tabStyles.deleteButton}
          onClick={handleDeleteClick}
          disabled={isDeleting}
          title={isDeleting ? "Deleting…" : "Delete Character"}
          aria-label={isDeleting ? "Deleting…" : "Delete Character"}
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={`${ICON_BASE}delete.png`} alt="" className={tabStyles.tabIcon} />
        </button>
      )}

      {editingPortrait && (
        // Mirrors the wizard's own Portrait step (page 3 of SoulCreation.tsx)
        // as closely as possible - same .wizard/.stage/.content chrome and
        // the same .headline treatment, just naming the character instead of
        // the step ("Portrait"), and Save standing in for that step's
        // Continue in the same bottom-right slot.
        <div className={`${styles.wizard} ${styles.noTouchScroll}`}>
          <div className={styles.stage}>
            <div className={`${styles.content} ${styles.contentTop} ${styles.contentTopTight}`}>
              <h1 className={styles.headline}>
                {character.firstName} {character.lastName}
              </h1>
              <PortraitEditor
                initialUrl={character.portraitUrl}
                initialZoom={character.portraitZoom}
                initialPan={character.portraitPan}
                onChange={(value) => {
                  portraitDraftRef.current = value;
                  setIsPortraitReady(value.ready);
                }}
              />
            </div>
          </div>
          {portraitError && <p className={styles.submitError}>{portraitError}</p>}
          <button
            type="button"
            className={`${styles.navButton} ${styles.continue}`}
            onClick={handleSavePortrait}
            disabled={isSavingPortrait || !isPortraitReady}
          >
            {isSavingPortrait ? "Saving…" : isPortraitReady ? "Save" : "Loading…"}
          </button>
        </div>
      )}

      {birthsignInfo && showBirthsignPopup && (
        <div className={tabStyles.birthsignPopupOverlay} onClick={() => setShowBirthsignPopup(false)}>
          <button
            type="button"
            className={`${styles.birthsignTile} ${tabStyles.birthsignPopupCard}`}
            onClick={(e) => {
              e.stopPropagation();
              setBirthsignFlipped((flipped) => !flipped);
            }}
            aria-label={`${birthsignInfo.name}: ${birthsignFlipped ? "hide" : "show"} description`}
          >
            <div className={`${styles.birthsignFlipper} ${birthsignFlipped ? styles.birthsignFlipperFlipped : ""}`}>
              <div className={styles.birthsignFace}>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={birthsignInfo.image} alt={birthsignInfo.name} className={styles.birthsignImage} />
              </div>
              <div className={`${styles.birthsignFace} ${styles.birthsignFaceBack}`}>
                <h3 className={styles.birthsignName}>{birthsignInfo.name}</h3>
                <p className={styles.birthsignFlavor}>{birthsignInfo.flavor}</p>
                <p className={styles.birthsignEffect}>
                  <span className={styles.birthsignEffectLabel}>Event: </span>
                  {birthsignInfo.effect}
                </p>
              </div>
            </div>
          </button>
        </div>
      )}

      {showDeleteWarning && (
        <div className={tabStyles.birthsignPopupOverlay}>
          <div className={tabStyles.deleteWarningCard}>
            <p>
              Permanently delete {character.firstName} {character.lastName}? This cannot be undone.
            </p>
            <p>
              A new character in this soul slot won&apos;t receive a starter resource kit (this slot
              already claimed one). Clicking Eradicate will first move this character&apos;s resources
              and tools to your shared vault, then delete the character. Runes bound to the soul are lost
              with it. Only a grey star with the name stays in your sky.
            </p>
            {deleteError && <p className={styles.submitError}>{deleteError}</p>}
            <div className={tabStyles.deleteWarningActions}>
              <button
                type="button"
                className={tabStyles.deleteWarningContinue}
                onClick={handleConfirmDelete}
                disabled={isDeleting}
              >
                {isDeleting ? "Eradicating…" : "Eradicate"}
              </button>
              <button
                type="button"
                className={tabStyles.deleteWarningCancel}
                onClick={() => setShowDeleteWarning(false)}
                disabled={isDeleting}
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
