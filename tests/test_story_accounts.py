"""A story belongs to one account (backend/routes/stories.py, 2026-12-21).

The editor keeps every story of a browser, whoever wrote it, and used to save
them all for whichever account was logged in: the same story under several
accounts, and its pictures in the folder of whichever came first.

- A story another account has - as a working copy, a submission or a live
  story - isn't saved for the caller; their own stories save as ever, also one
  two accounts already have.
- Pictures always go to the caller's own folder, never to another account's.
- The editor names the account whose stories it shows: with another one logged
  in meanwhile, nothing is read or written (412).
- `whose` sorts the stories of a browser that don't say whose they are.

These tests use the real database (MONGODB_URI); cloud storage is replaced by
recorded calls.
"""

import io

import pytest
from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers

from backend import twine_images
from backend.db import get_database
from backend.routes import ROUTERS, deps
from backend.routes.stories import (
    TwineStoryPayload, WhoseStoriesRequest, delete_twine_story_image, list_twine_story_images,
    upload_twine_story_image, upsert_twine_story, whose_twine_stories,
)

FIRST = "5TestStoryAccountsFirst"
SECOND = "5TestStoryAccountsSecond"
ADMIN = "5TestStoryAccountsAdmin"
STORY = "test-story-accounts"
PEOPLE = {"address": {"$in": [FIRST, SECOND, ADMIN]}}


@pytest.fixture
def storage(monkeypatch):
    calls = []
    monkeypatch.setattr(twine_images, "list_images", lambda *args: calls.append(("list", *args)) or [])
    monkeypatch.setattr(twine_images, "upload_image", lambda *args, **kw: calls.append(("upload", *args[:4])))
    monkeypatch.setattr(twine_images, "delete_image", lambda *args: calls.append(("delete", *args)) or True)
    return calls


@pytest.fixture
async def db(mongodb_uri, storage):
    database = get_database()

    async def purge():
        for name in ("twine_stories", "twine_review", "twine_live", "roles"):
            await database[name].delete_many(PEOPLE)

    await purge()
    await database.roles.insert_one({"address": ADMIN, "roles": ["admin"]})
    try:
        yield database
    finally:
        await purge()


async def _save(address, name="A Tale", story_id=STORY):
    return await upsert_twine_story(
        story_id, TwineStoryPayload(storyId=story_id, name=name, lastUpdate="2026-12-21"), address=address)


async def _names(db, story_id=STORY):
    return {doc["address"]: doc["name"] async for doc in db.twine_stories.find({"storyId": story_id})}


async def test_a_story_is_saved_for_its_own_account_only(db):
    await _save(FIRST)
    for other in (SECOND, ADMIN):
        with pytest.raises(HTTPException) as refused:
            await _save(other, "Taken")
        assert refused.value.status_code == 409
    # The author saves on: a change, and the same again.
    await _save(FIRST, "A Better Tale")
    assert (await _save(FIRST, "A Better Tale"))["ok"] is True
    assert await _names(db) == {FIRST: "A Better Tale"}


@pytest.mark.parametrize("where", ["twine_review", "twine_live"])
async def test_a_submission_and_a_live_story_keep_it_too(db, where):
    # Its author deleted the working copy; the story is still theirs.
    await db[where].insert_one({"_id": STORY, "address": FIRST, "storyId": STORY, "status": "submitted"})
    with pytest.raises(HTTPException) as refused:
        await _save(SECOND)
    assert refused.value.status_code == 409
    assert (await _save(FIRST))["ok"] is True


async def test_a_story_two_accounts_have_already_saves_for_both(db):
    for address in (FIRST, SECOND):
        await db.twine_stories.insert_one({"address": address, "storyId": STORY, "name": "Shared"})
    await _save(SECOND, "Second's")
    assert await _names(db) == {FIRST: "Shared", SECOND: "Second's"}


def _picture():
    return UploadFile(io.BytesIO(b"webp"), filename="gate.webp", headers=Headers({"content-type": "image/webp"}))


async def test_pictures_go_to_the_callers_own_folder(db, storage):
    # Both have it, the other account's first: its folder was used before.
    for address in (FIRST, SECOND):
        await db.twine_stories.insert_one({"address": address, "storyId": STORY, "name": "Shared"})
    await list_twine_story_images(STORY, address=SECOND)
    await upload_twine_story_image(STORY, file=_picture(), thumb=None, filename=None, address=SECOND)
    await delete_twine_story_image(STORY, "gate.webp", address=SECOND)
    create = twine_images.STAGE_CREATE
    assert storage == [
        ("list", SECOND, create, STORY),
        ("upload", SECOND, create, STORY, "gate.webp"),
        ("delete", SECOND, create, STORY, "gate.webp"),
    ]


async def test_nobody_touches_the_pictures_of_anothers_story(db, storage):
    await _save(FIRST)
    for other in (SECOND, ADMIN):
        for request in (
            list_twine_story_images(STORY, address=other),
            upload_twine_story_image(STORY, file=_picture(), thumb=None, filename=None, address=other),
            delete_twine_story_image(STORY, "gate.webp", address=other),
        ):
            with pytest.raises(HTTPException) as refused:
                await request
            assert refused.value.status_code == 403
    assert storage == []


async def test_whose_sorts_the_stories_of_a_browser(db):
    ids = [f"{STORY}-{n}" for n in range(70)]  # more than one query holds
    await _save(FIRST, story_id=ids[0])
    await _save(SECOND, story_id=ids[40])
    await db.twine_live.insert_one({"_id": ids[69], "address": FIRST, "storyId": ids[69]})
    # Both have this one: it stays with either.
    for address in (FIRST, SECOND):
        await db.twine_stories.insert_one({"address": address, "storyId": ids[50], "name": "Shared"})
    assert await whose_twine_stories(WhoseStoriesRequest(ids=ids), address=SECOND) == {
        "mine": sorted([ids[40], ids[50]]), "others": sorted([ids[0], ids[69]])}
    assert await whose_twine_stories(WhoseStoriesRequest(ids=[]), address=SECOND) == {"mine": [], "others": []}


async def test_the_editor_names_the_account_it_shows():
    assert await deps.get_editor_address(address=FIRST, expected=FIRST) == FIRST
    assert await deps.get_editor_address(address=FIRST, expected=None) == FIRST
    with pytest.raises(HTTPException) as refused:
        await deps.get_editor_address(address=SECOND, expected=FIRST)
    assert refused.value.status_code == 412


def test_every_route_for_own_stories_checks_the_account():
    own = [route for router in ROUTERS for route in router.routes if "/me/twine-stories" in route.path]
    assert len(own) > 10
    assert [f"{sorted(route.methods)} {route.path}" for route in own
            if deps.get_editor_address not in [d.call for d in route.dependant.dependencies]] == []
