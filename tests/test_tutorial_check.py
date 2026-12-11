"""The tutorial's "Tutorial check" (check_twine_story in backend/routes/tutorials.py):
the submit check on the saved working copy, storing nothing.

- A story that would pass a submit passes; one with an error is refused with
  the submit's error lines.
- Nothing is written: no review entry, no image copy, no wallet stamp.
- A key account without a wallet may check (it can't submit).
- A story already in review may be checked again, and the one-free-story
  rule (the account's, not the story's) doesn't apply.
- A missing image is an error, as on submit.

These tests use the real database (MONGODB_URI). Cloud storage is replaced by
recorded calls.
"""

import pytest
from fastapi import HTTPException

from backend import key_accounts, twine_images
from backend.routes.tutorials import check_twine_story
from backend.db import get_database
from tests.test_twine_syntax import VALID_INIT, _p, _story

AUTHOR = "5TestTutorialCheckAuthor"
STORY = "test-tutorial-check-story"


async def _purge(db):
    for name in ("twine_review", "twine_stories"):
        await db[name].delete_many({"address": AUTHOR})


@pytest.fixture
def storage(monkeypatch):
    calls = []
    monkeypatch.setattr(twine_images, "list_images", lambda *args: [{"filename": "cover.webp"}])
    monkeypatch.setattr(twine_images, "copy_stage", lambda *args: calls.append(("copy", *args)) or 0)
    return calls


@pytest.fixture
async def db(mongodb_uri, storage):
    database = get_database()
    await _purge(database)
    try:
        yield database
    finally:
        await _purge(database)


async def _working_copy(db, start_text: str = "Welcome [[End]]", init: str = VALID_INIT):
    story = _story([
        _p("0", "StoryInit", init),
        _p("1", "Start", start_text),
        _p("2", "End", "The end. <<set $isEnding to 'success'>>"),
        _p("3", "LastResort", "The tunnel collapses. <<set $isEnding to 'lastresort'>>"),
    ])
    await db.twine_stories.insert_one({
        "address": AUTHOR, "storyId": STORY, "name": "Check Tale", "ifid": "IFID-C",
        "storyData": story["storyData"], "passages": story["passages"],
    })


async def test_a_good_story_passes_and_nothing_is_stored(db, storage):
    await _working_copy(db)

    result = await check_twine_story(STORY, address=AUTHOR)

    assert result["ok"] is True, result
    assert result["status"] == "passed" and result["errors"] == []
    assert await db.twine_review.find_one({"address": AUTHOR}) is None
    assert storage == []
    doc = await db.twine_stories.find_one({"address": AUTHOR, "storyId": STORY})
    assert "wallet" not in doc["storyData"]


async def test_an_error_is_reported_as_on_submit(db):
    await _working_copy(db, "Welcome <<script>>alert(1)<</script>> [[End]]")

    result = await check_twine_story(STORY, address=AUTHOR)

    assert result["ok"] is False and result["status"] == "rejected"
    assert result["errors"]


async def test_a_missing_image_is_an_error(db):
    await _working_copy(db, "Welcome [img[nothere.webp]] [[End]]")

    result = await check_twine_story(STORY, address=AUTHOR)

    assert result["ok"] is False
    assert any("nothere.webp" in e for e in result["errors"])


async def test_a_key_account_without_a_wallet_may_check(db, monkeypatch):
    async def no_wallet(address):
        return True
    monkeypatch.setattr(key_accounts, "has_no_wallet", no_wallet)
    await _working_copy(db)

    assert (await check_twine_story(STORY, address=AUTHOR))["ok"] is True


async def test_a_story_in_review_may_be_checked_and_the_free_story_rule_is_skipped(db):
    free_init = VALID_INIT.replace("'paid'", "'free'")
    assert free_init != VALID_INIT
    await _working_copy(db, init=free_init)
    # Another free story of the same author waits in review, and this one too.
    await db.twine_review.insert_many([
        {"address": AUTHOR, "storyId": "other-free", "status": "submitted",
         "metadata": {"meta_access": "free", "meta_title": "Other"}},
        {"address": AUTHOR, "storyId": STORY, "status": "submitted"},
    ])

    assert (await check_twine_story(STORY, address=AUTHOR))["ok"] is True


async def test_an_unsaved_story_is_not_found(db):
    with pytest.raises(HTTPException) as err:
        await check_twine_story("no-such-story", address=AUTHOR)
    assert err.value.status_code == 404
