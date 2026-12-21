"""Test runs (backend/test_runs.py, ARCHITECTURE.md "Test runs") against a
local story engine (twinejs-integrated/engine, started here as Cloud Run
runs it: one worker per run, under Node's permission model) and the real
database (MONGODB_URI).

- The author and reviewers play a submission with its test party; nobody else.
- Every click goes through the engine and is checked: the scene must be one
  the click can lead to, a stale click gets the run as it is, Start again
  replaces the run and its old clicks count for nothing.
- An engine failure ends the run at LastResort, with the engine's message for
  the tester; the summary says what the run would have done.
- Equipment and the lead change from the next scene; Break the thread ends the
  run and logs it; a resubmit shows; a run left alone for 7 days ends.

Skipped without node or the engine's build (cd twinejs-integrated/engine &&
node build.js).
"""

import json
import os
import shutil
import socket
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests

from backend import test_characters, test_runs
from backend.db import get_database
from tests.test_twine_syntax import _TEST_PARTY, VALID_INIT, _p, _story

ENGINE = Path(__file__).parent.parent / "twinejs-integrated" / "engine"
AUTHOR = "5TestRunAuthor"
REVIEWER = "5TestRunReviewer"
STRANGER = "5TestRunStranger"
STORY = "test-run-story"
BARE = "test-run-no-party"

PASSAGES = [
    _p("0", "StoryInit", VALID_INIT),
    _p("1", "Start", "Welcome, $lead.name.\n[[Into the cave->Cave]]\n[[Touch the rune->Rune]]\n[[Turn back->End]]"
                     "\n[[To the crossroads->Crossroads]]"),
    _p("2", "Cave", "<<set $lead.mercy += 3>><<if $lead.equipment.includes('torch')>>Your torch lights the walls."
                    "<<else>>It is pitch dark.<</if>> [img[cave.webp]]\n[[Deeper->End]]"),
    _p("3", "Rune", "<<set _x to $nothing.deeper>>The rune hums.\n[[Back->Start]]"),
    _p("4", "End", "The end. <<set $isEnding to 'success'>>"),
    _p("5", "LastResort", "The tunnel collapses. <<set $isEnding to 'lastresort'>>"),
    # SugarCube's inputs and the platform's hotspots, as the engine cleans them.
    _p("6", "Crossroads", "<label><<radiobutton \"$path\" \"north\" autocheck>> North</label>\n"
                          "<label><<radiobutton \"$path\" \"south\">> South</label>\n"
                          "<label><<checkbox \"$careful\" false true>> Move carefully</label>\n"
                          "<<listbox \"$weapon\">><<option \"Sword\">><<option \"Bow\">><</listbox>>\n"
                          "[img[map.webp]]\n<<area 0.10 0.20 0.30 0.40 [[End]]>>\n[[Walk on->End]]"),
]


def _ago(days: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


@pytest.fixture(scope="module")
def local_engine():
    node = shutil.which("node")
    if not node or not (ENGINE / "build" / "format.js").exists():
        pytest.skip("needs node and the engine's build (cd twinejs-integrated/engine && node build.js)")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    process = subprocess.Popen(
        [node, "--permission", f"--allow-fs-read={ENGINE}", f"--allow-fs-read={ENGINE.parent / 'node_modules'}",
         "--allow-worker", "src/server.js"],
        cwd=ENGINE, env={**os.environ, "PORT": str(port), "WORKER_MODE": "per-run", "KEPT_MAX": "4"},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(150):
            try:
                if requests.get(f"{url}/health", timeout=1).ok:
                    break
            except requests.RequestException:
                pass
            time.sleep(0.1)
        else:
            pytest.fail("the local engine didn't start")
        yield url
    finally:
        process.terminate()
        process.wait(10)


async def _purge(db):
    await db.test_runs.delete_many({"owner": AUTHOR})
    await db.test_break_log.delete_many({"owner": AUTHOR})
    await db.story_snapshots.delete_many({"storyAuthor": AUTHOR, "source": "review"})
    await db.twine_review.delete_many({"address": AUTHOR})
    await db.roles.delete_many({"address": {"$in": [REVIEWER, STRANGER]}})


async def _submit(db, story_id=STORY, party=True, passages=PASSAGES, scene=True, days_ago=1):
    stamp = _ago(days_ago)
    checked, problems = test_characters.read_party(_TEST_PARTY, 1)
    assert not problems
    await db.twine_review.insert_one({
        "address": AUTHOR, "storyId": story_id, "name": "Cave Tale", "status": "submitted",
        "lastUpdate": stamp, "submittedAt": stamp,
        "storyData": {**_story([])["storyData"], "wallet": AUTHOR, "stylesheet": ".passage { color: #d8c8a0; }"},
        "passages": _story(passages)["passages"],
        "metadata": {"meta_title": "Cave Tale"},
        "testCharacters": checked if party else None,
        # The scene as written, beside the party: without it there is no test party.
        "testCharactersScene": (
            {"text": _TEST_PARTY, "tags": [], "left": 25, "top": 475, "width": 100, "height": 200}
            if party and scene else None
        ),
    })


@pytest.fixture
async def db(local_engine, monkeypatch):
    monkeypatch.setenv("ENGINE_TEST_URL", local_engine)
    monkeypatch.setenv("GCS_BUCKET_NAME", "test-bucket")
    database = get_database()
    await _purge(database)
    await database.roles.insert_one({"address": REVIEWER, "roles": ["reviewer"]})
    await _submit(database)
    yield database
    await _purge(database)


def _labels(view):
    return [c.get("label") for c in view["choices"]]


async def _click(tester, view, label, picks=()):
    return await test_runs.step(tester, AUTHOR, STORY, view["seq"], {"label": label}, list(picks))


async def test_the_author_plays_a_test_run_to_its_end(db):
    view = await test_runs.start(AUTHOR, AUTHOR, STORY)
    assert view["status"] == "active" and view["sceneName"] == "Start"
    assert "Welcome, Grimjaw Ironfoot." in view["html"]
    assert _labels(view) == ["Into the cave", "Touch the rune", "Turn back", "To the crossroads"]
    assert view["party"] == [{"id": "test1", "name": "Grimjaw Ironfoot", "equipment": ["warhammer_1", "rope_1"]}]
    assert view["stylesheet"] == ".passage { color: #d8c8a0; }" and view["title"] == "Cave Tale"
    # The story's public details for the menu, as the Library shows them.
    assert view["story"] == {"metadata": {"meta_title": "Cave Tale"}, "tags": [], "sceneCount": None}
    # The frame's content rules let pictures in from this folder only.
    assert view["imageBase"] == f"https://storage.googleapis.com/test-bucket/twine-images/{AUTHOR}/review/{STORY}/"
    # Nothing behind the text: no scene names or link targets in the HTML.
    assert "Cave" not in view["html"] and "data-passage" not in view["html"]

    view = await _click(AUTHOR, view, "Into the cave")
    assert view["sceneName"] == "Cave" and "It is pitch dark." in view["html"]
    assert "story" not in view  # sent with the run's opening only
    assert 'src="https://storage.googleapis.com/test-bucket/twine-images/' \
           f'{AUTHOR}/review/{STORY}/cave.webp"' in view["html"]

    view = await _click(AUTHOR, view, "Deeper")
    assert view["status"] == "ended" and view["sceneName"] == "End"
    summary = view["summary"]
    assert summary["ending"] == {"kind": "success", "value": "success"}
    assert summary["legend"] == [{"heroId": "test1", "name": "Grimjaw Ironfoot", "changes": {"mercy": 3}}]
    assert summary["scenesSeen"] == 3 and summary["scenesInStory"] >= 5
    assert summary["problem"] is None and summary["ranAway"] is False


async def test_reviewers_may_test_a_story_and_nobody_else(db):
    view = await test_runs.start(REVIEWER, AUTHOR, STORY)
    assert view["sceneName"] == "Start"
    with pytest.raises(test_runs.TestRunError) as refused:
        await test_runs.start(STRANGER, AUTHOR, STORY)
    assert refused.value.status_code == 403
    with pytest.raises(test_runs.TestRunError):
        await test_runs.view(STRANGER, AUTHOR, STORY)


async def test_a_stale_or_unknown_click_gets_the_run_as_it_is(db):
    first = await test_runs.start(AUTHOR, AUTHOR, STORY)
    moved = await _click(AUTHOR, first, "Into the cave")
    with pytest.raises(test_runs.TestRunConflict) as stale:
        await _click(AUTHOR, first, "Turn back")
    assert stale.value.view["sceneName"] == "Cave" and stale.value.view["seq"] == moved["seq"]
    with pytest.raises(test_runs.TestRunConflict) as unknown:
        await _click(AUTHOR, moved, "Fly away")
    assert unknown.value.view["seq"] == moved["seq"]


async def test_start_again_replaces_the_run_and_its_old_clicks_count_for_nothing(db):
    old = await test_runs.start(AUTHOR, AUTHOR, STORY)
    await _click(AUTHOR, old, "Into the cave")
    again = await test_runs.start(AUTHOR, AUTHOR, STORY)
    assert again["sceneName"] == "Start" and again["seq"] == 0
    # The old run's first click had seq 0 too: the run's token tells them apart.
    run = await db.test_runs.find_one({"_id": f"{AUTHOR}:{AUTHOR}:{STORY}"})
    stale = {**run, "token": "an-older-runs-token"}
    with pytest.raises(test_runs.TestRunConflict):
        await test_runs._save_run(stale, {"view": run["view"]})


async def test_an_engine_failure_ends_the_run_at_last_resort_with_the_message_for_the_tester(db):
    view = await test_runs.start(AUTHOR, AUTHOR, STORY)
    view = await _click(AUTHOR, view, "Touch the rune")
    assert view["status"] == "ended" and view["sceneName"] == "LastResort"
    assert "The tunnel collapses." in view["html"]
    summary = view["summary"]
    assert summary["ending"]["kind"] == "lastresort"
    assert summary["problem"]["status"] == "story_error" and summary["problem"]["message"]


async def test_running_away_leads_into_retreat_and_the_summary_says_so(db):
    view = await test_runs.start(AUTHOR, AUTHOR, STORY)
    assert view["allowRunAway"] is True
    view = await test_runs.run_away(AUTHOR, AUTHOR, STORY, view["seq"])
    assert view["status"] == "ended" and view["sceneName"] == "Retreat"
    assert view["summary"]["ranAway"] is True and view["summary"]["ending"]["kind"] == "failure"


async def test_items_and_the_lead_change_from_the_next_scene(db):
    view = await test_runs.start(AUTHOR, AUTHOR, STORY)
    view = await test_runs.change_equipment(AUTHOR, AUTHOR, STORY, "test1", add="torch_1")
    assert view["party"][0]["equipment"] == ["warhammer_1", "rope_1", "torch_1"]
    view = await _click(AUTHOR, view, "Into the cave")
    assert "Your torch lights the walls." in view["html"]

    view = await test_runs.change_equipment(AUTHOR, AUTHOR, STORY, "test1", remove="rope_1")
    assert view["party"][0]["equipment"] == ["warhammer_1", "torch_1"]
    for bad, code in ((dict(add="rope"), 422), (dict(add="not_an_item_1"), 422), (dict(remove="rope_1"), 404)):
        with pytest.raises(test_runs.TestRunError) as refused:
            await test_runs.change_equipment(AUTHOR, AUTHOR, STORY, "test1", **bad)
        assert refused.value.status_code == code, bad
    with pytest.raises(test_runs.TestRunError):
        await test_runs.set_lead(AUTHOR, AUTHOR, STORY, "test9")
    assert (await test_runs.set_lead(AUTHOR, AUTHOR, STORY, "test1"))["leadId"] == "test1"


async def test_break_the_thread_ends_the_run_and_its_answers_go_to_the_test_log(db):
    view = await test_runs.start(REVIEWER, AUTHOR, STORY)
    view = await test_runs.step(REVIEWER, AUTHOR, STORY, view["seq"], {"label": "Into the cave"}, [])
    view = await test_runs.break_thread(REVIEWER, AUTHOR, STORY, view["seq"])
    assert view["status"] == "ended" and view["summary"]["ending"]["kind"] == "broke"
    assert view["summary"]["legend"][0]["changes"] == {"mercy": 3}

    entry = await db.test_break_log.find_one({"owner": AUTHOR, "storyId": STORY})
    assert entry["scene"] == "Cave" and entry["tester"] == REVIEWER and entry["answer"] is None
    await test_runs.break_answers(REVIEWER, AUTHOR, STORY, "torn_pages", "The cave picture is missing")
    entry = await db.test_break_log.find_one({"_id": entry["_id"]})
    assert (entry["answer"], entry["note"]) == ("torn_pages", "The cave picture is missing")
    with pytest.raises(test_runs.TestRunError):
        await test_runs.break_answers(REVIEWER, AUTHOR, STORY, "walls", None)


async def test_end_deletes_an_ended_run_and_the_next_play_starts_a_new_one(db):
    view = await test_runs.start(REVIEWER, AUTHOR, STORY)
    with pytest.raises(test_runs.TestRunError) as refused:
        await test_runs.end(REVIEWER, AUTHOR, STORY)
    assert refused.value.status_code == 409
    with pytest.raises(test_runs.TestRunError) as refused:
        await test_runs.end(STRANGER, AUTHOR, STORY)
    assert refused.value.status_code == 403

    view = await test_runs.step(REVIEWER, AUTHOR, STORY, view["seq"], {"label": "Into the cave"}, [])
    await test_runs.break_thread(REVIEWER, AUTHOR, STORY, view["seq"])
    assert await test_runs.end(REVIEWER, AUTHOR, STORY) == {"ok": True}
    assert await db.test_runs.find_one({"_id": f"{REVIEWER}:{AUTHOR}:{STORY}"}) is None
    # Break's entry in the test log is the author's: it stays.
    assert await db.test_break_log.find_one({"owner": AUTHOR, "storyId": STORY, "tester": REVIEWER})
    with pytest.raises(test_runs.TestRunError) as gone:
        await test_runs.view(REVIEWER, AUTHOR, STORY)
    assert gone.value.status_code == 404

    view = await test_runs.start(REVIEWER, AUTHOR, STORY)
    assert view["status"] == "active" and view["sceneName"] == "Start"


async def test_the_copy_of_the_story_goes_with_the_last_run_that_plays_it(db):
    async def copies():
        cursor = db.story_snapshots.find({"storyAuthor": AUTHOR, "source": "review"}, {"runs": 1})
        return {doc["_id"]: sorted(doc["runs"]) async for doc in cursor}

    async def finish(tester, view):
        await test_runs.break_thread(tester, AUTHOR, STORY, view["seq"])
        await test_runs.end(tester, AUTHOR, STORY)

    author, reviewer = f"{AUTHOR}:{AUTHOR}:{STORY}", f"{REVIEWER}:{AUTHOR}:{STORY}"
    mine = await test_runs.start(AUTHOR, AUTHOR, STORY)
    theirs = await test_runs.start(REVIEWER, AUTHOR, STORY)
    first = await copies()
    assert list(first.values()) == [[author, reviewer]]  # one copy, played by both

    # The reviewer ends theirs: the author's run still needs the copy.
    await finish(REVIEWER, theirs)
    assert list((await copies()).values()) == [[author]]
    mine = await _click(AUTHOR, mine, "Into the cave")
    assert mine["sceneName"] == "Cave"

    # A new run on a changed story leaves the old version's copy behind: it goes.
    await db.twine_review.update_one({"address": AUTHOR, "storyId": STORY}, {"$set": {"storyData.stylesheet": ".x {}"}})
    mine = await test_runs.start(AUTHOR, AUTHOR, STORY)
    second = await copies()
    assert list(second.values()) == [[author]] and not set(second) & set(first)
    await finish(AUTHOR, mine)
    assert await copies() == {}


async def test_end_leaves_a_run_begun_again_meanwhile(db, monkeypatch):
    view = await test_runs.start(AUTHOR, AUTHOR, STORY)
    await test_runs.break_thread(AUTHOR, AUTHOR, STORY, view["seq"])
    ended = await db.test_runs.find_one({"_id": f"{AUTHOR}:{AUTHOR}:{STORY}"})
    # Start again in another tab between End's read and its delete.
    real_load = test_runs._load_run
    begun = []

    async def read_then_start_again(tester, owner, story_id):
        run = await real_load(tester, owner, story_id)
        if not begun:
            begun.append(await test_runs.start(tester, owner, story_id))
        return run

    monkeypatch.setattr(test_runs, "_load_run", read_then_start_again)
    with pytest.raises(test_runs.TestRunConflict):
        await test_runs.end(AUTHOR, AUTHOR, STORY)
    kept = await db.test_runs.find_one({"_id": f"{AUTHOR}:{AUTHOR}:{STORY}"})
    assert kept["status"] == "active" and kept["token"] != ended["token"]
    assert await db.story_snapshots.find_one({"_id": kept["snapshotId"]}) is not None


JUMPY = "test-run-jumps"
JUMP_PASSAGES = PASSAGES + [
    _p("7", "Mark", "<<set $marked to 'yes'>>Marked.\n[[Check]]"),
    _p("8", "Check", "<<if $marked is 'yes'>>Marked: yes<<else>>Not marked<</if>>\n[[Start]]"),
]


async def test_a_jump_goes_to_any_scene_and_keeps_the_storys_variables(db):
    await _submit(db, story_id=JUMPY, passages=JUMP_PASSAGES)
    view = await test_runs.start(REVIEWER, AUTHOR, JUMPY)
    assert {"Start", "Mark", "Check", "End"} <= set(view["scenes"])
    assert not {"StoryInit", "TestCharacters"} & set(view["scenes"])

    view = await test_runs.jump(REVIEWER, AUTHOR, JUMPY, view["seq"], "Check")
    assert view["sceneName"] == "Check" and "Not marked" in view["html"]
    view = await test_runs.jump(REVIEWER, AUTHOR, JUMPY, view["seq"], "Mark")
    view = await test_runs.jump(REVIEWER, AUTHOR, JUMPY, view["seq"], "Check")
    assert "Marked: yes" in view["html"]
    # A jump to an ending ends the run there, and the summary says it jumped.
    view = await test_runs.jump(REVIEWER, AUTHOR, JUMPY, view["seq"], "End")
    assert view["status"] == "ended" and view["summary"]["ending"]["kind"] == "success"
    assert view["summary"]["jumped"] is True
    # Counted: Start, Cave, Rune, End, Crossroads, Retreat and LastResort. No
    # scene leads to Mark and Check: they are neither visited nor in the story.
    assert (view["summary"]["scenesSeen"], view["summary"]["scenesInStory"]) == (2, 7)


async def test_a_jump_to_no_scene_or_one_that_breaks_changes_nothing(db):
    view = await test_runs.start(AUTHOR, AUTHOR, STORY)
    for name in ("Nowhere", "StoryInit", "TestCharacters"):
        with pytest.raises(test_runs.TestRunError) as refused:
            await test_runs.jump(AUTHOR, AUTHOR, STORY, view["seq"], name)
        assert refused.value.status_code == 422
    with pytest.raises(test_runs.TestRunError) as stranger:
        await test_runs.jump(STRANGER, AUTHOR, STORY, view["seq"], "Cave")
    assert stranger.value.status_code == 403
    # Rune reads a variable no scene set: the engine fails, and the run stays.
    with pytest.raises(test_runs.TestRunError) as broken:
        await test_runs.jump(AUTHOR, AUTHOR, STORY, view["seq"], "Rune")
    assert broken.value.status_code == 422 and "story_error" in str(broken.value)
    now = await test_runs.view(AUTHOR, AUTHOR, STORY)
    assert (now["status"], now["sceneName"], now["seq"]) == ("active", "Start", view["seq"])
    assert now["summary"] is None
    view = await _click(AUTHOR, now, "Into the cave")
    assert view["sceneName"] == "Cave"


async def test_a_variable_set_in_the_menu_counts_from_the_next_click_new_or_overwritten(db):
    await _submit(db, story_id=JUMPY, passages=JUMP_PASSAGES)
    view = await test_runs.start(REVIEWER, AUTHOR, JUMPY)
    # New: no scene set $marked yet.
    view = await test_runs.set_variable(REVIEWER, AUTHOR, JUMPY, "$marked", '"yes"')
    assert view["sceneName"] == "Start" and view["variablesSet"] == [{"name": "$marked", "value": '"yes"'}]
    view = await test_runs.jump(REVIEWER, AUTHOR, JUMPY, view["seq"], "Check")
    assert "Marked: yes" in view["html"]
    # Overwritten: Mark sets it, the menu changes it.
    view = await test_runs.jump(REVIEWER, AUTHOR, JUMPY, view["seq"], "Mark")
    view = await test_runs.set_variable(REVIEWER, AUTHOR, JUMPY, "marked", "'no'")
    view = await test_runs.jump(REVIEWER, AUTHOR, JUMPY, view["seq"], "Check")
    assert "Not marked" in view["html"]

    # Numbers, true or false, and parts of an object, kept as their own types.
    await test_runs.set_variable(REVIEWER, AUTHOR, JUMPY, "$gold", "50")
    await test_runs.set_variable(REVIEWER, AUTHOR, JUMPY, "$door", "true")
    await test_runs.set_variable(REVIEWER, AUTHOR, JUMPY, "$quest.stage", "2.5")
    run = await db.test_runs.find_one({"_id": f"{REVIEWER}:{AUTHOR}:{JUMPY}"})
    active = json.loads(run["state"])["active"]
    assert (active["gold"], active["door"], active["quest"]) == (50, True, {"stage": 2.5})
    assert [entry["name"] for entry in run["variablesSet"]] == ["$marked", "$gold", "$door", "$quest.stage"]

    # A click based on the state before a change gets the run as it is.
    with pytest.raises(test_runs.TestRunConflict):
        await test_runs.step(REVIEWER, AUTHOR, JUMPY, view["seq"], {"label": "Start"}, [])

    view = await test_runs.jump(REVIEWER, AUTHOR, JUMPY, run["seq"], "End")
    assert view["summary"]["variablesSet"] == 4


async def test_the_menu_lists_the_storys_variables_the_latest_changed_first(db):
    await _submit(db, story_id=JUMPY, passages=JUMP_PASSAGES)
    view = await test_runs.start(REVIEWER, AUTHOR, JUMPY)
    names = [entry["name"] for entry in view["variables"]]
    assert not {"$lead", "$char", "$picked", "$isEnding"} & set(names)
    assert not any(name.startswith("$meta_") for name in names)

    # The tester's own value on top, bold ("mine")...
    view = await test_runs.set_variable(REVIEWER, AUTHOR, JUMPY, "$marked", '"no"')
    assert view["variables"][0] == {"name": "$marked", "value": '"no"', "changed": True, "mine": True, "plain": True}
    # ...still bold after a scene that leaves it alone, no longer just changed...
    view = await test_runs.jump(REVIEWER, AUTHOR, JUMPY, view["seq"], "Check")
    first = view["variables"][0]
    assert (first["name"], first["mine"], first["changed"]) == ("$marked", True, False)
    # ...and the story's again once a scene sets it.
    view = await test_runs.jump(REVIEWER, AUTHOR, JUMPY, view["seq"], "Mark")
    first = view["variables"][0]
    assert (first["name"], first["value"], first["changed"], first["mine"]) == ("$marked", '"yes"', True, False)
    view = await test_runs.set_variable(REVIEWER, AUTHOR, JUMPY, "$quest.stage", "2")
    assert view["variables"][0] == {"name": "$quest", "value": '{"stage": 2}', "changed": True, "mine": True,
                                    "plain": False}
    assert [entry["name"] for entry in view["variables"]][:2] == ["$quest", "$marked"]


async def test_a_variable_the_menu_cant_take_changes_nothing(db):
    view = await test_runs.start(AUTHOR, AUTHOR, STORY)
    await test_runs.set_variable(AUTHOR, AUTHOR, STORY, "$word", '"open"')
    refusals = [
        ("$lead", "1"), ("$char", "1"), ("$picked", "1"), ("$isEnding", '"success"'), ("$meta_title", '"X"'),
        ("_temp", "1"), ("9lives", "1"), ("$a..b", "1"),
        ("$door", "open"), ("$door", "True"), ("$door", "1e5"),
        ("$word.part", "1"),  # $word is text, not an object with parts
    ]
    for name, value in refusals:
        with pytest.raises(test_runs.TestRunError) as refused:
            await test_runs.set_variable(AUTHOR, AUTHOR, STORY, name, value)
        assert refused.value.status_code == 422, (name, value)
    with pytest.raises(test_runs.TestRunError) as stranger:
        await test_runs.set_variable(STRANGER, AUTHOR, STORY, "$door", "true")
    assert stranger.value.status_code == 403
    now = await test_runs.view(AUTHOR, AUTHOR, STORY)
    assert now["variablesSet"] == [{"name": "$word", "value": '"open"'}] and now["seq"] == view["seq"] + 1


async def test_a_story_without_a_test_party_has_no_test_run(db):
    await _submit(db, story_id=BARE, party=False)
    with pytest.raises(test_runs.TestRunError) as refused:
        await test_runs.start(AUTHOR, AUTHOR, BARE)
    assert refused.value.status_code == 422 and str(refused.value) == test_runs.NO_TEST_PARTY


async def test_a_party_without_its_scene_has_no_test_run(db):
    # As stored before the scene was kept: a reviewer adds it with Save review first.
    await _submit(db, story_id=BARE, scene=False)
    with pytest.raises(test_runs.TestRunError) as refused:
        await test_runs.start(REVIEWER, AUTHOR, BARE)
    assert refused.value.status_code == 422 and str(refused.value) == test_runs.NO_TEST_PARTY


async def test_after_the_7_days_only_reviewers_start_test_runs(db):
    late = "test-run-after-grace"
    await _submit(db, story_id=late, days_ago=8)
    with pytest.raises(test_runs.TestRunError) as refused:
        await test_runs.start(AUTHOR, AUTHOR, late)
    assert refused.value.status_code == 403 and str(refused.value) == test_runs.AUTHOR_TESTS_OVER
    view = await test_runs.start(REVIEWER, AUTHOR, late)
    assert view["status"] == "active" and view["sceneName"] == "Start"


async def test_a_resubmit_shows_on_the_running_test(db):
    view = await test_runs.start(AUTHOR, AUTHOR, STORY)
    assert view["resubmitted"] is False
    await db.twine_review.update_one({"address": AUTHOR, "storyId": STORY}, {"$set": {"submittedAt": _ago(0)}})
    view = await test_runs.view(AUTHOR, AUTHOR, STORY)
    assert view["resubmitted"] is True and view["status"] == "active"


async def test_a_run_left_alone_for_seven_days_ends_as_abandoned(db):
    await test_runs.start(AUTHOR, AUTHOR, STORY)
    await db.test_runs.update_one({"_id": f"{AUTHOR}:{AUTHOR}:{STORY}"}, {"$set": {"updatedAt": _ago(8)}})
    view = await test_runs.view(AUTHOR, AUTHOR, STORY)
    assert view["status"] == "ended" and view["summary"]["ending"]["kind"] == "abandoned"


# -- What the control layer refuses or cleans away is logged (no engine needed) --

def _answer(html, scene="Cave"):
    return {"status": "ok", "scene": {"name": scene, "tags": []}, "state": "s1",
            "choices": [{"label": "Deeper"}], "inputs": [], "html": html}


def _logged(capsys):
    import json
    return [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]


def _run():
    return {"snapshotId": "test:owner:story:hash", "scene": {"name": "Start"}, "owner": AUTHOR,
            "storyId": STORY, "party": [{"id": "test1"}]}


def test_what_the_second_cleaning_removes_is_logged(capsys):
    from backend.twine_graph import build_story_graph
    graph = build_story_graph(_story(PASSAGES)["passages"], _story([])["storyData"])
    read = test_runs._read(_answer('<div class="passage"><img src="x" onerror="steal()">Dark.</div>'), graph, _run())
    assert read["view"]["html"] == '<div class="passage">Dark.</div>'
    [line] = _logged(capsys)
    assert line["severity"] == "WARNING" and line["event"] == "scene_cleaned_again"
    assert line["unexpected"] == ["onerror on <img>", "picture 'x'"]
    assert (line["snapshot"], line["scene"], line["to"]) == ("test:owner:story:hash", "Start", "Cave")

    test_runs._read(_answer('<div class="passage"><marquee>Dark.</marquee></div>'), graph, _run())
    [line] = _logged(capsys)
    assert line["severity"] == "INFO" and line["differences"] == ["<marquee>"]

    test_runs._read(_answer('<div class="passage">Dark.</div>'), graph, _run())
    assert _logged(capsys) == []


def test_an_answer_the_control_layer_refuses_is_logged(capsys):
    from backend.twine_graph import build_story_graph
    graph = build_story_graph(_story(PASSAGES)["passages"], _story([])["storyData"])
    assert test_runs._read(_answer("<p>x</p>", scene="Nowhere"), graph, _run()) is None
    [line] = _logged(capsys)
    assert line["severity"] == "WARNING" and line["event"] == "engine_answer_refused"
    assert line["reason"] == "a scene the story doesn't have" and line["to"] == "Nowhere"



async def test_the_engines_inputs_and_hotspots_pass_the_second_cleaning_unchanged(db, capsys):
    view = await test_runs.start(AUTHOR, AUTHOR, STORY)
    capsys.readouterr()
    view = await _click(AUTHOR, view, "To the crossroads")
    assert view["sceneName"] == "Crossroads"
    assert [item["kind"] for item in view["inputs"]] == ["radio", "checkbox", "listbox"]
    assert 'type="radio"' in view["html"] and 'class="wud-hotspot"' in view["html"]
    assert "left:10%" in view["html"]
    # Nothing a healthy engine sends is removed, so nothing is logged.
    assert [line for line in _logged(capsys) if line["event"] == "scene_cleaned_again"] == []
    view = await _click(AUTHOR, view, "Walk on", picks=["South", "Move carefully", "Bow"])
    assert view["status"] == "ended"
