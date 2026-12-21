"""The author's story as the platform has it (backend/routes/reviews.py,
2026-12-21): reviewers may change a submission while its author still can, and
a live story carries the reviewers' fixes, so the editor offers its author that
version.

- The author sees which scenes and pictures reviewers changed, until they load
  that version or submit again.
- A submit over a reviewer's change asks first and stores nothing; loading the
  change, or saying to replace it, lets it through. After it the record of
  reviewers' changes starts anew.
- The author's working copy, text and pictures, never changes by itself.
  Loading overwrites it: the version's pictures replace theirs, those a
  reviewer deleted are deleted, their other pictures stay.
- A live story comes as its scenes were written, for its author only.

These tests use the real database (MONGODB_URI). Cloud storage is replaced by a
small one in memory.
"""

from datetime import datetime, timedelta, timezone
from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers

from backend import twine_images
from backend.db import get_database
from backend.routes import reviews
from backend.routes.reviews import (
    ReviewSavePayload, SubmitRequest, VersionLoadedRequest, approve_twine_review, get_own_submission,
    delete_review_image, get_story_version, save_twine_review, story_version_loaded, submit_twine_story_for_review, upload_review_image,
)
from tests.test_twine_syntax import VALID_INIT, _p, _story

AUTHOR = "5TestStoryVersionAuthor"
REVIEWER = "5TestStoryVersionReviewer"
OTHER = "5TestStoryVersionOther"
STORY = "test-story-version"
KEY = {"address": AUTHOR, "storyId": STORY}


class _Bucket:
    """The few calls twine_images makes, on {path: bytes}."""

    def __init__(self):
        self.files = {}

    def blob(self, path):
        def upload(data, content_type=None):
            self.files[path] = data
        return SimpleNamespace(name=path, upload_from_string=upload, md5_hash=self.files.get(path),
                               exists=lambda: path in self.files, delete=lambda: self.files.pop(path))

    def list_blobs(self, prefix):
        return [SimpleNamespace(**vars(self.blob(p)), size=1, updated=None) for p in sorted(self.files) if p.startswith(prefix)]

    def copy_blob(self, blob, _bucket, path):
        self.files[path] = self.files[blob.name]


def _scenes(start: str):
    return _story([
        _p("0", "StoryInit", VALID_INIT),
        _p("1", "Start", start),
        _p("2", "End", "The end. <<set $isEnding to 'success'>>"),
        _p("3", "LastResort", "The tunnel collapses. <<set $isEnding to 'lastresort'>>"),
    ])


def _path(stage: str, name: str) -> str:
    return f"twine-images/{AUTHOR}/{stage}/{STORY}/{name}"


@pytest.fixture
def bucket(monkeypatch):
    fake = _Bucket()
    monkeypatch.setattr(twine_images, "_get_bucket", lambda: fake)
    fake.files.update({_path("create", "cover.webp"): b"cover", _path("create", "thumbs/cover.webp"): b"small cover",
                       _path("create", "draft.webp"): b"only the author's"})
    return fake


@pytest.fixture
async def db(mongodb_uri, bucket):
    database = get_database()

    async def purge():
        for name in ("twine_stories", "twine_review", "twine_live", "twine_shelf"):
            await database[name].delete_many({"address": AUTHOR})
        await database.roles.delete_many({"address": REVIEWER})

    await purge()
    await database.roles.insert_one({"address": REVIEWER, "roles": ["reviewer"]})
    await _write(database, "My text [[End]]")
    try:
        yield database
    finally:
        await purge()


async def _write(db, start: str):
    """The author's working copy, as the editor's cloud save stores it."""
    story = _scenes(start)
    await db.twine_stories.update_one(
        KEY, {"$set": {**KEY, "name": "Version Tale", "ifid": "IFID-V", **story}}, upsert=True
    )


async def _submit(**request):
    payload = SubmitRequest(**request) if request else None
    return await submit_twine_story_for_review(STORY, address=AUTHOR, payload=payload)


async def _review(start: str):
    story = _scenes(start)
    saved = await save_twine_review(
        AUTHOR, STORY, ReviewSavePayload(storyId="review-1", storyData=story["storyData"], passages=story["passages"]),
        address=REVIEWER,
    )
    assert saved["ok"] is True, saved
    return saved["edit"]


async def _new_cover():
    picture = UploadFile(BytesIO(b"better cover"), filename="cover.webp", headers=Headers({"content-type": "image/webp"}))
    await upload_review_image(AUTHOR, STORY, picture, None, "cover.webp", address=REVIEWER)


def _start(entry) -> str:
    return next(p["text"] for p in entry["passages"] if p["name"] == "Start")


async def test_the_author_is_told_and_loads_the_reviewers_version(db, bucket):
    assert (await _submit())["ok"] is True
    assert (await get_own_submission(STORY, address=AUTHOR))["reviewChanges"] is None
    await _review("The reviewer's text [[End]]")
    await _new_cover()

    told = (await get_own_submission(STORY, address=AUTHOR))["reviewChanges"]
    assert (told["scenes"], told["images"]) == (["Start"], ["cover.webp"])

    version = await get_story_version(STORY, address=AUTHOR)
    assert (version["from"], _start(version), version["images"], version["deletedImages"]) == (
        "submission", "The reviewer's text [[End]]", ["cover.webp"], [])
    assert "privateMeta" not in version and bucket.files[_path("create", "cover.webp")] == b"cover"

    loaded = await story_version_loaded(STORY, VersionLoadedRequest(edit=version["edit"]), address=AUTHOR)
    assert loaded["images"] == ["cover.webp"]
    assert bucket.files[_path("create", "cover.webp")] == b"better cover"
    assert bucket.files[_path("create", "draft.webp")] == b"only the author's"
    assert (await get_own_submission(STORY, address=AUTHOR))["reviewChanges"] is None

    # Loaded, the author works on and submits without being asked.
    await _write(db, "The reviewer's text, and mine [[End]]")
    assert (await _submit())["ok"] is True
    entry = await db.twine_review.find_one(KEY)
    assert _start(entry) == "The reviewer's text, and mine [[End]]"
    assert not {"editedAt", "editedBy", "reviewEdits", "authorLoaded"} & set(entry)


async def test_a_submit_never_replaces_a_reviewers_change_unasked(db, bucket):
    await _submit()
    edit = await _review("The reviewer's text [[End]]")
    await _write(db, "My newer text [[End]]")

    asked = await _submit()
    assert (asked["ok"], asked["status"], asked["reviewChanges"]) == (
        False, "reviewerEdited", {"edit": edit, "scenes": ["Start"], "images": []})
    assert _start(await db.twine_review.find_one(KEY)) == "The reviewer's text [[End]]"

    # Said yes to an older change than the reviewer's last: asked again.
    newer = await _review("The reviewer's second text [[End]]")
    assert (await _submit(replaceReviewEdit=edit))["status"] == "reviewerEdited"
    assert (await _submit(replaceReviewEdit=newer))["ok"] is True
    assert _start(await db.twine_review.find_one(KEY)) == "My newer text [[End]]"
    assert (await get_own_submission(STORY, address=AUTHOR))["reviewChanges"] is None


async def test_the_authors_pictures_change_only_when_they_load(db, bucket):
    await _submit()
    before = {path: data for path, data in bucket.files.items() if "/create/" in path}
    await _new_cover()
    await delete_review_image(AUTHOR, STORY, "draft.webp", address=REVIEWER)
    assert {path: data for path, data in bucket.files.items() if "/create/" in path} == before
    # Changed pictures alone are a reason to ask too: a submit replaces them.
    asked = await _submit()
    assert (asked["status"], asked["reviewChanges"]["scenes"], asked["reviewChanges"]["images"]) == (
        "reviewerEdited", [], ["cover.webp", "draft.webp"])

    # Kept: the author's own go into the submission again, the deleted one too.
    assert (await _submit(replaceReviewEdit=asked["reviewChanges"]["edit"]))["ok"] is True
    assert bucket.files[_path("review", "cover.webp")] == b"cover" and _path("review", "draft.webp") in bucket.files

    # Loaded: the author's are overwritten, and the deleted one doesn't come back.
    await _new_cover()
    await delete_review_image(AUTHOR, STORY, "draft.webp", address=REVIEWER)
    version = await get_story_version(STORY, address=AUTHOR)
    assert (version["images"], version["deletedImages"]) == (["cover.webp"], ["draft.webp"])
    await story_version_loaded(STORY, VersionLoadedRequest(edit=version["edit"]), address=AUTHOR)
    assert bucket.files[_path("create", "cover.webp")] == b"better cover"
    assert _path("create", "draft.webp") not in bucket.files
    assert (await _submit())["ok"] is True
    assert _path("review", "draft.webp") not in bucket.files


async def test_a_picture_uploaded_again_after_loading_stays(db, bucket):
    await _submit()
    await delete_review_image(AUTHOR, STORY, "draft.webp", address=REVIEWER)
    first = await get_story_version(STORY, address=AUTHOR)
    await story_version_loaded(STORY, VersionLoadedRequest(edit=first["edit"]), address=AUTHOR)
    bucket.files[_path("create", "draft.webp")] = b"drawn anew"
    # The reviewer changes the text only: loading that leaves the new picture.
    await _review("The reviewer's text [[End]]")
    second = await get_story_version(STORY, address=AUTHOR)
    assert second["deletedImages"] == []
    await story_version_loaded(STORY, VersionLoadedRequest(edit=second["edit"]), address=AUTHOR)
    assert bucket.files[_path("create", "draft.webp")] == b"drawn anew"


async def test_a_change_saved_during_the_submit_isnt_lost(db, monkeypatch):
    await _submit()
    checked = reviews._store_review_entry

    async def saved_meanwhile(*args, **more):
        await _review("Saved meanwhile [[End]]")
        return await checked(*args, **more)

    monkeypatch.setattr(reviews, "_store_review_entry", saved_meanwhile)
    with pytest.raises(HTTPException) as refused:
        await _submit()
    assert refused.value.status_code == 409
    assert _start(await db.twine_review.find_one(KEY)) == "Saved meanwhile [[End]]"


async def test_a_version_changed_since_it_was_read_is_read_again(db):
    await _submit()
    await _review("First [[End]]")
    version = await get_story_version(STORY, address=AUTHOR)
    await _review("Second [[End]]")
    with pytest.raises(HTTPException) as refused:
        await story_version_loaded(STORY, VersionLoadedRequest(edit=version["edit"]), address=AUTHOR)
    assert refused.value.status_code == 409
    assert (await get_own_submission(STORY, address=AUTHOR))["reviewChanges"] is not None


async def test_the_author_loads_the_live_version(db, bucket):
    await _submit()
    old = (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()
    await db.twine_review.update_one(KEY, {"$set": {"lastUpdate": old, "submittedAt": old}})
    await _review("As it went live [[End]]")
    await _new_cover()
    await approve_twine_review(AUTHOR, STORY, address=REVIEWER)
    # The pictures the story shows went live, the unused draft didn't, and none
    # stay in review.
    served = f"twine-images/served/{STORY}/"
    assert {p[len(served):]: d for p, d in bucket.files.items() if p.startswith(served)} == {
        "cover.webp": b"better cover", "thumbs/cover.webp": b"small cover"}
    assert not [path for path in bucket.files if "/review/" in path]
    bucket.files[_path("create", "cover.webp")] = b"the author's next idea"

    mine = await get_own_submission(STORY, address=AUTHOR)
    assert (mine["submitted"], mine["live"], mine["reviewChanges"]) == (False, True, None)
    version = await get_story_version(STORY, address=AUTHOR)
    assert (version["from"], _start(version), version["images"], version["edit"]) == (
        "live", "As it went live [[End]]", ["cover.webp"], None)
    await story_version_loaded(STORY, VersionLoadedRequest(), address=AUTHOR)
    assert bucket.files[_path("create", "cover.webp")] == b"better cover"
    # The author keeps the picture the live story doesn't show.
    assert bucket.files[_path("create", "draft.webp")] == b"only the author's"

    # Widgets come back as they were written, not pasted in.
    await db.twine_live.update_one({"_id": STORY}, {"$set": {"sourcePassages": _scenes("With a widget [[End]]")["passages"]}})
    assert _start(await get_story_version(STORY, address=AUTHOR)) == "With a widget [[End]]"

    for who in (OTHER, REVIEWER):
        with pytest.raises(HTTPException) as hidden:
            await get_story_version(STORY, address=who)
        assert hidden.value.status_code == 404
        assert (await get_own_submission(STORY, address=who))["live"] is False
