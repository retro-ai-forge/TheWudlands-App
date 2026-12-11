"""Adventures (backend.adventures): starting a run and stepping through it. The
routes are thin: the database is the only source of truth, so a reload that
lands on another container resumes through GET /me/adventures/{id}.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Dict, List, Optional
from backend import adventures
from backend import roles

from backend.routes.deps import get_current_address

router = APIRouter(prefix="/api/auth", tags=["adventures"])


class StartAdventureRequest(BaseModel):
    """Send a party of the caller's characters into a story."""

    storyAuthor: str = Field(..., description="Wallet address of the story's author")
    storyId: str = Field(..., description="The story to play")
    characterIds: List[str] = Field(..., description="The party, in marching order (front first)")
    leadId: Optional[str] = Field(None, description="The party lead; defaults to the first character")


class AdventureStepRequest(BaseModel):
    """One move from scene to scene, as the client saw it."""

    seq: int = Field(..., description="The step counter the client last received")
    fromPassage: str = Field(..., description="The scene being left")
    toPassage: str = Field(..., description="The scene being entered")
    vars: Dict = Field(
        default_factory=dict,
        description="SugarCube State.variables after entering toPassage (server vars $char/$lead are ignored)",
    )


def _adventure_http_error(exc: adventures.AdventureError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.post("/me/adventures")
async def start_my_adventure(
    payload: StartAdventureRequest, address: str = Depends(get_current_address)
):
    """Start an adventure. Returns the new session, ready to play from its start passage.

    Admins only until the engine replaces today's step API, which trusts the
    browser (ARCHITECTURE.md "Today's adventure API"): with a live story
    anyone could read every scene through GET .../story, step straight to an
    ending, or get a paid run back by stepping to LastResort. No page calls
    this yet; the gate keeps the API from opening with the first approval."""
    if not await roles.is_admin(address):
        raise HTTPException(status_code=403, detail="Adventures are not open yet")
    try:
        return await adventures.start_adventure(
            address, payload.storyAuthor, payload.storyId, payload.characterIds, payload.leadId
        )
    except adventures.AdventureError as exc:
        raise _adventure_http_error(exc)


@router.get("/me/adventures")
async def list_my_adventures(address: str = Depends(get_current_address)):
    """The caller's running adventures - who is in which story, without variables.

    Also finishes or undoes anything a crashed request left half done.
    """
    return {"adventures": await adventures.list_adventures(address)}


@router.get("/me/adventures/{session_id}")
async def get_my_adventure(session_id: str, address: str = Depends(get_current_address)):
    """Full state of one adventure (passage, vars, serverVars, members) to resume it."""
    try:
        return await adventures.get_adventure(address, session_id)
    except adventures.AdventureError as exc:
        raise _adventure_http_error(exc)


@router.get("/me/adventures/{session_id}/story")
async def get_my_adventure_story(session_id: str, address: str = Depends(get_current_address)):
    """The pinned story version (storyData + passages) this adventure plays."""
    try:
        return await adventures.get_adventure_story(address, session_id)
    except adventures.AdventureError as exc:
        raise _adventure_http_error(exc)


@router.post("/me/adventures/{session_id}/step")
async def step_my_adventure(
    session_id: str, payload: AdventureStepRequest, address: str = Depends(get_current_address)
):
    """Record a move to the next scene.

    409 = the client's state is stale (another tab, a lost reply, a finished
    run); the response's `current` is the state to resync to. Reaching an
    ending returns status "done" with the outcome.
    """
    try:
        return await adventures.record_step(
            address, session_id, payload.seq, payload.fromPassage, payload.toPassage, payload.vars
        )
    except adventures.StepConflict as exc:
        raise HTTPException(
            status_code=409, detail={"message": str(exc), "current": exc.view}
        )
    except adventures.AdventureError as exc:
        raise _adventure_http_error(exc)
