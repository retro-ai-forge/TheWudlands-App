"""Practice stories: `<<set $meta_quest to true>>` in StoryInit (backend/submission.py
_is_quest; docs/QUEST-AGENDA.md decision 4, built 2026-12-11).

- The value is true or false, nothing else; missing = false.
- A practice story is never its author's one free story, and doesn't block one.
- Approve refuses it - also a real story whose author forgot the mark.
- It never reaches the reviewers: once its 7 days of grace are over, reading
  the review list deletes it with its review-stage images. Until then the list
  sends `quest`, which the Library draws as "Quest" across the cover.

These tests use the real database (MONGODB_URI) and record image calls only.
"""

import pytest
from fastapi import HTTPException

from backend import twine_images
from backend.submission import (
    _check_twine_syntax,
    _other_free_story,
    _snapshot_fields,
    _story_store_problems,
)
from backend.routes.reviews import approve_twine_review, list_twine_reviews
from backend.db import get_database
from tests.test_story_approval import _ago, _valid_story
from tests.test_twine_syntax import VALID_INIT, _p, _story

AUTHOR = "5TestQuestStoryAuthor"
REVIEWER = "5TestQuestStoryReviewer"


async def _purge(db):
    await db.twine_review.delete_many({"address": AUTHOR})
    await db.twine_live.delete_many({"address": AUTHOR})
    await db.twine_shelf.delete_many({"address": AUTHOR})
    await db.roles.delete_many({"address": REVIEWER})


@pytest.fixture
def storage(monkeypatch):
    calls = []
    monkeypatch.setattr(twine_images, "copy_stage", lambda *args: calls.append(("copy", *args)) or 0)
    monkeypatch.setattr(twine_images, "delete_stage", lambda *args: calls.append(("delete", *args)) or 0)
    monkeypatch.setattr(twine_images, "list_images", lambda *args: [{"filename": "cover.webp"}])
    return calls


@pytest.fixture
async def db(mongodb_uri, storage):
    database = get_database()
    await _purge(database)
    await database.roles.insert_one({"address": REVIEWER, "roles": ["reviewer"]})
    try:
        yield database
    finally:
        await _purge(database)


def _passages(quest: str = "", access: str = "free") -> list:
    init = VALID_INIT.replace("'paid'", f"'{access}'") + quest
    return _story([
        _p("p1", "Start", "Hello [[End]]"),
        _p("p2", "End", "The end. <<set $isEnding to 'success'>>"),
        _p("p0", "StoryInit", init),
        _p("p3", "LastResort", "The tunnel collapses. <<set $isEnding to 'lastresort'>>"),
    ], start="p1")["passages"]


async def _entry(db, story_id: str, days_ago: float, quest: bool, access: str = "free"):
    stamp = _ago(days_ago)
    await db.twine_review.insert_one({
        "address": AUTHOR, "storyId": story_id, "name": story_id, "ifid": f"IFID-{story_id}",
        "status": "submitted", "lastUpdate": stamp, "submittedAt": stamp,
        **_valid_story("Hello [[End]]"),
        "metadata": {"meta_title": story_id, "meta_access": access}, "quest": quest,
    })


def test_the_value_is_true_or_false():
    def errors(line):
        doc = {"name": "Practice", "storyData": _story([])["storyData"], "passages": _passages(line)}
        return [e for e in _check_twine_syntax(doc)["errors"] if "meta_quest" in e]

    assert "'paid'" in VALID_INIT  # the helper swaps the access in it
    assert errors("") == []
    assert errors("<<set $meta_quest to true>>") == []
    assert errors("<<set $meta_quest to false>>") == []
    assert "practice story" in errors('<<set $meta_quest to "yes">>')[0]
    assert errors("<<set $meta_quest to 1>>")


def test_the_entry_keeps_whether_it_is_practice():
    doc = {"name": "Practice", "storyData": {}}
    assert _snapshot_fields(doc, _passages("<<set $meta_quest to true>>"))["quest"] is True
    assert _snapshot_fields(doc, _passages("<<set $meta_quest to false>>"))["quest"] is False
    assert _snapshot_fields(doc, _passages())["quest"] is False


async def test_a_practice_story_is_never_the_free_story(db):
    await _entry(db, "practice", 1, quest=True)
    assert await _other_free_story(db, AUTHOR, "real") is None  # the real free story may come

    await _entry(db, "real", 1, quest=False)
    practice = _passages("<<set $meta_quest to true>>")
    assert await _story_store_problems(db, AUTHOR, "practice-2", practice, "create") == []
    refused = await _story_store_problems(db, AUTHOR, "real-2", _passages(), "create")
    assert "already have a free story ('real')" in refused[0]


async def test_approve_refuses_a_practice_story(db, storage):
    await _entry(db, "practice", 8, quest=True)
    await db.twine_review.update_one(
        {"address": AUTHOR, "storyId": "practice"},
        {"$set": {"passages": _passages("<<set $meta_quest to true>>")}},
    )
    with pytest.raises(HTTPException) as refused:
        await approve_twine_review(AUTHOR, "practice", address=REVIEWER)
    assert refused.value.status_code == 409 and "practice story" in refused.value.detail
    assert await db.twine_live.find_one({"_id": "practice"}) is None


async def test_the_list_sweeps_practice_stories_after_their_seven_days(db, storage):
    await _entry(db, "old-practice", 8, quest=True)
    await _entry(db, "new-practice", 2, quest=True)
    await _entry(db, "old-real", 8, quest=False, access="paid")

    listed = {d["storyId"]: d for d in await list_twine_reviews() if d["address"] == AUTHOR}

    assert set(listed) == {"new-practice", "old-real"}
    assert listed["new-practice"]["quest"] is True and listed["old-real"]["quest"] is False
    assert await db.twine_review.find_one({"address": AUTHOR, "storyId": "old-practice"}) is None
    assert ("delete", AUTHOR, twine_images.STAGE_REVIEW, "old-practice") in storage
