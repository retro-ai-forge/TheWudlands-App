"""The quests (backend.tutorials): progress, steps, claiming stars and the
editor's Quest check.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Optional
from backend.db import get_database
from backend import tutorials
from backend import twine_images

from backend.routes.deps import get_current_address, get_editor_address
from backend.submission import (
    _check_twine_syntax,
    _missing_image_problems,
    _warning_lines,
    _without_test_characters,
)

router = APIRouter(prefix="/api/auth", tags=["tutorials"])


class TutorialStepRequest(BaseModel):
    """The tutorial step the page is showing (tutorials.json ids)."""
    tutorial: str = Field(min_length=1, max_length=100)
    step: str = Field(min_length=1, max_length=100)


class TutorialFinishRequest(BaseModel):
    """A Finish button: the story the editor has open, if the step reads one."""
    storyId: Optional[str] = Field(default=None, max_length=200)


async def _tutorial_attempt(address: str, tutorial_id: str, step_id: str, story_id: Optional[str]) -> dict:
    try:
        return await tutorials.attempt(address, tutorial_id, step_id, story_id)
    except tutorials.UnknownTutorial as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/me/tutorials")
async def get_my_tutorials(address: str = Depends(get_current_address)):
    """The player's tutorial progress (the backend/tutorials package)."""
    return await tutorials.progress(address)


class TutorialClaimRequest(BaseModel):
    """The hero whose star map is open."""
    characterId: str = Field(min_length=1, max_length=100)


@router.post("/me/tutorials/claim")
async def claim_tutorial_stars(payload: TutorialClaimRequest, address: str = Depends(get_current_address)):
    """A hero's star map: every waiting quest star goes to this hero at once
    (tutorials.claim_open_stars)."""
    try:
        return await tutorials.claim_open_stars(address, payload.characterId)
    except tutorials.HeroCannotClaim as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/me/tutorials/{tutorial_id}/reset")
async def reset_tutorial(tutorial_id: str, address: str = Depends(get_current_address)):
    """Start an unfinished tutorial over (tutorials.reset): its steps, remembered
    story and ids are forgotten. Answers with the progress."""
    try:
        return await tutorials.reset(address, tutorial_id)
    except tutorials.UnknownTutorial as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except tutorials.TutorialFinished as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.post("/me/tutorials/{tutorial_id}/steps/{step_id}")
async def finish_tutorial_step(
    tutorial_id: str, step_id: str,
    payload: Optional[TutorialFinishRequest] = None,
    address: str = Depends(get_current_address),
):
    """A tutorial page's Finish button: check the step, earn it if it is the
    player's next one (tutorials.attempt)."""
    return await _tutorial_attempt(address, tutorial_id, step_id, payload.storyId if payload else None)


@router.post("/me/twine-stories/{story_id}/check")
async def check_twine_story(
    story_id: str,
    payload: Optional[TutorialStepRequest] = None,
    address: str = Depends(get_editor_address),
):
    """The tutorial's "Tutorial check".

    With the step the tutorial page shows (`{tutorial, step}`): that step's own
    check on this story (tutorials.attempt - it earns the step when it is the
    player's next one), answered in the same shape plus `tutorial`, the
    attempt's answer. Early steps read only what they teach, not StoryInit.

    Without: the submit check on the saved working copy, and nothing else - no
    review entry, no image copy, no wallet needed, and a story already in
    review or live may be checked too. `ok` means the story's text would pass
    a submit (warnings may still make it wait). The account's own rules (one
    free story per author, the review window) belong to a real submit and are
    not checked here."""
    if payload is not None:
        attempt = await _tutorial_attempt(address, payload.tutorial, payload.step, story_id)
        return {
            "ok": attempt["passed"],
            "storyId": story_id,
            "status": "passed" if attempt["passed"] else "rejected",
            "errors": attempt["problems"],
            "warnings": [],
            "tutorial": attempt,
        }
    db = get_database()
    doc = await db.twine_stories.find_one(
        {"address": address, "storyId": story_id},
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Story not found — save to cloud first")

    result = _check_twine_syntax(doc)
    errors = result["errors"]
    if not errors:
        errors.extend(_missing_image_problems(
            address, story_id, _without_test_characters(doc.get("passages", [])),
            twine_images.STAGE_CREATE,
        ))
    return {
        "ok": not errors,
        "storyId": story_id,
        "status": "rejected" if errors else "passed",
        "errors": errors,
        "warnings": _warning_lines(result),
        "held": result["held"],
        "hasCode": result["hasCode"],
    }
