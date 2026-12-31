"""One scene read the way SugarCube's wikifier reads it, without running anything:
its macros, HTML, links and pictures, what it ends with, where it leads."""

from __future__ import annotations

import re
from typing import Optional

from backend.story_rules.expression import _PLATFORM_VALUE_RE, _Expression
from backend.story_rules.markup import (
    _GOTO_FORMS,
    _Link,
    _literal_value,
    _macro_arguments,
    _macro_end,
    _parse_image,
    _parse_link,
    _random_goto_targets,
)
from backend.story_rules.vocabulary import (
    _ACTION_MACROS,
    _CHECK_EXAMPLE,
    _CHECK_PICK_EXAMPLE,
    _BLOCK_COMMENT,
    _CHOICE_LISTS,
    _CHOICE_VARIABLE_RE,
    _CLASS_VALUE_RE,
    _CONTAINERS,
    _CSS_HARD_BLOCKS,
    _CSS_PLACE,
    _ENDING_VARIABLE,
    _FOLLOWS_VARIABLE,
    _FOR_RE,
    _HARD_BLOCKS,
    _HTML_ATTRIBUTE,
    _HTML_COMMENT,
    _HTML_TAG,
    _IMAGE_OPEN,
    _INIT_MACROS,
    _JS_PLACE,
    _LABEL_CONTENT,
    _LOOT_EXAMPLE,
    _MACRO_ARGUMENTS_RE,
    _MACRO_NAME,
    _MARKUP_START,
    _MAX_ERRORS_PER_SCENE,
    _MEDIA_ATTRIBUTES,
    _MEDIA_TAGS,
    _NAKED_VARIABLE,
    _OUTSIDE,
    _OUTSIDE_ATTRIBUTES,
    _OUTSIDE_TAGS,
    _PARTY_VARIABLES,
    _QUOTED_OR_LINK_RE,
    _REFUSED_CONTAINERS,
    _REFUSED_MACROS,
    _SYSTEM_MEMBER_RE,
    _SYSTEM_WORD_RE,
    _URL_RE,
    _VERBATIM,
    _WEB_ADDRESS,
    ALLOWED_HTML_TAGS,
    AREA_CLASS_RE,
    CHECK_LEVELS,
    CHECK_SKILLS,
    CHECK_TAKERS,
    BLOCK,
    CODE,
    EPIC_LOOT,
    LOOT_LEVELS,
    LOOT_PLACES,
    NOTE,
    PLATFORM_CLASS_RE,
    PLATFORM_HTML,
    PLATFORM_ID_RE,
    SUCCESS,
    TABLE_SPAN_RE,
    UNSUPPORTED,
    _check_quoted,
    _Refused,
    _system_word,
    ending_kind,
    list_values,
    plain_text_problem,
)
from backend.twine_graph import LAST_RESORT_PASSAGE

# ── One scene ────────────────────────────────────────────────────────────────

# The hotspot editor writes an area's four numbers with two decimals each, so
# left + width may come out 0.01 past the picture's edge though it was drawn on it.
AREA_SLACK = 0.01


class _Scene:
    """Reads one scene from start to end, the way SugarCube's wikifier finds
    its markup, and refuses what the rules don't describe."""

    def __init__(self, name: str, text: str):
        self.name = name
        self.text = text
        self.is_init = name == "StoryInit"
        self.errors: list = []
        self.frames: list = []
        self.legend: list = []
        self.endings: list = []  # the $isEnding values it sets, see check_target
        self.in_setter = False  # reading a link's [ ] part, which runs on the click
        self.ends = False  # sets $isEnding at all, also to a refused value
        self.declared_endings: Optional[list] = None  # $meta_endings, StoryInit only
        self.genres: Optional[list] = None  # $meta_genres, StoryInit only
        self.genres_seen = False  # $meta_genres is set at all, also refused
        self.destinations: list = []  # (scene, leads there)
        self.labels: dict = {}  # choice text -> the branches it was found in, see choice_label
        self.first_area: Optional[int] = None  # where the first <<area>> is, see cmd_area
        # Each <<check>>: its button text (label), skill, level, who takes it (lead, pick,
        # party), the scenes of success (pass) and failure (fail), and its line. For
        # check_story's way-back rule and the step graph, which the server rolls by.
        self.checks: list = []
        # Each <<loot>>: its place, level, line and branch_path. For the step graph, which
        # the server rolls by.
        self.loots: list = []
        self._branching = 0  # numbers each <<if>> and <<switch>>, see branch_path
        self.open_label: Optional[dict] = None  # the <label> being read, see open_label_tag
        self.source = None  # story_paste.SourceMap when widgets or includes were pasted in
        self._seen: set = set()

    # -- reporting --

    def line(self, pos: int) -> int:
        return self.text.count("\n", 0, pos) + 1

    def refuse(self, pos: int, message: str, kind: str = CODE) -> None:
        if self.source is not None:
            # In pasted text: the line of the call, and where in the widget or
            # included scene the finding is (backend/story_paste.py).
            line, note = self.source.locate(pos)
            if note:
                message = f"{note}: {message}"
            key = (line, message)
        else:
            key = (self.line(pos), message)
        if key not in self._seen:
            self._seen.add(key)
            self.errors.append((key[0], message, kind))

    def findings(self) -> list:
        """(line, message, kind) in scene order. Every BLOCK is kept; the
        other findings up to _MAX_ERRORS_PER_SCENE, then a count of the rest."""
        kept, hidden = [], []
        others = 0
        for line, message, kind in self.errors:
            if kind != BLOCK:
                others += 1
                if others > _MAX_ERRORS_PER_SCENE:
                    hidden.append(kind)
                    continue
            kept.append((line, message, kind))
        if hidden:
            # Weighs what it stands for: the heaviest of the findings not shown.
            kind = next(k for k in (CODE, UNSUPPORTED, NOTE) if k in hidden)
            kept.append((None, f"{len(hidden)} more problems not shown", kind))
        return kept

    def messages(self) -> list:
        """Every finding as text, blocks and warnings alike (check_scene)."""
        return [
            f"Passage '{self.name}', line {line}: {message}" if line else f"Passage '{self.name}': {message}"
            for line, message, _ in self.findings()
        ]

    def scan_unread(self, start: int, end: int) -> None:
        """Look for the worst cases in a part the reading skips or couldn't
        finish (a refused command's arguments and body, a refused scene): it
        may hold anything, and these are refused wherever they are."""
        part = self.text[start:end]
        for pattern, message in _HARD_BLOCKS:
            for m in pattern.finditer(part):
                self.refuse(start + m.start(), message, BLOCK)
        for macro in _MACRO_ARGUMENTS_RE.finditer(part):
            words = _QUOTED_OR_LINK_RE.sub(lambda q: " " * len(q.group(0)), macro.group(1))
            offset = start + macro.start(1)
            for m in _SYSTEM_WORD_RE.finditer(words):
                self.refuse(offset + m.start(1), _system_word(m.group(1)), BLOCK)
            for m in _SYSTEM_MEMBER_RE.finditer(words):
                self.refuse(offset + m.start(), _system_word(f".{m.group(1)}"), BLOCK)

    def scan_css(self, start: int, end: int) -> None:
        """CSS in a scene (an @@ style, a style attribute) is a note, but
        what loads from outside or runs code in it is refused."""
        part = self.text[start:end]
        for pattern, message in _CSS_HARD_BLOCKS:
            for m in pattern.finditer(part):
                self.refuse(start + m.start(), message, BLOCK)

    # -- context --

    def top(self) -> Optional[dict]:
        return self.frames[-1] if self.frames else None

    def in_action(self) -> bool:
        return any(frame["kind"] in _ACTION_MACROS for frame in self.frames)

    def loop_binds(self) -> dict:
        binds: dict = {}
        for frame in self.frames:
            binds.update(frame.get("binds", {}))
        return binds

    def content_allowed(self, pos: int) -> bool:
        """Text, links, images, HTML and printed values belong in the scene,
        not between a button's tags, in a list of options or before a case."""
        top = self.top()
        if self.in_action():
            self.refuse(
                pos,
                "only <<set>>, <<if>> and <<goto>> go between a button's or link's tags, "
                "like <<button [[Rest|Camp]]>><<set $water -= 1>><</button>>",
                UNSUPPORTED,
            )
            return False
        if top and top["kind"] in _CHOICE_LISTS:
            self.refuse(pos, f"only <<option>> goes inside <<{top['kind']}>>", UNSUPPORTED)
            return False
        if top and top["kind"] == "switch" and top["head"]:
            self.refuse(pos, "only <<case>> and <<default>> go directly inside <<switch>>", UNSUPPORTED)
            return False
        return True

    # -- the scan --

    def check(self) -> None:
        text, pos, n = self.text, 0, len(self.text)
        while pos < n:
            m = _MARKUP_START.search(text, pos)
            start = m.start() if m else n
            if text[pos:start].strip():
                self.content_allowed(pos + (len(text[pos:start]) - len(text[pos:start].lstrip())))
            if self.open_label is not None:
                self.open_label["text"].append(text[pos:start])
            if not m:
                break
            self.inside_label(start)
            pos = self.markup(start)
        if self.open_label is not None:
            self.refuse(self.open_label["pos"], "<label> is never closed with </label>", UNSUPPORTED)
        for frame in reversed(self.frames):
            self.refuse(frame["pos"], f"<<{frame['kind']}>> is never closed with <</{frame['kind']}>>", UNSUPPORTED)
        if self.first_area is not None and not _IMAGE_OPEN.search(self.text):
            self.refuse(
                self.first_area,
                "<<area>> makes part of the scene's picture clickable, and this scene shows none - "
                "put the picture first, like [img[gate.webp]]",
                BLOCK,
            )
        if not any(ending_kind(value) == SUCCESS for value in self.endings):
            for loot in self.loots:
                if loot["level"] == EPIC_LOOT:
                    self.refuse(
                        loot["pos"],
                        "epic loot is the reward of a success - put it in the scene that ends the story with "
                        "<<set $isEnding to \"success\">>, and take low, medium or high anywhere else",
                        BLOCK,
                    )

    def inside_label(self, i: int) -> None:
        """Inside a <label> only its text and one radio button or checkbox:
        the text is what the player's pick comes back as."""
        label = self.open_label
        if label is None or label["refused"] or _LABEL_CONTENT.match(self.text, i):
            return
        label["refused"] = True
        self.refuse(
            i,
            "a <label> holds only its text and one radio button or checkbox, "
            'like <label><<radiobutton "$path" "north">> North</label>',
            UNSUPPORTED,
        )

    def markup(self, i: int) -> int:
        text = self.text
        if text.startswith("<!--", i):
            m = _HTML_COMMENT.match(text, i)
            if not m:
                # No comment for SugarCube either: what follows is markup.
                if "-->" in text[i + 4:]:
                    self.refuse(i, "this comment crosses a Windows line break (\\r), so SugarCube doesn't read it as a comment - keep it on one line", NOTE)
                else:
                    self.refuse(i, "a comment is closed with -->, like <!-- a note -->", NOTE)
                return i + 4
            return m.end()
        if text.startswith("<<", i):
            return self.macro(i)
        if text.startswith("[[", i):
            return self.link(i)
        if _IMAGE_OPEN.match(text, i):
            return self.image(i)
        if text.startswith('"""', i) or text[i:i + 8].lower() == "<nowiki>":
            return self.verbatim(i)
        if text.startswith("$$", i):
            self.content_allowed(i)
            return i + 2
        if text[i] in "$_":
            return self.naked_variable(i)
        if text.startswith("@@", i):
            self.refuse(i, "@@ styles aren't in these rules, so the reviewer decides - give the text a class, like "
                               "<span class=\"red\">, and style it in the story stylesheet", NOTE)
            close = text.find("@@", i + 2)
            self.scan_css(i, close if close >= 0 else len(text))
            return i + 2
        if text.startswith("/*", i) or text.startswith("/%", i):
            m = _BLOCK_COMMENT.match(text, i)
            if not m:
                return i + 2  # no comment for SugarCube: plain text
            self.refuse(i, "comments are written <!-- like this -->", NOTE)
            return m.end()
        url = _URL_RE.match(text, i)
        if url:
            if self.content_allowed(i):
                self.refuse(i, _WEB_ADDRESS, BLOCK)
            return url.end()
        return self.html_tag(i)

    def verbatim(self, i: int) -> int:
        """\"\"\"<<link>>\"\"\" shows the text as written (SugarCube puts it in a
        text node), so what's inside is never a command. Without its closing
        marks it is plain text."""
        self.content_allowed(i)
        m = _VERBATIM.match(self.text, i)
        if m:
            return m.end()
        return i + (3 if self.text.startswith('"""', i) else len("<nowiki>"))

    def naked_variable(self, i: int) -> int:
        m = _NAKED_VARIABLE.match(self.text, i)
        end = m.end() if m else i + 1
        if self.content_allowed(i):
            try:
                _Expression(self.text[i:end], self).printable()
            except _Refused as ex:
                self.refuse(i, str(ex), ex.kind)
        return end

    def link(self, i: int) -> int:
        try:
            link, end = _parse_link(self.text, i)
        except _Refused as ex:
            self.refuse(i, str(ex), ex.kind)
            return i + 2
        if self.content_allowed(i):
            self.check_link(i, link)
        return end

    def check_link(self, pos: int, link: _Link) -> None:
        if link.target[:1] in ("$", "_"):
            self.refuse(pos, "a link leads to a scene written out, never a variable, like [[Go north|North]]")
        if link.text is not None:
            problem = plain_text_problem(link.text)
            if problem:
                self.refuse(pos, f"{problem}, like [[Go north|North]]")
        self.choice_label(pos, link.text if link.text is not None else link.target)
        if link.setter is not None:
            self.setter(pos, link.setter)

    def setter(self, pos: int, source: str) -> None:
        self.in_setter = True
        try:
            _Expression(source, self).assignments()
        except _Refused as ex:
            self.refuse(pos, f"{ex} (in the link's [ ] part, like [[Drink|Well][$water to 3]])", ex.kind)
        finally:
            self.in_setter = False

    def image(self, i: int) -> int:
        try:
            setter, end = _parse_image(self.text, i)
        except _Refused as ex:
            self.refuse(i, str(ex), ex.kind)
            return i + 2
        if self.content_allowed(i) and setter is not None:
            self.setter(i, setter)
        return end

    def html_tag(self, i: int) -> int:
        m = _HTML_TAG.match(self.text, i)
        if not m:
            if self.content_allowed(i):
                self.refuse(i, "this < starts an HTML tag that isn't complete - write &lt; for a plain <", NOTE)
            return i + 1
        closing, name, attributes, _ = m.groups()
        tag = name.lower()
        if not self.content_allowed(i) or tag in _MEDIA_TAGS:
            return m.end()
        if tag not in ALLOWED_HTML_TAGS:
            self.refuse(i, *self.tag_message(tag))
            for attr in _HTML_ATTRIBUTE.finditer(attributes):
                self.attribute(i, tag, attr.group(1), attr.group(2), only_worst=True)
            return m.end()
        if closing and attributes.strip():
            self.refuse(i, f"</{tag}> takes no attributes", NOTE)
        for attr in _HTML_ATTRIBUTE.finditer(attributes):
            self.attribute(i, tag, attr.group(1), attr.group(2))
        if tag == "label":
            if closing:
                self.close_label_tag(i)
            else:
                self.open_label_tag(i)
        return m.end()

    def open_label_tag(self, i: int) -> None:
        if self.open_label is not None:
            self.refuse(i, "a <label> doesn't go inside another <label>", UNSUPPORTED)
            return
        self.open_label = {"pos": i, "text": [], "inputs": 0, "frame": self.top(), "refused": False}

    def close_label_tag(self, i: int) -> None:
        """A radio button's or checkbox's text is its <label>'s text: the
        player's pick comes back as it, so it counts like a link's text."""
        label, self.open_label = self.open_label, None
        if label is None:
            self.refuse(i, "</label> closes nothing - there is no open <label>", UNSUPPORTED)
            return
        if label["frame"] is not self.top():
            self.refuse(label["pos"], "a <label> opens and closes in the same part of the scene, not across <<if>> or <<switch>>", UNSUPPORTED)
            return
        if label["inputs"] != 1 or label["refused"]:
            return  # a plain label, or already refused
        shown = " ".join("".join(label["text"]).split())
        if not shown:
            self.refuse(
                label["pos"],
                'a radio button or checkbox needs its own text in the <label>, like <label><<radiobutton "$path" "north">> North</label>',
                UNSUPPORTED,
            )
            return
        problem = plain_text_problem(shown)
        if problem:
            self.refuse(label["pos"], f'{problem}, like <label><<radiobutton "$path" "north">> North</label>')
            return
        self.choice_label(label["pos"], shown)

    @staticmethod
    def tag_message(tag: str) -> tuple:
        """(message, kind) for an HTML tag outside ALLOWED_HTML_TAGS."""
        if tag == "script":
            return _JS_PLACE, BLOCK
        if tag == "style":
            return _CSS_PLACE, BLOCK
        if tag in _OUTSIDE_TAGS:
            return f"<{tag}> isn't accepted - {_OUTSIDE}", BLOCK
        if tag in ("input", "textarea", "select", "button", "option"):
            return f"<{tag}> isn't accepted - use <<button>>, <<link>> or the choice commands", UNSUPPORTED
        allowed = ", ".join(sorted(ALLOWED_HTML_TAGS))
        return f"<{tag}> isn't in these rules, so the reviewer decides - the HTML tags are {allowed}", NOTE

    def attribute(self, pos: int, tag: str, name: str, value: Optional[str], only_worst: bool = False) -> None:
        """One attribute: code in it or a way out of the story is refused
        (BLOCK); a style attribute is a note unless its CSS reaches outside;
        anything but class is a warning. `only_worst` for a tag already
        refused: just the worst cases."""
        attr = name.lower()
        if attr in _MEDIA_ATTRIBUTES:
            return
        if attr.startswith("on") or attr.startswith("@") or attr.startswith("sc-eval:"):
            self.refuse(pos, f"the {name} attribute: {_JS_PLACE}", BLOCK)
            return
        if attr in _OUTSIDE_ATTRIBUTES:
            self.refuse(pos, f"the {name} attribute isn't accepted - {_OUTSIDE}", BLOCK)
            return
        if value is not None and _URL_RE.search(value):
            self.refuse(pos, _WEB_ADDRESS, BLOCK)
            return
        if value is not None and ("<<" in value or "[[" in value or ">>" in value):
            # No nesting inside tags: the reading doesn't go into a value.
            self.refuse(pos, "a command or link doesn't go inside an HTML tag - put it between the opening and the closing tag")
            start = self.text.find(value, pos)
            if start >= 0:
                self.scan_unread(start, start + len(value))
            return
        if attr == "style":
            if value is not None:
                start = self.text.find(value, pos)
                if start >= 0:
                    self.scan_css(start, start + len(value))
            if not only_worst:
                self.refuse(pos, "the style attribute isn't in these rules, so the reviewer decides - give it a class and style "
                                 "that in the story stylesheet", NOTE)
            return
        if only_worst:
            return
        if attr in ("class", "id") and value is not None:
            names = value[1:-1] if value[:1] in "\"'" else value
            platform = PLATFORM_CLASS_RE if attr == "class" else PLATFORM_ID_RE
            taken = [n for n in names.split() if platform.fullmatch(n)]
            if taken:
                self.refuse(pos, f"{attr}=\"{taken[0]}\" is the platform's - {PLATFORM_HTML}", BLOCK)
                return
        if attr in ("colspan", "rowspan") and tag in ("td", "th"):
            number = value[1:-1] if value and value[:1] in "\"'" else value
            if number is None or not TABLE_SPAN_RE.fullmatch(number):
                self.refuse(pos, f'{attr} is a whole number from 1 to 99, like <{tag} {attr}="2">', NOTE)
            return
        if attr != "class":
            if attr.startswith("data-"):
                # data-passage and data-setter make SugarCube links and run code.
                self.refuse(pos, f"the {name} attribute isn't accepted - use [[Text|Scene]] for a way out")
            else:
                takes = "class, colspan and rowspan" if tag in ("td", "th") else "only class"
                self.refuse(pos, f"the {name} attribute isn't in these rules, so the reviewer decides - "
                                 f"<{tag}> takes {takes}", NOTE)
            return
        if value is None:
            self.refuse(pos, f'class needs a value, like <{tag} class="row">', NOTE)
            return
        if value[:1] in "\"'":
            value = value[1:-1]
        if not _CLASS_VALUE_RE.fullmatch(value):
            self.refuse(pos, "a class is letters, digits, - and _, like class=\"row\"", NOTE)

    # -- commands --

    def macro(self, i: int) -> int:
        text = self.text
        m = _MACRO_NAME.match(text, i + 2)
        end = _macro_end(text, i + 2)
        if end < 0:
            # The rest of the scene is one unfinished command: never read.
            self.refuse(i, "this << isn't closed with >>")
            self.scan_unread(i, len(text))
            return len(text)
        if not m or m.end() > end:
            inside = text[i + 2:end].strip()
            if inside[:1] in ("$", "_"):
                # <<$gold to 5>>: SugarCube shows it as text and sets nothing.
                self.refuse(
                    i, f"a command starts with its name - here set is missing: <<set {inside}>>", UNSUPPORTED
                )
            else:
                self.refuse(
                    i, "<< starts a command, like <<set $gold to 5>> - write &lt;&lt; for plain <<", UNSUPPORTED
                )
            self.scan_unread(i, end + 2)
            return end + 2
        closing, name = m.group(1) == "/", m.group(2)
        raw = text[m.end():end]
        if closing:
            if raw.strip():
                self.refuse(i, f"<</{name}>> takes nothing else", NOTE)
            self.close(i, name)
            return end + 2
        depth = len(self.frames)
        try:
            self.command(i, name, raw)
        except _Refused as ex:
            self.refuse(i, f"<<{name}>>: {ex}", ex.kind)
            if ex.kind != BLOCK:
                # Its arguments weren't read to the end: they may hold anything.
                self.scan_unread(i, end + 2)
            if name in _CONTAINERS and len(self.frames) == depth:
                # Refused before it opened: still opened, so its closing tag
                # matches and doesn't add a second error.
                self.open(i, name, else_seen=False, head=False, cases=1, default=False, field=None)
        if name in _REFUSED_MACROS and name in _REFUSED_CONTAINERS:
            closing_tag = text.find(f"<</{name}>>", end + 2)
            if closing_tag >= 0:
                # The body isn't read (it would add a page of follow-on
                # findings), only looked through for the worst cases.
                self.scan_unread(end + 2, closing_tag)
                return closing_tag + len(f"<</{name}>>")
        return end + 2

    def close(self, pos: int, name: str) -> None:
        top = self.top()
        if top and top["kind"] == name:
            if name == "switch" and not top["cases"]:
                self.refuse(top["pos"], "<<switch>> needs at least one <<case>>", NOTE)
            self.frames.pop()
            return
        if name in _REFUSED_MACROS:
            return  # the opening was refused already
        if any(frame["kind"] == name for frame in self.frames):
            self.refuse(pos, f"<</{name}>> comes before <</{top['kind']}>> is closed", UNSUPPORTED)
        else:
            self.refuse(pos, f"<</{name}>> closes nothing - there is no open <<{name}>>", UNSUPPORTED)

    def command(self, pos: int, name: str, raw: str) -> None:
        if name == "unset" and _PLATFORM_VALUE_RE.search(raw):
            raise _Refused(
                "the platform's values ($isEnding, $follows, $meta_..., $char, $lead) are never removed", BLOCK
            )
        if name in _REFUSED_MACROS:
            raise _Refused(*_REFUSED_MACROS[name])
        known = name in _HANDLERS
        if not known:
            # A widget, a macro from the Story JavaScript or a typo: unread.
            raise _Refused("isn't one of the story commands - see Accepted forms in the story rules")
        top = self.top()
        if self.in_action() and name not in ("set", "if", "elseif", "else", "goto"):
            raise _Refused(
                "only <<set>>, <<if>> and <<goto>> go between a button's or link's tags, "
                "like <<button [[Rest|Camp]]>><<set $water -= 1>><</button>>",
                UNSUPPORTED,
            )
        if top and top["kind"] in _CHOICE_LISTS and name not in ("option", "optionsfrom"):
            raise _Refused(f"only <<option>> goes inside <<{top['kind']}>>", UNSUPPORTED)
        if top and top["kind"] == "switch" and top["head"] and name not in ("case", "default"):
            raise _Refused("only <<case>> and <<default>> go directly inside <<switch>>", UNSUPPORTED)
        if self.is_init and name not in _INIT_MACROS:
            raise _Refused("StoryInit only sets up the story's values - use <<set>> (and <<if>>)", UNSUPPORTED)
        _HANDLERS[name](self, pos, raw)

    def open(self, pos: int, kind: str, **extra) -> None:
        self.frames.append({"kind": kind, "pos": pos, **extra})

    # -- choice texts --

    def branch_path(self) -> tuple:
        """Where in the scene's <<if>>s and <<switch>>es a text is: per
        enclosing one, its number and which branch (if: 0, each <<elseif>> or
        <<else>> one more; switch: each <<case>> or <<default>> one more)."""
        return tuple((f.get("id"), f.get("branch", 0)) for f in self.frames if f["kind"] in ("if", "switch"))

    @staticmethod
    def exclusive(a: tuple, b: tuple) -> bool:
        """Two places only one of which can be shown: inside one shared <<if>>
        or <<switch>> they are in different branches."""
        branches = dict(a)
        return any(frame in branches and branches[frame] != branch for frame, branch in b)

    def choice_label(self, pos: int, label: str) -> None:
        """A text the player can pick: a link's or button's text, a radio
        button's or checkbox's label, an option. The player's click or pick
        comes back as this text (the engine never sends where a choice leads
        or what it stores), so a text the scene can show must name one choice:
        the same text twice is fine only where the two can never be shown
        together - in different branches of one <<if>> or <<switch>>. The
        engine's random numbers are seeded, so the scene it shows again for a
        click takes the branch the player saw (APP_INTEGRATION_HEADLESS.md
        "Random numbers in a story"). Inside <<for>> a choice would be shown
        once per character."""
        if any(f["kind"] == "for" for f in self.frames):
            self.refuse(
                pos,
                "choices (links, buttons, radio buttons, checkboxes, options) don't go inside <<for>> - "
                "it shows them once per character, so the scene would offer the same choice several times",
                UNSUPPORTED,
            )
            return
        key = " ".join(label.split()).casefold()
        here = self.branch_path()
        if any(not self.exclusive(here, there) for there in self.labels.get(key, ())):
            self.refuse(
                pos,
                f"the choice '{' '.join(label.split())}' is in this scene twice - every link, button, "
                "radio button, checkbox and option the scene shows at the same time needs its own text "
                "(the player's choice comes back as its text); the same text is fine in different "
                "branches of one <<if>> or <<switch>>",
                UNSUPPORTED,
            )
        self.labels.setdefault(key, []).append(here)

    def cmd_set(self, pos: int, raw: str) -> None:
        _Expression(raw, self).assignments()

    def next_branching(self) -> int:
        self._branching += 1
        return self._branching

    def cmd_if(self, pos: int, raw: str) -> None:
        self.open(pos, "if", else_seen=False, id=self.next_branching(), branch=0)
        _Expression(raw, self).condition()

    def cmd_elseif(self, pos: int, raw: str) -> None:
        top = self.top()
        if not top or top["kind"] != "if":
            raise _Refused("<<elseif>> goes inside <<if>> ... <</if>>", UNSUPPORTED)
        top["branch"] += 1
        if top["else_seen"]:
            raise _Refused("<<elseif>> comes before <<else>>", UNSUPPORTED)
        _Expression(raw, self).condition()

    def cmd_else(self, pos: int, raw: str) -> None:
        top = self.top()
        if not top or top["kind"] != "if":
            raise _Refused("<<else>> goes inside <<if>> ... <</if>>", UNSUPPORTED)
        top["branch"] += 1
        if raw.strip():
            raise _Refused("write <<elseif condition>> for another condition")
        if top["else_seen"]:
            raise _Refused("an <<if>> has one <<else>>", UNSUPPORTED)
        top["else_seen"] = True

    def cmd_switch(self, pos: int, raw: str) -> None:
        self.open(pos, "switch", head=True, cases=0, default=False, field=None, id=self.next_branching(), branch=0)
        self.top()["field"] = _Expression(raw, self).switch_value()

    def cmd_case(self, pos: int, raw: str) -> None:
        top = self.top()
        if not top or top["kind"] != "switch":
            raise _Refused("<<case>> goes inside <<switch>> ... <</switch>>", UNSUPPORTED)
        top["branch"] += 1
        top["head"] = False
        top["cases"] += 1
        if top["default"]:
            raise _Refused("<<case>> comes before <<default>>", UNSUPPORTED)
        args = _macro_arguments(raw)
        if not args:
            raise _Refused('<<case>> takes the values to match, like <<case "asleep">>')
        values = list_values(top["field"]) if top["field"] else None
        for arg in args:
            _literal_value(arg, "a case")
            if top["field"]:
                if arg[0] != "str":
                    raise _Refused(f'a {top["field"]} is matched with a quoted value, like <<case "{_Expression.example_value(top["field"])}">>')
                if values is not None and arg[1] not in values:
                    raise _Refused(f'"{arg[1]}" isn\'t a {top["field"]} in the game')

    def cmd_default(self, pos: int, raw: str) -> None:
        top = self.top()
        if not top or top["kind"] != "switch":
            raise _Refused("<<default>> goes inside <<switch>> ... <</switch>>", UNSUPPORTED)
        top["branch"] += 1
        if raw.strip():
            raise _Refused("<<default>> takes nothing else", NOTE)
        if top["default"]:
            raise _Refused("a <<switch>> has one <<default>>", UNSUPPORTED)
        top["head"] = False
        top["default"] = True

    def cmd_for(self, pos: int, raw: str) -> None:
        m = _FOR_RE.fullmatch(raw)
        if not m:
            raise _Refused("the only loop goes through the party: <<for _i, _c range $char>> ... <</for>>")
        index, value = m.groups()
        if index == value:
            raise _Refused("use two different names, like <<for _i, _c range $char>>")
        binds = {value: "char"}
        if index:
            binds[index] = "index"
        self.open(pos, "for", binds=binds)

    def cmd_print(self, pos: int, raw: str) -> None:
        if not raw.strip():
            raise _Refused("<<print>> needs a value, like <<print $gold>>", NOTE)
        if not self.content_allowed(pos):
            return
        _Expression(raw, self).printable()

    def cmd_link(self, pos: int, raw: str, kind: str = "link") -> None:
        self.open(pos, kind)
        args = _macro_arguments(raw)
        example = f"<<{kind} [[Rest|Camp]]>><</{kind}>>"
        if len(args) == 1 and args[0][0] == "link":
            link = args[0][1]
            if link.setter is not None:
                raise _Refused(f"put changes between the tags, like <<{kind} [[Rest|Camp]]>><<set $water -= 1>><</{kind}>>")
            if link.text is not None:
                problem = plain_text_problem(link.text)
                if problem:
                    raise _Refused(f"{problem}, like {example}")
            self.choice_label(pos, link.text if link.text is not None else link.target)
            return
        if 1 <= len(args) <= 2 and all(kind_ == "str" for kind_, _ in args):
            problem = plain_text_problem(args[0][1])
            if problem:
                raise _Refused(f"{problem}, like {example}")
            self.choice_label(pos, args[0][1])
            if len(args) == 2:
                _check_quoted(args[1][1])
                self.destinations.append((args[1][1], True))
            return
        raise _Refused(f"write where it leads as a link inside it, like {example}")

    def cmd_button(self, pos: int, raw: str) -> None:
        self.cmd_link(pos, raw, kind="button")

    def cmd_goto(self, pos: int, raw: str) -> None:
        if not self.in_action():
            raise _Refused(
                "a scene never jumps on its own - use a link, or <<goto>> between a button's tags, "
                'like <<button "Go">><<goto "Cave">><</button>>',
                UNSUPPORTED,
            )
        if raw.strip().startswith("`"):
            for target in _random_goto_targets(raw.strip()):
                self.destinations.append((target, True))
            return
        if re.search(r"\b(?:either|random)\s*\(", raw):
            raise _Refused(
                "without backquotes SugarCube reads a random pick as a scene name and never jumps - "
                'write <<goto `either("P1", "P7", "P8")`>> or <<goto `"P" + random(1, 30)`>>'
            )
        args = _macro_arguments(raw)
        if len(args) != 1 or args[0][0] != "str":
            raise _Refused(_GOTO_FORMS)
        _check_quoted(args[0][1])
        self.destinations.append((args[0][1], True))

    def cmd_area(self, pos: int, raw: str) -> None:
        if not self.content_allowed(pos):
            return
        args = _macro_arguments(raw)
        if (len(args) not in (5, 6) or any(kind != "num" for kind, _ in args[:4]) or args[4][0] != "link"
                or (len(args) == 6 and args[5][0] != "str")):
            raise _Refused("write x y width height and a link, and if you like a class of your own in quotes, "
                           "like <<area 0.10 0.20 0.30 0.40 [[Gate]]>> or <<area 0.10 0.20 0.30 0.40 [[Gate]] \"glow\">>")
        if len(args) == 6:
            # A class of the writer's own, styled in the story stylesheet; the
            # platform's rules keep the area's place and size (wudlands-runtime.ts).
            name = args[5][1]
            if PLATFORM_CLASS_RE.fullmatch(name):
                raise _Refused(f"the class \"{name}\" is the platform's - give the area your own, like \"glow\"",
                               BLOCK)
            if not AREA_CLASS_RE.fullmatch(name):
                raise _Refused("an area's class is one word of up to 40 letters, digits, - and _, starting with "
                               "a letter, like \"glow\"")
        link = args[4][1]
        if link.setter is not None:
            raise _Refused("a hotspot's link has no [ ] part")
        if link.text is not None:
            problem = plain_text_problem(link.text)
            if problem:
                raise _Refused(f"{problem}, like <<area 0.10 0.20 0.30 0.40 [[Open the gate->Gate]]>>")
        x, y, width, height = (float(value) for _kind, value in args[:4])
        if width <= 0 or height <= 0:
            raise _Refused("an area needs a width and a height above 0, like <<area 0.10 0.20 0.30 0.40 [[Gate]]>>",
                           BLOCK)
        if x < 0 or y < 0 or x + width > 1 + AREA_SLACK or y + height > 1 + AREA_SLACK:
            raise _Refused(
                "an area lies on the picture: left, top, width and height are parts of it from 0 to 1, and "
                "left + width and top + height are at most 1 - draw it again in the Hotspot window",
                BLOCK,
            )
        if self.first_area is None:
            self.first_area = pos
        # No choice_label: the engine reports a tap on an area by a handle, never
        # by its text, which players don't get (engine/src/clean.js), so two areas
        # - or an area and a link - may have the same text.

    def cmd_check(self, pos: int, raw: str) -> None:
        """A skill check (ARCHITECTURE.md "Skill checks"): the skill, the level, who takes
        it (nothing: the lead; `pick` or `party`), the button's text, then the scene of
        success and the scene of failure. The server rolls it; the editor's own Test
        offers [✓] and [✗] for the two scenes instead (wudlands-runtime.ts)."""
        if not self.content_allowed(pos):
            return
        example = _CHECK_EXAMPLE
        args = _macro_arguments(raw)
        who = None
        if len(args) == 6 and args[2][0] == "word":
            who = args[2][1]
            args = args[:2] + args[3:]
        if (len(args) != 5 or args[0][0] != "word" or args[1][0] != "word" or args[2][0] != "str"
                or args[3][0] != "link" or args[4][0] != "link"):
            raise _Refused(f"write the skill, the level, the button's text and two scenes, the success first, "
                           f"like {example}")
        skill, level, text = args[0][1], args[1][1], args[2][1]
        if skill not in CHECK_SKILLS:
            raise _Refused(f"'{skill}' is no skill - take one from Creator Tools' Skills and gear, like {example}")
        if level not in CHECK_LEVELS:
            raise _Refused(f"'{level}' is no level - write {', '.join(CHECK_LEVELS)}, like {example}")
        if who is not None and who not in CHECK_TAKERS:
            raise _Refused(f"after the level comes only pick or party (nothing: the lead takes it), "
                           f"like {_CHECK_PICK_EXAMPLE}")
        problem = plain_text_problem(text)
        if problem:
            raise _Refused(f"{problem}, like {example}")
        success, failure = args[3][1], args[4][1]
        for link in (success, failure):
            if link.setter is not None or link.text is not None:
                raise _Refused(f"write only the scene's name in a check's links, like {example}")
        if success.target == failure.target:
            raise _Refused(f"success and failure lead to two different scenes, like {example}", BLOCK)
        if self.name in (success.target, failure.target):
            raise _Refused("a check leads away from its scene - the success and the failure are scenes of their own",
                           BLOCK)
        self.choice_label(pos, text)
        # Its two [[links]] are found like every other (twine_graph.passage_links), so the
        # editor draws both lines and the step graph knows both ways on.
        self.checks.append({"label": text, "skill": skill, "level": level, "who": who or "lead",
                            "pass": success.target, "fail": failure.target, "line": self.line(pos)})

    def cmd_loot(self, pos: int, raw: str) -> None:
        """A find (ARCHITECTURE.md "Loot"): the place and the level, nothing else. The
        server rolls what lies there, once per run; the player sees nothing where the
        command stands, only what was found."""
        if not self.content_allowed(pos):
            return
        example = _LOOT_EXAMPLE
        args = _macro_arguments(raw)
        if len(args) != 2 or any(kind != "word" for kind, _ in args):
            raise _Refused(f"write the place and the level, like {example} - loot is always random, so a story "
                           "names no item, tier or amount")
        place, level = args[0][1], args[1][1]
        if place not in LOOT_PLACES:
            raise _Refused(f"'{place}' is no place with loot - take one from the list in Creator Tools' Handbook "
                           f"(Loot), like {example}")
        if level not in LOOT_LEVELS:
            raise _Refused(f"'{level}' is no level - write {', '.join(LOOT_LEVELS)}, like {example}")
        if self.name == LAST_RESORT_PASSAGE:
            raise _Refused("LastResort gives the play back, so there is no loot in it", BLOCK)
        if any(f["kind"] == "for" for f in self.frames):
            raise _Refused("loot is one find for the whole party - put it before or after the <<for>>", UNSUPPORTED)
        here = self.branch_path()
        if any((other["place"], other["level"]) == (place, level) and not self.exclusive(here, other["branch"])
               for other in self.loots):
            raise _Refused(f"<<loot {place} {level}>> is in this scene twice - it gives once per run; for a bigger "
                           "find take a higher level", UNSUPPORTED)
        self.loots.append({"place": place, "level": level, "pos": pos, "branch": here})

    def choice_variable(self, arg: tuple, example: str) -> None:
        kind, value = arg
        m = _CHOICE_VARIABLE_RE.fullmatch(value) if kind == "str" else None
        if not m:
            raise _Refused(f'a choice stores into a story variable named in quotes, like {example}')
        name = m.group(1)
        if name in _PARTY_VARIABLES or name in (_ENDING_VARIABLE, _FOLLOWS_VARIABLE) or name.startswith("meta_"):
            raise _Refused(f"${name} belongs to the platform - store the choice in your own variable, like {example}", BLOCK)

    def choice_keywords(self, args: list, allowed: tuple, example: str) -> None:
        for kind, value in args:
            if kind != "word" or value not in allowed:
                raise _Refused(f"unexpected {value!r} - write it like {example}")

    def cmd_radiobutton(self, pos: int, raw: str) -> None:
        example = '<<radiobutton "$path" "north">>'
        if not self.content_allowed(pos):
            return
        self.input_in_label(pos, "radio button")
        args = _macro_arguments(raw)
        if len(args) < 2:
            raise _Refused(f"write the variable and the value, like {example}", UNSUPPORTED)
        self.choice_variable(args[0], example)
        _literal_value(args[1], "the value")
        self.choice_keywords(args[2:], ("checked", "autocheck"), example)

    def input_in_label(self, pos: int, kind: str) -> None:
        label = self.open_label
        if label is None:
            self.refuse(
                pos,
                f"a {kind} sits inside a <label> with its own text (the player's pick comes back as it), "
                'like <label><<radiobutton "$path" "north">> North</label>',
                UNSUPPORTED,
            )
            return
        label["inputs"] += 1
        if label["inputs"] == 2:
            self.refuse(pos, "one radio button or checkbox per <label>", UNSUPPORTED)

    def cmd_checkbox(self, pos: int, raw: str) -> None:
        example = '<<checkbox "$careful" false true>>'
        if not self.content_allowed(pos):
            return
        self.input_in_label(pos, "checkbox")
        args = _macro_arguments(raw)
        if len(args) < 3:
            raise _Refused(f"write the variable, the unchecked and the checked value, like {example}", UNSUPPORTED)
        self.choice_variable(args[0], example)
        _literal_value(args[1], "the unchecked value")
        _literal_value(args[2], "the checked value")
        self.choice_keywords(args[3:], ("checked", "autocheck"), example)

    def cmd_listbox(self, pos: int, raw: str, kind: str = "listbox") -> None:
        example = f'<<{kind} "$weapon">><<option "Sword" "sword">><</{kind}>>'
        allowed = self.content_allowed(pos)
        self.open(pos, kind)
        if not allowed:
            return
        args = _macro_arguments(raw)
        if not args:
            raise _Refused(f"write the variable it stores into, like {example}", UNSUPPORTED)
        self.choice_variable(args[0], example)
        self.choice_keywords(args[1:], ("autoselect",), example)

    def cmd_cycle(self, pos: int, raw: str) -> None:
        self.cmd_listbox(pos, raw, kind="cycle")

    def cmd_option(self, pos: int, raw: str) -> None:
        top = self.top()
        if not top or top["kind"] not in _CHOICE_LISTS:
            raise _Refused("<<option>> goes inside <<listbox>> or <<cycle>>", UNSUPPORTED)
        args = _macro_arguments(raw)
        if not args or args[0][0] != "str":
            raise _Refused('write the option\'s text in quotes, like <<option "Sword" "sword">>')
        _check_quoted(args[0][1])
        self.choice_label(pos, args[0][1])
        rest = args[1:]
        if rest and not (rest[0][0] == "word" and rest[0][1] == "selected"):
            _literal_value(rest[0], "the option's value")
            rest = rest[1:]
        self.choice_keywords(rest, ("selected",), '<<option "Sword" "sword" selected>>')

    def cmd_optionsfrom(self, pos: int, raw: str) -> None:
        """Refused: its option texts come from a variable while the story is
        played, so the check can't read them - not whether they're plain
        words, nor whether one repeats another choice's text."""
        raise _Refused(
            '<<optionsfrom>> isn\'t accepted - write each option with <<option "Rope" "rope">>, so every '
            "option's text is in the scene; for options that change during the story, put radio buttons inside <<if>>"
        )

    def cmd_nobr(self, pos: int, raw: str) -> None:
        if raw.strip():
            raise _Refused("<<nobr>> takes nothing else", NOTE)
        self.open(pos, "nobr")


_HANDLERS = {
    "set": _Scene.cmd_set, "if": _Scene.cmd_if, "elseif": _Scene.cmd_elseif, "else": _Scene.cmd_else,
    "switch": _Scene.cmd_switch, "case": _Scene.cmd_case, "default": _Scene.cmd_default,
    "for": _Scene.cmd_for, "print": _Scene.cmd_print, "link": _Scene.cmd_link,
    "button": _Scene.cmd_button, "goto": _Scene.cmd_goto, "area": _Scene.cmd_area, "check": _Scene.cmd_check,
    "loot": _Scene.cmd_loot,
    "radiobutton": _Scene.cmd_radiobutton, "checkbox": _Scene.cmd_checkbox,
    "listbox": _Scene.cmd_listbox, "cycle": _Scene.cmd_cycle, "option": _Scene.cmd_option,
    "optionsfrom": _Scene.cmd_optionsfrom, "nobr": _Scene.cmd_nobr,
}
