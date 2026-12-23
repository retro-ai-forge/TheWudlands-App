"""Set 3, Ready for Wudlands (Quests 17-23, the page's readyForWudlands.tsx): a new
version, a real story, endings, the test party, write once, the full check, key
to wallet - read with the submit check's own words."""

import asyncio
import json
import re
from typing import Optional

from backend import story_rules, submission, test_characters, twine_images
from backend.db import get_database
from backend.tutorials.common import (
    _DATA,
    IMAGES_UNREADABLE,
    SCENE_FINDINGS_SHOWN,
    _conditions,
    _findings_answer,
    _loop_findings,
    _scene,
    _story_view,
    _tutorial_story,
    _ways_on,
)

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

    errors = submission._check_twine_syntax(doc)["errors"]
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
    """$meta_genres lists 1 to 5 genres from the Story Tags on the Create page, the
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
                "story from the Story Tags on the Create page - 1 to 5."], _story_view(doc), {}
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

    return [e for e in submission._check_twine_syntax(doc)["errors"] if _ENDING_WORDS.search(e)]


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
# typing one that passes the creation rules by hand is hard (docs/QUESTS.md decision 9).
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

    doc, problems = await _real_story(address, state, story_id)
    if problems:
        return doc, None, problems
    result = submission._check_twine_syntax(doc)
    errors = list(result["errors"])
    if not errors:
        try:
            errors = await asyncio.to_thread(
                submission._missing_image_problems, address, doc["storyId"],
                submission._without_test_characters(doc.get("passages") or []), twine_images.STAGE_CREATE)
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


# The checks of this set by their name in data/tutorials.json.
CHECKS = {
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
