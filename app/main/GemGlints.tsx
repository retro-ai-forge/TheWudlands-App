import gem from "@/app/styles/gem.module.css";

/** A gem's two glints, the pale star and the blood heartbeat
 *  (app/styles/gem.module.css). Put them in a positioned box centred on the
 *  stone, beside the stone and not inside it; the box sets the cycles. */
export function GemGlints() {
  return (
    <>
      <i className={`${gem.glint} ${gem.pale}`} />
      <i className={`${gem.glint} ${gem.blood}`} />
    </>
  );
}
