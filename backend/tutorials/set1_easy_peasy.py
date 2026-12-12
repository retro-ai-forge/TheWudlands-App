"""Set 1, Easy Peasy (Quests 1-8, the page's easyPeasy.tsx): the editor, import
and export, finding help, the scene window, choices, values, the map, merging."""

import re
from typing import Optional

from backend import story_rules
from backend.tutorials.common import (
    NO_WAY_BACK_TO_START,
    OPEN_IN_EDITOR,
    SCENE_FINDINGS_SHOWN,
    START_SCENE,
    TWINE_SIZES,
    _findings_answer,
    _is_default_name,
    _newest_named_story,
    _reads,
    _scene,
    _sets_of,
    _story,
    _story_view,
    _tutorial_story,
    _ways_on,
    _with_scenes,
)
from backend.twine_graph import passage_links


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


async def _open_story(address, state, check, story_id):
    """Opened: the editor's Tutorial check works only inside a story, and sends its id."""
    if not story_id:
        return ["Double-click your story in the editor's library to open it, then press Quest check "
                "at the top of the editor."], None, {}
    doc, problems = await _tutorial_story(address, state, story_id)
    if problems:
        return problems, None, {}
    return [], _story_view(doc), {"story": doc["storyId"]}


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
        return ["Nothing on the way remembers which way was taken. Set a value in each choice's scene, "
                "such as <<set $way to \"river\">>."], _story_view(doc), {}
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


# The checks of this set by their name in data/tutorials.json.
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
}
