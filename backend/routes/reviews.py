"""Submitting a story, the review queue, a reviewer's copy, saving, approving and
rejecting, and the Library's shelf of live stories.
"""

import json
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from backend import key_accounts, roles, story_rules, twine_images
from backend.db import get_database, run_in_transaction
from backend.routes.deps import get_current_address, get_editor_address
from backend.routes.stories import TwineStoryPayload, store_uploaded_image
from backend.submission import (
    _LIVE_STORY_LOCKED,
    _QUEST_VAR,
    _check_twine_syntax,
    _collect_image_refs,
    _extract_storyinit_metadata,
    _grace_end,
    _is_quest,
    _missing_image_problems,
    _played_story,
    _review_window_closed,
    _snapshot_fields,
    _store_review_entry,
    _stored_story_data,
    _stored_test_party,
    _story_store_problems,
    _submit_refusal,
    _test_characters_scene,
    _warning_lines,
    _without_test_characters,
)
from backend.twine_graph import TEST_CHARACTERS_PASSAGE, replace_set_value

router = APIRouter(prefix="/api/auth", tags=["reviews"])


# --- what reviewers changed in a waiting submission --------------------------------
#
# Reviewers may edit a submission while it waits, its author's 7 days included
# (2026-12-21). The author's own story in the editor knows nothing of it, so
# nobody's work is replaced unasked: a submit over a reviewer's change asks its
# author first, and a Save review over another reviewer's asks the reviewer.
# The author's own copy, text and pictures, changes only when they load that
# version (story_version_loaded), which overwrites it.

_CHANGED_SCENES_MAX = 200


def _changed_scenes(before: dict, after: dict) -> List[str]:
    """What a Save review changed, by name: scenes whose text or tags differ,
    new and removed ones, the test party's scene, the stylesheet and the
    JavaScript. A scene only moved on the map isn't changed."""
    def parts(doc: dict) -> dict:
        scenes = list(doc.get("passages") or [])
        if doc.get("testCharactersScene"):
            scenes.append({**doc["testCharactersScene"], "name": TEST_CHARACTERS_PASSAGE})
        found = {p.get("name", ""): (p.get("text", ""), sorted(p.get("tags") or [])) for p in scenes}
        for name, field in (("Story Stylesheet", "stylesheet"), ("Story JavaScript", "script")):
            if (doc.get("storyData") or {}).get(field):
                found[name] = (doc["storyData"][field], [])
        return found

    old, new = parts(before), parts(after)
    return sorted(name for name in old.keys() | new.keys() if old.get(name) != new.get(name))[:_CHANGED_SCENES_MAX]


def _review_changes(review: Optional[dict], since: Optional[str] = None, not_by: Optional[str] = None) -> Optional[dict]:
    """What reviewers changed in a submission after `since` (an edit's time),
    leaving out `not_by`'s own edits: {edit, scenes, images}, `edit` naming the
    last of them. None when they changed nothing."""
    edits = [
        e for e in (review or {}).get("reviewEdits") or []
        if (since is None or e["at"] > since) and e["by"] != not_by
    ]
    scenes = sorted({name for e in edits for name in e.get("scenes") or []})
    images = sorted({e["image"] for e in edits if e.get("image")})
    return {"edit": edits[-1]["at"], "scenes": scenes, "images": images} if scenes or images else None


class SubmitRequest(BaseModel):
    replaceReviewEdit: Optional[str] = Field(
        None, max_length=40, description="The reviewers' change (reviewChanges.edit) the author replaces knowingly"
    )


@router.post("/me/twine-stories/{story_id}/submit")
async def submit_twine_story_for_review(
    story_id: str, address: str = Depends(get_editor_address), payload: Optional[SubmitRequest] = None
):
    """Check a story saved from the editor and freeze a copy for review
    (twine_review), its images copied to the review stage. Refused for a key
    account no wallet signed for, and while the story can't be submitted
    (_submit_refusal) or its id is live; a story the check refuses comes back
    with its problems. When reviewers changed the submitted version and its
    author neither loaded that (version-loaded) nor says to replace it, the
    answer is `reviewerEdited` with what they changed, and nothing is stored."""
    if await key_accounts.has_no_wallet(address):
        raise HTTPException(status_code=403, detail=key_accounts.WALLET_NEEDED_SUBMIT)
    db = get_database()
    doc = await db.twine_stories.find_one({"address": address, "storyId": story_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Story not found — save to cloud first")

    # Before anything else - in particular before the image copy below, which
    # would otherwise overwrite the frozen review images.
    existing = await db.twine_review.find_one(
        {"address": address, "storyId": story_id},
        {"status": 1, "lastUpdate": 1, "submittedAt": 1, "editedAt": 1, "reviewEdits": 1, "authorLoaded": 1},
    )
    refusal = _submit_refusal(existing, datetime.now(timezone.utc))
    # A live story id is taken for good, whatever became of its review entry.
    if not refusal and await db.twine_live.find_one({"_id": story_id}, {"_id": 1}):
        refusal = _LIVE_STORY_LOCKED
    if refusal:
        raise HTTPException(status_code=409, detail=refusal)
    changes = _review_changes(existing, (existing or {}).get("authorLoaded"))
    if changes and (payload is None or payload.replaceReviewEdit != changes["edit"]):
        return {"ok": False, "storyId": story_id, "status": "reviewerEdited", "reviewChanges": changes}

    result = _check_twine_syntax(doc)
    errors = result["errors"]
    # Stored without its editor-only test party: TestCharacters never reaches a played story.
    passages = _without_test_characters(doc.get("passages", []))
    if not errors:  # the text first: images are looked at only for a story that passes
        errors.extend(await _story_store_problems(db, address, story_id, passages, twine_images.STAGE_CREATE))
    if errors:
        return _refused(errors, result, storyId=story_id)

    # The images first, so a storage failure never leaves a review entry without them.
    try:
        twine_images.copy_stage(address, story_id, twine_images.STAGE_CREATE, twine_images.STAGE_REVIEW)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not copy images for review: {exc}")

    test_party = {
        "testCharacters": result.get("testCharacters"),  # the checked test party, never a scene
        # The scene as written, for the review copy; never a scene of the story either.
        "testCharactersScene": _test_characters_scene(doc.get("passages", [])),
    }
    now = datetime.now(timezone.utc).isoformat()
    await _store_review_entry(db, address, story_id, {
        "address": address,
        "storyId": story_id,
        "name": doc.get("name", ""),
        "ifid": doc.get("ifid", ""),
        # Every submit restarts the 7 days of grace (_review_window_closed).
        "lastUpdate": now,
        "submittedAt": now,
        "status": "submitted",
        # The storyData fields the platform knows, and the owner's wallet: the
        # review copy and the served images are found by it.
        "storyData": _stored_story_data(doc.get("storyData") or {}, address),
        "passages": passages,
        "sizeBytes": doc.get("sizeBytes", 0),
        **_warning_fields(result),
        **test_party,
        **_snapshot_fields(doc, passages),
    }, seen_edit=(existing or {}).get("editedAt"))
    return {
        "ok": True, "storyId": story_id, "status": "submitted",
        "warnings": _warning_lines(result), "held": result["held"], "hasCode": result["hasCode"],
        # For the editor's Play on server link (/tale/test/{owner}/{storyId}).
        "owner": address, "hasTestParty": _stored_test_party(test_party) is not None,
        # The submit bar counts down to it ("5 days left").
        "graceEnds": _grace_end(now).isoformat(),
    }


@router.get("/me/twine-stories/{story_id}/submission")
async def get_own_submission(story_id: str, address: str = Depends(get_editor_address)):
    """Whether the caller's story waits for review, with a test party, and
    whether its 7 days of grace are over: the editor's submit bar shows Play on
    server while the author may play it (mayTest) - in those 7 days, while they
    may still change it; after them only reviewers do (test_runs._may_start).
    `graceEnds`: when those 7 days end, for the bar's countdown;
    `reviewChanges`: what reviewers changed in it that its author hasn't loaded;
    `live`: the story is live, so its author can load that version."""
    db = get_database()
    entry = await db.twine_review.find_one(
        {"address": address, "storyId": story_id},
        {"status": 1, "lastUpdate": 1, "testCharacters": 1, "testCharactersScene": 1,
         "reviewEdits": 1, "authorLoaded": 1},
    )
    submitted = bool(entry) and entry.get("status") == "submitted"
    grace_over = submitted and _review_window_closed(entry, datetime.now(timezone.utc))
    return {
        "owner": address,
        "storyId": story_id,
        "submitted": submitted,
        "hasTestParty": submitted and _stored_test_party(entry) is not None,
        "graceOver": grace_over,
        "graceEnds": _grace_end(entry["lastUpdate"]).isoformat() if submitted else None,
        "mayTest": submitted and (not grace_over or await roles.is_reviewer(address)),
        "reviewChanges": _review_changes(entry, entry.get("authorLoaded")) if submitted else None,
        # The shelf's small entry, not the whole live story.
        "live": not submitted
        and await db.twine_shelf.find_one({"_id": story_id, "address": address}, {"_id": 1}) is not None,
    }


async def _platform_version(story_id: str, address: str) -> tuple:
    """(the author's story as the platform has it, its image stage): the
    waiting submission, or else the live story."""
    db = get_database()
    waiting = await db.twine_review.find_one({"address": address, "storyId": story_id, "status": "submitted"})
    if waiting:
        return waiting, twine_images.STAGE_REVIEW
    live = await db.twine_live.find_one({"_id": story_id, "address": address})
    if live:
        return live, twine_images.STAGE_SERVED
    raise HTTPException(status_code=404, detail="This story is neither waiting for review nor live")


def _image_changes(version: dict, stage: str, address: str, story_id: str) -> tuple:
    """(what loading a version copies into the author's working pictures: those
    they lack or have otherwise; what it deletes there: those a reviewer
    deleted since the author last loaded). The author's other pictures stay."""
    theirs = twine_images.image_hashes(address, stage, story_id)
    own = twine_images.image_hashes(address, twine_images.STAGE_CREATE, story_id)
    since = version.get("authorLoaded")
    deleted = {
        e["image"] for e in version.get("reviewEdits") or []
        if e.get("change") == "deleted" and (since is None or e["at"] > since)
    }
    return (
        sorted(name for name, found in theirs.items() if own.get(name) != found),
        sorted(name for name in deleted if name in own and name not in theirs),
    )


@router.get("/me/twine-stories/{story_id}/version")
async def get_story_version(story_id: str, address: str = Depends(get_editor_address)):
    """The author's story as the platform has it, for the editor to load
    (2026-12-21): the submission with the reviewers' changes while it waits,
    else the live story as its scenes were written (`sourcePassages`, before
    widgets were pasted in). `images` and `deletedImages`: what loading it
    changes in the author's working pictures. Changes nothing; version-loaded
    does."""
    version, stage = await _platform_version(story_id, address)
    try:
        images, deleted = _image_changes(version, stage, address, story_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not list the pictures: {exc}")
    return {
        "from": "live" if stage == twine_images.STAGE_SERVED else "submission",
        "storyId": story_id,
        "ifid": version.get("ifid", ""),
        "name": version.get("name", ""),
        "lastUpdate": version.get("lastUpdate") or version.get("approvedAt") or "",
        "storyData": version.get("storyData") or {},
        "passages": version.get("sourcePassages") or version.get("passages") or [],
        "testCharactersScene": version.get("testCharactersScene"),
        "images": images,
        "deletedImages": deleted,
        "edit": version.get("editedAt"),
    }


class VersionLoadedRequest(BaseModel):
    edit: Optional[str] = Field(None, max_length=40, description="The version's `edit`, as get_story_version sent it")


@router.post("/me/twine-stories/{story_id}/version-loaded")
async def story_version_loaded(
    story_id: str, payload: VersionLoadedRequest, address: str = Depends(get_editor_address)
):
    """The author takes over the platform's version: its pictures overwrite
    theirs of the same name, those a reviewer deleted are deleted, and a
    submission remembers that they have its reviewers' changes, so the next
    submit doesn't ask. No copy of the author's own is kept; the editor asked
    them, and replaces the text. 409 when it changed since the editor read it."""
    version, stage = await _platform_version(story_id, address)
    if version.get("editedAt") != payload.edit:
        raise HTTPException(status_code=409, detail="A reviewer just changed it again - please load it again")
    try:
        images, deleted = _image_changes(version, stage, address, story_id)
        twine_images.add_images(address, story_id, stage, twine_images.STAGE_CREATE, images)
        for name in deleted:
            twine_images.delete_image(address, twine_images.STAGE_CREATE, story_id, name)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not copy the pictures: {exc}")
    if payload.edit and stage == twine_images.STAGE_REVIEW:
        await get_database().twine_review.update_one(
            {"address": address, "storyId": story_id, "status": "submitted", "lastUpdate": version["lastUpdate"]},
            {"$set": {"authorLoaded": payload.edit}},
        )
    return {"ok": True, "storyId": story_id, "images": images, "deletedImages": deleted}


def _refused(errors: list, result: dict, **ids) -> dict:
    """The answer to a submit or a Save review the check refused."""
    return {"ok": False, **ids, "status": "rejected", "errors": errors, "warnings": _warning_lines(result)}


def _warning_fields(result: dict) -> dict:
    """What a review entry keeps of the check's warnings: each one
    ({place, line, kind, message}), whether the story waits and whether it
    has code. Shown to the author and reviewers only - the public queue gets
    the count and the two flags (list_twine_reviews)."""
    return {"warnings": result["findings"], "held": result["held"], "hasCode": result["hasCode"]}


def _shelf_entry(live: dict) -> dict:
    """A live story's entry on the Library's shelf (twine_shelf, `_id` = story
    id), written with the live copy on Approve: only what the review queue
    already shows publicly - the name, the public StoryInit metadata (title,
    author, description, tier, duration, access), the genres, the scene count,
    the cover and when it went live - and `plays`, its runs, counted as they
    end (adventures._finalize). Its own small doc, because Firestore bills a
    read by the whole document, projection or not (measured 2026-12-11): the
    shelf read from twine_live would pay for every story's text."""
    return {
        "_id": live["_id"],
        **{field: live.get(field) for field in (
            "address", "storyId", "name", "metadata", "sceneCount", "tags", "coverImage", "approvedAt"
        )},
        "plays": 0,
    }


@router.get("/twine-live")
async def list_live_stories():
    """Public shelf of live stories (the Library's "On the shelf"), no login:
    the twine_shelf entries (`_shelf_entry`), with the cover's public address
    (served stage; the thumbnail exists only if the editor made one, so both
    are sent) - never the story's text or privateMeta."""
    db = get_database()
    stories = []
    async for doc in db.twine_shelf.find({}, {"_id": 0}):
        doc["cover"] = twine_images.served_cover(doc.get("storyId", ""), doc.pop("coverImage", None))
        stories.append(doc)
    return stories


# A live story's price only goes up, one step at a time (decided 2026-12-27).
_NEXT_ACCESS = {"free": "trial", "trial": "paid"}


class AccessUpgrade(BaseModel):
    to: str = Field(..., max_length=8, description="The next price: 'trial' for a free story, 'paid' for a trial one")


def _with_access(passages: list, access: str) -> Optional[list]:
    """The passages with their StoryInit's `$meta_access` line saying `access`;
    None when StoryInit doesn't set it there."""
    found = False
    out = []
    for passage in passages:
        if passage.get("name") == "StoryInit" and not found:
            text = replace_set_value(passage.get("text", ""), "meta_access", access)
            if text is None:
                return None
            out.append({**passage, "text": text})
            found = True
        else:
            out.append(passage)
    return out if found else None


@router.post("/me/twine-live/{story_id}/access")
async def upgrade_live_access(
    story_id: str, payload: AccessUpgrade, address: str = Depends(get_current_address)
):
    """Its author raises a live story's price one step (2026-12-27): free to
    trial, trial to paid, never back (the Library's shelf card). The story is
    the one place for it: the `$meta_access` line in StoryInit is rewritten in
    the live story - as played, and the writer's own text where it is kept -
    and its metadata and shelf entry follow from that line, in one
    transaction. The next run reads it; a run under way keeps its snapshot.
    Each change is recorded in `accessChanges`. 409 when the price isn't the
    one below `to` (changed meanwhile, or a second click)."""
    db = get_database()
    now = datetime.now(timezone.utc).isoformat()

    async def upgrade() -> Optional[str]:
        live = await db.twine_live.find_one(
            {"_id": story_id},
            {"address": 1, "passages": 1, "sourcePassages": 1, "metadata.meta_access": 1},
        )
        if not live:
            raise HTTPException(status_code=404, detail="This story isn't live")
        if live.get("address") != address:
            raise HTTPException(status_code=403, detail="Only its author raises a story's price")
        was = (live.get("metadata") or {}).get("meta_access")
        if _NEXT_ACCESS.get(was) != payload.to:
            raise HTTPException(
                status_code=409,
                detail=f"Its price is {was}: it only goes up one step at a time, never back",
            )
        played = _with_access(live.get("passages") or [], payload.to)
        source = live.get("sourcePassages")
        own = _with_access(source, payload.to) if source else played
        said = _extract_storyinit_metadata(own or [], ["meta_access"]).get("meta_access")
        if played is None or own is None or said != payload.to:
            raise HTTPException(status_code=409, detail="Its StoryInit doesn't set $meta_access")
        changed = {"passages": played, "metadata.meta_access": said}
        if source:
            changed["sourcePassages"] = own
        result = await db.twine_live.update_one(
            {"_id": story_id, "metadata.meta_access": was},
            {"$set": changed, "$push": {"accessChanges": {"by": address, "at": now, "from": was, "to": said}}},
        )
        if result.modified_count != 1:
            return None
        await db.twine_shelf.update_one({"_id": story_id}, {"$set": {"metadata.meta_access": said}})
        return said

    access = await run_in_transaction(upgrade)
    if access is None:
        raise HTTPException(status_code=409, detail="Its price changed meanwhile - please try again")
    return {"ok": True, "storyId": story_id, "access": access}


async def _sweep_quest_submissions(db) -> int:
    """Delete practice stories ($meta_quest true) whose 7 days of grace are over,
    with their review-stage images: they never reach the reviewers, so a quest
    can always finish. Lazily, when the review list is read (no background job
    on Cloud Run), like expired market offers. Each delete is conditional on
    the entry as read, so a resubmit in between survives. Returns how many."""
    now = datetime.now(timezone.utc)
    swept = 0
    cursor = db.twine_review.find(
        {"status": "submitted", "quest": True},
        {"address": 1, "storyId": 1, "status": 1, "lastUpdate": 1},
    )
    async for entry in cursor:
        if not _review_window_closed(entry, now):
            continue
        result = await db.twine_review.delete_one(
            {"address": entry["address"], "storyId": entry["storyId"], "status": "submitted", "quest": True,
             "lastUpdate": entry["lastUpdate"]}
        )
        if result.deleted_count:
            swept += 1
            try:
                twine_images.delete_stage(entry["address"], twine_images.STAGE_REVIEW, entry["storyId"])
            except Exception:
                pass  # best effort, as on Delete; scripts/cleanup_story_images.py finds leftovers
    return swept


@router.get("/twine-reviews")
async def list_twine_reviews():
    """Public list of all stories submitted for review, from every author.

    `lastUpdate` is refreshed on every submission, so it anchors the 7-day review
    window - resubmitting a story restarts the countdown. This is a read-only
    preview; opening/reviewing a submission happens via a separate gated UI.
    Practice stories past their 7 days are swept first (_sweep_quest_submissions);
    `quest` marks the others.
    """
    db = get_database()
    await _sweep_quest_submissions(db)
    # Only stories waiting for review; an approved entry is just a record (the
    # story itself is in twine_live).
    cursor = db.twine_review.find(
        {"status": "submitted"},
        {
            "_id": 0,
            "address": 1,
            "storyId": 1,
            "name": 1,
            "lastUpdate": 1,
            "status": 1,
            # Public, author-provided metadata only. privateMeta (PII) is never
            # projected here.
            "metadata": 1,
            "sceneCount": 1,
            "tags": 1,
            "coverImage": 1,
            # Only counted below: a warning names scenes and code, which would
            # give the story away.
            "warnings": 1,
            "held": 1,
            "hasCode": 1,
            "quest": 1,
            # Only whether there is one: Play on server or "add a TestCharacters scene".
            "testCharacters": 1,
            "testCharactersScene": 1,
        },
    )
    results = []
    async for doc in cursor:
        doc["warningCount"] = len(doc.pop("warnings", None) or [])
        doc["hasTestParty"] = _stored_test_party(doc) is not None
        doc.pop("testCharacters", None)
        doc.pop("testCharactersScene", None)
        doc["held"] = bool(doc.get("held"))
        doc["hasCode"] = bool(doc.get("hasCode"))
        doc["quest"] = bool(doc.get("quest"))  # a practice story: the Library marks it
        cover = doc.pop("coverImage", None)
        if cover:
            doc["imageUrl"] = twine_images.public_url(
                doc["address"], twine_images.STAGE_REVIEW, doc["storyId"], cover
            )
            doc["imageThumbUrl"] = twine_images.public_url(
                doc["address"], twine_images.STAGE_REVIEW, doc["storyId"], cover, thumb=True
            )
        results.append(doc)
    results.sort(key=lambda d: d.get("lastUpdate", ""), reverse=True)
    return results


@router.delete("/twine-reviews/{owner}/{story_id}")
async def delete_twine_review(
    owner: str, story_id: str, address: str = Depends(get_current_address)
):
    """Remove a waiting submission from the review queue (the Delete button on
    the review page): its author during the 7 days of grace, an admin at any
    time. Reviewers reject instead (reject_twine_review, which records why).

    Deletes the frozen twine_review doc and purges its review-stage images. The
    author's story in the editor (twine_stories) and their working create-stage
    images are left untouched - this only clears the submitted copy, and the
    author may submit again.
    """
    admin = await roles.is_admin(address)
    if not admin and address != owner:
        raise HTTPException(status_code=403, detail="Only the author or an admin may delete a submission")

    db = get_database()
    entry = await db.twine_review.find_one(
        {"address": owner, "storyId": story_id, "status": "submitted"},
        {"lastUpdate": 1, "status": 1},
    )
    if entry is None:
        raise HTTPException(status_code=404, detail="Review submission not found")
    if not admin and _review_window_closed(entry, datetime.now(timezone.utc)):
        raise HTTPException(
            status_code=409,
            detail="The 7 days of grace are over: the story waits for the reviewers, and only an admin may delete it now",
        )
    # Conditional on what was read: a resubmit in between (new lastUpdate)
    # leaves the new version alone - the author decides again on it.
    result = await db.twine_review.delete_one(
        {"address": owner, "storyId": story_id, "status": "submitted", "lastUpdate": entry["lastUpdate"]}
    )
    if result.deleted_count == 0:
        raise HTTPException(status_code=409, detail="The submission just changed - please try again")

    # Purge the frozen review-stage images (best-effort; the DB removal, which
    # takes the entry out of the queue, has already succeeded). The owner's
    # create-stage working images are never touched.
    try:
        twine_images.delete_stage(owner, twine_images.STAGE_REVIEW, story_id)
    except Exception:
        pass

    return {"ok": True, "owner": owner, "storyId": story_id}


class RejectReviewRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=2000, description="Why the story was rejected")


@router.post("/twine-reviews/{owner}/{story_id}/reject")
async def reject_twine_review(
    owner: str,
    story_id: str,
    payload: RejectReviewRequest,
    address: str = Depends(get_current_address),
):
    """Reject a submission (reviewer or admin only).

    Records a minimal line in twine_rejected (title, author name and wallet,
    tier, scene count, reason) for the public rejected list, then removes the submission
    from the queue exactly like delete_twine_review - which also unlocks the
    author to fix the story and submit it again. One doc per rejection, so a
    story rejected twice shows up twice. Like approval, only after the story's
    7 days (delete_twine_review: the author during the 7 days, an admin at any time).
    """
    if not await roles.is_reviewer(address):
        raise HTTPException(status_code=403, detail="Reviewer or admin only")

    reason = payload.reason.strip()
    if not reason:
        raise HTTPException(status_code=400, detail="A reason is required")

    db = get_database()
    key = {"address": owner, "storyId": story_id}

    async def reject():
        # One transaction: the submission leaves the queue and its rejection is
        # recorded together - two reviewers rejecting at once record it once.
        review = await db.twine_review.find_one(
            key, {"name": 1, "metadata": 1, "sceneCount": 1, "status": 1, "lastUpdate": 1}
        )
        if not review:
            return None
        refusal = _review_refusal(review, datetime.now(timezone.utc))
        if refusal:
            return refusal
        await db.twine_review.delete_one(key)
        metadata = review["metadata"]
        await db.twine_rejected.insert_one({
            "address": owner,
            "storyId": story_id,
            "title": metadata.get("meta_title") or review.get("name") or "Untitled",
            "author": metadata.get("meta_author"),
            "tier": metadata.get("meta_adventureTier"),
            "sceneCount": review["sceneCount"],
            "reason": reason,
            "rejectedAt": datetime.now(timezone.utc).isoformat(),
            "rejectedBy": address,
        })
        return True

    outcome = await run_in_transaction(reject)
    if outcome is None:
        raise HTTPException(status_code=404, detail="Review submission not found")
    if outcome is not True:
        raise HTTPException(status_code=409, detail=outcome)

    # Remove the submission's frozen review-stage images (images +
    # thumbnails under twine-images/{owner}/review/{storyId}/). The author's own
    # create-stage images and working copy stay, so they can fix and resubmit.
    try:
        twine_images.delete_stage(owner, twine_images.STAGE_REVIEW, story_id)
    except Exception as exc:
        # Best-effort: the story is already out of the queue. Logged so leftover
        # files in storage can be found and cleaned up.
        print(f"[reject] review images not deleted for {owner}/{story_id}: {type(exc).__name__}: {exc}")

    return {"ok": True, "owner": owner, "storyId": story_id}


@router.get("/twine-reviews/{owner}/{story_id}/story")
async def get_twine_review_story(
    owner: str, story_id: str, address: str = Depends(get_current_address)
):
    """A submission's frozen copy, for a reviewer to open in the story editor
    and test-play it (reviewer or admin only). The editor keeps it as a local
    review copy (twinejs-integrated src/util/review-copies.ts): never synced to
    the reviewer's cloud, never submitted, images from the owner's review
    stage. privateMeta isn't sent. testCharactersScene is the submission's
    TestCharacters scene as it was written (text, tags, place, size), which
    the editor puts back unchanged; a submission without one gets none. `edit`
    names the reviewers' last change, which Save review sends back.
    `hasTestParty`: the stored version can be played on the server (the
    review bar's Play on server); the party itself isn't sent."""
    if not await roles.is_reviewer(address):
        raise HTTPException(status_code=403, detail="Reviewer or admin only")
    db = get_database()
    review = await db.twine_review.find_one(
        {"address": owner, "storyId": story_id},
        {"_id": 0, "storyId": 1, "name": 1, "ifid": 1, "storyData": 1, "passages": 1,
         "testCharacters": 1, "testCharactersScene": 1, "lastUpdate": 1, "status": 1, "editedAt": 1},
    )
    if not review:
        raise HTTPException(status_code=404, detail="Review submission not found")
    edit = review.pop("editedAt", None)
    has_test_party = _stored_test_party(review) is not None
    review.pop("testCharacters", None)
    # Stored as it was submitted, so possibly before a rule existed: the editor
    # shows the problems and keeps Test and Play off for the copy until a Save
    # review passes (twinejs-integrated src/util/review-copies.ts). The
    # warnings never stop that; they are what the reviewer reads.
    check = _submission_check(review)
    return {
        "owner": owner, **review,
        "checkProblems": check["errors"],
        "checkWarnings": check["findings"],
        "held": check["held"],
        "hasCode": check["hasCode"],
        "edit": edit,
        "hasTestParty": has_test_party,
        # Until then its author may submit again, and is asked before that
        # replaces a reviewer's change.
        "graceOver": _review_window_closed(review, datetime.now(timezone.utc)),
    }


def _submission_check(review: dict) -> dict:
    """Today's story check on a stored submission: its name, scenes and story
    data. A submission made before a rule existed can fail it."""
    return _check_twine_syntax({
        "name": review.get("name"),
        "passages": review.get("passages") or [],
        "storyData": review.get("storyData") or {},
    })


_LIVE_ID_TAKEN = "Another live story already uses this story id"
_ALREADY_REVIEWED = "This story has already been reviewed"


def _review_refusal(review_doc: dict, now: datetime) -> Optional[str]:
    """Why a submission can't be reviewed (approved or rejected) now, or None
    if it can: only a story still waiting whose 7-day window has closed, so
    its author can no longer update it. It then waits with no time limit."""
    if review_doc.get("status") != "submitted":
        return _ALREADY_REVIEWED
    if not _review_window_closed(review_doc, now):
        return "The author can still update this story - review it once its 7 days have passed"
    return None


def _live_story_doc(review: dict, reviewer: str, now: str) -> dict:
    """The live copy of an approved submission. `_id` is the story id, so only
    one story per id can be live: its images sit under served/{storyId}/,
    which isn't per author. The review entry is deleted on approval, so
    privateMeta (reviewer message, email, real name, fallback wallet) moves
    here too - never sent to anyone, and never copied into a snapshot.

    `passages` is the story as players play it, with widgets and includes
    pasted in - what the check read on approval; `sourcePassages` the
    writer's own version, kept only when the two differ (platform fixes and
    Load live version start from it)."""
    played = _played_story(review.get("passages", []), review.get("storyData", {}))
    return {
        "_id": review["storyId"],
        "address": review["address"],
        "storyId": review["storyId"],
        "name": review.get("name", ""),
        "ifid": review.get("ifid", ""),
        "storyData": review.get("storyData", {}),
        "passages": played.passages,
        "sourcePassages": review.get("passages", []) if played.changed else None,
        "metadata": review.get("metadata", {}),
        "sceneCount": review.get("sceneCount"),
        "tags": review.get("tags", []),
        "coverImage": review.get("coverImage"),
        # Worked out from the text that goes live, as the check reads it today.
        "legendPoints": story_rules.check_story(
            played.passages, review.get("storyData", {}), played.sources
        ).legend_points,
        "testCharacters": review.get("testCharacters"),
        "testCharactersScene": review.get("testCharactersScene"),
        "privateMeta": review.get("privateMeta") or {},
        # Who changed the submission in review (Save review), kept with it.
        "reviewEdits": review.get("reviewEdits", []),
        "submittedAt": review.get("submittedAt"),
        "approvedAt": now,
        "approvedBy": reviewer,
    }


class ReviewSavePayload(TwineStoryPayload):
    baseEdit: Optional[str] = Field(None, max_length=40, description="The submission's `edit` when it was opened")
    replaceReviewEdit: Optional[str] = Field(
        None, max_length=40, description="Another reviewer's change (reviewChanges.edit) this save replaces knowingly"
    )


@router.put("/twine-reviews/{owner}/{story_id}")
async def save_twine_review(
    owner: str,
    story_id: str,
    payload: ReviewSavePayload,
    address: str = Depends(get_current_address),
):
    """Save a reviewer's edits to a submission (reviewer or admin only).

    The reviewer edits the submission in the editor as a review copy and saves
    it here (the editor's "Save review"); Approve then publishes this version.
    While the story waits for review, its author's 7 days included (2026-12-21,
    so a reviewer can help an author who asks): its author is told, and asked
    before a new submit replaces the edit. When another reviewer changed scenes
    since this copy was opened (`baseEdit`), the answer is `reviewerEdited` and
    nothing is saved, unless the save says to replace that. The edit passes the same checks as a
    submit, and its images must be in the submission's review stage (a reviewer
    adds one with upload_review_image). The submission stays the author's - its id, name, IFID and
    owner wallet are kept, and lastUpdate isn't touched, so the 7 days don't
    start again. Each save is recorded in reviewEdits (who, when, which scenes).

    The story's code never makes this request: the editor runs stories in a
    sealed frame without the reviewer's login (twinejs-integrated
    src/util/replace-dom.ts).
    """
    if not await roles.is_reviewer(address):
        raise HTTPException(status_code=403, detail="Reviewer or admin only")
    db = get_database()
    key = {"address": owner, "storyId": story_id}
    review = await db.twine_review.find_one(
        key, {"status": 1, "lastUpdate": 1, "submittedAt": 1, "name": 1, "ifid": 1, "editedAt": 1, "reviewEdits": 1,
              "passages": 1, "storyData": 1, "testCharactersScene": 1}
    )
    if not review:
        raise HTTPException(status_code=404, detail="Review submission not found")
    if review.get("status") != "submitted":
        raise HTTPException(status_code=409, detail=_ALREADY_REVIEWED)
    # Another reviewer's pictures aren't touched by this save, only their scenes.
    others = _review_changes(review, payload.baseEdit, not_by=address)
    if others and others["scenes"] and payload.replaceReviewEdit != others["edit"]:
        return {"ok": False, "owner": owner, "storyId": story_id, "status": "reviewerEdited", "reviewChanges": others}

    # The reviewer's copy has local ids of its own; the submission keeps the author's.
    doc = payload.model_dump(exclude={"baseEdit", "replaceReviewEdit"})
    story_data = _stored_story_data(doc.get("storyData") or {}, owner)
    doc.update({
        "address": owner, "storyId": story_id, "storyData": story_data,
        "name": review.get("name", ""), "ifid": review.get("ifid", ""),
    })

    result = _check_twine_syntax(doc)
    errors = result["errors"]
    passages = _without_test_characters(doc.get("passages", []))
    if not errors:
        errors.extend(await _story_store_problems(db, owner, story_id, passages, twine_images.STAGE_REVIEW))
    if errors:
        return _refused(errors, result, owner=owner, storyId=story_id)

    now = datetime.now(timezone.utc).isoformat()
    stored = {**doc, "passages": passages}
    edit = {
        "storyData": story_data,
        "passages": passages,
        "sizeBytes": len(json.dumps(stored, default=str).encode()),
        **_warning_fields(result),
        # The saved copy is the whole submission, its test party included:
        # checked, and the scene as the reviewer left it.
        "testCharacters": result.get("testCharacters"),
        "testCharactersScene": _test_characters_scene(doc.get("passages", [])),
        **_snapshot_fields(doc, passages),
        "editedAt": now,
        "editedBy": address,
    }
    record = {"by": address, "at": now, "scenes": _changed_scenes(review, edit)}

    async def save() -> bool:
        # Only the entry as read: still waiting, and not resubmitted, approved
        # or changed by a reviewer meanwhile.
        current = await db.twine_review.find_one(key, {"status": 1, "lastUpdate": 1, "editedAt": 1})
        if not current or any(current.get(f) != review.get(f) for f in ("status", "lastUpdate", "editedAt")):
            return False
        await db.twine_review.update_one(key, {"$set": edit, "$push": {"reviewEdits": record}})
        return True

    if not await run_in_transaction(save):
        raise HTTPException(status_code=409, detail="The submission changed meanwhile - please save again")
    return {"ok": True, "owner": owner, "storyId": story_id, "status": "submitted", "edit": now,
            "warnings": _warning_lines(result), "held": result["held"], "hasCode": result["hasCode"],
            # The saved version can be played on the server (the review bar's Play on server).
            "hasTestParty": _stored_test_party(edit) is not None}


async def _submission_for_images(owner: str, story_id: str, address: str) -> dict:
    """The waiting submission whose pictures a reviewer looks at or changes."""
    if not await roles.is_reviewer(address):
        raise HTTPException(status_code=403, detail="Reviewer or admin only")
    review = await get_database().twine_review.find_one(
        {"address": owner, "storyId": story_id, "status": "submitted"},
        {"status": 1, "lastUpdate": 1, "passages": 1},
    )
    if not review:
        raise HTTPException(status_code=404, detail="Review submission not found")
    return review


async def _record_image_change(owner: str, story_id: str, review: dict, address: str, change: str, name: str) -> None:
    """Keep who changed which picture with the submission, as for a Save review.
    editedAt moves too, so an Approve that already copied the pictures starts
    over (approve_twine_review)."""
    now = datetime.now(timezone.utc).isoformat()
    saved = await get_database().twine_review.update_one(
        {"address": owner, "storyId": story_id, "status": "submitted", "lastUpdate": review["lastUpdate"]},
        {"$set": {"editedAt": now, "editedBy": address},
         "$push": {"reviewEdits": {"by": address, "at": now, "image": name, "change": change}}},
    )
    if saved.modified_count != 1:
        raise HTTPException(status_code=409, detail="The submission changed meanwhile - please reload it")


@router.get("/twine-reviews/{owner}/{story_id}/images")
async def list_review_images(owner: str, story_id: str, address: str = Depends(get_current_address)):
    """A submission's pictures (review stage), for the Image Manager of a
    reviewer's copy: twine-images/{owner}/review/{story_id}/."""
    await _submission_for_images(owner, story_id, address)
    return twine_images.list_images(owner, twine_images.STAGE_REVIEW, story_id)


@router.post("/twine-reviews/{owner}/{story_id}/images")
async def upload_review_image(
    owner: str,
    story_id: str,
    file: UploadFile = File(...),
    thumb: Optional[UploadFile] = File(None),
    filename: Optional[str] = Form(None),
    address: str = Depends(get_current_address),
):
    """Add a picture to a submission, or replace the one of that name
    (reviewer or admin only, while it waits, like Save review). It is stored
    under the author's wallet and story id, never the reviewer's, and Approve
    copies it to the live story. It counts at once, without a Save review. The
    author's working pictures don't change: they load this version, or not."""
    review = await _submission_for_images(owner, story_id, address)
    saved = await store_uploaded_image(owner, twine_images.STAGE_REVIEW, story_id, file, thumb, filename)
    await _record_image_change(owner, story_id, review, address, "uploaded", saved["filename"])
    return saved


@router.delete("/twine-reviews/{owner}/{story_id}/images/{filename}")
async def delete_review_image(
    owner: str, story_id: str, filename: str, address: str = Depends(get_current_address)
):
    """Delete a picture from a submission (reviewer or admin only), once no
    scene of the submission as saved shows it. The author's own stays until
    they load this version."""
    review = await _submission_for_images(owner, story_id, address)
    safe = twine_images.sanitize_filename(filename)
    if safe in _collect_image_refs(review.get("passages") or []):
        raise HTTPException(
            status_code=409,
            detail=f"'{safe}' is still used in the submission: take it out of its scenes and use Save review first",
        )
    if not twine_images.delete_image(owner, twine_images.STAGE_REVIEW, story_id, safe):
        raise HTTPException(status_code=404, detail="Image not found")
    await _record_image_change(owner, story_id, review, address, "deleted", safe)
    return {"ok": True, "filename": safe}


def _approval_refusal(review: dict) -> Optional[str]:
    """Why a waiting submission can't go live as stored, or None. A practice
    story never does (also a real one whose author forgot the mark); what goes
    live passes today's story check, also a submission made before a rule
    existed (the reviewer fixes it and uses Save review); and it holds nothing
    the check can't follow once live - JavaScript, or what the platform can't
    play yet."""
    if _is_quest(review.get("passages") or []):
        return (
            f"This is a practice story (${_QUEST_VAR} true in StoryInit): it never goes live. "
            f"If it is meant as a real story, its author sets ${_QUEST_VAR} to false and submits it again."
        )
    check = _submission_check(review)
    problems = check["errors"]
    if problems:
        more = f" (and {len(problems) - 1} more)" if len(problems) > 1 else ""
        return (
            f"This submission fails the story check: {problems[0]}{more}. "
            "Open it in the editor, fix it and use Save review - or reject it if only "
            "its author can fix it (the story's name)."
        )
    if check["held"]:
        first = next(w for w in check["findings"] if w["kind"] in story_rules.HOLDING_KINDS)
        return (
            "This story waits until there are rules for what it uses - JavaScript or "
            f"something the platform can't play yet: {story_rules.finding_text(first)}. "
            "Leave it waiting, or fix it in the editor and use Save review."
        )
    return None


_APPROVE_FAILED = {
    "missing": (404, "Review submission not found"),
    "taken": (409, _LIVE_ID_TAKEN),
    "changed": (409, "The submission changed meanwhile - please try again"),
}


@router.post("/twine-reviews/{owner}/{story_id}/approve")
async def approve_twine_review(
    owner: str, story_id: str, address: str = Depends(get_current_address)
):
    """Approve a submission (reviewer or admin only): the story goes live.

    Only after its 7-day window. The review-stage images the story shows are
    copied to the served stage first (unused ones go with the submission,
    2026-12-21); then one transaction stores the live copy in
    twine_live (what adventures play, with who approved it and when) and
    deletes the review entry: twine_review holds only stories waiting for
    review, and twine_live keeps the story locked for its author. The
    review-stage images are removed last.
    """
    if not await roles.is_reviewer(address):
        raise HTTPException(status_code=403, detail="Reviewer or admin only")
    db = get_database()
    key = {"address": owner, "storyId": story_id}
    review = await db.twine_review.find_one(
        key, {"status": 1, "lastUpdate": 1, "submittedAt": 1, "editedAt": 1, "name": 1, "passages": 1, "storyData": 1}
    )
    if not review:
        raise HTTPException(status_code=404, detail="Review submission not found")
    refusal = _review_refusal(review, datetime.now(timezone.utc))
    if not refusal and await db.twine_live.find_one({"_id": story_id}, {"_id": 1}):
        refusal = _LIVE_ID_TAKEN
    refusal = refusal or _approval_refusal(review)
    if not refusal:
        # Reviewers may delete pictures: none that a scene shows may be missing.
        missing = _missing_image_problems(owner, story_id, review.get("passages") or [], twine_images.STAGE_REVIEW)
        if missing:
            refusal = f"{missing[0]}. Upload it under Images in the review copy, or take it out and use Save review."
    if refusal:
        raise HTTPException(status_code=409, detail=refusal)

    try:
        shown = _collect_image_refs(review.get("passages") or [])
        twine_images.copy_stage(owner, story_id, twine_images.STAGE_REVIEW, twine_images.STAGE_SERVED, shown)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not copy images for the live story: {exc}")

    async def approve() -> Optional[str]:
        # Read again inside the transaction, so everything decided here is current.
        current = await db.twine_review.find_one(key)
        if not current:
            return "missing"
        # A Save review since the check above (editedAt) would go live unchecked.
        if _review_refusal(current, datetime.now(timezone.utc)) or current.get("editedAt") != review.get("editedAt"):
            return "changed"
        if await db.twine_live.find_one({"_id": story_id}, {"_id": 1}):
            return "taken"
        live = _live_story_doc(current, address, datetime.now(timezone.utc).isoformat())
        await db.twine_live.insert_one(live)
        await db.twine_shelf.insert_one(_shelf_entry(live))
        # The whole story moves: twine_review holds only stories waiting for
        # review; twine_live keeps its author from submitting that id again.
        await db.twine_review.delete_one(key)
        return "approved"

    try:
        outcome = await run_in_transaction(approve)
    except DuplicateKeyError:
        outcome = "taken"
    if outcome != "approved":
        if outcome != "taken":
            # Nothing went live: drop the served copy again (best effort).
            try:
                twine_images.delete_stage(owner, twine_images.STAGE_SERVED, story_id)
            except Exception as exc:
                print(f"[approve] served images not removed for {owner}/{story_id}: {type(exc).__name__}: {exc}")
        status, detail = _APPROVE_FAILED[outcome]
        raise HTTPException(status_code=status, detail=detail)

    try:
        twine_images.delete_stage(owner, twine_images.STAGE_REVIEW, story_id)
    except Exception as exc:
        # Best effort: the story is live with its served images.
        print(f"[approve] review images not deleted for {owner}/{story_id}: {type(exc).__name__}: {exc}")

    return {"ok": True, "owner": owner, "storyId": story_id, "status": "approved"}


@router.get("/twine-rejected")
async def list_twine_rejected():
    """Public list of rejected stories, newest first - minimal fields only."""
    db = get_database()
    cursor = db.twine_rejected.find(
        {},
        {
            "_id": 0,
            "address": 1,
            "storyId": 1,
            "title": 1,
            "author": 1,
            "tier": 1,
            "sceneCount": 1,
            "reason": 1,
            "rejectedAt": 1,
        },
    ).sort("rejectedAt", -1).limit(500)
    return [doc async for doc in cursor]
