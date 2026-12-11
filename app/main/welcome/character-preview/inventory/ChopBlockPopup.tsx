import { useEffect, useState } from "react";
import styles from "../CharacterTabs.module.css";
import type { RawPlayerData } from "./types";
import { postJson } from "./moves";
import { HoldActionPopup } from "./HoldActionPopup";

// One row's materials from GET .../{home|camp}/salvage-preview (backend.
// recycling.RawMaterialRecovery, camelCased by backend/routes/storage.py's
// SalvagePreviewResponse) - what salvaging would hand back, one entry per
// recoverable raw material family. Used by ChopBlockPopup, the Salvage All
// popup at home/camp.
type SalvageYield = { base: number; skill: number; tool: number; charm: number; total: number };

type SalvageRecoveredLine = {
  familyId: string;
  id: string;
  name: string;
  tier: number;
  category: "raw" | "processed";
  qty: number;
};

type SalvageMaterial = {
  rawFamilyId: string;
  rawName: string;
  totalUnits: number;
  yieldBreakdown: SalvageYield;
  recoveredUnits: number;
  recovered: SalvageRecoveredLine[];
  /** Units a worn item gives back anyway (backend data/item-conditions.json
   * "salvageMinimum": damaged recipe over 15 raw / broken over 50 -> at least
   * 1 of its most common raw), already counted in recoveredUnits. */
  minimumBonus?: number;
};

/** An item instance's quality state as the salvage endpoints report it -
 * balance items (no instance) are always "new". */
type SalvageCondition = "new" | "used" | "damaged" | "broken";

/** A worn instance&apos;s salvage penalty - mirrors backend data/
 * item-conditions.json "salvagePenalty" (used -10pp, damaged -25pp, broken
 * -50pp, floored at 0). Display only: recoveredUnits already has it applied
 * server-side. */
const SALVAGE_CONDITION_PENALTY: Partial<Record<SalvageCondition, { percent: number; label: string }>> = {
  used: { percent: 10, label: "used" },
  damaged: { percent: 25, label: "dam" },
  broken: { percent: 50, label: "broken" },
};

/** One raw material's yield formula, e.g. "25 + 0 skill + 5 tool + 0 charm
 * -20% used = 24%" - the condition penalty sits inside the same formula
 * (left out entirely for a "new" item) and the result is the effective
 * percent. Shared by every salvage view (single item, home, containers). */
function SalvageFormulaLine({ breakdown, condition }: { breakdown: SalvageYield; condition?: SalvageCondition }) {
  const penalty = condition ? SALVAGE_CONDITION_PENALTY[condition] : undefined;
  const effective = penalty ? Math.max(breakdown.total - penalty.percent, 0) : breakdown.total;
  return (
    <p className={styles.salvageFormulaLine}>
      {breakdown.base} + {breakdown.skill} skill +{" "}
      <span className={breakdown.tool === 0 ? styles.salvageFormulaZero : undefined}>{breakdown.tool} tool</span> +{" "}
      {breakdown.charm} charm{" "}
      {penalty && (
        <>
          <span className={styles.salvageFormulaPenalty}>
            -{penalty.percent}% {penalty.label}
          </span>{" "}
        </>
      )}
      = {effective}%
    </p>
  );
}

type ChopBlockRow = {
  id: string;
  kind: "instance" | "balance";
  name: string;
  tier: number;
  owned: number;
  materials: SalvageMaterial[];
  preselected?: boolean;
  condition?: SalvageCondition;
};

function flattenChopBlockMaterials(materials: SalvageMaterial[]): { id: string; name: string; qty: number }[] {
  const merged = new Map<string, { id: string; name: string; qty: number }>();
  for (const material of materials) {
    for (const line of material.recovered) {
      const existing = merged.get(line.id);
      if (existing) existing.qty += line.qty;
      else merged.set(line.id, { id: line.id, name: line.name, qty: line.qty });
    }
  }
  return [...merged.values()];
}

export function ChopBlockPopup({
  characterId,
  onPlayerDataUpdated,
  onClose,
  preSelectedIds,
  source = "home",
}: {
  characterId: string;
  onPlayerDataUpdated?: (data: RawPlayerData) => void;
  onClose: () => void;
  /** What the multi-select bar selected - the only way to salvage. */
  preSelectedIds: Set<string>;
  /** Salvaging only happens at home or camp, from the multi-select bar. */
  source?: "home" | "camp";
}) {
  const [rows, setRows] = useState<ChopBlockRow[] | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());

  useEffect(() => {
    // An empty selection means nothing to salvage - not "everything",
    // which is what the preview answers when no `selected` is sent.
    if (preSelectedIds.size === 0) {
      setRows([]);
      return;
    }
    let cancelled = false;
    const url = `/api/auth/me/characters/${characterId}/${source}/salvage-preview?selected=${[...preSelectedIds].join(",")}`;
    fetch(url, { credentials: "include" })
      .then((res) => (res.ok ? res.json() : null))
      .then((data: { rows: ChopBlockRow[] } | null) => {
        if (cancelled) return;
        const loaded = data?.rows ?? [];
        setRows(loaded);
        setSelected(new Set(loaded.map((row) => row.id)));
      })
      .catch(() => {
        if (!cancelled) setRows([]);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [characterId, source]);

  const toggle = (id: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const grandTotal = flattenChopBlockMaterials(
    (rows ?? []).filter((row) => selected.has(row.id)).flatMap((row) => row.materials)
  );

  const emptyLabel = source === "camp" ? "Nothing at camp can be salvaged right now." : "Nothing in home can be salvaged right now.";

  return (
    <HoldActionPopup
      headline="Salvage All"
      overlayClassName={styles.chopBlockOverlay}
      cardClassName={styles.chopBlockCard}
      iconClassName={styles.chopBlockIcon}
      label="Hold to unmake"
      icon="/images/character/chopping_block.png"
      tone="salvage"
      characterId={characterId}
      disabled={rows === null || selected.size === 0}
      onConfirm={() =>
        postJson(`/api/auth/me/characters/${characterId}/${source}/salvage-all`, {
          selected: [...selected],
        })
      }
      onPlayerDataUpdated={onPlayerDataUpdated}
      onClose={onClose}
    >
      {rows === null ? (
        <p className={styles.salvageResultText}>Checking what can be salvaged…</p>
      ) : rows.length === 0 ? (
        <p className={styles.salvageResultText}>{emptyLabel}</p>
      ) : (
        <>
          <div className={styles.chopBlockList}>
            <div className={`${styles.salvageDestroyDivider} ${styles.salvageDestroyDividerTight}`} />
            <p className={styles.salvageFinalLine}>
              Salvaged: {grandTotal.length > 0 ? grandTotal.map((line) => `${line.qty}× ${line.name}`).join(", ") : "nothing"}
            </p>
            <div className={`${styles.salvageDestroyDivider} ${styles.salvageDestroyDividerSpaced}`} />
            {rows.map((row) => (
              <div key={row.id} className={styles.chopBlockRow}>
                <label className={styles.chopBlockRowHeader}>
                  <input type="checkbox" checked={selected.has(row.id)} onChange={() => toggle(row.id)} />
                  <span className={styles.chopBlockRowName}>
                    {row.name}
                    {row.owned > 1 ? ` x${row.owned}` : ""}
                  </span>
                </label>
                <div className={styles.salvageMaterialsList}>
                  {row.materials.map((material) => (
                    <div key={material.rawFamilyId} className={styles.salvageMaterialRow}>
                      <p className={styles.salvageMaterialHeader}>
                        <span>{material.rawName}</span>
                        <span className={`${styles.salvageMaterialAmounts} ${material.recoveredUnits === 0 ? styles.salvageAmountZero : selected.has(row.id) ? styles.salvageAmountPositive : styles.salvageAmountMuted}`}>
                          {material.recoveredUnits}/{material.totalUnits}
                        </span>
                      </p>
                      <SalvageFormulaLine breakdown={material.yieldBreakdown} condition={row.condition} />
                      {(material.minimumBonus ?? 0) > 0 && (
                        <p className={styles.salvageFormulaLine}>
                          +{material.minimumBonus} saved from the {row.condition} item
                        </p>
                      )}
                    </div>
                  ))}
                  <p className={selected.has(row.id) ? styles.salvageFinalLine : styles.salvageFinalLineMuted}>
                    Salvaged:{" "}
                    {flattenChopBlockMaterials(row.materials)
                      .map((line) => `${line.qty}× ${line.name}`)
                      .join(", ") || "nothing"}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </>
      )}
    </HoldActionPopup>
  );
}
