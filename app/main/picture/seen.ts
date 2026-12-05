/** Tells onChange whether el can be seen: on screen and the tab not hidden.
 *  Starts unseen; returns the function that stops watching. For the World
 *  page's living picture (PathSparks, PictureGlows), which rests unseen. */
export function watchSeen(el: Element, onChange: (seen: boolean) => void): () => void {
  let inView = false;
  let seen = false;
  const update = () => {
    const now = inView && !document.hidden;
    if (now !== seen) {
      seen = now;
      onChange(now);
    }
  };
  const eye = new IntersectionObserver((entries) => {
    inView = entries[entries.length - 1].isIntersecting;
    update();
  });
  eye.observe(el);
  document.addEventListener("visibilitychange", update);
  return () => {
    eye.disconnect();
    document.removeEventListener("visibilitychange", update);
  };
}
