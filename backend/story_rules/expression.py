"""One TwineScript expression, typed as it is parsed (<<set>>, <<if>>, a link's
setter): the tokens and the grammar docs/STORY-RULES.md allows."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Optional

from backend import story_genres as _story_genres
from backend.story_rules.vocabulary import (
    _CODE,
    _ENDING_EXAMPLE,
    _ENDING_VALUES,
    _ENDING_VARIABLE,
    _ENGINE_WORDS,
    _FOLLOWS_VARIABLE,
    _PARTY_VARIABLES,
    _SCENE_META_VARIABLE,
    BLOCK,
    ENDING_NAME_MAX,
    ENDINGS_EXAMPLE,
    ENDINGS_VARIABLE,
    EQUIPMENT_FIELD,
    EQUIPMENT_IDS,
    GENRES_EXAMPLE,
    GENRES_MAX,
    GENRES_MIN,
    GENRES_VARIABLE,
    LEGEND_CHANGE_MAX,
    LEGEND_FIELDS,
    LIST_FIELDS,
    NAME_FIELDS,
    NUMBER_FIELDS,
    PARTY_MAX,
    RECORDED_KINDS,
    SYSTEM_MEMBERS,
    SYSTEM_WORDS,
    _check_quoted,
    _Refused,
    _system_word,
    ending_kind,
    list_values,
)

if TYPE_CHECKING:
    from backend.story_rules.scene import _Scene

# ── Expressions ──────────────────────────────────────────────────────────────

NUM, STR, BOOL, ANY, LIST, CHAR, PARTY, NAME, ENUM, EQUIP, MAP = (
    "number", "text", "true/false", "value", "list", "character", "party", "name", "fixed list", "equipment",
    "map",
)

_TOKEN = re.compile(
    r"(?P<ws>\s+)"
    r"|(?P<bad>\+\+|--|===|!==|&&|\|\||\*\*|=>|\?\.|\?\?)"
    r"|(?P<num>\d+(?:\.\d+)?(?![\w.]))"
    r"|(?P<str>\"[^\"\n]*\"|'[^'\n]*')"
    r"|(?P<var>\$[A-Za-z_][A-Za-z0-9_]*(?![\w$]))"
    r"|(?P<tmp>_[A-Za-z][A-Za-z0-9_]*(?![\w$]))"
    r"|(?P<word>[A-Za-z][A-Za-z0-9_]*(?![\w$]))"
    # A single = sets a value, like to, but only in <<set>> and a link's [ ] part.
    r"|(?P<op>\+=|-=|\*=|/=|==|!=|>=|<=|[-+*/%<>()\[\],.=])"
)
_BAD_TOKENS = {
    "++": "++ isn't accepted - write $x += 1",
    "--": "-- isn't accepted - write $x -= 1",
    "===": "use is to compare", "!==": "use isnot to compare",
    "&&": "use and", "||": "use or", "**": "** isn't accepted - multiply instead",
    "=>": f"=> {_CODE}", "?.": "?. isn't accepted", "??": "?? isn't accepted",
}
_BAD_CHARACTERS = {
    "=": "use to to set a value (<<set $gold to 5>>) and is to compare (<<if $gold is 5>>)",
    "!": "use not, like <<if not $cursed>>",
    "&": "use and", "|": "use or",
    "`": "backquotes run program code",
    "{": "{ } aren't accepted - lists are written with [ ] in StoryInit",
    "}": "{ } aren't accepted",
    ";": "; isn't accepted - separate changes with a comma, like <<set $a to 1, $b to 2>>",
    "?": "? : isn't accepted - use <<if>>",
    ":": 'a colon isn\'t accepted here - inside quotes it\'s fine, like "success:met_queen"; '
         "to choose between two values, use <<if>>",
    "\\": "\\ isn't accepted",
    "\"": "a quote isn't closed", "'": "a quote isn't closed",
    "@": "@ isn't accepted", "#": "# isn't accepted", "~": "~ isn't accepted", "^": "^ isn't accepted",
}
_EQUALS_OUTSIDE_SET = (
    "= only sets a value, in <<set>> or a link's [ ] part - to compare, use is, like <<if $gold is 5>>"
)
_COMPARE_WORDS = frozenset({"is", "isnot", "gt", "gte", "lt", "lte"})
_COMPARE_OPS = frozenset({"==", "!=", ">", ">=", "<", "<="})
_EQUALITY = frozenset({"is", "isnot", "==", "!="})
_KEYWORDS = frozenset({"to", "and", "or", "not", "range"}) | _COMPARE_WORDS
_FUNCTIONS = frozenset({"random", "either", "visited"})


@dataclass
class _Tok:
    kind: str
    value: str


@dataclass
class _Val:
    type: str
    literal: object = None
    field: Optional[str] = None
    target: Optional[tuple] = None
    who: str = ""


_COMMENT_IN_COMMAND = "comments go outside a command, like <<set $gold to 5>> <!-- a note -->"


_SET_TO = r"(?:\s+to\b|\s*=(?!=))"  # <<set $x to ...>> or <<set $x = ...>>
# The platform's values a story never removes (<<unset>>).
_PLATFORM_VALUE_RE = re.compile(r"\$(?:isEnding|follows|char|lead|meta_\w*)(?![\w$])")
# <<set $isEnding to ...>>
_ENDING_SET = re.compile(rf"\s*\$isEnding{_SET_TO}")


def _tokens(source: str) -> list:
    if "<!--" in source:
        raise _Refused(_COMMENT_IN_COMMAND)
    out = []
    pos = 0
    while pos < len(source):
        m = _TOKEN.match(source, pos)
        if not m:
            ch = source[pos]
            raise _Refused(_BAD_CHARACTERS.get(ch, f"'{ch}' isn't accepted here"))
        kind = m.lastgroup
        if kind == "bad":
            raise _Refused(_BAD_TOKENS[m.group(0)])
        if kind != "ws":
            out.append(_Tok(kind, m.group(0)))
        pos = m.end()
    out.append(_Tok("end", ""))
    return out


class _Expression:
    """One TwineScript expression, typed as it is parsed. Raises _Refused."""

    def __init__(self, source: str, scene: "_Scene"):
        try:
            self.toks = _tokens(source)
        except _Refused as refused:
            if not _ENDING_SET.match(source):
                raise
            # An ending the check can't read is still an ending scene (no
            # "dead end without $isEnding" on top), and refused as an ending.
            scene.ends = True
            raise _Refused(str(refused), BLOCK) from None
        self.i = 0
        self.scene = scene

    # -- token helpers --

    def peek(self) -> _Tok:
        return self.toks[self.i]

    def take(self) -> _Tok:
        tok = self.toks[self.i]
        if tok.kind != "end":
            self.i += 1
        return tok

    def at(self, kind: str, value: Optional[str] = None) -> bool:
        tok = self.toks[self.i]
        return tok.kind == kind and (value is None or tok.value == value)

    def expect(self, kind: str, value: str, what: str) -> None:
        if not self.at(kind, value):
            self.stray_equals()
            found = self.peek().value or "the end"
            raise _Refused(f"expected {what} (found '{found}')")
        self.take()

    def done(self) -> None:
        if not self.at("end"):
            self.stray_equals()
            raise _Refused(f"unexpected '{self.peek().value}'")

    def stray_equals(self) -> None:
        """= sets a value only in <<set>> and a link's [ ] part. In a
        condition SugarCube would set the value instead of comparing it, and
        the condition would always be true."""
        if self.at("op", "="):
            raise _Refused(_EQUALS_OUTSIDE_SET)

    # -- entry points --

    def assignments(self) -> None:
        while True:
            self.assignment()
            if self.at("op", ","):
                self.take()
                continue
            break
        self.done()

    def condition(self) -> None:
        value = self.expression()
        self.done()
        self.require_value(value, "in a condition")

    def printable(self) -> None:
        value = self.expression()
        self.done()
        if value.type in (NAME, ENUM):
            return  # a character's name or fixed-list value, printed on its own
        self.require_value(value, "in <<print>>")

    def switch_value(self) -> Optional[str]:
        value = self.expression()
        self.done()
        if value.type == ENUM:
            return value.field
        self.require_value(value, "in <<switch>>")
        return None

    # -- assignment --

    def assignment(self) -> None:
        target = self.postfix(self.primary())
        tok = self.take()
        if (tok.kind == "word" and tok.value == "to") or (tok.kind == "op" and tok.value == "="):
            op = "to"  # <<set $gold = 5>> is the same as <<set $gold to 5>>
        elif tok.kind == "op" and tok.value in ("+=", "-=", "*=", "/="):
            op = tok.value
        else:
            raise _Refused(
                "set a value with to (or =), += or -=, like <<set $gold to 5>> or <<set $gold += 1>> "
                f"(found '{tok.value or 'the end'}')"
            )
        if target.target == ("story", GENRES_VARIABLE):
            self.scene.genres_seen = True  # even when refused: no "must list" on top
        if op == "to" and self.at("op", "[") and target.target == ("story", ENDINGS_VARIABLE):
            value = self.endings_list()
        elif op == "to" and self.at("op", "[") and target.target == ("story", GENRES_VARIABLE):
            value = self.genres_list()
        elif op == "to" and self.at("op", "["):
            value = self.list_literal(target)
        else:
            value = self.expression()
            self.require_value(value, "in <<set>>")
        self.check_target(target, op, value)

    def list_literal(self, target: _Val) -> _Val:
        self.take()  # [
        if not self.scene.is_init or not (target.target and target.target[0] == "story"):
            raise _Refused(
                'lists are created only in StoryInit, as a story variable, like <<set $inventory to ["rope", "torch"]>>'
            )
        if not self.at("op", "]"):
            while True:
                item = self.unary()
                if item.literal is None or item.type not in (NUM, STR, BOOL):
                    raise _Refused('a list holds written-out values, like ["rope", "torch"] or [1, 2, 3]')
                if not self.at("op", ","):
                    break
                self.take()
        self.expect("op", "]", "] to close the list")
        return _Val(LIST)

    def endings_list(self) -> _Val:
        """$meta_endings in StoryInit: every success and failure ending once
        (the Retreat story's too), as words - ["success:title:won_baron_title",
        "failure:ran_away"]. Platform data, so every problem refuses the
        submit."""
        if not self.scene.is_init:
            raise _Refused(f"${ENDINGS_VARIABLE} is set in StoryInit", BLOCK)
        self.take()  # [
        declared: list = []
        while not self.at("op", "]"):
            tok = self.take()
            if tok.kind != "str":
                raise _Refused(f"$meta_endings lists each ending in quotes, like {ENDINGS_EXAMPLE}", BLOCK)
            tag = tok.value[1:-1]
            if ending_kind(tag) not in RECORDED_KINDS:
                raise _Refused(
                    f'"{tag}" isn\'t a success or failure ending - each is "success" or "failure", then a '
                    "group and a name, or only a name, after colons: letters, digits, _ or -, starting "
                    f"with a letter, at most {ENDING_NAME_MAX} each, like {ENDINGS_EXAMPLE} "
                    "(lastresort isn't listed)",
                    BLOCK,
                )
            if tag in declared:
                raise _Refused(f'"{tag}" is listed twice in $meta_endings', BLOCK)
            declared.append(tag)
            if not self.at("op", ","):
                break
            self.take()
        self.expect("op", "]", "] to close $meta_endings")
        # A follow-up may name a group, so a named ending is never also a
        # group: "success:title" and "success:title:won_baron_title" can't both
        # be. A plain "success" next to named ones is fine - "<id>:success" in
        # a follow-up already means any success.
        for tag in declared:
            if ":" not in tag:
                continue
            inside = [other for other in declared if other.startswith(tag + ":")]
            if inside:
                raise _Refused(
                    f'"{tag}" is both an ending and the group of "{inside[0]}" - give it its own name, '
                    f'like "{tag}:other"',
                    BLOCK,
                )
        return _Val(MAP, literal=declared)

    def genres_list(self) -> _Val:
        """$meta_genres in StoryInit: 1 to 5 genres from the genre list, each
        once, like ["adventure", "mystery"]. Platform data shown to players,
        so every problem refuses the submit."""
        if not self.scene.is_init:
            raise _Refused(f"${GENRES_VARIABLE} is set in StoryInit", BLOCK)
        self.take()  # [
        genres: list = []
        while not self.at("op", "]"):
            tok = self.take()
            if tok.kind != "str":
                raise _Refused(f"$meta_genres lists each genre in quotes, like {GENRES_EXAMPLE}", BLOCK)
            genre = tok.value[1:-1].strip().lower()
            if not _story_genres.is_genre(genre):
                raise _Refused(
                    f'"{tok.value[1:-1]}" isn\'t on the genre list (Story Tags in the Library) - pick from it, '
                    f'or "other", like {GENRES_EXAMPLE}',
                    BLOCK,
                )
            if genre in genres:
                raise _Refused(f'"{genre}" is listed twice in $meta_genres', BLOCK)
            genres.append(genre)
            if not self.at("op", ","):
                break
            self.take()
        self.expect("op", "]", "] to close $meta_genres")
        if not GENRES_MIN <= len(genres) <= GENRES_MAX:
            raise _Refused(
                f"$meta_genres lists {GENRES_MIN} to {GENRES_MAX} genres (found {len(genres)}), like {GENRES_EXAMPLE}",
                BLOCK,
            )
        return _Val(LIST, literal=genres)

    def check_target(self, target: _Val, op: str, value: _Val) -> None:
        kind, name = target.target if target.target else (None, None)
        # What a story may change is a game rule: always refused (BLOCK).
        if kind == "party":
            raise _Refused("the server sets the party - $char and $lead are never set", BLOCK)
        if kind == "story":
            if name in _PARTY_VARIABLES:
                raise _Refused(f"the server sets the party - ${name} is never set", BLOCK)
            if name == _FOLLOWS_VARIABLE:
                raise _Refused(
                    "the platform sets $follows to the ending that opened a follow-up story - "
                    "a story only reads it",
                    BLOCK,
                )
            if name == _ENDING_VARIABLE:
                self.scene.ends = True
                if self.scene.is_init:
                    raise _Refused("StoryInit never ends the story - an ending scene sets $isEnding", BLOCK)
                if self.scene.in_setter or self.scene.in_action():
                    # Set by a click, the ending would depend on what the
                    # player does in the scene, not on the scene reached.
                    raise _Refused(
                        "an ending is set when its scene is shown, never by a click - set it in the ending "
                        f"scene's own text (an <<if>> is fine), like {_ENDING_EXAMPLE}",
                        BLOCK,
                    )
                if not (op == "to" and value.type == STR and ending_kind(value.literal)):
                    raise _Refused(_ENDING_VALUES, BLOCK)
                self.scene.endings.append(value.literal)
                self.scene.ending_paths.append(self.scene.branch_path())
            elif name == _SCENE_META_VARIABLE and not self.scene.is_init:
                self.scene.sets_run_away = True  # never in the Retreat story (backend.submission)
                # Run away is switched off for one whole scene at a time (the
                # user, 2026-12-10): the engine sets it back to true as each
                # scene starts, and the submit check refuses two such scenes in
                # a row (backend.submission), so a player is never held past one
                # scene. Never inside an <<if>> (the user, 2026-12-12): a scene
                # switches it off or doesn't, and an ambush that only sometimes
                # happens is a scene of its own.
                if self.scene.in_setter or self.scene.in_action():
                    raise _Refused(
                        "Run away is switched off only for the scene that's shown - set $meta_allowRunAway in "
                        "the scene's own text, never by a click",
                        BLOCK,
                    )
                if self.scene.branch_path():
                    raise _Refused(
                        "$meta_allowRunAway is set for the whole scene, never inside an <<if>> or <<switch>> - "
                        "to switch Run away off only sometimes, lead to a scene of its own that switches it off, "
                        "like <<if $ambush>>[[Go on|Ambush]]<<else>>[[Go on|Road]]<</if>>",
                        BLOCK,
                    )
                if not (op == "to" and value.type == BOOL and value.literal is not None):
                    raise _Refused("$meta_allowRunAway is set to true or false, like <<set $meta_allowRunAway to false>>",
                                   BLOCK)
                if value.literal is False:
                    self.scene.locks_run_away = True
            elif name.startswith("meta_") and name != _SCENE_META_VARIABLE and not self.scene.is_init:
                raise _Refused(f"${name} is set in StoryInit", BLOCK)
            elif name == ENDINGS_VARIABLE:
                if not (op == "to" and value.type == MAP):
                    raise _Refused(
                        f"$meta_endings lists every success and failure ending, like {ENDINGS_EXAMPLE}",
                        BLOCK,
                    )
                if self.scene.declared_endings is not None:
                    raise _Refused("$meta_endings is set once in StoryInit", BLOCK)
                self.scene.declared_endings = value.literal
            elif name == GENRES_VARIABLE:
                if not (op == "to" and value.type == LIST and isinstance(value.literal, list)):
                    raise _Refused(f"$meta_genres is a list of genres, like {GENRES_EXAMPLE}", BLOCK)
                if self.scene.genres is not None:
                    raise _Refused("$meta_genres is set once in StoryInit", BLOCK)
                self.scene.genres = value.literal
        elif kind == "temp":
            pass
        elif kind == "legend":
            if op not in ("+=", "-="):
                raise _Refused(
                    f"Legend changes only with += or -= and a whole number, like <<set {target.who}.{name} += 3>>",
                    BLOCK,
                )
            amount = value.literal
            if not (value.type == NUM and isinstance(amount, int) and 0 < amount <= LEGEND_CHANGE_MAX):
                raise _Refused(
                    f"a Legend change is a whole number from 1 to {LEGEND_CHANGE_MAX}, "
                    f"like <<set {target.who}.{name} += 3>>",
                    BLOCK,
                )
            self.scene.legend.append((name, amount))
        elif kind == "attribute":
            raise _Refused(
                f"{target.who}.{name} only changes through the platform's checks and fights - "
                "a story changes only the characters' Legend",
                BLOCK,
            )
        elif kind == "character":
            raise _Refused(
                f"{target.who}.{name} can't be changed - a story changes only the characters' Legend", BLOCK
            )
        elif kind in ("loopchar", "loopindex"):
            raise _Refused(f"{name} belongs to the <<for>> loop and can't be set")
        else:
            raise _Refused("only a variable or a character's Legend value can be set, like <<set $gold to 5>>")

    # -- values --

    def require_value(self, value: _Val, where: str) -> None:
        """Refuse what may only be printed, compared with a quoted value or checked."""
        if value.type in (CHAR, PARTY):
            raise _Refused(
                f"a whole character can't be used {where} - use one of its values, like {value.who or '$lead'}.might"
            )
        if value.type == NAME:
            raise _Refused(
                f"names only appear in scene text, printed on their own, like <<print {value.who}.{value.field}>> "
                f"or {value.who}.{value.field} draws her sword."
            )
        if value.type == ENUM:
            raise _Refused(
                f"{value.who}.{value.field} can only be printed or compared with a quoted value, "
                f'like <<if {value.who}.{value.field} is "{self.example_value(value.field)}">>'
            )
        if value.type == EQUIP:
            raise _Refused(
                f'equipment is only checked with .includes("item"), like {value.who}.equipment.includes("rope")'
            )
        if value.type == LIST:
            raise _Refused('lists are created only in StoryInit, like <<set $inventory to ["rope", "torch"]>>')

    @staticmethod
    def example_value(field_name: str) -> str:
        values = list_values(field_name)
        return sorted(values)[0] if values else "warrior"

    def expression(self) -> _Val:
        return self.or_()

    def or_(self) -> _Val:
        left = self.and_()
        while self.at("word", "or"):
            self.take()
            right = self.and_()
            self.require_value(left, "with or")
            self.require_value(right, "with or")
            left = _Val(BOOL)
        return left

    def and_(self) -> _Val:
        left = self.not_()
        while self.at("word", "and"):
            self.take()
            right = self.not_()
            self.require_value(left, "with and")
            self.require_value(right, "with and")
            left = _Val(BOOL)
        return left

    def not_(self) -> _Val:
        if self.at("word", "not"):
            self.take()
            value = self.not_()
            self.require_value(value, "with not")
            return _Val(BOOL)
        return self.comparison()

    def comparison_op(self) -> Optional[str]:
        tok = self.peek()
        if (tok.kind == "word" and tok.value in _COMPARE_WORDS) or (tok.kind == "op" and tok.value in _COMPARE_OPS):
            return tok.value
        return None

    def comparison(self) -> _Val:
        left = self.additive()
        op = self.comparison_op()
        if op is None:
            return left
        self.take()
        right = self.additive()
        self.compare(left, op, right)
        if self.comparison_op():
            raise _Refused("compare two values at a time - join comparisons with and, like $a gt 1 and $a lt 5")
        return _Val(BOOL)

    def compare(self, left: _Val, op: str, right: _Val) -> None:
        for one, other in ((left, right), (right, left)):
            if one.type == ENUM:
                if op not in _EQUALITY:
                    raise _Refused(f"{one.who}.{one.field} is compared with is or isnot")
                if other.type != STR or other.literal is None:
                    raise _Refused(
                        f"{one.who}.{one.field} is compared with a quoted value, "
                        f'like {one.who}.{one.field} is "{self.example_value(one.field)}"'
                    )
                values = list_values(one.field)
                if values is not None and other.literal not in values:
                    raise _Refused(
                        f"\"{other.literal}\" isn't a {one.field} in the game - "
                        f"for example \"{self.example_value(one.field)}\""
                    )
                return
        self.require_value(left, "in a comparison")
        self.require_value(right, "in a comparison")

    def additive(self) -> _Val:
        left = self.multiplicative()
        while self.at("op", "+") or self.at("op", "-"):
            op = self.take().value
            right = self.multiplicative()
            self.require_value(left, f"with {op}")
            self.require_value(right, f"with {op}")
            left = _Val(ANY if op == "+" else NUM)
        return left

    def multiplicative(self) -> _Val:
        left = self.unary()
        while self.at("op", "*") or self.at("op", "/") or self.at("op", "%"):
            op = self.take().value
            right = self.unary()
            self.require_value(left, f"with {op}")
            self.require_value(right, f"with {op}")
            left = _Val(NUM)
        return left

    def unary(self) -> _Val:
        if self.at("op", "-"):
            self.take()
            value = self.unary()
            self.require_value(value, "with -")
            if value.type == NUM and isinstance(value.literal, (int, float)):
                return _Val(NUM, literal=-value.literal)
            return _Val(NUM)
        return self.postfix(self.primary())

    def primary(self) -> _Val:
        tok = self.take()
        if tok.kind == "num":
            return _Val(NUM, literal=float(tok.value) if "." in tok.value else int(tok.value))
        if tok.kind == "str":
            content = tok.value[1:-1]
            _check_quoted(content)
            return _Val(STR, literal=content)
        if tok.kind == "var":
            return self.story_variable(tok.value[1:])
        if tok.kind == "tmp":
            bound = self.scene.loop_binds().get(tok.value)
            if bound == "char":
                return _Val(CHAR, target=("loopchar", tok.value), who=tok.value)
            if bound == "index":
                return _Val(NUM, target=("loopindex", tok.value))
            return _Val(ANY, target=("temp", tok.value))
        if tok.kind == "word":
            if tok.value in ("true", "false"):
                return _Val(BOOL, literal=tok.value == "true")
            if tok.value in _FUNCTIONS:
                return self.function(tok.value)
            if tok.value in _KEYWORDS:
                raise _Refused(f"unexpected '{tok.value}'")
            if tok.value in SYSTEM_WORDS:
                raise _Refused(_system_word(tok.value), BLOCK)
            if tok.value in _ENGINE_WORDS:
                raise _Refused(
                    f"'{tok.value}' reaches the story engine's internals - "
                    "a story uses only its own variables and the characters"
                )
            raise _Refused(
                f"'{tok.value}' isn't a value - put text in quotes (\"{tok.value}\") "
                "and variables after $ ($gold)"
            )
        if tok.kind == "op" and tok.value == "(":
            inner = self.expression()
            self.expect("op", ")", ") to close the bracket")
            return _Val(inner.type, field=inner.field, who=inner.who)
        if tok.kind == "op" and tok.value == "[":
            raise _Refused('lists are created only in StoryInit, like <<set $inventory to ["rope", "torch"]>>')
        if tok.kind == "op" and tok.value in _BAD_CHARACTERS:  # =
            raise _Refused(_BAD_CHARACTERS[tok.value])
        raise _Refused(f"unexpected '{tok.value or 'end'}'")

    def story_variable(self, name: str) -> _Val:
        if name in _PARTY_VARIABLES:
            if self.scene.is_init:
                raise _Refused("StoryInit never contains character data - the server brings in the party")
            if name == "char":
                return _Val(PARTY, target=("party", name), who="$char")
            return _Val(CHAR, target=("party", name), who="$lead")
        if name.startswith("meta_") and name[len("meta_"):] in LEGEND_FIELDS:
            legend_name = name[len("meta_"):]
            raise _Refused(
                f"Legend belongs to each character - use $lead.{legend_name}, like <<set $lead.{legend_name} += 3>>"
            )
        return _Val(ANY, target=("story", name))

    def function(self, name: str) -> _Val:
        self.expect("op", "(", f"( after {name}")
        args = []
        if not self.at("op", ")"):
            while True:
                args.append(self.expression())
                if not self.at("op", ","):
                    break
                self.take()
        self.expect("op", ")", f") to close {name}(...)")
        if name == "visited":
            if len(args) != 1 or args[0].type != STR or args[0].literal is None:
                raise _Refused('visited() takes one scene name in quotes, like visited("Well")')
            self.scene.destinations.append((args[0].literal, False))
            return _Val(NUM)
        for arg in args:
            self.require_value(arg, f"in {name}()")
        if name == "random":
            if len(args) != 2:
                raise _Refused("random() takes the lowest and the highest number, like random(1, 6)")
            return _Val(NUM)
        if not args:
            raise _Refused('either() takes the values to pick from, like either("asleep", "awake")')
        return _Val(ANY)

    def postfix(self, value: _Val) -> _Val:
        while True:
            if self.at("op", "."):
                self.take()
                tok = self.take()
                if tok.kind != "word":
                    raise _Refused(f"expected a name after the dot (found '{tok.value or 'the end'}')")
                value = self.member(value, tok.value)
            elif self.at("op", "["):
                self.take()
                value = self.index(value)
                self.expect("op", "]", "] to close the brackets")
            elif self.at("op", "("):
                raise _Refused("only random(), either(), visited() and .includes() can be called")
            else:
                return value

    def member(self, value: _Val, name: str) -> _Val:
        if name in SYSTEM_MEMBERS:
            raise _Refused(_system_word(f".{name}"), BLOCK)
        if value.type == PARTY:
            if name == "length":
                return _Val(NUM)
            raise _Refused("$char has .length and the characters $char[0] to $char[3]")
        if value.type == CHAR:
            return self.character_field(value, name)
        if value.type == EQUIP and name == "includes":
            arg = self.call_argument("includes")
            if arg.type != STR or arg.literal is None:
                raise _Refused(f'equipment is checked with an item in quotes, like {value.who}.equipment.includes("rope")')
            if arg.literal not in EQUIPMENT_IDS:
                raise _Refused(
                    f'"{arg.literal}" isn\'t an item in the game - write an item\'s id, like "rope" (any rope) '
                    'or "pickaxe_2" (a pickaxe of tier 2 or better)'
                )
            return _Val(BOOL)
        if value.type == ANY and value.literal is None:
            if name == "length":
                return _Val(NUM)
            if name == "includes":
                arg = self.call_argument("includes")
                self.require_value(arg, "in .includes()")
                return _Val(BOOL)
            raise _Refused(f"'.{name}' isn't available - a story variable has .length and .includes(...)")
        raise _Refused(f"'.{name}' can't be used here")

    def call_argument(self, name: str) -> _Val:
        self.expect("op", "(", f"( after .{name}")
        arg = self.expression()
        self.expect("op", ")", f") to close .{name}(...) - it takes one value")
        return arg

    def character_field(self, value: _Val, name: str) -> _Val:
        who = value.who
        if name in NAME_FIELDS:
            return _Val(NAME, field=name, target=("character", name), who=who)
        if name in LIST_FIELDS:
            return _Val(ENUM, field=name, target=("character", name), who=who)
        if name in NUMBER_FIELDS:
            return _Val(NUM, field=name, target=("attribute", name), who=who)
        if name == EQUIPMENT_FIELD:
            return _Val(EQUIP, field=name, target=("character", name), who=who)
        if name in LEGEND_FIELDS:
            return _Val(NUM, field=name, target=("legend", name), who=who)
        raise _Refused(
            f"characters have no value '{name}' - for example might, mercy, firstName or equipment "
            "(see Characters in the story rules)"
        )

    def index(self, value: _Val) -> _Val:
        if value.type == PARTY:
            tok = self.take()
            if tok.kind == "num" and tok.value.isdigit() and int(tok.value) < PARTY_MAX:
                return _Val(CHAR, target=("party", tok.value), who=f"$char[{tok.value}]")
            if tok.kind == "tmp" and self.scene.loop_binds().get(tok.value) == "index":
                return _Val(CHAR, target=("party", tok.value), who=f"$char[{tok.value}]")
            raise _Refused("the characters are $char[0] to $char[3] - or go through them with <<for _i, _c range $char>>")
        if value.type == CHAR:
            tok = self.take()
            if tok.kind == "str":
                return self.character_field(value, tok.value[1:-1])
            raise _Refused(f'a character\'s value is named in quotes, like {value.who}["might"]')
        if value.type == ANY and value.literal is None:
            inner = self.expression()
            self.require_value(inner, "as a list position")
            return _Val(ANY)
        raise _Refused("[ ] can't be used here")
