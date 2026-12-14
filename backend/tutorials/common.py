"""What every quest's checks share: the quests from data/tutorials.json, the
story a quest works on, its scenes and the ways between them, and how findings
are answered."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from backend import story_rules
from backend.db import get_database
from backend.twine_graph import passage_links

_DATA = json.loads((Path(__file__).parent.parent / "data" / "tutorials.json").read_text())

STAR_PREFIX = "tutorial-"
STORY_GENRES: list = list(_DATA["storyGenres"])
DEFAULT_STORY_NAMES = frozenset(_DATA["defaultStoryNames"])

# tutorial id -> (set, the tutorial, its place in the set)
_TUTORIALS: dict = {}
for _a_set in _DATA["sets"]:
    for _place, _one in enumerate(_a_set["tutorials"]):
        if _one["id"] in _TUTORIALS:
            raise ValueError(f"tutorials.json: tutorial id {_one['id']!r} twice")
        _TUTORIALS[_one["id"]] = (_a_set, _one, _place)
# Every tutorial in the order they are done, across the sets.
_ORDER: list = [_one for _a_set in _DATA["sets"] for _one in _a_set["tutorials"]]


class UnknownTutorial(LookupError):
    """No such tutorial or step."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def star_story_id(tutorial_id: str) -> str:
    return f"{STAR_PREFIX}{tutorial_id}"


def _step(tutorial: dict, step_id: str) -> dict:
    for step in tutorial["steps"]:
        if step["id"] == step_id:
            return step
    raise UnknownTutorial(f"No step {step_id!r} in {tutorial['id']!r}")


def _tutorial(tutorial_id: str) -> tuple:
    found = _TUTORIALS.get(tutorial_id)
    if found is None:
        raise UnknownTutorial(f"No tutorial {tutorial_id!r}")
    return found


def _is_default_name(name: str) -> bool:
    """The editor's own name for a new story ("Untitled Story", "Untitled Story 2"...)."""
    name = (name or "").strip()
    base = name.rstrip("0123456789").strip()
    return not name or name in DEFAULT_STORY_NAMES or base in DEFAULT_STORY_NAMES


def _story_view(doc: Optional[dict]) -> Optional[dict]:
    if not doc:
        return None
    return {"storyId": doc.get("storyId", ""), "name": doc.get("name", ""), "ifid": doc.get("ifid", "")}


async def _story(address: str, story_id: Optional[str]) -> Optional[dict]:
    if not story_id:
        return None
    return await get_database().twine_stories.find_one({"address": address, "storyId": story_id})


async def _newest_named_story(address: str) -> Optional[dict]:
    cursor = get_database().twine_stories.find(
        {"address": address}, {"storyId": 1, "name": 1, "ifid": 1, "lastUpdate": 1}
    )
    stories = [doc async for doc in cursor if not _is_default_name(doc.get("name", ""))]
    return max(stories, key=lambda d: str(d.get("lastUpdate") or ""), default=None)


OPEN_IN_EDITOR = "Open your story in the editor and press Quest check there."


async def _tutorial_story(address, state, story_id):
    """The story a step reads: the one the editor sends - any story with a name of its own
    (decided 2026-12-08: no tie to one story) - else the one the quest worked on last.
    The step remembers it (`story`) when it is earned."""
    wanted = story_id or state.get("story")
    if not wanted:
        return None, [OPEN_IN_EDITOR]
    doc = await _story(address, wanted)
    if doc is None:
        if story_id:
            return None, ["The editor hasn't saved this story yet - press Quest check again in a moment."]
        return None, [OPEN_IN_EDITOR]
    if _is_default_name(doc.get("name", "")):
        return None, [f"Your story is still called \"{doc.get('name', '')}\": give it a name of your own "
                      "(in the library's Story tab, Rename)."]
    return doc, []


def _scene(doc: dict, name: str) -> Optional[dict]:
    return next((p for p in doc.get("passages") or [] if p.get("name") == name), None)


# At most this many of the story check's findings in a step's answer.
SCENE_FINDINGS_SHOWN = 5


def _findings_answer(where: str, findings: list, ai: bool = True) -> list:
    """The story check's findings, word for word (at most SCENE_FINDINGS_SHOWN),
    under a line telling the player to hand them back to the AI (`ai`) or fix them."""
    shown = findings[:SCENE_FINDINGS_SHOWN]
    if len(findings) > len(shown):
        shown.append(f"... and {len(findings) - len(shown)} more")
    if not ai:
        return [f"The story check found something in {where}:"] + shown
    return [f"The story check found something in {where}. Paste these lines back into the AI chat "
            "and ask it to fix them, or fix them yourself:"] + shown


def _with_scenes(doc: dict) -> dict:
    """The story as a step saw it, with its scene names: what the next step compares with."""
    return {**_story_view(doc), "scenes": sorted({p.get("name", "") for p in doc.get("passages") or []})}


# Twine's scene sizes (the scene window's Size menu), by width and height.
TWINE_SIZES = {(100, 100): "Small", (200, 200): "Large", (100, 200): "Tall", (200, 100): "Wide"}


def _ways_on(name: str, text: str) -> list:
    """Every scene a scene leads to: its [[links]] and image links, and the
    ways its buttons and links lead (story_rules.macro_exits), each once."""
    ways: list = []
    for target in passage_links(text) + story_rules.macro_exits(name, text):
        if target != name and target not in ways:
            ways.append(target)
    return ways


# Story values a scene sets: <<set $x ...>>, more after a comma, or a link setter [[A|B][$x to 1]].
_SETS = re.compile(r"(?:<<set\s+|\]\[\s*|,\s*)\$(\w+)")
_PLATFORM_VALUES = ("meta_", "char", "lead", "isEnding", "follows")


def _sets_of(text: str) -> set:
    return {v for v in _SETS.findall(text) if not v.startswith(_PLATFORM_VALUES)}


def _reads(text: str, value: str) -> bool:
    """The scene uses $value other than to set it: shown, printed or in a condition."""
    for m in re.finditer(rf"\${value}\b", text):
        if not re.search(r"(?:<<set\s+|\]\[\s*|,\s*)$", text[:m.start()]):
            return True
    return False


# Start is where a story begins: no link leads back to it (the user, 2026-12-10).
START_SCENE = "Start"
NO_WAY_BACK_TO_START = (f"{START_SCENE} is where the story begins - no link leads back to it. "
                        "Point the link at another scene.")
# From this quest on, every step also checks the whole story for a way back to Start
# (progress.attempt, 2026-12-15): Quest 4, Scene Window, and every one after it.
NO_WAY_BACK_FROM = "scene-window"


def _back_to_start(doc: dict) -> list:
    """The scenes with a way to Start: [[links]], image links, buttons, <<goto>>.
    Start's own link to itself counts too."""
    back = []
    for scene in doc.get("passages") or []:
        name, text = scene.get("name", ""), scene.get("text") or ""
        if START_SCENE in passage_links(text) + story_rules.macro_exits(name, text):
            back.append(name)
    return back


def _no_start(doc: dict) -> list:
    """A quest's story needs its Start, whatever else a step asks (from Quest 4 on every step
    that reads a story, progress.attempt)."""
    if _scene(doc, START_SCENE) is not None:
        return []
    return [f"No scene is called {START_SCENE} - every story begins there. Double-click your first scene, choose "
            f"Rename and call it {START_SCENE}, with a capital S."]


def _no_way_back(doc: dict) -> list:
    back = _back_to_start(doc)
    if not back:
        return []
    quoted = ", ".join(f'"{name}"' for name in back)
    return [f"{quoted} lead{'s' if len(back) == 1 else ''} back to {START_SCENE}. {NO_WAY_BACK_TO_START}"]


IMAGES_UNREADABLE = "The Images list couldn't be read just now - press Quest check again in a moment."


def _loop_findings(texts: dict, names) -> list:
    return [f for n in names for f in story_rules.check_scene(n, texts[n])][:SCENE_FINDINGS_SHOWN]


_CONDITION = re.compile(r"<<(?:else)?if\b(.*?)>>", re.S)


def _conditions(text: str) -> list:
    """The condition of every <<if>> and <<elseif>> in the text."""
    return _CONDITION.findall(text)
