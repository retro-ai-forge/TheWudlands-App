"""The stylesheet rules and the whole story: the format, every scene, the Story
JavaScript, the Legend points (check_story)."""

from __future__ import annotations

import re
from typing import Optional

from backend.story_rules.scene import _Scene
from backend.story_rules.vocabulary import (
    _CODE,
    _SYSTEM_MEMBER_RE,
    _SYSTEM_WORD_RE,
    _WEB_ADDRESS,
    BLOCK,
    CHECK_GENRES,
    CODE,
    FORMAT_NAME,
    FORMAT_VERSION,
    HOLDING_KINDS,
    LEGEND_PAIRS_MAX,
    LEGEND_POINTS_MAX,
    REFUSED_MEDIA_TAGS,
    REFUSED_PASSAGES,
    REFUSED_TAGS,
    UNSUPPORTED,
    StoryCheck,
    _system_word,
    finding,
    pair_key,
)
from backend.twine_graph import LAST_RESORT_PASSAGE, TEST_CHARACTERS_PASSAGE, passage_links

# ── Stylesheet ───────────────────────────────────────────────────────────────

# The parts of the page that are the platform's (docs/STORY-RULES.md
# "Stylesheet"): never styled by a story. The scene itself (.passage,
# #passages, #story) may be styled - a text inset, say: the platform's buttons
# are drawn outside the sealed frame the scene is shown in, where story CSS
# can't reach (ARCHITECTURE.md "What the player receives").
PLATFORM_CSS = (
    "this is the platform's part of the page (the clickable image areas .wud-..., the error box "
    ".error-view, SugarCube's side bar #ui-..., or a selector by data-passage, data-tags, class or id) - "
    "style your own classes, or .passage for the whole scene"
)

# url(...) and @import are reported by submission._image_rule_errors.
_CSS_REFUSED = (
    (re.compile(r"@font-face", re.I), "@font-face loads fonts from outside the story"),
    (re.compile(r"@namespace|@document", re.I), "this @ rule isn't accepted"),
    (re.compile(r"expression\s*\(", re.I), f"expression(...) {_CODE}"),
    (re.compile(r"behavior\s*:", re.I), f"behavior {_CODE}"),
    (re.compile(r"-moz-binding", re.I), f"-moz-binding {_CODE}"),
    (re.compile(r"javascript\s*:", re.I), f"javascript: {_CODE}"),
    (re.compile(r"(?:image-set|\bimage|cross-fade|\belement)\s*\(", re.I),
     "image-set(), image(), cross-fade() and element() could load a picture from outside the story"),
    (re.compile(r"\\"), "backslash escapes aren't accepted - write the character itself"),
    (re.compile(r"<"), "< isn't accepted in a stylesheet"),
    # The platform's own rules come after the story's with !important (the
    # editor's wudlands-runtime.ts). A story's !important with an id selector
    # (#passages img) would beat them, so none at all (decided 2026-12-27): the
    # platform's defaults come first, without !important, and give way to a rule
    # at least as specific (.row img, not img, beats .passage img).
    # CSS allows spaces and comments between ! and important.
    (re.compile(r"!(?:\s|/\*.*?\*/)*important", re.I | re.S),
     "!important isn't accepted, so the platform's own rules always win - a selector at least as "
     "specific as the default beats it without, such as .passage img or .row img instead of img"),
    # The platform's parts of the page: a story can't hide or move the
    # clickable image areas, the error box or SugarCube's side bar, nor reach
    # them by attribute ([class*=wud]).
    (re.compile(
        r"#ui-[\w-]*|\.wud-[\w-]*|\.error-view(?![\w-])"
        r"|\[\s*data-(?:passage|tags)\b|\[\s*(?:class|id)\b",
        re.I,
    ), PLATFORM_CSS),
)


def stylesheet_errors(label: str, css: str) -> list:
    """What a stylesheet may not hold (docs/STORY-RULES.md "Stylesheet")."""
    errors = []
    for pattern, message in _CSS_REFUSED:
        m = pattern.search(css or "")
        if m:
            line = css.count("\n", 0, m.start()) + 1
            errors.append(f"{label}, line {line}: {message}")
    return errors


# ── The whole story ──────────────────────────────────────────────────────────


def format_error(story_data: dict) -> Optional[str]:
    name = (story_data or {}).get("storyFormat") or ""
    version = (story_data or {}).get("storyFormatVersion") or ""
    if name == FORMAT_NAME and version == FORMAT_VERSION:
        return None
    shown = f"{name} {version}".strip() or "unknown"
    return (
        f"Story format is '{shown}' - only {FORMAT_NAME} {FORMAT_VERSION} is accepted "
        "(choose it under Story > Details)"
    )


def macro_exits(name: str, text: str) -> list:
    """The scenes a scene's commands can lead to besides its [[links]] and
    image links: a button's quoted destination (<<button "Go" "Cave">>),
    <<goto>> between a button's or link's tags, and every scene a random
    jump can reach. Read the way check_scene reads the scene; a refused
    command adds nothing, and visited("X") only reads. Used for the
    structure rules on submit and for the step graph
    (twine_graph.build_story_graph), so both know every way on."""
    return scene_outline(name, text)[0]


def scene_outline(name: str, text: str) -> tuple:
    """(ways on, endings, checks, loots) of one scene as the check reads it:
    the scenes its commands lead to (see macro_exits), the $isEnding values it
    sets, in order, its skill checks (_Scene.checks, without their line) and
    each place and level of loot it can give, once.
    One reading for the step graph (twine_graph.build_story_graph)."""
    scene = _Scene(name, text)
    scene.check()
    exits: list = []
    for destination, leads in scene.destinations:
        if leads and destination not in exits:
            exits.append(destination)
    checks = [{k: v for k, v in check.items() if k != "line"} for check in scene.checks]
    loots: list = []
    for loot in scene.loots:
        given = {"place": loot["place"], "level": loot["level"]}
        if given not in loots:
            loots.append(given)
    return exits, list(scene.endings), checks, loots


def check_scene(name: str, text: str) -> list:
    """The refusals for one scene's text on its own (names of other scenes,
    the Legend focus and the structure rules aren't checked here)."""
    scene = _Scene(name, text)
    scene.check()
    return scene.messages()


# What a refused scene tag weighs: code or CSS in the wrong place and media
# scenes (their text is a file, maybe from outside) are refused; a widget scene
# isn't played yet; an init scene runs as code when the story starts.
_TAG_KINDS = {"script": BLOCK, "stylesheet": BLOCK, "init": CODE, "widget": UNSUPPORTED}


def _tag_kind(tag: str) -> str:
    return _TAG_KINDS.get(tag.lower(), BLOCK)


_SCRIPT_URL_RE = re.compile(r"\b(?:https?|wss?|ftp|file):\/\/", re.IGNORECASE)


def _blank_js(js: str, strings: bool) -> str:
    """The Story JavaScript with its comments (and, with `strings`, its quoted
    strings) blanked out, keeping every position and line break. Template
    strings stay: they can hold code. A rough reading, enough for the names
    script_blocks looks for."""
    out = list(js)
    i, n = 0, len(js)

    def blank(a: int, b: int) -> None:
        for k in range(a, b):
            if out[k] != "\n":
                out[k] = " "

    while i < n:
        if js.startswith("//", i):
            j = js.find("\n", i)
            j = n if j < 0 else j
            blank(i, j)
            i = j
            continue
        if js.startswith("/*", i):
            j = js.find("*/", i + 2)
            j = n if j < 0 else j + 2
            blank(i, j)
            i = j
            continue
        ch = js[i]
        if ch in "'\"`":
            j = i + 1
            while j < n and js[j] != ch and (ch == "`" or js[j] != "\n"):
                j += 2 if js[j] == "\\" else 1
            j = min(j + 1, n)
            if strings and ch != "`":
                blank(i, j)
            i = j
            continue
        i += 1
    return "".join(out)


def script_blocks(js: str) -> list:
    """The worst cases in the Story JavaScript, as "line N: message": the
    names that reconfigure SugarCube or reach the browser, Node or the
    network, and web addresses. A guard rail only - the story waits anyway
    while it has JavaScript."""
    code = _blank_js(js, strings=True)
    no_comments = _blank_js(js, strings=False)
    found: list = []
    for m in _SYSTEM_WORD_RE.finditer(code):
        found.append((m.start(1), _system_word(m.group(1))))
    for m in _SYSTEM_MEMBER_RE.finditer(code):
        found.append((m.start(), _system_word(f".{m.group(1)}")))
    for m in _SCRIPT_URL_RE.finditer(no_comments):
        found.append((m.start(), _WEB_ADDRESS))
    seen: set = set()
    out = []
    for pos, message in sorted(found):
        key = (js.count("\n", 0, pos) + 1, message)
        if key not in seen:
            seen.add(key)
            out.append(f"line {key[0]}: {message}")
    return out


def check_story(passages: list, story_data: dict, sources: Optional[dict] = None) -> StoryCheck:
    """Apply the story rules to every scene, the special scenes and tags, the
    Story JavaScript, the stylesheet and the Legend focus: BLOCK findings go
    to `errors`, the others to `warnings`. TestCharacters is checked on its
    own (backend.test_characters). `sources`: scene name -> SourceMap for
    scenes with widgets or includes pasted in (backend/story_paste.py), so
    their findings name the writer's own lines."""
    sources = sources or {}
    result = StoryCheck()
    names = {p.get("name", "") for p in passages}
    changes: list = []
    ways_on: dict = {}  # scene -> every scene it leads to, for the checks' way-back rule
    checks: list = []  # (scene, the check as _Scene.checks has it) of every <<check>>

    def add(name: str, findings: list) -> None:
        place = f"Passage '{name}'"
        for line, message, kind in findings:
            if kind == BLOCK:
                result.errors.append(f"{place}, line {line}: {message}" if line else f"{place}: {message}")
                continue
            result.warnings.append(finding(place, line, kind, message))
            if kind in HOLDING_KINDS:
                result.waiting.add(name)
            if kind == CODE:
                result.has_code = True

    for p in passages:
        name = p.get("name", "")
        text = p.get("text", "") or ""
        tags = [str(t) for t in (p.get("tags") or [])]
        lowered = {t.lower() for t in tags}
        if name == TEST_CHARACTERS_PASSAGE:
            continue
        refused_tags = sorted(t for t in tags if t.lower() in REFUSED_TAGS | REFUSED_MEDIA_TAGS)
        if name in REFUSED_PASSAGES or refused_tags:
            # Not read as a scene: only looked through for the worst cases.
            scene = _Scene(name, text)
            scene.source = sources.get(name)
            scene.scan_unread(0, len(text))
            add(name, scene.findings())
            if name in REFUSED_PASSAGES:
                add(name, [(None, "this special scene isn't played - StoryInit, Retreat and LastResort "
                                  "are the only special scenes", UNSUPPORTED)])
                continue
            kinds = [_tag_kind(t) for t in refused_tags]
            if BLOCK in kinds:
                hint = ""
                if "stylesheet" in lowered:
                    hint = " (styles go in the Story Stylesheet)"
                elif "script" in lowered:
                    hint = " (JavaScript goes in the Story JavaScript)"
                result.errors.append(
                    f"Passage '{name}' is tagged {', '.join(refused_tags)} - scenes with this tag aren't accepted{hint}"
                )
            else:
                kind = CODE if CODE in kinds else UNSUPPORTED
                add(name, [(None, f"is tagged {', '.join(refused_tags)} - scenes with this tag aren't played yet", kind)])
            continue
        scene = _Scene(name, text)
        scene.source = sources.get(name)
        scene.check()
        add(name, scene.findings())
        changes.extend(scene.legend)
        ways_on[name] = set(passage_links(text)) | {d for d, leads in scene.destinations if leads}
        checks.extend((name, check) for check in scene.checks)
        if scene.endings:
            result.endings[name] = list(scene.endings)
        if scene.ends:
            result.ending_scenes.add(name)
        if scene.is_init:
            result.declared_endings = scene.declared_endings
            result.genres = scene.genres
            result.genres_seen = scene.genres_seen
        missing = []
        for destination, leads in scene.destinations:
            if destination not in names:
                if destination not in missing:
                    missing.append(destination)
            elif leads and destination == LAST_RESORT_PASSAGE:
                result.errors.append(
                    f"Passage '{name}' leads to LastResort - the engine routes there on a fault; it is not a story destination"
                )
        if len(missing) <= 3:
            for destination in missing:
                result.errors.append(f"Passage '{name}' names the scene '{destination}', which does not exist")
        else:
            shown = ", ".join(f"'{d}'" for d in missing[:3])
            result.errors.append(
                f"Passage '{name}' names the scenes {shown} and {len(missing) - 3} more, which do not exist"
            )

    # A failed check is never tried again at once (ARCHITECTURE.md "Skill checks",
    # "Trying again"): no way on from its failure scene leads straight back to it.
    for name, check in checks:
        text, failure, line = check["label"], check["fail"], check["line"]
        if name in ways_on.get(failure, ()):
            result.errors.append(
                f"Passage '{name}', line {line}: the check '{text}' fails into '{failure}', which leads straight "
                f"back to '{name}' - a failed check can't be tried again at once: lead the way back through "
                "another scene"
            )

    # A dark skill only in a story that warns its readers of it. Said once per skill;
    # without a genre list that can be read, only the list itself is reported.
    if result.genres is not None:
        warned: set = set()
        for name, check in checks:
            skill = check["skill"]
            genre = CHECK_GENRES.get(skill)
            if genre is None or genre in result.genres or skill in warned:
                continue
            warned.add(skill)
            result.errors.append(
                f"Passage '{name}', line {check['line']}: the check '{check['label']}' uses {skill}, a skill only for "
                f"stories with the genre {genre} - add \"{genre}\" to $meta_genres in StoryInit, so players are "
                "warned, or take another skill"
            )

    # The Story JavaScript: allowed to be handed in, but the story waits until
    # there are rules for JavaScript (the check can't read what it does).
    script = (story_data or {}).get("script") or ""
    if script.strip():
        result.has_code = True
        result.warnings.append(finding(
            "Story JavaScript", None, CODE,
            "the story has its own JavaScript - it waits until there are rules for JavaScript, "
            "so expect a long review",
        ))
        result.errors.extend(f"Story JavaScript, {problem}" for problem in script_blocks(script))

    result.errors.extend(stylesheet_errors("Story Stylesheet", (story_data or {}).get("stylesheet") or ""))

    points: dict = {}
    for name, amount in changes:
        key = pair_key(name)
        points[key] = points.get(key, 0) + amount
    if len(points) > LEGEND_PAIRS_MAX:
        result.errors.append(
            f"The story changes {len(points)} Legend pairs ({', '.join(sorted(points))}) - "
            f"a story changes at most {LEGEND_PAIRS_MAX}"
        )
    result.legend_points = {key: min(LEGEND_POINTS_MAX, total) for key, total in sorted(points.items())}
    return result
