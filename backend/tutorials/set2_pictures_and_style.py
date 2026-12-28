"""Set 2, Storyteller, first half (Quests 9-12, the page's storyteller.tsx):
pictures, clickable pictures, the Story tab (stylesheet, Details), text and width."""

import asyncio
import re
from typing import Optional

from backend import story_rules, submission, twine_images
from backend.tutorials.common import (
    IMAGES_UNREADABLE,
    NO_WAY_BACK_TO_START,
    START_SCENE,
    TWINE_SIZES,
    _findings_answer,
    _scene,
    _story_view,
    _tutorial_story,
    _ways_on,
)

# ── Pictures (quest 9) ──

# [img[file]] and a picture as a link, [img[file][Scene]], as SugarCube reads
# them (submission._IMG_MACRO_RE, plus the link part); `title|file` names the file last.
_PICTURE = re.compile(r"\[[<>]?img\[([^\[\]]+?)\](?:\[([^\[\]]*)\])?\]", re.IGNORECASE)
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

    problems = submission._image_rule_errors([{"name": name, "text": text}])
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
    the story's cover (submission._story_cover, the submit check's rule)."""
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

# <<area x y width height [[link]] "class">> as the editor's hotspot editor writes it, the
# class optional (twinejs-integrated src/util/hotspots.ts AREA_RE); the areas lie on the
# scene's first picture.
_AREA = re.compile(r"<<area\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+\[\[([^\]]*)\]\]"
                   r"(?:\s+(?:\"([^\"]*)\"|'([^']*)'))?\s*>>")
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

    return (story_rules.stylesheet_errors("Story Stylesheet", css)
            + submission._image_rule_errors([{"name": "Story Stylesheet", "text": css}]))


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


# An area with a class of its own, styled in the Story Stylesheet (Glowing Areas, 2026-12-28).
AREA_GLOW_EXAMPLE = '<<area 0.10 0.20 0.30 0.40 [[Courtyard]] "glow">>'
AREA_GLOW_CSS = ".glow { border-radius: 6px; box-shadow: 0 0 8px 2px rgba(255, 225, 150, 0.35); }"


async def _styled_area(address, state, check, story_id):
    """A scene's <<area>> carries a class of its own that the Story Stylesheet
    styles, and the checks accept scene and stylesheet."""
    doc, images, problems = await _picture_story(address, state, story_id)
    if problems:
        return problems, doc and _story_view(doc), {}
    css = _CSS_COMMENT.sub("", _stylesheet(doc))
    with_areas = None  # the first scene with areas, with a class or without
    classed = None  # the first area's class
    for passage in doc.get("passages") or []:
        text = passage.get("text") or ""
        for m in _AREA.finditer(text):
            with_areas = with_areas or passage
            name = m.group(6) or m.group(7)
            if not name:
                continue
            classed = classed or name
            if re.search(r"\." + re.escape(name) + r"(?![\w-])", css):
                scene = passage.get("name", "")
                problems = _picture_problems(scene, text, images) + _stylesheet_problems(_stylesheet(doc))
                if problems:
                    return problems, _story_view(doc), {}
                findings = story_rules.check_scene(scene, text)
                if findings:
                    return _findings_answer(scene, findings, ai=False), _story_view(doc), {}
                return [], _story_view(doc), {"story": doc["storyId"]}
    if with_areas is None:
        return ["No scene has a clickable area yet. Show a picture on its own at the top of a scene, click "
                "Hotspot and drag a box on it, as in Quest 10."], _story_view(doc), {}
    if classed is None:
        return [f"The areas in {with_areas.get('name', '')} have no class yet. In the Hotspot window, type glow "
                f"into the class field beside one: the editor writes {AREA_GLOW_EXAMPLE}"], _story_view(doc), {}
    return [f"The Story Stylesheet has no rule for .{classed} yet, so the area stays invisible. Add: "
            f"{AREA_GLOW_CSS.replace('.glow', '.' + classed)}"], _story_view(doc), {}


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


# A fold-out that gives way to its text, the Wudlands' <<linkreplace>> (Reveal on a Click, 2026-12-28).
_DETAILS = re.compile(r"<details\b([^>]*)>(.*?)</details\s*>", re.I | re.S)
_SUMMARY = re.compile(r"<summary\b[^>]*>(.*?)</summary\s*>(.*)", re.I | re.S)
_CLASS_ATTRIBUTE = re.compile(r"class\s*=\s*\"([\w\s-]+)\"", re.I)
_TAG = re.compile(r"<[^>]*>")
REVEAL_EXAMPLE = '<details class="reveal"><summary>Examine the altar</summary>Old blood has dried in its grooves.</details>'
REVEAL_CSS = (".reveal summary { list-style: none; color: #68d; cursor: pointer; } "
              ".reveal summary::-webkit-details-marker { display: none; } .reveal[open] summary { display: none; }")


async def _reveal_text(address, state, check, story_id):
    """A scene holds a fold-out with a class of its own, words to click in its
    <summary> and text after it; the Story Stylesheet has a rule for the class,
    and the checks accept scene and stylesheet."""
    def test(doc, css):
        first = None  # what the first fold-out still lacks
        for passage in doc.get("passages") or []:
            text = passage.get("text") or ""
            for m in _DETAILS.finditer(text):
                attribute = _CLASS_ATTRIBUTE.search(m.group(1))
                classes = attribute.group(1).split() if attribute else []
                summary = _SUMMARY.search(m.group(2))
                words = _TAG.sub("", summary.group(1)).strip() if summary else ""
                shown = _TAG.sub("", summary.group(2)).strip() if summary else ""
                if not classes:
                    problem = ('Give the fold-out a class of your own, such as <details class="reveal">, so the '
                               "Story Stylesheet can make it a link.")
                elif not words:
                    problem = "Start the fold-out with the words to click: <summary>Examine the altar</summary>."
                elif not shown:
                    problem = "Write the text it reveals after </summary>, before </details>."
                elif not any(_names_class(sel, set(classes)) for sel, _body in _css_rules(css)):
                    problem = (f"The Story Stylesheet has no rule for .{classes[0]} yet, so players see a fold-out "
                               f"with a triangle. Add: {REVEAL_CSS.replace('.reveal', '.' + classes[0])}")
                else:
                    name = passage.get("name", "")
                    findings = story_rules.check_scene(name, text)
                    return _findings_answer(name, findings, ai=False) if findings else []
                first = first or problem
        return [first or f"No scene reveals text on a click yet. Write in a scene: {REVEAL_EXAMPLE}"]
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


# The checks of this set by their name in data/tutorials.json.
CHECKS = {
    "imageUploaded": _image_uploaded,
    "pictureShown": _picture_shown,
    "cardShows": _card_shows,
    "pictureLink": _picture_link,
    "coverSet": _cover_set,
    "hotspots": _hotspots,
    "ownLook": _own_look,
    "sideBySide": _side_by_side,
    "styledArea": _styled_area,
    "noBrokenLinks": _no_broken_links,
    "noScript": _no_script,
    "fontSize": _font_size,
    "gutterZero": _gutter_zero,
    "ownInset": _own_inset,
    "revealText": _reveal_text,
    "fancyCss": _fancy_css,
}
