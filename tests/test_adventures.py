"""
Adventure sessions (backend.adventures): a party playing a story.

The graph tests are pure. The session tests run against the real database
(MONGODB_URI), like test_players.py, because what they check - conditional
updates, idempotent finishing - is the database's behaviour.
"""

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from backend import adventures, story_history
from backend.character import Character
from backend.db import get_database
from backend.players import add_character, delete_character
from backend.routes.characters import get_my_character_previews
from backend.routes.reviews import _shelf_entry
from backend.twine_graph import build_story_graph, step_allowed

ADDRESS = "5TestAdventurePlayer"
AUTHOR = "5TestAdventureAuthor"
STORY_ID = "test-adventure-story"

PASSAGES = [
    {"id": "0", "name": "StoryInit", "text": (
        '<<set $meta_title to "Test Crypt">>\n'
        "<<set $meta_maxCharNum to 2>>\n"
        "<<set $meta_access to 'free'>>\n"
        "<<set $meta_allowRunAway to true>>"
    )},
    {"id": "1", "name": "Start", "text": "A door. [[Enter->Hall]]"},
    {"id": "2", "name": "Hall", "text": "[[Fight|Victory]] [[Back->Start]] [img[door.png][Vault]]"},
    {"id": "3", "name": "Vault", "text": "Gold. [[Search again->Vault]] [[Hall]]"},
    {"id": "4", "name": "Victory", "text": "You win. <<set $isEnding to 'success'>>"},
    {"id": "5", "name": "Retreat", "text": "You turn back. [[Flee->Fled]]"},
    {"id": "6", "name": "Fled", "text": "Safe. <<set $isEnding to 'failure'>>"},
    {"id": "7", "name": "LastResort", "text": "Something broke. <<set $isEnding to 'lastresort'>>"},
]
STORY_DATA = {"startPassage": "1", "storyFormat": "SugarCube", "storyFormatVersion": "2.37.3"}


# ── Step graph (pure) ───────────────────────────────────────────────────────

def test_graph_links_endings_and_outcomes():
    graph = build_story_graph(PASSAGES, STORY_DATA)
    assert graph["start"] == "Start"
    assert graph["links"]["Hall"] == ["Victory", "Start", "Vault"]
    assert "StoryInit" not in graph["links"]
    assert graph["endings"] == {"Victory": "finished", "Fled": "finished"}
    assert graph["noRetreat"] == []


def test_steps_follow_links_retreat_and_last_resort():
    graph = build_story_graph(PASSAGES, STORY_DATA)
    assert step_allowed(graph, "Start", "Hall")
    assert step_allowed(graph, "Hall", "Vault")  # image-link
    assert not step_allowed(graph, "Start", "Victory")  # skipping ahead
    assert step_allowed(graph, "Vault", "Retreat")  # run away from any scene
    assert not step_allowed(graph, "Retreat", "Retreat")  # Retreat isn't a main scene
    assert step_allowed(graph, "Hall", "LastResort")  # fault route
    assert step_allowed(graph, "Vault", "Vault")  # a scene that links to itself


def test_scene_can_switch_off_run_away():
    passages = [dict(p) for p in PASSAGES]
    passages[2]["text"] += " <<set $meta_allowRunAway to false>>"  # Hall: an ambush
    passages[3]["text"] += " <<set $meta_allowRunAway to true>>"  # Vault: after it
    graph = build_story_graph(passages, STORY_DATA)
    assert graph["noRetreat"] == ["Hall"]
    assert not step_allowed(graph, "Hall", "Retreat")
    assert step_allowed(graph, "Vault", "Retreat")
    assert step_allowed(graph, "Start", "Retreat")  # no own value: Run away offered
    assert step_allowed(graph, "Hall", "LastResort")  # the fault route stays


# ── Sessions (live DB) ──────────────────────────────────────────────────────

_PLAYER_COLLECTIONS = (
    "characters",
    "player_characters",
    "player_vaults",
    "character_homes",
    "character_camp",
    "character_blueprints",
    "adventure_sessions",
    "adventure_log",
    "story_plays",
    "story_history",
)


async def _purge(db) -> None:
    for name in _PLAYER_COLLECTIONS:
        await db[name].delete_many({"address": ADDRESS})
    await db.player_skies.delete_one({"_id": ADDRESS})
    await db.twine_review.delete_many({"address": AUTHOR})
    await db.twine_live.delete_many({"address": AUTHOR})
    await db.twine_shelf.delete_many({"address": AUTHOR})
    await db.story_snapshots.delete_many({"storyAuthor": AUTHOR})


@pytest.fixture
async def world(mongodb_uri):
    """A live (approved) test story and two fresh characters; cleaned up after."""
    db = get_database()
    await _purge(db)
    live = {
        "_id": STORY_ID,
        "address": AUTHOR,
        "storyId": STORY_ID,
        "name": "Test Crypt",
        "storyData": STORY_DATA,
        "passages": PASSAGES,
        "metadata": {"meta_title": "Test Crypt", "meta_maxCharNum": 2, "meta_access": "free"},
        "coverImage": "crypt.png",
    }
    await db.twine_live.insert_one(live)
    await db.twine_shelf.insert_one(_shelf_entry(live))
    await add_character(ADDRESS, Character(first_name="Ada", last_name="One", slot_number=1))
    player = await add_character(ADDRESS, Character(first_name="Bo", last_name="Two", slot_number=2))
    ids = [c["id"] for c in sorted(player.characters, key=lambda c: c["firstName"])]
    try:
        yield db, ids
    finally:
        await _purge(db)


async def _char(db, character_id):
    return await db.characters.find_one({"address": ADDRESS, "id": character_id})


async def _history(db, character_id):
    """What the hero did with the test story (backend.story_history), or None."""
    return await db.story_history.find_one({"address": ADDRESS, "characterId": character_id, "storyId": STORY_ID})


async def _plays(db):
    """The test story's runs on the Library's shelf."""
    return (await db.twine_shelf.find_one({"_id": STORY_ID}))["plays"]


async def _pc_entry(db, character_id):
    pc = await db.player_characters.find_one({"address": ADDRESS})
    return next(e for e in pc["characters"] if e["characterId"] == character_id)


async def _start(ids):
    return await adventures.start_adventure(ADDRESS, AUTHOR, STORY_ID, ids)


async def test_start_links_party_both_ways(world):
    db, ids = world
    session = await _start(ids)

    assert session["status"] == "active"
    assert session["passage"] == "Start"
    assert session["title"] == "Test Crypt"
    assert [m["characterId"] for m in session["members"]] == ids
    assert session["members"][0]["lead"] is True
    assert [c["firstName"] for c in session["serverVars"]["char"]] == ["Ada", "Bo"]
    assert session["serverVars"]["lead"] == ids[0]

    pointer = {"sessionId": session["sessionId"], "storyId": STORY_ID, "title": "Test Crypt", "coverImage": "crypt.png"}
    for cid in ids:
        doc = await _char(db, cid)
        assert doc["availability"]["inAdventure"] is True
        assert doc["availability"]["adventure"] == pointer
        entry = await _pc_entry(db, cid)
        assert entry["availability"]["adventure"] == pointer
        assert "adventuring" in entry["status"] and "free" not in entry["status"]

    listed = await adventures.list_adventures(ADDRESS)
    assert [s["sessionId"] for s in listed] == [session["sessionId"]]

    # The soul slots group the party under its tale's cover.
    previews = (await get_my_character_previews(ADDRESS))["characters"]
    for entry in previews:
        cover = entry["availability"]["adventure"]["cover"]
        assert cover["thumb"].endswith("crypt.png") and STORY_ID in cover["full"] and cover["thumb"] != cover["full"]


async def test_a_tale_without_a_cover_groups_without_one(world):
    db, ids = world
    await db.twine_live.update_one({"_id": STORY_ID}, {"$set": {"coverImage": None}})
    await _start(ids[:1])
    [entry] = [e for e in (await get_my_character_previews(ADDRESS))["characters"] if e["characterId"] == ids[0]]
    assert entry["availability"]["adventure"]["coverImage"] is None
    assert entry["availability"]["adventure"]["cover"] is None


async def test_setting_out_adds_renown_to_every_member(world):
    db, ids = world
    await db.characters.update_one({"address": ADDRESS, "id": ids[1]}, {"$set": {"legend.obscurity": 3.0}})
    await _start(ids)
    ada, bo = await _char(db, ids[0]), await _char(db, ids[1])
    assert ada["legend"]["renown"] == 1 and ada["legendUpdatedAt"]
    assert bo["legend"]["obscurity"] == 2 and bo["legend"]["renown"] == 0  # one scale


async def test_a_refused_start_adds_no_renown(world):
    db, ids = world
    await _start([ids[0]])
    with pytest.raises(adventures.AdventureError):
        await _start(ids)  # Ada is already out
    assert (await _char(db, ids[1])).get("legend", {}).get("renown", 0) == 0
    assert (await _char(db, ids[0]))["legend"]["renown"] == 1  # only her own start


async def test_character_cannot_join_two_adventures(world):
    db, ids = world
    await _start([ids[0]])
    with pytest.raises(adventures.AdventureError) as err:
        await _start(ids)
    assert err.value.status_code == 409
    # The failed party left nothing behind: Bo is still free.
    assert (await _char(db, ids[1]))["availability"].get("adventure") is None
    assert len(await adventures.list_adventures(ADDRESS)) == 1


async def test_party_size_and_story_checks(world):
    _, ids = world
    with pytest.raises(adventures.AdventureError):
        await adventures.start_adventure(ADDRESS, AUTHOR, STORY_ID, [ids[0], ids[0]])
    with pytest.raises(adventures.AdventureError) as err:
        await adventures.start_adventure(ADDRESS, AUTHOR, "no-such-story", ids)
    assert err.value.status_code == 404


async def test_steps_survive_reload_and_reject_stale_or_invalid(world):
    _, ids = world
    session = await _start(ids)
    sid = session["sessionId"]

    after = await adventures.record_step(ADDRESS, sid, 0, "Start", "Hall", {"gold": 3, "char": "hacked"})
    assert after["seq"] == 1 and after["passage"] == "Hall"
    assert after["vars"] == {"gold": 3}  # server vars are never taken from the client

    # A reload (any container) sees exactly that state.
    resumed = await adventures.get_adventure(ADDRESS, sid)
    assert (resumed["seq"], resumed["passage"], resumed["vars"]) == (1, "Hall", {"gold": 3})

    # The same request again (lost reply, retry) is accepted without applying twice.
    again = await adventures.record_step(ADDRESS, sid, 0, "Start", "Hall", {"gold": 3})
    assert again["seq"] == 1

    # A second tab still on the old step is told to resync.
    with pytest.raises(adventures.StepConflict) as conflict:
        await adventures.record_step(ADDRESS, sid, 0, "Start", "Vault", {})
    assert conflict.value.view["seq"] == 1

    # Jumping to a scene that isn't linked is refused.
    with pytest.raises(adventures.AdventureError):
        await adventures.record_step(ADDRESS, sid, 1, "Hall", "Fled", {})


async def test_self_loop_steps_apply_once_each(world):
    """A scene linking to itself: passage and prevPassage stay the same, so
    only `seq` tells consecutive loop steps apart from a retried one."""
    _, ids = world
    sid = (await _start(ids))["sessionId"]
    await adventures.record_step(ADDRESS, sid, 0, "Start", "Hall", {})
    await adventures.record_step(ADDRESS, sid, 1, "Hall", "Vault", {})

    first = await adventures.record_step(ADDRESS, sid, 2, "Vault", "Vault", {"tries": 1})
    assert (first["seq"], first["passage"], first["vars"]) == (3, "Vault", {"tries": 1})

    # Retrying that same loop step is a replay, not a second loop.
    retry = await adventures.record_step(ADDRESS, sid, 2, "Vault", "Vault", {"tries": 1})
    assert retry["seq"] == 3

    # Looping again with the new seq applies.
    second = await adventures.record_step(ADDRESS, sid, 3, "Vault", "Vault", {"tries": 2})
    assert (second["seq"], second["vars"]) == (4, {"tries": 2})
    assert second["trail"][-3:] == ["Vault", "Vault", "Vault"]

    # A late duplicate of the first loop step is now stale.
    with pytest.raises(adventures.StepConflict) as conflict:
        await adventures.record_step(ADDRESS, sid, 2, "Vault", "Vault", {"tries": 1})
    assert conflict.value.view["seq"] == 4


async def test_concurrent_starts_never_share_characters(world, warm_pool):
    """Two starts with the same characters at the same moment: at most one
    adventure runs, and every character points at it (or at nothing). On
    Firestore a plain find_one_and_update let both claim the characters."""
    db, ids = world
    for _ in range(4):
        results = await asyncio.gather(_start(ids), _start(ids), return_exceptions=True)
        assert all(isinstance(r, (dict, adventures.AdventureError)) for r in results), results
        sessions = await db.adventure_sessions.find({"address": ADDRESS}).to_list(None)
        started = [r for r in results if isinstance(r, dict)]
        assert len(sessions) <= 1 and len(started) == len(sessions)
        running = sessions[0]["_id"] if sessions else None
        if running:
            assert sessions[0]["status"] == "active"
        for cid in ids:
            link = (await _char(db, cid))["availability"].get("adventure")
            assert (link or {}).get("sessionId") == running
        if running:
            await adventures.record_step(ADDRESS, running, 0, "Start", "LastResort", {})


async def test_concurrent_steps_one_applies_one_conflicts(world, warm_pool):
    """Two tabs leave the same scene for different scenes at the same moment:
    one step applies, the other is told to resync to it."""
    db, ids = world
    for _ in range(3):
        sid = (await _start(ids))["sessionId"]
        await adventures.record_step(ADDRESS, sid, 0, "Start", "Hall", {})
        results = await asyncio.gather(
            adventures.record_step(ADDRESS, sid, 1, "Hall", "Vault", {}),
            adventures.record_step(ADDRESS, sid, 1, "Hall", "Start", {}),
            return_exceptions=True,
        )
        applied = [r for r in results if isinstance(r, dict)]
        conflicts = [r for r in results if isinstance(r, adventures.StepConflict)]
        assert len(applied) == 1 and len(conflicts) == 1, results
        stored = await db.adventure_sessions.find_one({"_id": sid})
        assert (stored["seq"], stored["passage"]) == (2, applied[0]["passage"])
        assert conflicts[0].view["passage"] == stored["passage"]
        await adventures.record_step(ADDRESS, sid, 2, stored["passage"], "LastResort", {})


async def test_reaching_an_ending_logs_releases_and_counts(world):
    db, ids = world
    session = await _start(ids)
    sid = session["sessionId"]
    await adventures.record_step(ADDRESS, sid, 0, "Start", "Hall", {})
    done = await adventures.record_step(ADDRESS, sid, 1, "Hall", "Victory", {"won": True})

    assert done["status"] == "done" and done["outcome"] == "finished"
    assert await db.adventure_sessions.find_one({"_id": sid}) is None
    log = await db.adventure_log.find_one({"_id": sid})
    assert log["outcome"] == "finished"
    assert log["trail"] == ["Start", "Hall", "Victory"]

    for cid in ids:
        doc = await _char(db, cid)
        assert doc["availability"]["inAdventure"] is False
        assert doc["availability"]["adventure"] is None
        assert doc["stats"]["adventureFinished"] == 1
        history = await _history(db, cid)
        assert history["finishedAt"] == log["endedAt"]
        assert history["ending"] == {"ending": "success", "ran": False, "died": False, "at": log["endedAt"]}
        entry = await _pc_entry(db, cid)
        assert entry["availability"]["adventure"] is None
        assert "free" in entry["status"] and "adventuring" not in entry["status"]

    assert await _plays(db) == 1  # one run, however many in its party

    # Retrying the ending step after it finished is harmless.
    replay = await adventures.record_step(ADDRESS, sid, 1, "Hall", "Victory", {})
    assert replay["status"] == "done"
    assert (await _char(db, ids[0]))["stats"]["adventureFinished"] == 1
    assert await _plays(db) == 1
    assert (await adventures.get_adventure(ADDRESS, sid))["outcome"] == "finished"
    assert await adventures.list_adventures(ADDRESS) == []


async def test_a_deleted_hero_takes_its_story_history_along(world):
    db, ids = world
    await _finish((await _start([ids[0]]))["sessionId"])
    assert await _history(db, ids[0]) is not None
    await delete_character(ADDRESS, ids[0])
    assert await _history(db, ids[0]) is None


async def test_retreat_counts_as_run_away(world):
    """Choosing Retreat is running away; the Retreat story's ending is a failure
    like any other (it completes the story), but the run counts only as run
    away, never also as finished (the Stalwart/Craven bar adds them up)."""
    db, ids = world
    sid = (await _start(ids))["sessionId"]

    async def counts():
        return [(await _char(db, cid))["stats"]["adventureRunAway"] for cid in ids]

    # Counted the moment Run away is clicked, for every member.
    await adventures.record_step(ADDRESS, sid, 0, "Start", "Retreat", {})
    assert await counts() == [1, 1]
    # A retried click changes nothing. (No scene may lead back to Retreat -
    # the submit check refuses it - so the button is the only way in.)
    await adventures.record_step(ADDRESS, sid, 0, "Start", "Retreat", {})
    assert await counts() == [1, 1]

    done = await adventures.record_step(ADDRESS, sid, 1, "Retreat", "Fled", {})
    assert done["outcome"] == "finished"
    assert await counts() == [1, 1]
    for cid in ids:
        doc = await _char(db, cid)
        assert doc["stats"]["adventureFinished"] == 0
        history = await _history(db, cid)
        assert history["finishedAt"]
        # Running away is a failure, and kept as such.
        assert history["ending"]["ending"] == "failure" and history["ending"]["ran"] is True


async def test_a_cut_off_run_away_count_is_made_up_at_the_end(world):
    """If the request dies between the step onto Retreat and a member's count,
    the run's end counts that member - once."""
    db, ids = world
    sid = (await _start(ids))["sessionId"]
    await adventures.record_step(ADDRESS, sid, 0, "Start", "Retreat", {})
    # As if the count for the second member never happened.
    await db.characters.update_one(
        {"address": ADDRESS, "id": ids[1]},
        {"$unset": {"availability.adventure.ranAway": ""}, "$inc": {"stats.adventureRunAway": -1}},
    )
    await adventures.record_step(ADDRESS, sid, 1, "Retreat", "Fled", {})
    for cid in ids:
        assert (await _char(db, cid))["stats"]["adventureRunAway"] == 1


async def test_run_away_counts_even_if_the_engine_fails_after(world):
    db, ids = world
    sid = (await _start([ids[0]]))["sessionId"]
    await adventures.record_step(ADDRESS, sid, 0, "Start", "Retreat", {})
    done = await adventures.record_step(ADDRESS, sid, 1, "Retreat", "LastResort", {})
    assert done["outcome"] == "aborted"
    doc = await _char(db, ids[0])
    assert doc["stats"]["adventureRunAway"] == 1
    assert doc["stats"]["adventureFinished"] == 0
    # Not done: only the free story's Legend mark for running away is kept.
    assert "finishedAt" not in await _history(db, ids[0])
    assert await _plays(db) == 1  # a run of the story all the same


async def test_last_resort_aborts_without_counting(world):
    db, ids = world
    sid = (await _start([ids[0]]))["sessionId"]
    done = await adventures.record_step(ADDRESS, sid, 0, "Start", "LastResort", {})
    assert done["outcome"] == "aborted"
    stats = (await _char(db, ids[0]))["stats"]
    assert stats["adventureFinished"] == 0 and stats["adventureRunAway"] == 0
    assert stats.get("adventureStories", 0) == 0


async def test_adventures_counts_different_stories_stood_and_ran_every_run(world):
    """The stats tab: Stood and Ran count every run, replays too; Adventures
    (stats.adventureStories) counts the story once, whether its first run
    stood or ran."""
    db, ids = world
    await _run_away((await _start([ids[0]]))["sessionId"])
    await _finish((await _start([ids[0]]))["sessionId"])
    await _finish((await _start([ids[0]]))["sessionId"])
    stats = (await _char(db, ids[0]))["stats"]
    assert (stats["adventureStories"], stats["adventureFinished"], stats["adventureRunAway"]) == (1, 2, 1)
    assert (await _char(db, ids[1]))["stats"].get("adventureStories", 0) == 0  # not in those runs


async def test_a_story_marked_but_not_yet_counted_is_counted_by_the_recovery(world):
    """A release cut off between marking the story (story_history.firstRun)
    and the hero's write still counts it once: the mark names the run."""
    db, ids = world
    sid = (await _start([ids[0]]))["sessionId"]
    await db.adventure_sessions.update_one(
        {"_id": sid}, {"$set": {"status": "ending", "outcome": "finished", "endingPassage": "Victory"}},
    )
    assert await story_history.counts_as_new_story(db, ADDRESS, ids[0], STORY_ID, sid)
    await adventures.recover_adventures(ADDRESS)
    await adventures.recover_adventures(ADDRESS)
    stats = (await _char(db, ids[0]))["stats"]
    assert stats["adventureStories"] == 1 and stats["adventureFinished"] == 1


async def test_recovery_finishes_a_crashed_ending_once(world):
    db, ids = world
    sid = (await _start(ids))["sessionId"]
    # Simulate a request that marked the ending, released one member, then died.
    await db.adventure_sessions.update_one(
        {"_id": sid},
        {"$set": {"status": "ending", "outcome": "finished", "endingPassage": "Victory"}},
    )
    await adventures._release_character(db, ADDRESS, ids[0], sid, "finished", STORY_ID)

    await adventures.recover_adventures(ADDRESS)

    assert await db.adventure_sessions.find_one({"_id": sid}) is None
    assert await db.adventure_log.find_one({"_id": sid}) is not None
    assert await _plays(db) == 1
    for cid in ids:
        doc = await _char(db, cid)
        assert doc["availability"]["adventure"] is None
        assert doc["stats"]["adventureFinished"] == 1  # counted exactly once each
        assert doc["stats"]["adventureStories"] == 1


async def test_recovery_rolls_back_a_stuck_start(world):
    db, ids = world
    sid = (await _start(ids))["sessionId"]
    long_ago = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    await db.adventure_sessions.update_one(
        {"_id": sid}, {"$set": {"status": "starting", "startedAt": long_ago}}
    )
    await adventures.recover_adventures(ADDRESS)
    assert await db.adventure_sessions.find_one({"_id": sid}) is None
    for cid in ids:
        assert (await _char(db, cid))["availability"]["adventure"] is None


async def test_recovery_frees_characters_of_a_vanished_session(world):
    db, ids = world
    sid = (await _start([ids[0]]))["sessionId"]
    await db.adventure_sessions.delete_one({"_id": sid})
    await adventures.recover_adventures(ADDRESS)
    doc = await _char(db, ids[0])
    assert doc["availability"]["adventure"] is None
    assert doc["availability"]["inAdventure"] is False
    assert (await _pc_entry(db, ids[0]))["availability"]["adventure"] is None


async def test_delete_refuses_characters_in_a_session(world):
    _, ids = world
    await _start([ids[0]])
    with pytest.raises(ValueError):
        await delete_character(ADDRESS, ids[0])


# ── Run counter ─────────────────────────────────────────────────────────────

async def _set_access(db, access):
    await db.twine_live.update_one(
        {"_id": STORY_ID}, {"$set": {"metadata.meta_access": access}}
    )


async def _runs():
    return (await adventures.story_runs(ADDRESS, AUTHOR, STORY_ID))["remaining"]


async def _finish(sid):
    await adventures.record_step(ADDRESS, sid, 0, "Start", "Hall", {})
    return await adventures.record_step(ADDRESS, sid, 1, "Hall", "Victory", {})


async def test_free_story_has_no_counter(world):
    db, ids = world
    assert await _runs() is None
    await _finish((await _start([ids[0]]))["sessionId"])
    await _finish((await _start([ids[0]]))["sessionId"])  # again and again
    assert await db.story_plays.count_documents({"address": ADDRESS}) == 0


async def test_trial_gives_one_run_then_refuses(world):
    db, ids = world
    await _set_access(db, "trial")
    assert await _runs() == 1

    sid = (await _start([ids[0]]))["sessionId"]
    assert await _runs() == 0  # spent at start
    await _finish(sid)
    assert await _runs() == 0  # a finished run stays spent

    with pytest.raises(adventures.AdventureError) as err:
        await _start([ids[0]])
    assert err.value.status_code == 402
    assert len(await adventures.list_adventures(ADDRESS)) == 0  # nothing left behind


async def test_paid_starts_at_zero_and_purchase_adds_three(world):
    db, ids = world
    await _set_access(db, "paid")
    assert await _runs() == 0
    with pytest.raises(adventures.AdventureError) as err:
        await _start([ids[0]])
    assert err.value.status_code == 402

    assert (await adventures.grant_runs(ADDRESS, AUTHOR, STORY_ID))["remaining"] == 3
    await _finish((await _start([ids[0]]))["sessionId"])
    assert await _runs() == 2


async def test_trial_purchase_adds_to_the_free_run(world):
    db, ids = world
    await _set_access(db, "trial")
    assert (await adventures.grant_runs(ADDRESS, AUTHOR, STORY_ID))["remaining"] == 4


async def test_run_away_uses_a_run(world):
    db, ids = world
    await _set_access(db, "trial")
    sid = (await _start([ids[0]]))["sessionId"]
    await adventures.record_step(ADDRESS, sid, 0, "Start", "Retreat", {})
    done = await adventures.record_step(ADDRESS, sid, 1, "Retreat", "Fled", {})
    assert done["outcome"] == "finished"
    assert await _runs() == 0


async def test_run_away_then_last_resort_refunds_the_run_and_counts_once(world):
    """Run away is counted at the click; an engine failure after it gives the
    run back, and the run's end doesn't count the run-away a second time."""
    db, ids = world
    await _set_access(db, "trial")
    sid = (await _start([ids[0]]))["sessionId"]
    assert await _runs() == 0
    await adventures.record_step(ADDRESS, sid, 0, "Start", "Retreat", {})
    assert (await _char(db, ids[0]))["stats"]["adventureRunAway"] == 1
    done = await adventures.record_step(ADDRESS, sid, 1, "Retreat", "LastResort", {})
    assert done["outcome"] == "aborted"
    assert await _runs() == 1
    stats = (await _char(db, ids[0]))["stats"]
    assert stats["adventureRunAway"] == 1
    assert stats["adventureFinished"] == 0
    # A platform fault is no ending of the story: nothing kept.
    assert await _history(db, ids[0]) is None


# ── The run's Legend (legend-rules.json "adventure", "runs") ───────────────

async def _legend(db, character_id):
    return (await _char(db, character_id)).get("legend", {})


async def _run_away(sid):
    await adventures.record_step(ADDRESS, sid, 0, "Start", "Retreat", {})
    return await adventures.record_step(ADDRESS, sid, 1, "Retreat", "Fled", {})


async def test_paid_runs_give_renown_and_courage_every_time(world):
    db, ids = world
    await _set_access(db, "paid")
    await adventures.grant_runs(ADDRESS, AUTHOR, STORY_ID)
    await _finish((await _start([ids[0]]))["sessionId"])
    await _finish((await _start([ids[0]]))["sessionId"])
    got = await _legend(db, ids[0])
    assert got["renown"] == pytest.approx(2, abs=0.01)
    assert got["courage"] == 2
    assert "freeLegend" not in await _history(db, ids[0])


async def test_running_away_adds_cowardice_once_and_wears_courage_first(world):
    db, ids = world
    await _set_access(db, "paid")
    await adventures.grant_runs(ADDRESS, AUTHOR, STORY_ID)
    await _finish((await _start([ids[0]]))["sessionId"])
    sid = (await _start([ids[0]]))["sessionId"]
    await adventures.record_step(ADDRESS, sid, 0, "Start", "Retreat", {})
    await adventures.record_step(ADDRESS, sid, 0, "Start", "Retreat", {})  # a retried click
    await adventures.record_step(ADDRESS, sid, 1, "Retreat", "Fled", {})
    got = await _legend(db, ids[0])
    assert (got["courage"], got["cowardice"]) == (0, 0)  # one scale: back to the middle
    await _run_away((await _start([ids[0]]))["sessionId"])
    assert (await _legend(db, ids[0]))["cowardice"] == 1


async def test_a_free_story_gives_each_hero_its_points_once(world):
    db, ids = world
    for _ in range(3):
        await _finish((await _start(ids))["sessionId"])
    for cid in ids:
        doc = await _char(db, cid)
        assert doc["legend"]["renown"] == pytest.approx(1, abs=0.01)
        assert doc["legend"]["courage"] == 1
        assert set((await _history(db, cid))["freeLegend"]) == {"start", "end"}


async def test_a_free_story_run_away_spends_its_ending_point(world):
    db, ids = world
    await _run_away((await _start([ids[0]]))["sessionId"])
    await _finish((await _start([ids[0]]))["sessionId"])
    got = await _legend(db, ids[0])
    assert (got["courage"], got["cowardice"]) == (0, 1)


async def test_no_ending_point_for_the_dead_or_a_last_resort(world):
    db, ids = world
    await _set_access(db, "paid")
    await adventures.grant_runs(ADDRESS, AUTHOR, STORY_ID)
    sid = (await _start([ids[0]]))["sessionId"]
    await adventures.record_step(ADDRESS, sid, 0, "Start", "LastResort", {})
    sid = (await _start(ids))["sessionId"]
    await db.characters.update_one({"address": ADDRESS, "id": ids[1]}, {"$set": {"vitalStatus": ["dead"]}})
    await _finish(sid)
    assert (await _legend(db, ids[0]))["courage"] == 1  # only the finished run
    assert (await _legend(db, ids[1]))["courage"] == 0  # died on the way


async def test_setting_out_never_raises_renown_past_its_cap(world):
    db, ids = world
    await _set_access(db, "paid")
    await adventures.grant_runs(ADDRESS, AUTHOR, STORY_ID)
    await db.characters.update_one({"address": ADDRESS, "id": ids[0]}, {"$set": {"legend.renown": 24.5}})
    await db.characters.update_one({"address": ADDRESS, "id": ids[1]}, {"$set": {"legend.renown": 40.0}})
    await _finish((await _start(ids))["sessionId"])
    assert (await _legend(db, ids[0]))["renown"] == pytest.approx(25, abs=0.01)
    assert (await _legend(db, ids[1]))["renown"] == pytest.approx(40, abs=0.01)  # stories' Renown stays


async def test_an_ending_with_two_ways_is_the_one_the_story_set(world):
    """One ending scene whose <<if>> branches end differently: the value the story set
    (its vars) tells which; without one it can't be told."""
    db, _ = world
    adventures._cache_graph("two-ways", {"endingValues": {"End": ["success:rescued", "failure"]}})
    session = {"storyVersion": "two-ways", "endingPassage": "End"}
    assert await adventures._ending_of(db, {**session, "vars": '{"isEnding":"success:rescued"}'}) == "success"
    assert await adventures._ending_of(db, {**session, "vars": '{"isEnding":"failure"}'}) == "failure"
    assert await adventures._ending_of(db, {**session, "vars": "{}"}) is None
    assert await adventures._ending_of(db, {**session, "ranAway": True}) == "failure"


async def test_last_resort_gives_the_run_back(world):
    db, ids = world
    await _set_access(db, "trial")
    sid = (await _start([ids[0]]))["sessionId"]
    assert await _runs() == 0
    done = await adventures.record_step(ADDRESS, sid, 0, "Start", "LastResort", {})
    assert done["outcome"] == "aborted"
    assert await _runs() == 1
    # Finishing it again (a retried request) doesn't refund twice.
    await adventures.get_adventure(ADDRESS, sid)
    assert await _runs() == 1


async def test_failed_start_gives_the_run_back(world):
    db, ids = world
    await _set_access(db, "trial")
    sid = (await _start([ids[0]]))["sessionId"]
    long_ago = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    await db.adventure_sessions.update_one(
        {"_id": sid}, {"$set": {"status": "starting", "startedAt": long_ago}}
    )
    await adventures.recover_adventures(ADDRESS)  # rolls the stuck start back
    assert await _runs() == 1
    await adventures.recover_adventures(ADDRESS)
    assert await _runs() == 1  # refunded once only
