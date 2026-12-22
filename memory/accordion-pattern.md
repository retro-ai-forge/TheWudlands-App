---
name: accordion-pattern
description: Fold-outs - the website uses the shared fold.module.css; the game screens keep their own accordion classes
metadata:
  type: project
---

Website fold-outs (`<details>`) all use `app/styles/fold.module.css`: `fold`, `summary`, `body`, `inner` for a fold inside a fold, and `fold.crimson` / `fold.ash` for the red and grey twins. The name stands left in capitals with ▾/▴ on the right, no brackets in the name, no page-local fold styles. Rows inside a fold (a name over its description) are the page's own, such as `.entry` in the Guide's Before the road (`app/guide/HeroFolds.module.css`; Origins was folded into the Guide on 2026-12-22).

The game screens after login keep their earlier look, including the `.accordionItem` / `.accordionHeader` classes in `CharacterTabs.module.css` (used by the crafting view).

**Why:** the user asked for one fold look across the website (`docs/WEBSITE.md` "The look"); the game view keeps its earlier look on purpose (`html[data-view="game"]`).
