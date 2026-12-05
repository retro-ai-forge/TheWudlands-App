import Image from "next/image";
import PathSparks from "./PathSparks";
import PictureGlows, { type Glow } from "./PictureGlows";
import styles from "./LivingPicture.module.css";

/** A map picture that lives: a spark travels its painted arrows (paths, from
 *  scripts/trace_picture_paths.py), now and then one of its doors lights up
 *  and its flares flicker (PictureGlows). The World page's Minne map and the
 *  Guide's map of names. The layers lie exactly over the picture, so the frame
 *  carries the margins and the picture none. */
export default function LivingPicture({
  src,
  width,
  height,
  sizes,
  alt,
  className,
  imageClassName,
  paths,
  doors = [],
  flares = [],
}: {
  src: string;
  width: number;
  height: number;
  sizes: string;
  alt: string;
  /** The frame's own class (margins, border). */
  className?: string;
  imageClassName?: string;
  paths: number[][];
  doors?: Glow[];
  flares?: Glow[];
}) {
  return (
    <div className={`${styles.frame} ${className ?? ""}`}>
      <Image src={src} width={width} height={height} sizes={sizes} alt={alt} className={imageClassName} />
      <PictureGlows doors={doors} flares={flares} width={width} height={height} />
      <PathSparks paths={paths} width={width} />
    </div>
  );
}
