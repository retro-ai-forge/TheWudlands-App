"""Submitting a story, the review queue, a reviewer's copy, saving, approving and
rejecting, and the Library's shelf of live stories.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from datetime import datetime, timezone
from typing import Optional
import json
from pymongo.errors import DuplicateKeyError
from backend.db import get_database, run_in_transaction
from backend import key_accounts
from backend import story_rules
from backend import twine_images, roles

from backend.routes.deps import get_current_address
from backend.routes.stories import TwineStoryPayload
from backend.submission import (
    _LIVE_STORY_LOCKED,
    _QUEST_VAR,
    _check_twine_syntax,
    _count_playable_scenes,
    _is_quest,
    _played_story,
    _review_window_closed,
    _snapshot_fields,
    _store_review_entry,
    _stored_story_data,
    _story_store_problems,
    _submit_refusal,
    _warning_lines,
    _without_test_characters,
)

router = APIRouter(prefix="/api/auth", tags=["reviews"])


@router.post("/me/twine-stories/{story_id}/submit")
async def submit_twine_story_for_review(
    story_id: str, address: str = Depends(get_current_address)
):
    """Run syntax checks on a Twine story and store a snapshot in twine_review."""
    if await key_accounts.has_no_wallet(address):
        raise HTTPException(status_code=403, detail=key_accounts.WALLET_NEEDED_SUBMIT)
    db = get_database()
    doc = await db.twine_stories.find_one(
        {"address": address, "storyId": story_id},
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Story not found — save to cloud first")

    # Checked before anything else - in particular before the image copy below,
    # which would otherwise overwrite the frozen review images.
    existing_review = await db.twine_review.find_one(
        {"address": address, "storyId": story_id},
        {"status": 1, "lastUpdate": 1, "submittedAt": 1},
    )
    refusal = _submit_refusal(existing_review, datetime.now(timezone.utc))
    # A live story id is taken for good, whatever became of its review entry.
    if not refusal and await db.twine_live.find_one({"_id": story_id}, {"_id": 1}):
        refusal = _LIVE_STORY_LOCKED
    if refusal:
        raise HTTPException(status_code=409, detail=refusal)

    result = _check_twine_syntax(doc)
    errors = result["errors"]

    # Text verification first. If the story text itself is invalid, reject now —
    # before touching images.
    if errors:
        return {
            "ok": False,
            "storyId": story_id,
            "status": "rejected",
            "errors": errors,
            "warnings": _warning_lines(result),
        }

    # Everything from here on works on the story without its editor-only test
    # party: TestCharacters is never stored, so it never reaches a played story.
    story_passages = _without_test_characters(doc.get("passages", []))

    errors.extend(await _story_store_problems(
        db, address, story_id, story_passages, twine_images.STAGE_CREATE
    ))

    if errors:
        return {
            "ok": False,
            "storyId": story_id,
            "status": "rejected",
            "errors": errors,
            "warnings": _warning_lines(result),
        }

    now = datetime.now(timezone.utc).isoformat()

    # Stamp the submitter's wallet into the story metadata (overwriting any
    # existing value), so the review and serving pipelines know the owner and can
    # resolve images under twine-images/{wallet}/.../{storyId}.
    await db.twine_stories.update_one(
        {"address": address, "storyId": story_id},
        {"$set": {"storyData.wallet": address}},
    )
    # The submission keeps only the storyData fields the platform knows.
    story_data = _stored_story_data(doc.get("storyData") or {}, address)

    # Freeze a copy of the author's images into the review stage. Done before
    # writing the review doc so a storage failure doesn't leave a review without
    # its images.
    try:
        twine_images.copy_stage(
            address, story_id, twine_images.STAGE_CREATE, twine_images.STAGE_REVIEW
        )
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Could not copy images for review: {exc}"
        )

    # Copy the text: build and store the frozen review snapshot.
    passages_list = story_passages

    review_doc = {
        "address": address,
        "storyId": story_id,
        "name": doc.get("name", ""),
        "ifid": doc.get("ifid", ""),
        # lastUpdate is set to now on every submission, so it marks the last
        # change to the review entry and anchors the 7-day review countdown -
        # resubmitting restarts the timer.
        "lastUpdate": now,
        "storyData": story_data,
        "passages": passages_list,
        "sizeBytes": doc.get("sizeBytes", 0),
        "submittedAt": now,
        "status": "submitted",
        **_warning_fields(result),
        # The test party, checked above: a field of its own, never a scene.
        "testCharacters": result.get("testCharacters"),
        **_snapshot_fields(doc, passages_list),
    }

    await _store_review_entry(db, address, story_id, review_doc)

    return {
        "ok": True,
        "storyId": story_id,
        "status": "submitted",
        "warnings": _warning_lines(result),
        "held": result["held"],
        "hasCode": result["hasCode"],
    }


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
        cover = doc.pop("coverImage", None)
        story_id = doc.get("storyId", "")
        doc["cover"] = (
            {
                "thumb": twine_images.public_url("", twine_images.STAGE_SERVED, story_id, cover, thumb=True),
                "full": twine_images.public_url("", twine_images.STAGE_SERVED, story_id, cover),
            }
            if cover
            else None
        )
        stories.append(doc)
    return stories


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
        {"address": 1, "storyId": 1, "status": 1, "lastUpdate": 1, "submittedAt": 1},
    )
    async for entry in cursor:
        if not _review_window_closed(entry, now):
            continue
        unchanged = {
            field: entry[field] if field in entry else {"$exists": False}
            for field in ("lastUpdate", "submittedAt")
        }
        result = await db.twine_review.delete_one(
            {"address": entry["address"], "storyId": entry["storyId"], "status": "submitted", "quest": True,
             **unchanged}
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
        },
    )
    results = []
    async for doc in cursor:
        doc["warningCount"] = len(doc.pop("warnings", None) or [])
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
        {"lastUpdate": 1, "submittedAt": 1, "status": 1},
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
    unchanged = {
        field: entry[field] if field in entry else {"$exists": False}
        for field in ("lastUpdate", "submittedAt")
    }
    result = await db.twine_review.delete_one(
        {"address": owner, "storyId": story_id, "status": "submitted", **unchanged}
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

    waiting = await db.twine_review.find_one(
        {"address": owner, "storyId": story_id}, {"status": 1, "lastUpdate": 1, "submittedAt": 1}
    )
    if not waiting:
        raise HTTPException(status_code=404, detail="Review submission not found")
    refusal = _review_refusal(waiting, datetime.now(timezone.utc))
    if refusal:
        raise HTTPException(status_code=409, detail=refusal)

    async def reject() -> Optional[bool]:
        # One transaction: the submission leaves the queue and its rejection
        # is recorded together - two reviewers rejecting at once record it
        # once (the second finds nothing left to reject).
        review = await db.twine_review.find_one(
            {"address": owner, "storyId": story_id},
            {"name": 1, "metadata": 1, "sceneCount": 1, "passages": 1,
             "status": 1, "lastUpdate": 1, "submittedAt": 1},
        )
        if not review:
            return None
        if _review_refusal(review, datetime.now(timezone.utc)):
            return False  # changed since the check above
        if (await db.twine_review.delete_one({"address": owner, "storyId": story_id})).deleted_count != 1:
            return None

        metadata = review.get("metadata") or {}
        scene_count = review.get("sceneCount")
        if scene_count is None:
            scene_count = _count_playable_scenes(review.get("passages", []))

        await db.twine_rejected.insert_one({
            "address": owner,
            "storyId": story_id,
            "title": metadata.get("meta_title") or review.get("name") or "Untitled",
            "author": metadata.get("meta_author"),
            "tier": metadata.get("meta_adventureTier"),
            "sceneCount": scene_count,
            "reason": reason,
            "rejectedAt": datetime.now(timezone.utc).isoformat(),
            "rejectedBy": address,
        })
        return True

    outcome = await run_in_transaction(reject)
    if outcome is None:
        raise HTTPException(status_code=404, detail="Review submission not found")
    if outcome is False:
        raise HTTPException(status_code=409, detail="The submission changed meanwhile - please try again")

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
    stage. privateMeta isn't sent. testCharacters is the submission's test
    party, which the editor puts back as a TestCharacters scene."""
    if not await roles.is_reviewer(address):
        raise HTTPException(status_code=403, detail="Reviewer or admin only")
    db = get_database()
    review = await db.twine_review.find_one(
        {"address": owner, "storyId": story_id},
        {"_id": 0, "storyId": 1, "name": 1, "ifid": 1, "storyData": 1,
         "passages": 1, "testCharacters": 1, "lastUpdate": 1, "status": 1},
    )
    if not review:
        raise HTTPException(status_code=404, detail="Review submission not found")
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


def _review_refusal(review_doc: dict, now: datetime) -> Optional[str]:
    """Why a submission can't be reviewed (approved or rejected) now, or None
    if it can: only a story still waiting whose 7-day window has closed, so
    its author can no longer update it. It then waits with no time limit."""
    if review_doc.get("status") != "submitted":
        return "This story has already been reviewed"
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
        # Worked out from the text that goes live (older entries lack it).
        "legendPoints": story_rules.check_story(
            played.passages, review.get("storyData", {}), played.sources
        ).legend_points,
        "testCharacters": review.get("testCharacters"),
        "privateMeta": review.get("privateMeta") or {},
        # Who changed the submission in review (Save review), kept with it.
        "reviewEdits": review.get("reviewEdits", []),
        "submittedAt": review.get("submittedAt"),
        "approvedAt": now,
        "approvedBy": reviewer,
    }


@router.put("/twine-reviews/{owner}/{story_id}")
async def save_twine_review(
    owner: str,
    story_id: str,
    payload: TwineStoryPayload,
    address: str = Depends(get_current_address),
):
    """Save a reviewer's edits to a submission (reviewer or admin only).

    The reviewer edits the submission in the editor as a review copy and saves
    it here (the editor's "Save review"); Approve then publishes this version.
    Only while the story waits for review, like approving: after its 7 days, so
    its author can't overwrite the edit. The edit passes the same checks as a
    submit, and its images must be in the frozen review stage (a review copy
    can't add any). The submission stays the author's - its id, name, IFID and
    owner wallet are kept, and lastUpdate isn't touched, so the 7 days don't
    start again. Each save is recorded in reviewEdits (who, when).

    The story's code never makes this request: the editor runs stories in a
    sealed frame without the reviewer's login (twinejs-integrated
    src/util/replace-dom.ts).
    """
    if not await roles.is_reviewer(address):
        raise HTTPException(status_code=403, detail="Reviewer or admin only")
    db = get_database()
    key = {"address": owner, "storyId": story_id}
    review = await db.twine_review.find_one(
        key, {"status": 1, "lastUpdate": 1, "submittedAt": 1, "name": 1, "ifid": 1}
    )
    if not review:
        raise HTTPException(status_code=404, detail="Review submission not found")
    refusal = _review_refusal(review, datetime.now(timezone.utc))
    if refusal:
        raise HTTPException(status_code=409, detail=refusal)

    # The reviewer's copy has local ids of its own; the submission keeps the author's.
    doc = payload.model_dump()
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
        return {"ok": False, "owner": owner, "storyId": story_id, "status": "rejected",
                "errors": errors, "warnings": _warning_lines(result)}

    now = datetime.now(timezone.utc).isoformat()
    stored = {**doc, "passages": passages}
    edit = {
        "storyData": story_data,
        "passages": passages,
        "sizeBytes": len(json.dumps(stored, default=str).encode()),
        **_warning_fields(result),
        # The saved copy is the whole submission, its test party included.
        "testCharacters": result.get("testCharacters"),
        **_snapshot_fields(doc, passages),
        "editedAt": now,
        "editedBy": address,
    }
    # Only the entry as read: still waiting, not resubmitted or approved meanwhile.
    current = {**key, "status": "submitted"}
    if review.get("lastUpdate"):
        current["lastUpdate"] = review["lastUpdate"]
    saved = await db.twine_review.update_one(
        current, {"$set": edit, "$push": {"reviewEdits": {"by": address, "at": now}}}
    )
    if saved.modified_count != 1:
        raise HTTPException(status_code=409, detail="The submission changed meanwhile - please reload it")
    return {"ok": True, "owner": owner, "storyId": story_id, "status": "submitted",
            "warnings": _warning_lines(result), "held": result["held"], "hasCode": result["hasCode"]}


@router.post("/twine-reviews/{owner}/{story_id}/approve")
async def approve_twine_review(
    owner: str, story_id: str, address: str = Depends(get_current_address)
):
    """Approve a submission (reviewer or admin only): the story goes live.

    Only after its 7-day window. The review-stage images are copied to the
    served stage first; then one transaction stores the live copy in
    twine_live (what adventures play, with who approved it and when) and
    deletes the review entry: twine_review holds only stories waiting for
    review, and twine_live keeps the story locked for its author. The
    review-stage images are removed last.
    """
    if not await roles.is_reviewer(address):
        raise HTTPException(status_code=403, detail="Reviewer or admin only")
    db = get_database()
    key = {"address": owner, "storyId": story_id}

    review = await db.twine_review.find_one(key, {"status": 1, "lastUpdate": 1, "submittedAt": 1})
    if not review:
        raise HTTPException(status_code=404, detail="Review submission not found")
    refusal = _review_refusal(review, datetime.now(timezone.utc))
    if refusal:
        raise HTTPException(status_code=409, detail=refusal)
    if await db.twine_live.find_one({"_id": story_id}, {"_id": 1}):
        raise HTTPException(status_code=409, detail=_LIVE_ID_TAKEN)
    # What goes live passes today's story check, also a submission made before
    # it existed: the reviewer fixes it in the editor and uses Save review.
    stored = await db.twine_review.find_one(key, {"name": 1, "passages": 1, "storyData": 1})
    # A practice story never goes live - also one whose author forgot the mark in a real story.
    if _is_quest((stored or {}).get("passages") or []):
        raise HTTPException(
            status_code=409,
            detail=f"This is a practice story (${_QUEST_VAR} true in StoryInit): it never goes live. "
            f"If it is meant as a real story, its author sets ${_QUEST_VAR} to false and submits it again.",
        )
    check = _submission_check(stored or {})
    problems = check["errors"]
    if problems:
        more = f" (and {len(problems) - 1} more)" if len(problems) > 1 else ""
        raise HTTPException(
            status_code=409,
            detail=f"This submission fails the story check: {problems[0]}{more}. "
            "Open it in the editor, fix it and use Save review - or reject it if only "
            "its author can fix it (the story's name).",
        )
    # A story with JavaScript, or something the platform can't play yet, waits
    # until there are rules: the check can't follow what it does once live.
    if check["held"]:
        first = next(w for w in check["findings"] if w["kind"] in story_rules.HOLDING_KINDS)
        raise HTTPException(
            status_code=409,
            detail="This story waits until there are rules for what it uses - JavaScript or "
            f"something the platform can't play yet: {story_rules.finding_text(first)}. "
            "Leave it waiting, or fix it in the editor and use Save review.",
        )

    try:
        twine_images.copy_stage(owner, story_id, twine_images.STAGE_REVIEW, twine_images.STAGE_SERVED)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not copy images for the live story: {exc}")

    async def approve() -> Optional[str]:
        # Read again inside the transaction, so everything decided here is current.
        current = await db.twine_review.find_one(key)
        if not current:
            return "missing"
        if _review_refusal(current, datetime.now(timezone.utc)):
            return "changed"
        if await db.twine_live.find_one({"_id": story_id}, {"_id": 1}):
            return "taken"
        now = datetime.now(timezone.utc).isoformat()
        live = _live_story_doc(current, address, now)
        await db.twine_live.insert_one(live)
        await db.twine_shelf.insert_one(_shelf_entry(live))
        # The whole story moves: twine_review holds only stories waiting for
        # review. Who approved it and when is on the live copy; twine_live
        # also keeps its author from submitting that story id again.
        moved = await db.twine_review.delete_one({**key, "status": "submitted"})
        if moved.deleted_count != 1:
            return None  # changed meanwhile: rolls the live copy back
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
        if outcome == "missing":
            raise HTTPException(status_code=404, detail="Review submission not found")
        if outcome == "taken":
            raise HTTPException(status_code=409, detail=_LIVE_ID_TAKEN)
        raise HTTPException(status_code=409, detail="The submission changed meanwhile - please try again")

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
