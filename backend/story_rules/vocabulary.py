"""What the story check knows: the one story format, the character fields a story
reads, the special scenes and tags, the macros and HTML a scene may hold, how
much each finding weighs (BLOCK, CODE, UNSUPPORTED, NOTE), plain text rules."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from backend import legend as _legend
from backend.character_creation import BIRTHSIGNS, GENDERS, NO_PROFESSION, RACE_GROUPS
from backend.items_catalog import ITEM_CATALOG_ENTRIES
from backend.loot import EPIC as EPIC_LOOT, LEVELS as _LOOT_LEVELS, PLACES as _LOOT_PLACES  # noqa: F401
from backend.professions_catalog import PROFESSION_CATEGORIES
from backend.skill_checks import LEVELS as _CHECK_LEVELS, SKILLS as _CHECK_SKILLS

# The one story format the platform runs (the editor's built-in SugarCube, and
# the engine's). A story names it in storyData; nothing else is accepted, so a
# story can't ask for a format the platform doesn't ship.
FORMAT_NAME = "SugarCube"
FORMAT_VERSION = "2.37.3"

# ── Characters ($char, $lead) ────────────────────────────────────────────────

NAME_FIELDS = ("firstName", "lastName", "name")
LIST_FIELDS = ("race", "gender", "birthsign", "class1", "class2", "prof1", "prof2", "prof3")
NUMBER_FIELDS = (
    "might", "agility", "endurance", "precision", "will", "insight", "lore", "presence",
    "classLvl1", "classLvl2", "profLvl1", "profLvl2", "profLvl3",
)
EQUIPMENT_FIELD = "equipment"
LEGEND_FIELDS = _legend.LEGEND_KEYS
PARTY_MAX = 4

ITEM_IDS = frozenset(entry.id for entry in ITEM_CATALOG_ENTRIES)
# A family id ("rope") in .includes() means any tier, an item id ("rope_2")
# that tier or better: the engine lists each carried item with its family id
# and every lower tier (APP_INTEGRATION_HEADLESS.md "Still to align").
ITEM_FAMILY_IDS = frozenset(entry.family_id for entry in ITEM_CATALOG_ENTRIES)
EQUIPMENT_IDS = ITEM_IDS | ITEM_FAMILY_IDS

# Most a story can move one Legend pair for one character, and how many pairs
# it may change at all (docs/STORY-RULES.md "Legend").
LEGEND_POINTS_MAX = 10
LEGEND_PAIRS_MAX = 2
LEGEND_CHANGE_MAX = 100
_PAIR_OF = {name: pair for pair in _legend.LEGEND_PAIRS for name in pair}


def list_values(field_name: str) -> Optional[frozenset]:
    """The values a fixed-list field can hold, or None when any is fine
    (classes don't exist in the game yet)."""
    if field_name == "race":
        return frozenset(RACE_GROUPS)
    if field_name == "gender":
        return frozenset(GENDERS)
    if field_name == "birthsign":
        return frozenset(BIRTHSIGNS)
    if field_name.startswith("prof"):
        return frozenset(PROFESSION_CATEGORIES) | {NO_PROFESSION}
    return None


def pair_key(name: str) -> str:
    """A Legend pair as stored in legendPoints, e.g. "mercy-cruelty"."""
    first, second = _PAIR_OF[name]
    return f"{first}-{second}"


# ── Special scenes and tags ──────────────────────────────────────────────────

# SugarCube's special passages other than StoryInit: they run on every scene,
# replace the page or fill the UI bar. Only StoryInit, Retreat and LastResort
# (and the editor's TestCharacters) are special in a Wudlands story.
REFUSED_PASSAGES = frozenset({
    "PassageReady", "PassageDone", "PassageHeader", "PassageFooter",
    "StoryInterface", "StoryCaption", "StoryMenu", "StoryBanner",
    "StorySubtitle", "StoryAuthor", "StoryShare", "StoryDisplayTitle",
})
# SugarCube 2 sets aside only `init` and `widget` passages (its codeTagNames);
# for a Twine 2 story it plays a `script` or `stylesheet` passage as an
# ordinary scene - the tags are Twine 1/Twee only - so the CSS goes in the
# Story Stylesheet and these tags are refused outright, whatever the case.
REFUSED_TAGS = frozenset({"widget", "init", "script", "stylesheet"})
# Media passages (the scene's text is the file). Twine.image has its own
# message in submission._image_rule_errors.
REFUSED_MEDIA_TAGS = frozenset({"twine.audio", "twine.video", "twine.vtt"})
# Passages with these tags aren't scenes (Twine.image is reported by
# submission._image_rule_errors): no structure rules for them.
NON_SCENE_TAGS = REFUSED_TAGS | REFUSED_MEDIA_TAGS | {"twine.image"}

# ── What a scene may hold ────────────────────────────────────────────────────

ALLOWED_HTML_TAGS = frozenset({
    "p", "br", "div", "span", "b", "strong", "i", "em", "u", "s", "small",
    "h1", "h2", "h3", "ul", "ol", "li", "blockquote", "hr", "label",
    # Accepted outright since 2026-12-28 (notes before): inert, and the server's
    # cleaning keeps them (backend/scene_html.py _TAGS, details and summary too).
    "h4", "h5", "h6", "sup", "sub", "mark", "dl", "dt", "dd", "figure", "figcaption",
    "table", "caption", "thead", "tbody", "tfoot", "tr", "th", "td", "details", "summary",
})
# colspan and rowspan on a table cell: a whole number (the cleanings keep only that).
TABLE_SPAN_RE = re.compile(r"[1-9][0-9]?")
# Reported by submission._image_rule_errors ("could load a picture from
# outside the story"), so not again here.
_MEDIA_TAGS = frozenset({
    "img", "image", "picture", "source", "svg", "video", "audio", "iframe", "object", "embed", "link",
})
_MEDIA_ATTRIBUTES = frozenset({"src", "srcset", "poster", "background"})
# Tags and attributes that load from or lead outside the story: refused (BLOCK).
_OUTSIDE_TAGS = frozenset({"a", "frame", "frameset", "applet", "meta", "base", "form", "portal"})
_OUTSIDE_ATTRIBUTES = frozenset({
    "href", "xlink:href", "action", "formaction", "ping", "srcdoc", "data", "codebase",
    "manifest", "cite", "longdesc", "usemap", "icon", "profile", "archive", "classid",
})
_CLASS_VALUE_RE = re.compile(r"[A-Za-z0-9_ -]*")

# Characters quoted text can't hold: they could read as a command, a link, a
# variable or code once SugarCube shows the text.
_FORBIDDEN_IN_QUOTES = frozenset("<>[]{}$\\`")

# Link and button texts: SugarCube evaluates them as JavaScript before showing
# them, so they are plain words. No ( = + and the like, so nothing can be
# called, set or counted up, and no straight double quote (SugarCube reads it
# as the start of a quoted part of the link).
_TEXT_PUNCTUATION = frozenset(" .,!?':;-\u2019\u2018\u201c\u201d\u2026\u2013\u2014")
# "new X.y" calls X.y as a constructor and "delete X.y" removes it, even
# without brackets - not words a link text needs in that order.
_TEXT_MEMBER_CALL_RE = re.compile(r"\b(?:new|delete)\s+[^\W\d_]\w*\s*\.\s*[^\W\d_]")

_CHOICE_VARIABLE_RE = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*)")
_FOR_RE = re.compile(
    r"\s*(?:(_[A-Za-z][A-Za-z0-9_]*)\s*,\s*)?(_[A-Za-z][A-Za-z0-9_]*)\s+range\s+\$char\s*"
)

# Platform variables a story never sets: the party, and a choice can't store
# into the platform's own values either. $follows is the ending that opened a
# follow-up story: the platform sets it at the start, the story only reads it.
_PARTY_VARIABLES = frozenset({"char", "lead"})
_FOLLOWS_VARIABLE = "follows"
_ENDING_VARIABLE = "isEnding"
_SCENE_META_VARIABLE = "meta_allowRunAway"

# How a run ends (docs/STORY-RULES.md "Endings"): $isEnding is set to one of
# these. success and failure end the main story; the Retreat story ends only
# in failures (running away is a failure, counted with the others - the
# platform tells a run-away by the Retreat graph). Both may carry a group and
# a name, or only a name, after colons ("success:title:won_baron_title",
# "failure:ran_away"): words, no sentences. They are recorded for the
# character and can be followed, a group as a whole too ("success:title").
# lastresort is LastResort's (the engine failed: the run is given back),
# never named or recorded.
SUCCESS, FAILURE, LASTRESORT = "success", "failure", "lastresort"
ENDING_NAME_MAX = 40  # each part after the kind
ENDING_PARTS_MAX = 2  # group and name
_ENDING_PART = rf"[A-Za-z][A-Za-z0-9_-]{{0,{ENDING_NAME_MAX - 1}}}"
_ENDING_RE = re.compile(
    rf"(?P<kind>{SUCCESS}|{FAILURE})(?::{_ENDING_PART}){{0,{ENDING_PARTS_MAX}}}"
    rf"|(?P<plain>{LASTRESORT})"
)
# Every success and failure ending is declared once in StoryInit, as a list.
RECORDED_KINDS = (SUCCESS, FAILURE)
ENDINGS_VARIABLE = "meta_endings"
_ENDING_EXAMPLE = '<<set $isEnding to "success">>'
ENDINGS_EXAMPLE = (
    '<<set $meta_endings to ["success:title:won_baron_title", "failure:road:out_of_food", '
    '"failure:ran_away"]>>'
)
# The story's genres (since 2026-11-26), listed in StoryInit: 1 to 5 of the
# curated genres (backend/data/story-genres.json, "other" among them). Twine's
# own story tags and scene tags are no longer read: they stay the writer's.
GENRES_VARIABLE = "meta_genres"
GENRES_MIN, GENRES_MAX = 1, 5
GENRES_EXAMPLE = '<<set $meta_genres to ["adventure", "mystery"]>>'

_ENDING_VALUES = (
    '$isEnding is set to "success" or "failure" - a group and a name, or only a name, may follow after colons, '
    'like "success:title:won_baron_title" or "failure:ran_away" (the Retreat story ends only in failures) - '
    f'or "lastresort" (only in LastResort), like {_ENDING_EXAMPLE}'
)


def ending_kind(value) -> Optional[str]:
    """success, failure or lastresort for a valid $isEnding value
    ("success:dragon_slain" is a success), None for anything else."""
    if not isinstance(value, str):
        return None
    m = _ENDING_RE.fullmatch(value)
    if not m:
        return None
    return m.group("kind") or m.group("plain")

# Names that reach the engine or the browser: a clearer message than
# "unknown word" (any word outside the rules is refused either way).
_ENGINE_WORDS = frozenset({
    "Config", "State", "Engine", "Story", "Save", "setup", "settings", "window", "document",
    "SugarCube", "Macro", "Wikifier", "Dialog", "UI", "UIBar", "Scripting", "Setting",
    "Settings", "Template", "L10n", "LoadScreen", "Fullscreen", "SimpleAudio", "jQuery",
    "globalThis", "self", "top", "parent", "frames", "eval", "Function", "fetch", "location",
    "navigator", "localStorage", "sessionStorage", "alert", "prompt", "confirm", "console",
    "previous", "passage", "tags", "time", "turns", "lastVisited", "visitedTags",
    "importScripts", "importStyles", "memorize", "recall", "forget", "clone",
    "Array", "Object", "Math", "JSON", "Date", "String", "Number", "Boolean", "Symbol",
    "Reflect", "Proxy", "Promise", "constructor", "prototype", "__proto__",
})

_CODE = "runs program code"

# ── How much a finding weighs ────────────────────────────────────────────────

BLOCK, CODE, UNSUPPORTED, NOTE = "block", "code", "unsupported", "note"
# Warnings that keep a story from being approved until there are rules for them.
HOLDING_KINDS = frozenset({CODE, UNSUPPORTED})

# The worst cases, refused outright. The same text wherever they are found,
# so a place the scan and the reading both report shows once.
_JS_PLACE = "JavaScript goes in the Story JavaScript, not in a scene"
_CSS_PLACE = "CSS goes in the Story Stylesheet, not in a scene"
_WEB_ADDRESS = "web addresses aren't accepted - SugarCube makes them links out of the story"
_OUTSIDE = (
    "this loads or leads outside the story - images come from the story's Images list "
    "and ways on are links like [[Go north|North]]"
)
# Names that reconfigure SugarCube or reach the browser, Node or the network.
# Refused by name in scenes and in the Story JavaScript - a guard rail against
# mistakes and copied attacks only: JavaScript can reach anything in disguise,
# which is why a story with any code waits (hasCode) until there are rules.
SYSTEM_WORDS = frozenset({
    "Config", "Engine", "Save", "UI", "UIBar", "Dialog", "SugarCube", "Scripting",
    "eval", "Function", "globalThis", "require", "process", "module", "fetch",
    "XMLHttpRequest", "WebSocket", "EventSource", "importScripts", "importStyles", "import",
    "Worker", "SharedWorker", "localStorage", "sessionStorage", "indexedDB", "location",
})
# Members that lead from any value to the code behind it (x.constructor.constructor).
SYSTEM_MEMBERS = frozenset({"constructor", "__proto__", "prototype"})


def _system_word(word: str) -> str:
    return f"'{word}' reaches into SugarCube or the browser - stories don't use it"


_LIVE = "needs a live browser - a scene is sent to the player as finished text, images and buttons"
_PAGE = "changes the page without a new scene - link to a new scene instead, like [[Open the door|Door]]"
_TYPING = 'players never type anything - offer choices instead, like <<radiobutton "$path" "north">>'
_REFUSED_MACROS = {
    "script": (_JS_PLACE, BLOCK),
    "run": (_JS_PLACE, BLOCK),
    "=": ("use <<print>>, like <<print $gold>>", CODE),
    "-": ("use <<print>>, like <<print $gold>>", CODE),
    "textbox": (_TYPING, UNSUPPORTED), "textarea": (_TYPING, UNSUPPORTED),
    "numberbox": (_TYPING, UNSUPPORTED), "passwordbox": (_TYPING, UNSUPPORTED),
    "include": ("a scene is pulled in with its name written out, like <<include \"Camp\">> - link to it otherwise, like [[Camp]]", UNSUPPORTED),
    "display": ("a scene can't be pulled into another yet - link to it, like [[Cave]]", UNSUPPORTED),
    **{name: (_LIVE, UNSUPPORTED) for name in (
        "timed", "repeat", "stop", "next", "type", "audio", "cacheaudio", "createaudiogroup",
        "createplaylist", "masteraudio", "playlist", "removeaudiogroup", "removeplaylist",
        "track", "waitforaudio",
    )},
    **{name: (_PAGE, UNSUPPORTED) for name in (
        "linkreplace", "linkappend", "linkprepend", "append", "prepend", "replace", "remove",
        "addclass", "removeclass", "toggleclass", "copy", "do", "redo",
    )},
    "back": ("the server controls the way back - use a link, like [[Go back|Camp]]", UNSUPPORTED),
    "return": ("the server controls the way back - use a link, like [[Go back|Camp]]", UNSUPPORTED),
    "actions": ("use links, like [[Go north|North]]", UNSUPPORTED),
    "choice": ("use links, like [[Go north|North]]", UNSUPPORTED),
    "break": ("<<for>> always goes through the whole party", NOTE),
    "continue": ("<<for>> always goes through the whole party", NOTE),
    "unset": ("story variables stay set - give them another value instead", NOTE),
    "widget": ("widgets are defined in a scene tagged widget - see Widgets and includes in the story rules", UNSUPPORTED),
    "capture": (_CODE, CODE),
    "silent": (_CODE, CODE), "silently": (_CODE, CODE), "done": (_CODE, CODE),
}
# Refused commands that wrap a body: skipped up to their closing tag, so the
# body (often raw JavaScript) doesn't add a page of follow-on errors.
_REFUSED_CONTAINERS = frozenset({
    "script", "linkreplace", "linkappend", "linkprepend", "append", "prepend", "replace",
    "timed", "repeat", "widget", "done", "silent", "silently", "capture", "type",
    "createaudiogroup", "createplaylist", "do",
})

_CONTAINERS = frozenset({"if", "switch", "for", "link", "button", "listbox", "cycle", "nobr"})
_ACTION_MACROS = frozenset({"link", "button"})
_CHOICE_LISTS = frozenset({"listbox", "cycle"})
_INIT_MACROS = frozenset({"set", "if", "elseif", "else", "switch", "case", "default"})

_MAX_ERRORS_PER_SCENE = 20

# Where SugarCube's wikifier finds markup. Its patterns are JavaScript: there
# `(?:.|\n)` never crosses \r, \u2028 or \u2029, so neither do ours (_ANY) -
# a comment or verbatim part that crosses one is no comment for SugarCube,
# and what follows is read as markup.
_URL = r"(?:file|https?|mailto|ftp|javascript|irc|news|data):[^\s'\"]+"
_MARKUP_START = re.compile(
    r"<!--|<<|\[\[|\[[<>]?img\[|\"{3}|<nowiki>|</?[A-Za-z]|\$\$|[$_][A-Za-z]|@@|/\*|/%"
    rf"|(?-i:{_URL})",
    re.IGNORECASE,
)
_ANY = "[^\r\u2028\u2029]"
# SugarCube's verbatimText: shown exactly as written, never read as markup.
_VERBATIM = re.compile(rf"\"{{3}}{_ANY}*?\"{{3}}|<nowiki>{_ANY}*?</nowiki>", re.IGNORECASE)
_HTML_COMMENT = re.compile(rf"<!--{_ANY}*?-->")
_BLOCK_COMMENT = re.compile(rf"/(%|\*){_ANY}*?\1/")
_URL_RE = re.compile(_URL)
_IMAGE_OPEN = re.compile(r"\[[<>]?img\[", re.IGNORECASE)
# SugarCube's naked variable: a name, then .name, [0], ["name"] or [$name] parts.
_IDENTIFIER = r"[$A-Za-z_][$0-9A-Za-z_]*"
_NAKED_VARIABLE = re.compile(
    rf"[$_]{_IDENTIFIER}"
    rf"(?:\.{_IDENTIFIER}|\[\d+\]|\[\"(?:\\.|[^\"\\])+\"\]|\['(?:\\.|[^'\\])+'\]|\[[$_]{_IDENTIFIER}\])*"
)
_MACRO_NAME = re.compile(r"(/?)([A-Za-z][\w-]*|=|-)")
_HTML_TAG = re.compile(
    r"<(/?)([A-Za-z][A-Za-z0-9-]*)"
    r"((?:\s+[^\s\"'>/=]+(?:\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s\"'=<>`]+))?)*)"
    r"\s*(/?)>"
)
# What may stand inside a <label> besides its text (see _Scene.inside_label).
_LABEL_CONTENT = re.compile(r"<<\s*(?:radiobutton|checkbox)\b|</label\s*>|<!--", re.IGNORECASE)
_HTML_ATTRIBUTE = re.compile(r"([^\s\"'>/=]+)(?:\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s\"'=<>`]+))?")

# The worst cases in a part the reading skips (see _Scene.scan_unread).
# An HTML tag's < never follows another < (<<link ...>> is a command, not <link>).
_HARD_BLOCKS = (
    (re.compile(r"<<\s*(?:script|run)\b", re.IGNORECASE), _JS_PLACE),
    (re.compile(r"(?<!<)<\s*script\b", re.IGNORECASE), _JS_PLACE),
    (re.compile(r"(?<!<)<[A-Za-z][^<>]*?\s(?:on[A-Za-z]+|@[\w.:-]+|sc-eval:[\w.:-]*)\s*=", re.IGNORECASE), _JS_PLACE),
    (re.compile(r"javascript\s*:", re.IGNORECASE), _JS_PLACE),
    (re.compile(r"(?<!<)<\s*style\b", re.IGNORECASE), _CSS_PLACE),
    (_URL_RE, _WEB_ADDRESS),
    (re.compile(r"\burl\s*\(|@import\b|\bimage-set\s*\(", re.IGNORECASE), _OUTSIDE),
    (re.compile(
        r"(?<!<)<\s*(?:a|iframe|frame|frameset|object|embed|applet|link|meta|base|form|portal)\b", re.IGNORECASE
    ), _OUTSIDE),
)
# In CSS written in a scene (see _Scene.scan_css).
_CSS_HARD_BLOCKS = (
    (re.compile(r"\burl\s*\(|@import\b|\bimage-set\s*\(|\bimage\s*\(|\bcross-fade\s*\(|\belement\s*\(", re.IGNORECASE), _OUTSIDE),
    (re.compile(r"\bexpression\s*\(|-moz-binding|\bbehavior\s*:|javascript\s*:", re.IGNORECASE), _JS_PLACE),
    (re.compile(r"\\"), "backslash escapes aren't accepted in CSS - they can hide the words above"),
)
# A command's arguments; quoted text and [[links]] in them (blanked before the
# system names are looked for: words there are text, not names).
_MACRO_ARGUMENTS_RE = re.compile(r"<<\s*/?[A-Za-z][\w-]*((?:[^>]|>(?!>))*)>>")
_QUOTED_OR_LINK_RE = re.compile(r"\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|\[\[(?:[^\]]|\](?!\]))*\]\]")
_SYSTEM_WORD_RE = re.compile(r"(?<![$\w.])(" + "|".join(sorted(SYSTEM_WORDS)) + r")(?![\w$])")
_SYSTEM_MEMBER_RE = re.compile(r"\.\s*(" + "|".join(sorted(SYSTEM_MEMBERS)) + r")(?![\w$])")


class _Refused(Exception):
    """One refusal; the message says what is wrong and what to write instead,
    the kind how much it weighs (BLOCK, CODE, UNSUPPORTED or NOTE)."""

    def __init__(self, message: str, kind: str = CODE):
        super().__init__(message)
        self.kind = kind


@dataclass
class StoryCheck:
    """What check_story found: `errors` refuse the submit (BLOCK, as text);
    `warnings` are stored with the submission ({place, line, kind, message});
    `has_code` when the story has its own JavaScript or a CODE warning;
    `waiting` the scenes with a holding warning (the check may not see all
    their ways on); the Legend points per pair (pair key -> points, at most
    LEGEND_POINTS_MAX); `endings` the $isEnding values each scene sets (scene
    -> values in order, several when <<if>> branches end differently);
    `ending_scenes` every scene that sets $isEnding at all, also to a refused
    value (so it isn't called a dead end without one); `declared_endings`
    the $meta_endings list StoryInit declares, None when it declares none;
    and `genres` the $meta_genres list (None without one; `genres_seen` when
    StoryInit sets it at all, also to something refused)."""

    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    has_code: bool = False
    waiting: set = field(default_factory=set)
    legend_points: dict = field(default_factory=dict)
    endings: dict = field(default_factory=dict)
    ending_scenes: set = field(default_factory=set)
    declared_endings: Optional[list] = None
    genres: Optional[list] = None
    genres_seen: bool = False

    @property
    def holds(self) -> bool:
        """Whether a warning keeps the story from being approved."""
        return any(w["kind"] in HOLDING_KINDS for w in self.warnings)


def finding(place: str, line: Optional[int], kind: str, message: str) -> dict:
    """One warning as stored with a submission."""
    return {"place": place, "line": line, "kind": kind, "message": message}


def finding_text(item: dict) -> str:
    """A warning as one line of text, like the refusals."""
    where = item.get("place") or ""
    if item.get("line"):
        where = f"{where}, line {item['line']}" if where else f"line {item['line']}"
    return f"{where}: {item['message']}" if where else item["message"]


# ── Plain text and quoted text ───────────────────────────────────────────────


def plain_text_problem(text: str) -> Optional[str]:
    """Why a link or button text isn't plain words, or None if it is."""
    if not text.strip():
        return "a link or button needs a text"
    bad = sorted({ch for ch in text if not (ch.isalpha() or ch.isdigit() or ch in _TEXT_PUNCTUATION)})
    if bad:
        shown = " ".join("space" if ch.isspace() else ch for ch in bad)
        return (
            f"a link or button text is plain words - letters, digits, spaces and . , ! ? ' : ; - "
            f"(found {shown})"
        )
    if "--" in text:
        return "a link or button text can't contain -- (write a single dash)"
    if _TEXT_MEMBER_CALL_RE.search(text):
        return "a link or button text can't read like program code (new or delete before a name with a dot)"
    return None


STORY_NAME_MAX = 100


def story_name_problem(name) -> Optional[str]:
    """Why a story's name isn't accepted, or None if it is.

    The editor writes the name HTML-escaped into the story page, but SugarCube
    decodes it again and shows it in its UI bar as markup (UIBar
    setDisplayTitle), so a name like </title><script>...</script> would run.
    It is also put inside a JavaScript string there, where a backslash or a
    line break stops SugarCube from starting. Hence plain words, like a link
    text.
    """
    if not isinstance(name, str) or not name.strip():
        return "The story needs a name (Story > Rename)"
    if len(name) > STORY_NAME_MAX:
        return f"The story name is longer than {STORY_NAME_MAX} characters"
    bad = sorted({ch for ch in name if not (ch.isalpha() or ch.isdigit() or ch in _TEXT_PUNCTUATION)})
    if bad:
        shown = " ".join("space" if ch.isspace() else ch for ch in bad)
        return (
            "The story name is plain words - letters, digits, spaces and . , ! ? ' : ; - "
            f"(found {shown})"
        )
    return None


STORY_TITLE_MAX = 80  # $meta_title: at most two lines on a phone's story card
_TITLE_PUNCTUATION = frozenset(" -?!&'\u2019")
# The starter template's $meta_title (public/downloads/wudlands-starter.twee):
# refused, so nobody submits a story under it by accident.
TEMPLATE_TITLE = "My Wudlands Story"  # \u2019: a phone's curly apostrophe


def story_title_problem(title) -> Optional[str]:
    """Why $meta_title, the title players see, isn't accepted, or None.

    Stricter than the story's name: letters, digits, spaces and - ? ! & ' only,
    and short enough for a story card. The story's name (Story > Rename) is the
    author's own label; $meta_title is the public one."""
    if not isinstance(title, str) or not title.strip():
        return "$meta_title must be non-empty text - the title players see"
    if " ".join(title.split()).casefold() == TEMPLATE_TITLE.casefold():
        return f"$meta_title is still the template's \"{TEMPLATE_TITLE}\" - give your story its own title"
    if len(title) > STORY_TITLE_MAX:
        return (
            f"$meta_title has {len(title)} characters - at most {STORY_TITLE_MAX}, "
            "so it fits a story card"
        )
    bad = sorted({ch for ch in title if not (ch.isalpha() or ch.isdigit() or ch in _TITLE_PUNCTUATION)})
    if bad:
        shown = " ".join("a tab or line break" if ch.isspace() else ch for ch in bad)
        return f"$meta_title holds letters, digits, spaces and - ? ! & ' only (found {shown})"
    return None


def _check_quoted(content: str) -> None:
    bad = sorted(set(content) & _FORBIDDEN_IN_QUOTES)
    if bad:
        raise _Refused(
            "quoted text can't contain " + " ".join(bad)
            + " - they could read as a command, a link or a variable; write plain words"
        )
    if "@@" in content:
        raise _Refused("quoted text can't contain @@ - write plain words")
    if _URL_RE.search(content):
        # Printed, SugarCube would make it a link out of the story.
        raise _Refused("quoted text can't contain a web address", BLOCK)
# In a scene's HTML: the engine finds the scene, its clickable image areas and
# SugarCube's error box by these names (error-view: the engine drops what is
# inside it from the player's scene and treats its text as a story error).
PLATFORM_HTML = (
    "the engine finds the scene, its clickable image areas and its error box by these names - "
    "give your element your own, like <div class=\"scene\">"
)
PLATFORM_CLASS_RE = re.compile(r"passage|wud-[\w-]*|error-view", re.I)
PLATFORM_ID_RE = re.compile(r"passages|story|ui-[\w-]*", re.I)
# A class of the writer's own on an <<area>>, for the story stylesheet (decided
# 2026-12-28): one word, a letter first. The editor (twinejs-integrated
# src/util/hotspots.ts AREA_CLASS_RE) and its runtime keep the same rule.
AREA_CLASS_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,39}")

# <<check>> (ARCHITECTURE.md "Skill checks"): the skills and levels of
# data/skill-checks.json, and who takes it besides the lead.
CHECK_SKILLS = frozenset(_CHECK_SKILLS)
# The dark skills and the genre a story needs for them, so its readers are warned.
CHECK_GENRES = {skill: row["genre"] for skill, row in _CHECK_SKILLS.items() if row.get("genre")}
CHECK_LEVELS = _CHECK_LEVELS
CHECK_TAKERS = ("pick", "party")
_CHECK_EXAMPLE = '<<check climb_up hard "Climb the cliff" [[Cliff top]] [[Cliff bottom]]>>'
_CHECK_PICK_EXAMPLE = '<<check climb_up hard pick "Climb the cliff" [[Cliff top]] [[Cliff bottom]]>>'

# <<loot>> (ARCHITECTURE.md "Loot"): the places and levels of data/loot-tables.json.
LOOT_PLACES = frozenset(_LOOT_PLACES)
LOOT_LEVELS = tuple(_LOOT_LEVELS)
_LOOT_EXAMPLE = "<<loot crypt medium>>"
