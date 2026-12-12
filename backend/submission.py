"""A story as it is submitted: the submit check (_check_twine_syntax - the story
check of backend.story_rules plus the platform's rules: StoryInit metadata,
images, endings), run on submit, on a reviewer's Save review and on Approve,
and by the Quest check (backend.tutorials); the 7 days of grace; and the
review entry's fields.
"""

from fastapi import HTTPException
from datetime import datetime, timedelta
from typing import List, Optional
from pymongo.errors import DuplicateKeyError
from backend.db import run_in_transaction
import re as _re
from backend.twine_graph import (
    ENDING_EXAMPLE,
    LAST_RESORT_ENDING,
    _IMG_LINK_RE,
    _LINK_RE,
    _RESERVED_PASSAGES,
    TEST_CHARACTERS_PASSAGE,
    _extract_set_value,
    _link_target,
)
from backend import story_paste, story_rules, test_characters
from backend import twine_images


# The storyData fields a submission keeps (what the editor sends, see
# twinejs-integrated cloud-api.ts storyToPayload) plus the owner's wallet.
# Anything else a client puts there is dropped, so a submission carries no
# data the platform doesn't know - no story format of its own, for one.
_STORED_STORY_DATA = (
    "storyFormat", "storyFormatVersion", "startPassage", "stylesheet", "script",
    "tags", "tagColors", "snapToGrid", "zoom",
)


def _stored_story_data(story_data: dict, wallet: str) -> dict:
    """A submission's storyData: the known fields, and the owner's wallet."""
    kept = {key: story_data[key] for key in _STORED_STORY_DATA if key in (story_data or {})}
    kept["wallet"] = wallet
    return kept


# A quoted scene name inside a macro (<<goto "X">>, <<button "Go" "X">>,
# <<link "Go" "X">>, <<include "X">>) - checked for TestCharacters, which
# nothing may lead to.
_QUOTED_TEST_CHARACTERS_RE = _re.compile(
    rf"<<[^>]*?[\"']{TEST_CHARACTERS_PASSAGE}[\"']", _re.DOTALL
)


def _without_test_characters(passages: list) -> list:
    """The story's passages minus TestCharacters, the editor-only test party:
    what a submitted story is stored (and later played) with."""
    return [p for p in passages if p.get("name") != TEST_CHARACTERS_PASSAGE]


# Story-metadata variables the author must initialise in StoryInit (names without
# the leading $). These are author-provided, unlike the $char array / $lead which
# the server injects at adventure start. They are shown on the public review queue.
# The author sets them as $meta_<field> in StoryInit. The `meta_` prefix is kept on
# the stored/queue key too, so system metadata stays namespaced apart from the
# author's own story globals (a writer may use $durationWeeks for their own game).
_METADATA_FIELDS: List[str] = [
    "meta_title",
    "meta_description",
    "meta_author",
    "meta_maxCharNum",
    "meta_adventureTier",
    "meta_durationWeeks",
    "meta_access",
]


# Mandatory in-game variables the author must also set in StoryInit, but which are
# gameplay config rather than queue metadata (so they are required, not displayed).
_RUN_AWAY_VAR = "meta_allowRunAway"


_REQUIRED_GAME_VARS: List[str] = [
    _RUN_AWAY_VAR,  # and only to true (_check_twine_syntax)
]


# A practice story says so itself (decided 2026-12-11, docs/QUESTS.md
# decision 4): `<<set $meta_quest to true>>` in StoryInit, true or false only,
# missing = false. Such a story is marked "Quest" in the Library, never goes
# live (approve), isn't its author's one free story (_story_store_problems) and
# never reaches the reviewers: once its 7 days of grace are over it is deleted
# (_sweep_quest_submissions). Real stories leave it out.
_QUEST_VAR = "meta_quest"


def _is_quest(passages: list) -> bool:
    return _extract_storyinit_metadata(passages, [_QUEST_VAR]).get(_QUEST_VAR) == "true"


# Everything StoryInit must initialise = displayed metadata + game vars.
_REQUIRED_VARS: List[str] = _METADATA_FIELDS + _REQUIRED_GAME_VARS


# Numeric metadata fields that must fall within an inclusive [min, max] range.
# Presence is already enforced via _REQUIRED_VARS; this additionally bounds the
# value so e.g. an out-of-scale adventure tier can't be submitted.
_NUMERIC_META_RANGES: dict = {
    "meta_maxCharNum": (1, 4),
    "meta_adventureTier": (1, 6),
    # The review page draws it as a bar of 4 weeks (DurationTube).
    "meta_durationWeeks": (1, 4),
}


# Metadata fields restricted to a fixed set of values.
#   meta_access: how players get runs of the story (see backend.adventures):
#     "free"  - unlimited, no run counter (foraging, gathering, ...)
#     "trial" - every player starts with 1 free run; buying adds 3
#     "paid"  - players start with 0 runs; buying adds 3
_ENUM_META_VALUES: dict = {
    "meta_access": ("free", "trial", "paid"),
}


# Free-text metadata fields that must carry some real content: at least one
# non-whitespace character. A single letter or digit is fine; only an empty or
# all-whitespace value is rejected.
_STRING_META_FIELDS: List[str] = [
    "meta_title",
    "meta_description",
    "meta_author",
]


# Every text metadata field, which must be written as a quoted string. Numeric
# and true/false fields (maxCharNum, adventureTier, durationWeeks, allowRunAway)
# are not in here - quoting those would turn them into text.
_QUOTED_META_FIELDS: List[str] = _STRING_META_FIELDS + list(_ENUM_META_VALUES)


# Optional metadata the author may set in StoryInit. These include PII (email,
# real name, wallet) and must never be exposed on the public review queue — they
# are stored separately for the gated reviewer UI only.
_PRIVATE_META_FIELDS: List[str] = [
    "msgForReviewer",
    "email",
    "realName",
    "fallbackEthWallet",
]


# Twine's Story Stylesheet / Story JavaScript are stored as passages carrying
# these tags. They hold CSS/JS, not playable content, so they don't count as
# scenes.
_NONPLAYABLE_TAGS = {"stylesheet", "script"}


# URL schemes a link target might carry. A scene link must name another scene,
# never a URL, so any of these (or a protocol-relative "//" or a "www." host)
# marks the target as an external link and is rejected.
_URL_SCHEMES = (
    "http:",
    "https:",
    "ftp:",
    "ftps:",
    "mailto:",
    "tel:",
    "data:",
    "file:",
    "ws:",
    "wss:",
    "javascript:",
)


def _looks_like_url(target: str) -> bool:
    """True if a link target looks like a URL rather than a passage name."""
    t = target.strip()
    low = t.lower()

    return (
        "://" in t
        or t.startswith("//")
        or low.startswith(_URL_SCHEMES)
        or low.startswith("www.")
    )


def _validate_link_target(passage_name: str, target: str, name_set, errors: list):
    """Validate one resolved link target (from a [[link]] or image-link).

    Returns the target when it is a usable internal passage exit, else None
    after recording the appropriate error. Targets that look like URLs are
    rejected — the engine only navigates between scenes.
    """
    if not target:
        return None
    if _looks_like_url(target):
        errors.append(
            f"Passage '{passage_name}' links to external URL '{target}' — "
            "external links are not allowed"
        )
        return None
    if target not in name_set:
        errors.append(
            f"Passage '{passage_name}' links to '{target}' which does not exist"
        )
        return None
    return target


# A hotspot macro: <<area X Y W H [[link]]>> placing a clickable region on the
# passage image. X Y W H are fractions (0-1) of the image. The [[link]] inside
# is an ordinary link, so _LINK_RE/_link_target already resolve its target and
# count it as an outgoing edge; this only validates the geometry. Matched
# loosely (grab everything up to the closing >>) so malformed macros surface as
# errors rather than being silently ignored.
_AREA_RE = _re.compile(r"<<area\b(.*?)>>", _re.DOTALL)


def _check_area_macros(name: str, text: str, errors: list, warnings: list):
    """Every ``<<area>>`` hotspot macro has four numbers and a [[link]]. That
    the scene shows a picture and each area lies on it (0 to 1, past the edge
    only by the editor's rounding) is the story check's (story_rules
    _Scene.cmd_area), so the rules document's examples test it."""
    for match in _AREA_RE.finditer(text):
        body = match.group(1).strip()
        link = _re.search(r"\[\[.+?\]\]", body)

        if not link:
            errors.append(
                f"Passage '{name}': <<area>> hotspot is missing its [[link]] target"
            )
            continue

        coords = body[: link.start()].split()

        if len(coords) != 4:
            errors.append(
                f"Passage '{name}': <<area>> needs 4 numbers (x y width height) "
                "before its [[link]]"
            )
            continue

        try:
            [float(c) for c in coords]
        except ValueError:
            errors.append(
                f"Passage '{name}': <<area>> coordinates must be numbers between 0 and 1"
            )


# An image macro, up to its first `]`, capturing the source segment. Handles
# [img[src]], [img[src][link]] and [img[title|src]] — the source is the last
# pipe-delimited part. Opened the way SugarCube opens it: any letter case, with
# an optional alignment ([<img[...]], [>IMG[...]]).
_IMG_MACRO_RE = _re.compile(r"\[[<>]?img\[([^\[\]]+?)\]", _re.IGNORECASE)


# Images come only from the story's own uploads: a plain file name and one of
# the extensions an upload gets (twine_images._ALLOWED_CONTENT_TYPES) - no
# folder, web address, data: URI or variable. Besides keeping everything in the
# story's image list, this keeps the source harmless: SugarCube runs an image
# source that isn't a scene name as JavaScript (Wikifier.helpers.evalText), and
# a name like this can only read a value, never call anything.
_IMAGE_FILENAME_RE = _re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*\.(?:webp|png|jpg)")


# An image source that names a place outside the story (refused outright).
_IMAGE_OUTSIDE_RE = _re.compile(r"^\s*(?://|[A-Za-z][A-Za-z0-9+.-]*:)")


# Other ways a scene or the stylesheet could show a picture from elsewhere:
# HTML media tags (not <<link>> or a left-aligned [<img[...]]), src-like attributes, CSS url() and @import.
_FOREIGN_IMAGE_RE = _re.compile(
    r"(?<![<\[])<\s*(?:img|image|picture|source|svg|video|audio|iframe|object|embed|link)\b"
    r"|\b(?:src|srcset|poster|background)\s*="
    r"|\burl\s*\("
    r"|@import\b",
    _re.IGNORECASE,
)


def _image_rule_errors(passages, warnings: Optional[list] = None) -> list:
    """Every image must be one of the story's uploads, named plainly.

    [img[...]] takes only a file name like gate.webp - no tooltip (SugarCube
    runs it as JavaScript too), folder, address or variable; nothing else may
    load a picture (HTML tags, CSS url()), and no scene may stand in for an
    image (the Twine.image tag makes a scene's text the image source). That
    each name was really uploaded is checked on submit
    (submit_twine_story_for_review). TestCharacters is skipped: it is removed
    on submit.

    Returns the refusals (anything from outside the story). A tooltip or a
    name SugarCube would work out as code goes to `warnings` instead, as a
    CODE warning (the story waits), when a list is given.
    """
    errors: list = []

    def code_warning(name: str, message: str) -> None:
        if warnings is None:
            errors.append(f"Passage '{name}': {message}")
        else:
            warnings.append(story_rules.finding(f"Passage '{name}'", None, story_rules.CODE, message))

    for p in passages:
        name = p.get("name", "")
        if name == TEST_CHARACTERS_PASSAGE:
            continue
        text = p.get("text", "")
        if any(str(t).lower() == "twine.image" for t in (p.get("tags") or [])):
            errors.append(
                f"Passage '{name}' is tagged Twine.image - images come only from the "
                "story's Images list (upload them there)"
            )
        for m in _IMG_MACRO_RE.finditer(text):
            inner = m.group(1).strip()
            if _IMAGE_OUTSIDE_RE.search(inner.split("|")[-1]):
                errors.append(
                    f"Passage '{name}': image '{inner}' loads from outside the story - "
                    "images come only from the story's Images list, like [img[gate.webp]]"
                )
                continue
            if "|" in inner:
                code_warning(
                    name,
                    f"image '{inner}' has a tooltip (text|file), which SugarCube runs as code - "
                    f"write only the file name, like [img[{inner.split('|')[-1].strip()}]]",
                )
                continue
            if not _IMAGE_FILENAME_RE.fullmatch(inner):
                code_warning(
                    name,
                    f"image '{inner}' must be a plain file name from the story's Images list, "
                    "like [img[gate.webp]] - no folders or variables, ending in .webp, .png or .jpg",
                )
        for m in _FOREIGN_IMAGE_RE.finditer(text):
            errors.append(
                f"Passage '{name}': '{m.group(0).strip()}' could load a picture from "
                "outside the story - show images only as [img[file]] from the Images list"
            )
    return errors


def _collect_image_refs(passages) -> set:
    """Bare image filenames referenced by [img[...]] across all passages.

    External references (http(s):// or data:) are skipped — they aren't stored
    in the story's image bucket, so they can't be validated against it.
    """
    refs: set = set()

    for p in passages:
        for match in _IMG_MACRO_RE.finditer(p.get("text", "")):
            src = match.group(1).split("|")[-1].strip()

            if not src or _re.match(r"^(https?:)?//", src) or src.startswith("data:"):
                continue

            refs.add(src)

    return refs


async def _other_free_story(db, address: str, story_id: str) -> Optional[dict]:
    """Another story of this author's already in the queue as free, if any.

    Each author may have one free story ($meta_access 'free'). Resubmitting that
    same story is fine; a rejected story leaves the queue (twine_rejected), so it
    doesn't count. A practice story ($meta_quest true, `quest` on its entry) is
    never the free story.
    """
    cursor = db.twine_review.find(
        {
            "address": address,
            "storyId": {"$ne": story_id},
            "metadata.meta_access": "free",
        },
        {"storyId": 1, "name": 1, "metadata.meta_title": 1, "quest": 1},
    )
    async for doc in cursor:
        if not doc.get("quest"):
            return doc
    return None


def _story_cover(passages) -> Optional[str]:
    """The story's cover image: the filename of the [img[...]] in StoryInit.

    Shown with the title and description wherever the story is listed. None if
    StoryInit has no image (or only an external one): the cover is optional
    (the submit check allows at most one), and a story without one gets the
    platform's own in the lists.
    """
    story_init = next((p for p in passages if p.get("name") == "StoryInit"), None)
    if not story_init:
        return None
    for match in _IMG_MACRO_RE.finditer(story_init.get("text", "")):
        src = match.group(1).split("|")[-1].strip()
        if src and not _re.match(r"^(https?:)?//", src) and not src.startswith("data:"):
            return src
    return None


def _extract_storyinit_metadata(passages: list, fields: List[str]) -> dict:
    """Pull the given StoryInit `<<set>>` variables into a plain dict."""
    story_init = next((p for p in passages if p.get("name") == "StoryInit"), None)
    if not story_init:
        return {}
    text = story_init.get("text", "")
    out = {}
    for field in fields:
        value = _extract_set_value(text, field)
        if value is not None:
            # Keep the full variable name (incl. the meta_ prefix) as the key. The
            # prefix namespaces system metadata away from the author's own story
            # globals, so a writer can still use e.g. $durationWeeks freely without
            # it being mistaken for $meta_durationWeeks.
            out[field] = value
    return out


def _count_playable_scenes(passages: list) -> int:
    """Count real, player-facing story scenes.

    Excludes template/engine passages that aren't playable content: StoryInit,
    LastResort, every reserved special passage (PassageHeader, StoryMenu, …),
    and the Story Stylesheet / Story JavaScript nodes (tagged stylesheet/script),
    and the editor-only TestCharacters.
    """
    nonplayable_names = _RESERVED_PASSAGES | {"LastResort", TEST_CHARACTERS_PASSAGE}
    count = 0
    for p in passages:
        if p.get("name", "") in nonplayable_names:
            continue
        if any(t in _NONPLAYABLE_TAGS for t in (p.get("tags") or [])):
            continue
        count += 1
    return count


_STORY_DATA_TEXT = ("storyFormat", "storyFormatVersion", "startPassage", "stylesheet", "script")


def _story_shape_problems(doc: dict) -> List[str]:
    """What the editor never sends: a name that isn't plain words, and story
    fields of the wrong kind. Checked before anything else, so the rest of the
    check and the editor's publish code (which joins the tags and so on) only
    see the right kinds - a list where text belongs passes `or ""` here but is
    a truthy object in the editor."""
    problems: List[str] = []
    name_problem = story_rules.story_name_problem(doc.get("name"))
    if name_problem:
        problems.append(name_problem)
    data = doc.get("storyData")
    if not isinstance(data, dict):
        return problems + ["The story data must be an object"]
    for key in _STORY_DATA_TEXT:
        if data.get(key) is not None and not isinstance(data[key], str):
            problems.append(f"The story's {key} must be text")
    tags = data.get("tags")
    if tags is not None and not (isinstance(tags, list) and all(isinstance(t, str) for t in tags)):
        problems.append("The story's tags must be a list of words")
    colors = data.get("tagColors")
    if colors is not None and not (
        isinstance(colors, dict) and all(isinstance(v, str) for v in colors.values())
    ):
        problems.append("The story's tag colours must map tag names to colour names")
    zoom = data.get("zoom")
    if zoom is not None and (isinstance(zoom, bool) or not isinstance(zoom, (int, float))):
        problems.append("The story's zoom must be a number")
    if data.get("snapToGrid") is not None and not isinstance(data["snapToGrid"], bool):
        problems.append("The story's snapToGrid must be true or false")
    # The editor writes a passage's tags as one space-separated attribute and
    # SugarCube splits it again, so one tag "x widget" would reach SugarCube
    # as a widget passage that the check took for an ordinary tag.
    spaced = sorted({
        str(t) for t in [*(tags if isinstance(tags, list) else []),
                         *(t for p in doc.get("passages") or [] for t in (p.get("tags") or []))]
        if not isinstance(t, str) or any(ch.isspace() for ch in t)
    })
    if spaced:
        problems.append(
            "Tags are single words without spaces (found "
            + ", ".join(f"'{t}'" for t in spaced) + ")"
        )
    return problems


def _ending_placement_errors(endings: dict, retreat: set, both: set) -> List[str]:
    """Where each $isEnding value may be set: "lastresort" only in LastResort
    (checked by the caller); the Retreat story ends only in failures (running
    away is a failure, counted with the main story's). `endings` is
    story_rules' scene -> values, `retreat` the Retreat story's scenes, `both`
    the scenes in both stories (reported on their own)."""
    errors: List[str] = []
    for name, values in sorted(endings.items()):
        if name == "LastResort":
            continue
        kinds = {story_rules.ending_kind(v) for v in values}
        if story_rules.LASTRESORT in kinds:
            errors.append(
                f'Passage \'{name}\' sets $isEnding to "lastresort" — only LastResort does '
                "(the engine sends a run there when it fails)"
            )
        if name in both:
            continue
        if name in retreat and story_rules.SUCCESS in kinds:
            errors.append(
                f"Passage '{name}' is an ending of the Retreat story — running away is a failure, so it sets "
                '"failure" or a named one, like <<set $isEnding to "failure:fled_the_crypt">>'
            )
    return errors


def _ending_declaration_problems(endings: dict, declared) -> tuple:
    """(errors, notes): every success and failure a scene sets is listed in
    $meta_endings (story_rules' `declared_endings`, None when StoryInit has
    none); a listed ending no scene sets is a note."""
    ended = {
        v for values in endings.values() for v in values
        if story_rules.ending_kind(v) in story_rules.RECORDED_KINDS
    }
    if declared is None:
        if not ended:
            return [], []
        return [
            "StoryInit must list every success and failure ending in $meta_endings, "
            f"like {story_rules.ENDINGS_EXAMPLE}"
        ], []
    errors: List[str] = []
    for name, values in sorted(endings.items()):
        for value in dict.fromkeys(values):
            if value in ended and value not in declared:
                errors.append(
                    f'Passage \'{name}\' ends with "{value}", which the $meta_endings list in StoryInit '
                    "doesn't hold — add it there"
                )
    notes = [
        story_rules.finding(
            "Passage 'StoryInit'", None, story_rules.NOTE,
            f'$meta_endings lists "{tag}", but no scene ends with it',
        )
        for tag in declared if tag not in ended
    ]
    return errors, notes


class _Report:
    """What the submit check found: `errors` refuse the submit, `notes` are plain
    warnings, `findings` warnings with a weight (story_rules.finding)."""

    def __init__(self) -> None:
        self.errors: List[str] = []
        self.notes: List[str] = []
        self.findings: list = []


def _check_twine_syntax(doc: dict) -> dict:
    """Run syntax checks on a saved Twine story document.

    Returns {"errors", "warnings", "findings", "hasCode", "held", ...}.
    Errors refuse the submit. Warnings still allow it: `findings` holds them
    as {place, line, kind, message} (story_rules.finding), `warnings` the same
    as lines of text. `held` when one of them makes the story wait - it can't
    be approved until there are rules for it - and `hasCode` when the story
    has its own JavaScript or something the check reads as code
    (docs/STORY-RULES.md "How the check decides"). `doc` carries the story's
    name: it is checked too (story_rules.story_name_problem).
    """
    shape = _story_shape_problems(doc)
    if shape:
        return _check_result(shape, [])
    story_data = doc.get("storyData") or {}
    start_passage = story_data.get("startPassage", "")
    # Widgets, <<include>>, PassageHeader and PassageFooter pasted in first
    # (backend/story_paste.py): the check reads the story as it is played.
    pasted = story_paste.paste_story(doc.get("passages", []), start_passage)
    passages = pasted.passages
    report = _Report()
    # The platform's own SugarCube only: the editor and the engine run it, and
    # a story can't ask for any other format.
    format_problem = story_rules.format_error(story_data)
    if format_problem:
        report.errors.append(format_problem)
    if not passages:
        report.errors.append("Story has no passages")
        return _check_result(report.errors, [])

    by_name = {p.get("name", ""): p for p in passages}
    init_text = (by_name.get("StoryInit") or {}).get("text", "")
    report.errors += _passage_list_errors(passages, start_passage)
    if "StoryInit" in by_name:
        report.errors += _story_init_errors(init_text)

    # What each scene may contain (docs/STORY-RULES.md): an allow-list read
    # without running anything - SugarCube would run much of it as code. Also
    # the Story JavaScript: handed in, it makes the story wait. Run before the
    # structure rules, which need to know the scenes the check can't fully read.
    rules = story_rules.check_story(passages, story_data, pasted.sources)
    for scene, line, kind, message in pasted.findings:
        if kind == story_rules.BLOCK:
            report.errors.append(message)
            continue
        rules.warnings.append(story_rules.finding(f"Passage '{scene}'", line, kind, message))
        if kind in story_rules.HOLDING_KINDS:
            rules.waiting.add(scene)

    # The story's genres, so players can find it: $meta_genres in StoryInit,
    # 1 to 5 from the genre list (backend/story_genres.py); a list that is
    # there but refused is reported by the story check itself.
    if rules.genres is None and not rules.genres_seen:
        hint = " ($meta_genre needs an s: $meta_genres)" if _re.search(r"\$meta_genre\b", init_text) else ""
        report.errors.append(
            "StoryInit must list the story's genres, 1 to 5 from the Story Tags list in the "
            f"Library, like {story_rules.GENRES_EXAMPLE}" + hint
        )

    # The editor keeps the Story Stylesheet and Story JavaScript in storyData,
    # not as passages (an imported .twee may still carry them as tagged
    # passages, which the passage checks cover).
    report.errors += _image_rule_errors(
        list(passages) + [{"name": "Story Stylesheet", "text": story_data.get("stylesheet") or ""}],
        report.findings,
    )
    non_scenes = {
        p.get("name", "") for p in passages
        if p.get("name", "") in story_rules.REFUSED_PASSAGES
        or any(str(t).lower() in story_rules.NON_SCENE_TAGS for t in (p.get("tags") or []))
    }
    graph = _StoryGraph(_scene_ways(passages, non_scenes, rules, report))
    _run_away_errors(rules, graph, graph.reachable_from("Retreat"), report)
    _check_structure(passages, start_passage, non_scenes, rules, graph, report)
    report.errors += rules.errors

    # The test party: checked like real characters, then stored with the
    # submission (testCharacters) instead of as a scene.
    test_scene = by_name.get(TEST_CHARACTERS_PASSAGE)
    party, party_errors = test_characters.read_party(
        test_scene.get("text", "") if test_scene else None, _extract_set_value(init_text, "meta_maxCharNum")
    )
    report.errors += party_errors

    notes = [story_rules.finding("", None, story_rules.NOTE, w) for w in report.notes]
    return _check_result(
        report.errors, rules.warnings + report.findings + notes, has_code=rules.has_code,
        testCharacters=party, legendPoints=rules.legend_points,
    )


def _passage_list_errors(passages: list, start_passage: str) -> List[str]:
    """Unique scene names, a start passage that exists, the required scenes."""
    errors: List[str] = []
    names = [p.get("name", "") for p in passages]
    # Duplicate passage names — links become ambiguous.
    seen: set = set()
    for n in names:
        if n in seen:
            errors.append(f"Duplicate passage name '{n}' — names must be unique")
        seen.add(n)
    if not start_passage:
        errors.append("No start passage is set for the story")
    elif start_passage not in {p.get("id", "") for p in passages}:
        errors.append(f"Start passage ID '{start_passage}' does not match any passage")
    # Required template passages. StoryInit is startup code; LastResort is the
    # fault-recovery scene the engine routes to when a scene link is broken or
    # missing, so the player can always exit gracefully; Retreat is the
    # always-available voluntary-exit scene. (Retreat is an ordinary reachable
    # scene, so the normal structural rules below also apply to it.)
    for required in ("StoryInit", "LastResort", "Retreat"):
        if required not in names:
            errors.append(f"Missing required '{required}' passage")
    return errors


def _story_init_errors(init_text: str) -> List[str]:
    """StoryInit's required values and the rules for each kind of them."""
    errors: List[str] = []
    for var in _REQUIRED_VARS:
        if not _re.search(rf"<<set\s+\${_re.escape(var)}\b", init_text):
            errors.append(f"StoryInit must initialise ${var} (e.g. <<set ${var} to ...>>)")

    # Bound the numeric metadata fields that carry a valid range. Only checked
    # when the field is present (absence is already reported above) and parses
    # as a whole number.
    for var, (lo, hi) in _NUMERIC_META_RANGES.items():
        value = _extract_set_value(init_text, var)
        if value is None:
            continue
        if not isinstance(value, int) or isinstance(value, bool) or not (lo <= value <= hi):
            errors.append(
                f"${var} must be a whole number from {lo} to {hi} (got {value!r})"
            )

    # Text metadata must be a quoted string ('...' or "..."). Unquoted,
    # SugarCube evaluates the value as JavaScript: a bare word is an
    # undefined variable and StoryInit fails when played ("trial is not
    # defined"), even when the text itself would be valid.
    unquoted: set = set()
    for var in _QUOTED_META_FIELDS:
        m = _re.search(
            rf"<<set\s+\${_re.escape(var)}(?:\s+to\s+|\s*=(?!=)\s*)(.+?)>>", init_text, _re.DOTALL
        )
        if not m:
            continue  # missing is reported above
        raw = m.group(1).strip()
        if not (len(raw) >= 2 and raw[0] in ("'", '"') and raw[-1] == raw[0]):
            unquoted.add(var)
            errors.append(
                f"${var} must be a quoted string, e.g. <<set ${var} to 'text'>> "
                f"or \"text\" (got {raw})"
            )

    for var, allowed in _ENUM_META_VALUES.items():
        value = _extract_set_value(init_text, var)
        if value is None or var in unquoted:
            continue
        if value not in allowed:
            choices = ", ".join(f'"{a}"' for a in allowed)
            errors.append(f"${var} must be one of {choices} (got {value!r})")

    # Every adventure starts with the Run away button offered (decided
    # 2026-11-25): StoryInit sets $meta_allowRunAway to true, and only to
    # true. A scene may still switch it off (an ambush) and on again.
    for raw in _re.findall(
        rf"<<set\s+\${_re.escape(_RUN_AWAY_VAR)}\b\s*(.*?)>>", init_text, _re.DOTALL
    ):
        if not _re.fullmatch(r"(?:to\s+|=\s*)true", raw.strip()):
            errors.append(
                f"StoryInit must set ${_RUN_AWAY_VAR} to true - every adventure starts with "
                f"the Run away button; a scene may switch it off later "
                f"(got <<set ${_RUN_AWAY_VAR} {raw.strip()}>>)"
            )

    # A practice story: true or false, nothing else (missing = false).
    for raw in _re.findall(rf"<<set\s+\${_QUEST_VAR}\b\s*(.*?)>>", init_text, _re.DOTALL):
        if not _re.fullmatch(r"(?:to\s+|=\s*)(?:true|false)", raw.strip()):
            errors.append(
                f"${_QUEST_VAR} is true for a practice story and false (or left out) for a real one "
                f"(got <<set ${_QUEST_VAR} {raw.strip()}>>)"
            )

    # Free-text fields must hold some content: at least one non-whitespace
    # character (a single letter or digit is fine; blank/space-only is not).
    for var in _STRING_META_FIELDS:
        value = _extract_set_value(init_text, var)
        if value is None or var in unquoted:
            continue
        if not (isinstance(value, str) and value.strip()):
            errors.append(
                f"${var} must be non-empty text (not only spaces) (got {value!r})"
            )
        elif var == "meta_title":
            # The title players see: letters, digits, spaces and - ? ! & ', at most 80 characters.
            problem = story_rules.story_title_problem(value)
            if problem:
                errors.append(problem)
    return errors


def _scene_ways(passages: list, non_scenes: set, rules, report: _Report) -> dict:
    """Each scene's ways on (links, picture links, the ways commands write),
    checking each scene's own rules on the way: a scene leads on or ends the
    story, an ending is a dead end, StoryInit leads nowhere and holds at most
    the cover. Returns {scene: [scenes it leads to]}."""
    name_set = {p.get("name", "") for p in passages}
    outgoing: dict = {}
    for p in passages:
        name = p.get("name", "")
        text = p.get("text", "")

        # TestCharacters is data for the editor's Test, not a scene: it has no
        # links, needs no ending and is removed on submit. Nothing may lead to
        # it (checked below, for links and for quoted names in macros).
        # A refused or not-yet-played special scene or scene tag (widget,
        # script, stylesheet, media, PassageHeader...) isn't a scene: the story
        # rules report it once, without structural noise.
        if name == TEST_CHARACTERS_PASSAGE or name in non_scenes:
            outgoing[name] = []
            continue
        if _QUOTED_TEST_CHARACTERS_RE.search(text):
            report.errors.append(
                f"Passage '{name}' leads to {TEST_CHARACTERS_PASSAGE} — it only holds the "
                "test characters for the editor and is removed on submit, so no scene may lead to it"
            )

        # Validate hotspot geometry; the [[links]] inside are checked below.
        _check_area_macros(name, text, report.errors, report.notes)

        # Links, and image-link macros [img[src][passage]], which navigate like
        # a link when clicked: the destination must exist and counts as an
        # outgoing edge (the scene is not a dead end).
        targets = []
        for body in _LINK_RE.findall(text) + _IMG_LINK_RE.findall(text):
            target = _validate_link_target(name, _link_target(body), name_set, report.errors)
            if target:
                targets.append(target)

        # Ways on that commands write: a button's quoted destination, <<goto>>
        # in a button or link, every scene of a random jump. A scene whose only
        # exit is such a button isn't a dead end. (A missing scene is reported
        # by the story check below.)
        for target in story_rules.macro_exits(name, text):
            if target in name_set and target not in targets:
                targets.append(target)

        outgoing[name] = targets

        if name == "StoryInit":
            report.errors += _story_init_scene_errors(text, targets)
            continue
        # LastResort is the fault-recovery scene. Its own rule (it sets
        # "lastresort") is checked with the endings below; it is exempt from the
        # normal ending/terminal rules so it isn't required to be a counted ending.
        # Other reserved passages are exempt from the structural rules below.
        if name == "LastResort" or name in _RESERVED_PASSAGES:
            continue

        if not text.strip():
            report.notes.append(f"Passage '{name}' is empty")

        # A terminal (link-less) node must declare itself an ending. In a scene
        # the check can't fully read, a way on may hide in what it can't read:
        # then a warning (the scene waits anyway).
        if not targets and name not in rules.ending_scenes:
            if name in rules.waiting:
                report.findings.append(story_rules.finding(
                    f"Passage '{name}'", None, story_rules.UNSUPPORTED,
                    "has no way on the check can read and doesn't set $isEnding - "
                    "every scene leads on or ends the story",
                ))
            else:
                report.errors.append(
                    f"Passage '{name}' has no outgoing links and doesn't set $isEnding — "
                    f"all final nodes must be marked as endings, like {ENDING_EXAMPLE}"
                )

        # An ending is terminal: a node that still routes onward cannot be one.
        if targets and name in rules.ending_scenes:
            report.errors.append(
                f"Passage '{name}' is marked as an ending but has outgoing links — "
                "remove its <<set $isEnding>> (an ending scene must be a dead end)"
            )
    return outgoing


def _story_init_scene_errors(text: str, targets: list) -> List[str]:
    """StoryInit is startup code: it must not navigate (nor end the story,
    which the story check refuses)."""
    errors: List[str] = []
    if targets:
        errors.append("StoryInit must not have outgoing links")
    # The story's cover, optional (since 2026-11-25): at most one uploaded
    # image, shown with the title and description wherever the story is listed;
    # without one the platform shows its own. Players never see StoryInit, so a
    # second image there is a mistake. (That it was really uploaded is checked
    # on submit, with every other [img[...]]; a web address or other bad name is
    # reported by _image_rule_errors.)
    covers = [m.group(1).split("|")[-1].strip() for m in _IMG_MACRO_RE.finditer(text)]
    if len(covers) > 1:
        errors.append(
            "StoryInit holds at most one image, the story's cover, found "
            + ", ".join(f"'{c}'" for c in covers)
        )
    return errors


class _StoryGraph:
    """The scenes and the ways between them: `outgoing` {scene: [scenes]},
    `incoming` {scene: {scenes leading to it}}."""

    def __init__(self, outgoing: dict) -> None:
        self.outgoing = outgoing
        self.incoming: dict = {}
        for src, tgts in outgoing.items():
            for tgt in tgts:
                self.incoming.setdefault(tgt, set()).add(src)

    def reachable_from(self, root: str) -> set:
        """Scenes reachable by following links from root (root included)."""
        seen: set = set()
        stack = [root]
        while stack:
            current = stack.pop()
            if current in seen:
                continue
            seen.add(current)
            stack.extend(self.outgoing.get(current, []))
        return seen

    def has_ending(self, nodes: set, rules) -> bool:
        """True if any scene in the set is a dead end marked as an ending."""
        return any(n in rules.ending_scenes and not self.outgoing.get(n) for n in nodes)


def _run_away_errors(rules, graph: _StoryGraph, retreat: set, report: _Report) -> None:
    """Run away is switched off only for single scenes (the user, 2026-12-10):
    the engine sets $meta_allowRunAway back to true as each scene starts, and no
    scene that switches it off leads to another that does (itself included), so
    even an endless ring lets a player leave by the next scene. Such a scene
    switches it off whole, never inside an <<if>> (the story check), and always
    ends the story or shows a way on, whatever its <<if>>s show (the user,
    2026-12-12): without Run away, a player who gets neither would be held
    there for good. The Retreat story's scenes never set it (_retreat_errors)."""
    for name in sorted(rules.run_away_locked - retreat):
        for target in graph.outgoing.get(name, []):
            if target in rules.run_away_locked:
                where = "back to itself" if target == name else f"to '{target}', which switches it off too"
                report.errors.append(
                    f"Passage '{name}' switches Run away off and leads {where} - Run away is switched off "
                    "only for single scenes, so the next scene always offers it again"
                )
        outline = rules.outlines.get(name)
        if outline is None:
            continue
        # A scene with no way on and no ending, an ending with ways on, and a
        # refused way or ending are reported on their own (_scene_ways, the
        # story check): here only the ones an <<if>> may hide.
        if name in rules.ending_scenes:
            if outline.always_ends() or graph.outgoing.get(name) or not rules.endings.get(name):
                continue
            problem = (
                "switches Run away off and ends the story only in some branches of its <<if>> - with Run away "
                "off, a player who gets no ending is stuck there for good: set $isEnding in every branch (an "
                "<<if>> with an <<else>>) or outside the <<if>>"
            )
        else:
            if not outline.ways or outline.always_leads_on():
                continue
            problem = (
                "switches Run away off, but an <<if>> may hide all its ways on - with Run away off, a player "
                "who sees none of them is stuck there for good: put a way on outside any <<if>>, or one in "
                "every branch of an <<if>> with an <<else>>"
            )
        if name in rules.waiting:
            report.findings.append(story_rules.finding(
                f"Passage '{name}'", None, story_rules.UNSUPPORTED,
                problem + " (the check can't read all of this scene, so one may be hidden there)",
            ))
        else:
            report.errors.append(f"Passage '{name}' {problem}")


def _retreat_errors(rules, retreat: set, non_scenes: set, report: _Report, has_ending: bool) -> None:
    """The Retreat story is where Run away leads, so it never offers Run away,
    and it always gets a player out (the user, 2026-12-12): none of its scenes
    sets $meta_allowRunAway, and from every one of them a way on that no <<if>>
    can hide leads on toward one of its endings. Loops are fine as long as such
    a way leads out of them. Every scene but these may be a ring with no way
    out (docs/QUESTS.md decision 6): there the player still has Run away.

    Worked out backwards from the scenes that always end: a scene gets a player
    out when it always shows a way on to one that does
    (backend.story_rules.scene.ExitOutline). Past a scene the check can't fully
    read, a scene that seems to trap a player only waits, like a missing ending
    (_check_structure); with no ending at all, that one error says it."""
    for name in sorted(retreat & rules.sets_run_away):
        report.errors.append(
            f"Passage '{name}' is part of the Retreat story and sets $meta_allowRunAway - the Retreat story "
            "is where Run away leads, so it never offers Run away: only the main story's scenes switch it off"
        )
    if not has_ending:
        return
    outlines = rules.outlines
    # A refused or unread scene, and one with a refused ending, is reported on
    # its own, so it doesn't also count against the scenes before it.
    out = {
        name for name in retreat
        if name in non_scenes or name not in outlines or (name in rules.ending_scenes and not rules.endings.get(name))
    }
    grown = True
    while grown:
        grown = False
        for name in sorted(retreat - out):
            outline = outlines[name]
            if outline.always_ends() or outline.always_leads_to(out):
                out.add(name)
                grown = True
    stuck = retreat - out

    # Named: where a player gets stuck, not every scene before it - one that
    # only leads on into such places gets a player out once they do.
    def into_stuck(name: str) -> set:
        return {t for targets, _ in outlines[name].ways for t in targets if t in stuck}

    loops = _on_loops(stuck, into_stuck)
    unsure = bool(retreat & rules.waiting)
    for name in sorted(stuck):
        if name not in loops and outlines[name].always_leads_to(retreat - {name}) and name not in rules.ending_scenes:
            continue
        if name in rules.ending_scenes:
            message = (
                f"Passage '{name}' ends the Retreat story only in some branches of its <<if>> - a player who "
                "ran away has no Run away left, so a Retreat scene always ends or leads on: set $isEnding in "
                "every branch (an <<if>> with an <<else>>) or outside the <<if>>"
            )
        else:
            message = (
                f"Passage '{name}' of the Retreat story may never reach an ending - a player who ran away has "
                "no Run away left, so every Retreat scene needs a way on toward an ending that no <<if>> "
                "hides: outside any <<if>>, or in every branch of an <<if>> with an <<else>>"
            )
        if unsure:
            report.findings.append(story_rules.finding(
                "Story", None, story_rules.UNSUPPORTED,
                message + " (the check can't follow every way on, so it may be hidden there)",
            ))
        else:
            report.errors.append(message)


def _on_loops(scenes: set, leads) -> set:
    """The scenes that can come back to themselves through these scenes
    (`leads(scene)`: where each leads among them)."""
    found = set()
    for start in scenes:
        seen: set = set()
        stack = list(leads(start))
        while stack:
            current = stack.pop()
            if current == start:
                found.add(start)
                break
            if current not in seen:
                seen.add(current)
                stack.extend(leads(current))
    return found


def _special_scene_errors(name_set: set, graph: _StoryGraph) -> List[str]:
    """LastResort stands alone, and no scene leads to Retreat or TestCharacters."""
    errors: List[str] = []
    # LastResort is standalone: it links nowhere and nothing links to it.
    if "LastResort" in name_set:
        if graph.outgoing.get("LastResort"):
            errors.append(
                "LastResort must not have outgoing links — it is a standalone "
                "fault-recovery scene"
            )
        if graph.incoming.get("LastResort"):
            errors.append(
                "Nothing may link to LastResort — the engine routes to it on a "
                "fault; it is not a story destination"
            )
    # Retreat is opened only by the platform's Run away button (in the in-game
    # settings): no scene may lead to it, not even one of its own story, so
    # running away is always that one click and counted once
    # (adventures._count_run_away).
    for src in sorted(graph.incoming.get("Retreat", ())):
        errors.append(
            f"Passage '{src}' leads to Retreat — only the Run away button opens it, "
            "so no scene may lead there"
        )
    # TestCharacters is editor-only test data: no scene may link to it.
    for src in sorted(graph.incoming.get(TEST_CHARACTERS_PASSAGE, ())):
        errors.append(
            f"Passage '{src}' leads to {TEST_CHARACTERS_PASSAGE} — it only holds the "
            "test characters for the editor and is removed on submit, so no scene may lead to it"
        )
    return errors


def _check_structure(passages: list, start_passage: str, non_scenes: set, rules, graph: _StoryGraph,
                     report: _Report) -> None:
    """The two stories and their endings.

    The playable content is two INDEPENDENT scene graphs: the main story rooted
    at the start passage, and the Retreat story rooted at "Retreat" (the
    voluntary-exit adventure the engine offers on every scene). They must not
    interconnect; each must be internally reachable and reach at least one
    ending. LastResort is a single isolated fault-recovery node. (A scene in one
    graph linking into the other is caught by the independence check, so links
    WITHIN a graph - including a scene looping back to its own Start or Retreat
    root - are fine.)"""
    names = [p.get("name", "") for p in passages]
    name_set = set(names)
    report.errors += _special_scene_errors(name_set, graph)

    start_name = next((p.get("name", "") for p in passages if p.get("id", "") == start_passage), "")
    start_reachable = graph.reachable_from(start_name) if start_name else set()
    retreat_reachable = graph.reachable_from("Retreat") if "Retreat" in name_set else set()

    # Each story must reach at least one ending (a dead end that sets $isEnding).
    # Past a scene the check can't fully read it can't follow the story: then
    # a missing ending is a warning (the story waits anyway).
    def no_ending(reachable: set, message: str) -> None:
        if reachable & rules.waiting:
            report.findings.append(story_rules.finding(
                "Story", None, story_rules.UNSUPPORTED,
                message + " (the check can't follow every way on, so it may be hidden there)",
            ))
        else:
            report.errors.append(message)

    if start_name and not graph.has_ending(start_reachable, rules):
        no_ending(
            start_reachable,
            "The main story has no ending — at least one scene reachable from the "
            f"start passage must be a dead end that sets $isEnding, like {ENDING_EXAMPLE}",
        )
    if "Retreat" in name_set:
        retreat_ends = graph.has_ending(retreat_reachable, rules)
        if not retreat_ends:
            no_ending(
                retreat_reachable,
                "The Retreat story has no ending — at least one scene reachable from "
                'Retreat must be a dead end with <<set $isEnding to "failure">> (running away is a failure)',
            )
        _retreat_errors(rules, retreat_reachable, non_scenes, report, retreat_ends)

    # The two stories must be completely independent — no scene in both graphs.
    overlap = sorted(start_reachable & retreat_reachable)
    if overlap:
        report.errors.append(
            "The main story and the Retreat story must be independent graphs, but "
            "these scenes are reachable from both: "
            + ", ".join(f"'{n}'" for n in overlap)
        )

    # How each ending ends (docs/STORY-RULES.md "Endings"): LastResort, and
    # only LastResort, sets "lastresort"; the Retreat story ends only in
    # failures; the main story in "success" or "failure", at least one of them
    # a success; and every success and failure is listed in $meta_endings.
    # Scenes in both graphs are reported above.
    report.errors += _ending_placement_errors(rules.endings, retreat_reachable, set(overlap))
    if "LastResort" in name_set:
        last = rules.endings.get("LastResort", [])
        if not last or any(v != story_rules.LASTRESORT for v in last):
            report.errors.append(
                f"LastResort must contain {LAST_RESORT_ENDING} — a fault must not count as a playthrough"
            )
    main_values = [
        v for n in start_reachable - set(overlap)
        if n in rules.endings and not graph.outgoing.get(n)
        for v in rules.endings[n]
    ]
    if main_values and not any(story_rules.ending_kind(v) == story_rules.SUCCESS for v in main_values):
        no_ending(
            start_reachable,
            'The main story has no success ending — at least one of its endings sets $isEnding to '
            '"success" (a name may follow, like "success:dragon_slain")',
        )
    declared_errors, declared_notes = _ending_declaration_problems(rules.endings, rules.declared_endings)
    report.errors += declared_errors
    report.findings += declared_notes

    # Any playable scene reached by neither root is detached (advisory) - when
    # the check can follow every way on. Past a scene it can't fully read it
    # can't tell, and the story waits anyway.
    if (start_reachable | retreat_reachable) & rules.waiting:
        return
    for name in names:
        if (name in _RESERVED_PASSAGES or name in non_scenes
                or name in ("LastResort", "Retreat", TEST_CHARACTERS_PASSAGE)
                or name in start_reachable or name in retreat_reachable):
            continue
        report.notes.append(f"Passage '{name}' is unreachable from the start passage or Retreat")


def _played_story(passages: list, story_data: dict) -> story_paste.Pasted:
    """The story as players play it: widgets, includes, PassageHeader and
    PassageFooter pasted in (backend/story_paste.py), as the check read it."""
    return story_paste.paste_story(passages, (story_data or {}).get("startPassage", ""))


def _check_result(errors: list, findings: list, has_code: bool = False, **extra) -> dict:
    """_check_twine_syntax's answer from its refusals and warnings."""
    return {
        "errors": errors,
        "warnings": [story_rules.finding_text(w) for w in findings],
        "findings": findings,
        "hasCode": has_code or any(w["kind"] == story_rules.CODE for w in findings),
        "held": any(w["kind"] in story_rules.HOLDING_KINDS for w in findings),
        **extra,
    }


_WAITS_SUMMARY = (
    "This story waits: it uses JavaScript or something the platform can't play yet "
    "(marked below), so it can't go live until there are rules for that - expect a long review."
)


def _warning_lines(result: dict) -> List[str]:
    """The warnings as the editor shows them after a submit or a Save review:
    what makes the story wait first, under a line that says so."""
    findings = result.get("findings") or []
    holding = [w for w in findings if w["kind"] in story_rules.HOLDING_KINDS]
    others = [w for w in findings if w["kind"] not in story_rules.HOLDING_KINDS]
    lines = [story_rules.finding_text(w) for w in holding + others]
    return ([_WAITS_SUMMARY] if holding else []) + lines


# How long a submission stays open for resubmission. Must match REVIEW_WINDOW_MS
# in app/library/page.tsx, which shows the countdown.
_REVIEW_WINDOW = timedelta(days=7)


def _review_window_closed(review_doc: Optional[dict], now: datetime) -> bool:
    """True once a submitted story's 7-day window has run out.

    Until then the author may resubmit (which restarts the window). After it, the
    frozen snapshot waits for review and must not be overwritten. The window is
    anchored on lastUpdate (the server's time of every submit).
    """
    if not review_doc or review_doc.get("status") != "submitted":
        return False
    return now >= datetime.fromisoformat(review_doc["lastUpdate"]) + _REVIEW_WINDOW


# A story that passed review is live. Its author never resubmits it: changes go
# out as a new story with a new id (the editor's Duplicate gives one), and only
# the platform fixes bugs in a live story.
_LIVE_STORY_LOCKED = (
    "This story is live, so it can't be resubmitted. To publish changes, "
    "duplicate it in the editor and submit the copy as a new story."
)


def _submit_refusal(review_doc: Optional[dict], now: datetime) -> Optional[str]:
    """Why the author can't submit this story now, or None if they can.

    Allowed: a story without a review entry (new, or rejected - a rejection
    deletes the entry) and one still waiting for review inside its 7-day
    window. Any other status - `approved`, i.e. live, or one a later review
    step adds - is locked for the author.
    """
    if not review_doc:
        return None
    if review_doc.get("status") != "submitted":
        return _LIVE_STORY_LOCKED
    if _review_window_closed(review_doc, now):
        return "Review window closed — this story is locked until it has been reviewed"
    return None


async def _store_review_entry(db, address: str, story_id: str, review_doc: dict) -> None:
    """Write the frozen review entry, replacing only one still waiting for
    review - in one transaction with a look at twine_live, so a story that went
    live after the submit check (an approval at the very end of its 7 days)
    never gets a waiting entry again: 409. An approval running at the same
    moment conflicts on the entry, and the loser runs again and sees the other
    side. An `approved` record (kept after Approve) hits the unique (address,
    storyId) index: 409."""

    async def store() -> Optional[str]:
        if await db.twine_live.find_one({"_id": story_id}, {"_id": 1}):
            return "live"
        await db.twine_review.update_one(
            {"address": address, "storyId": story_id, "status": "submitted"},
            {"$set": review_doc},
            upsert=True,
        )
        return "stored"

    try:
        outcome = await run_in_transaction(store)
    except DuplicateKeyError:
        outcome = "live"
    if outcome != "stored":
        raise HTTPException(status_code=409, detail=_LIVE_STORY_LOCKED)


async def _story_store_problems(db, owner: str, story_id: str, passages: list, image_stage: str) -> list:
    """What keeps a checked story's text from being stored as `owner`'s
    submission: a second free story, or an image that isn't in `image_stage`
    (the author's uploads on submit; the frozen review copy for a reviewer's
    edit, which can't add images)."""
    errors: list = []
    # One free story per author; a practice story ($meta_quest true) isn't one.
    access = _extract_storyinit_metadata(passages, ["meta_access"]).get("meta_access")
    if access == "free" and not _is_quest(passages):
        other = await _other_free_story(db, owner, story_id)
        if other:
            title = (other.get("metadata") or {}).get("meta_title") or other.get("name") or other["storyId"]
            errors.append(
                f"You already have a free story ('{title}') — each author may submit "
                "one free story. Set $meta_access to 'trial' or 'paid'."
            )
    errors.extend(_missing_image_problems(owner, story_id, passages, image_stage))
    return errors


def _missing_image_problems(owner: str, story_id: str, passages: list, image_stage: str) -> list:
    """Every [img[...]] must point at an image that is really there in `image_stage`."""
    image_refs = _collect_image_refs(passages)
    if not image_refs:
        return []
    try:
        available = {img["filename"] for img in twine_images.list_images(owner, image_stage, story_id)}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not list story images: {exc}")
    return [
        f"Image '{ref}' is referenced in the story but has not been uploaded"
        for ref in sorted(image_refs)
        if ref not in available
    ]


def _snapshot_fields(doc: dict, passages: list) -> dict:
    """The fields of a review entry worked out from the story's text. Displayed
    metadata is public (shown on the review queue); private metadata holds PII
    for the gated reviewer UI only and is never returned publicly. `tags` are
    the story's genres ($meta_genres). Read from the story as it is played:
    widgets and includes pasted in, so the scene count leaves them out and the
    Legend points count their changes where they are used."""
    played = _played_story(passages, doc.get("storyData") or {})
    rules = story_rules.check_story(played.passages, doc.get("storyData") or {}, played.sources)
    return {
        "metadata": _extract_storyinit_metadata(passages, _METADATA_FIELDS),
        "privateMeta": _extract_storyinit_metadata(passages, _PRIVATE_META_FIELDS),
        # A practice story: marked in the Library, never live, swept after its 7 days.
        "quest": _is_quest(passages),
        # Non-PII, public queue stats.
        "sceneCount": _count_playable_scenes(played.passages),
        "tags": rules.genres or [],
        "coverImage": _story_cover(passages),
        # Most the story can move each Legend pair per character (the sum of
        # its written changes, at most 10): set aside at a character's first run.
        "legendPoints": rules.legend_points,
    }
