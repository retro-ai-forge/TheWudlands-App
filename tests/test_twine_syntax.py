"""Unit tests for the Twine story submission syntax checker.

These are pure-function tests (no DB, no network): they exercise
`_check_twine_syntax`, which the submit-for-review endpoint runs to decide
whether a story is accepted.
"""

import json

import pytest

from backend.submission import (
    _check_twine_syntax,
    _count_playable_scenes,
    _without_test_characters,
)
from backend.twine_graph import _link_target


def _story(passages, start="1", fmt="SugarCube", with_retreat=True, tags=("adventure",), version="2.37.3"):
    # Retreat is a required scene (the always-available voluntary-exit ending),
    # injected by default so each test can focus on the rule it exercises. Pass
    # with_retreat=False to omit it (e.g. to test the missing-Retreat error, or
    # a deliberately incomplete story). A story-level tag is included by default
    # (every real story carries at least one); pass tags=() to omit.
    passages = list(passages)
    if with_retreat and not any(p.get("name") == "Retreat" for p in passages):
        passages.append(
            _p("retreat", "Retreat", "You withdraw. <<set $isEnding to 'failure'>>")
        )
    return {
        "name": "Probe story",
        "storyData": {
            "startPassage": start, "storyFormat": fmt, "storyFormatVersion": version, "tags": list(tags),
        },
        "passages": passages,
    }


def _p(id, name, text, tags=None):
    return {"id": id, "name": name, "text": text, "tags": tags or []}


# A StoryInit body that initialises every mandatory metadata field, for fixtures
# that expect a clean (error-free) result.
VALID_INIT = (
    "<<set $meta_title to 'Title'>>"
    "<<set $meta_description to 'Desc'>>"
    "<<set $meta_author to 'Auth'>>"
    "<<set $meta_maxCharNum to 1>>"
    "<<set $meta_adventureTier to 1>>"
    "<<set $meta_durationWeeks to 1>>"
    "<<set $meta_access to 'paid'>>"
    "<<set $meta_genres to ['adventure']>>"
    "<<set $meta_allowRunAway to true>>"
    "<<set $meta_endings to ['success', 'failure']>>"
    "[img[cover.webp]]"
)


# --- link target parsing -----------------------------------------------------


def test_link_target_all_forms():
    assert _link_target("Target") == "Target"
    assert _link_target("Display|Target") == "Target"
    assert _link_target("Display->Target") == "Target"
    assert _link_target("Target<-Display") == "Target"
    assert _link_target("Display|Target][$x to 1") == "Target"


# --- happy path --------------------------------------------------------------


def test_valid_story_passes():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "Welcome [[End]]"),
                _p("2", "End", "The end. <<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "The tunnel collapses. <<set $isEnding to 'lastresort'>>"),
            ]
        )
    )
    assert result["errors"] == []
    assert result["warnings"] == []


def test_display_and_arrow_links_resolve():
    # Links written with |, -> and <- must all resolve without "does not exist".
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[Go east->East]] [[West<-Go west]] [[Label|North]]"),
                _p("2", "East", "<<set $isEnding to 'success'>>"),
                _p("3", "West", "<<set $isEnding to 'success'>>"),
                _p("4", "North", "<<set $isEnding to 'success'>>"),
                _p("5", "LastResort", "You are lost. <<set $isEnding to 'lastresort'>>"),
            ]
        )
    )
    assert result["errors"] == []


# --- format / structure ------------------------------------------------------


def test_non_sugarcube_rejected():
    result = _check_twine_syntax(
        _story([_p("1", "Start", "<<set $isEnding to 'success'>>")], fmt="Harlowe")
    )
    assert any("SugarCube" in e for e in result["errors"])


def test_missing_story_init():
    result = _check_twine_syntax(
        _story([_p("1", "Start", "<<set $isEnding to 'success'>>")])
    )
    assert any("StoryInit" in e for e in result["errors"])


def test_missing_LastResort():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[End]]"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
            ]
        )
    )
    assert any("LastResort" in e for e in result["errors"])


def test_missing_Retreat():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[End]]"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
            ],
            with_retreat=False,
        )
    )
    assert any("Retreat" in e for e in result["errors"])


def test_LastResort_must_mark_run_not_counted():
    # A LastResort without <<set $isEnding to 'lastresort'>> would wrongly charge the
    # player for a platform fault.
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[End]]"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "The tunnel collapses."),
            ]
        )
    )
    assert any("LastResort" in e and "lastresort" in e for e in result["errors"])


def test_LastResort_is_not_flagged_unreachable():
    # LastResort is reached on a fault, not via a link, so it must not warn.
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[End]]"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "The tunnel collapses. <<set $isEnding to 'lastresort'>>"),
            ]
        )
    )
    assert result["errors"] == []
    assert not any("unreachable" in w.lower() for w in result["warnings"])


def test_missing_start_passage():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "<<set $isEnding to 'success'>>"),
            ],
            start="",
        )
    )
    assert any("start passage" in e.lower() for e in result["errors"])


def test_a_story_begins_at_the_scene_called_start():
    scenes = [
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", "Welcome [[Cave]]"),
        _p("2", "Cave", "Dark. [[End]]"),
        _p("3", "End", "The end. <<set $isEnding to 'success'>>"),
        _p("4", "LastResort", "The tunnel collapses. <<set $isEnding to 'lastresort'>>"),
    ]
    assert _check_twine_syntax(_story(scenes))["errors"] == []
    # The rocket left on another scene after testing from there.
    moved = _check_twine_syntax(_story(scenes, start="2"))["errors"]
    assert moved == ["The story must begin at Start: select the Start scene and click Passage › Start Story Here, "
                     "so the green rocket stands on it"], moved
    # No scene called Start at all: the first scene renamed.
    renamed = [_p("1", "Gate", "Welcome [[Cave]]")] + [p for p in scenes if p["name"] != "Start"]
    assert "The story needs a scene called Start - every story begins there" in \
        _check_twine_syntax(_story(renamed))["errors"]


def test_duplicate_names():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[Dup]]"),
                _p("2", "Dup", "<<set $isEnding to 'success'>>"),
                _p("3", "Dup", "also"),
            ]
        )
    )
    assert any("Duplicate" in e for e in result["errors"])


@pytest.mark.parametrize("title", [
    "The Salt Road",
    "Who Goes There? Part 2 - The Crypt!",
    "Dörrwald 1847",
    "The King's Road",
    "Gold & Glory",
    "The King\u2019s Road",
    "a" * 80,
])
def test_meta_title_accepts_plain_words_up_to_80(title):
    init = VALID_INIT.replace("<<set $meta_title to 'Title'>>", f'<<set $meta_title to "{title}">>')
    result = _check_twine_syntax(_story([_p("1", "StoryInit", init)]))
    assert not any("meta_title" in e for e in result["errors"]), result["errors"]


@pytest.mark.parametrize("title, message", [
    ("a" * 81, "at most 80"),
    ("Gold + Glory", "- ? ! & ' only (found +)"),
    ("My Wudlands Story", "still the template's"),
    ("  my  wudlands STORY ", "still the template's"),
    ("Part 2: The Crypt", "(found :)"),
    ("Ashes, Bones and Blood", "(found ,)"),
    ("The End.", "(found .)"),
    ("Tale #2", "(found #)"),
    ("Road (Part 1)", "(found ( ))"),
])
def test_meta_title_refuses_long_or_odd_titles(title, message):
    init = VALID_INIT.replace("<<set $meta_title to 'Title'>>", f'<<set $meta_title to "{title}">>')
    result = _check_twine_syntax(_story([_p("1", "StoryInit", init)]))
    assert any("$meta_title" in e and message in e for e in result["errors"]), result["errors"]


def test_story_init_starts_with_run_away_allowed():
    """Every adventure starts with the Run away button: StoryInit sets
    $meta_allowRunAway to true and only to true; scenes may switch it."""
    for good in ("<<set $meta_allowRunAway to true>>", "<<set $meta_allowRunAway = true>>"):
        init = VALID_INIT.replace("<<set $meta_allowRunAway to true>>", good)
        ok = _check_twine_syntax(_story([_p("1", "StoryInit", init)]))
        assert not any("meta_allowRunAway" in e for e in ok["errors"]), good
    for bad in (
        "<<set $meta_allowRunAway to false>>",
        "<<set $meta_allowRunAway to 1>>",
        "<<set $meta_allowRunAway to 'true'>>",
        "<<set $meta_allowRunAway = false>>",
        "<<set $meta_allowRunAway to true>><<set $meta_allowRunAway to false>>",
    ):
        init = VALID_INIT.replace("<<set $meta_allowRunAway to true>>", bad)
        result = _check_twine_syntax(_story([_p("1", "StoryInit", init)]))
        assert any("must set $meta_allowRunAway to true" in e for e in result["errors"]), bad


_RUN_AWAY_OFF = "<<set $meta_allowRunAway to false>>"


def _run_away_story(*scenes, extra=(), start="[[Go|A]]"):
    """The story check of Start -> A and the given scenes; extra: (name, text, tags)."""
    passages = [_p("0", "StoryInit", VALID_INIT), _p("1", "Start", start),
                _p("9", "End", "<<set $isEnding to 'success'>>"),
                _p("8", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>")]
    passages += [_p(str(10 + i), name, text) for i, (name, text) in enumerate(scenes)]
    passages += [_p(str(50 + i), name, text, tags) for i, (name, text, tags) in enumerate(extra)]
    return _check_twine_syntax(_story(passages))


# --- Run away: any scene may switch it off (the user, 2026-12-13) -------------
# A player held anywhere has Break the thread (ARCHITECTURE.md "Break the
# thread"), so the check no longer looks at what follows a scene that switches
# Run away off: two in a row, a scene leading back to itself, a ring of them,
# its ways on inside an <<if>>. It only reads that the switch stands on its own.

_CELL = ("B", "Cell. [[Leave|End]]")


@pytest.mark.parametrize("scenes", [
    [("A", "Ambush! " + _RUN_AWAY_OFF + "[[Fight|B]]"), ("B", "Cell. " + _RUN_AWAY_OFF + "[[Leave|End]]")],
    [("A", "Ambush! " + _RUN_AWAY_OFF + "[[Again|A]] [[Leave|End]]")],
    [("A", _RUN_AWAY_OFF + "[[On|B]]"), ("B", _RUN_AWAY_OFF + "[[On|A]]")],  # a ring with no way out
    [("A", "Ambush! " + _RUN_AWAY_OFF + "<<if $gold gt 5>>[[Pay them off|End]]<</if>>")],
    [("A", "The end. " + _RUN_AWAY_OFF + "<<if $x>><<set $isEnding to 'success'>><<else>>"
           "<<set $isEnding to 'failure'>><</if>>")],
    [("A", "Ambush! " + _RUN_AWAY_OFF + '<<include "Trap">>[[On|B]]'), ("B", "<<trap>>[[On|A]]")],
])
def test_any_scene_may_switch_run_away_off(scenes):
    pulled_in = any("Trap" in text or "<<trap>>" in text for _, text in scenes)
    extra = [("Trap", _RUN_AWAY_OFF, None),
             ("Widgets", '<<widget "trap">>' + _RUN_AWAY_OFF + "<</widget>>", ["widget"])] if pulled_in else []
    result = _run_away_story(*scenes, extra=extra, start="[[Go|A]] [[Home|End]]")
    assert result["errors"] == [] and not result["held"], result["errors"]


def test_run_away_is_never_switched_by_a_click():
    result = _run_away_story(("A", "[[Fight|End][$meta_allowRunAway to false]]"))
    assert len(result["errors"]) == 1 and "never by a click" in result["errors"][0], result["errors"]
    assert _run_away_story(("A", "<<set $meta_allowRunAway to true>>[[Fight|End]]"))["errors"] == []


@pytest.mark.parametrize("odd", [
    "<<set $meta_allowRunAway to !true>>",
    "<<set State.variables.meta_allowRunAway to false>>",
    "<<print $meta_allowRunAway = false>>",
    "<<timed 1s>>" + _RUN_AWAY_OFF + "<</timed>>",
])
def test_run_away_off_the_check_cant_read_never_goes_live(odd):
    """Switched off in a way the check can't read, the story is refused or
    waits and can't be approved (reviews._approval_refusal)."""
    result = _run_away_story(("A", "Ambush! [[On|B]]"), ("B", "Cell. " + odd + "[[Leave|End]]"))
    assert result["errors"] or result["held"], odd


_WHOLE_SCENE = (
    "Passage 'A', line 1: <<set>>: $meta_allowRunAway is set for the whole scene, never inside an <<if>> or "
    "<<switch>> - to switch Run away off only sometimes, lead to a scene of its own that switches it off, like "
    "<<if $ambush>>[[Go on|Ambush]]<<else>>[[Go on|Road]]<</if>>"
)


@pytest.mark.parametrize("ambush, refused", [
    (_RUN_AWAY_OFF + "[[On|B]]", False),
    ("[[On|B]]" + _RUN_AWAY_OFF, False),
    ("<<nobr>>" + _RUN_AWAY_OFF + "[[On|B]]<</nobr>>", False),
    ("<<if $ambush>>" + _RUN_AWAY_OFF + "[[Fight|B]]<</if>>", True),
    ("<<if $x>>Calm.<<elseif $y>>" + _RUN_AWAY_OFF + "<</if>>[[On|B]]", True),
    ("<<if $x>>Calm.<<else>>" + _RUN_AWAY_OFF + "<</if>>[[On|B]]", True),
    ("<<if $x>><<if $y>>" + _RUN_AWAY_OFF + "<</if>><</if>>[[On|B]]", True),
    ("<<switch $gold>><<case 1>>" + _RUN_AWAY_OFF + "<<default>>Calm.<</switch>>[[On|B]]", True),
    ("<<switch $gold>><<case 1>>Calm.<<default>>" + _RUN_AWAY_OFF + "<</switch>>[[On|B]]", True),
    ("<<if $x>><<set $gold to 1, $meta_allowRunAway to false>><</if>>[[On|B]]", True),
    # switched back on only sometimes is switched off only sometimes
    (_RUN_AWAY_OFF + "<<if $x>><<set $meta_allowRunAway to true>><</if>>[[On|B]]", True),
])
def test_run_away_is_switched_off_for_a_whole_scene_never_inside_an_if(ambush, refused):
    """A scene switches Run away off or doesn't (the user, 2026-12-12), where
    it stands in the scene is free (2026-12-13): an ambush that happens only
    sometimes is a scene of its own. One error."""
    result = _run_away_story(("A", "Ambush! " + ambush), _CELL)
    assert result["errors"] == ([_WHOLE_SCENE] if refused else []), result["errors"]
    assert not result["held"]


@pytest.mark.parametrize("ambush, extra", [
    ('<<if $x>><<include "Trap">><</if>>[[On|B]]', [("Trap", _RUN_AWAY_OFF, None)]),
    ("<<trap>>[[On|B]]", [("Widgets", '<<widget "trap">><<if $x>>' + _RUN_AWAY_OFF + "<</if>><</widget>>",
                           ["widget"])]),
])
def test_run_away_pulled_in_inside_an_if_is_refused_too(ambush, extra):
    """<<include>> and widgets are pasted in before the check
    (backend/story_paste.py): where they are pasted counts."""
    result = _run_away_story(("A", "Ambush! " + ambush), _CELL, extra=extra)
    assert len(result["errors"]) == 1 and "never inside an <<if>> or <<switch>>" in result["errors"][0], \
        result["errors"]


# --- the Retreat story: free like the main story (the user, 2026-12-13) -------
# Run away leads there, and the play screen never offers it again inside the
# Retreat story, whatever $meta_allowRunAway says; a player held there has
# Break the thread. It still needs an ending, and only failures.

_FLED = ("Fled", "You got away. <<set $isEnding to 'failure'>>")


def _retreat_story(*scenes, main="[[Go|End]]"):
    """The story check of a short main story and the given Retreat story
    ((name, text), Retreat first)."""
    passages = [_p("0", "StoryInit", VALID_INIT), _p("1", "Start", main),
                _p("9", "End", "<<set $isEnding to 'success'>>"),
                _p("8", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>")]
    passages += [_p(f"r{i}", name, text) for i, (name, text) in enumerate(scenes)]
    return _check_twine_syntax(_story(passages))


@pytest.mark.parametrize("scenes", [
    [("Retreat", "You flee. " + _RUN_AWAY_OFF + "[[On|Fled]]"), _FLED],
    [("Retreat", "You flee. [[Left|Maze]] [[Right|Fled]]"), ("Maze", "Dark. [[On|Maze]]"), _FLED],
    [("Retreat", "You flee. [[On|Hall]] [[Run|Fled]]"), ("Hall", "<<if $hasKey>>[[Unlock|Fled]]<</if>>"), _FLED],
    [("Retreat", "You flee. [[On|Fled]]"), ("Fled", "<<if $x>><<set $isEnding to 'failure'>><</if>>")],
])
def test_the_retreat_story_may_loop_and_set_run_away(scenes):
    result = _retreat_story(*scenes)
    assert result["errors"] == [] and not result["held"], result["errors"]


def test_the_main_story_may_be_a_ring_with_no_way_out():
    """docs/QUESTS.md decision 6."""
    result = _retreat_story(("Retreat", "You flee. [[On|Fled]]"), _FLED,
                            ("Ring1", "Round. [[On|Ring2]]"), ("Ring2", "And round. [[On|Ring1]]"),
                            main="[[Go|End]] [[Wander|Ring1]]")
    assert result["errors"] == [] and not result["held"]


def test_a_retreat_story_without_an_ending_gets_one_error():
    result = _retreat_story(("Retreat", "You flee. [[On|Maze]]"), ("Maze", "[[On|Maze]]"))
    assert [e for e in result["errors"] if "Retreat" in e] == [
        "The Retreat story has no ending — at least one scene reachable from Retreat must be a dead end with "
        '<<set $isEnding to "failure">> (running away is a failure)'
    ]


def test_missing_required_metadata_field():
    # StoryInit sets everything except $meta_durationWeeks.
    partial_init = VALID_INIT.replace("<<set $meta_durationWeeks to 1>>", "")
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", partial_init),
                _p("1", "Start", "[[End]]"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
            ]
        )
    )
    assert any("durationWeeks" in e for e in result["errors"])


def _init_with(replacement_from: str, replacement_to: str) -> str:
    """VALID_INIT with one <<set>> line swapped, for range-bound fixtures."""
    assert replacement_from in VALID_INIT, f"fixture did not contain {replacement_from!r}"
    return VALID_INIT.replace(replacement_from, replacement_to)


def _check_init(init_text: str) -> dict:
    return _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", init_text),
                _p("1", "Start", "[[End]]"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
            ]
        )
    )


def test_access_accepts_free_trial_paid():
    for ok in ("free", "trial", "paid"):
        init = _init_with("<<set $meta_access to 'paid'>>", f"<<set $meta_access to '{ok}'>>")
        result = _check_init(init)
        assert not any("meta_access" in e for e in result["errors"]), f"{ok} should be accepted"


def test_access_accepts_single_or_double_quotes():
    for quoted in ("'trial'", '"trial"'):
        init = _init_with("<<set $meta_access to 'paid'>>", f"<<set $meta_access to {quoted}>>")
        result = _check_init(init)
        assert not any("meta_access" in e for e in result["errors"]), f"{quoted} should be accepted"


def test_access_must_be_quoted():
    # Unquoted, SugarCube reads `trial` as an undefined variable and StoryInit
    # breaks in play, so submit must refuse it even though the word is valid.
    init = _init_with("<<set $meta_access to 'paid'>>", "<<set $meta_access to trial>>")
    result = _check_init(init)
    assert any("meta_access" in e and "quoted" in e for e in result["errors"])


def test_access_rejects_unknown_value():
    for bad in ("'premium'", "'Paid'", "3"):
        init = _init_with("<<set $meta_access to 'paid'>>", f"<<set $meta_access to {bad}>>")
        result = _check_init(init)
        assert any("meta_access" in e for e in result["errors"]), f"{bad} should be rejected"


def test_access_is_required():
    init = _init_with("<<set $meta_access to 'paid'>>", "")
    result = _check_init(init)
    assert any("meta_access" in e for e in result["errors"])


def test_adventure_tier_out_of_range_rejected():
    for bad in ("0", "7"):
        init = _init_with("<<set $meta_adventureTier to 1>>", f"<<set $meta_adventureTier to {bad}>>")
        result = _check_init(init)
        assert any("adventureTier" in e for e in result["errors"]), f"tier {bad} should be rejected"


def test_adventure_tier_in_range_accepted():
    for ok in ("1", "6"):
        init = _init_with("<<set $meta_adventureTier to 1>>", f"<<set $meta_adventureTier to {ok}>>")
        result = _check_init(init)
        assert not any("adventureTier" in e for e in result["errors"]), f"tier {ok} should be accepted"


def test_max_char_num_out_of_range_rejected():
    for bad in ("0", "5"):
        init = _init_with("<<set $meta_maxCharNum to 1>>", f"<<set $meta_maxCharNum to {bad}>>")
        result = _check_init(init)
        assert any("maxCharNum" in e for e in result["errors"]), f"maxCharNum {bad} should be rejected"


def test_max_char_num_in_range_accepted():
    for ok in ("1", "4"):
        init = _init_with("<<set $meta_maxCharNum to 1>>", f"<<set $meta_maxCharNum to {ok}>>")
        result = _check_init(init)
        assert not any("maxCharNum" in e for e in result["errors"]), f"maxCharNum {ok} should be accepted"


def test_duration_weeks_out_of_range_rejected():
    for bad in ("0", "5"):
        init = _init_with("<<set $meta_durationWeeks to 1>>", f"<<set $meta_durationWeeks to {bad}>>")
        result = _check_init(init)
        assert any("durationWeeks" in e for e in result["errors"]), f"durationWeeks {bad} should be rejected"


def test_duration_weeks_in_range_accepted():
    for ok in ("1", "4"):
        init = _init_with("<<set $meta_durationWeeks to 1>>", f"<<set $meta_durationWeeks to {ok}>>")
        result = _check_init(init)
        assert not any("durationWeeks" in e for e in result["errors"]), f"durationWeeks {ok} should be accepted"


def test_string_meta_blank_rejected():
    # Empty and whitespace-only values are invalid for a title.
    for bad in ("''", "'  '"):
        init = _init_with("<<set $meta_title to 'Title'>>", f"<<set $meta_title to {bad}>>")
        result = _check_init(init)
        assert any("meta_title" in e for e in result["errors"]), f"title {bad} should be rejected"


def test_string_meta_valid_accepted():
    # A single letter, a quoted number, and ordinary text are all fine, in
    # either quote style.
    for ok in ("'A'", "'4'", "'Hi'", "'The Long Road'", '"Double Quoted"'):
        init = _init_with("<<set $meta_title to 'Title'>>", f"<<set $meta_title to {ok}>>")
        result = _check_init(init)
        assert not any("meta_title" in e for e in result["errors"]), f"title {ok} should be accepted"


def test_text_meta_must_be_quoted():
    # Unquoted, SugarCube evaluates the value as JavaScript: a bare word is an
    # undefined variable (StoryInit breaks in play), a bare number isn't text.
    fields = {
        "meta_title": "'Title'",
        "meta_description": "'Desc'",
        "meta_author": "'Auth'",
        "meta_access": "'paid'",
    }
    for var, good in fields.items():
        for bad in ("Word", "4", "'mismatched\""):
            init = _init_with(f"<<set ${var} to {good}>>", f"<<set ${var} to {bad}>>")
            result = _check_init(init)
            assert any(var in e and "quoted" in e for e in result["errors"]), f"${var} to {bad}"


def test_numeric_and_boolean_meta_stay_unquoted():
    # The quote rule is only for text fields; VALID_INIT's bare numbers and
    # true must not trip it.
    result = _check_init(VALID_INIT)
    assert not any("quoted" in e for e in result["errors"])


def test_the_cover_image_is_optional():
    init = VALID_INIT.replace("[img[cover.webp]]", "")
    result = _check_init(init)
    assert not any("cover" in e or "image" in e for e in result["errors"]), result["errors"]


def test_story_init_cover_accepted():
    result = _check_init(VALID_INIT)
    assert not any("cover" in e or "image" in e for e in result["errors"])


def test_story_init_only_one_cover():
    result = _check_init(VALID_INIT + "[img[second.webp]]")
    assert any("at most one image, the story's cover" in e for e in result["errors"])


def test_story_init_cover_must_be_uploaded_not_a_url():
    init = VALID_INIT.replace("[img[cover.webp]]", "[img[https://example.com/c.png]]")
    result = _check_init(init)
    assert any("outside the story" in e for e in result["errors"])


def test_story_cover_is_the_story_init_image():
    from backend.submission import _story_cover
    passages = [
        {"name": "Start", "text": "[img[scene.webp]]"},
        {"name": "StoryInit", "text": "<<set $x to 1>>\n[img[cover.webp]]"},
    ]
    assert _story_cover(passages) == "cover.webp"
    assert _story_cover([{"name": "StoryInit", "text": "no image"}]) is None


# --- StoryInit special rules -------------------------------------------------


def test_story_init_may_not_link():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", "[[Start]]"),
                _p("1", "Start", "<<set $isEnding to 'success'>>"),
            ]
        )
    )
    assert any("StoryInit must not have outgoing links" in e for e in result["errors"])


def test_story_init_may_not_be_ending():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", "<<set $isEnding to 'success'>>"),
                _p("1", "Start", "[[End]]"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
            ]
        )
    )
    assert any("StoryInit never ends the story" in e for e in result["errors"])


# --- endings & reachability --------------------------------------------------


def test_story_needs_an_ending():
    # Two passages linking to each other forever, no ending declared. Omit the
    # auto Retreat (which is itself an ending) so the no-ending rule is exercised.
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[End]]"),
                _p("2", "End", "[[Start]]"),
            ],
            with_retreat=False,
        )
    )
    assert any("no ending" in e.lower() for e in result["errors"])


def test_terminal_node_without_ending_errors():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[Dead]]"),
                _p("2", "Dead", "nothing here"),
            ]
        )
    )
    assert any("no outgoing links" in e for e in result["errors"])


def test_unreachable_node_warns_not_errors():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[End]]"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "You slip away. <<set $isEnding to 'lastresort'>>"),
                _p("9", "Orphan", "<<set $isEnding to 'success'>>"),
            ]
        )
    )
    assert result["errors"] == []
    assert any("unreachable" in w.lower() for w in result["warnings"])


def _with_loose_scenes(*loose):
    return _check_twine_syntax(_story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", "[[End]]"),
        _p("2", "End", "<<set $isEnding to 'success'>>"),
        _p("3", "LastResort", "You slip away. <<set $isEnding to 'lastresort'>>"),
        *loose,
    ]))


def test_a_loose_scene_is_a_warning_also_as_a_dead_end():
    # Old Cave ends nowhere, Tunnel and Shaft lead only to each other: nobody
    # gets to any of them, so the story is accepted with a warning for each.
    result = _with_loose_scenes(
        _p("7", "Old Cave", "Not finished yet."), _p("8", "Tunnel", "[[Shaft]]"), _p("9", "Shaft", "[[Tunnel]]")
    )
    assert result["errors"] == [] and result["held"] is False
    assert [w for w in result["warnings"] if "unreachable" in w] == [
        f"Passage '{name}' is unreachable from the start passage or Retreat" for name in ("Old Cave", "Tunnel", "Shaft")
    ]


def test_a_loose_scene_still_follows_the_other_rules():
    result = _with_loose_scenes(_p("7", "Old Cave", "<<run alert(1)>> [[Nowhere]]"))
    assert any("Nowhere" in e for e in result["errors"]) and any("Old Cave" in e and "run" in e for e in result["errors"])


def test_broken_link_errors():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[Nowhere]]"),
            ]
        )
    )
    assert any("Nowhere" in e and "does not exist" in e for e in result["errors"])


# --- scene count & tags ------------------------------------------------------


def test_count_playable_scenes_excludes_non_playable():
    passages = [
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", "[[End]]"),
        _p("2", "End", "<<set $isEnding to 'success'>>"),
        _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
        _p("4", "PassageHeader", "<<if true>>hi<</if>>"),
        _p("5", "Story Stylesheet", "body { color: red; }", tags=["stylesheet"]),
        _p("6", "Story JavaScript", "console.log(1)", tags=["script"]),
    ]
    # Only Start and End are playable scenes.
    assert _count_playable_scenes(passages) == 2


# --- reserved passages are exempt --------------------------------------------


def test_sugarcube_special_passages_wait_without_structural_noise():
    # StoryCaption fills SugarCube's UI bar, which the platform doesn't show:
    # the story waits, and it isn't also reported as a dead end or an
    # unreachable scene. (PassageHeader and PassageFooter are pasted around
    # every scene, tests/test_story_paste.py.)
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[End]]"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "The path gives way. <<set $isEnding to 'lastresort'>>"),
                _p("4", "StoryCaption", "<<if $hp lte 0>>You died.<</if>>"),
            ]
        )
    )
    assert result["errors"] == []
    assert result["held"] and not result["hasCode"]
    assert [w for w in result["warnings"] if "StoryCaption" in w] == [
        "Passage 'StoryCaption': this special scene isn't played - StoryInit, Retreat and LastResort "
        "are the only special scenes"
    ]


# --- image hotspots (<<area>> macros) ----------------------------------------


def test_area_hotspot_valid_and_counts_as_link():
    # A scene whose only exits are hotspots must pass: the [[links]] inside
    # <<area>> count as outgoing edges, so it is not a terminal node, and its
    # targets are resolved like any other link.
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p(
                    "1",
                    "Start",
                    "[img[gate.webp]]\n"
                    "<<area 0.00 0.20 0.45 0.80 [[The left door->LeftDoor]]>>\n"
                    "<<area 0.55 0.20 0.45 0.80 [[Climb the wall->WallTop]]>>",
                ),
                _p("2", "LeftDoor", "<<set $isEnding to 'success'>>"),
                _p("3", "WallTop", "<<set $isEnding to 'success'>>"),
                _p("4", "LastResort", "You slip. <<set $isEnding to 'lastresort'>>"),
            ]
        )
    )
    assert result["errors"] == []
    assert result["warnings"] == []


def test_area_hotspot_missing_target_rejected():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[img[g.webp]]\n<<area 0 0 0.5 1 [[Go->Nowhere]]>>"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
            ]
        )
    )
    assert any("Nowhere" in e and "does not exist" in e for e in result["errors"])


def test_area_hotspot_out_of_range_coords_rejected():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[img[g.webp]]\n<<area 0 0 1.5 1 [[Go->End]]>>"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
            ]
        )
    )
    assert any("from 0 to 1" in e for e in result["errors"])


def test_area_hotspot_wrong_coord_count_rejected():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[img[g.webp]]\n<<area 0 0 0.5 [[Go->End]]>>"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
            ]
        )
    )
    assert any("4 numbers" in e for e in result["errors"])


def test_area_hotspot_past_the_picture_is_refused():
    def start(area):
        return _check_twine_syntax(
            _story(
                [
                    _p("0", "StoryInit", VALID_INIT),
                    _p("1", "Start", f"[img[g.webp]]\n{area}"),
                    _p("2", "End", "<<set $isEnding to 'success'>>"),
                    _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
                ]
            )
        )

    assert any("an area lies on the picture" in e for e in start("<<area 0.6 0 0.6 1 [[Go->End]]>>")["errors"])
    # The hotspot editor rounds each number to two decimals: 0.555 + 0.445 is written 0.56 + 0.45.
    rounded = start("<<area 0.56 0 0.45 1 [[Go->End]]>>")
    assert rounded["errors"] == [] and rounded["warnings"] == []


def test_ending_node_with_outgoing_links_rejected():
    # A node that marks itself an ending must be terminal; if it still links
    # onward, the ending macro has to be removed.
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[End]]"),
                _p("2", "End", "Done. <<set $isEnding to 'success'>> [[Start]]"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
            ]
        )
    )
    assert any(
        "marked as an ending but has outgoing links" in e for e in result["errors"]
    )


def test_ending_node_terminal_passes():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[End]]"),
                _p("2", "End", "Done. <<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
            ]
        )
    )
    assert result["errors"] == []


def test_area_hotspot_without_image_rejected():
    # A hotspot needs an image to overlay; <<area>> in an imageless scene errors.
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "No picture here. <<area 0 0 0.5 1 [[End]]>>"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
            ]
        )
    )
    assert any(
        "this scene shows none" in e for e in result["errors"]
    )


# --- image reference collection ----------------------------------------------


def test_collect_image_refs_forms_and_external():
    from backend.submission import _collect_image_refs

    refs = _collect_image_refs(
        [
            {"text": "[img[gate.webp]] [[End]]"},
            {"text": "[img[Title|cave.jpg]] and [img[a.webp][Next]]"},
            {"text": "[img[https://x/y.png]] [img[data:abc]]"},
            {"text": "no image"},
        ]
    )
    assert refs == {"gate.webp", "cave.jpg", "a.webp"}


# --- image-link navigation [img[src][passage]] -------------------------------


def test_image_link_counts_as_exit_and_needs_no_ending():
    # A scene whose only way out is an image-link is not a dead end, so it does
    # not need an ending macro, and its target is resolved like any link.
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[img[gate.webp][End]]"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
            ]
        )
    )
    assert result["errors"] == []


def test_image_link_missing_target_rejected():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[img[gate.webp][Nowhere]] [[End]]"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
            ]
        )
    )
    assert any("Nowhere" in e and "does not exist" in e for e in result["errors"])


def test_external_link_rejected():
    # External URLs are not scenes; both [[...]] and image-links reject them.
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[https://example.com]] [img[g.webp][http://x.io]] [[End]]"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
            ]
        )
    )
    external = [e for e in result["errors"] if "external links are not allowed" in e]
    assert len(external) == 2


def test_external_link_forms_without_scheme_colon_slashes_rejected():
    # Any URL shape is caught: protocol-relative, bare scheme, and www. host.
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p(
                    "1",
                    "Start",
                    "[[//cdn.example.com]] [[mailto:a@b.com]] [[www.example.com]] [[End]]",
                ),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
            ]
        )
    )
    external = [e for e in result["errors"] if "external links are not allowed" in e]
    assert len(external) == 3


# --- independent Start / Retreat graphs + isolated LastResort ----------------


def test_lastresort_with_outgoing_link_rejected():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[End]]"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>> [[Start]]"),
            ]
        )
    )
    assert any(
        "LastResort must not have outgoing links" in e for e in result["errors"]
    )


def test_link_to_lastresort_rejected():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[End]] [[LastResort]]"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
            ]
        )
    )
    assert any("Nothing may link to LastResort" in e for e in result["errors"])


def test_start_linking_into_retreat_breaks_independence():
    # The main story linking into the Retreat graph makes them interconnect.
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[End]] [[Retreat]]"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
                _p("4", "Retreat", "Withdraw. <<set $isEnding to 'failure'>>"),
            ]
        )
    )
    assert any(
        "independent graphs" in e and "Retreat" in e for e in result["errors"]
    )


def test_nothing_may_lead_to_retreat():
    # Only the platform's Run away button opens Retreat, so running away is one
    # click, counted once - not even a scene of the Retreat story leads back.
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[End]]"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
                _p("4", "Retreat", "[[RA]]"),
                _p("5", "RA", "Back out? [[Retreat]] or [[REnd]]"),
                _p("6", "REnd", "You leave for good. <<set $isEnding to 'failure'>>"),
            ]
        )
    )
    assert result["errors"] == [
        "Passage 'RA' leads to Retreat — only the Run away button opens it, so no scene may lead there"
    ]


def test_a_button_may_not_lead_to_retreat_either():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", '[[End]] <<button "Flee" "Retreat">><</button>>'),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
            ]
        )
    )
    assert any("'Start' leads to Retreat — only the Run away button opens it" in e for e in result["errors"])


def test_start_may_loop_back_to_itself():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[Start]] [[End]]"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
            ]
        )
    )
    assert result["errors"] == []


def test_retreat_graph_needs_its_own_ending():
    # Main story ends fine, but the Retreat graph loops forever with no ending.
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[End]]"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
                _p("4", "Retreat", "[[RA]]"),
                _p("5", "RA", "[[RB]]"),
                _p("6", "RB", "[[RA]]"),
            ]
        )
    )
    assert any("Retreat story has no ending" in e for e in result["errors"])


def test_retreat_graph_with_ending_passes():
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[End]]"),
                _p("2", "End", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
                _p("4", "Retreat", "[[RA]]"),
                _p("5", "RA", "You give up. <<set $isEnding to 'failure'>>"),
            ]
        )
    )
    assert result["errors"] == []


def test_start_and_retreat_must_be_independent():
    # Both the main story and Retreat reach the same scene — not allowed.
    result = _check_twine_syntax(
        _story(
            [
                _p("0", "StoryInit", VALID_INIT),
                _p("1", "Start", "[[Shared]]"),
                _p("2", "Shared", "<<set $isEnding to 'success'>>"),
                _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
                _p("4", "Retreat", "[[Shared]]"),
            ]
        )
    )
    assert any(
        "independent graphs" in e and "Shared" in e for e in result["errors"]
    )


NO_GENRES_INIT = VALID_INIT.replace("<<set $meta_genres to ['adventure']>>", "")


def _story_with_init(init, story_tags=("adventure",), start_tags=None):
    return _story(
        [
            _p("0", "StoryInit", init),
            _p("1", "Start", "[[End]]", tags=start_tags),
            _p("2", "End", "<<set $isEnding to 'success'>>"),
            _p("3", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>"),
        ],
        tags=story_tags,
    )


def test_the_genres_are_listed_in_story_init():
    result = _check_twine_syntax(_story_with_init(VALID_INIT, story_tags=()))
    assert result["errors"] == []


def test_without_meta_genres_the_story_is_refused():
    errors = _check_twine_syntax(_story_with_init(NO_GENRES_INIT, story_tags=()))["errors"]
    assert errors == [
        "StoryInit must list the story's genres, 1 to 5 from the Story Tags list on the Create page, "
        """like <<set $meta_genres to ["adventure", "mystery"]>>"""
    ]


def test_twine_story_and_scene_tags_dont_count():
    result = _check_twine_syntax(_story_with_init(NO_GENRES_INIT, story_tags=("adventure",), start_tags=["horror"]))
    assert any("must list the story's genres" in e for e in result["errors"]), result["errors"]


def test_the_singular_meta_genre_gets_a_hint():
    init = NO_GENRES_INIT + "<<set $meta_genre to ['adventure', 'island']>>"
    errors = _check_twine_syntax(_story_with_init(init, story_tags=()))["errors"]
    assert any("$meta_genre needs an s: $meta_genres" in e for e in errors), errors


def test_the_writers_own_twine_tags_are_fine_next_to_meta_genres():
    result = _check_twine_syntax(_story_with_init(VALID_INIT, story_tags=("draft", "WIP-2")))
    assert result["errors"] == []


def test_a_refused_list_gets_only_its_own_message():
    init = NO_GENRES_INIT + "<<set $meta_genres to ['pirates']>>"
    errors = _check_twine_syntax(_story_with_init(init))["errors"]
    assert any("\"pirates\" isn't on the genre list" in e for e in errors), errors
    assert not any("must list the story's genres" in e for e in errors), errors


# --- TestCharacters: the editor-only test party -----------------------------


_TEST_PARTY = json.dumps([{
    "firstName": "Grimjaw", "lastName": "Ironfoot", "race": "dwarf", "gender": "m",
    "birthsign": "grit_stitch_brand",
    "might": 18, "agility": 9, "endurance": 17, "precision": 10,
    "will": 11, "insight": 8, "lore": 6, "presence": 7,
    "class1": "none", "classLvl1": 0, "class2": "none", "classLvl2": 0,
    "prof1": "blacksmith", "profLvl1": 3, "prof2": "miner", "profLvl2": 2, "prof3": "none", "profLvl3": 0,
    "equipment": ["warhammer_1", "rope_1"],
}])


def _with_test_party(start_text: str = "Welcome [[End]]"):
    return [
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", start_text),
        _p("2", "End", "The end. <<set $isEnding to 'success'>>"),
        _p("3", "LastResort", "The tunnel collapses. <<set $isEnding to 'lastresort'>>"),
        _p("9", "TestCharacters", _TEST_PARTY),
    ]


def test_test_characters_needs_no_link_ending_or_visit():
    # Not a scene: no outgoing links, no $isEnding, reached by nothing - and
    # none of that is reported.
    result = _check_twine_syntax(_story(_with_test_party()))
    assert result["errors"] == []
    assert result["warnings"] == []


@pytest.mark.parametrize(
    "lead",
    [
        "[[TestCharacters]]",
        "[[Party|TestCharacters]]",
        "[[Party->TestCharacters]]",
        "[img[cover.webp][TestCharacters]]",
        "<<area 0.1 0.1 0.2 0.2 [[TestCharacters]]>>",
        '<<button "Party" "TestCharacters">><</button>>',
        '<<link "Party">><<goto "TestCharacters">><</link>>',
    ],
)
def test_no_scene_may_lead_to_test_characters(lead):
    result = _check_twine_syntax(_story(_with_test_party(f"Welcome [[End]] {lead}")))
    assert any(e.startswith("Passage 'Start' leads to TestCharacters") for e in result["errors"]), result["errors"]


@pytest.mark.parametrize(
    "party_text",
    [
        _TEST_PARTY + "\n[[End]]",
        "[[End]]\n" + _TEST_PARTY,
        '<<goto "End">>' + _TEST_PARTY,
        _TEST_PARTY.replace('"Grimjaw"', '"[[End]]"'),
        _TEST_PARTY.replace('"Grimjaw"', '"<<goto \\"End\\">>"'),
    ],
)
def test_test_characters_leads_nowhere(party_text):
    # Its text is the party and nothing else: a link or macro around the list
    # or inside a value refuses the story, so the scene stored with a
    # submission (testCharactersScene) never leads anywhere either.
    passages = _with_test_party()
    passages[-1] = _p("9", "TestCharacters", party_text)
    result = _check_twine_syntax(_story(passages))
    assert any(e.startswith("TestCharacters") for e in result["errors"]), result["errors"]


def test_a_submitted_story_keeps_no_test_characters():
    passages = _with_test_party()
    kept = _without_test_characters(passages)
    assert [p["name"] for p in kept] == ["StoryInit", "Start", "End", "LastResort"]
    assert _count_playable_scenes(passages) == _count_playable_scenes(kept) == 2


# --- image file names --------------------------------------------------------


def _scene_check(text, tags=None):
    passages = [
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", text + " [[End]]", tags),
        _p("2", "End", "The end. <<set $isEnding to 'success'>>"),
        _p("3", "LastResort", "The tunnel collapses. <<set $isEnding to 'lastresort'>>"),
    ]
    return _check_twine_syntax(_story(passages))


def _scene_errors(text, tags=None):
    return _scene_check(text, tags)["errors"]


@pytest.mark.parametrize(
    "image",
    [
        "[img[gate.webp]]",
        "[img[Gate_2-night.png]]",
        "[img[old_map.jpg][End]]",
        "[<img[gate.webp]]",
        "<<if $x>>[img[gate.webp]]<<else>>[img[gate_open.webp]]<</if>>",
    ],
)
def test_plain_uploaded_image_names_are_accepted(image):
    assert not any("image" in e.lower() or "picture" in e for e in _scene_errors(image))


@pytest.mark.parametrize(
    "image",
    [
        "[img[https://example.com/a.png]]",
        "[img[//example.com/a.png]]",
        "[img[data:image/png;base64,AAAA]]",
        "[img[C:\\gate.webp]]",
        "[IMG[https://example.com/a.png]]",
        "[>img[https://example.com/a.png]]",
    ],
)
def test_image_from_outside_the_story_is_refused(image):
    assert any("outside the story" in e for e in _scene_errors(image))


@pytest.mark.parametrize(
    "image",
    [
        "[img[images/gate.webp]]",
        "[img[../gate.webp]]",
        "[img[$picture]]",
        "[img[_picture]]",
        "[img[gate]]",
        "[img[gate.gif]]",
        "[img[gate.webp.svg]]",
        "[img[gate.webp?x=1]]",
        "[img[alert(1)]]",
        "[img[ gate .webp]]",
    ],
)
def test_image_that_isnt_a_plain_file_name_makes_the_story_wait(image):
    # SugarCube works the source out as code: a warning, and the story waits.
    result = _scene_check(image)
    assert not any("image" in e.lower() for e in result["errors"]), result["errors"]
    assert any("plain file name" in w for w in result["warnings"]), result["warnings"]
    assert result["held"] and result["hasCode"]


def test_image_tooltip_makes_the_story_wait():
    # SugarCube runs the tooltip text as JavaScript, like the source.
    result = _scene_check("[img[A gate|gate.webp]]")
    assert any("tooltip" in w and "[img[gate.webp]]" in w for w in result["warnings"])
    assert result["held"] and result["hasCode"]


@pytest.mark.parametrize(
    "markup",
    [
        '<img src="https://example.com/a.png">',
        "<IMG SRC=x.png>",
        '<svg><image href="https://example.com/a.png"/></svg>',
        '<picture><source srcset="https://example.com/a.webp"></picture>',
        '<div style="background-image: url(https://example.com/a.png)">x</div>',
        "<video poster=a.png></video>",
        '<link rel="stylesheet" href="https://example.com/x.css">',
        "@import 'https://example.com/x.css';",
    ],
)
def test_no_other_way_to_load_a_picture(markup):
    assert any("outside the story" in e for e in _scene_errors(markup))


def test_link_macro_is_not_mistaken_for_a_link_tag():
    assert not any("outside the story" in e for e in _scene_errors('<<link "Go" "End">><</link>>'))


def test_stylesheet_may_not_load_pictures():
    passages = [
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", "Welcome [[End]]"),
        _p("2", "End", "The end. <<set $isEnding to 'success'>>"),
        _p("3", "LastResort", "The tunnel collapses. <<set $isEnding to 'lastresort'>>"),
    ]
    doc = _story(passages)
    doc["storyData"]["stylesheet"] = "body { background: url('https://example.com/bg.png'); }"
    errors = _check_twine_syntax(doc)["errors"]
    assert any("Story Stylesheet" in e and "outside the story" in e for e in errors)


@pytest.mark.parametrize("tag", ["stylesheet", "Stylesheet"])
@pytest.mark.parametrize("trap", ["[[alert(1)|End]]", "[[Go on|End][$x to alert(1)]]"])
def test_code_in_a_stylesheet_scene_is_refused(tag, trap):
    # SugarCube plays a stylesheet-tagged passage as an ordinary scene in a
    # Twine 2 story, so a scene leading there must not slip code past the check.
    passages = [
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", "A dark cave. [[Look closer|Trap]] [[End]]"),
        _p("2", "End", "The end. <<set $isEnding to 'success'>>"),
        _p("3", "LastResort", "The tunnel collapses. <<set $isEnding to 'lastresort'>>"),
        _p("4", "Trap", trap, [tag]),
    ]
    errors = _check_twine_syntax(_story(passages))["errors"]
    assert any(e.startswith(f"Passage 'Trap' is tagged {tag}") for e in errors), errors


def test_no_scene_may_stand_in_for_an_image():
    errors = _scene_errors("Welcome", tags=["Twine.image"])
    assert any("Twine.image" in e for e in errors)


def test_test_characters_is_not_checked_for_images():
    # Data, not a scene: the image rules don't read it (the party check does).
    passages = _with_test_party()
    passages[-1] = _p("9", "TestCharacters", '[{"firstName": "Grimjaw", "lastName": "Ironfoot", "note": "url(x)"}]')
    errors = _check_twine_syntax(_story(passages))["errors"]
    assert errors and all(e.startswith("TestCharacters") for e in errors)


def test_upper_case_image_link_is_a_step():
    from backend.twine_graph import passage_links
    assert "End" in passage_links("[IMG[gate.webp][End]]")


@pytest.mark.parametrize(
    "uploaded, ext",
    [("my.photo.png", ".png"), ("../../etc/gate.webp", ".webp"), ("Night Gate (2).JPG", ".jpg"),
     ("...", ".png"), ("$x.webp", ".webp"), ("alert(1).png", ".png")],
)
def test_every_upload_gets_a_name_the_check_accepts(uploaded, ext):
    # Mirrors upload_twine_story_image: the sanitized stem plus the content type's extension.
    import os
    from backend import twine_images
    from backend.submission import _IMAGE_FILENAME_RE
    stem, _ = os.path.splitext(twine_images.sanitize_filename(uploaded))
    assert _IMAGE_FILENAME_RE.fullmatch(stem + ext), stem + ext


def _with_story_data_check(**story_data):
    story = _story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", "Welcome [[End]]"),
        _p("2", "End", "The end. <<set $isEnding to 'success'>>"),
        _p("3", "LastResort", "The tunnel collapses. <<set $isEnding to 'lastresort'>>"),
    ])
    story["storyData"].update(story_data)
    return _check_twine_syntax(story)


def _with_story_data(**story_data):
    return _with_story_data_check(**story_data)["errors"]


def test_editor_stylesheet_may_not_load_pictures():
    errors = _with_story_data(stylesheet=".passage { background: url(https://example.com/bg.png); }")
    assert any("Story Stylesheet" in e and "outside the story" in e for e in errors)


def test_editor_stylesheet_without_urls_is_fine():
    assert _with_story_data(stylesheet=".stack { display: grid; }\n.stack > * { grid-area: 1 / 1; }") == []


def test_story_javascript_makes_the_story_wait():
    # Handed in so the platform sees what writers use it for; never approved
    # until there are rules for JavaScript.
    result = _with_story_data_check(script="setup.roll = function (n) { return n * 2; };")
    assert result["errors"] == []
    assert result["held"] and result["hasCode"]
    assert any(w.startswith("Story JavaScript: ") for w in result["warnings"])
    empty = _with_story_data_check(script="  \n ")
    assert empty["errors"] == [] and empty["warnings"] == [] and not empty["hasCode"]


def test_story_javascript_may_not_reconfigure_sugarcube():
    errors = _with_story_data(script="Config.ui.stowBarInitially = true;")
    assert errors == ["Story JavaScript, line 1: 'Config' reaches into SugarCube or the browser - stories don't use it"]


# --- story name and story data shape -------------------------------------------


def _minimal_passages(start_text="Welcome [[End]]", start_tags=None):
    return [
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", start_text, start_tags),
        _p("2", "End", "The end. <<set $isEnding to 'success'>>"),
        _p("3", "LastResort", "The tunnel collapses. <<set $isEnding to 'lastresort'>>"),
    ]


@pytest.mark.parametrize("name", ["The Cave", "Grimjaw's Last Stand: Part 2", "Élan, à la mode!"])
def test_plain_story_names_are_accepted(name):
    doc = {**_story(_minimal_passages()), "name": name}
    assert _check_twine_syntax(doc)["errors"] == []


@pytest.mark.parametrize(
    "name, expected",
    [
        # SugarCube shows the decoded name in its UI bar as markup: this ran.
        ("</title><script>alert(1)</script>", "plain words"),
        ("[[alert(1)|End]]", "plain words"),
        ("Probe\\", "plain words"),  # a backslash breaks SugarCube's start
        ("Probe\nx", "plain words"),  # so does a line break
        ("$x", "plain words"),
        ("", "needs a name"),
        ("   ", "needs a name"),
        (None, "needs a name"),
        ("x" * 101, "longer than 100"),
    ],
)
def test_story_names_that_could_read_as_code_are_refused(name, expected):
    doc = {**_story(_minimal_passages()), "name": name}
    errors = _check_twine_syntax(doc)["errors"]
    assert any(expected in e for e in errors), errors


@pytest.mark.parametrize(
    "story_data, expected",
    [
        ({"script": []}, "script must be text"),
        ({"script": {}}, "script must be text"),
        ({"stylesheet": {}}, "stylesheet must be text"),
        ({"stylesheet": ["a"]}, "stylesheet must be text"),
        ({"tags": "probe"}, "tags must be a list"),
        ({"tags": [1]}, "tags must be a list"),
        ({"tagColors": {"probe": ["red"]}}, "tag colours"),
        ({"zoom": "1"}, "zoom must be a number"),
        ({"zoom": True}, "zoom must be a number"),
        ({"snapToGrid": "yes"}, "snapToGrid"),
        ({"tags": ["dark forest"]}, "without spaces"),
    ],
)
def test_story_data_of_the_wrong_kind_is_refused(story_data, expected):
    doc = _story(_minimal_passages())
    doc["storyData"].update(story_data)
    errors = _check_twine_syntax(doc)["errors"]
    assert any(expected in e for e in errors), errors


@pytest.mark.parametrize("tag", ["x widget", "x init", "a\tTwine.image", "x stylesheet"])
def test_passage_tags_with_spaces_are_refused(tag):
    # One tag "x widget" reaches SugarCube as the tags x and widget.
    doc = _story(_minimal_passages(start_tags=[tag]))
    errors = _check_twine_syntax(doc)["errors"]
    assert any("without spaces" in e for e in errors), errors


# --- Ways on that commands write -------------------------------------------
# A button's quoted destination, <<goto>> in a button or link, and every scene
# of a random jump are exits like [[links]]: the scene isn't a dead end, the
# scenes they reach aren't unreachable, and the step graph allows the step.

_END = "<<set $isEnding to 'success'>>The end."


@pytest.mark.parametrize(
    "start_text, reached",
    [
        ('<<button "Go to the cave" "Cave">><</button>>', ["Cave"]),
        ('<<button "Go">><<goto "Cave">><</button>>', ["Cave"]),
        ('<<link "Go">><<set $x to 1>><<goto "Cave">><</link>>', ["Cave"]),
        ('<<button "Run for it">><<goto `either("Cave", "Mill")`>><</button>>', ["Cave", "Mill"]),
        ('<<button "Turn the page">><<goto `"Page" + random(1, 3)`>><</button>>', ["Page1", "Page2", "Page3"]),
    ],
)
def test_ways_on_written_by_commands_count_as_exits(start_text, reached):
    from backend.twine_graph import build_story_graph, step_allowed

    passages = [_p("1", "Start", start_text)] + [
        _p(str(i + 2), name, _END) for i, name in enumerate(reached)
    ]
    story = _story(passages)
    result = _check_twine_syntax(story)
    structure = [
        e for e in result["errors"]
        if "no outgoing links" in e or "has no ending" in e or "does not exist" in e
    ]
    assert structure == [], structure
    assert not [w for w in result["warnings"] if "unreachable" in w], result["warnings"]

    graph = build_story_graph(story["passages"], story["storyData"])
    assert graph["links"]["Start"] == reached
    assert all(step_allowed(graph, "Start", name) for name in reached)
    assert all(graph["endings"].get(name) == "finished" for name in reached)
    assert not step_allowed(graph, "Start", "Nowhere")


def test_visited_only_reads_and_is_no_exit():
    from backend.twine_graph import build_story_graph

    story = _story([
        _p("1", "Start", '<<if visited("Cave")>>Back again.<</if>>[[Cave]]'),
        _p("2", "Cave", _END),
        _p("3", "Hidden", _END),
    ])
    graph = build_story_graph(story["passages"], story["storyData"])
    assert graph["links"]["Start"] == ["Cave"]
