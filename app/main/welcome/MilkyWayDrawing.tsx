import { useId } from "react";
import type { Point } from "@/app/lib/sky";
import { milkyWay, WHOLE, type GlowTone, type Patch, type TintTone } from "./milkyWay";
import styles from "./SkyMap.module.css";

// The Milky Way as the sky of souls draws it, in the map's drawing (400 wide): used by the
// star map (SkyMap.tsx) and, a stretch of it, by the tutorial's constellation.

/** The drawing's geometry: the centre, the rim, and the disc's radius (a disc point times
 *  DISC from the centre). */
export const R = 200;
export const RIM = 198.5;
export const DISC = 179;

const px = ([x, y]: Point): [number, number] => [R + x * DISC, R + y * DISC];
const at = ([x, y]: Point) => `${(R + x * DISC).toFixed(1)} ${(R + y * DISC).toFixed(1)}`;
const path = (points: Point[]) => `M${points.map(at).join("L")}`;

// Each layer of the Milky Way blurred (in the drawing's units), and how far round it (in % of
// its size) the blur may reach.
const MILKY_BLUR = { mist: [14, 40], soft: [6, 30], tint: [9, 30], haze: [3, 20], dust: [2, 20] } as const;
const MILKY_TONE: Record<GlowTone | TintTone, string> = {
  edge: styles.milkyEdge,
  haze: styles.milkyHaze,
  glow: styles.milkyGlow,
  core: styles.milkyCore,
  tan: styles.milkyTan,
  rust: styles.milkyRust,
  umber: styles.milkyUmber,
  cream: styles.milkyCream,
  blue: styles.milkyBlue,
  rose: styles.milkyRose,
};

/** A soft round patch of the Milky Way. */
function MilkyPatch({ patch: { at: p, r }, alpha, className }: { patch: Patch; alpha: string; className?: string }) {
  const [x, y] = px(p);
  return <circle cx={x.toFixed(1)} cy={y.toFixed(1)} r={(r * DISC).toFixed(1)} fillOpacity={alpha} className={className} />;
}

/** The Milky Way (milkyWay.ts): a broad faint glow, colour, star clouds, the dark dust and
 *  its own small stars, each layer soft, clipped to the disc (`clip`, unless a picture shows
 *  only part of it - the tutorial's constellation). The small map and the big one each have
 *  their own filters. */
export function MilkyWay({ disc, clip = true }: { disc: number; clip?: boolean }) {
  const id = useId().replace(/[^A-Za-z0-9_-]/g, "");
  const { glow, tints, clouds, lanes, holes, stars } = milkyWay(disc);
  const url = (name: string) => `url(#${id}-${name})`;
  const ends = ({ from, to }: { from: Point; to: Point }) => {
    const [[x1, y1], [x2, y2]] = [px(from), px(to)];
    return { x1: x1.toFixed(1), y1: y1.toFixed(1), x2: x2.toFixed(1), y2: y2.toFixed(1) };
  };
  // Its stars, one path per brightness: a thousand circles would be a thousand elements.
  const dots = new Map<string, string>();
  for (const s of stars) {
    const [x, y] = px(s.at);
    const [r, d] = [s.r.toFixed(2), (2 * s.r).toFixed(2)];
    const o = s.a.toFixed(2);
    dots.set(o, `${dots.get(o) ?? ""}M${(x - s.r).toFixed(2)} ${y.toFixed(1)}a${r} ${r} 0 1 0 ${d} 0a${r} ${r} 0 1 0 -${d} 0`);
  }
  return (
    <>
      <defs>
        <clipPath id={`${id}-clip`}>
          <circle cx={R} cy={R} r={RIM} />
        </clipPath>
        {Object.entries(MILKY_BLUR).map(([name, [blur, reach]]) => (
          <filter key={name} id={`${id}-${name}`} x={`-${reach}%`} y={`-${reach}%`} width={`${100 + 2 * reach}%`} height={`${100 + 2 * reach}%`}>
            <feGaussianBlur stdDeviation={blur} />
          </filter>
        ))}
      </defs>
      <g clipPath={clip ? url("clip") : undefined} opacity={WHOLE[disc]} className={styles.milky}>
        <g filter={url("mist")}>
          <path d={`${path(glow[0].points)}Z`} fillOpacity={glow[0].alpha.toFixed(3)} className={MILKY_TONE[glow[0].tone]} />
        </g>
        <g filter={url("soft")}>
          {glow.slice(1).map((l) => (
            <path key={l.tone} d={`${path(l.points)}Z`} fillOpacity={l.alpha.toFixed(3)} className={MILKY_TONE[l.tone]} />
          ))}
        </g>
        <g filter={url("tint")}>
          {tints.map((t, i) => <MilkyPatch key={i} patch={t} alpha={t.a.toFixed(3)} className={MILKY_TONE[t.tone]} />)}
        </g>
        <g filter={url("haze")}>
          {clouds.map((c, i) => <MilkyPatch key={i} patch={c} alpha={c.a.toFixed(3)} className={c.warm ? styles.milkyWarm : styles.milkyCool} />)}
        </g>
        <g filter={url("tint")} className={styles.milkyFringe}>
          {lanes.map((l, i) => <line key={i} {...ends(l)} strokeOpacity={(l.a * 0.28).toFixed(2)} strokeWidth={(l.w * DISC * 2.6).toFixed(2)} />)}
        </g>
        <g filter={url("dust")} className={styles.milkyDust}>
          {lanes.map((l, i) => <line key={i} {...ends(l)} strokeOpacity={l.a.toFixed(2)} strokeWidth={(l.w * DISC).toFixed(2)} />)}
          {holes.map((hole, i) => <MilkyPatch key={`hole ${i}`} patch={hole} alpha={hole.a.toFixed(2)} />)}
        </g>
        {[...dots].map(([o, d]) => <path key={o} d={d} opacity={o} className={styles.star} />)}
      </g>
    </>
  );
}
