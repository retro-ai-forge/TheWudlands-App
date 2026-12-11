"""The paste step (backend/story_paste.py, docs/STORY-RULES.md "Widgets and
includes"): widgets with written-out arguments, <<include "Scene">>,
PassageHeader and PassageFooter are pasted in before the story check reads
the story, so the check sees every way on, choice text, Legend change and
ending where it is used; what can't be pasted is left as written and waits."""

import re

import pytest

from backend import story_paste, story_rules
from backend.submission import _check_twine_syntax, _snapshot_fields
from backend.routes.reviews import _live_story_doc
from tests.test_story_rules import _doc_blocks
from tests.test_twine_syntax import VALID_INIT, _p, _story

LAST_RESORT = _p("lr", "LastResort", "Lost. <<set $isEnding to 'lastresort'>>")

# The dungeon's way of moving on: one roll table, used from many links.
ROLL_TABLE = _p(
    "w",
    "Tables",
    '<<widget "rollgoto">>\n'
    "<<set $roll to random(1, 6)>>\n"
    "<<set $result to $roll + _args[0]>>\n"
    '<<if $result lte 4>><<goto "Hall">>\n'
    '<<elseif $result lte 8>><<goto "Pit">>\n'
    '<<else>><<goto "Treasure">>\n'
    "<</if>>\n"
    "<</widget>>",
    tags=["widget"],
)


def _dungeon(*extra, start_text='<<link "Venture deeper">><<rollgoto 0>><</link>>'):
    return _story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", start_text),
        _p("2", "Hall", '<<link "Go on">><<rollgoto 3>><</link>>'),
        _p("3", "Pit", "You fall. <<set $isEnding to 'failure'>>"),
        _p("4", "Treasure", "Gold! <<set $isEnding to 'success'>>"),
        ROLL_TABLE,
        LAST_RESORT,
        *extra,
    ])


def _scene(pasted, name):
    return next(p for p in pasted.passages if p["name"] == name)


# --- widgets -----------------------------------------------------------------


def test_a_widget_with_written_out_arguments_is_pasted_and_passes():
    story = _dungeon()
    result = _check_twine_syntax(story)
    assert result["errors"] == []
    assert not result["held"] and not result["hasCode"], result["warnings"]

    pasted = story_paste.paste_story(story["passages"], "1")
    names = [p["name"] for p in pasted.passages]
    assert "Tables" not in names  # the widget scene isn't played: it is pasted where used
    hall = _scene(pasted, "Hall")["text"]
    assert "<<rollgoto" not in hall
    assert "<<set $result to $roll + 3>>" in hall
    assert hall.startswith('<<link "Go on">>') and hall.endswith("<</link>>")
    # Every way on behind the link is known to the step graph.
    assert set(story_rules.macro_exits("Hall", hall)) == {"Hall", "Pit", "Treasure"}


def test_the_widget_scene_itself_waits_no_more_and_the_calls_are_known_commands():
    result = _check_twine_syntax(_dungeon())
    assert not [w for w in result["warnings"] if "widget" in w or "rollgoto" in w]


def test_text_arguments_and_a_printed_argument():
    story = _story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", '<<greet "Mara">>\n[[End]]'),
        _p("2", "End", "<<set $isEnding to 'success'>>"),
        _p("w", "W", '<<widget "greet">>Hello _args[0]. <<set $met to _args[0]>><</widget>>', tags=["widget"]),
        LAST_RESORT,
    ])
    pasted = story_paste.paste_story(story["passages"], "1")
    assert _scene(pasted, "Start")["text"] == 'Hello <<print "Mara">>. <<set $met to "Mara">>\n[[End]]'
    assert _check_twine_syntax(story)["errors"] == []


def test_a_variable_argument_is_not_pasted_and_waits():
    story = _dungeon(start_text='<<set $deep to 2>><<link "Venture deeper">><<rollgoto $deep>><</link>>')
    result = _check_twine_syntax(story)
    assert result["held"]
    assert any("<<rollgoto>> can't be pasted in" in w and "variable" in w for w in result["warnings"])
    pasted = story_paste.paste_story(story["passages"], "1")
    assert "<<rollgoto $deep>>" in _scene(pasted, "Start")["text"]


def test_args_used_other_than_by_number_is_not_pasted():
    story = _story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", "<<count 1 2>>\n[[End]]"),
        _p("2", "End", "<<set $isEnding to 'success'>>"),
        _p("w", "W", '<<widget "count">><<set $n to _args.length>><</widget>>', tags=["widget"]),
        LAST_RESORT,
    ])
    result = _check_twine_syntax(story)
    assert result["held"]
    assert any("_args other than as _args[0]" in w for w in result["warnings"])


def test_the_old_args_name_is_not_pasted():
    for body in ("Hello $args[0].", "<<set $n to $args[0]>>"):
        story = _story([
            _p("0", "StoryInit", VALID_INIT),
            _p("1", "Start", '<<greet "Mara">>\n[[End]]'),
            _p("2", "End", "<<set $isEnding to 'success'>>"),
            _p("w", "W", f'<<widget "greet">>{body}<</widget>>', tags=["widget"]),
            LAST_RESORT,
        ])
        result = _check_twine_syntax(story)
        assert any("$args is SugarCube's old name" in w for w in result["warnings"]), body


def test_a_missing_argument_is_not_pasted():
    story = _dungeon(start_text='<<link "Venture deeper">><<rollgoto>><</link>>')
    result = _check_twine_syntax(story)
    assert any("_args[0] isn't given" in w for w in result["warnings"])


def test_a_widget_that_calls_itself_is_not_pasted():
    story = _story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", "<<loop>>\n[[End]]"),
        _p("2", "End", "<<set $isEnding to 'success'>>"),
        _p("w", "W", '<<widget "loop">>again <<loop>><</widget>>', tags=["widget"]),
        LAST_RESORT,
    ])
    result = _check_twine_syntax(story)
    assert any("it calls itself" in w for w in result["warnings"])


def test_widgets_and_includes_go_at_most_three_deep():
    widgets = "".join(f'<<widget "w{i}">>x<<w{i + 1}>><</widget>>' for i in range(1, 4)) + '<<widget "w4">>y<</widget>>'
    story = _story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", "<<w1>>\n[[End]]"),
        _p("2", "End", "<<set $isEnding to 'success'>>"),
        _p("w", "W", widgets, tags=["widget"]),
        LAST_RESORT,
    ])
    assert any("at most 3 deep" in w for w in _check_twine_syntax(story)["warnings"])
    story["passages"][1]["text"] = "<<w2>>\n[[End]]"
    pasted = story_paste.paste_story(story["passages"], "1")
    assert _scene(pasted, "Start")["text"] == "xxy\n[[End]]"


def test_a_container_widget_or_a_sugarcube_name_keeps_the_widget_scene_waiting():
    for definition, message in (
        ('<<widget "box" container>>_contents<</widget>>', "container widgets"),
        ('<<widget "link">>x<</widget>>', "SugarCube's own commands"),
        ('<<widget "a">>x<</widget>>text outside', "holds only <<widget>>"),
    ):
        story = _story([
            _p("0", "StoryInit", VALID_INIT),
            _p("1", "Start", "[[End]]"),
            _p("2", "End", "<<set $isEnding to 'success'>>"),
            _p("w", "W", definition, tags=["widget"]),
            LAST_RESORT,
        ])
        result = _check_twine_syntax(story)
        assert result["held"], definition
        assert any(message in w for w in result["warnings"]), (definition, result["warnings"])


# --- what the check finds in pasted text ----------------------------------------


def test_a_finding_in_a_widget_names_the_call_and_the_widget_line():
    story = _dungeon()
    story["passages"][5] = {**ROLL_TABLE, "text": ROLL_TABLE["text"].replace("random(1, 6)", "Math.random()")}
    result = _check_twine_syntax(story)
    hall = [w for w in result["warnings"] + result["errors"] if "'Hall'" in w]
    assert hall and all("line 1" in w and "in the widget rollgoto (scene 'Tables'), its line 2" in w for w in hall), hall


def test_the_same_choice_text_from_a_widget_twice_in_a_scene_is_found():
    story = _story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", "<<onward>>\n<<onward>>"),
        _p("2", "End", "<<set $isEnding to 'success'>>"),
        _p("w", "W", '<<widget "onward">>[[Go on|End]]<</widget>>', tags=["widget"]),
        LAST_RESORT,
    ])
    result = _check_twine_syntax(story)
    assert any("is in this scene twice" in w and "widget onward" in w for w in result["warnings"])


def test_legend_changes_in_a_widget_count_where_it_is_used():
    story = _story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", "<<kind>>\n[[End]]"),
        _p("2", "End", "<<kind>><<set $isEnding to 'success'>>"),
        _p("w", "W", '<<widget "kind">><<set $lead.mercy += 2>><</widget>>', tags=["widget"]),
        LAST_RESORT,
    ])
    result = _check_twine_syntax(story)
    assert result["errors"] == []
    assert result["legendPoints"] == {"mercy-cruelty": 4}


# --- includes --------------------------------------------------------------------


def test_an_included_part_is_pasted_and_no_scene_of_its_own():
    story = _story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", 'The road.\n<<include "Party">>\n[[End]]'),
        _p("2", "End", "<<include [[Party]]>><<set $isEnding to 'success'>>"),
        _p("3", "Party", "You travel together."),
        LAST_RESORT,
    ])
    result = _check_twine_syntax(story)
    # Party has no way on and nothing leads there: without pasting it would be
    # a dead end and an unreachable scene.
    assert result["errors"] == [] and result["warnings"] == []
    pasted = story_paste.paste_story(story["passages"], "1")
    assert [p["name"] for p in pasted.passages if p["name"] == "Party"] == []
    assert _scene(pasted, "Start")["text"] == "The road.\nYou travel together.\n[[End]]"


def test_an_included_scene_that_is_also_led_to_stays_a_scene():
    story = _story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", '<<include "Camp">> [[Road]]'),
        _p("2", "Camp", "[[End]]"),
        _p("3", "End", "<<set $isEnding to 'success'>>"),
        _p("4", "Road", "[[Back to camp|Camp]]"),
        LAST_RESORT,
    ])
    pasted = story_paste.paste_story(story["passages"], "1")
    assert _scene(pasted, "Camp")["text"] == "[[End]]"
    assert _scene(pasted, "Start")["text"] == "[[End]] [[Road]]"
    assert _check_twine_syntax(story)["errors"] == []


def test_an_include_held_in_a_variable_waits():
    story = _story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", "<<include $where>>\n[[End]]"),
        _p("2", "End", "<<set $isEnding to 'success'>>"),
        LAST_RESORT,
    ])
    result = _check_twine_syntax(story)
    assert result["held"]


def test_story_init_and_special_scenes_cant_be_pulled_in():
    story = _story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", '<<include "StoryInit">>\n[[End]]'),
        _p("2", "End", "<<set $isEnding to 'success'>>"),
        LAST_RESORT,
    ])
    assert any("isn't a scene that can be pulled in" in w for w in _check_twine_syntax(story)["warnings"])


# --- PassageHeader and PassageFooter -------------------------------------------------


def test_header_and_footer_go_around_every_scene_shown():
    story = _story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", "[[End]]"),
        _p("2", "End", "<<set $isEnding to 'success'>>"),
        _p("h", "PassageHeader", "<span class=\"hp\">Day $day</span>\n"),
        _p("f", "PassageFooter", "\n<<if $hurt>>You limp.<</if>>"),
        LAST_RESORT,
    ])
    result = _check_twine_syntax(story)
    assert result["errors"] == [] and not result["held"], result
    pasted = story_paste.paste_story(story["passages"], "1")
    names = [p["name"] for p in pasted.passages]
    assert "PassageHeader" not in names and "PassageFooter" not in names
    assert _scene(pasted, "Start")["text"] == '<span class="hp">Day $day</span>\n[[End]]\n<<if $hurt>>You limp.<</if>>'
    assert _scene(pasted, "LastResort")["text"].startswith('<span class="hp">')
    assert _scene(pasted, "StoryInit")["text"] == VALID_INIT


def test_a_link_in_the_header_reaches_every_ending():
    story = _story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", "[[End]]"),
        _p("2", "End", "<<set $isEnding to 'success'>>"),
        _p("3", "Camp", "Rest. [[Start]]"),
        _p("h", "PassageHeader", "[[Camp]] "),
        LAST_RESORT,
    ])
    errors = _check_twine_syntax(story)["errors"]
    assert any("'End' is marked as an ending but has outgoing links" in e for e in errors)
    assert any("LastResort must not have outgoing links" in e for e in errors)


# --- storing the played story --------------------------------------------------------


def test_approve_stores_the_pasted_story_and_keeps_the_writers_own():
    story = _dungeon()
    review = {"storyId": "s1", "address": "5Owner", "name": "Dungeon", **story}
    live = _live_story_doc(review, "5Reviewer", "2026-12-06T00:00:00+00:00")
    assert "Tables" not in [p["name"] for p in live["passages"]]
    assert all("<<rollgoto" not in p["text"] for p in live["passages"])
    assert live["sourcePassages"] == story["passages"]


def test_a_story_without_widgets_keeps_one_copy():
    story = _story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", "[[End]]"),
        _p("2", "End", "<<set $isEnding to 'success'>>"),
        LAST_RESORT,
    ])
    live = _live_story_doc({"storyId": "s1", "address": "5Owner", **story}, "5Reviewer", "now")
    assert live["passages"] == story["passages"] and live["sourcePassages"] is None


def test_the_scene_count_leaves_widget_scenes_and_parts_out():
    fields = _snapshot_fields(_dungeon(), _dungeon()["passages"])
    # Start, Hall, Pit, Treasure, Retreat (StoryInit and LastResort aren't counted).
    assert fields["sceneCount"] == _snapshot_fields(
        {"storyData": _dungeon()["storyData"]},
        [p for p in _dungeon()["passages"] if p["name"] != "Tables"],
    )["sceneCount"]


def test_a_story_too_big_once_pasted_is_refused():
    big = "x" * 1000
    calls = "".join(f'<<big{i % 5}>>' for i in range(60))
    widgets = "".join(f'<<widget "big{i}">>{big}<</widget>>' for i in range(5))
    scenes = [_p(str(10 + k), f"S{k}", calls + ("\n[[End]]" if k == 0 else "\n[[S0]]")) for k in range(10)]
    story = _story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", "[[S0]]"),
        _p("2", "End", "<<set $isEnding to 'success'>>"),
        _p("w", "W", widgets, tags=["widget"]),
        *scenes,
        LAST_RESORT,
    ])
    errors = _check_twine_syntax(story)["errors"]
    assert any("at most 512 KB" in e for e in errors), errors


# --- the rules document's examples ------------------------------------------------


def _twee_scenes(block: str) -> list:
    """The scenes of an example written as a .twee file: ':: Name [tags]'."""
    scenes = []
    for i, chunk in enumerate(re.split(r"^:: ", block, flags=re.M)[1:]):
        header, _, text = chunk.partition("\n")
        m = re.match(r"(.+?)\s*(?:\[(.*?)\])?\s*$", header)
        scenes.append(_p(f"x{i}", m.group(1), text.strip(), tags=(m.group(2) or "").split()))
    return scenes


@pytest.mark.parametrize(
    "block", [b for _, before, b in _doc_blocks() if b.startswith("::") and before != "Not accepted:"]
)
def test_every_example_with_several_scenes_passes_once_pasted(block):
    scenes = _twee_scenes(block)
    pasted = story_paste.paste_story(scenes)
    assert pasted.findings == []
    for scene in pasted.passages:
        assert story_rules.check_scene(scene["name"], scene["text"]) == [], scene
    widgets = [s["name"] for s in scenes if "widget" in s["tags"]]
    assert not [p for p in pasted.passages if p["name"] in widgets]
