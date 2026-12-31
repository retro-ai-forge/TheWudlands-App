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


async def _submit(db, story_id=STORY, party=True, passages=PASSAGES, scene=True, days_ago=1, party_json=_TEST_PARTY):
    stamp = _ago(days_ago)
    checked, problems = test_characters.read_party(party_json, 4)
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
            {"text": party_json, "tags": [], "left": 25, "top": 475, "width": 100, "height": 200}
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
    assert view["party"] == [
        {"id": "test1", "name": "Grimjaw Ironfoot", "equipment": ["warhammer_1", "rope_1"], "runes": [], "fallen": False}
    ]
    assert view["checks"] == [] and view["checkResult"] is None and view["needLead"] is False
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


async def test_a_rune_is_bound_for_the_checks_and_no_story_sees_it(db, rolls, monkeypatch):
    sent = []
    call = test_runs.engine_client.call

    async def listen(engine, path, body, **more):
        sent.append(body["party"])
        return await call(engine, path, body, **more)

    monkeypatch.setattr(test_runs.engine_client, "call", listen)
    await _checks_story(db)
    rolls(0)

    async def climbs(rune=None):
        view = await test_runs.start(AUTHOR, AUTHOR, CHECKS)
        if rune:
            view = await test_runs.change_equipment(AUTHOR, AUTHOR, CHECKS, "test1", add=rune, rune=True)
            assert view["party"][0]["runes"] == [rune] and view["party"][1]["runes"] == []
            # Like gear it counts from the next scene on.
            view = await test_runs.jump(AUTHOR, AUTHOR, CHECKS, view["seq"], "Start")
        return (await _check(view, "Climb the cliff"))["checkResult"]["odds"]

    assert await climbs("rune_motion_1") == await climbs() + 12

    # The best hunter's charm among a test hero's items is the one at the neck.
    await test_runs.start(AUTHOR, AUTHOR, CHECKS)
    for charm in ("hunters_charm_2", "hunters_charm_4"):
        view = await test_runs.change_equipment(AUTHOR, AUTHOR, CHECKS, "test1", add=charm)
    view = await test_runs.jump(AUTHOR, AUTHOR, CHECKS, view["seq"], "Start")
    assert (await _check(view, "Climb the cliff"))["checkResult"]["odds"] == await climbs() + 4
    assert not any("runes" in hero for party in sent for heroes in (party["now"], party.get("shown") or []) for hero in heroes)

    async def change(**what):
        return await test_runs.change_equipment(AUTHOR, AUTHOR, CHECKS, "test1", rune=True, **what)

    await test_runs.start(AUTHOR, AUTHOR, CHECKS)
    await change(add="rune_motion_1")
    for bad, code in ((dict(add="rune_motion_4"), 422), (dict(add="rope_1"), 422), (dict(add="rune_motion"), 422),
                      (dict(add="rune_puffing_pebble_4"), 422), (dict(remove="rune_road_1"), 404)):
        with pytest.raises(test_runs.TestRunError) as refused:
            await change(**bad)
        assert refused.value.status_code == code, bad
    view = await change(remove="rune_motion_1")
    assert view["party"][0]["runes"] == [] and view["party"][0]["equipment"]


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


# ── Skill checks (ARCHITECTURE.md "Skill checks", Play on server) ──────────

CHECKS = "test-run-checks"
_TWO = json.loads(_TEST_PARTY) + [{
    "firstName": "Mira", "lastName": "Vale", "race": "human", "gender": "f",
    "birthsign": "grit_stitch_brand",
    "might": 10, "agility": 14, "endurance": 11, "precision": 13,
    "will": 12, "insight": 12, "lore": 9, "presence": 11,
    "class1": "none", "classLvl1": 0, "class2": "none", "classLvl2": 0,
    "prof1": "miner", "profLvl1": 1, "prof2": "none", "profLvl2": 0, "prof3": "none", "profLvl3": 0,
    "equipment": [],
}]
CHECK_PASSAGES = [
    _p("0", "StoryInit", VALID_INIT),
    _p("1", "Start", '<<check climb_up hard "Climb the cliff" [[Top]] [[Bottom]]>>\n'
                     '<<check swim fair party "Swim across" [[Top]] [[Bottom]]>>\n'
                     '<<check comfort easy pick "Comfort the child" [[Top]] [[Bottom]]>>\n'
                     '<<if false>><<check jump easy "Jump the gap" [[Top]] [[Bottom]]>><</if>>\n[[Walk->End]]'),
    _p("2", "Top", "You made it, $lead.name. [[On->End]]"),
    _p("3", "Bottom", "You fell. $lead.name leads on. [[On->End]]"),
    _p("4", "End", "The end. <<set $isEnding to 'success'>>"),
    _p("5", "LastResort", "The tunnel collapses. <<set $isEnding to 'lastresort'>>"),
]


class _Roll(__import__("random").Random):
    """Every check rolls `roll` (0 to 99); the harm's own rolls stay rolls."""

    def __init__(self, roll):
        super().__init__(7)
        self.roll = roll

    def randrange(self, *args):
        return self.roll if args == (100,) else super().randrange(*args)


@pytest.fixture
def rolls(monkeypatch):
    """rolls(n): the next checks roll n (0 to 99)."""
    from backend import skill_checks
    taken = skill_checks.take_together
    setting = {"roll": 0}
    monkeypatch.setattr(
        test_runs.skill_checks, "take_together",
        lambda skill, level, tier, heroes, rng=None: taken(skill, level, tier, heroes, _Roll(setting["roll"])),
    )
    return lambda roll: setting.update(roll=roll)


async def _checks_story(db, party=_TWO):
    await _submit(db, story_id=CHECKS, passages=CHECK_PASSAGES, party_json=json.dumps(party))


async def _check(view, label, hero=None):
    return await test_runs.check(AUTHOR, AUTHOR, CHECKS, view["seq"], label, hero)


async def _hurt(db, hero_id, **values):
    """Set a test hero's values in the run's party and in the scene as shown."""
    run = await db.test_runs.find_one({"tester": AUTHOR, "storyId": CHECKS})
    for field in ("party", "shown"):
        for hero in run[field]:
            if hero["id"] == hero_id:
                hero.update(values)
    await db.test_runs.update_one({"_id": run["_id"]}, {"$set": {"party": run["party"], "shown": run["shown"]}})


async def test_a_check_is_shown_by_its_text_and_rolled_by_the_server(db, rolls):
    await _checks_story(db)
    view = await test_runs.start(AUTHOR, AUTHOR, CHECKS)
    # Only the checks the scene shows, with who takes them; nothing behind them in the HTML.
    assert view["checks"] == [
        {"label": "Climb the cliff", "who": "lead"}, {"label": "Swim across", "who": "party"},
        {"label": "Comfort the child", "who": "pick"},
    ]
    assert _labels(view) == ["Walk"]
    assert 'data-check="0"' in view["html"] and "Top" not in view["html"] and "Bottom" not in view["html"]
    rolls(0)
    view = await _check(view, "Climb the cliff")
    assert view["sceneName"] == "Top" and "You made it, Grimjaw Ironfoot." in view["html"]
    result = view["checkResult"]
    assert result["passed"] and result["roll"] == 1 and 5 <= result["odds"] <= 95
    assert result["heroes"] == [{"id": "test1", "name": "Grimjaw Ironfoot", "lost": {}, "legend": {},
                                 "died": False, "lostSoul": False}]
    # The next move clears it.
    view = await test_runs.step(AUTHOR, AUTHOR, CHECKS, view["seq"], {"label": "On"}, [])
    assert view["checkResult"] is None and view["status"] == "ended"


async def test_a_failure_hurts_the_test_heroes_for_the_rest_of_the_run(db, rolls):
    await _checks_story(db)
    view = await test_runs.start(AUTHOR, AUTHOR, CHECKS)
    rolls(99)
    view = await _check(view, "Swim across")
    assert view["sceneName"] == "Bottom" and not view["checkResult"]["passed"]
    assert view["checkResult"]["roll"] == 100
    assert [hero["id"] for hero in view["checkResult"]["heroes"]] == ["test1", "test2"]
    run = await db.test_runs.find_one({"tester": AUTHOR, "storyId": CHECKS})
    lost = {hero["id"]: hero["lost"] for hero in view["checkResult"]["heroes"]}
    for hero, written in zip(run["party"], _TWO):
        for name, points in lost[hero["id"]].items():
            assert hero[name] == written[name] - points
    # The engine got the hurt heroes for the scene it entered.
    assert run["shown"][0]["endurance"] == run["party"][0]["endurance"]
    # Start again begins with the party as written.
    view = await test_runs.start(AUTHOR, AUTHOR, CHECKS)
    run = await db.test_runs.find_one({"tester": AUTHOR, "storyId": CHECKS})
    assert run["party"][0]["endurance"] == _TWO[0]["endurance"]


async def test_a_pick_check_needs_who_tries_and_a_deed_counts_once(db, rolls):
    await _checks_story(db)
    view = await test_runs.start(AUTHOR, AUTHOR, CHECKS)
    rolls(0)
    for hero in (None, "test9"):
        with pytest.raises(test_runs.TestRunError) as refused:
            await _check(view, "Comfort the child", hero)
        assert refused.value.status_code == 422
    view = await _check(view, "Comfort the child", "test2")
    assert view["checkResult"]["heroes"][0]["id"] == "test2"
    assert view["checkResult"]["heroes"][0]["legend"] == {"mercy": 1}
    run = await db.test_runs.find_one({"tester": AUTHOR, "storyId": CHECKS})
    assert run["legend"] == {"test2": {"mercy": 1}} and run["deeds"] == ["test2:comfort"]
    # Once per hero and skill in a run: a jump back and the same deed again adds nothing.
    view = await test_runs.jump(AUTHOR, AUTHOR, CHECKS, view["seq"], "Start")
    view = await _check(view, "Comfort the child", "test2")
    assert view["checkResult"]["heroes"][0]["legend"] == {}
    run = await db.test_runs.find_one({"tester": AUTHOR, "storyId": CHECKS})
    assert run["legend"] == {"test2": {"mercy": 1}}


async def test_a_hidden_or_unknown_check_or_a_stale_click_changes_nothing(db, rolls):
    await _checks_story(db)
    view = await test_runs.start(AUTHOR, AUTHOR, CHECKS)
    for label in ("Jump the gap", "Fly away"):
        with pytest.raises(test_runs.TestRunConflict):
            await _check(view, label)
    with pytest.raises(test_runs.TestRunConflict):
        await test_runs.check(AUTHOR, AUTHOR, CHECKS, view["seq"] + 1, "Climb the cliff", None)
    assert (await test_runs.view(AUTHOR, AUTHOR, CHECKS))["seq"] == view["seq"]


async def test_when_the_lead_falls_the_run_waits_for_a_new_lead(db, rolls):
    await _checks_story(db)
    view = await test_runs.start(AUTHOR, AUTHOR, CHECKS)
    await _hurt(db, "test1", might=1, agility=0, endurance=0, precision=1)
    rolls(99)
    view = await _check(view, "Climb the cliff")
    assert view["checkResult"]["heroes"][0]["died"] and view["needLead"]
    # Still the scene of the check, with nothing to click but the new lead.
    assert view["sceneName"] == "Start" and view["choices"] == [] and view["checks"] == []
    assert [hero["fallen"] for hero in view["party"]] == [True, False]
    with pytest.raises(test_runs.TestRunError):
        await test_runs.set_lead(AUTHOR, AUTHOR, CHECKS, "test1")
    with pytest.raises(test_runs.TestRunError) as refused:
        await test_runs.choose_lead(AUTHOR, AUTHOR, CHECKS, view["seq"], "test1")
    assert refused.value.status_code == 422
    view = await test_runs.choose_lead(AUTHOR, AUTHOR, CHECKS, view["seq"], "test2")
    # The failure scene's $lead is already the new lead; the result stays shown with it.
    assert view["sceneName"] == "Bottom" and "Mira Vale leads on." in view["html"]
    assert view["leadId"] == "test2" and not view["needLead"] and view["checkResult"]["heroes"][0]["died"]


async def test_when_nobody_can_act_the_run_ends_as_fallen_before_the_failure_scene(db, rolls):
    await _checks_story(db, party=json.loads(_TEST_PARTY))
    view = await test_runs.start(AUTHOR, AUTHOR, CHECKS)
    await _hurt(db, "test1", might=1, agility=0, endurance=0, precision=1)
    rolls(99)
    view = await _check(view, "Climb the cliff")
    assert view["status"] == "ended" and view["summary"]["ending"] == {"kind": "fallen", "value": "fallen"}
    assert view["sceneName"] == "Start" and view["checkResult"]["heroes"][0]["died"]


async def test_a_run_pinned_before_checks_were_rolled_reads_its_checks_again(db, rolls):
    await _checks_story(db)
    view = await test_runs.start(AUTHOR, AUTHOR, CHECKS)
    run = await db.test_runs.find_one({"tester": AUTHOR, "storyId": CHECKS})
    snapshot = await db.story_snapshots.find_one({"_id": run["snapshotId"]})
    old = json.loads(snapshot["graph"])
    del old["checks"]
    await db.story_snapshots.update_one({"_id": run["snapshotId"]}, {"$set": {"graph": json.dumps(old)}})
    test_runs._GRAPHS.clear()
    rolls(0)
    assert (await _check(view, "Climb the cliff"))["sceneName"] == "Top"


# ── Loot (ARCHITECTURE.md "Loot", Play on server) ──────────────────────────

LOOT = "test-run-loot"
LOOT_PASSAGES = [
    _p("0", "StoryInit", VALID_INIT),
    _p("1", "Start", "The way splits.\n[[Search the coffin->Coffin]]\n[[To the hall->Hall]]\n[[Walk on->Start two]]"),
    _p("2", "Coffin", "Something glints.\n<<loot army_camp high>>\n<<if false>><<loot crypt low>><</if>>[[Back->Start]]"),
    _p("3", "Hall", "<<loot crypt high>><<loot graveyard medium>><<loot tavern low>>Dust and bones. [[Back->Start]]"),
    _p("4", "Start two", "A gate. [[Win->Won]] [[Lose->Lost]]"),
    _p("5", "Won", "<<if true>><<set $isEnding to 'success'>><<else>><<set $isEnding to 'failure'>><</if>>"
                   "The chest is yours. <<loot ruined_temple epic>><<loot crypt low>>"),
    _p("6", "Lost", "<<if false>><<set $isEnding to 'success'>><<else>><<set $isEnding to 'failure'>><</if>>"
                    "You flee. <<loot ruined_temple epic>>"),
    _p("7", "LastResort", "The tunnel collapses. <<set $isEnding to 'lastresort'>>"),
]


@pytest.fixture
def finds(monkeypatch):
    """Every find is the same three things; `asked` says what was rolled."""
    asked = []

    def find(place, level, tier, step, rng=None):
        asked.append((place, level, tier, step["name"]))
        return [{"id": "rope_1", "family": "rope", "tier": 1, "amount": 1, "condition": "used"},
                {"id": "short_sword_1", "family": "short_sword", "tier": 1, "amount": 1, "condition": "broken"},
                {"id": "coin_1", "family": "coin", "tier": 1, "amount": 6}]

    monkeypatch.setattr(test_runs.loot, "find", find)
    monkeypatch.setattr(test_runs.loot, "leftover", lambda tier, step: [{"id": "coin_1", "family": "coin", "tier": 1, "amount": 2}])
    return asked


async def _loot_click(view, label):
    return await test_runs.step(AUTHOR, AUTHOR, LOOT, view["seq"], {"label": label}, [])


async def test_loot_is_rolled_by_the_server_once_per_run(db, finds):
    await _submit(db, story_id=LOOT, passages=LOOT_PASSAGES)
    view = await test_runs.start(AUTHOR, AUTHOR, LOOT)
    assert view["found"] == [] and view["lootPoints"] == {"used": 0, "of": 8}
    view = await _loot_click(view, "Search the coffin")
    # Only the loot the player reached, and nothing of the command in the scene.
    assert finds == [("army_camp", "high", 1, "untouched")]
    assert "loot" not in view["html"] and "army" not in view["html"]
    [found] = view["found"]
    assert (found["place"], found["level"], found["spent"]) == ("army_camp", "high", False)
    assert [(t["id"], t["amount"], t["condition"]) for t in found["things"]] == [
        ("rope_1", 1, "used"), ("short_sword_1", 1, "broken"), ("coin_1", 6, None)]
    assert all(t["name"] and t["icon"].startswith("/images/") for t in found["things"])
    assert view["lootPoints"] == {"used": 3, "of": 8}
    # The lead carries what still helps, from the next scene on; coins and wrecks aren't gear.
    assert view["party"][0]["equipment"] == ["warhammer_1", "rope_1"]  # had a rope already
    # A reload shows it again; the scene a second time gives nothing.
    assert (await test_runs.view(AUTHOR, AUTHOR, LOOT))["found"] == view["found"]
    view = await _loot_click(await _loot_click(view, "Back"), "Search the coffin")
    assert view["found"] == [] and view["lootPoints"]["used"] == 3 and len(finds) == 1
    # Start again begins untouched.
    view = await test_runs.start(AUTHOR, AUTHOR, LOOT)
    assert view["lootPoints"]["used"] == 0 and (await _loot_click(view, "Search the coffin"))["found"]


async def test_the_runs_points_run_out_and_epic_comes_on_top_of_a_success(db, finds):
    await _submit(db, story_id=LOOT, passages=LOOT_PASSAGES)
    view = await test_runs.start(AUTHOR, AUTHOR, LOOT)
    view = await _loot_click(await _loot_click(view, "Search the coffin"), "Back")
    view = await _loot_click(view, "To the hall")
    # 3 points, then 3, 2 and 1 here: the 8 are used up, the last gives only a few coins.
    assert [f["spent"] for f in view["found"]] == [False, False, True]
    assert [(t["id"], t["amount"]) for t in view["found"][2]["things"]] == [("coin_1", 2)]
    assert view["lootPoints"] == {"used": 8, "of": 8}
    view = await _loot_click(await _loot_click(view, "Back"), "Walk on")
    view = await _loot_click(view, "Win")
    assert view["status"] == "ended" and view["summary"]["ending"]["kind"] == "success"
    assert [(f["level"], f["spent"]) for f in view["found"]] == [("epic", False), ("low", True)]
    assert finds[-1] == ("ruined_temple", "epic", 1, "untouched")
    # Everything found, the same things together.
    assert [(t["id"], t["amount"]) for t in view["summary"]["loot"]] == [("rope_1", 4), ("short_sword_1", 4), ("coin_1", 28)]


def test_only_the_next_few_finds_after_the_points_hold_coins():
    # Decided 2026-12-31: "not much left, just these coins", but no coin mine.
    loots = [{"place": place, "level": "high"} for place in list(test_runs.loot.PLACES)[:12]]
    run = {"snapshotId": "s", "scene": {"name": "Road"}, "party": [], "leadId": "test1", "tier": 3, "lootPoints": 7}
    now = test_runs._search(run, "Hoard", loots, None)
    # 7 points used: one find still comes in full, then five times 1 to 3 coins, then nothing.
    assert [f["spent"] for f in now["found"]] == [False] + [True] * 11 and now["lootPoints"] == 10
    assert all([t["family"] for t in f["things"]] == ["coin"] and 1 <= f["things"][0]["amount"] <= 3 for f in now["found"][1:6])
    assert all(f["things"] == [] for f in now["found"][6:])
    # The count goes on in the next scene.
    later = test_runs._search({**run, **now}, "Cellar", loots[:1], None)
    assert later["found"][0]["things"] == [] and later["lootPoints"] == 10


async def test_no_epic_in_a_failure(db, finds):
    await _submit(db, story_id=LOOT, passages=LOOT_PASSAGES)
    view = await test_runs.start(AUTHOR, AUTHOR, LOOT)
    view = await _loot_click(await _loot_click(view, "Walk on"), "Lose")
    assert view["status"] == "ended" and view["found"] == [] and finds == [] and view["summary"]["loot"] == []


async def test_a_find_goes_to_a_hero_who_can_use_it():
    party = [{"id": "test1", "endurance": 0, "might": 0, "agility": 0, "precision": 0, "equipment": []},
             {"id": "test2", "endurance": 5, "might": 5, "agility": 5, "precision": 5, "equipment": ["rope_1"]}]
    things = [{"id": "rope_1", "family": "rope"}, {"id": "torch_2", "family": "torch"}, {"id": "ore_2", "family": "ore"},
              {"id": "coin_2", "family": "coin"}, {"id": "axe_2", "family": "axe", "condition": "broken"}]
    now = test_runs._carried(party, "test1", things)  # the lead has fallen: the next hero takes it
    assert [hero["equipment"] for hero in now] == [[], ["rope_1", "torch_2"]]
    assert party[1]["equipment"] == ["rope_1"]


def test_loot_the_scene_does_not_have_is_no_answer():
    graph = {"loots": {"Coffin": [{"place": "crypt", "level": "low"}]}}
    known = {"place": "crypt", "level": "low"}
    assert test_runs._loots(None, graph, "Coffin") == [] and test_runs._loots([known, known], graph, "Coffin") == [known]
    for raw in ([{"place": "crypt", "level": "epic"}], [{**known, "tier": 6}], ["crypt"], "crypt"):
        assert test_runs._loots(raw, graph, "Coffin") is None
    assert test_runs._loots([known], graph, "Hall") is None
