"""Square-bracket markup ([[links]], [img[...]]), macro arguments and random
jumps, read the way SugarCube's wikifier reads them."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from backend.story_rules.expression import _BAD_CHARACTERS, _COMMENT_IN_COMMAND
from backend.story_rules.vocabulary import _IMAGE_OPEN, _check_quoted, _Refused

# ── Square-bracket markup: [[links]] and [img[...]] ──────────────────────────


@dataclass
class _Link:
    text: Optional[str]
    target: str
    setter: Optional[str]


def _link_parts(body: str) -> tuple:
    """(text or None, target) of a link body, split the way
    twine_graph._link_target finds the target."""
    if "|" in body:
        text, target = body.split("|", 1)
    elif "->" in body:
        text, target = body.split("->", 1)
    elif "<-" in body:
        target, text = body.split("<-", 1)
    else:
        return None, body.strip()
    return text.strip(), target.strip()


def _component_end(s: str, start: int, what: str) -> int:
    """Index of the ] that closes one [ ] component; refuses a line break or [."""
    end = s.find("]", start)
    if end < 0:
        raise _Refused(f"the {what} isn't closed with ]]")
    part = s[start:end]
    if "\n" in part:
        raise _Refused(f"a {what} stays on one line")
    if "[" in part:
        raise _Refused(f"a {what} can't contain [")
    return end


def _parse_link(s: str, i: int) -> tuple:
    """A [[link]] starting at s[i]: (_Link, index after it)."""
    end = _component_end(s, i + 2, "link")
    body = s[i + 2:end]
    setter = None
    if s.startswith("][", end):
        setter_end = _component_end(s, end + 2, "link")
        setter = s[end + 2:setter_end]
        end = setter_end
    if not s.startswith("]]", end):
        raise _Refused("a link is written [[Text|Scene]] or [[Text|Scene][$x to 1]]")
    text, target = _link_parts(body)
    return _Link(text, target, setter), end + 2


def _parse_image(s: str, i: int) -> tuple:
    """An [img[...]] starting at s[i]: (setter or None, index after it). The
    source and the link target are checked by backend.submission."""
    pos = _IMAGE_OPEN.match(s, i).end()
    end = _component_end(s, pos, "image")
    setter = None
    parts = 0
    while s.startswith("][", end):
        parts += 1
        if parts > 2:
            raise _Refused("an image is written [img[file]] or [img[file][Scene]]")
        part_end = _component_end(s, end + 2, "image")
        if parts == 2:
            setter = s[end + 2:part_end]
        end = part_end
    if not s.startswith("]]", end):
        raise _Refused("an image is written [img[file]] or [img[file][Scene]]")
    return setter, end + 2


# ── Macro arguments ──────────────────────────────────────────────────────────


def _macro_end(s: str, start: int) -> int:
    """Index of the >> that ends a macro tag, read like SugarCube's lexer:
    quotes and [ ] brackets are skipped. -1 when it isn't closed."""
    i, depth, n = start, 0, len(s)
    while i < n:
        ch = s[i]
        if ch in "\"'`":
            i += 1
            while i < n and s[i] != ch:
                i += 2 if s[i] == "\\" else 1
        elif ch == "[":
            depth += 1
        elif ch == "]":
            depth = max(0, depth - 1)
        elif ch == ">" and depth == 0 and s.startswith(">>", i):
            return i
        i += 1
    return -1


# A bare word starts with a letter and may hold digits and _ (a skill such as
# climb_up): SugarCube passes such a word to a command as text, since only a
# word starting with $ or _ is a variable.
_ARGUMENT_WORD = re.compile(r"-?\d+(?:\.\d+)?(?![\w.])|[A-Za-z][A-Za-z0-9_]*(?![\w$.])")


def _macro_arguments(raw: str) -> list:
    """The written-out arguments of a command: ("str", text), ("num", n),
    ("word", w) or ("link", _Link). Variables, backquotes and the like refused."""
    if "<!--" in raw:
        raise _Refused(_COMMENT_IN_COMMAND)
    out = []
    i, n = 0, len(raw)
    while i < n:
        ch = raw[i]
        if ch.isspace():
            i += 1
            continue
        if ch in "\"'":
            end = raw.find(ch, i + 1)
            if end < 0:
                raise _Refused("a quote isn't closed")
            out.append(("str", raw[i + 1:end]))
            i = end + 1
        elif raw.startswith("[[", i):
            link, i = _parse_link(raw, i)
            out.append(("link", link))
        elif ch == "`":
            raise _Refused("backquotes run program code - write the value out")
        elif ch in "$_":
            raise _Refused("write the value out here - a variable can't be used")
        else:
            m = _ARGUMENT_WORD.match(raw, i)
            if not m:
                raise _Refused(_BAD_CHARACTERS.get(ch, f"unexpected '{ch}'"))
            word = m.group(0)
            out.append(("word" if word[0].isalpha() else "num", word))
            i = m.end()
        if i < n and not raw[i].isspace():
            raise _Refused(f"unexpected '{raw[i]}' - separate the values with spaces")
    return out


def _literal_value(arg: tuple, what: str) -> None:
    """A choice's value: quoted text, a number, true or false."""
    kind, value = arg
    if kind == "str":
        _check_quoted(value)
    elif kind == "num" or (kind == "word" and value in ("true", "false")):
        pass
    else:
        raise _Refused(f'{what} is written out: quoted text, a number, true or false, like "north"')


# ── Random jumps ─────────────────────────────────────────────────────────────

# <<goto>> picks a scene at random only in these two shapes, in backquotes
# (SugarCube reads a macro argument as an expression only between backquotes;
# written plainly, `either("P1",` is taken as a scene name). Nothing but
# literal scene names and whole numbers stands inside, so every scene the
# jump can reach is known without running the story.
_GOTO_EITHER = re.compile(r'either\(\s*("[^"]*"(?:\s*,\s*"[^"]*")+)\s*\)')
_GOTO_RANGE = re.compile(r'"([^"]*)"\s*\+\s*random\(\s*(\d{1,4})\s*,\s*(\d{1,4})\s*\)')
GOTO_RANGE_MAX = 200
_GOTO_FORMS = (
    '<<goto>> takes a scene name in quotes, like <<goto "Cave">>, or picks one at random in backquotes: '
    '<<goto `either("P1", "P7", "P8")`>> or <<goto `"P" + random(1, 30)`>>'
)


def _random_goto_targets(argument: str) -> list:
    """Every scene a backquoted random <<goto>> can reach, or _Refused."""
    if len(argument) < 2 or not argument.endswith("`") or "`" in argument[1:-1]:
        raise _Refused(_GOTO_FORMS)
    inner = argument[1:-1].strip()
    m = _GOTO_EITHER.fullmatch(inner)
    if m:
        names = re.findall(r'"([^"]*)"', m.group(1))
        for name in names:
            _check_quoted(name)
            if not name.strip():
                raise _Refused("either() lists scene names, never an empty one")
        if len(set(names)) != len(names):
            raise _Refused("either() lists each scene once - every scene listed is equally likely")
        return names
    m = _GOTO_RANGE.fullmatch(inner)
    if m:
        prefix, low, high = m.group(1), int(m.group(2)), int(m.group(3))
        _check_quoted(prefix)
        if low >= high:
            raise _Refused('random(low, high) needs a lower number first, like <<goto `"P" + random(1, 30)`>>')
        if high - low + 1 > GOTO_RANGE_MAX:
            raise _Refused(f"a random jump reaches at most {GOTO_RANGE_MAX} scenes")
        return [f"{prefix}{n}" for n in range(low, high + 1)]
    raise _Refused(_GOTO_FORMS)
