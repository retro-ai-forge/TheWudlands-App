import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { watchSeen } from "@/app/main/picture/seen";
import { greatRuneOf, runeConnections, runeOf, runeSkills } from "@/app/lib/runes";
import { CHAKRA_SLOTS, SOUL_CROSSROADS, SOUL_PER_RUNE, awakeLines, soulPoints } from "../chakras";
import { getTierIndicator } from "../inventory/labels";
import { postJson } from "../inventory/moves";
import type { BlueprintTierInfo, RawPlayerData } from "../inventory/types";
import type { SlotCharacterSummary } from "../../types";
import { BoundRune } from "./BoundRune";
import { HoldButton } from "./HoldButton";
import { LINE_BOXES } from "./lineBoxes.generated";
import styles from "./SoulPage.module.css";

const PICTURES = "/images/character/soul";
/** How long a place is pressed to add or remove its rune, and a rune's button to do it. */
const PRESS_MS = 600;
const CONFIRM_MS = 1000;

const KIND_ORDER = ["great", "general", "scratched"] as const;

type Open = { place: number; what: "info" | "add" | "remove"; tried?: string };

/** "2 lines", as the subject of a sentence. */
const linesText = (count: number) => (count === 0 ? "No line" : count === 1 ? "One line" : `${count} lines`);

/** Why this hero's soul can't be touched right now, null if it can (the server
 *  decides, backend/runes.py). */
function closedReason(character: SlotCharacterSummary, storage: "home" | "camp" | null): string | null {
  const [life, ...conditions] = character.vitalStatus;
  if (life !== "alive") return "The dead bind no runes.";
  if (conditions.includes("soulless")) return "There is no soul to bind a rune to. The runes wait in silence until it returns.";
  if (!storage) return "On the road the soul stays closed. Runes are bound and broken out at home or at camp.";
  return null;
}

/**
 * The soul page: ten places joined by rusted vines, and the runes bound to
 * them (ARCHITECTURE.md "Runes", backend/runes.py). A tap on a place tells
 * about it; pressing it longer adds a rune, or breaks the one there out.
 * Rendered over the hero's dimmed portrait on the back of BodyTab's frame.
 */
export function SoulPage({ character, catalog, resting, shown, storageLoaded, onPlayerDataUpdated }: {
  character: SlotCharacterSummary;
  catalog: BlueprintTierInfo;
  resting: boolean;
  /** Turned towards the player: the circles rest while it isn't. */
  shown: boolean;
  /** Whether the home (the camp while resting) is in `character` yet: it loads once this page is shown. */
  storageLoaded: boolean;
  onPlayerDataUpdated?: (data: RawPlayerData) => void;
}) {
  const [open, setOpen] = useState<Open | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const page = useRef<HTMLDivElement>(null);
  const sheet = useRef<HTMLDivElement>(null);
  const justHeld = useRef(false);

  const [seen, setSeen] = useState(false);
  useEffect(() => (page.current ? watchSeen(page.current, setSeen) : undefined), []);

  const show = (next: Open | null) => {
    setError(null);
    setOpen(next);
  };
  // The keyboard follows into the sheet: Escape closes it.
  const sheetKey = open ? `${open.place} ${open.what} ${open.tried ?? ""}` : "";
  useEffect(() => {
    if (sheetKey) sheet.current?.focus({ preventScroll: true });
  }, [sheetKey]);

  const bound = character.runes;
  const filled = new Set(Object.keys(bound).map(Number));
  const soul = soulPoints(character.attr);
  const limit = Math.min(CHAKRA_SLOTS.length, Math.floor(soul / SOUL_PER_RUNE));
  const full = filled.size >= limit;
  const storage = !character.availability.inAdventure ? "home" : resting ? "camp" : null;
  const closed = closedReason(character, storage);
  const silent = character.vitalStatus.includes("soulless");
  const awake = awakeLines(silent ? new Set() : filled);

  // The runes at hand: at home (or the camp) and in the bags, never the vault.
  const stock = new Map<string, number>();
  for (const where of [storage, "backpack", "saddlepack", "cart"] as const) {
    if (!where) continue;
    for (const [itemId, count] of Object.entries(character.gear.itemBalances[where] ?? {})) {
      if (count > 0 && runeOf(itemId)) stock.set(itemId, (stock.get(itemId) ?? 0) + count);
    }
  }
  const boundFamilies = new Set(Object.values(bound).map((itemId) => runeOf(itemId)?.id));
  const fitting = (place: number) =>
    [...stock.keys()]
      .map((itemId) => ({ itemId, ...runeOf(itemId)! }))
      .filter((rune) => rune.place == null || rune.place === place)
      .sort((a, b) => KIND_ORDER.indexOf(a.kind) - KIND_ORDER.indexOf(b.kind) || b.tier - a.tier || a.name.localeCompare(b.name));

  const nameOf = (itemId: string) => catalog[itemId]?.name ?? "Rune";
  const change = async (what: "bind" | "break", place: number, itemId: string) => {
    if (pending) return;
    setPending(true);
    setError(null);
    const result = await postJson(`/api/auth/me/characters/${character.id}/runes/${place}/${what}`, { itemId })
      .catch(() => ({ ok: false as const, detail: null }));
    setPending(false);
    if (!result.ok) {
      setError(typeof result.detail === "string" ? result.detail : what === "bind" ? "The rune could not be bound." : "The rune could not be broken out.");
      return;
    }
    onPlayerDataUpdated?.(result.data);
    show(null);
  };

  const sheetFor = ({ place, what, tried }: Open): { title: string; body: ReactNode } => {
    const label = CHAKRA_SLOTS[place - 1].label;
    const itemId: string | undefined = bound[place];
    const connections = runeConnections(place, filled);
    const about = (id: string) => (
      <p>
        {getTierIndicator(runeOf(id)?.tier ?? 1)} Helps with: {runeSkills(runeOf(id)?.id ?? "")}.
      </p>
    );

    if (itemId) {
      if (what === "info" || closed) {
        return {
          title: `${label}: ${nameOf(itemId)}`,
          body: (
            <>
              {catalog[itemId]?.description && <p className={styles.lore}>{catalog[itemId].description}</p>}
              {about(itemId)}
              <p>{linesText(connections)} {connections > 1 ? "hold" : "holds"} it.</p>
              <p className={styles.hint}>{closed ?? "Press the rune longer to break it out."}</p>
            </>
          ),
        };
      }
      return {
        title: `Break out ${nameOf(itemId)}?`,
        body: (
          <>
            <p>The binding takes the stone with it: the place is free again, the rune is gone for good.</p>
            <div className={styles.actions}>
              <HoldButton ms={CONFIRM_MS} className={`${styles.action} ${styles.breaking}`} disabled={pending} onHold={() => change("break", place, itemId)}>
                Hold to break it out
              </HoldButton>
              <button type="button" className={styles.action} onClick={() => show(null)}>Keep it</button>
            </div>
          </>
        ),
      };
    }

    if (what === "info" || closed || full) {
      return {
        title: label,
        body: (
          <>
            <p>
              An empty ring. The {label} Rune is at home here, any general or scratched rune fits too.
            </p>
            <p>The {label} Rune helps with: {runeSkills(greatRuneOf(place).id)}.</p>
            <p>{linesText(connections)} would hold a rune here.</p>
            <p className={styles.hint}>
              {closed ??
                (full
                  ? limit === 0
                    ? `The first rune takes ${SOUL_PER_RUNE} Soul.`
                    : `A Soul of ${soul} holds ${limit === 1 ? "one rune, and it is" : `${limit} runes, and all are`} bound.`
                  : "Press the ring longer to bind a rune.")}
            </p>
          </>
        ),
      };
    }

    if (tried) {
      return {
        title: nameOf(tried),
        body: (
          <>
            {about(tried)}
            <p>{linesText(connections)} would hold it.</p>
            <p className={styles.hint}>Bound for good: broken out, it is gone.</p>
            <div className={styles.actions}>
              <HoldButton ms={CONFIRM_MS} className={styles.action} disabled={pending} onHold={() => change("bind", place, tried)}>
                Hold to bind it to {label}
              </HoldButton>
              <button type="button" className={styles.action} onClick={() => show({ place, what: "add" })}>Back</button>
            </div>
          </>
        ),
      };
    }

    const all = fitting(place);
    const free = all.filter((rune) => !boundFamilies.has(rune.id));
    const taken = [...new Set(all.filter((rune) => boundFamilies.has(rune.id)).map((rune) => rune.name))];
    const where = storage === "camp" ? "in the camp or the bags" : "at home or in the bags";
    if (!storageLoaded) return { title: label, body: <p>Searching for runes {where}…</p> };
    return {
      title: label,
      body: (
        <>
          <p>
            {free.length > 0
              ? `These fit here, ${where}:`
              : `Nothing ${where} fits here. The ${label} Rune does, and any general or scratched rune.`}
          </p>
          <ul className={styles.runes}>
            {free.map(({ itemId: id }) => (
              <li key={id}>
                <button type="button" onClick={() => show({ place, what: "add", tried: id })}>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={catalog[id]?.icon} alt="" />
                  <span>
                    {nameOf(id)}{stock.get(id)! > 1 && ` ×${stock.get(id)}`}
                    <small>{getTierIndicator(runeOf(id)!.tier)} {runeSkills(runeOf(id)!.id)}</small>
                  </span>
                </button>
              </li>
            ))}
          </ul>
          {taken.length > 0 && <p className={styles.hint}>A soul takes only one rune of each type. Already bound: {taken.join(", ")}.</p>}
        </>
      ),
    };
  };

  const content = open && sheetFor(open);
  const line = (name: keyof typeof LINE_BOXES) => {
    const [left, top, width, height] = LINE_BOXES[name];
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        key={name}
        src={`${PICTURES}/${name}.webp`}
        alt=""
        className={`${styles.line} ${awake.has(name) ? styles.awake : ""}`}
        style={{ left: `${left}%`, top: `${top}%`, width: `${width}%`, height: `${height}%` }}
      />
    );
  };

  return (
    <div
      ref={page}
      className={`${styles.page} ${shown && seen ? styles.alive : ""}`}
      // The click after a finished hold belongs to nothing any more (HoldButton).
      onPointerDownCapture={() => { justHeld.current = false; }}
      onKeyDownCapture={() => { justHeld.current = false; }}
      onClickCapture={(e) => {
        if (!justHeld.current) return;
        justHeld.current = false;
        e.stopPropagation();
      }}
      onClick={(e) => {
        if (!open) return; // the frame turns back to the portrait
        e.stopPropagation();
        show(null);
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape" && open) {
          e.stopPropagation();
          show(null);
        }
      }}
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={`${PICTURES}/web.webp`} alt="The ten places of the soul and the lines between them" className={styles.web} />
      {(Object.keys(LINE_BOXES) as (keyof typeof LINE_BOXES)[]).filter((name) => name !== "upper" && name !== "lower").map(line)}
      {SOUL_CROSSROADS.map(({ name, top }) => (
        <div key={name} className={`${styles.glow} ${awake.has(name) ? styles.awake : ""}`} style={{ top: `${top}%` }} />
      ))}
      {SOUL_CROSSROADS.map(({ name }) => line(name))}

      {CHAKRA_SLOTS.map(({ number, top, left }) => {
        const tried = open?.place === number ? open.tried : undefined;
        const itemId: string | undefined = bound[number] ?? tried;
        return itemId && <BoundRune key={`${number} ${itemId}`} itemId={itemId} icon={catalog[itemId]?.icon} top={top} left={left} faint={!bound[number]} />;
      })}

      {CHAKRA_SLOTS.map(({ number, label, top, left }) => {
        const itemId: string | undefined = bound[number];
        const trying = open?.place === number && open.tried;
        return (
          <HoldButton
            key={number}
            ms={PRESS_MS}
            className={[
              styles.place,
              itemId ? styles.filled : full || closed ? styles.dim : "",
              open?.place === number ? styles.chosen : "",
            ].join(" ")}
            style={{ top: `${top}%`, left: `${left}%` }}
            label={itemId ? `${label}: ${nameOf(itemId)}` : `${label}, empty`}
            onTap={() => show({ place: number, what: "info" })}
            onHold={() => {
              justHeld.current = true;
              show({ place: number, what: itemId ? "remove" : "add" });
            }}
          >
            {!itemId && !trying && label}
          </HoldButton>
        );
      })}

      <div className={styles.count}>
        <span>Runes {filled.size} of {limit}</span>
        {full && limit < CHAKRA_SLOTS.length && <span>Next at {(limit + 1) * SOUL_PER_RUNE} Soul</span>}
      </div>

      {shown && content && (
        <div
          key={sheetKey}
          ref={sheet}
          className={`${styles.sheet} ${open.place >= 7 ? styles.high : styles.low}`}
          role="dialog"
          aria-label={content.title}
          tabIndex={-1}
          onClick={(e) => e.stopPropagation()}
        >
          <h3>{content.title}</h3>
          {content.body}
          {error && <p className={styles.error} role="alert">{error}</p>}
          <button type="button" className={styles.close} aria-label="Close" onClick={() => show(null)}>×</button>
        </div>
      )}
    </div>
  );
}
