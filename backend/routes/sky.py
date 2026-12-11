"""The sky of souls (backend.sky): a player's star map and gifts, the admins' test
outcomes and the Stories tab's try runs.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from datetime import datetime, timezone
from typing import Literal, Optional
import hashlib
import json
from pathlib import Path
from backend.db import get_database
from backend import gifts, sky, story_genres, story_history
from backend import roles

from backend.routes.deps import get_current_address

router = APIRouter(prefix="/api/auth", tags=["sky"])


@router.get("/me/sky")
async def get_my_sky(address: str = Depends(get_current_address)):
    """The sky of souls: every hero's life star, the deleted ones too, and the story stars."""
    return await sky.get_sky(address)


@router.get("/me/gifts")
async def get_my_gifts(address: str = Depends(get_current_address)):
    """The gifts of the sky no hero has claimed yet (backend/gifts.py), with whether this
    account may claim them (a key account needs a wallet first) and how long a key account
    keeps one."""
    return await gifts.waiting(address)


class GiftClaimRequest(BaseModel):
    """A gift (its constellation, as `GET /me/gifts` names it) for one hero."""
    giftId: str = Field(min_length=1, max_length=200)
    characterId: str = Field(min_length=1, max_length=100)


@router.post("/me/gifts/claim")
async def claim_my_gift(payload: GiftClaimRequest, address: str = Depends(get_current_address)):
    """One gift to one of the player's living heroes; exactly one claim wins."""
    try:
        return await gifts.claim(address, payload.giftId, payload.characterId)
    except gifts.GiftRefused as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))


class SkyTestRequest(BaseModel):
    """A made-up outcome for the star map."""
    characterId: str
    # Which test story: the same id always means the same star. It is shown as the title.
    storyId: str = Field(min_length=1, max_length=100)
    # The region of a new one; a story that has its star keeps it.
    genre: str
    # "ran": ran away - silver on the star map like "alive", worded "ran" (sky.RESULTS).
    result: Literal["success", "alive", "ran", "died"]


@router.post("/me/sky/test")
async def add_my_sky_test(payload: SkyTestRequest, address: str = Depends(get_current_address)):
    """Admins only: one of the caller's heroes "lives" a test story, so the star map can
    be tried before adventures open. Changes nothing but the caller's own map."""
    if not await roles.is_admin(address):
        raise HTTPException(status_code=403, detail="Only admins can add test outcomes")
    if not story_genres.is_genre(payload.genre):
        raise HTTPException(status_code=400, detail="Unknown genre")
    title = payload.storyId.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Enter an id")
    if not await get_database().characters.find_one({"address": address, "id": payload.characterId}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Character not found")
    # Hashed: what is typed may hold dots or dollar signs, which a database key can't.
    story_id = sky.TEST_PREFIX + hashlib.sha256(title.lower().encode()).hexdigest()[:16]
    if not await sky.record(address, story_id, title, [payload.genre.strip().lower()], {payload.characterId: payload.result}):
        raise HTTPException(status_code=409, detail="No star for this story: its genre has no region")
    # Each test outcome also uses one of the hero's 52 adventure weeks and joins their last
    # runs, so the stats page's weeks bar and run dots can be tried. Nothing else writes
    # `weeksUsed` or `recentRuns` yet: adventures will once they count weeks and record their
    # endings (ARCHITECTURE.md). A test, so no transaction.
    hero = await _record_test_run(address, payload.characterId, story_id, payload.result)
    return {**await sky.get_sky(address), **hero}


class SkyFillRequest(BaseModel):
    """Fill a region's large set with test stories, so it opens."""
    characterId: str
    # The region: the one of this genre.
    genre: str
    # Every test story's result; none: a random one each (success fills figures gold: a gift).
    result: Optional[Literal["success", "alive", "ran", "died"]] = None


@router.post("/me/sky/test/fill")
async def fill_my_sky_test(payload: SkyFillRequest, address: str = Depends(get_current_address)):
    """Admins only: test stories with random results take every free star of the large set
    of the genre's region, so the region opens and the opening can be tried. Changes nothing
    but the caller's own map (no weeks, no runs)."""
    if not await roles.is_admin(address):
        raise HTTPException(status_code=403, detail="Only admins can add test outcomes")
    genre = payload.genre.strip().lower()
    if not story_genres.is_genre(genre):
        raise HTTPException(status_code=400, detail="Unknown genre")
    if not await get_database().characters.find_one({"address": address, "id": payload.characterId}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Character not found")
    added = await sky.fill_tests(address, payload.characterId, genre, payload.result)
    return {**await sky.get_sky(address), "added": added}


TEST_WEEKS_PER_YEAR = 52


RECENT_RUNS = 13


async def _record_test_run(address: str, character_id: str, story_id: str, result: str) -> dict:
    db = get_database()
    doc = await db.characters.find_one({"address": address, "id": character_id}, {"weeksUsed": 1, "recentRuns": 1}) or {}
    weeks = min(TEST_WEEKS_PER_YEAR, int(doc.get("weeksUsed") or 0) + 1)
    at = datetime.now(timezone.utc).isoformat()
    run = {"result": result, "at": at, "test": True}
    runs = (list(doc.get("recentRuns") or []) + [run])[-RECENT_RUNS:]
    await db.characters.update_one(
        {"address": address, "id": character_id},
        {"$set": {"weeksUsed": weeks, "recentRuns": runs}},
    )
    # How the hero ended the test story, as an adventure keeps it (adventures._release_character).
    ending = {"ending": "success" if result == "success" else "failure", "ran": result == "ran", "died": result == "died", "at": at}
    await story_history.record_ending(db, address, character_id, story_id, at, ending, test=True)
    return {"weeksUsed": weeks, "recentRuns": runs}


@router.delete("/me/sky/test")
async def clear_my_sky_tests(address: str = Depends(get_current_address)):
    """Admins only: take the test stories off the caller's star map again."""
    if not await roles.is_admin(address):
        raise HTTPException(status_code=403, detail="Only admins can clear test outcomes")
    await sky.forget_test_runs(address)
    return {**await sky.get_sky(address), "weeksUsed": 0}


# The Stories tab's try runs (backend/data/try-runs.json "open"): while open, every player
# can "live" a made-up story with a hero - Start Adventure, then Success, Failure, Ran away or
# Died - so stars, openings, gifts, the trial timer and claiming can be tried before real
# adventures. Test stories (sky.TEST_PREFIX, ids as the admins' test buttons make them), so
# scripts/reset_try_runs.py takes all of it back for every player.
TRY_RUNS_OPEN: bool = json.loads((Path(__file__).parent.parent / "data" / "try-runs.json").read_text())["open"]


class TryRunRequest(BaseModel):
    """How a hero's made-up adventure ended."""
    characterId: str = Field(min_length=1, max_length=100)
    # The story's name: the same name is the same story (and star) again.
    title: str = Field(min_length=1, max_length=100)
    # Its region, for a new one; a story with its star keeps it.
    genre: str
    # success; alive = came back without success (a failure); ran = ran away; died = a red star
    # (the hero doesn't really die).
    result: Literal["success", "alive", "ran", "died"]
    # As `$meta_access` free: one star per player ever. Off: a paid story.
    free: bool = False


@router.post("/me/sky/try")
async def try_my_story(payload: TryRunRequest, address: str = Depends(get_current_address)):
    """A try run's end (TRY_RUNS_OPEN, else admins only): the story's star through the real
    `sky.record` (openings, gifts, the free-story rule), and like a test outcome a week used,
    a run dot and the story's ending on the hero. `star` false: a free story whose one star
    for this player is gone - the run still counts."""
    if not TRY_RUNS_OPEN and not await roles.is_admin(address):
        raise HTTPException(status_code=403, detail="Try runs are closed")
    genre = payload.genre.strip().lower()
    if not story_genres.is_genre(genre):
        raise HTTPException(status_code=400, detail="Unknown genre")
    title = payload.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Name the story")
    if not await get_database().characters.find_one({"address": address, "id": payload.characterId}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Character not found")
    story_id = sky.TEST_PREFIX + hashlib.sha256(title.lower().encode()).hexdigest()[:16]
    star = await sky.record(
        address, story_id, title, [genre], {payload.characterId: payload.result},
        access="free" if payload.free else "paid",
    )
    hero = await _record_test_run(address, payload.characterId, story_id, payload.result)
    return {**await sky.get_sky(address), **hero, "star": star}
