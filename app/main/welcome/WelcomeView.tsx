"use client";

import { Fragment, useEffect, useLayoutEffect, useState, type KeyboardEvent } from "react";
import dynamic from "next/dynamic";
import styles from "../../page.module.css";
import h from "@/app/styles/headings.module.css";
import { useSound } from "../SoundProvider";
import { FeedbackForm } from "./FeedbackForm";
import { SkyMap } from "./SkyMap";
import { SoulCreation } from "./soul-creation/SoulCreation";
import { CharacterPreview } from "./character-preview/CharacterPreview";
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
  // The soul slots, always first (also right after a login, 2026-12-21), or the star
  // map of all heroes. The grid stays, hidden behind the map: its look-ups (balances,
  // NFTs) and its unlock animation shouldn't run again.
  const [showing, setShowing] = useState<"slots" | "sky">("slots");
  // True when the soul slot clicked to get here was showing an active
  // crafting timer: the character opens on its crafting page.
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

  // The two names are tabs: the arrow keys move to the other one and open it.
  const onTabKey = (e: KeyboardEvent) => {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
    e.preventDefault();
    const next = e.key === "Home" ? "slots" : e.key === "End" ? "sky" : showing === "sky" ? "slots" : "sky";
    setShowing(next);
    document.getElementById(`view-tab-${next}`)?.focus();
  };

  // Back on the soul slots (or into a character, or the creation wizard):
  // start at the top, not where the previous screen was scrolled to.
  const showingGrid = viewingCharacter === null && creatingSlot === null;
  useLayoutEffect(() => {
    window.scrollTo(0, 0);
  }, [showingGrid]);

  // Fetch one character's full data and open the preview.
  const openCharacter = async (characterId: string, options?: { openCrafting?: boolean }) => {
    setViewingOpenCrafting(!!options?.openCrafting);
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
            const open = view === showing;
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
                  onClick={() => setShowing(view)}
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
      {showing === "slots" && (previews === null || loadingCharacter) && <SoulSlotGridSkeleton />}
      {previews !== null && !loadingCharacter && (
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
