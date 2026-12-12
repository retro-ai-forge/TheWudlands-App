"""The tutorials: steps checked by the server, a star for a whole tutorial.

The tutorials and their steps are in data/tutorials.json (the tutorial page
reads the same file). A player works through a set's tutorials in order and
through a tutorial's steps in order; reading is free, earning needs a login.

`attempt(address, tutorial_id, step_id, story_id)` is the one way in: the
tutorial page's Finish buttons and the editor's "Tutorial check" both call it.
The browser names the step it is showing, but that only picks which check
runs - the server credits a step only when it is the player's next open one.
A finished step can be checked again (it reports, never earns twice), a step
further on is refused, and a step once earned is never taken back - unless the
player starts an unfinished tutorial over (`reset`, Quest 2's Reset button).

When the last step of a tutorial is earned, its star is earned (`starAt`), but it
stays off the star maps (decided 2026-12-11): only the quest page shows it, and a
hero's star map offers the claim. `claim_open_stars` gives every waiting quest star
to that one hero at once (decided 2026-12-08; spreading them over heroes happens
by claiming again after more quests): each is recorded in the player's sky then,
like a story run (sky.record: story id 'tutorial-<id>', a success of that hero's,
title its starTitle, genre 'other' = the Uncharted region), taking its star in the
large set, and the quests are marked `claimedBy`/`claimedAt`. So a waiting quest
star lights no figure and is never lost to a set turning grey.

Progress: collection `tutorial_progress`, `_id` = address (and `address`, so
the key account cleanup finds it), `{tutorials: {tutorialId: {steps: {stepId:
when}, story: storyId, seen: {stepId: {storyId, name, ifid}}, finishedAt,
starAt}}}`. `story` is the story the quest worked on last; `seen` is what each passed
story step saw, for the page's before/after; `claimedBy`/`claimedAt` once its
star went to a hero.

Modules: common (the quests' data and what every check shares), one module of
checks per quest set (set1_easy_peasy, set2_pictures_and_style,
set2_paths_and_chance, set3_ready_for_wudlands), progress (the checks by name,
attempt, reset, claiming).
"""

from backend.tutorials.common import (
    DEFAULT_STORY_NAMES,
    NO_WAY_BACK_TO_START,
    STAR_PREFIX,
    START_SCENE,
    UnknownTutorial,
    star_story_id,
)
from backend.tutorials.progress import (
    CHECKS,
    HeroCannotClaim,
    TutorialFinished,
    attempt,
    claim_open_stars,
    progress,
    reset,
)

__all__ = [
    "CHECKS", "DEFAULT_STORY_NAMES", "NO_WAY_BACK_TO_START", "START_SCENE", "STAR_PREFIX",
    "HeroCannotClaim", "TutorialFinished", "UnknownTutorial",
    "attempt", "claim_open_stars", "progress", "reset", "star_story_id",
]
