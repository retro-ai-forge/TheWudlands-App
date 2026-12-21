"""The clean-up of test runs (backend/test_runs.py cleanup_test_runs,
scripts/cleanup_test_runs.py).

- A run nobody touched for 7 days goes, ended or not; a younger one stays.
- A story copy goes when no test run plays it, also one from before copies
  listed their runs; a copy still played stays.
- Copies of live stories and the test log are never touched.
- Without apply nothing is written, and what changed since the list stays.

Runs against the real database (MONGODB_URI), limited to its own author. No
engine needed: the runs are written by hand.
"""

from datetime import datetime, timedelta, timezone

import pytest

from backend import test_runs
from backend.db import get_database

AUTHOR = "5TestCleanupRunsAuthor"
REVIEWER = "5TestCleanupRunsReviewer"
STORY = "test-cleanup-runs"
OLD, NEW, BARE = (f"test:{AUTHOR}:{STORY}:{name}" for name in ("old", "new", "bare"))
LIVE = f"{AUTHOR}:{STORY}:live"


def _ago(days: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


def _run_id(tester: str) -> str:
    return f"{tester}:{AUTHOR}:{STORY}"


async def _run(db, tester: str, copy: str, days: float, status: str = "active"):
    await db.test_runs.insert_one({
        "_id": _run_id(tester), "tester": tester, "owner": AUTHOR, "storyId": STORY, "snapshotId": copy,
        "status": status, "seq": 1, "token": "t", "updatedAt": _ago(days),
    })


async def _copy(db, copy: str, *testers: str, listed: bool = True):
    runs = {"runs": [_run_id(t) for t in testers]} if listed else {}
    await db.story_snapshots.insert_one(
        {"_id": copy, "storyAuthor": AUTHOR, "storyId": STORY, "name": "Cleanup Tale", "createdAt": _ago(9), **runs}
    )


@pytest.fixture
async def db(mongodb_uri):
    database = get_database()

    async def purge():
        await database.test_runs.delete_many({"owner": AUTHOR})
        await database.test_break_log.delete_many({"owner": AUTHOR})
        await database.story_snapshots.delete_many({"storyAuthor": AUTHOR})

    await purge()
    try:
        yield database
    finally:
        await purge()


async def _left(db):
    runs = {doc["tester"] async for doc in db.test_runs.find({"owner": AUTHOR})}
    copies = {doc["_id"]: doc.get("runs") async for doc in db.story_snapshots.find({"storyAuthor": AUTHOR})}
    return runs, copies


def _actions(found: dict) -> tuple:
    return {r["tester"]: r["action"] for r in found["runs"]}, {c["_id"]: c["action"] for c in found["copies"]}


async def test_untouched_runs_and_unplayed_copies_go(db):
    await _run(db, AUTHOR, OLD, days=8)
    await _run(db, REVIEWER, NEW, days=6, status="ended")
    await _copy(db, OLD, AUTHOR)
    await _copy(db, NEW, REVIEWER)
    await _copy(db, BARE, listed=False)  # made before copies listed their runs
    await _copy(db, LIVE, listed=False)  # an adventure's
    await db.test_break_log.insert_one({"_id": "test-cleanup-runs-note", "owner": AUTHOR, "storyId": STORY})
    before = await _left(db)

    plan = await test_runs.cleanup_test_runs(False, owner=AUTHOR)
    assert _actions(plan) == (
        {AUTHOR: "delete", REVIEWER: "keep"}, {OLD: "delete", NEW: "keep", BARE: "delete"})
    assert await _left(db) == before

    done = await test_runs.cleanup_test_runs(True, owner=AUTHOR)
    assert _actions(done) == (
        {AUTHOR: "deleted", REVIEWER: "keep"}, {OLD: "deleted", NEW: "keep", BARE: "deleted"})
    assert await _left(db) == ({REVIEWER}, {NEW: [_run_id(REVIEWER)], LIVE: None})
    assert await db.test_break_log.find_one({"_id": "test-cleanup-runs-note"})


async def test_a_copy_stays_while_another_run_plays_it(db):
    await _run(db, AUTHOR, OLD, days=30, status="ended")
    await _run(db, REVIEWER, OLD, days=0)
    await _copy(db, OLD, AUTHOR, REVIEWER)

    assert _actions(await test_runs.cleanup_test_runs(True, owner=AUTHOR)) == (
        {AUTHOR: "deleted", REVIEWER: "keep"}, {OLD: "keep"})
    # The deleted run is off its list, so End takes the copy with the last one.
    assert await _left(db) == ({REVIEWER}, {OLD: [_run_id(REVIEWER)]})


async def test_what_changed_since_the_list_stays(db, monkeypatch):
    await _run(db, AUTHOR, OLD, days=8)
    await _copy(db, OLD, AUTHOR)
    await _copy(db, NEW)
    delete_untouched = test_runs._delete_untouched

    async def meanwhile(run_id):
        # The tester comes back, and a reviewer begins on the unplayed copy.
        await db.test_runs.update_one({"_id": run_id}, {"$set": {"updatedAt": _ago(0)}})
        await _run(db, REVIEWER, NEW, days=0)
        return await delete_untouched(run_id)

    monkeypatch.setattr(test_runs, "_delete_untouched", meanwhile)
    assert _actions(await test_runs.cleanup_test_runs(True, owner=AUTHOR)) == (
        {AUTHOR: "changed"}, {OLD: "keep", NEW: "changed"})
    runs, copies = await _left(db)
    assert runs == {AUTHOR, REVIEWER} and set(copies) == {OLD, NEW}
