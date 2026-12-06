import { useEffect, useId, useRef, useState } from "react";
import styles from "./FoldPicker.module.css";

// A choice from a grouped list, drawn by the page itself: a button showing the
// choice, and under it, in the page's flow, a list that folds open. Replaces a
// native <select>, whose picker a phone draws on its own (Android at the phone's
// own, often large, font size and colours, with optgroup labels lost or
// unreadable) - the same fix as the recipe viewer's recipe picker
// (public/craft/recipe-viewer.template.html, "Recipe picker").

export interface FoldPickerOption {
  value: string;
  label: string;
}

export interface FoldPickerGroup {
  label: string;
  options: FoldPickerOption[];
}

interface Props {
  value: string;
  groups: FoldPickerGroup[];
  onChange: (value: string) => void;
  /** Shown on the button while nothing is chosen. */
  placeholder: string;
  /** The list's name for screen readers. */
  label: string;
}

export function FoldPicker({ value, groups, onChange, placeholder, label }: Props) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const chosen = groups.flatMap((g) => g.options).find((o) => o.value === value);

  const options = () => [...(listRef.current?.querySelectorAll<HTMLButtonElement>("[role=option]") ?? [])];

  // On opening: the chosen entry a third of the way down the list (scrollTop,
  // not scrollIntoView, which would scroll the page as well).
  useEffect(() => {
    if (!open || !listRef.current) return;
    const list = listRef.current;
    const current = list.querySelector<HTMLElement>('[aria-selected="true"]');
    list.scrollTop = current ? Math.max(0, current.offsetTop - list.clientHeight / 3) : 0;
  }, [open]);

  // A tap anywhere else folds it shut.
  useEffect(() => {
    if (!open) return;
    const onPointerDown = (e: PointerEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  function choose(next: string) {
    setOpen(false);
    buttonRef.current?.focus({ preventScroll: true });
    if (next !== value) onChange(next);
  }

  function onButtonKeyDown(e: React.KeyboardEvent) {
    if (e.key !== "ArrowDown") return;
    e.preventDefault();
    setOpen(true);
    // After the list has rendered.
    requestAnimationFrame(() => {
      const items = options();
      (items.find((o) => o.getAttribute("aria-selected") === "true") ?? items[0])?.focus({ preventScroll: true });
    });
  }

  function onListKeyDown(e: React.KeyboardEvent) {
    const items = options();
    const i = items.indexOf(document.activeElement as HTMLButtonElement);
    if (e.key === "Escape") {
      e.preventDefault();
      setOpen(false);
      buttonRef.current?.focus({ preventScroll: true });
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      items[Math.min(items.length - 1, Math.max(0, i + (e.key === "ArrowDown" ? 1 : -1)))]?.focus();
    } else if (e.key === "Home" || e.key === "End") {
      e.preventDefault();
      items[e.key === "Home" ? 0 : items.length - 1]?.focus();
    }
  }

  return (
    <div ref={rootRef} className={styles.picker}>
      <button
        ref={buttonRef}
        type="button"
        className={`${styles.button} ${chosen ? styles.chosen : ""}`}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => setOpen((o) => !o)}
        onKeyDown={onButtonKeyDown}
      >
        <span className={`${styles.buttonLabel} ${chosen ? "" : styles.placeholder}`}>
          {chosen ? chosen.label : placeholder}
        </span>
        <span className={styles.arrow} aria-hidden="true">▾</span>
      </button>
      <div ref={listRef} id={listId} role="listbox" aria-label={label} className={styles.list} hidden={!open} onKeyDown={onListKeyDown}>
        {groups.filter((g) => g.options.length > 0).map((group) => (
          <div key={group.label} role="group" aria-label={group.label}>
            <div className={styles.group} aria-hidden="true">{group.label}</div>
            {group.options.map((option) => (
              <button
                key={option.value}
                type="button"
                role="option"
                aria-selected={option.value === value}
                className={styles.option}
                onClick={() => choose(option.value)}
              >
                {option.label}
              </button>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}
