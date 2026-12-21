"""The story editor's cloud copies (twine_stories), their images, and the editor's
test party check.

A story belongs to one account (2026-12-21). Several accounts may use the same
browser, where the editor keeps every story: it sends each only for the account
it belongs to (twinejs-integrated src/util/story-owners.ts), and these routes
refuse a story another account has.
"""

from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Form
from pydantic import BaseModel, ConfigDict, Field
from typing import Annotated, Iterable, List, Optional
import json
import os
from backend.db import get_database
from backend.twine_graph import _extract_set_value
from backend import legend, story_paste, test_characters
from backend import twine_images

from backend.routes.deps import get_editor_address

router = APIRouter(prefix="/api/auth", tags=["stories"])

# The ids of a reviewer's copies of submissions (the editor's review-copies.ts):
# another author's story, kept only in the reviewer's browser.
_REVIEW_COPY_PREFIX = "review-"
_ANOTHERS_STORY = "This story belongs to another account: log in with that one"


def _refuse_review_copy(story_id: str) -> None:
    """A review copy is never stored as the reviewer's own story or pictures,
    whatever the editor sends."""
    if story_id.startswith(_REVIEW_COPY_PREFIX):
        raise HTTPException(
            status_code=409,
            detail="This is a review copy of another author's story: Save review stores your edits in the submission",
        )


# Ids per query of _whose_stories.
_IDS_PER_QUERY = 30


async def _whose_stories(db, story_ids: Iterable[str], address: str) -> tuple:
    """(ids the caller has, ids only another account has): as a working copy, a
    submission or a live story. An id nobody has is in neither."""
    ids = list(story_ids)
    mine, others = set(), set()
    for start in range(0, len(ids), _IDS_PER_QUERY):
        some = {"$in": ids[start:start + _IDS_PER_QUERY]}
        for found in (
            db.twine_stories.find({"storyId": some}, {"storyId": 1, "address": 1}),
            db.twine_review.find({"storyId": some}, {"storyId": 1, "address": 1}),
            db.twine_live.find({"_id": some}, {"address": 1}),
        ):
            async for doc in found:
                (mine if doc.get("address") == address else others).add(doc.get("storyId") or doc["_id"])
    return mine, others - mine


async def _refuse_anothers_story(story_id: str, address: str) -> None:
    """For a story's working images: the caller's own story, or one the server
    doesn't know yet (the editor saves it a little later), never a review copy
    (its pictures are the submission's, backend/routes/reviews.py)."""
    _refuse_review_copy(story_id)
    _, others = await _whose_stories(get_database(), [story_id], address)
    if others:
        raise HTTPException(status_code=403, detail=_ANOTHERS_STORY)


class TwinePassage(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    name: str
    text: str = ""
    tags: List[str] = []
    left: float = 0
    top: float = 0
    width: float = 100
    height: float = 100
    story: str = ""


class TwineStoryPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    storyId: str
    ifid: str = ""
    name: str = ""
    lastUpdate: str = ""
    storyData: dict = {}
    passages: List[TwinePassage] = []


@router.get("/me/twine-stories")
async def list_twine_stories(address: str = Depends(get_editor_address)):
    """List all Twine stories for the authenticated user (metadata only, no passages)."""
    db = get_database()
    cursor = db.twine_stories.find(
        {"address": address},
        {"_id": 0, "address": 0, "passages": 0},
    )
    return [doc async for doc in cursor]


@router.get("/me/twine-stories/{story_id}")
async def get_twine_story(story_id: str, address: str = Depends(get_editor_address)):
    """Get a single Twine story with passages."""
    db = get_database()
    doc = await db.twine_stories.find_one(
        {"address": address, "storyId": story_id},
        {"_id": 0, "address": 0},
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Story not found")
    return doc


@router.put("/me/twine-stories/{story_id}")
async def upsert_twine_story(
    story_id: str,
    payload: TwineStoryPayload,
    address: str = Depends(get_editor_address),
):
    """Create or update a Twine story (full upsert).

    Submitting snapshots the story's text at that moment into twine_review, so
    saving the working copy afterward only changes the author's own copy and
    never affects the frozen review. A reviewer's copy of a submission is
    refused (_refuse_review_copy), and so is a story another account has.
    """
    _refuse_review_copy(story_id)
    doc = payload.model_dump()
    doc["storyId"] = story_id
    doc["address"] = address
    doc["sizeBytes"] = len(json.dumps(doc, default=str).encode())

    db = get_database()
    key = {"address": address, "storyId": story_id}
    # A story the author has already ends here; whose it is matters for a new one.
    saved = await db.twine_stories.update_one(key, {"$set": doc})
    if not saved.modified_count:
        _, others = await _whose_stories(db, [story_id], address)
        if others:
            raise HTTPException(status_code=409, detail=_ANOTHERS_STORY)
        await db.twine_stories.update_one(key, {"$set": doc}, upsert=True)
    return {"ok": True, "storyId": story_id, "sizeBytes": doc["sizeBytes"]}


class WhoseStoriesRequest(BaseModel):
    ids: List[Annotated[str, Field(max_length=100)]] = Field(max_length=1000)


@router.post("/me/twine-stories/whose")
async def whose_twine_stories(payload: WhoseStoriesRequest, address: str = Depends(get_editor_address)):
    """For stories in the browser that don't say whose they are: `mine`, those
    the caller has here, and `others`, those only another account has. The rest
    are new, and the editor gives them to the caller."""
    mine, others = await _whose_stories(get_database(), dict.fromkeys(payload.ids), address)
    return {"mine": sorted(mine), "others": sorted(others)}


@router.delete("/me/twine-stories/{story_id}")
async def delete_twine_story(story_id: str, address: str = Depends(get_editor_address)):
    """Delete a Twine story: the author's working copy (twine_stories) and its
    working images (create stage). A submission (twine_review, review stage)
    and a live story (twine_live, served stage) have copies of their own and
    are NOT touched here - a submission is deleted on the review page.
    """
    db = get_database()
    result = await db.twine_stories.delete_one(
        {"address": address, "storyId": story_id},
    )
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Story not found")
    # After the database delete, best effort: images left behind are found by
    # scripts/cleanup_story_images.py once they are 30 days old.
    try:
        twine_images.delete_stage(address, twine_images.STAGE_CREATE, story_id)
    except Exception as exc:
        print(f"[delete story] working images not deleted for {address}/{story_id}: {type(exc).__name__}: {exc}")
    return {"ok": True, "storyId": story_id}


class PartyCheckRequest(BaseModel):
    testCharacters: str = Field(max_length=story_paste.MAX_SCENE_CHARS)
    storyInit: Optional[str] = Field(default=None, max_length=story_paste.MAX_SCENE_CHARS)


# Problems sent back at most: the editor lists them; a list of thousands of
# empty entries is no use to anyone.
TEST_PARTY_PROBLEMS_MAX = 20


@router.post("/twine-test-party")
async def check_test_party(payload: PartyCheckRequest):
    """The editor's Test, Run here and Play of a story with a TestCharacters
    scene (docs/STORY-RULES.md "Test characters"), no login - editing needs
    none. The submit's own party check (test_characters.read_party, the
    StoryInit's $meta_maxCharNum included); nothing is stored. With problems the
    editor doesn't start the story and lists them; else `party` is $char as the
    story reads it (story_party) and `legendPairs` the pairs the editor's Test
    keeps to one side when it carries Legend changes to the next scene."""
    max_chars = _extract_set_value(payload.storyInit or "", "meta_maxCharNum")
    party, problems = test_characters.read_party(payload.testCharacters, max_chars)
    if problems:
        shown = problems[:TEST_PARTY_PROBLEMS_MAX]
        if len(problems) > len(shown):
            shown.append(f"... and {len(problems) - len(shown)} more")
        return {"problems": shown}
    return {
        "problems": [],
        "party": test_characters.story_party(party),
        "legendPairs": [list(pair) for pair in legend.LEGEND_PAIRS],
    }


# Reject absurdly large uploads outright (full image). Thumbnails are tiny.
_MAX_IMAGE_BYTES = 10 * 1024 * 1024


@router.post("/me/twine-stories/{story_id}/images/copy-from/{source_id}")
async def copy_twine_story_images(
    story_id: str, source_id: str, address: str = Depends(get_editor_address)
):
    """Copy a story's working images to another story: the editor's Duplicate
    gives the copy a new id, whose image folder starts empty. Both stories must
    be the caller's; a story not synced yet counts as the caller's, like an
    upload."""
    if story_id == source_id:
        raise HTTPException(status_code=400, detail="A story can't copy its own images")
    await _refuse_anothers_story(story_id, address)
    await _refuse_anothers_story(source_id, address)
    try:
        copied = twine_images.copy_story(address, source_id, address, story_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not copy the images: {exc}")
    return {"ok": True, "storyId": story_id, "copied": copied}


@router.get("/me/twine-stories/{story_id}/images")
async def list_twine_story_images(
    story_id: str, address: str = Depends(get_editor_address)
):
    """List a story's uploaded (create-stage) images (metadata + public URLs)."""
    await _refuse_anothers_story(story_id, address)
    return twine_images.list_images(address, twine_images.STAGE_CREATE, story_id)


@router.post("/me/twine-stories/{story_id}/images")
async def upload_twine_story_image(
    story_id: str,
    file: UploadFile = File(...),
    thumb: Optional[UploadFile] = File(None),
    filename: Optional[str] = Form(None),
    address: str = Depends(get_editor_address),
):
    """Upload a full image (and optional client-generated thumbnail) for a story.

    The stored filename is sanitised and returned; that is the token the author
    references in passage text as `[img[<filename>]]`.
    """
    await _refuse_anothers_story(story_id, address)
    return await store_uploaded_image(address, twine_images.STAGE_CREATE, story_id, file, thumb, filename)


async def store_uploaded_image(
    owner: str, stage: str, story_id: str, file: UploadFile, thumb: Optional[UploadFile], filename: Optional[str]
) -> dict:
    """Check an uploaded picture and store it, with its thumbnail, in a stage
    of the owner's story: the author's working copy, or for a reviewer the
    submission's (upload_review_image). One of the same name is replaced."""
    if not twine_images.is_allowed_content_type(file.content_type or ""):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported image type: {file.content_type}",
        )

    data = await file.read()
    if len(data) > _MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image too large (max 10 MB)")
    if not data:
        raise HTTPException(status_code=400, detail="Empty image")

    # Keep the author-facing name, but force its extension to match the content.
    requested = filename or file.filename or "image"
    ext = twine_images.extension_for_content_type(file.content_type or "") or ""
    stem = twine_images.sanitize_filename(requested)
    stem_no_ext, _ = os.path.splitext(stem)
    final_name = f"{stem_no_ext}{ext}" if ext else stem

    twine_images.upload_image(
        owner,
        stage,
        story_id,
        final_name,
        data,
        file.content_type or "application/octet-stream",
    )

    if thumb is not None:
        thumb_data = await thumb.read()
        if thumb_data:
            twine_images.upload_image(
                owner,
                stage,
                story_id,
                final_name,
                thumb_data,
                thumb.content_type or file.content_type or "image/jpeg",
                thumb=True,
            )

    return {
        "ok": True,
        "filename": final_name,
        "url": twine_images.public_url(owner, stage, story_id, final_name),
        "thumbUrl": twine_images.public_url(
            owner, stage, story_id, final_name, thumb=True
        ),
    }


@router.delete("/me/twine-stories/{story_id}/images/{filename}")
async def delete_twine_story_image(
    story_id: str, filename: str, address: str = Depends(get_editor_address)
):
    """Delete a story's (create-stage) image (full + thumbnail)."""
    await _refuse_anothers_story(story_id, address)

    safe = twine_images.sanitize_filename(filename)
    existed = twine_images.delete_image(
        address, twine_images.STAGE_CREATE, story_id, safe
    )
    if not existed:
        raise HTTPException(status_code=404, detail="Image not found")
    return {"ok": True, "filename": safe}
