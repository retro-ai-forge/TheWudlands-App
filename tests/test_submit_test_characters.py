"""Submitting a story keeps its test party as a field of its own
(submit_twine_story_for_review in backend/routes/reviews.py).

- The TestCharacters scene is checked like real characters
  (backend/test_characters.py), never stored as a scene, and stored with the
  submission as `testCharacters`, normalised, for test runs - and as
  `testCharactersScene`, just as it was written (text, tags, place, size).
- A party with problems refuses the submit.
- A reviewer loading the submission gets the scene back as it was written.
- The submission keeps only the storyData fields the platform knows.
- The editor's submit bar and the Library's cards learn only whether there is
  a test party (a stored scene), for their Play on server link
  (get_own_submission, the list), and the bar whether the author may still
  play it: in the 7 days of grace, or as a reviewer.

These tests use the real database (MONGODB_URI). Cloud storage is replaced by
recorded calls.
"""

import json
from datetime import datetime, timedelta, timezone

import pytest

from backend import twine_images
from backend.routes.reviews import (
    get_own_submission,
    get_twine_review_story,
    list_twine_reviews,
    submit_twine_story_for_review,
)
from backend.db import get_database
from tests.test_twine_syntax import _TEST_PARTY, VALID_INIT, _p, _story

AUTHOR = "5TestSubmitPartyAuthor"
REVIEWER = "5TestSubmitPartyReviewer"
STORY = "test-submit-party-story"

# The party as a writer may lay it out: their own line breaks, only the values given.
_WRITTEN_PARTY = json.dumps(json.loads(_TEST_PARTY), indent=2)
# Where they put the scene, Tall, and a tag of theirs.
_SCENE_BOX = {"tags": ["party"], "left": 25, "top": 475, "width": 100, "height": 200}


async def _purge(db):
    for name in ("twine_review", "twine_stories"):
        await db[name].delete_many({"address": AUTHOR})
    await db.roles.delete_many({"address": {"$in": [AUTHOR, REVIEWER]}})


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
    await database.roles.insert_one({"address": REVIEWER, "roles": ["reviewer"]})
    try:
        yield database
    finally:
        await _purge(database)


async def _working_copy(db, party_text: str = _WRITTEN_PARTY, **story_data):
    story = _story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", "Welcome [[End]]"),
        _p("2", "End", "The end. <<set $isEnding to 'success'>>"),
        _p("3", "LastResort", "The tunnel collapses. <<set $isEnding to 'lastresort'>>"),
        {**_p("9", "TestCharacters", party_text), **_SCENE_BOX},
    ])
    await db.twine_stories.insert_one({
        "address": AUTHOR, "storyId": STORY, "name": "Party Tale", "ifid": "IFID-P",
        "storyData": {**story["storyData"], **story_data}, "passages": story["passages"],
    })


async def test_the_test_party_is_stored_as_its_own_field(db, storage):
    await _working_copy(db, formatUrl="https://example.org/format.js")

    result = await submit_twine_story_for_review(STORY, address=AUTHOR)

    assert result["ok"] is True, result
    entry = await db.twine_review.find_one({"address": AUTHOR, "storyId": STORY})
    assert all(p["name"] != "TestCharacters" for p in entry["passages"])
    party = entry["testCharacters"]
    assert [c["name"] for c in party] == ["Grimjaw Ironfoot"]
    # Normalised: every Legend value present, 0 when left out.
    assert party[0]["mercy"] == 0 and party[0]["might"] == 18
    # Only the storyData fields the platform knows, plus the owner's wallet.
    assert "formatUrl" not in entry["storyData"]
    assert entry["storyData"]["wallet"] == AUTHOR
    # The author's working copy keeps what the editor sent.
    working = await db.twine_stories.find_one({"address": AUTHOR, "storyId": STORY})
    assert working["storyData"]["formatUrl"] == "https://example.org/format.js"

    # The scene itself as it was written, for a reviewer's copy: line breaks,
    # only the values given, its tags, place and size.
    assert entry["testCharactersScene"] == {"text": _WRITTEN_PARTY, **_SCENE_BOX}
    assert "\n" in entry["testCharactersScene"]["text"]

    # A reviewer opening the submission gets the scene back, not the party.
    story = await get_twine_review_story(AUTHOR, STORY, address=REVIEWER)
    assert story["testCharactersScene"] == entry["testCharactersScene"]
    assert "testCharacters" not in story

    # Play on server: the editor's submit bar and the Library's card know
    # there is a test party, and nothing more of it; in its 7 days of grace
    # its author may play it.
    assert result["owner"] == AUTHOR and result["hasTestParty"] is True
    # The bar counts down to the end of the 7 days, as the submit's answer says.
    grace_ends = (datetime.fromisoformat(entry["lastUpdate"]) + timedelta(days=7)).isoformat()
    assert result["graceEnds"] == grace_ends and grace_ends.endswith("+00:00")
    assert await get_own_submission(STORY, address=AUTHOR) == {
        "owner": AUTHOR, "storyId": STORY, "submitted": True, "hasTestParty": True,
        "graceOver": False, "graceEnds": grace_ends, "mayTest": True, "reviewChanges": None, "live": False,
    }
    listed = next(d for d in await list_twine_reviews() if d["address"] == AUTHOR and d["storyId"] == STORY)
    assert listed["hasTestParty"] is True
    assert "testCharacters" not in listed and "testCharactersScene" not in listed


async def test_a_story_without_a_test_party_has_none(db, storage):
    await _working_copy(db)
    await db.twine_stories.update_one(
        {"address": AUTHOR, "storyId": STORY}, {"$pull": {"passages": {"name": "TestCharacters"}}}
    )

    result = await submit_twine_story_for_review(STORY, address=AUTHOR)

    assert result["ok"] is True, result
    entry = await db.twine_review.find_one({"address": AUTHOR, "storyId": STORY})
    assert entry["testCharacters"] is None and entry["testCharactersScene"] is None
    assert result["hasTestParty"] is False
    # A review copy gets none either: nothing is added by default.
    story = await get_twine_review_story(AUTHOR, STORY, address=REVIEWER)
    assert story["testCharactersScene"] is None
    assert (await get_own_submission(STORY, address=AUTHOR))["hasTestParty"] is False
    listed = next(d for d in await list_twine_reviews() if d["address"] == AUTHOR and d["storyId"] == STORY)
    assert listed["hasTestParty"] is False


async def test_a_story_not_waiting_for_review_is_not_submitted(db, storage):
    await _working_copy(db)
    assert await get_own_submission(STORY, address=AUTHOR) == {
        "owner": AUTHOR, "storyId": STORY, "submitted": False, "hasTestParty": False,
        "graceOver": False, "graceEnds": None, "mayTest": False, "reviewChanges": None, "live": False,
    }
    await submit_twine_story_for_review(STORY, address=AUTHOR)
    await db.twine_review.update_one({"address": AUTHOR, "storyId": STORY}, {"$set": {"status": "approved"}})
    assert (await get_own_submission(STORY, address=AUTHOR))["submitted"] is False


async def test_a_party_without_its_scene_is_no_test_party(db, storage):
    # As stored before the scene was kept: no Play on server until a reviewer
    # adds the scene with Save review.
    await _working_copy(db)
    await submit_twine_story_for_review(STORY, address=AUTHOR)
    await db.twine_review.update_one(
        {"address": AUTHOR, "storyId": STORY}, {"$unset": {"testCharactersScene": ""}}
    )

    assert (await get_own_submission(STORY, address=AUTHOR))["hasTestParty"] is False
    listed = next(d for d in await list_twine_reviews() if d["address"] == AUTHOR and d["storyId"] == STORY)
    assert listed["hasTestParty"] is False


async def test_after_the_7_days_only_reviewers_play_it(db, storage):
    await _working_copy(db)
    await submit_twine_story_for_review(STORY, address=AUTHOR)
    submitted = datetime.now(timezone.utc) - timedelta(days=8)
    await db.twine_review.update_one(
        {"address": AUTHOR, "storyId": STORY},
        {"$set": {"lastUpdate": submitted.isoformat()}},
    )

    mine = await get_own_submission(STORY, address=AUTHOR)
    assert (mine["hasTestParty"], mine["graceOver"], mine["mayTest"]) == (True, True, False)
    assert mine["graceEnds"] == (submitted + timedelta(days=7)).isoformat()
    # An author who reviews too still may.
    await db.roles.insert_one({"address": AUTHOR, "roles": ["reviewer"]})
    assert (await get_own_submission(STORY, address=AUTHOR))["mayTest"] is True


async def test_a_test_party_with_problems_refuses_the_submit(db, storage):
    party = json.loads(_TEST_PARTY)
    party[0]["might"] = 0
    await _working_copy(db, json.dumps(party))

    result = await submit_twine_story_for_review(STORY, address=AUTHOR)

    assert result["ok"] is False
    assert any(e.startswith("TestCharacters, character 1 (Grimjaw): might") for e in result["errors"])
    assert await db.twine_review.find_one({"address": AUTHOR, "storyId": STORY}) is None
    assert storage == []
