"""The sky of souls (backend.sky): a player's star map and gifts.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from backend import gifts, sky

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
