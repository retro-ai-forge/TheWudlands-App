"""Set 2, Storyteller, second half (Quests 13-16, the page's storyteller.tsx):
both ways, round and round, dice and danger, pick and choose."""

import re

from backend import story_rules
from backend.tutorials.common import (
    NO_WAY_BACK_TO_START,
    SCENE_FINDINGS_SHOWN,
    START_SCENE,
    _conditions,
    _loop_findings,
    _reads,
    _scene,
    _sets_of,
    _story_view,
    _tutorial_story,
    _ways_on,
)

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


# The checks of this set by their name in data/tutorials.json.
CHECKS = {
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
}
