"""The paste step (decided 2026-12-06, docs/STORY-RULES.md "Widgets and
includes"): before the story check reads a story, every <<include "Scene">>
and every call of a widget with written-out arguments is replaced by the text
it stands for, and PassageHeader and PassageFooter are put around every scene
SugarCube shows. The check then reads the pasted story with its usual rules -
the ways on behind a widget's <<goto>>, its choice texts, its Legend changes
and endings are seen where they are used - and Approve stores the pasted story
as the one players play (twine_live `passages`; the writer's own version stays
as `sourcePassages`), so what was checked is exactly what runs.

What can't be pasted is left as written and waits as before: a name or an
argument held in a variable, a container widget (`_contents`), `_args` used
other than as `_args[0]`, `_args[1]`..., a widget that calls itself or goes
more than MAX_DEPTH deep, a scene that would grow past MAX_SCENE_CHARS.

Each pasted scene keeps a SourceMap, so a finding inside pasted text names the
line of the call in the writer's scene and the line inside the widget or
included scene (story_rules.scene._Scene.refuse)."""

import re
from dataclasses import dataclass, field
from typing import Optional

from backend import character_names, story_rules
from backend.story_rules.markup import _macro_arguments, _macro_end, _parse_link
from backend.story_rules.vocabulary import _BLOCK_COMMENT, _HTML_COMMENT, _MACRO_NAME, _VERBATIM, _Refused
from backend.twine_graph import _IMG_LINK_RE, _LINK_RE, TEST_CHARACTERS_PASSAGE, _link_target

MAX_DEPTH = 3
MAX_SCENE_CHARS = 64 * 1024
MAX_STORY_CHARS = 512 * 1024

# SugarCube's own commands (and the platform's <<area>>): a widget may not take
# one of these names - SugarCube refuses to define it.
MACRO_NAMES = frozenset(w.lower() for w in character_names.RULES["reservedWords"]["commands"])
WIDGET_NAME = re.compile(r"[A-Za-z][\w-]*\Z")
HEADER, FOOTER = "PassageHeader", "PassageFooter"
# Scenes SugarCube never shows: no header or footer goes around them, and they
# can't be pulled into another.
_NOT_SHOWN = frozenset({"StoryInit", TEST_CHARACTERS_PASSAGE})

_WIDGET_OPEN = re.compile(r"<<\s*widget\b((?:[^>]|>(?!>))*)>>")
_WIDGET_CLOSE = re.compile(r"<<\s*/\s*widget\s*>>")
_ARG = re.compile(r"_args\[(\d+)\]")
# What the scan stops at; comments and verbatim text are copied as they are.
_SCAN = re.compile(r'<!--|/\*|/%|"""|<nowiki>|<<|\[\[|_args\b|\$args\b', re.IGNORECASE)
# SugarCube's old name for a widget's arguments: pasted, it would be an
# ordinary story variable, so a widget that uses it isn't pasted.
_OLD_ARGS = "a widget's arguments are _args[0], _args[1]... ($args is SugarCube's old name for them)"
_KEEP_AS_IS = (_HTML_COMMENT, _BLOCK_COMMENT, _VERBATIM)


class CantPaste(Exception):
    """Why a call stays as written."""


@dataclass
class Origin:
    label: str  # "the widget rollgoto (scene 'GoTo')"
    text: str  # the scene its text comes from, for line numbers


@dataclass
class SourceMap:
    """Where each part of a pasted scene comes from: runs of (start, end,
    origin key or None for the scene itself, position there, length there,
    position in the scene of the outermost call)."""

    host: str
    origins: dict
    runs: list = field(default_factory=list)

    def locate(self, pos: int) -> tuple:
        """(line in the writer's scene, a note naming the pasted line, or None)."""
        for start, end, key, at, length, call in self.runs:
            if start <= pos < end:
                if key is None:
                    return self.host.count("\n", 0, at + (pos - start)) + 1, None
                origin = self.origins[key]
                line = origin.text.count("\n", 0, at + min(pos - start, max(length - 1, 0))) + 1
                return self.host.count("\n", 0, call) + 1, f"in {origin.label}, its line {line}"
        return self.host.count("\n") + 1, None


@dataclass
class _Widget:
    scene: str
    text: str
    start: int
    end: int


@dataclass
class Pasted:
    passages: list  # the story as checked and, once approved, played
    sources: dict  # scene name -> SourceMap, for scenes with pasted text
    findings: list  # (scene, line or None, kind, message)
    changed: bool  # anything pasted or removed at all


def _literal(arg: tuple) -> str:
    """A widget argument as SugarCube code, to stand where _args[n] stood."""
    kind, value = arg
    if kind == "num" or (kind == "word" and value in ("true", "false")):
        return value
    if kind in ("str", "word"):
        # A bare word is text to SugarCube, like a quoted one.
        if '"' not in value:
            return f'"{value}"'
        if "'" not in value:
            return f"'{value}'"
        raise CantPaste("an argument holds both kinds of quotes")
    raise CantPaste("its arguments are written out: quoted text, numbers, true or false")


def _substitute(raw: str, args: list) -> str:
    """A command's text with _args[n] replaced by the call's values, outside
    quoted text only (inside quotes it is just text)."""
    if "$args" in raw:
        raise CantPaste(_OLD_ARGS)
    if "_args" not in raw:
        return raw
    if "[[" in raw:
        raise CantPaste("_args stands in a link")
    out, i, n = [], 0, len(raw)
    while i < n:
        ch = raw[i]
        if ch in "\"'":
            end = i + 1
            while end < n and raw[end] != ch:
                end += 2 if raw[end] == "\\" else 1
            out.append(raw[i:end + 1])
            i = end + 1
        elif raw.startswith("_args", i):
            m = _ARG.match(raw, i)
            if not m:
                raise CantPaste("it uses _args other than as _args[0], _args[1]...")
            index = int(m.group(1))
            if index >= len(args):
                raise CantPaste(f"_args[{index}] isn't given")
            out.append(_literal(args[index]))
            i = m.end()
        else:
            out.append(ch)
            i += 1
    return "".join(out)


class _Paster:
    def __init__(self, passages: list):
        self.by_name = {p.get("name", ""): p for p in passages}
        self.widgets: dict = {}
        self.findings: list = []
        self.included: set = set()
        self.scene = ""  # the scene being pasted, for findings

    # -- the widgets --

    def read_widgets(self, passage: dict) -> bool:
        """Registers a widget scene's widgets; True when the scene holds
        nothing but widgets that can be pasted (it is then removed)."""
        name, text = passage.get("name", ""), passage.get("text", "") or ""
        whole, pos = True, 0
        while True:
            m = _WIDGET_OPEN.search(text, pos)
            rest = text[pos:m.start() if m else len(text)]
            for pattern in _KEEP_AS_IS:
                rest = pattern.sub("", rest)
            if rest.strip():
                whole = False
                self.findings.append((name, text.count("\n", 0, pos) + 1, story_rules.UNSUPPORTED,
                                      "a widget scene holds only <<widget>> ... <</widget>> definitions"))
            if not m:
                return whole
            line = text.count("\n", 0, m.start()) + 1
            close = _WIDGET_CLOSE.search(text, m.end())
            if not close:
                self.findings.append((name, line, story_rules.UNSUPPORTED, "<<widget>> is never closed with <</widget>>"))
                return False
            pos = close.end()
            problem = self.widget_problem(m.group(1), text, m.end(), close.start())
            if problem:
                whole = False
                self.findings.append((name, line, story_rules.UNSUPPORTED, problem))
            else:
                wname = _macro_arguments(m.group(1))[0][1]
                self.widgets[wname] = _Widget(name, text, m.end(), close.start())

    def widget_problem(self, raw: str, text: str, start: int, end: int) -> Optional[str]:
        try:
            args = _macro_arguments(raw)
        except _Refused as ex:
            return str(ex)
        if any(a == ("word", "container") for a in args):
            return "container widgets (_contents) can't be pasted yet - write the text out"
        if not (len(args) == 1 and args[0][0] == "str"):
            return 'a widget is defined with its name only, like <<widget "roll">>'
        wname = args[0][1]
        if not WIDGET_NAME.match(wname):
            return f'"{wname}" isn\'t a widget name - letters, digits, _ and -, starting with a letter'
        if wname.lower() in MACRO_NAMES:
            return f'"{wname}" is one of SugarCube\'s own commands - give the widget another name'
        if wname in self.widgets:
            return f'the widget "{wname}" is defined twice'
        if _WIDGET_OPEN.search(text, start, end):
            return "a <<widget>> doesn't go inside another"
        return None

    # -- pasting --

    def resolve(self, name: str, raw: str) -> tuple:
        """(origin key, Origin, text, start, end, args) a call stands for."""
        try:
            args = _macro_arguments(raw)
        except _Refused as ex:
            raise CantPaste(str(ex)) from None
        if name == "include":
            if len(args) != 1 or args[0][0] not in ("str", "link"):
                raise CantPaste('it names one scene, written out, like <<include "Camp">>')
            target = args[0][1] if args[0][0] == "str" else args[0][1].target
            scene = self.by_name.get(target)
            if scene is None:
                raise CantPaste(f"there is no scene '{target}'")
            if (target in _NOT_SHOWN or target in story_rules.REFUSED_PASSAGES
                    or any(str(t).lower() in story_rules.NON_SCENE_TAGS for t in scene.get("tags") or [])):
                raise CantPaste(f"'{target}' isn't a scene that can be pulled in")
            text = scene.get("text", "") or ""
            return f"include:{target}", Origin(f"the scene '{target}'", text), text, 0, len(text), None
        widget = self.widgets[name]
        for arg in args:
            _literal(arg)
        return (f"widget:{name}", Origin(f"the widget {name} (scene '{widget.scene}')", widget.text),
                widget.text, widget.start, widget.end, args)

    def expand(self, text: str, start: int, end: int, key: Optional[str], args: Optional[list],
               chain: tuple, call: Optional[int], pieces: list, origins: dict) -> None:
        """Appends text[start:end], pasted, to pieces as (text, origin key,
        position there, length there, outermost call position). At the top
        (key None) a call that can't be pasted is reported and kept as
        written; inside pasted text it makes the outermost call fail."""

        def copy(a: int, b: int) -> None:
            if b > a:
                pieces.append((text[a:b], key, a, b - a, call if key else a))

        def put(value: str, at: int, length: int) -> None:
            pieces.append((value, key, at, length, call if key else at))

        i = copied = start
        while i < end:
            m = _SCAN.search(text, i, end)
            if not m:
                break
            j, token = m.start(), m.group(0)
            if token == "<<":
                close = _macro_end(text, j + 2)
                name_m = _MACRO_NAME.match(text, j + 2)
                if close < 0 or close + 2 > end or not name_m or name_m.end() > close:
                    i = j + 2
                    continue
                tag_end, name = close + 2, name_m.group(2)
                raw = text[name_m.end():close]
                if name_m.group(1) != "/" and (name == "include" or name in self.widgets):
                    inner: list = []
                    try:
                        here = _substitute(raw, args) if args is not None else raw
                        sub_key, origin, sub_text, a, b, sub_args = self.resolve(name, here)
                        if sub_key in chain:
                            raise CantPaste("it calls itself")
                        if len(chain) >= MAX_DEPTH:
                            raise CantPaste(f"widgets and includes go at most {MAX_DEPTH} deep")
                        self.expand(sub_text, a, b, sub_key, sub_args, chain + (sub_key,),
                                    call if key else j, inner, origins)
                    except CantPaste as ex:
                        if key is not None:
                            raise
                        self.findings.append((self.scene, text.count("\n", 0, j) + 1, story_rules.UNSUPPORTED,
                                              f"<<{name}>> can't be pasted in: {ex}"))
                        i = tag_end
                        continue
                    copy(copied, j)
                    origins[sub_key] = origin
                    pieces.extend(inner)
                    if name == "include":
                        self.included.add(sub_key.split(":", 1)[1])
                    i = copied = tag_end
                    continue
                if args is not None and ("_args" in text[j:tag_end] or "$args" in text[j:tag_end]):
                    copy(copied, j)
                    put(_substitute(text[j:tag_end], args), j, tag_end - j)
                    copied = tag_end
                i = tag_end
                continue
            if token == "[[":
                try:
                    _, link_end = _parse_link(text, j)
                except _Refused:
                    i = j + 2
                    continue
                if args is not None and ("_args" in text[j:link_end] or "$args" in text[j:link_end]):
                    raise CantPaste("_args stands in a link")
                i = link_end
                continue
            if token.lower() == "$args":
                if args is not None:
                    raise CantPaste(_OLD_ARGS)
                i = j + 5
                continue
            if token.lower() == "_args":
                if args is None:
                    i = j + 5
                    continue
                arg = _ARG.match(text, j)
                if not arg:
                    raise CantPaste("it uses _args other than as _args[0], _args[1]...")
                index = int(arg.group(1))
                if index >= len(args):
                    raise CantPaste(f"_args[{index}] isn't given")
                copy(copied, j)
                # SugarCube prints a naked _args[0]; so does <<print>>.
                put(f"<<print {_literal(args[index])}>>", j, arg.end() - j)
                i = copied = arg.end()
                continue
            kept = next((k for k in (p.match(text, j) for p in _KEEP_AS_IS) if k), None)
            i = kept.end() if kept and kept.end() <= end else j + len(token)
        copy(copied, end)

    def paste(self, name: str, text: str, header: str = "", footer: str = "") -> tuple:
        """(pasted text, SourceMap or None) of one scene."""
        self.scene = name
        origins: dict = {}
        pieces: list = []
        for part, part_text in ((HEADER, header), (None, text), (FOOTER, footer)):
            if part is None:
                self.expand(text, 0, len(text), None, None, (), None, pieces, origins)
            elif part_text:
                key = f"include:{part}"
                origins[key] = Origin(f"the scene '{part}'", part_text)
                # Already pasted once on its own (paste_story), so this can't fail.
                self.expand(part_text, 0, len(part_text), key, None, (key,), 0 if part == HEADER else len(text),
                            pieces, origins)
        if not origins:
            return text, None
        source = SourceMap(text, origins)
        pos = 0
        for value, key, at, length, call in pieces:
            source.runs.append((pos, pos + len(value), key, at, length, call))
            pos += len(value)
        return "".join(p[0] for p in pieces), source

    def frame_part(self, name: str) -> str:
        """PassageHeader's or PassageFooter's text when it can be put around
        every scene: pasted on its own first, so a call in it that can't be
        pasted keeps it out (it then waits, as before)."""
        scene = self.by_name.get(name)
        if scene is None:
            return ""
        text = scene.get("text", "") or ""
        key = f"include:{name}"
        try:
            self.expand(text, 0, len(text), key, None, (key,), 0, [], {})
        except CantPaste as ex:
            self.findings.append((name, None, story_rules.UNSUPPORTED, f"can't be put around every scene: {ex}"))
            return ""
        return text


def _ways_on(text: str, name: str) -> set:
    """Every scene a scene's text leads to: links, image links and the ways
    on its commands write (as the structure rules read them)."""
    targets = {_link_target(body) for body in _LINK_RE.findall(text)}
    targets |= {_link_target(body) for body in _IMG_LINK_RE.findall(text)}
    targets |= set(story_rules.macro_exits(name, text))
    return targets


def paste_story(passages: list, start_id: str = "") -> Pasted:
    """The story with its widgets, includes, PassageHeader and PassageFooter
    pasted in. Removed from it: widget scenes that hold only widgets that can
    be pasted, PassageHeader/PassageFooter once put around every scene, and
    scenes only pulled in with <<include>> that nothing leads to."""
    paster = _Paster(passages)
    removed: set = set()
    for p in passages:
        if any(str(t).lower() == "widget" for t in p.get("tags") or []) and paster.read_widgets(p):
            removed.add(p.get("name", ""))
    header = paster.frame_part(HEADER)
    footer = paster.frame_part(FOOTER)
    if header or HEADER in paster.by_name and not (paster.by_name[HEADER].get("text") or "").strip():
        removed.add(HEADER)
    if footer or FOOTER in paster.by_name and not (paster.by_name[FOOTER].get("text") or "").strip():
        removed.add(FOOTER)

    out: list = []
    sources: dict = {}
    total = 0
    for p in passages:
        name = p.get("name", "")
        if name in removed:
            continue
        text = p.get("text", "") or ""
        tags = {str(t).lower() for t in p.get("tags") or []}
        shown = not (name in _NOT_SHOWN or name in story_rules.REFUSED_PASSAGES or tags & story_rules.NON_SCENE_TAGS)
        if name in _NOT_SHOWN or tags & story_rules.NON_SCENE_TAGS:
            pasted, source = text, None
        else:
            pasted, source = paster.paste(name, text, header if shown else "", footer if shown else "")
        if len(pasted) > MAX_SCENE_CHARS and source is not None:
            paster.findings.append((name, None, story_rules.UNSUPPORTED,
                                    f"with its widgets and includes pasted in it would hold {len(pasted) // 1024} KB "
                                    f"of text - at most {MAX_SCENE_CHARS // 1024} KB"))
            pasted, source = text, None
        total += len(pasted)
        if source is not None:
            sources[name] = source
        out.append({**p, "text": pasted} if pasted != text else p)

    # A scene only pulled in, that nothing leads to, is a part of others, not a
    # scene of its own: it is played where it is pasted.
    start_name = next((p.get("name", "") for p in passages if p.get("id") == start_id), "")
    leads_to: set = set()
    for p in out:
        leads_to |= _ways_on(p.get("text", "") or "", p.get("name", ""))
    keep = leads_to | {start_name, "StoryInit", "Retreat", "LastResort", TEST_CHARACTERS_PASSAGE}
    parts = {n for n in paster.included if n not in keep}
    if parts:
        out = [p for p in out if p.get("name", "") not in parts]
        for n in parts:
            sources.pop(n, None)
    removed |= parts

    if total > MAX_STORY_CHARS:
        paster.findings.append((None, None, story_rules.BLOCK,
                                f"The story with its widgets and includes pasted in holds {total // 1024} KB of text "
                                f"- at most {MAX_STORY_CHARS // 1024} KB"))
    return Pasted(out, sources, paster.findings, bool(sources or removed))
