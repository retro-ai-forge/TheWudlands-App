import { useEffect, useRef } from "react";

/** A screen over the page (SkyDialog, ProfessionsDialog): takes the focus when it opens,
 *  closes on Escape, and gives the focus back to what had it (the button that opened it). */
export function useModal<T extends HTMLElement>(onClose: () => void) {
  const box = useRef<T>(null);

  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    box.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      before?.focus?.();
    };
  }, [onClose]);

  return box;
}
