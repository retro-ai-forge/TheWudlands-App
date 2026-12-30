"""Test runs (backend.test_runs): a submitted story played on engine-test by
its author or a reviewer, with its test party and no effects. The routes are
thin; a run is addressed by the story (owner and story id), since each tester
has at most one test run per story.

A click based on an older state of the run gets 409 with the run as it is now
(`detail.view`); a call engine-test didn't take, even when asked again, gets
503 and changes nothing: the page says so and the tester tries again.
"""

from typing import List, Literal, Optional, Union

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend import engine_client, test_runs
from backend.routes.deps import get_current_address

router = APIRouter(prefix="/api/auth", tags=["test runs"])

BUSY = "Too many threads on the loom at once. Your choice wasn't woven: try it again in a moment."


class LabelChoice(BaseModel):
    label: str = Field(..., min_length=1, max_length=300)


class HandleChoice(BaseModel):
    handle: str = Field(..., pattern=r"^h\d{1,3}$")


class StepRequest(BaseModel):
    seq: int = Field(..., ge=0, description="The step counter the page last got")
    choice: Union[LabelChoice, HandleChoice]
    picks: List[str] = Field(default_factory=list, max_length=50, description="The texts picked in the scene's inputs")


class CheckRequest(BaseModel):
    seq: int = Field(..., ge=0, description="The step counter the page last got")
    label: str = Field(..., min_length=1, max_length=300, description="The check's text, as the scene shows it")
    heroId: Optional[str] = Field(None, max_length=20, description="Who tries a pick check")


class NewLeadRequest(BaseModel):
    seq: int = Field(..., ge=0)
    heroId: str = Field(..., max_length=20)


class SeqRequest(BaseModel):
    seq: int = Field(..., ge=0)


class JumpRequest(BaseModel):
    seq: int = Field(..., ge=0)
    scene: str = Field(..., min_length=1, max_length=300, description="The name of the scene to jump to")


class VariableRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=101, description="$door or $quest.stage")
    value: str = Field(..., min_length=1, max_length=1010, description='A number, true or false, or "text" in quotes')


class LeadRequest(BaseModel):
    heroId: str = Field(..., max_length=20)


class EquipmentRequest(BaseModel):
    heroId: str = Field(..., max_length=20)
    add: Optional[str] = Field(None, max_length=80, description="An item id with its tier, like rope_2")
    remove: Optional[str] = Field(None, max_length=80)
    rune: bool = Field(False, description="A rune bound to the soul (rune_mind_3), not an item carried")


class BreakAnswersRequest(BaseModel):
    answer: Literal["walls", "dead_word", "torn_pages", "false_promise", "other"]
    note: Optional[str] = Field(None, max_length=test_runs.BREAK_NOTE_MAX)


async def _do(action):
    try:
        return await action
    except test_runs.TestRunConflict as exc:
        raise HTTPException(status_code=409, detail={"message": str(exc), "view": exc.view})
    except test_runs.EngineBusy:
        raise HTTPException(status_code=503, detail=BUSY)
    except test_runs.TestRunError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
    except engine_client.EngineNotSet:
        raise HTTPException(status_code=503, detail="Test runs aren't set up on this server")


def _story(owner: str, story_id: str) -> None:
    if len(owner) > 100 or len(story_id) > 200:
        raise HTTPException(status_code=404, detail="No such story")


@router.get("/me/test-runs/{owner}/{story_id}")
async def get_test_run(owner: str, story_id: str, address: str = Depends(get_current_address)):
    """The caller's test run of the story, as it is (404 when there is none)."""
    _story(owner, story_id)
    return await _do(test_runs.view(address, owner, story_id))


@router.post("/me/test-runs/{owner}/{story_id}")
async def start_test_run(owner: str, story_id: str, address: str = Depends(get_current_address)):
    """Start a test run of a submitted story, or start again (the caller's
    running test run of it is replaced). The story's author and reviewers only."""
    _story(owner, story_id)
    return await _do(test_runs.start(address, owner, story_id))


@router.delete("/me/test-runs/{owner}/{story_id}")
async def end_test_run(owner: str, story_id: str, address: str = Depends(get_current_address)):
    """End: the caller's ended test run of the story is deleted, so the next
    Play on server starts a new one (409 while it still goes on)."""
    _story(owner, story_id)
    return await _do(test_runs.end(address, owner, story_id))


@router.post("/me/test-runs/{owner}/{story_id}/step")
async def step_test_run(
    owner: str, story_id: str, payload: StepRequest, address: str = Depends(get_current_address)
):
    """A click on one of the scene's choices, with what is picked in its inputs."""
    _story(owner, story_id)
    return await _do(test_runs.step(address, owner, story_id, payload.seq, payload.choice.model_dump(), payload.picks))


@router.post("/me/test-runs/{owner}/{story_id}/check")
async def check_test_run(
    owner: str, story_id: str, payload: CheckRequest, address: str = Depends(get_current_address)
):
    """Take a skill check of the scene: the server rolls it with the test party."""
    _story(owner, story_id)
    return await _do(test_runs.check(address, owner, story_id, payload.seq, payload.label, payload.heroId))


@router.post("/me/test-runs/{owner}/{story_id}/check/lead")
async def check_lead_test_run(
    owner: str, story_id: str, payload: NewLeadRequest, address: str = Depends(get_current_address)
):
    """The lead fell in a check: name the new lead, and the run goes on."""
    _story(owner, story_id)
    return await _do(test_runs.choose_lead(address, owner, story_id, payload.seq, payload.heroId))


@router.post("/me/test-runs/{owner}/{story_id}/run-away")
async def run_away_test_run(
    owner: str, story_id: str, payload: SeqRequest, address: str = Depends(get_current_address)
):
    _story(owner, story_id)
    return await _do(test_runs.run_away(address, owner, story_id, payload.seq))


@router.post("/me/test-runs/{owner}/{story_id}/jump")
async def jump_test_run(
    owner: str, story_id: str, payload: JumpRequest, address: str = Depends(get_current_address)
):
    """Jump to any scene a player can be shown, the story's variables as they
    are (422 when there is no such scene, or the scene can't take the jump: the
    run stays where it was)."""
    _story(owner, story_id)
    return await _do(test_runs.jump(address, owner, story_id, payload.seq, payload.scene))


@router.post("/me/test-runs/{owner}/{story_id}/variable")
async def variable_test_run(
    owner: str, story_id: str, payload: VariableRequest, address: str = Depends(get_current_address)
):
    """Set a story variable, new or overwritten, from the next click on (422:
    a name or value it can't take, or one of the platform's values)."""
    _story(owner, story_id)
    return await _do(test_runs.set_variable(address, owner, story_id, payload.name, payload.value))


@router.post("/me/test-runs/{owner}/{story_id}/lead")
async def lead_test_run(
    owner: str, story_id: str, payload: LeadRequest, address: str = Depends(get_current_address)
):
    _story(owner, story_id)
    return await _do(test_runs.set_lead(address, owner, story_id, payload.heroId))


@router.post("/me/test-runs/{owner}/{story_id}/equipment")
async def equipment_test_run(
    owner: str, story_id: str, payload: EquipmentRequest, address: str = Depends(get_current_address)
):
    """Add an item or a bound rune to a test hero or take one away, from the next scene on."""
    _story(owner, story_id)
    return await _do(test_runs.change_equipment(
        address, owner, story_id, payload.heroId, add=payload.add, remove=payload.remove, rune=payload.rune
    ))


@router.post("/me/test-runs/{owner}/{story_id}/break")
async def break_test_run(
    owner: str, story_id: str, payload: SeqRequest, address: str = Depends(get_current_address)
):
    """Break the thread: the test run ends, with what it did so far."""
    _story(owner, story_id)
    return await _do(test_runs.break_thread(address, owner, story_id, payload.seq))


@router.post("/me/test-runs/{owner}/{story_id}/break/answers")
async def break_answers_test_run(
    owner: str, story_id: str, payload: BreakAnswersRequest, address: str = Depends(get_current_address)
):
    """What frayed the thread (may be skipped)."""
    _story(owner, story_id)
    return await _do(test_runs.break_answers(address, owner, story_id, payload.answer, payload.note))
