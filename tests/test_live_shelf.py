"""
The Library's shelf of live stories (GET /api/auth/twine-live, list_live_stories):
public, so it must send only public fields. Its entries (twine_shelf) are made
from the live copy on Approve (_shelf_entry); adventures count their runs
(tests/test_adventures.py). Runs against the real database configured via
MONGODB_URI with a made-up live story that is removed again.
"""

import secrets

import pytest

from backend.routes.reviews import _shelf_entry, list_live_stories
from backend.db import get_database


@pytest.fixture
async def live_story(mongodb_uri):
    db = get_database()
    story_id = f"test-shelf-{secrets.token_hex(6)}"
    live = {
        "_id": story_id,
        "address": "1TestShelfAuthor",
        "storyId": story_id,
        "name": "A Shelf Test",
        "metadata": {"meta_title": "A Shelf Test", "meta_author": "Tester", "meta_access": "trial"},
        "sceneCount": 12,
        "tags": ["horror", "mystery"],
        "coverImage": "cover.png",
        "passages": [{"name": "Start", "text": "secret text of the story"}],
        "storyData": {"format": "SugarCube"},
        "privateMeta": {"email": "author@example.com", "realName": "Real Name"},
        "testCharacters": [{"name": "Test"}],
        "approvedAt": "2026-11-30T10:00:00+00:00",
        "approvedBy": "1Reviewer",
    }
    await db.twine_live.insert_one(live)
    await db.twine_shelf.insert_one(_shelf_entry(live))
    yield story_id
    await db.twine_live.delete_one({"_id": story_id})
    await db.twine_shelf.delete_one({"_id": story_id})


def _find(stories, story_id):
    return next(s for s in stories if s["storyId"] == story_id)


@pytest.mark.asyncio
async def test_the_shelf_lists_a_live_story_with_public_fields_only(live_story):
    story = _find(await list_live_stories(), live_story)

    assert story["metadata"]["meta_title"] == "A Shelf Test"
    assert story["tags"] == ["horror", "mystery"]
    assert story["sceneCount"] == 12
    assert story["approvedAt"].startswith("2026-11-30")
    # Never the story's text, the author's private details, test characters or who approved it.
    for private in ("passages", "privateMeta", "testCharacters", "approvedBy", "storyData", "_id"):
        assert private not in story


@pytest.mark.asyncio
async def test_a_new_story_has_no_runs_and_points_at_the_served_cover(live_story):
    story = _find(await list_live_stories(), live_story)

    assert story["plays"] == 0
    assert story["cover"]["full"].endswith(f"/twine-images/served/{live_story}/cover.png")
    assert story["cover"]["thumb"].endswith(f"/twine-images/served/{live_story}/thumbs/cover.png")


@pytest.mark.asyncio
async def test_a_story_without_a_cover_has_none(live_story):
    await get_database().twine_shelf.update_one({"_id": live_story}, {"$unset": {"coverImage": ""}})
    story = _find(await list_live_stories(), live_story)
    assert story["cover"] is None
