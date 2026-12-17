"use client";

import { Fragment, useEffect, useLayoutEffect, useState, type KeyboardEvent } from "react";
import dynamic from "next/dynamic";
import styles from "../../page.module.css";
import h from "@/app/styles/headings.module.css";
import { takeNewLogin } from "@/app/lib/signIn";
import { useSound } from "../SoundProvider";
import { FeedbackForm } from "./FeedbackForm";
import { SkyMap } from "./SkyMap";
import { SoulCreation } from "./soul-creation/SoulCreation";
import { CharacterPreview, type TabKey } from "./character-preview/CharacterPreview";
import type { SlotCharacterSummary, SlotCharacterPreview } from "./types";
import Embers from "@/app/main/embers/Embers";

// SoulSlotGrid reads localStorage (a wallet's cached slot unlocks) during
// its very first render. Server-rendered HTML can never see that cache, so
// letting this component go through SSR means the server always paints
// every slot locked, and the client's hydration render - which can see the
// cache immediately - then disagrees with it. React resolves that by
// discarding and regenerating the mismatched subtree, which is slower and
// jankier than a normal re-render and defeats the "no flash" point of
// caching in the first place. Skipping SSR for it means the client's own
// first render is the only render, free to read localStorage synchronously.
//
// That does mean the grid's own code chunk loads in after the rest of the
// page - without a placeholder occupying its spot in the meantime, the page
// below it (the feedback form) would render right up against the intro
// text and then jump down once the grid pops in. `loading` reserves the
// same footprint with the real grid's own classes, so nothing shifts.
const SoulSlotGrid = dynamic(
  () => import("./SoulSlotGrid").then((mod) => mod.SoulSlotGrid),
  { ssr: false, loading: SoulSlotGridSkeleton }
);

// The two views, as the headline names them.
const VIEWS = [["slots", "Souls"], ["sky", "Stars"]] as const;

function SoulSlotGridSkeleton() {
  return (
    <div className={styles.characterMatrix}>
      <div className={styles.characterGrid}>
        {Array.from({ length: 10 }, (_, i) => (
          <div key={i} className={styles.slotCell}>
            <button className={styles.characterSlot} disabled />
            <span className={styles.slotRequirement}>&nbsp;</span>
          </div>
        ))}
      </div>
      <button className={styles.reloadButton} disabled>
        &nbsp;
      </button>
    </div>
  );
}

export function WelcomeView() {
  const { muted, toggleMuted } = useSound();
  // The soul slot clicked to start the wizard; null means not creating.
  const [creatingSlot, setCreatingSlot] = useState<number | null>(null);
  // The character whose preview is open; null means not viewing one.
  const [viewingCharacter, setViewingCharacter] = useState<SlotCharacterSummary | null>(null);
  // null while loading the roster for the first time.
  const [previews, setPreviews] = useState<SlotCharacterPreview[] | null>(null);
  // True while fetching a full character doc after a grid click.
  const [loadingCharacter, setLoadingCharacter] = useState(false);
  // The soul slots or the star map of all heroes; null until the roster is here.
  const [showing, setShowing] = useState<"slots" | "sky" | null>(null);
  // The grid loads when it is first shown and then stays, hidden behind the map:
  // its look-ups (balances, NFTs) and its unlock animation shouldn't run again.
  const [slotsShown, setSlotsShown] = useState(false);
  // Which tab CharacterPreview should open on - only meaningful alongside
  // viewingCharacter, set when restoring from a ?character=&tab= URL below.
  const [viewingTab, setViewingTab] = useState<TabKey>("stats");
  // Set alongside viewingTab="vault" when the soul slot clicked to get
  // here was showing an active crafting timer - jumps straight to the
  // Vault tab's character crafting section instead of just the tab.
  const [viewingOpenCrafting, setViewingOpenCrafting] = useState(false);

  // Applies a fresh full roster snapshot (returned by transfer endpoints)
  // to the viewing character. Grid previews refresh on close.
  const applyPlayerData = (data: {
    characters?: SlotCharacterSummary[];
  } | null) => {
    const chars = data?.characters ?? [];
    setViewingCharacter((prev) => {
      if (!prev) return prev;
      const updated = chars.find((c) => c.id === prev.id);
      return updated ?? prev;
    });
  };

  // Fast: reads only the player_characters doc (one small document).
  const refreshPreviews = () => {
    fetch("/api/auth/me/characters/previews", { credentials: "include" })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => setPreviews(data?.characters ?? []))
      .catch(() => setPreviews([]));
  };

  useEffect(() => {
    refreshPreviews();
  }, []);

  const showView = (view: "slots" | "sky") => {
    setShowing(view);
    if (view === "slots") setSlotsShown(true);
  };

  // The two names are tabs: the arrow keys move to the other one and open it.
  const onTabKey = (e: KeyboardEvent) => {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
    e.preventDefault();
    const next = e.key === "Home" ? "slots" : e.key === "End" ? "sky" : showing === "sky" ? "slots" : "sky";
    showView(next);
    document.getElementById(`view-tab-${next}`)?.focus();
  };

  // Right after a login the star map comes first, if there is a hero in it. A
  // player who comes back to a session that still runs sees the soul slots.
  useLayoutEffect(() => {
    if (previews === null || showing !== null) return;
    showView(takeNewLogin() && previews.length > 0 ? "sky" : "slots");
  }, [previews, showing]);

  // Back on the soul slots (or into a character, or the creation wizard):
  // start at the top, not where the previous screen was scrolled to.
  const showingGrid = viewingCharacter === null && creatingSlot === null;
  useLayoutEffect(() => {
    window.scrollTo(0, 0);
  }, [showingGrid]);

  // Fetch one character's full data and open the preview.
  const openCharacter = async (characterId: string, options?: { openCrafting?: boolean }) => {
    if (options?.openCrafting) {
      setViewingTab("vault");
      setViewingOpenCrafting(true);
    } else {
      setViewingTab("stats");
      setViewingOpenCrafting(false);
    }
    setLoadingCharacter(true);
    try {
      const res = await fetch(`/api/auth/me/characters/${characterId}/full`, { credentials: "include" });
      if (res.ok) {
        const data = await res.json();
        setViewingCharacter(data);
      }
    } finally {
      setLoadingCharacter(false);
    }
  };

  // Restores the exact character/tab a player left from, e.g. via the
  // Inventory tab's link out to the recipe viewer's own full page - that
  // page returns here with ?character=<id>&tab=<tab> once the roster has
  // loaded, since the character being linked to has to actually exist in
  // it. The URL is cleared right after so a later refresh doesn't keep
  // re-opening the same character.
  const VALID_TABS: TabKey[] = ["stats", "body", "home", "vault", "stories"];
  useEffect(() => {
    if (previews === null) return;
    const params = new URLSearchParams(window.location.search);
    const characterId = params.get("character");
    const tabParam = params.get("tab");
    if (!characterId) return;
    const match = previews.find((c) => c.characterId === characterId);
    if (match) {
      const tab = VALID_TABS.includes(tabParam as TabKey) ? (tabParam as TabKey) : "stats";
      openCharacter(characterId, { openCrafting: tab === "vault" });
      setViewingTab(tab);
    }
    window.history.replaceState(null, "", window.location.pathname);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [previews]);

  if (creatingSlot !== null) {
    return (
      <SoulCreation
        slotNumber={creatingSlot}
        onExit={() => {
          setCreatingSlot(null);
          refreshPreviews();
        }}
      />
    );
  }

  if (viewingCharacter !== null) {
    return (
      <CharacterPreview
        character={viewingCharacter}
        initialTab={viewingTab}
        openCraftingSectionByDefault={viewingOpenCrafting}
        onPlayerDataUpdated={applyPlayerData}
        onClose={() => {
          setViewingCharacter(null);
          refreshPreviews();
        }}
        onDeleted={() => {
          setViewingCharacter(null);
          refreshPreviews();
        }}
        onPortraitSaved={(updated) => {
          setViewingCharacter(updated);
        }}
      />
    );
  }

  return (
    <>
      {/* Embers come up from the red under the soul slots, not under the star
          map, which has its own sky (app/main/embers/Embers.tsx). */}
      {showing === "slots" && <Embers />}
      <h1 className={h.visuallyHidden}>The Wudlands</h1>

      {/* The headline is the switch: the open view's name large, the other small
          and dim beside it, then the game's sound for both. */}
      <div className={`${h.hero} ${h.heroSmall} ${styles.viewTabs}`}>
        <div role="tablist" aria-label="Show" className={styles.viewTabList} onKeyDown={onTabKey}>
          {VIEWS.map(([view, name], i) => {
            const open = view === "sky" ? showing === "sky" : showing !== "sky";
            return (
              <Fragment key={view}>
                {i > 0 && <span className={styles.viewTabDot} aria-hidden="true">&middot;</span>}
                <button
                  type="button"
                  role="tab"
                  id={`view-tab-${view}`}
                  aria-selected={open}
                  tabIndex={open ? 0 : -1}
                  className={styles.viewTab}
                  onClick={() => showView(view)}
                >
                  {name}
                </button>
              </Fragment>
            );
          })}
        </div>
        <button
          type="button"
          className={styles.soundToggleButton}
          onClick={toggleMuted}
          aria-label={muted ? "Unmute sound" : "Mute sound"}
          title={muted ? "Unmute sound" : "Mute sound"}
          aria-pressed={muted}
        >
          {muted ? "🔇" : "🔊"}
        </button>
      </div>
      {showing === "sky" && (
        <div role="tabpanel" aria-labelledby="view-tab-sky" className={`${styles.characterMatrix} ${styles.skyView}`} aria-busy={loadingCharacter}>
          <SkyMap large />
        </div>
      )}
      {showing !== "sky" && (previews === null || loadingCharacter) && <SoulSlotGridSkeleton />}
      {previews !== null && slotsShown && !loadingCharacter && (
        <div role="tabpanel" aria-labelledby="view-tab-slots" className={styles.slotsView} hidden={showing !== "slots"}>
          <SoulSlotGrid
            characters={previews}
            onCreate={(slotNumber) => setCreatingSlot(slotNumber)}
            onViewCharacter={openCharacter}
          />
        </div>
      )}

      <FeedbackForm />
    </>
  );
}
