"""A reviewer saving edits to a submission (save_twine_review in
backend/routes/reviews.py, the editor's "Save review").

- Only a reviewer, and only while the story waits for review, its author's 7
  days included (what that means for the author: test_story_version.py).
- Another reviewer's change since the copy was opened is never replaced
  unasked.
- The edit passes the same checks as a submit; its images must already be in
  the frozen review stage.
- The submission stays the author's (id, name, IFID, owner wallet, the 7-day
  anchor), and every save is recorded with the reviewer and the time.
- The test party is saved checked, and its TestCharacters scene just as the
  reviewer left it, for the next review copy.
- Approving afterwards publishes the edited version.
- A reviewer adds, replaces and deletes the submission's pictures: stored under
  the author's wallet and story id, recorded like a save; the author's own
  folder never changes with them. One a scene shows can't be deleted, and no
  story goes live without a picture it shows.

These tests use the real database (MONGODB_URI). Cloud storage is replaced by
recorded calls.
"""

import json
from datetime import datetime, timedelta, timezone
from io import BytesIO

import pytest
from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers

from backend import twine_images
from backend.routes.reviews import (
    ReviewSavePayload, approve_twine_review, get_twine_review_story, delete_review_image, list_review_images, save_twine_review, upload_review_image,
)
from backend.db import get_database
from tests.test_twine_syntax import _TEST_PARTY, VALID_INIT, _p, _story

AUTHOR = "5TestReviewEditAuthor"
REVIEWER = "5TestReviewEditReviewer"
REVIEWER_2 = "5TestReviewEditReviewer2"
PLAYER = "5TestReviewEditPlayer"
STORY = "test-review-edit-story"
# The reviewer's TestCharacters scene: their own line breaks, place and size.
_REVIEWER_PARTY = json.dumps(json.loads(_TEST_PARTY), indent=1)
_REVIEWER_BOX = {"left": 50, "top": 500, "width": 100, "height": 200}


def _ago(days: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


async def _purge(db):
    for name in ("twine_review", "twine_live", "twine_shelf"):
        await db[name].delete_many({"address": AUTHOR})
    await db.roles.delete_many({"address": {"$in": [REVIEWER, REVIEWER_2, PLAYER]}})


async def _submission(db, days_ago: float = 8, status: str = "submitted"):
    stamp = _ago(days_ago)
    await db.twine_review.insert_one({
        "address": AUTHOR, "storyId": STORY, "name": "Edit Tale", "ifid": "IFID-AUTHOR",
        "status": status, "lastUpdate": stamp, "submittedAt": stamp,
        "storyData": {**_story([])["storyData"], "wallet": AUTHOR},
        "passages": _story([
            _p("1", "Start", "The author's text [[End]]"),
            _p("2", "End", "The end. <<set $isEnding to 'success'>>"),
            _p("0", "StoryInit", VALID_INIT),
            _p("3", "LastResort", "The tunnel collapses. <<set $isEnding to 'lastresort'>>"),
        ])["passages"],
        "metadata": {"meta_title": "Edit Tale"},
    })
    return stamp


def _edited(start_text: str = "The reviewer's fixed text [[End]]", extra=(), **save):
    """The reviewer's review copy as the editor sends it: its own local story
    id and IFID, a fixed Start scene, and a TestCharacters party."""
    story = _story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", start_text),
        _p("2", "End", "The end. <<set $isEnding to 'success'>>"),
        _p("3", "LastResort", "The tunnel collapses. <<set $isEnding to 'lastresort'>>"),
        {**_p("9", "TestCharacters", _REVIEWER_PARTY), **_REVIEWER_BOX},
        *extra,
    ])
    return ReviewSavePayload(
        storyId="local-review-copy", name="Renamed locally", ifid="IFID-REVIEW-COPY",
        storyData={**story["storyData"], "wallet": REVIEWER, "formatUrl": "https://example.org/format.js"},
        passages=story["passages"], **save,
    )


@pytest.fixture
def storage(monkeypatch):
    calls = []
    monkeypatch.setattr(twine_images, "copy_stage", lambda *args: calls.append(("copy", *args)) or 0)
    monkeypatch.setattr(twine_images, "delete_stage", lambda *args: calls.append(("delete", *args)) or 0)

    def list_images(owner, stage, story_id):
        calls.append(("list", owner, stage, story_id))
        return [{"filename": "cover.webp"}]

    monkeypatch.setattr(twine_images, "list_images", list_images)
    monkeypatch.setattr(
        twine_images, "upload_image",
        lambda owner, stage, story_id, name, data, kind, thumb=False:
            calls.append(("upload", owner, stage, story_id, name, thumb)),
    )
    monkeypatch.setattr(twine_images, "delete_image", lambda *args: calls.append(("delete image", *args)) or True)
    return calls


def _picture(name: str = "map.png", kind: str = "image/webp") -> UploadFile:
    return UploadFile(BytesIO(b"picture"), filename=name, headers=Headers({"content-type": kind}))


@pytest.fixture
async def db(mongodb_uri, storage):
    database = get_database()
    await _purge(database)
    await database.roles.insert_many([{"address": who, "roles": ["reviewer"]} for who in (REVIEWER, REVIEWER_2)])
    try:
        yield database
    finally:
        await _purge(database)


async def test_reviewer_saves_an_edit_after_the_week(db, storage):
    stamp = await _submission(db)

    result = await save_twine_review(AUTHOR, STORY, _edited(), address=REVIEWER)

    assert (result["ok"], result["status"]) == (True, "submitted")
    entry = await db.twine_review.find_one({"address": AUTHOR, "storyId": STORY})
    start = next(p for p in entry["passages"] if p["name"] == "Start")
    assert start["text"] == "The reviewer's fixed text [[End]]"
    # The test party is never a scene: it is stored as a field of its own.
    assert all(p["name"] != "TestCharacters" for p in entry["passages"])
    assert [c["name"] for c in entry["testCharacters"]] == ["Grimjaw Ironfoot"]
    # And the scene as the reviewer left it, for the next review copy.
    assert entry["testCharactersScene"] == {"text": _REVIEWER_PARTY, "tags": [], **_REVIEWER_BOX}
    # storyData keeps only the fields the platform knows.
    assert "formatUrl" not in entry["storyData"]
    assert entry["storyData"]["storyFormatVersion"] == "2.37.3"
    # Still the author's submission, and the 7 days don't start again.
    assert (entry["name"], entry["ifid"], entry["storyData"]["wallet"]) == ("Edit Tale", "IFID-AUTHOR", AUTHOR)
    assert (entry["status"], entry["lastUpdate"], entry["submittedAt"]) == ("submitted", stamp, stamp)
    # Worked out again from the edited text, and the edit is recorded.
    assert entry["metadata"]["meta_title"] == "Title"
    assert entry["coverImage"] == "cover.webp"
    assert entry["editedBy"] == REVIEWER
    assert [(e["by"], e["scenes"]) for e in entry["reviewEdits"]] == [(REVIEWER, ["Start", "TestCharacters"])]
    assert result["edit"] == entry["editedAt"] == entry["reviewEdits"][0]["at"]
    # Images are checked against the frozen review stage.
    assert ("list", AUTHOR, twine_images.STAGE_REVIEW, STORY) in storage

    await save_twine_review(AUTHOR, STORY, _edited("Second fix [[End]]"), address=REVIEWER)
    entry = await db.twine_review.find_one({"address": AUTHOR, "storyId": STORY})
    assert [e["scenes"] for e in entry["reviewEdits"]][1:] == [["Start"]]


async def test_the_review_bar_knows_when_the_saved_version_can_be_played(db, storage):
    # Play on server in the reviewer's bar: only with a stored test party, never sent itself.
    await _submission(db)
    opened = await get_twine_review_story(AUTHOR, STORY, address=REVIEWER)
    assert opened["hasTestParty"] is False and "testCharacters" not in opened

    saved = await save_twine_review(AUTHOR, STORY, _edited(), address=REVIEWER)
    assert saved["hasTestParty"] is True
    opened = await get_twine_review_story(AUTHOR, STORY, address=REVIEWER)
    assert opened["hasTestParty"] is True and "testCharacters" not in opened

    without = _edited("No party now [[End]]", baseEdit=saved["edit"])
    without.passages = [p for p in without.passages if p.name != "TestCharacters"]
    assert (await save_twine_review(AUTHOR, STORY, without, address=REVIEWER))["hasTestParty"] is False
    assert (await get_twine_review_story(AUTHOR, STORY, address=REVIEWER))["hasTestParty"] is False


async def test_approving_publishes_the_edited_version(db, storage):
    await _submission(db)
    await save_twine_review(AUTHOR, STORY, _edited(), address=REVIEWER)

    await approve_twine_review(AUTHOR, STORY, address=REVIEWER)

    live = await db.twine_live.find_one({"_id": STORY})
    start = next(p for p in live["passages"] if p["name"] == "Start")
    assert start["text"] == "The reviewer's fixed text [[End]]"
    # The test party and the edit history go live with the story, and the
    # review entry is gone.
    assert [c["name"] for c in live["testCharacters"]] == ["Grimjaw Ironfoot"]
    assert live["testCharactersScene"]["text"] == _REVIEWER_PARTY
    assert live["legendPoints"] == {}
    assert live["reviewEdits"][0]["by"] == REVIEWER
    assert await db.twine_review.find_one({"address": AUTHOR, "storyId": STORY}) is None


async def test_an_edit_with_program_code_is_refused(db, storage):
    await _submission(db)

    result = await save_twine_review(AUTHOR, STORY, _edited("Hi <<run alert(1)>> [[End]]"), address=REVIEWER)

    assert result["ok"] is False
    assert any("<<run>>" in e and "Story JavaScript" in e for e in result["errors"])


async def test_only_reviewers_save(db, storage):
    await _submission(db)
    with pytest.raises(HTTPException) as refused:
        await save_twine_review(AUTHOR, STORY, _edited(), address=PLAYER)
    assert refused.value.status_code == 403
    with pytest.raises(HTTPException) as own:
        await save_twine_review(AUTHOR, STORY, _edited(), address=AUTHOR)
    assert own.value.status_code == 403


async def test_reviewers_edit_in_the_7_days_but_decide_only_after_them(db, storage):
    stamp = await _submission(db, days_ago=1)
    assert (await get_twine_review_story(AUTHOR, STORY, address=REVIEWER))["graceOver"] is False
    assert (await save_twine_review(AUTHOR, STORY, _edited(), address=REVIEWER))["ok"] is True
    entry = await db.twine_review.find_one({"address": AUTHOR, "storyId": STORY})
    assert entry["lastUpdate"] == stamp  # the 7 days run on as before
    with pytest.raises(HTTPException) as refused:
        await approve_twine_review(AUTHOR, STORY, address=REVIEWER)
    assert refused.value.status_code == 409


async def test_two_reviewers_dont_undo_each_other_unasked(db, storage):
    await _submission(db)
    opened = await get_twine_review_story(AUTHOR, STORY, address=REVIEWER)
    assert opened["edit"] is None and opened["graceOver"] is True

    # REVIEWER_2 saves while REVIEWER has their copy open.
    await save_twine_review(AUTHOR, STORY, _edited("Second reviewer [[End]]"), address=REVIEWER_2)
    asked = await save_twine_review(AUTHOR, STORY, _edited("First reviewer [[End]]"), address=REVIEWER)
    assert (asked["ok"], asked["status"]) == (False, "reviewerEdited")
    assert "Start" in asked["reviewChanges"]["scenes"]
    entry = await db.twine_review.find_one({"address": AUTHOR, "storyId": STORY})
    assert any(p["text"] == "Second reviewer [[End]]" for p in entry["passages"])

    # Told so, REVIEWER saves theirs anyway, and goes on without being asked again.
    knowing = _edited("First reviewer [[End]]", replaceReviewEdit=asked["reviewChanges"]["edit"])
    saved = await save_twine_review(AUTHOR, STORY, knowing, address=REVIEWER)
    assert saved["ok"] is True
    again = await save_twine_review(AUTHOR, STORY, _edited("More [[End]]", baseEdit=saved["edit"]), address=REVIEWER)
    assert again["ok"] is True

    # Another reviewer's picture is no reason to ask: a save doesn't touch it.
    await upload_review_image(AUTHOR, STORY, _picture(), None, None, address=REVIEWER_2)
    kept = await save_twine_review(AUTHOR, STORY, _edited("Even more [[End]]", baseEdit=again["edit"]), address=REVIEWER)
    assert kept["ok"] is True


async def test_no_edit_after_approval_or_without_a_submission(db, storage):
    with pytest.raises(HTTPException) as missing:
        await save_twine_review(AUTHOR, STORY, _edited(), address=REVIEWER)
    assert missing.value.status_code == 404
    await _submission(db, status="approved")
    with pytest.raises(HTTPException) as approved:
        await save_twine_review(AUTHOR, STORY, _edited(), address=REVIEWER)
    assert approved.value.status_code == 409


async def test_an_edit_that_fails_the_checks_is_not_saved(db, storage):
    await _submission(db)

    result = await save_twine_review(
        AUTHOR, STORY, _edited("Broken [[Nowhere]] [img[https://example.com/x.png]]"), address=REVIEWER
    )

    assert result["ok"] is False
    assert any("Nowhere" in e for e in result["errors"])
    assert any("outside the story" in e for e in result["errors"])
    entry = await db.twine_review.find_one({"address": AUTHOR, "storyId": STORY})
    assert entry["passages"][0]["text"] == "The author's text [[End]]"
    assert "reviewEdits" not in entry


async def test_an_edit_cannot_add_images(db, storage):
    await _submission(db)

    result = await save_twine_review(
        AUTHOR, STORY, _edited("New picture [img[new.webp]] [[End]]"), address=REVIEWER
    )

    assert result["ok"] is False
    assert result["errors"] == ["Image 'new.webp' is referenced in the story but has not been uploaded"]


# --- warnings: a story that waits ---------------------------------------------


def _edited_with_script(script: str = "setup.roll = function (n) { return n * 2; };"):
    payload = _edited()
    payload.storyData["script"] = script
    return payload


async def test_an_edit_with_story_javascript_is_saved_and_waits(db, storage):
    await _submission(db)

    result = await save_twine_review(AUTHOR, STORY, _edited_with_script(), address=REVIEWER)

    assert result["ok"] is True
    assert result["held"] is True and result["hasCode"] is True
    assert result["warnings"][0].startswith("This story waits")
    entry = await db.twine_review.find_one({"address": AUTHOR, "storyId": STORY})
    assert entry["held"] is True and entry["hasCode"] is True
    assert [w["kind"] for w in entry["warnings"]] == ["code"]
    assert entry["warnings"][0]["place"] == "Story JavaScript"


async def test_a_story_that_waits_is_not_approved(db, storage):
    await _submission(db)
    await save_twine_review(AUTHOR, STORY, _edited_with_script(), address=REVIEWER)

    with pytest.raises(HTTPException) as refused:
        await approve_twine_review(AUTHOR, STORY, address=REVIEWER)

    assert refused.value.status_code == 409
    assert "waits" in refused.value.detail and "Story JavaScript" in refused.value.detail
    assert await db.twine_live.find_one({"_id": STORY}) is None


async def test_system_names_in_the_story_javascript_are_refused(db, storage):
    await _submission(db)

    result = await save_twine_review(
        AUTHOR, STORY, _edited_with_script("Config.history.maxStates = 5;"), address=REVIEWER
    )

    assert result["ok"] is False
    assert any("'Config' reaches into SugarCube" in e for e in result["errors"])


async def test_reviewers_read_the_warnings_and_the_queue_only_counts_them(db, storage):
    from backend.routes.reviews import get_twine_review_story, list_twine_reviews

    await _submission(db)
    await save_twine_review(AUTHOR, STORY, _edited_with_script(), address=REVIEWER)

    story = await get_twine_review_story(AUTHOR, STORY, address=REVIEWER)
    assert story["checkProblems"] == []
    assert story["held"] is True and story["hasCode"] is True
    assert story["checkWarnings"][0]["kind"] == "code"

    listed = next(d for d in await list_twine_reviews() if d["storyId"] == STORY)
    assert (listed["warningCount"], listed["held"], listed["hasCode"]) == (1, True, True)
    assert "warnings" not in listed


# --- the submission's pictures ----------------------------------------------------

async def test_a_reviewers_picture_is_stored_with_the_authors_story(db, storage):
    stamp = await _submission(db)

    saved = await upload_review_image(AUTHOR, STORY, _picture(), _picture("thumb.webp"), "map.png", address=REVIEWER)

    assert saved["filename"] == "map.webp"
    assert [call for call in storage if call[0] == "upload"] == [
        ("upload", AUTHOR, twine_images.STAGE_REVIEW, STORY, "map.webp", thumb) for thumb in (False, True)
    ]
    assert f"/{AUTHOR}/review/{STORY}/map.webp" in saved["url"] and REVIEWER not in saved["url"]
    # Recorded like a save, and the 7 days don't start again.
    entry = await db.twine_review.find_one({"address": AUTHOR, "storyId": STORY})
    assert [(e["by"], e["image"], e["change"]) for e in entry["reviewEdits"]] == [(REVIEWER, "map.webp", "uploaded")]
    assert entry["lastUpdate"] == stamp and entry["editedBy"] == REVIEWER and entry["editedAt"] > stamp
    assert await list_review_images(AUTHOR, STORY, address=REVIEWER) == [{"filename": "cover.webp"}]


async def test_a_picture_the_submission_shows_cant_be_deleted(db, storage):
    await _submission(db)
    await save_twine_review(AUTHOR, STORY, _edited("Look: [img[cover.webp]] [[End]]"), address=REVIEWER)
    with pytest.raises(HTTPException) as used:
        await delete_review_image(AUTHOR, STORY, "cover.webp", address=REVIEWER)
    assert used.value.status_code == 409 and "still used" in used.value.detail

    assert (await delete_review_image(AUTHOR, STORY, "old.webp", address=REVIEWER))["ok"] is True
    assert [call for call in storage if call[0] == "delete image"] == [
        ("delete image", AUTHOR, twine_images.STAGE_REVIEW, STORY, "old.webp"),
    ]
    entry = await db.twine_review.find_one({"address": AUTHOR, "storyId": STORY})
    assert entry["reviewEdits"][-1]["change"] == "deleted"


async def test_only_reviewers_change_a_waiting_submissions_pictures(db, storage):
    await _submission(db)
    for who in (PLAYER, AUTHOR):
        with pytest.raises(HTTPException) as refused:
            await upload_review_image(AUTHOR, STORY, _picture(), None, None, address=who)
        assert refused.value.status_code == 403
        with pytest.raises(HTTPException) as refused:
            await list_review_images(AUTHOR, STORY, address=who)
        assert refused.value.status_code == 403
    with pytest.raises(HTTPException) as kind:
        await upload_review_image(AUTHOR, STORY, _picture("x.svg", "image/svg+xml"), None, None, address=REVIEWER)
    assert kind.value.status_code == 400

    assert not [call for call in storage if call[0] == "upload"]
    await db.twine_review.update_one({"address": AUTHOR}, {"$set": {"status": "approved"}})
    with pytest.raises(HTTPException) as late:
        await upload_review_image(AUTHOR, STORY, _picture(), None, None, address=REVIEWER)
    assert late.value.status_code == 404


async def test_no_story_goes_live_without_a_picture_it_shows(db, storage, monkeypatch):
    await _submission(db)
    await save_twine_review(AUTHOR, STORY, _edited("Look: [img[cover.webp]] [[End]]"), address=REVIEWER)
    monkeypatch.setattr(twine_images, "list_images", lambda *args: [])
    with pytest.raises(HTTPException) as refused:
        await approve_twine_review(AUTHOR, STORY, address=REVIEWER)
    assert refused.value.status_code == 409 and "cover.webp" in refused.value.detail
    assert await db.twine_live.find_one({"_id": STORY}) is None
