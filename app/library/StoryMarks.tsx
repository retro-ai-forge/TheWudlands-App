// The small pictures for a story's numbers on the backs of the Library's covers:
// the weeks as a 4-segment glass tube, the party size as light purple bubbles,
// the tier as its icon - and the words for its genres and its access. The tale
// page's menu shows a story with them too (app/tale/TaleMenu.tsx).

import storyGenres from "../../backend/data/story-genres.json";

const gold = "var(--c-muted)";

/** The genres the platform knows (backend/data/story-genres.json): only they
 *  have an icon, /icons/tag-{id}.png. An old submission may hold another word. */
export const GENRE_IDS = new Set(storyGenres.categories.flatMap((c) => c.genres.map((g) => g.id)));

/** What each genre stands for (the same file): shown when a genre on a card's
 *  back is tapped, and in the Story Tags on the Create page. */
export const GENRE_DESCS: Record<string, string> = Object.fromEntries(
  storyGenres.categories.flatMap((c) => c.genres.map((g) => [g.id, g.desc])),
);

/** A genre id as a word: "horror" is "Horror". */
export const genreLabel = (id: string) => id.charAt(0).toUpperCase() + id.slice(1);

/** How players get runs of a story ($meta_access). */
export const ACCESS_LABELS: Record<string, string> = { free: "Free", trial: "One free try", paid: "Paid" };

// Duration shown as a 4-segment "thermometer" glass tube — one lit segment per
// week (1–4). Clamped to the 1–4 range the author picks.
export function DurationTube({ weeks }: { weeks?: number }): React.ReactNode {
  if (weeks == null) return null;
  const filled = Math.max(0, Math.min(4, weeks));
  return (
    <span
      title={`${weeks} week${weeks === 1 ? "" : "s"}`}
      style={{
        position: "relative",
        display: "inline-flex",
        width: "72px",
        height: "7px",
        border: `1px solid ${gold}`,
        borderRadius: "var(--r-box)",
        overflow: "hidden",
        background: "var(--c-panel)",
        verticalAlign: "middle",
        boxShadow: "inset 0 1px 2px rgba(0,0,0,0.6)",
      }}
    >
      {[0, 1, 2, 3].map((i) => (
        <span
          key={i}
          style={{
            flex: 1,
            borderRight: i < 3 ? `1px solid ${gold}` : undefined,
            background:
              i < filled
                ? "linear-gradient(180deg, #8fd16a 0%, #5fae3f 45%, #3c7a26 100%)"
                : "transparent",
          }}
        />
      ))}
      {/* Glass glare across the top. */}
      <span
        style={{
          position: "absolute",
          inset: 0,
          borderRadius: "var(--r-box)",
          pointerEvents: "none",
          background:
            "linear-gradient(180deg, rgba(255,255,255,0.3) 0%, rgba(255,255,255,0.06) 42%, rgba(255,255,255,0) 55%)",
        }}
      />
    </span>
  );
}

// Max party size shown as filled circles — one per allowed character (1–4).
export function CharDots({ count }: { count?: number }): React.ReactNode {
  if (count == null) return null;
  const n = Math.max(1, Math.min(4, count));
  return (
    <span
      title={`${count} character${count === 1 ? "" : "s"}`}
      style={{ display: "inline-flex", gap: "3px", verticalAlign: "middle" }}
    >
      {Array.from({ length: n }, (_, i) => (
        <span
          key={i}
          style={{
            width: "9px",
            height: "9px",
            borderRadius: "50%",
            background: "radial-gradient(circle at 35% 30%, #d9b8f0, #9b6fc9)",
            border: "1px solid #7a5aa0",
          }}
        />
      ))}
    </span>
  );
}

// Tier icons live at /icons/t{1..6}.png (same art the character screens use),
// with the number beside them. Out of that range: the number alone.
export function TierValue({ tier }: { tier?: number }): React.ReactNode {
  if (tier == null) return null;
  if (tier < 1 || tier > 6) return tier;
  return (
    <>
      {/* eslint-disable-next-line @next/next/no-img-element -- tiny fixed icons */}
      <img
        src={`/icons/t${tier}.png`}
        alt=""
        draggable={false}
        style={{ width: "1.2em", height: "1.2em", objectFit: "contain", verticalAlign: "-0.25em" }}
      />{" "}
      {tier}
    </>
  );
}
