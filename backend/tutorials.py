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
star lights no figure and is never lost to a set turning grey. Stars placed before
2026-12-11 with no hero: scripts/remove_unclaimed_quest_stars.py.

Progress: collection `tutorial_progress`, `_id` = address (and `address`, so
the key account cleanup finds it), `{tutorials: {tutorialId: {steps: {stepId:
when}, story: storyId, seen: {stepId: {storyId, name, ifid}}, finishedAt,
starAt}}}`. `story` is the story the quest worked on last; `seen` is what each passed
story step saw, for the page's before/after; `claimedBy`/`claimedAt` once its
star went to a hero.
"""

import asyncio
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from backend import sky, story_rules, test_characters, twine_images
from backend.character import is_alive
from backend.db import get_database, transactional
from backend.twine_graph import passage_links

_DATA = json.loads((Path(__file__).parent / "data" / "tutorials.json").read_text())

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


# ── The checks ─────────────────────────────────────────────────────────────
# Each: (address, the tutorial's saved state, the step's check, the story id
# the editor sent or None) -> (problems, the story it read or None, state to
# keep when the step is earned). No problems = the step passes.

OPEN_IN_EDITOR = "Open your story in the editor and press Quest check there."


async def _told(address, state, check, story_id):
    return [], None, {}


async def _login(address, state, check, story_id):
    return [], None, {}  # attempt() is only reached with a session


async def _new_story(address, state, check, story_id):
    if story_id:
        doc = await _story(address, story_id)
        if doc is None:
            return ["The editor hasn't saved this story yet - press Quest check again in a moment."], None, {}
        if _is_default_name(doc.get("name", "")):
            return [f"Your story is still called \"{doc.get('name', '')}\": give it a name of your own "
                    "(in the library, Story > Rename)."], _story_view(doc), {}
    else:
        doc = await _newest_named_story(address)
        if doc is None:
            return ["No story with a name of its own in your library yet. In the editor's Story tab click + New "
                    "and give it a name - the editor saves it to the cloud by itself, which can take up to "
                    "15 seconds. Then press Finish again."], None, {}
    return [], _story_view(doc), {"story": doc["storyId"]}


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


async def _open_story(address, state, check, story_id):
    """Opened: the editor's Tutorial check works only inside a story, and sends its id."""
    if not story_id:
        return ["Double-click your story in the editor's library to open it, then press Quest check "
                "at the top of the editor."], None, {}
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    return [], _story_view(doc), {"story": doc["storyId"]}


def _scene(doc: dict, name: str) -> Optional[dict]:
    return next((p for p in doc.get("passages") or [] if p.get("name") == name), None)


async def _scene_named(address, state, check, story_id):
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    name = check["name"]
    if _scene(doc, name) is None:
        return [f"No scene is called {name} yet. Double-click the scene, choose Rename and call it {name}."], \
            _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _links_from(address, state, check, story_id):
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    name = check["scene"]
    scene = _scene(doc, name)
    if scene is None:
        return [f"No scene is called {name} - rename your first scene back to {name}."], _story_view(doc), {}
    names = {p.get("name") for p in doc.get("passages") or []}
    targets = [t for t in passage_links(scene.get("text", "")) if t != name]
    if not targets:
        return [f"{name} doesn't lead anywhere yet. Type a link such as [[Next]] into it."], _story_view(doc), {}
    if not any(t in names for t in targets):
        return [f"{name} links to \"{targets[0]}\", but there's no scene with that name. "
                "Type the link again and the editor makes the scene."], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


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
            "and ask it to fix them:"] + shown


def _with_scenes(doc: dict) -> dict:
    """The story as a step saw it, with its scene names: what the next step compares with."""
    return {**_story_view(doc), "scenes": sorted({p.get("name", "") for p in doc.get("passages") or []})}


async def _scene_accepted(address, state, check, story_id):
    """The scene holds something the story check reads (a link or a command)
    and the check finds nothing in it - not even a note: the help quest's AI
    scene. The findings come back word for word, so the player can hand them
    back to the AI."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    name = check["scene"]
    scene = _scene(doc, name)
    if scene is None:
        return [f"No scene is called {name} yet. Add one (Passage > + New, then Rename) and paste "
                "the AI's scene into it."], _story_view(doc), {}
    text = (scene.get("text") or "").strip()
    if text.startswith("::"):
        return [f"{name} starts with the AI's \":: \" line. That line is only the scene's name: "
                "leave it out and paste the text below it."], _story_view(doc), {}
    if "<<" not in text and "[[" not in text:
        return [f"{name} has no link or command yet. Paste a scene the AI wrote into it - "
                "one with at least a [[link]] or a <<command>>."], _story_view(doc), {}
    findings = story_rules.check_scene(name, text)
    if findings:
        return _findings_answer(name, findings), _story_view(doc), {}
    return [], _with_scenes(doc), {"story": doc["storyId"]}


async def _imported_scenes(address, state, check, story_id):
    """The quest's story imported over itself from an edited Twee file: the
    same secret id, at least `count` new scenes with text since step `after`
    saw it (its `seen` scene names), no name twice, and the story check finds
    nothing in the new scenes."""
    own = state.get("story")
    doc = await _story(address, story_id)
    if doc is None:
        return [OPEN_IN_EDITOR], None, {}
    if own and doc["storyId"] != own:
        return ["This story has a different secret id than the one with your Helper scene. Import the file "
                "over that story itself: tick it in the import (it will be replaced)."], _story_view(doc), {}
    passages = doc.get("passages") or []
    names = [p.get("name", "") for p in passages]
    twice = sorted({n for n in names if names.count(n) > 1})
    if twice:
        return [f"Two scenes are called {twice[0]}. The AI may have written a scene with a name your story "
                "already has: rename one of them in the file and import it again."], _story_view(doc), {}
    before = set(((state.get("seen") or {}).get(check["after"]) or {}).get("scenes") or [])
    new = [p for p in passages if p.get("name") not in before and (p.get("text") or "").strip()]
    wanted = check.get("count", 2)
    if len(new) < wanted:
        return [f"{len(new)} new scene{'' if len(new) == 1 else 's'} with text so far - paste at least "
                f"{wanted} of the AI's scenes at the end of the exported file, each with its :: line, and "
                "import it over your story."], _story_view(doc), {}
    findings = [f for p in new for f in story_rules.check_scene(p.get("name", ""), p.get("text") or "")]
    if findings:
        return _findings_answer("the new scenes", findings), _story_view(doc), {}
    if check.get("linked"):
        problems = _linked_problems(passages, check["linked"])
        if problems:
            return problems, _story_view(doc), {}
    return [], _with_scenes(doc), {"story": doc["storyId"]}


def _linked_problems(passages: list, start: str) -> list:
    """The whole story linked: every way on leads to a scene that exists and
    never back to `start`, and every scene can be reached from `start`."""
    texts = {p.get("name", ""): p.get("text") or "" for p in passages}
    ways = {name: _ways_on(name, text) for name, text in texts.items()}
    for name, targets in ways.items():
        if start in targets:
            return [f"{name} leads back to {start}. {start} is where the story begins - no link leads back to it."]
        lost = [t for t in targets if t not in texts]
        if lost:
            return [f"{name} leads to \"{lost[0]}\", but there's no scene with that name. Rename the scene it "
                    "should reach, or change the link."]
    reached, todo = {start}, [start]
    while todo:
        for target in ways.get(todo.pop(), []):
            if target not in reached:
                reached.add(target)
                todo.append(target)
    alone = [name for name in texts if name not in reached and name not in ("StoryInit", "TestCharacters")]
    if alone:
        return [f"{alone[0]} isn't linked into the story: no way leads to it from {start}. Link to it from a scene "
                f"that is, such as {start}."]
    return []


def _links_to(doc: dict, source: str, target: str) -> bool:
    scene = _scene(doc, source)
    return scene is not None and target in passage_links(scene.get("text", ""))


async def _scene_text(address, state, check, story_id):
    """A scene `scene` with text of its own that scene `from` links to: written and linked."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    name, source = check["scene"], check["from"]
    if _scene(doc, source) is None:
        return [f"No scene is called {source} - rename your first scene back to {source}."], _story_view(doc), {}
    if not _links_to(doc, source, name):
        return [f"{source} doesn't link to {name} yet. Type a link such as [[Go on|{name}]] into {source}."], \
            _story_view(doc), {}
    scene = _scene(doc, name)
    if scene is None:
        return [f"{source} links to {name}, but there's no scene with that name. Type the link again "
                "and the editor makes the scene."], _story_view(doc), {}
    if not (scene.get("text") or "").strip():
        return [f"{name} is still empty. Double-click it and write a sentence into it."], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


# Twine's tag colours (twinejs-integrated src/util/color.ts colorString): a new
# tag gets one picked from its name; tests/test_tutorials.py reads the editor's
# thresholds to keep this the same.
TWINE_TAG_HUES = ((20, "red"), (50, "orange"), (75, "yellow"), (180, "green"), (270, "blue"), (330, "purple"))


def twine_tag_colour(tag: str) -> str:
    """The colour Twine gives a new tag: the sum of its UTF-16 code units, mod 360, as a hue."""
    units = tag.encode("utf-16-le")
    hue = sum(int.from_bytes(units[i:i + 2], "little") for i in range(0, len(units), 2)) % 360
    return next((colour for limit, colour in TWINE_TAG_HUES if hue < limit), "red")


async def _scene_tagged(address, state, check, story_id):
    """Scene `scene` carries a tag whose colour the player chose: not the one
    Twine gave it from its name, and not none."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    name = check["scene"]
    scene = _scene(doc, name)
    if scene is None:
        return [f"No scene is called {name}. Do the first step again: link to {name} and write into it."], \
            _story_view(doc), {}
    tags = scene.get("tags") or []
    if not tags:
        return [f"{name} has no tag yet. Open it, click Tags, type a word such as dark and click Add."], \
            _story_view(doc), {}
    colours = (doc.get("storyData") or {}).get("tagColors") or {}
    if not any(colours.get(t) not in (None, "none", twine_tag_colour(t)) for t in tags):
        tag = tags[0]
        return [f"The tag {tag} still has the colour Twine gave it ({twine_tag_colour(tag)}). Click the tag "
                "in the scene window and pick another colour."], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


# Twine's scene sizes (the scene window's Size menu), by width and height.
TWINE_SIZES = {(100, 100): "Small", (200, 200): "Large", (100, 200): "Tall", (200, 100): "Wide"}


async def _scene_size(address, state, check, story_id):
    """Scene `scene` set to the size `width` x `height` (one of Twine's four)."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    name, wanted = check["scene"], (check["width"], check["height"])
    scene = _scene(doc, name)
    if scene is None:
        return [f"No scene is called {name}. Do the first step again: link to {name} and write into it."], \
            _story_view(doc), {}
    size = (round(scene.get("width") or 100), round(scene.get("height") or 100))
    if size != wanted:
        now = TWINE_SIZES.get(size, f"{size[0]} x {size[1]}")
        return [f"{name} is {now}. Open it, click Size and choose {TWINE_SIZES[wanted]}."], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _renamed(address, state, check, story_id):
    """Scene `from` renamed to `to`, and `linkedFrom`'s link followed it."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    old, new, source = check["from"], check["to"], check["linkedFrom"]
    if _scene(doc, new) is None:
        if _scene(doc, old) is not None:
            return [f"Open {old}, click Rename and call it {new}."], _story_view(doc), {}
        return [f"No scene is called {new} - rename the scene you made in the first step to {new}."], \
            _story_view(doc), {}
    if _scene(doc, old) is not None:
        return [f"There's still a scene called {old} beside {new}. Rename the scene instead of making a new one: "
                f"delete {new}, open {old} and click Rename."], _story_view(doc), {}
    if not _links_to(doc, source, new):
        return [f"{source} doesn't link to {new}. Renaming with Rename changes the links to it too - "
                f"type the link [[{new}]] into {source} if yours got lost."], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


def _ways_on(name: str, text: str) -> list:
    """Every scene a scene leads to: its [[links]] and image links, and the
    ways its buttons and links lead (story_rules.macro_exits), each once."""
    ways: list = []
    for target in passage_links(text) + story_rules.macro_exits(name, text):
        if target != name and target not in ways:
            ways.append(target)
    return ways


async def _fan_out(address, state, check, story_id):
    """Scene `scene` leads on to at least `count` different scenes that exist."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    name, wanted = check["scene"], check["count"]
    scene = _scene(doc, name)
    if scene is None:
        return [f"No scene is called {name} - it's the one you renamed in Scene Window."], _story_view(doc), {}
    names = {p.get("name") for p in doc.get("passages") or []}
    ways = _ways_on(name, scene.get("text") or "")
    if START_SCENE in ways:
        return [NO_WAY_BACK_TO_START], _story_view(doc), {}
    missing = [w for w in ways if w not in names]
    if missing:
        return [f"{name} leads to \"{missing[0]}\", but there's no scene with that name. Type the link again "
                "and the editor makes the scene."], _story_view(doc), {}
    if len(ways) < wanted:
        return [f"{name} leads to {len(ways)} scene{'' if len(ways) == 1 else 's'} so far - give it {wanted} "
                "different ways on, such as [[Go deeper|Tunnel]]."], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


# A button or link with a <<set>> between its tags, or a link with a setter: [[Drink|Well][$water to 3]].
_CLICK_SETS = re.compile(r"<<(button|link)\b.*?>>.*?<<set\b.*?<</\1>>|\[\[[^\]]*\]\[[^\]]+\]\]", re.S)


async def _click_sets(address, state, check, story_id):
    """Scene `scene` changes a value when the player clicks (a button's or
    link's <<set>>, or a link's setter), and the story check finds nothing in it."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    name = check["scene"]
    scene = _scene(doc, name)
    if scene is None:
        return [f"No scene is called {name} - it's the one you renamed in Scene Window."], _story_view(doc), {}
    text = scene.get("text") or ""
    if not _CLICK_SETS.search(text):
        return [f"{name} has no button that sets a value yet. Write one such as "
                "<<button [[Take the torch|Tunnel]]>><<set $torch to true>><</button>>."], _story_view(doc), {}
    findings = story_rules.check_scene(name, text)
    if findings:
        return _findings_answer(name, findings)[1:], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _scene_clean(address, state, check, story_id):
    """Scene `scene` passes the story check with at least `ways` ways on: the
    choices lesson (every text once)."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    name = check["scene"]
    scene = _scene(doc, name)
    if scene is None:
        return [f"No scene is called {name} - it's the one you renamed in Scene Window."], _story_view(doc), {}
    text = scene.get("text") or ""
    findings = story_rules.check_scene(name, text)
    if findings:
        return findings[:SCENE_FINDINGS_SHOWN], _story_view(doc), {}
    if len(_ways_on(name, text)) < check.get("ways", 0):
        return [f"{name} needs its {check['ways']} ways on back - keep them, each with its own text."], \
            _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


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


async def _value_shown(address, state, check, story_id):
    """A story value set in one scene (a <<set>> or a link setter) is shown or
    tested in another, and the story check finds nothing in either."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    passages = [p for p in doc.get("passages") or [] if p.get("name") not in ("StoryInit", "TestCharacters")]
    set_in = {p["name"]: _sets_of(p.get("text") or "") for p in passages}
    pairs = [(a, b, v) for a, values in set_in.items() for v in sorted(values)
             for b in passages if b["name"] != a and _reads(b.get("text") or "", v)]
    if not pairs:
        if not any(set_in.values()):
            return ["No scene sets a value yet - the button from Choices does: "
                    "<<button [[Take the torch|Tunnel]]>><<set $torch to true>><</button>>."], _story_view(doc), {}
        value = sorted(next(v for v in set_in.values() if v))[0]
        return [f"${value} is set, but no other scene shows it yet. Write into the scene it leads to: "
                f"<<if ${value}>>Your torch lights the walls.<<else>>It is pitch dark.<</if>>"], _story_view(doc), {}
    for a, b, value in pairs:
        texts = {p["name"]: p.get("text") or "" for p in passages}
        findings = story_rules.check_scene(a, texts[a]) + story_rules.check_scene(b["name"], texts[b["name"]])
        if not findings:
            return [], _story_view(doc), {"story": doc["storyId"]}
    return findings[:SCENE_FINDINGS_SHOWN], _story_view(doc), {}


# How far apart the tops of scenes in one row may be (the map's grid is 25).
ROW_TOLERANCE = 25


async def _in_row(address, state, check, story_id):
    """The scenes `scenes` stand in one row, in that order left to right, none
    covering the next."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    names = check["scenes"]
    found = [_scene(doc, n) for n in names]
    missing = [n for n, p in zip(names, found) if p is None]
    if missing:
        return [f"No scene is called {missing[0]} - it's one of the scenes from the quests before."], \
            _story_view(doc), {}
    tops = [float(p.get("top") or 0) for p in found]
    row = " - ".join(names)
    if max(tops) - min(tops) > ROW_TOLERANCE:
        return [f"{row} aren't in one row yet: drag them to the same height."], _story_view(doc), {}
    for a, b, name_a, name_b in zip(found, found[1:], names, names[1:]):
        if float(b.get("left") or 0) < float(a.get("left") or 0) + float(a.get("width") or 100):
            return [f"{name_b} should stand right of {name_a}, not on it or left of it: {row}, left to right."], \
                _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


def _start_name(doc: dict) -> Optional[str]:
    start = (doc.get("storyData") or {}).get("startPassage")
    return next((p.get("name") for p in doc.get("passages") or [] if p.get("id") == start), None)


async def _start_at(address, state, check, story_id):
    """The story starts at scene `scene` (Start Story Here)."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    name = check["scene"]
    if _scene(doc, name) is None:
        return [f"No scene is called {name} - it's the one you renamed in Scene Window."], _story_view(doc), {}
    if _start_name(doc) != name:
        return [f"The story still starts at {_start_name(doc) or 'no scene'}. Select {name} on the map and click "
                "Start Story Here in the Passage tab."], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _deleted(address, state, check, story_id):
    """Scene `scene` is gone, no scene leads to it any more, and the story
    starts at `start` again."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    name, start = check["scene"], check["start"]
    if _scene(doc, name) is not None:
        return [f"{name} is still there. Select it on the map and click Delete in the Passage tab."], \
            _story_view(doc), {}
    leading = [p.get("name") for p in doc.get("passages") or []
               if name in _ways_on(p.get("name", ""), p.get("text") or "")]
    if leading:
        return [f"{leading[0]} still leads to {name}, which is gone: a broken link. Remove the link from "
                f"{leading[0]}."], _story_view(doc), {}
    if _start_name(doc) != start:
        return [f"Your story begins at {start}: select it and click Start Story Here again."], \
            _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


# Start is where a story begins: no link leads back to it (the user, 2026-12-10).
START_SCENE = "Start"
NO_WAY_BACK_TO_START = (f"{START_SCENE} is where the story begins - no link leads back to it. "
                        "Point the link at another scene.")


# The five ways to write a link (docs/STORY-RULES.md "Links and images"), by name and example.
LINK_FORMS = {
    "plain": "[[Cave]]",
    "pipe": "[[Enter the cave|Cave]]",
    "arrow": "[[Walk on->Next]]",
    "back-arrow": "[[Next<-Keep going]]",
    "setter": "[[Rest a while|Next][$rested to true]]",
}
_LINK = re.compile(r"\[\[([^\]]*)\](\[[^\]]*\])?\]")


def link_form(inner: str, setter: Optional[str]) -> str:
    """Which of the five forms a [[link]] is, from what stands between its brackets."""
    if setter:
        return "setter"
    if "|" in inner:
        return "pipe"
    if "->" in inner:
        return "arrow"
    if "<-" in inner:
        return "back-arrow"
    return "plain"


async def _link_forms(address, state, check, story_id):
    """Scene `scene` holds a link of each of the five forms, every one to a
    scene that exists, and the story check finds nothing in it."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    name = check["scene"]
    scene = _scene(doc, name)
    if scene is None:
        return [f"No scene is called {name} yet. Type [[{name}]] into Start and the editor makes it."], \
            _story_view(doc), {}
    text = scene.get("text") or ""
    found = {link_form(m.group(1), m.group(2)) for m in _LINK.finditer(text)}
    missing = [form for form in LINK_FORMS if form not in found]
    if missing:
        return [f"{name} still needs {len(missing)} of the five forms, such as {LINK_FORMS[missing[0]]}."], \
            _story_view(doc), {}
    names = {p.get("name") for p in doc.get("passages") or []}
    if START_SCENE in passage_links(text):
        return [NO_WAY_BACK_TO_START], _story_view(doc), {}
    lost = [t for t in passage_links(text) if t not in names]
    if lost:
        return [f"A link in {name} leads to \"{lost[0]}\", but there's no scene with that name. Point it at "
                "Next or Cave."], _story_view(doc), {}
    findings = story_rules.check_scene(name, text)
    if findings:
        return findings[:SCENE_FINDINGS_SHOWN], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


def _merge(doc: dict, start: str, count: int) -> tuple:
    """(problems, the scenes `start` leads to, the scene they all lead on to):
    at least `count` ways from `start`, none back to it, every one to a scene
    that exists, and one scene every choice leads on to."""
    scene = _scene(doc, start)
    if scene is None:
        return [f"No scene is called {start}. Rename your story's first scene to {start}."], [], None
    texts = {p.get("name", ""): p.get("text") or "" for p in doc.get("passages") or []}
    choices = _ways_on(start, texts[start])
    if len(choices) < count:
        return [f"{start} leads to {len(choices)} scene{'' if len(choices) == 1 else 's'} so far - give it "
                f"{count} choices, each to a scene of its own."], choices, None
    lost = [c for c in choices if c not in texts]
    if lost:
        return [f"{start} leads to \"{lost[0]}\", but there's no scene with that name. Type the link again "
                "and the editor makes the scene."], choices, None
    onward = [set(_ways_on(c, texts[c])) - {start} for c in choices]
    if START_SCENE in set().union(*[set(_ways_on(c, texts[c])) for c in choices]):
        return [NO_WAY_BACK_TO_START], choices, None
    stuck = [c for c, ways in zip(choices, onward) if not ways]
    if stuck:
        return [f"{stuck[0]} doesn't lead on yet. Every choice leads on to the same last scene."], choices, None
    meeting = sorted(set.intersection(*onward) - set(choices))
    if not meeting:
        return [f"The ways from {start} don't meet again yet: give {', '.join(choices)} a link to the same "
                "scene, such as [[Go on|Camp]]."], choices, None
    if meeting[0] not in texts:
        return [f"The choices lead on to \"{meeting[0]}\", but there's no scene with that name yet."], choices, None
    return [], choices, meeting[0]


async def _merge_from(address, state, check, story_id):
    """`from` offers `count` choices, and every one leads on to the same scene."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    problems, _, _ = _merge(doc, check["from"], check["count"])
    if problems:
        return problems, _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _merge_with_memory(address, state, check, story_id):
    """The ways meet again (as merge_from), a value set on the way - in a
    choice's scene or a link from `from` - and the meeting scene asks for it
    in an <<if>> or <<switch>>; the story check finds nothing in those scenes."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    start = check["from"]
    problems, choices, meeting = _merge(doc, start, check["count"])
    if problems:
        return problems, _story_view(doc), {}
    texts = {p.get("name", ""): p.get("text") or "" for p in doc.get("passages") or []}
    values = set().union(*[_sets_of(texts[n]) for n in [start, *choices]])
    if not values:
        return [f"Nothing on the way remembers which way was taken. Set a value in each choice's scene, "
                f"such as <<set $way to \"river\">>."], _story_view(doc), {}
    asked = [v for v in sorted(values) if _reads(texts[meeting], v)]
    if not asked or not re.search(r"<<(if|switch)\b", texts[meeting]):
        value = sorted(values)[0]
        return [f"{meeting} doesn't ask yet which way was taken. Write an <<if>> there, such as "
                f"<<if ${value} is \"river\">>You are still wet.<</if>>."], _story_view(doc), {}
    findings = [f for n in [start, *choices, meeting] for f in story_rules.check_scene(n, texts[n])]
    if findings:
        return findings[:SCENE_FINDINGS_SHOWN], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _remember_story(address, state, check, story_id):
    doc = await _story(address, story_id)
    if doc is None:
        return [OPEN_IN_EDITOR], None, {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _same_story(address, state, check, story_id):
    own = state.get("story")
    doc = await _story(address, story_id)
    if doc is None:
        return [OPEN_IN_EDITOR], None, {}
    if not own:
        return ["Do the export step first."], _story_view(doc), {}
    if doc["storyId"] != own:
        return ["This story has a different secret id - it's not the one you exported. "
                "Import the file over your story itself: tick \"will replace existing\"."], _story_view(doc), {}
    return [], _story_view(doc), {}


async def _reimported(address, state, check, story_id):
    own = state.get("story")
    before = (state.get("seen") or {}).get("export") or {}
    doc = await _story(address, story_id)
    if doc is None:
        return [OPEN_IN_EDITOR], None, {}
    if not own:
        return ["Do the export step first."], _story_view(doc), {}
    if doc["storyId"] == own:
        return ["Still the same story, with the same secret id. Delete it in the library first, "
                "then import the file you exported."], _story_view(doc), {}
    if await _story(address, own) is not None:
        return ["Your old story is still in your library - delete it first, then import the file again."], \
            _story_view(doc), {}
    name = before.get("name")
    if name and doc.get("name") != name:
        return [f"Import the file you exported: its story is called \"{name}\"."], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


# ── Pictures (quest 9) ──

# [img[file]] and a picture as a link, [img[file][Scene]], as SugarCube reads
# them (auth_routes._IMG_MACRO_RE, plus the link part); `title|file` names the file last.
_PICTURE = re.compile(r"\[[<>]?img\[([^\[\]]+?)\](?:\[([^\[\]]*)\])?\]", re.IGNORECASE)
IMAGES_UNREADABLE = "The Images list couldn't be read just now - press Quest check again in a moment."
UPLOAD_HOW = ("Open a scene, click Images, then Upload image and pick a picture "
              "(.jpg, .png or .webp).")


def _pictures(text: str) -> list:
    """Each picture in a scene's text: (file, the scene it leads to or None)."""
    return [(m.group(1).split("|")[-1].strip(), (m.group(2) or "").strip() or None)
            for m in _PICTURE.finditer(text)]


async def _story_images(address: str, story_id: str) -> Optional[set]:
    """The file names in the story's Images list (the editor's stage), None if unreadable."""
    try:
        listed = await asyncio.to_thread(twine_images.list_images, address, twine_images.STAGE_CREATE, story_id)
    except Exception:
        return None
    return {image["filename"] for image in listed}


def _picture_problems(name: str, text: str, images: set) -> list:
    """The submit check's image rules for one scene, and every picture really in the Images list."""
    from backend import auth_routes  # it imports this module

    problems = auth_routes._image_rule_errors([{"name": name, "text": text}])
    for file, _target in _pictures(text):
        if file not in images:
            problems.append(f"{file} isn't in this story's Images list. Click Images in the scene window and "
                            "click your picture's name there: that copies it exactly, as [img[...]].")
    return problems


async def _picture_story(address, state, story_id):
    """The quest's story and its Images list, or the problems."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return None, None, problems
    images = await _story_images(address, doc["storyId"])
    if images is None:
        return doc, None, [IMAGES_UNREADABLE]
    return doc, images, []


async def _image_uploaded(address, state, check, story_id):
    """The story's Images list holds at least one picture."""
    doc, images, problems = await _picture_story(address, state, story_id)
    if problems:
        return problems, doc and _story_view(doc), {}
    if not images:
        return [f"This story's Images list is still empty. {UPLOAD_HOW}"], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _picture_shown(address, state, check, story_id):
    """Scene `scene` shows a picture of its own (not as a link) from the Images
    list, and the story check finds nothing in the scene."""
    doc, images, problems = await _picture_story(address, state, story_id)
    if problems:
        return problems, doc and _story_view(doc), {}
    name = check["scene"]
    scene = _scene(doc, name)
    if scene is None:
        return [f"No scene is called {name} - rename your first scene to {name}."], _story_view(doc), {}
    text = scene.get("text") or ""
    pictures = _pictures(text)
    if not any(target is None for _file, target in pictures):
        if pictures:
            return [f"{name} shows a picture as a link - that comes later. First a picture on its own: "
                    "[img[yourpicture.webp]]."], _story_view(doc), {}
        return [f"{name} shows no picture yet. Open it, click Images, click your picture's name (that copies "
                f"[img[...]]) and paste it into {name}."], _story_view(doc), {}
    problems = _picture_problems(name, text, images)
    if problems:
        return problems, _story_view(doc), {}
    findings = story_rules.check_scene(name, text)
    if findings:
        return _findings_answer(name, findings, ai=False), _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _card_shows(address, state, check, story_id):
    """Scene `scene`'s card shows its picture: the first picture of its text is
    in the Images list (the card shows that one) and the card is Tall or Large,
    so the picture leaves room for the name and the first words."""
    doc, images, problems = await _picture_story(address, state, story_id)
    if problems:
        return problems, doc and _story_view(doc), {}
    name = check["scene"]
    scene = _scene(doc, name)
    if scene is None:
        return [f"No scene is called {name} - rename your first scene to {name}."], _story_view(doc), {}
    pictures = _pictures(scene.get("text") or "")
    if not pictures:
        return [f"{name} shows no picture any more. Put [img[yourpicture.webp]] back into it."], \
            _story_view(doc), {}
    first = pictures[0][0]
    if first not in images:
        return [f"The card shows {name}'s first picture, {first}, but it isn't in the Images list. Upload it, or "
                "copy its name from the Images list."], _story_view(doc), {}
    size = (round(scene.get("width") or 100), round(scene.get("height") or 100))
    if size[1] < 200:
        now = TWINE_SIZES.get(size, f"{size[0]} x {size[1]}")
        return [f"{name}'s card is {now}: the picture fills it and pushes the words out. Open {name}, click Size "
                "and choose Tall - or Large to see the picture bigger."], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _picture_link(address, state, check, story_id):
    """Scene `from` holds a picture as a link, [img[file][Scene]], from the
    Images list to a scene with text (never Start), and the story check finds
    nothing in it."""
    doc, images, problems = await _picture_story(address, state, story_id)
    if problems:
        return problems, doc and _story_view(doc), {}
    source = check["from"]
    scene = _scene(doc, source)
    if scene is None:
        return [f"No scene is called {source} - rename your first scene to {source}."], _story_view(doc), {}
    text = scene.get("text") or ""
    targets = [target for _file, target in _pictures(text) if target]
    if not targets:
        return [f"{source} has no picture as a link yet. Write the picture, then the scene it leads to in "
                "brackets of its own: [img[yourpicture.webp][Gate]]."], _story_view(doc), {}
    for target in targets:
        if target == START_SCENE:
            return [NO_WAY_BACK_TO_START], _story_view(doc), {}
        found = _scene(doc, target)
        if found is None:
            return [f"The picture in {source} leads to {target}, but there's no scene with that name. Add one "
                    f"(Passage > + New, then Rename) called {target}."], _story_view(doc), {}
        if not (found.get("text") or "").strip():
            return [f"{target} is still empty. Double-click it and write a sentence into it."], _story_view(doc), {}
    problems = _picture_problems(source, text, images)
    if problems:
        return problems, _story_view(doc), {}
    findings = story_rules.check_scene(source, text)
    if findings:
        return _findings_answer(source, findings, ai=False), _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _cover_set(address, state, check, story_id):
    """StoryInit holds exactly one picture, on its own, from the Images list:
    the story's cover (auth_routes._story_cover, the submit check's rule)."""
    doc, images, problems = await _picture_story(address, state, story_id)
    if problems:
        return problems, doc and _story_view(doc), {}
    scene = _scene(doc, "StoryInit")
    if scene is None:
        return ["Your story has no StoryInit scene yet. Add a scene (Passage > + New), rename it StoryInit and "
                "put your cover into it: [img[yourcover.webp]]."], _story_view(doc), {}
    text = scene.get("text") or ""
    pictures = _pictures(text)
    if not pictures:
        return ["StoryInit shows no picture yet. Put your cover into it: [img[yourcover.webp]]."], \
            _story_view(doc), {}
    if len(pictures) > 1:
        return ["StoryInit holds one picture only: the story's cover. Remove the others."], _story_view(doc), {}
    if pictures[0][1]:
        return ["The cover is a picture on its own, not a link: write [img[yourcover.webp]] without the scene "
                "after it."], _story_view(doc), {}
    problems = _picture_problems("StoryInit", text, images)
    if problems:
        return problems, _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


# ── Clickable pictures (quest 10) ──

# <<area x y width height [[link]]>> as the editor's hotspot editor writes it
# (twinejs-integrated src/util/hotspots.ts AREA_RE); the areas lie on the scene's first picture.
_AREA = re.compile(r"<<area\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+\[\[([^\]]*)\]\]\s*>>")
# The editor writes two decimals: a little slack for an area drawn to the picture's edge.
AREA_SLACK = story_rules.AREA_SLACK


def _link_target(inner: str) -> str:
    """The scene a [[link]]'s inside leads to, any of its forms."""
    if "|" in inner:
        return inner.split("|", 1)[1].strip()
    if "->" in inner:
        return inner.split("->", 1)[1].strip()
    if "<-" in inner:
        return inner.split("<-", 1)[0].strip()
    return inner.strip()


def _areas(text: str) -> list:
    """Each <<area>>: ((x, y, width, height) or None when not numbers, the scene it leads to)."""
    areas = []
    for m in _AREA.finditer(text):
        try:
            box = tuple(float(m.group(i)) for i in range(1, 5))
        except ValueError:
            box = None
        areas.append((box, _link_target(m.group(5))))
    return areas


def _overlap(a: tuple, b: tuple) -> bool:
    return (min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]) > AREA_SLACK
            and min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]) > AREA_SLACK)


async def _hotspots(address, state, check, story_id):
    """Scene `scene` shows a picture from the Images list, on its own, first,
    with <<area>>s on it to at least `count` different scenes with text (never
    Start), each inside the picture; with `apart` no two overlap; and the
    story check finds nothing in the scene."""
    doc, images, problems = await _picture_story(address, state, story_id)
    if problems:
        return problems, doc and _story_view(doc), {}
    name, count = check["scene"], check.get("count", 1)
    scene = _scene(doc, name)
    if scene is None:
        return [f"No scene is called {name} - do Quest 9 first: its picture leads to {name}."], _story_view(doc), {}
    text = scene.get("text") or ""
    pictures = _pictures(text)
    if not pictures:
        return [f"{name} shows no picture yet. Put one at the top: [img[yourpicture.webp]]."], _story_view(doc), {}
    if pictures[0][1]:
        return [f"{name}'s first picture is a link. The areas lie on the first picture, so show it on its own: "
                "[img[yourpicture.webp]]."], _story_view(doc), {}
    areas = _areas(text)
    if not areas:
        return [f"{name} has no clickable area yet. Open it, click Hotspot and drag a box on the picture."], \
            _story_view(doc), {}
    for box, target in areas:
        if box is None or box[2] <= 0 or box[3] <= 0:
            return [f"The area to {target} needs four numbers: left, top, width and height. Draw it again in "
                    "the Hotspot window."], _story_view(doc), {}
        if min(box[0], box[1]) < -AREA_SLACK or box[0] + box[2] > 1 + AREA_SLACK or box[1] + box[3] > 1 + AREA_SLACK:
            return [f"The area to {target} reaches past the picture. Drag it back onto the picture in the Hotspot "
                    "window."], _story_view(doc), {}
        if target == START_SCENE:
            return [NO_WAY_BACK_TO_START], _story_view(doc), {}
        found = _scene(doc, target) if target else None
        if found is None:
            return [f"An area in {name} leads to \"{target}\", but there's no scene with that name. Choose a scene "
                    "for it in the Hotspot window."], _story_view(doc), {}
        if not (found.get("text") or "").strip():
            return [f"{target} is still empty. Click Edit scene beside the area and write a sentence into it."], \
                _story_view(doc), {}
    targets = {target for _box, target in areas}
    if len(targets) < count:
        return [f"The areas in {name} lead to {len(targets)} scene{'s' if len(targets) != 1 else ''}. Draw "
                f"{count} areas, each to a scene of its own."], _story_view(doc), {}
    if check.get("apart"):
        for i, a in enumerate(areas):
            for b in areas[i + 1:]:
                if _overlap(a[0], b[0]):
                    return [f"The areas to {a[1]} and {b[1]} overlap: a tap there opens only one of them. Move them "
                            "apart in the Hotspot window."], _story_view(doc), {}
    problems = _picture_problems(name, text, images)
    if problems:
        return problems, _story_view(doc), {}
    findings = story_rules.check_scene(name, text)
    if findings:
        return _findings_answer(name, findings, ai=False), _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


# ── The Story tab (quest 11) ──

# A property that changes the look of text or page: colour, background, font.
_LOOK_PROPERTY = re.compile(r"[{;]\s*(color|background(?:-color)?|font(?:-family|-size)?)\s*:", re.I)
_CSS_COMMENT = re.compile(r"/\*.*?\*/", re.S)
# An element with classes holding the pictures shown side by side.
_CLASSED = re.compile(r"<(div|p|span)\s+class\s*=\s*\"([\w\s-]+)\"\s*>(.*?)</\1\s*>", re.I | re.S)
ROW_EXAMPLE = '<div class="row">[img[left.webp]][img[right.webp]]</div>'
ROW_CSS = ".row { display: flex; gap: 8px; } .row img { width: 50%; margin: 0; }"


def _stylesheet(doc: dict) -> str:
    return (doc.get("storyData") or {}).get("stylesheet") or ""


def _stylesheet_problems(css: str) -> list:
    """The submit check's stylesheet rules: nothing from outside, none of the platform's parts."""
    from backend import auth_routes  # it imports this module

    return (story_rules.stylesheet_errors("Story Stylesheet", css)
            + auth_routes._image_rule_errors([{"name": "Story Stylesheet", "text": css}]))


async def _own_look(address, state, check, story_id):
    """The Story Stylesheet sets a colour, background or font, and the check accepts it."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    css = _stylesheet(doc)
    if not css.strip():
        return ["The Story Stylesheet is still empty. Click Story > Stylesheet and write a rule such as "
                ".passage { color: #e8d9b0; font-family: Georgia, serif; }"], _story_view(doc), {}
    if not _LOOK_PROPERTY.search(_CSS_COMMENT.sub("", css)):
        return ["The Story Stylesheet changes no colour or font yet. Give .passage a color, background or "
                "font-family, such as .passage { color: #e8d9b0; }"], _story_view(doc), {}
    problems = _stylesheet_problems(css)
    if problems:
        return problems, _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _side_by_side(address, state, check, story_id):
    """A scene shows two pictures from the Images list inside an element with a
    class the Story Stylesheet styles, and the checks accept scene and stylesheet."""
    doc, images, problems = await _picture_story(address, state, story_id)
    if problems:
        return problems, doc and _story_view(doc), {}
    css = _CSS_COMMENT.sub("", _stylesheet(doc))
    found = None  # (scene, class names) of the first element with two pictures
    for passage in doc.get("passages") or []:
        text = passage.get("text") or ""
        for m in _CLASSED.finditer(text):
            if len(_pictures(m.group(3))) < 2:
                continue
            classes = m.group(2).split()
            found = found or (passage, classes)
            if any(re.search(r"\." + re.escape(c) + r"(?![\w-])", css) for c in classes):
                name = passage.get("name", "")
                problems = _picture_problems(name, text, images) + _stylesheet_problems(_stylesheet(doc))
                if problems:
                    return problems, _story_view(doc), {}
                findings = story_rules.check_scene(name, text)
                if findings:
                    return _findings_answer(name, findings, ai=False), _story_view(doc), {}
                return [], _story_view(doc), {"story": doc["storyId"]}
    if found is None:
        return [f"No scene shows two pictures side by side yet. Put them in one element with a class of "
                f"your own: {ROW_EXAMPLE}"], _story_view(doc), {}
    name = found[1][0]
    return [f"The Story Stylesheet has no rule for .{name} yet, so the pictures stand one under the other. "
            f"Add: {ROW_CSS.replace('.row', '.' + name)}"], _story_view(doc), {}


async def _no_broken_links(address, state, check, story_id):
    """No scene leads to a scene that doesn't exist (what Story > Details counts as broken links)."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    names = {p.get("name") for p in doc.get("passages") or []}
    broken = []
    for passage in doc.get("passages") or []:
        name = passage.get("name", "")
        if name in ("StoryInit", "TestCharacters"):
            continue
        broken += [(name, t) for t in _ways_on(name, passage.get("text") or "") if t not in names]
    if broken:
        lines = [f"{source} leads to \"{target}\", which doesn't exist." for source, target in broken[:3]]
        more = f" ... and {len(broken) - 3} more." if len(broken) > 3 else ""
        return [f"Your story has {len(broken)} broken link{'s' if len(broken) != 1 else ''}. Fix each: make "
                "the scene, point the link at one that exists, or remove it."] + lines + ([more] if more else []), \
            _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _no_script(address, state, check, story_id):
    """The Story JavaScript is empty: a story with JavaScript waits for its review (story_rules CODE)."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    if ((doc.get("storyData") or {}).get("script") or "").strip():
        return ["The Story JavaScript isn't empty. Click Story > JavaScript and delete everything in it - "
                "even a comment counts."], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


# ── Text and width (quest 12) ──

_CSS_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
_SCENE_CLASSES = re.compile(r"class\s*=\s*\"([\w\s-]+)\"", re.I)
_GUTTER_ZERO = re.compile(r"--scene-gutter\s*:\s*0(?:\.0+)?(?:px|rem|em)?\s*(?:;|\}|$)", re.I)
_FONT_SIZE = re.compile(r"(?:^|;)\s*font(?:-size)?\s*:", re.I)
_INSET = re.compile(r"(?:^|;)\s*(?:padding|margin)(?:-(?:left|right|inline))?\s*:", re.I)
_FANCY_SELECTOR = re.compile(r"::?first-(?:letter|line)\b", re.I)
_FANCY_PROPERTY = re.compile(r"(?:^|;)\s*(?:text-transform|letter-spacing|text-shadow|font-variant)\s*:", re.I)


def _css_rules(css: str) -> list:
    """(selector, body) of each rule, also those inside @media; comments left out."""
    return [(m.group(1).strip(), m.group(2)) for m in _CSS_RULE.finditer(_CSS_COMMENT.sub("", css))]


def _scene_classes(doc: dict) -> set:
    """Every class a scene's HTML uses."""
    return {c for p in doc.get("passages") or [] for m in _SCENE_CLASSES.finditer(p.get("text") or "")
            for c in m.group(1).split()}


def _names_class(selector: str, classes: set) -> bool:
    return any(re.search(r"\." + re.escape(c) + r"(?![\w-])", selector) for c in classes)


async def _stylesheet_step(address, state, story_id, test):
    """The quest's story, its stylesheet accepted by the check, and `test`(doc, css) -> problems."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    css = _stylesheet(doc)
    problems = test(doc, css) or _stylesheet_problems(css)
    if problems:
        return problems, _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _font_size(address, state, check, story_id):
    """The Story Stylesheet sets a font size."""
    def test(doc, css):
        if not any(_FONT_SIZE.search(";" + body) for _sel, body in _css_rules(css)):
            return ["The Story Stylesheet sets no font size yet. Add one to .passage, such as "
                    ".passage { font-size: 1.15em; line-height: 1.6; }"]
        return []
    return await _stylesheet_step(address, state, story_id, test)


async def _gutter_zero(address, state, check, story_id):
    """The Story Stylesheet sets --scene-gutter to 0: the text reaches the edges."""
    def test(doc, css):
        if not _GUTTER_ZERO.search(_CSS_COMMENT.sub("", css)):
            return ["The text is still inset by the platform. Add :root { --scene-gutter: 0px; } to the Story "
                    "Stylesheet."]
        return []
    return await _stylesheet_step(address, state, story_id, test)


async def _own_inset(address, state, check, story_id):
    """A class a scene uses gets padding or margin from the Story Stylesheet: the writer's own inset."""
    def test(doc, css):
        classes = _scene_classes(doc) - {"passage"}
        if not classes:
            return ['No scene uses a class of your own yet. Put text in one, such as <div class="text">The '
                    'river is wide.</div>']
        if not any(_names_class(sel, classes) and _INSET.search(";" + body) for sel, body in _css_rules(css)):
            name = sorted(classes)[0]
            return [f"No class of yours has an inset yet. Give one padding in the Story Stylesheet, such as "
                    f".{name} {{ padding: 0 24px; }}"]
        return []
    return await _stylesheet_step(address, state, story_id, test)


async def _fancy_css(address, state, check, story_id):
    """A rule for .passage or a class a scene uses with a first letter or line,
    capitals, letter spacing or a shadow."""
    def test(doc, css):
        classes = _scene_classes(doc) | {"passage"}
        if not any(_names_class(sel, classes) and (_FANCY_SELECTOR.search(sel) or _FANCY_PROPERTY.search(";" + body))
                   for sel, body in _css_rules(css)):
            return ["No fancy rule yet. Give a paragraph a large first letter: <p class=\"opening\"> in a scene and "
                    ".opening::first-letter { float: left; font-size: 3em; line-height: 1; } in the Story "
                    "Stylesheet - or capitals, letter spacing or a shadow."]
        return []
    return await _stylesheet_step(address, state, story_id, test)


# ── Both ways (quest 13) ──


def _lattice(doc: dict, start: str) -> tuple:
    """(problems, the first pair, the second pair): two of `start`'s choices
    that both lead to the same two scenes (none back to Start), all with text."""
    scene = _scene(doc, start)
    if scene is None:
        return [f"No scene is called {start}. Rename your story's first scene to {start}."], (), ()
    texts = {p.get("name", ""): p.get("text") or "" for p in doc.get("passages") or []}
    choices = _ways_on(start, texts[start])
    lost = [c for c in choices if c not in texts]
    if lost:
        return [f"{start} leads to \"{lost[0]}\", but there's no scene with that name. Type the link again "
                "and the editor makes the scene."], (), ()
    if len(choices) < 2:
        return [f"{start} leads to {len(choices)} scene{'' if len(choices) == 1 else 's'} so far. Give it two "
                "choices, such as [[Take the forest path|Forest]] [[Climb the hills|Hills]]."], (), ()
    onward = {c: set(_ways_on(c, texts[c])) - {c} for c in choices}
    best = None  # (shared scenes, a, b)
    for i, a in enumerate(choices):
        for b in choices[i + 1:]:
            shared = sorted((onward[a] & onward[b]) - {a, b, start})
            if best is None or len(shared) > len(best[0]):
                best = (shared, a, b)
    shared, a, b = best
    if START_SCENE in onward[a] | onward[b]:
        return [NO_WAY_BACK_TO_START], (), ()
    if not shared:
        return [f"{a} and {b} don't lead to the same scenes yet. Give both the same two links, such as "
                "[[Wade the ford|Ford]] [[Head for the tower|Tower]]."], (), ()
    if len(shared) < 2:
        return [f"{a} and {b} meet only at {shared[0]}. Give both a second link to the same scene, such as "
                "[[Head for the tower|Tower]]."], (), ()
    pair = tuple(shared[:2])
    for name in pair:
        if name not in texts:
            return [f"{a} and {b} lead to \"{name}\", but there's no scene with that name yet."], (), ()
        if not texts[name].strip():
            return [f"{name} is still empty. Double-click it and write a sentence into it."], (), ()
    return [], (a, b), pair


async def _lattice_from(address, state, check, story_id):
    """Two of `from`'s choices lead to the same two scenes, and the story check finds nothing in the four."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    problems, first, second = _lattice(doc, check["from"])
    if problems:
        return problems, _story_view(doc), {}
    texts = {p.get("name", ""): p.get("text") or "" for p in doc.get("passages") or []}
    findings = [f for n in (*first, *second) for f in story_rules.check_scene(n, texts[n])]
    if findings:
        return findings[:SCENE_FINDINGS_SHOWN], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _lattice_memory(address, state, check, story_id):
    """The crossing (as lattice_from), a value set on the way to it - in
    `from` or the first pair - and both scenes of the second pair ask for it
    in an <<if>> or <<switch>>; the story check finds nothing in them."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    start = check["from"]
    problems, first, second = _lattice(doc, start)
    if problems:
        return problems, _story_view(doc), {}
    texts = {p.get("name", ""): p.get("text") or "" for p in doc.get("passages") or []}
    values = set().union(*[_sets_of(texts[n]) for n in (start, *first)])
    if not values:
        return [f"Nothing remembers whether the way led through {first[0]} or {first[1]}. Set a value in each, "
                f"such as <<set $path to \"forest\">>."], _story_view(doc), {}
    for name in second:
        if not re.search(r"<<(if|switch)\b", texts[name]) or not any(_reads(texts[name], v) for v in values):
            value = sorted(values)[0]
            return [f"{name} doesn't ask yet which way led there. Write an <<if>> there, such as "
                    f"<<if ${value} is \"forest\">>Pine needles cling to your cloak.<</if>>."], _story_view(doc), {}
    findings = [f for n in (start, *first, *second) for f in story_rules.check_scene(n, texts[n])]
    if findings:
        return findings[:SCENE_FINDINGS_SHOWN], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


# ── Round and round (quest 14) ──

# A count up: <<set $rounds += 1>> or <<set $rounds to $rounds + 1>> (also after a comma).
_COUNT_UP = r"(?:<<set\s+|,\s*){sigil}(\w+)\s*(?:\+=|to\s+{sigil}\1\s*\+)"
_COUNTS = re.compile(_COUNT_UP.format(sigil=r"\$"))
_TEMP_COUNTS = re.compile(_COUNT_UP.format(sigil="_"))
_IF_TAG = re.compile(r"<<if\b(.*?)>>|<</if>>", re.S)
LOOP_EXAMPLE = "[[Go left|Stairs]] in Hall, [[Go down|Cellar]] in Stairs and [[Go up|Hall]] in Cellar"
# A ring needn't have a way out: an endless one is the writer's to tell (the user, 2026-12-10), so no check looks for it.


def _if_blocks(text: str) -> list:
    """(condition, everything up to its <</if>>, <<else>> parts included) for
    every <<if>> in the text, nested ones too."""
    blocks, open_ = [], []
    for m in _IF_TAG.finditer(text):
        if m.group(0).startswith("<</"):
            if open_:
                condition, start = open_.pop()
                blocks.append((condition, text[start:m.start()]))
        else:
            open_.append((m.group(1), m.end()))
    return blocks


def _loop(doc: dict, start: str, count: int) -> tuple:
    """(problems, the loop's scenes in story order, the scenes' texts): the
    biggest group of scenes reached from `start` that all lead round to each
    other, at least `count` of them, no way to a scene that doesn't exist and
    none back to Start."""
    if _scene(doc, start) is None:
        return [f"No scene is called {start}. Rename your story's first scene to {start}."], [], {}
    order = [p.get("name", "") for p in doc.get("passages") or []]
    texts = {p.get("name", ""): p.get("text") or "" for p in doc.get("passages") or []}
    if not _ways_on(start, texts[start]):
        return [f"{start} doesn't lead anywhere yet. Give it a way into the loop, such as "
                "[[Enter the maze|Hall]]."], [], texts
    ways, seen, todo = {}, {start}, [start]
    while todo:
        name = todo.pop()
        ways[name] = _ways_on(name, texts[name])
        for target in ways[name]:
            if target not in texts:
                return [f"{name} leads to \"{target}\", but there's no scene with that name. Type the link again "
                        "and the editor makes the scene."], [], texts
            if target not in seen:
                seen.add(target)
                todo.append(target)
    if any(start in targets for targets in ways.values()):
        return [NO_WAY_BACK_TO_START], [], texts

    def reach(name: str) -> set:
        found, todo = set(), [name]
        while todo:
            for target in ways[todo.pop()]:
                if target not in found:
                    found.add(target)
                    todo.append(target)
        return found

    reached = {name: reach(name) for name in seen}
    loop: list = []
    for name in order:
        if name in seen and name != start and name in reached[name]:
            group = [n for n in order if n in reached[name] and name in reached[n]]
            if len(group) > len(loop):
                loop = group
    if not loop:
        return [f"No way leads back round yet. Make a ring: {LOOP_EXAMPLE}."], [], texts
    if len(loop) < count:
        names = ", ".join(loop[:-1]) + " and " + loop[-1]
        return [f"{names} lead round to each other - a loop of {len(loop)} scenes. "
                f"Make it {count} scenes, so it takes {count} steps to come round: {LOOP_EXAMPLE}."], [], texts
    return [], loop, texts


def _loop_findings(texts: dict, names) -> list:
    return [f for n in names for f in story_rules.check_scene(n, texts[n])][:SCENE_FINDINGS_SHOWN]


def _round_counter(texts: dict, start: str, loop: list) -> tuple:
    """(problems, a test whether an <<if>>'s condition reads the rounds): a
    story value counted up in the loop that starts as a number in StoryInit or
    `start`, or visited(); and an <<if>> in the loop asks for it."""
    counters = sorted({v for n in loop for v in _COUNTS.findall(texts[n])})
    visits = any("visited(" in condition for n in loop for condition, _ in _if_blocks(texts[n]))
    if not counters and not visits:
        temps = sorted({v for n in loop for v in _TEMP_COUNTS.findall(texts[n])})
        if temps:
            return [f"_{temps[0]} is forgotten each time the scene changes, so it never gets past 1. Count with "
                    f"a story value instead: <<set ${temps[0]} += 1>>."], None
        return [f"Nothing counts the rounds yet. Write into {loop[0]}: <<set $rounds += 1>>"], None
    started = [v for v in counters
               if any(re.search(rf"(?:<<set\s+|,\s*)\${v}\s+to\s+-?\d", texts.get(n, "")) for n in ("StoryInit", start))]
    if counters and not started and not visits:
        return [f"${counters[0]} starts as nothing, and nothing plus 1 isn't a number. Give it 0 in {start}: "
                f"<<set ${counters[0]} to 0>>"], None

    def counts(condition: str) -> bool:
        return "visited(" in condition or any(re.search(rf"\${v}\b", condition) for v in started)

    if not any(counts(c) for n in loop for c, _ in _if_blocks(texts[n])):
        value = f"${started[0]}" if started else 'visited("' + loop[0] + '")'
        return [f"{value} counts the rounds, but no scene of the loop asks for it yet. Write into {loop[0]}: "
                f"<<if {value} gt 1>>Your torch marks are on the wall.<</if>>"], None
    return [], counts


async def _loop_from(address, state, check, story_id):
    """`from` leads into a loop of at least `count` scenes, and the story check finds nothing in them."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    start = check["from"]
    problems, loop, texts = _loop(doc, start, check["count"])
    if problems:
        return problems, _story_view(doc), {}
    findings = _loop_findings(texts, [start, *loop])
    if findings:
        return findings, _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _loop_counter(address, state, check, story_id):
    """The loop (as loop_from) counts its rounds - a story value counted up in
    it and started in StoryInit or `from`, or visited() - and an <<if>> in it
    asks for the count; the story check finds nothing in those scenes."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    start = check["from"]
    problems, loop, texts = _loop(doc, start, check["count"])
    if not problems:
        problems, _ = _round_counter(texts, start, loop)
    if problems:
        return problems, _story_view(doc), {}
    findings = _loop_findings(texts, [start, *loop])
    if findings:
        return findings, _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


# ── Dice and danger (quest 15) ──

# A button or link with what its click does: <<button "Go">>...<</button>>.
_CLICK_BLOCK = re.compile(r"<<(button|link)\b.*?>>(.*?)<</\1>>", re.S)
_ROLLED = re.compile(r"(?:<<set\s+|,\s*)([$_]\w+)\s+to\s+(?:random|either)\(")
_RANDOM_GOTO = re.compile(r"<<goto\s+`[^`]*\b(?:random|either)\(")
_SWITCH_ON = re.compile(r"<<switch\s+([$_]\w+)")
ROLL_EXAMPLE = "<<set $roll to random(1, 6)>>You roll $roll. <<if $roll gte 4>>The rope holds.<<else>>A plank snaps.<</if>>"
CLICK_ROLL_EXAMPLE = ('<<button "Jump the gap">><<if random(1, 6) gte 4>><<goto "Far Side">><<else>>'
                      '<<goto "Fall">><</if>><</button>>')
JUMP_EXAMPLE = '<<button "Open a door">><<goto `either("Treasure", "Trap", "Empty")`>><</button>>'


_CONDITION = re.compile(r"<<(?:else)?if\b(.*?)>>", re.S)


def _conditions(text: str) -> list:
    """The condition of every <<if>> and <<elseif>> in the text."""
    return _CONDITION.findall(text)


def _rolled_in(condition: str, rolled) -> bool:
    """The condition asks for a roll: random()/either() in it, or a value set from one."""
    return ("random(" in condition or "either(" in condition
            or any(re.search(rf"{re.escape(v)}\b", condition) for v in rolled))


def _rolls(text: str) -> bool:
    """An <<if>>, <<elseif>> or <<switch>> in the text asks for a roll:
    random()/either() in its condition, or a value set from one."""
    rolled = set(_ROLLED.findall(text))
    if any(_rolled_in(condition, rolled) for condition in _conditions(text)):
        return True
    return any(v in rolled for v in _SWITCH_ON.findall(text))


def _click_ways(texts: dict, test) -> tuple:
    """(scene, the scenes its click leads to, near) for the first button or
    link in the story whose body passes `test` and leads to two scenes or
    more; else (None, [], near), `near` being (scene, ways) of one that passes
    `test` but leads to fewer, or None."""
    near = None
    for scene, text in texts.items():
        if scene in ("StoryInit", "TestCharacters"):
            continue
        for m in _CLICK_BLOCK.finditer(text):
            if test(m.group(2)):
                ways = story_rules.macro_exits(scene, m.group(0))
                if len(ways) >= 2:
                    return scene, ways, None
                near = near or (scene, ways)
    return None, [], near


def _ways_problems(scene: str, ways: list, texts: dict) -> list:
    if START_SCENE in ways:
        return [NO_WAY_BACK_TO_START]
    for way in ways:
        if way not in texts:
            return [f"{scene} can lead to \"{way}\", but there's no scene with that name. Twine makes no scene for a "
                    f"<<goto>>: click + New, then rename the new scene to {way}."]
        if not texts[way].strip():
            return [f"{way} is still empty. Double-click it and write a sentence into it."]
    return _loop_findings(texts, [scene, *ways])


async def _dice_step(address, state, story_id, find):
    """Shared by the dice steps: `find(texts)` gives (problems, the scenes to check)."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    texts = {p.get("name", ""): p.get("text") or "" for p in doc.get("passages") or []}
    problems = find(texts)
    if problems:
        return problems, _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _dice_roll(address, state, check, story_id):
    """A scene's own text rolls - random()/either() in an <<if>>, or a value set
    from one that an <<if>>/<<switch>> asks for - and the check finds nothing in it."""
    def find(texts):
        for name, text in texts.items():
            if name not in ("StoryInit", "TestCharacters") and _rolls(_CLICK_BLOCK.sub("", text)):
                return _loop_findings(texts, [name])
        return [f"No scene rolls the dice yet. Write into one: {ROLL_EXAMPLE}"]
    return await _dice_step(address, state, story_id, find)


async def _click_roll(address, state, check, story_id):
    """A button or link rolls when clicked and leads on by the roll to two
    scenes or more with text; the check finds nothing in them."""
    def find(texts):
        scene, ways, near = _click_ways(texts, lambda body: _rolls(body) and not _RANDOM_GOTO.search(body))
        if scene is None and near:
            return [f"{near[0]}'s button rolls, but leads on to {len(near[1]) or 'no'} scene"
                    f"{'' if len(near[1]) == 1 else 's'} - give each side of the roll its own <<goto>>: "
                    f"{CLICK_ROLL_EXAMPLE}"]
        if scene is None:
            return [f"No button rolls on its click yet. Write one: {CLICK_ROLL_EXAMPLE}"]
        return _ways_problems(scene, ways, texts)
    return await _dice_step(address, state, story_id, find)


async def _random_jump(address, state, check, story_id):
    """A button or link jumps at random - <<goto `either(...)`>> or
    <<goto `"P" + random(1, n)`>> - to `count` scenes or more with text."""
    wanted = check.get("count", 2)

    def find(texts):
        scene, ways, near = _click_ways(texts, lambda body: bool(_RANDOM_GOTO.search(body)))
        if scene is None and near:
            scene, ways = near
        if scene is None:
            return [f"No button jumps at random yet. Write one: {JUMP_EXAMPLE}"]
        if len(ways) < wanted:
            return [f"{scene}'s jump reaches {len(ways)} scenes - list at least {wanted}."]
        return _ways_problems(scene, ways, texts)
    return await _dice_step(address, state, story_id, find)


async def _danger_grows(address, state, check, story_id):
    """A roll is measured against a story value that grows - counted up in
    the story and started as a number in StoryInit or Start - so each try is
    harder; the check finds nothing in that scene. A value set back to a
    number in the scene that rolls, or in every scene that counts it up, never
    grows, so it doesn't count."""
    def find(texts):
        scenes = {n: t for n, t in texts.items() if n not in ("StoryInit", "TestCharacters")}

        def resets(v, text):
            return re.search(rf"(?:<<set\s+|,\s*)\${v}\s+to\s+-?\d", text)

        counted = {v for t in scenes.values() for v in _COUNTS.findall(t)}
        started = {v for v in counted if any(resets(v, texts.get(n, "")) for n in ("StoryInit", START_SCENE))}
        reset_note = None
        for name, text in scenes.items():
            rolled = set(_ROLLED.findall(text))
            for condition in _conditions(text):
                if not _rolled_in(condition, rolled):
                    continue
                asked = [v for v in sorted(counted) if re.search(rf"\${v}\b", condition)]
                for v in asked:
                    counters = [n for n, t in scenes.items() if v in _COUNTS.findall(t)]
                    growing = [n for n in counters if not resets(v, scenes[n])]
                    if v in started and growing and not resets(v, text):
                        return _loop_findings(texts, [name])
                    if v not in started:
                        return [f"${v} starts as nothing, and nothing plus 1 isn't a number. Give it 0 in "
                                f"{START_SCENE}: <<set ${v} to 0>>"]
                    where = name if resets(v, text) else counters[0]
                    reset_note = reset_note or (
                        f"{where} sets ${v} back to a number each time it's shown, so the danger never grows. "
                        f"Start it once, in StoryInit or {START_SCENE}, and only count it up after that.")
        if reset_note:
            return [reset_note]
        return ["No roll gets harder yet. Count the danger up and roll against it: <<set $danger += 1>>"
                "<<if random(1, 6) gt $danger>>You slip past.<<else>>The guard turns.<</if>>"]
    return await _dice_step(address, state, story_id, find)


# ── Choices from a list (quest 16) ──

_INPUT = re.compile(r"<<(radiobutton|checkbox)\s+\"\$(\w+)\"")
_LIST = re.compile(r"<<(listbox|cycle)\s+\"\$(\w+)\"[^>]*>>(.*?)<</\1>>", re.S)
_OPTION = re.compile(r"<<option\s")
INPUT_EXAMPLES = {
    "radiobutton": ('<label><<radiobutton "$path" "north">> North</label> '
                    '<label><<radiobutton "$path" "south">> South</label>'),
    "checkbox": '<label><<checkbox "$careful" false true>> Move carefully</label>',
    "listbox": '<<listbox "$weapon">><<option "Sword" "sword">><<option "Bow" "bow">><</listbox>>',
    "cycle": '<<cycle "$stance">><<option "Defensive" "defensive">><<option "Bold" "bold">><</cycle>>',
}
INPUT_NAMES = {"radiobutton": "radio buttons", "checkbox": "a checkbox", "listbox": "a drop-down",
               "cycle": "a cycle"}


def _inputs(text: str) -> list:
    """(kind, value, options) of every choice input in a scene: radio buttons and
    checkboxes one by one (options 1), drop-downs and cycles with their options."""
    found = [(m.group(1), m.group(2), 1) for m in _INPUT.finditer(text)]
    found += [(m.group(1), m.group(2), len(_OPTION.findall(m.group(3)))) for m in _LIST.finditer(text)]
    return found


def _input_problem(kind: str, texts: dict) -> tuple:
    """(problem or None, the scene holding a good input of that kind)."""
    near = None
    for name, text in texts.items():
        inputs = [i for i in _inputs(text) if i[0] == kind]
        if kind == "radiobutton":
            groups: dict = {}
            for _, value, _ in inputs:
                groups[value] = groups.get(value, 0) + 1
            if any(n >= 2 for n in groups.values()):
                return None, name
            if inputs:
                near = near or (f"{name} has a radio button alone in its group. Radio buttons of one group store "
                                f"into the same value - give it a second: {INPUT_EXAMPLES[kind]}")
        elif kind in ("listbox", "cycle"):
            if any(options >= 2 for _, _, options in inputs):
                return None, name
            if inputs:
                near = near or (f"{name}'s {'drop-down' if kind == 'listbox' else 'cycle'} offers one option - "
                                f"give it two or more: {INPUT_EXAMPLES[kind]}")
        elif inputs:
            return None, name
    return near or f"No scene offers {INPUT_NAMES[kind]} yet. Write into one: {INPUT_EXAMPLES[kind]}", None


async def _choice_inputs(address, state, check, story_id):
    """A scene offers each kind of choice input named in `inputs` (radio buttons:
    two of one group; drop-downs and cycles: two options or more), and the story
    check finds nothing in it - labels, every text once."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    texts = {p.get("name", ""): p.get("text") or "" for p in doc.get("passages") or []
             if p.get("name") not in ("StoryInit", "TestCharacters")}
    scenes = []
    for kind in check["inputs"]:
        problem, scene = _input_problem(kind, texts)
        if problem:
            return [problem], _story_view(doc), {}
        scenes.append(scene)
    findings = _loop_findings(texts, dict.fromkeys(scenes))
    if findings:
        return findings, _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _pick_read(address, state, check, story_id):
    """A value a choice input stores into in one scene is shown or asked for in
    another, and the story check finds nothing in either."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    texts = {p.get("name", ""): p.get("text") or "" for p in doc.get("passages") or []
             if p.get("name") not in ("StoryInit", "TestCharacters")}
    picked = {name: sorted({value for _, value, _ in _inputs(text)}) for name, text in texts.items()}
    if not any(picked.values()):
        return [f"No scene offers a choice from a list yet. Write into one: {INPUT_EXAMPLES['radiobutton']}"], \
            _story_view(doc), {}
    findings: list = []
    for a, values in picked.items():
        for value in values:
            for b, text in texts.items():
                if b != a and _reads(text, value):
                    findings = _loop_findings(texts, [a, b])
                    if not findings:
                        return [], _story_view(doc), {"story": doc["storyId"]}
    if findings:
        return findings, _story_view(doc), {}
    scene = next(a for a, values in picked.items() if values)
    value = picked[scene][0]
    return [f"{scene} stores the pick in ${value}, but no other scene asks for it yet. Give {scene} a way on and "
            f"write into the next scene: <<if ${value} is \"north\">>The wind bites.<<else>>The sun warms you."
            f"<</if>>"], _story_view(doc), {}


# ── A new version: Duplicate (quest 17) ──

DUPLICATE_HOW = ("In the library, select your story and click Story > Duplicate. The copy is called like the story "
                 "with a number at the end - open it and press Quest check there.")


def _names(doc: dict) -> set:
    return {p.get("name", "") for p in doc.get("passages") or []}


async def _twin(address: str, doc: dict) -> Optional[dict]:
    """The player's other story sharing the most scene names with this one -
    at least two and at least half of this one's: its copy or its original."""
    names = _names(doc)
    best, shared = None, 0
    async for other in get_database().twine_stories.find({"address": address, "storyId": {"$ne": doc["storyId"]}}):
        count = len(names & _names(other))
        if count > shared:
            best, shared = other, count
    if best is None or shared < 2 or shared * 2 < len(names):
        return None
    return best


def _version(doc: dict) -> dict:
    return {p.get("name", ""): (p.get("text") or "").strip() for p in doc.get("passages") or []}


async def _duplicated(address, state, check, story_id):
    """The story the editor sends has a copy in the library: another story with
    the same scenes, its own ids. Remembers the story it was checked in."""
    if not story_id:
        return [DUPLICATE_HOW], None, {}
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    if len(_names(doc)) < 2:
        return [f"{doc.get('name', '')} has fewer than two scenes. Duplicate a story with a few scenes - the one "
                "from the last quest will do."], _story_view(doc), {}
    twin = await _twin(address, doc)
    if twin is None or _names(twin) != _names(doc):
        return [f"No copy of {doc.get('name', '')} in your library yet. {DUPLICATE_HOW}"], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _version_changed(address, state, check, story_id):
    """The story and its copy differ now: a scene changed, added or removed in one."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    twin = await _twin(address, doc)
    if twin is None:
        return [f"No copy of {doc.get('name', '')} in your library any more. {DUPLICATE_HOW}"], _story_view(doc), {}
    if _version(doc) == _version(twin):
        return [f"{doc.get('name', '')} and {twin.get('name', '')} are still the same. Change a scene in one of "
                "them - write a new line, or add a scene."], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


def _story_tags(doc: dict) -> set:
    return {str(t) for t in (doc.get("storyData") or {}).get("tags") or []}


async def _story_tagged(address, state, check, story_id):
    """The story and its copy each carry a story tag, and not the same ones, so
    the library's Show Tags filter tells the versions apart."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    twin = await _twin(address, doc)
    if twin is None:
        return [f"No copy of {doc.get('name', '')} in your library any more. {DUPLICATE_HOW}"], _story_view(doc), {}
    for one in (doc, twin):
        if not _story_tags(one):
            return [f"{one.get('name', '')} has no story tag yet. In the library, select it and click Story > Tag - "
                    "\"v1\" for the old one, \"v2\" for the copy."], _story_view(doc), {}
    if _story_tags(doc) == _story_tags(twin):
        return [f"{doc.get('name', '')} and {twin.get('name', '')} carry the same tags, so a filter shows both or "
                "neither. Give each a tag of its own, like \"v1\" and \"v2\"."], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


# ── A real story (quest 18) ──

TEMPLATE_SCENES = ("StoryInit", "Start", "Retreat", "LastResort")
# The starter template's placeholders (public/downloads/wudlands-starter.twee):
# a real story says something of its own instead.
TEMPLATE_VALUES = {
    "meta_title": story_rules.TEMPLATE_TITLE,
    "meta_description": "A short teaser for the story list.",
    "meta_author": "Your pen name",
}
TEMPLATE_GENRES = ["adventure", "island"]
TEMPLATE_HOW = ("Download the starter template from Creator Tools (the Handbook's level 1), then in the editor's "
                "library click Library > Import and pick the file. Open the story and press Quest check there.")
_GENRE_LIST = re.compile(r"<<set\s+\$meta_genres\s+to\s+\[(.*?)\]\s*>>", re.S)


def _init_findings(doc: dict, names) -> list:
    """The submit check's problems that name one of these StoryInit values
    ($meta_title...), word for word: what a real submit would say about them.
    `names` are patterns (plain names, or "meta_[A-Za-z]+" for all of them)."""
    from backend import auth_routes  # it imports this module

    errors = auth_routes._check_twine_syntax(doc)["errors"]
    wanted = [re.compile(rf"\${n}\b") for n in names]
    return [e for e in errors if any(w.search(e) for w in wanted)]


def _init_value(doc: dict, name: str):
    from backend.twine_graph import _extract_set_value

    scene = _scene(doc, "StoryInit")
    return _extract_set_value(scene.get("text") or "", name) if scene else None


async def _real_story(address, state, story_id):
    """The quest's story, which must still be the template's shape."""
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return None, problems
    missing = [n for n in TEMPLATE_SCENES if _scene(doc, n) is None]
    if missing:
        return doc, [f"{doc.get('name', '')} has no {' or '.join(missing)} scene - it isn't the starter template. "
                     f"{TEMPLATE_HOW}"]
    return doc, []


async def _template_imported(address, state, check, story_id):
    """The story the editor sends is the starter template: StoryInit, Start,
    Retreat and LastResort, and StoryInit sets the story's values."""
    if not story_id:
        return [TEMPLATE_HOW], None, {}
    doc, problems = await _real_story(address, state, story_id)
    if problems:
        return problems, _story_view(doc), {}
    if _init_value(doc, "meta_title") is None:
        return ["StoryInit doesn't set $meta_title - import the starter template again, it holds every value a "
                "story needs."], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _meta_text(address, state, check, story_id):
    """$meta_title, $meta_description and $meta_author say something of the
    writer's own, not the template's, and pass the submit check."""
    doc, problems = await _real_story(address, state, story_id)
    if problems:
        return problems, _story_view(doc), {}
    for name, placeholder in TEMPLATE_VALUES.items():
        value = _init_value(doc, name)
        if isinstance(value, str) and " ".join(value.split()).casefold() == placeholder.casefold():
            return [f"${name} is still the template's \"{placeholder}\" - write your own in StoryInit."], \
                _story_view(doc), {}
    findings = _init_findings(doc, TEMPLATE_VALUES)
    if findings:
        return findings[:SCENE_FINDINGS_SHOWN], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _meta_genres(address, state, check, story_id):
    """$meta_genres lists 1 to 5 genres from the Library's Story Tags, the
    writer's own choice rather than the template's two, and passes the check."""
    doc, problems = await _real_story(address, state, story_id)
    if problems:
        return problems, _story_view(doc), {}
    findings = _init_findings(doc, ["meta_genres", "meta_genre"])
    if findings:
        return findings[:SCENE_FINDINGS_SHOWN], _story_view(doc), {}
    m = _GENRE_LIST.search((_scene(doc, "StoryInit") or {}).get("text") or "")
    listed = re.findall(r"[\"']([^\"']*)[\"']", m.group(1)) if m else []
    if listed == TEMPLATE_GENRES:
        return ["$meta_genres still lists the template's \"adventure\" and \"island\". Pick the genres of your "
                "story from the Library's Story Tags - 1 to 5."], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _quest_marked(address, state, check, story_id):
    """StoryInit says the story is practice: <<set $meta_quest to true>>."""
    doc, problems = await _real_story(address, state, story_id)
    if problems:
        return problems, _story_view(doc), {}
    findings = _init_findings(doc, ["meta_quest"])
    if findings:
        return findings, _story_view(doc), {}
    if _init_value(doc, "meta_quest") != "true":
        return ["StoryInit doesn't mark this story as practice yet. Add a line to it: <<set $meta_quest to true>>"], \
            _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _init_valid(address, state, check, story_id):
    """Every value StoryInit sets passes the submit check, and the story is still marked as practice."""
    doc, problems = await _real_story(address, state, story_id)
    if problems:
        return problems, _story_view(doc), {}
    findings = _init_findings(doc, ["meta_[A-Za-z]+"])
    if findings:
        return findings[:SCENE_FINDINGS_SHOWN], _story_view(doc), {}
    if _init_value(doc, "meta_quest") != "true":
        return ["Keep <<set $meta_quest to true>> in StoryInit while this is a practice story."], \
            _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


# ── Endings (quest 19) ──

RETREAT = "Retreat"
LAST_RESORT = "LastResort"
_ENDING_WORDS = re.compile(r"\$isEnding|\$meta_endings|ending|Retreat|LastResort|lastresort")
ENDING_EXAMPLES = {"success": '<<set $isEnding to "success:found_the_well">>',
                   "failure": '<<set $isEnding to "failure:lost_in_the_storm">>'}


def _ending_findings(doc: dict) -> list:
    """The submit check's problems about endings, Retreat and LastResort, word for word."""
    from backend import auth_routes  # it imports this module

    return [e for e in auth_routes._check_twine_syntax(doc)["errors"] if _ENDING_WORDS.search(e)]


def _reached(texts: dict, root: str) -> set:
    """The scenes reached from `root`, itself included."""
    found, todo = {root}, [root]
    while todo:
        name = todo.pop()
        for target in _ways_on(name, texts.get(name, "")):
            if target in texts and target not in found:
                found.add(target)
                todo.append(target)
    return found


def _endings(doc: dict) -> tuple:
    """(scene -> the $isEnding values it sets, the scene texts, the $meta_endings list or None)."""
    rules = story_rules.check_story(doc.get("passages") or [], doc.get("storyData") or {})
    texts = {p.get("name", ""): p.get("text") or "" for p in doc.get("passages") or []}
    return rules.endings, texts, rules.declared_endings


async def _ending_named(address, state, check, story_id):
    """A dead end of the main story (not the Retreat story, not LastResort) sets
    $isEnding to a named `kind`, "success:found_the_well", and the story check
    finds nothing in that scene."""
    kind = check["ending"]
    doc, problems = await _real_story(address, state, story_id)
    if problems:
        return problems, _story_view(doc), {}
    endings, texts, _ = _endings(doc)
    retreat = _reached(texts, RETREAT) if RETREAT in texts else set()
    plain = None
    for name, values in endings.items():
        if name in retreat or name == LAST_RESORT:
            continue
        for value in values:
            if story_rules.ending_kind(value) != kind:
                continue
            if ":" not in value:
                plain = plain or name
                continue
            if _ways_on(name, texts[name]):
                return [f"{name} ends the story, so it leads nowhere: take its links out - an ending is a dead "
                        "end."], _story_view(doc), {}
            findings = story_rules.check_scene(name, texts[name])
            if findings:
                return _findings_answer(name, findings, ai=False), _story_view(doc), {}
            return [], _story_view(doc), {"story": doc["storyId"]}
    if plain:
        return [f"{plain} ends in a plain \"{kind}\". Give it a name after a colon, so the Wudlands remember which "
                f"{kind} it was: {ENDING_EXAMPLES[kind]}"], _story_view(doc), {}
    return [f"No scene of the main story ends in a named {kind} yet. Write into a scene that leads nowhere: "
            f"{ENDING_EXAMPLES[kind]}"], _story_view(doc), {}


async def _endings_listed(address, state, check, story_id):
    """StoryInit's $meta_endings lists every success and failure a scene sets,
    named ones included, as the submit check wants."""
    doc, problems = await _real_story(address, state, story_id)
    if problems:
        return problems, _story_view(doc), {}
    findings = [f for f in _ending_findings(doc) if "$meta_endings" in f]
    if findings:
        return findings[:SCENE_FINDINGS_SHOWN], _story_view(doc), {}
    endings, _, declared = _endings(doc)
    named = sorted({v for values in endings.values() for v in values if ":" in v
                    and story_rules.ending_kind(v) in story_rules.RECORDED_KINDS})
    if not named or declared is None:
        return ["StoryInit doesn't list your named endings yet: add them to $meta_endings."], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _retreat_story(address, state, check, story_id):
    """Retreat leads on to `count` scenes or more - a small story of running
    away - nothing else leads to it, and its endings are failures, as the
    submit check wants."""
    wanted = check.get("count", 2)
    doc, problems = await _real_story(address, state, story_id)
    if problems:
        return problems, _story_view(doc), {}
    texts = {p.get("name", ""): p.get("text") or "" for p in doc.get("passages") or []}
    ways = [w for w in _ways_on(RETREAT, texts[RETREAT]) if w != RETREAT]
    if len(ways) < wanted:
        return [f"Retreat leads to {len(ways) or 'no'} scene{'' if len(ways) == 1 else 's'} so far. Give the "
                f"running away a choice - {wanted} ways on, like [[Flee into the dunes|Dunes]] [[Hide in the "
                "wreck|Wreck]] - each ending in a failure."], _story_view(doc), {}
    findings = [f for f in _ending_findings(doc) if RETREAT in f or "failure" in f]
    if findings:
        return findings[:SCENE_FINDINGS_SHOWN], _story_view(doc), {}
    for way in ways:
        if way not in texts:
            return [f"Retreat leads to \"{way}\", but there's no scene with that name. Type the link again and the "
                    "editor makes the scene."], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _endings_valid(address, state, check, story_id):
    """Everything the submit check says about endings passes: a success in the
    main story, failures only in the Retreat story, every ending listed,
    LastResort as the platform wants it."""
    doc, problems = await _real_story(address, state, story_id)
    if problems:
        return problems, _story_view(doc), {}
    findings = _ending_findings(doc)
    if findings:
        return findings[:SCENE_FINDINGS_SHOWN], _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


# ── Heroes and the test party (quest 20) ──

TEST_CHARACTERS = "TestCharacters"
# The hero to copy (tutorials.json "testHero", docs/STORY-RULES.md "Test characters"):
# typing one that passes the creation rules by hand is hard (docs/QUEST-AGENDA.md decision 12).
HERO_EXAMPLE = json.dumps(_DATA["testHero"])
_LEGEND_NAMES = "|".join(sorted(story_rules.LEGEND_FIELDS, key=len, reverse=True))
_WHO = r"\$(?:lead|char\[\d\])"
_LEGEND_READ = re.compile(rf"{_WHO}\.(?:{_LEGEND_NAMES})\b")
_LEGEND_CHANGE = re.compile(rf"<<set\s+{_WHO}\.(?:{_LEGEND_NAMES})\s*(?:\+=|-=)")
_FOR_PARTY = re.compile(r"<<for\s+_\w+\s*,\s*_\w+\s+range\s+\$char\s*>>")
PARTY_READS = {
    "char0": ("reads the first hero: their name and their equipment",
              '$char[0].name looks around. <<if $char[0].equipment.includes("rope")>>A rope!<<else>>No rope.<</if>>',
              lambda text: bool(re.search(r"\$char\[0\]\.name\b", text))
              and bool(re.search(r"\$char\[0\]\.equipment\.includes\(", text))),
    "party": ("goes through the whole party and names the leader",
              "<<for _i, _c range $char>>_c.name nods. <</for>>$lead.name leads the way.",
              lambda text: bool(_FOR_PARTY.search(text)) and bool(re.search(r"\$lead\b", text))),
    "legend": ("asks for a Legend value and changes one",
               "<<if $lead.mercy gt 20>>You spare him.<<set $lead.mercy += 2>><<else>>You strike."
               "<<set $lead.cruelty += 2>><</if>>",
               lambda text: any(_LEGEND_READ.search(c) for c in _conditions(text))
               and bool(_LEGEND_CHANGE.search(text))),
}


async def _test_party(address, state, check, story_id):
    """The TestCharacters scene holds `min` to `max` heroes that pass the submit
    check's party check (test_characters.read_party, the StoryInit's
    $meta_maxCharNum included) - with `legend`, a Legend value above 0 - and a
    scene `reads` them as the step teaches, the story check finding nothing in it."""
    doc, problems = await _real_story(address, state, story_id)
    if problems:
        return problems, _story_view(doc), {}
    scene = _scene(doc, TEST_CHARACTERS)
    if scene is None:
        return [f"No {TEST_CHARACTERS} scene yet. Add a scene (+ New), rename it {TEST_CHARACTERS} and paste this "
                f"hero into it: {HERO_EXAMPLE}"], _story_view(doc), {}
    party, problems = test_characters.read_party(scene.get("text") or "", _init_value(doc, "meta_maxCharNum"))
    if problems:
        return problems[:SCENE_FINDINGS_SHOWN], _story_view(doc), {}
    low, high = check["min"], check["max"]
    if not low <= len(party) <= high:
        wanted = f"{low}" if low == high else f"{low} to {high}"
        return [f"{TEST_CHARACTERS} holds {len(party)} hero{'' if len(party) == 1 else 'es'} - this step wants "
                f"{wanted}."], _story_view(doc), {}
    if check.get("legend") and not any(hero.get(name, 0) > 0 for hero in party for name in story_rules.LEGEND_FIELDS):
        return [f"No hero in {TEST_CHARACTERS} has a Legend value yet. Add one to the hero, such as "
                "\"mercy\": 30 - a whole number from 0 to 100."], _story_view(doc), {}
    what, example, test = PARTY_READS[check["reads"]]
    texts = {p.get("name", ""): p.get("text") or "" for p in doc.get("passages") or []
             if p.get("name") not in ("StoryInit", TEST_CHARACTERS)}
    readers = [n for n, t in texts.items() if test(t)]
    if not readers:
        return [f"No scene {what} yet. Write into one: {example}"], _story_view(doc), {}
    findings = _loop_findings(texts, readers[:1])
    if findings:
        return findings, _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


# ── Write once (quest 21): includes, PassageHeader/Footer, widgets ──
# What the server pastes before the check reads a story (story_paste.py,
# docs/STORY-RULES.md "Widgets and includes").

_INCLUDE = re.compile(r"<<include\s+(?:\"([^\"]+)\"|'([^']+)'|\[\[([^\]]+)\]\])\s*>>")
_WIDGET_DEF = re.compile(r"<<widget\s+[\"']([A-Za-z][\w-]*)[\"']\s*>>(.*?)<</widget>>", re.S)
_WRITTEN_ARG = re.compile(r"\s+(?:-?\d+(?:\.\d+)?|\"[^\"]*\"|'[^']*'|true|false)(?=\s|>>)")
INCLUDE_EXAMPLE = '<<include "Party">>'
WIDGET_EXAMPLE = '<<widget "hurt">>You lose _args[0] torches.<</widget>>'
FRAMES = ("PassageHeader", "PassageFooter")


def _pasted(doc: dict):
    from backend import story_paste

    return story_paste.paste_story(doc.get("passages") or [], (doc.get("storyData") or {}).get("startPassage", ""))


def _paste_problems(pasted) -> list:
    """What the paste step couldn't paste, word for word: such a story waits."""
    shown = [f"{scene}{f', line {line}' if line else ''}: {message}" if scene else message
             for scene, line, _kind, message in pasted.findings]
    if not shown:
        return []
    return (["The server couldn't paste everything in - such a story waits:"] + shown[:SCENE_FINDINGS_SHOWN])


def _pasted_findings(pasted, names) -> list:
    """check_scene on the calling scenes as the check reads them: with everything pasted in."""
    texts = {p.get("name", ""): p.get("text") or "" for p in pasted.passages}
    return _loop_findings(texts, [n for n in names if n in texts])


def _plain_scenes(doc: dict) -> dict:
    """The story's scenes a player sees, by name: no StoryInit, test party, widget scenes or frames."""
    return {
        p.get("name", ""): p.get("text") or "" for p in doc.get("passages") or []
        if p.get("name") not in ("StoryInit", TEST_CHARACTERS, *FRAMES)
        and not any(str(t).lower() == "widget" for t in p.get("tags") or [])
    }


async def _include_used(address, state, check, story_id):
    """A scene with text that nothing leads to is pulled into `count` scenes
    with <<include>>; the story pastes cleanly and the scenes pass the check."""
    doc, problems = await _real_story(address, state, story_id)
    if problems:
        return problems, _story_view(doc), {}
    count = check["count"]
    callers: dict = {}
    for name, text in _plain_scenes(doc).items():
        for m in _INCLUDE.finditer(text):
            callers.setdefault(next(g for g in m.groups() if g), set()).add(name)
    if not callers:
        return [f"No scene pulls another in yet. Write a scene with a few lines (say Party), then put "
                f"{INCLUDE_EXAMPLE} into {count} other scenes."], _story_view(doc), {}
    part, users = max(callers.items(), key=lambda c: len(c[1]))
    scene = _scene(doc, part)
    if scene is None:
        return [f"{', '.join(sorted(users))} pull{'s' if len(users) == 1 else ''} in {part}, but no scene is "
                f"called {part}."], _story_view(doc), {}
    if not (scene.get("text") or "").strip():
        return [f"{part} is empty - give it a few lines to show where it is pulled in."], _story_view(doc), {}
    if len(users) < count:
        return [f"{part} is pulled into {len(users)} scene{'' if len(users) == 1 else 's'} - put "
                f"<<include \"{part}\">> into {count} scenes."], _story_view(doc), {}
    pasted = _pasted(doc)
    problems = _paste_problems(pasted)
    if problems:
        return problems, _story_view(doc), {}
    if any(p.get("name") == part for p in pasted.passages):
        return [f"A link leads to {part}, so it is a scene of its own, not a part: it would need a way on and "
                f"an ending. Take the link to it away - {part} is only pulled in."], _story_view(doc), {}
    findings = _pasted_findings(pasted, sorted(users))
    if findings:
        return findings, _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _frame_used(address, state, check, story_id):
    """PassageHeader or PassageFooter holds text and no way on, and the story pastes cleanly."""
    doc, problems = await _real_story(address, state, story_id)
    if problems:
        return problems, _story_view(doc), {}
    frames = [(n, (_scene(doc, n) or {}).get("text") or "") for n in FRAMES if _scene(doc, n) is not None]
    written = [(n, t) for n, t in frames if t.strip()]
    if not written:
        return ["No PassageHeader or PassageFooter with text yet. Add a scene (+ New), rename it PassageFooter "
                "and write a line into it, such as: The wind howls over the moor."], _story_view(doc), {}
    for name, text in written:
        if _ways_on(name, text):
            return [f"{name} leads on - a way on from every scene, your endings too, which must be dead ends. "
                    f"Keep links out of {name}."], _story_view(doc), {}
    problems = _paste_problems(_pasted(doc))
    if problems:
        return problems, _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _widget_call(address, state, check, story_id):
    """A scene tagged widget defines a widget that uses _args[0]; `count` scenes
    call it with a written-out argument; the story pastes cleanly and the
    calling scenes pass the check with the widget pasted in."""
    doc, problems = await _real_story(address, state, story_id)
    if problems:
        return problems, _story_view(doc), {}
    count = check["count"]
    widgets = {}
    for p in doc.get("passages") or []:
        if any(str(t).lower() == "widget" for t in p.get("tags") or []):
            widgets.update({m.group(1): m.group(2) for m in _WIDGET_DEF.finditer(p.get("text") or "")})
    if not widgets:
        return ["No widget yet. Add a scene (+ New), give it the tag widget (+ Tag) and define one in it: "
                f"{WIDGET_EXAMPLE}"], _story_view(doc), {}
    with_arg = {n: body for n, body in widgets.items() if "_args[0]" in body}
    if not with_arg:
        return [f"{', '.join(f'<<{n}>>' for n in sorted(widgets))} use{'s' if len(widgets) == 1 else ''} no argument. Let the widget "
                f"show or use _args[0], like {WIDGET_EXAMPLE}"], _story_view(doc), {}
    scenes = _plain_scenes(doc)
    calls = {n: {s for s, t in scenes.items() if re.search(rf"<<{re.escape(n)}\b", t)} for n in with_arg}
    written = {n: {s for s in users if re.search(rf"<<{re.escape(n)}{_WRITTEN_ARG.pattern}", scenes[s])}
               for n, users in calls.items()}
    name = max(with_arg, key=lambda n: (len(written[n]), len(calls[n])))
    if len(written[name]) < count:
        bare = sorted(calls[name] - written[name])
        hint = (f" {', '.join(bare)} call{'s' if len(bare) == 1 else ''} it without a written-out argument "
                f"(a number, \"quoted text\", true or false)." if bare else "")
        return [f"<<{name}>> is called with an argument in {len(written[name])} scene"
                f"{'' if len(written[name]) == 1 else 's'} - call it in {count}, like <<{name} 2>>.{hint}"], \
            _story_view(doc), {}
    pasted = _pasted(doc)
    problems = _paste_problems(pasted)
    if problems:
        return problems, _story_view(doc), {}
    findings = _pasted_findings(pasted, sorted(written[name]))
    if findings:
        return findings, _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


# ── The full check (quest 22) ──

async def _full_check(address, state, story_id):
    """The quest's story and the submit check's answer on it (the Quest check
    without a step: text and images, not the account's rules)."""
    from backend import auth_routes  # it imports this module

    doc, problems = await _real_story(address, state, story_id)
    if problems:
        return doc, None, problems
    result = auth_routes._check_twine_syntax(doc)
    errors = list(result["errors"])
    if not errors:
        try:
            errors = await asyncio.to_thread(
                auth_routes._missing_image_problems, address, doc["storyId"],
                auth_routes._without_test_characters(doc.get("passages") or []), twine_images.STAGE_CREATE)
        except Exception:
            return doc, None, [IMAGES_UNREADABLE]
    if errors:
        shown = errors[:SCENE_FINDINGS_SHOWN] + ([f"... and {len(errors) - SCENE_FINDINGS_SHOWN} more"]
                                                  if len(errors) > SCENE_FINDINGS_SHOWN else [])
        return doc, result, ["The submit check refuses:"] + shown
    if _init_value(doc, "meta_quest") != "true":
        return doc, result, ["Keep <<set $meta_quest to true>> in StoryInit while this is a practice story."]
    return doc, result, []


async def _nothing_refused(address, state, check, story_id):
    doc, _, problems = await _full_check(address, state, story_id)
    if problems:
        return problems, _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


async def _nothing_waits(address, state, check, story_id):
    doc, result, problems = await _full_check(address, state, story_id)
    if problems:
        return problems, _story_view(doc), {}
    holding = [story_rules.finding_text(w) for w in result["findings"] if w["kind"] in story_rules.HOLDING_KINDS]
    if holding:
        shown = holding[:SCENE_FINDINGS_SHOWN] + ([f"... and {len(holding) - SCENE_FINDINGS_SHOWN} more"]
                                                  if len(holding) > SCENE_FINDINGS_SHOWN else [])
        return ["The story would wait for these - write them the way the rules read, or take them out:"] + shown, \
            _story_view(doc), {}
    return [], _story_view(doc), {"story": doc["storyId"]}


# ── Key to wallet (quest 23) ──

WALLET_HOW = ("Open Keep your heroes (Guide), put your key's 12 words into a wallet, log out, log in with the "
              "wallet and press Finish again.")


async def _key_only(address: str) -> bool:
    """A key account no wallet has signed in for."""
    from backend import key_accounts

    return await key_accounts.has_no_wallet(address)


async def _wallet_linked(address, state, check, story_id):
    """A wallet has signed in for this account: at once for a wallet player."""
    if await _key_only(address):
        return [f"No wallet has signed in for this account yet - it came in with a free login. {WALLET_HOW}"], None, {}
    return [], None, {}


CHECKS = {
    "told": _told,
    "login": _login,
    "newStory": _new_story,
    "openStory": _open_story,
    "sceneNamed": _scene_named,
    "linksFrom": _links_from,
    "sceneAccepted": _scene_accepted,
    "importedScenes": _imported_scenes,
    "sceneText": _scene_text,
    "linkForms": _link_forms,
    "sceneTagged": _scene_tagged,
    "sceneSize": _scene_size,
    "renamed": _renamed,
    "fanOut": _fan_out,
    "sceneClean": _scene_clean,
    "clickSets": _click_sets,
    "valueShown": _value_shown,
    "inRow": _in_row,
    "startAt": _start_at,
    "deleted": _deleted,
    "mergeFrom": _merge_from,
    "mergeWithMemory": _merge_with_memory,
    "rememberStory": _remember_story,
    "sameStory": _same_story,
    "reimported": _reimported,
    "imageUploaded": _image_uploaded,
    "pictureShown": _picture_shown,
    "cardShows": _card_shows,
    "pictureLink": _picture_link,
    "coverSet": _cover_set,
    "hotspots": _hotspots,
    "ownLook": _own_look,
    "sideBySide": _side_by_side,
    "noBrokenLinks": _no_broken_links,
    "noScript": _no_script,
    "fontSize": _font_size,
    "gutterZero": _gutter_zero,
    "ownInset": _own_inset,
    "fancyCss": _fancy_css,
    "latticeFrom": _lattice_from,
    "latticeMemory": _lattice_memory,
    "loopFrom": _loop_from,
    "loopCounter": _loop_counter,
    "diceRoll": _dice_roll,
    "clickRoll": _click_roll,
    "randomJump": _random_jump,
    "dangerGrows": _danger_grows,
    "choiceInputs": _choice_inputs,
    "pickRead": _pick_read,
    "duplicated": _duplicated,
    "versionChanged": _version_changed,
    "storyTagged": _story_tagged,
    "templateImported": _template_imported,
    "metaText": _meta_text,
    "metaGenres": _meta_genres,
    "questMarked": _quest_marked,
    "initValid": _init_valid,
    "endingNamed": _ending_named,
    "endingsListed": _endings_listed,
    "retreatStory": _retreat_story,
    "endingsValid": _endings_valid,
    "testParty": _test_party,
    "includeUsed": _include_used,
    "frameUsed": _frame_used,
    "widgetCall": _widget_call,
    "nothingRefused": _nothing_refused,
    "nothingWaits": _nothing_waits,
    "walletLinked": _wallet_linked,
}

for _a_set, _one, _place in _TUTORIALS.values():
    for _s in _one["steps"]:
        if _s["check"]["kind"] not in CHECKS:
            raise ValueError(f"tutorials.json: unknown check {_s['check']['kind']!r} in {_one['id']}/{_s['id']}")


# ── Progress ───────────────────────────────────────────────────────────────

def _next_open(tutorial: dict, state: dict) -> Optional[dict]:
    done = state.get("steps") or {}
    return next((s for s in tutorial["steps"] if s["id"] not in done), None)


def _blocking_tutorial(tutorial_id: str, tutorials: dict) -> Optional[dict]:
    """The earlier tutorial still to finish, if any: the quests go in order
    across the sets too (Quest 9, the first of Storyteller, after Quest 8)."""
    for earlier in _ORDER[:next(i for i, t in enumerate(_ORDER) if t["id"] == tutorial_id)]:
        if not (tutorials.get(earlier["id"]) or {}).get("finishedAt"):
            return earlier
    return None


def _public(doc: Optional[dict]) -> dict:
    tutorials = (doc or {}).get("tutorials") or {}
    return {
        "tutorials": {
            tid: {
                "steps": dict(t.get("steps") or {}),
                "seen": dict(t.get("seen") or {}),
                "finishedAt": t.get("finishedAt"),
                "star": bool(t.get("starAt")),
                "claimedBy": t.get("claimedBy"),
            }
            for tid, t in tutorials.items() if tid in _TUTORIALS
        }
    }


async def progress(address: str) -> dict:
    """What the player has done: per tutorial the steps earned (with when),
    what the story steps saw, and when it was finished."""
    return _public(await get_database().tutorial_progress.find_one({"_id": address}))


@transactional
async def attempt(address: str, tutorial_id: str, step_id: str, story_id: Optional[str] = None) -> dict:
    """Check a step for the player and earn it if it is their next open one.
    Raises UnknownTutorial for a tutorial or step that doesn't exist."""
    the_set, tutorial, _ = _tutorial(tutorial_id)
    step = _step(tutorial, step_id)
    db = get_database()
    doc = await db.tutorial_progress.find_one({"_id": address}) or {}
    tutorials = doc.get("tutorials") or {}
    state = tutorials.get(tutorial_id) or {}
    done = step_id in (state.get("steps") or {})
    result = {
        "tutorial": tutorial_id, "step": step_id, "passed": False, "credited": False, "done": done,
        "problems": [], "story": None, "finished": False, "star": False,
    }

    if not done:
        blocking = _blocking_tutorial(tutorial_id, tutorials)
        if blocking is not None:
            result["problems"] = [f"Finish \"{blocking['title']}\" first - the quests go in order."]
            result["progress"] = _public(doc)
            return result
        if the_set.get("walletNeeded") and await _key_only(address):
            result["problems"] = [f"\"{the_set['title']}\" needs a wallet - this account came in with a free login. "
                                  f"{WALLET_HOW}"]
            result["progress"] = _public(doc)
            return result
        next_step = _next_open(tutorial, state)
        if next_step is not None and next_step["id"] != step_id:
            result["problems"] = [f"Finish \"{next_step['title']}\" first - the steps go in order."]
            result["progress"] = _public(doc)
            return result

    problems, story, keep = await CHECKS[step["check"]["kind"]](address, state, step["check"], story_id)
    result.update(passed=not problems, problems=problems, story=story)
    if problems or done:
        result["progress"] = _public(doc)
        return result

    now = _now()
    base = f"tutorials.{tutorial_id}"
    update = {"address": address, f"{base}.steps.{step_id}": now}
    if "story" in keep:
        update[f"{base}.story"] = keep["story"]
    if story is not None:
        update[f"{base}.seen.{step_id}"] = story
    finished = _next_open(tutorial, {"steps": {**(state.get("steps") or {}), step_id: now}}) is None
    if finished:
        # The star is earned now but reaches the sky only when a hero claims it
        # (claim_open_stars), so a waiting one lights no figure and can't be lost to a grey set.
        update[f"{base}.finishedAt"] = now
        update[f"{base}.starAt"] = now
        result.update(finished=True, star=True)
    await db.tutorial_progress.update_one({"_id": address}, {"$set": update}, upsert=True)
    result["credited"] = True
    result["progress"] = _public(await db.tutorial_progress.find_one({"_id": address}))
    return result


class TutorialFinished(ValueError):
    """A finished tutorial can't be started over."""


async def reset(address: str, tutorial_id: str) -> dict:
    """Start a tutorial over: forget its earned steps, the story it remembered and what its
    steps saw - the one exception to "a step once earned is never taken back", and only the
    player's own choice (Quest 2's Reset button). Only before the tutorial is finished: steps
    earn nothing until the last one, so nothing of value is lost, while a finished quest keeps
    its record and its star (finishing again would record the star twice). Quest 2 needs it:
    a player who lost the exported story could otherwise never pass Import Over It.
    Raises UnknownTutorial / TutorialFinished. One document, one conditional write."""
    _tutorial(tutorial_id)
    db = get_database()
    base = f"tutorials.{tutorial_id}"
    result = await db.tutorial_progress.update_one(
        {"_id": address, f"{base}.finishedAt": None},
        {"$unset": {f"{base}.steps": "", f"{base}.seen": "", f"{base}.story": ""}},
    )
    doc = await db.tutorial_progress.find_one({"_id": address})
    if not result.modified_count and (((doc or {}).get("tutorials") or {}).get(tutorial_id) or {}).get("finishedAt"):
        raise TutorialFinished("This quest is finished - it can't be started over.")
    return _public(doc)


class HeroCannotClaim(LookupError):
    """No such hero of the player's, or one who has died."""


@transactional
async def claim_open_stars(address: str, character_id: str) -> dict:
    """Give every waiting quest star (finished, not yet claimed) to one of the player's
    heroes: placed in the sky now as a success of that hero's, here `claimedBy`. All at
    once; nothing waiting is no error (an empty `claimed`). A key account no wallet has signed
    in for gives at most `key_accounts.QUEST_STARS_WITHOUT_WALLET` (16) quest stars in all,
    oldest quest first; the rest keep waiting (`left`) until a wallet signs in - none lost.
    Raises HeroCannotClaim for a hero that isn't the player's, or is dead."""
    from backend import key_accounts

    db = get_database()
    hero = await db.characters.find_one({"address": address, "id": character_id}, {"vitalStatus": 1})
    if hero is None:
        raise HeroCannotClaim("No such hero")
    if not is_alive(hero.get("vitalStatus")):
        raise HeroCannotClaim("A hero who has died can't take the stars")
    doc = await db.tutorial_progress.find_one({"_id": address}) or {}
    done = doc.get("tutorials") or {}
    order = [t["id"] for t in _ORDER]
    waiting = sorted(
        (tid for tid, t in done.items() if tid in _TUTORIALS and t.get("starAt") and not t.get("claimedBy")),
        key=order.index,
    )
    left = 0
    if waiting and await key_accounts.has_no_wallet(address):
        given = sum(1 for tid, t in done.items() if tid in _TUTORIALS and t.get("claimedBy"))
        room = max(0, key_accounts.QUEST_STARS_WITHOUT_WALLET - given)
        waiting, left = waiting[:room], len(waiting) - min(room, len(waiting))
    now = _now()
    for tid in waiting:
        _, tutorial, _ = _TUTORIALS[tid]
        await sky.record(address, star_story_id(tid), tutorial["starTitle"], STORY_GENRES, {character_id: "success"}, now)
    if waiting:
        await db.tutorial_progress.update_one(
            {"_id": address},
            {"$set": {
                **{f"tutorials.{tid}.claimedBy": character_id for tid in waiting},
                **{f"tutorials.{tid}.claimedAt": now for tid in waiting},
            }},
        )
    return {"claimed": waiting, "left": left, "characterId": character_id,
            "progress": _public(await db.tutorial_progress.find_one({"_id": address}))}
