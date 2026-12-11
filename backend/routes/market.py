"""The trade market (backend.market): barter offers between players.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Dict, List, Optional
from backend import key_accounts, market
from backend.players import get_player

from backend.routes.deps import get_current_address
from backend.routes.models import PlayerDataResponse

router = APIRouter(prefix="/api/auth", tags=["market"])


class MarketAskRequest(BaseModel):
    itemId: str
    qty: int = Field(..., gt=0)
    minCondition: Optional[int] = Field(None, description="Condition-tracked asks only: 4 new .. 1 broken")


class MarketOfferRequest(BaseModel):
    instanceIds: List[str] = Field(default_factory=list)
    balances: Dict[str, int] = Field(default_factory=dict)
    ask: MarketAskRequest


_OFFER_GONE = "This offer is no longer available"


@router.get("/market/offers")
async def list_market_offers(
    familyId: Optional[str] = None,
    tiers: Optional[str] = None,
    after: Optional[str] = None,
    limit: int = market.PAGE_SIZE,
    address: str = Depends(get_current_address),
):
    """Other players' open offers, newest first, `limit` (at most the page
    size) at a time; `pages` holds the cursors of the following pages.
    `tiers` ("1,3") keeps offers giving goods of those tiers."""
    await market.sweep_expired()
    tier_list = [int(t) for t in (tiers or "").split(",") if t.strip().isdigit() and 1 <= int(t) <= 6]
    return await market.list_offers(
        address,
        family_id=familyId,
        after=after,
        limit=max(1, min(limit, market.PAGE_SIZE)),
        tiers=tier_list or None,
    )


@router.get("/market/my-offers")
async def list_my_market_offers(address: str = Depends(get_current_address)):
    await market.sweep_expired(address)
    return {"offers": await market.my_offers(address), "maxOpen": market.MAX_OPEN_OFFERS}


@router.post("/me/characters/{character_id}/market/offers", response_model=PlayerDataResponse)
async def create_market_offer(
    character_id: str,
    payload: MarketOfferRequest,
    address: str = Depends(get_current_address),
):
    if await key_accounts.has_no_wallet(address):
        raise HTTPException(status_code=403, detail=key_accounts.WALLET_NEEDED_MARKET)
    await market.sweep_expired(address)
    try:
        offer = await market.create_offer(
            address, character_id, payload.instanceIds, payload.balances, payload.ask.model_dump()
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if offer is None:
        raise HTTPException(status_code=404, detail="No matching character")
    return (await get_player(address, character_id)).to_dict()


@router.post("/me/characters/{character_id}/market/offers/{offer_id}/accept", response_model=PlayerDataResponse)
async def accept_market_offer(character_id: str, offer_id: str, address: str = Depends(get_current_address)):
    if await key_accounts.has_no_wallet(address):
        raise HTTPException(status_code=403, detail=key_accounts.WALLET_NEEDED_MARKET)
    try:
        done = await market.accept_offer(address, character_id, offer_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not done:
        raise HTTPException(status_code=409, detail=_OFFER_GONE)
    return (await get_player(address, character_id)).to_dict()


@router.post("/market/offers/{offer_id}/cancel", response_model=PlayerDataResponse)
async def cancel_market_offer(offer_id: str, address: str = Depends(get_current_address)):
    if not await market.cancel_offer(address, offer_id):
        raise HTTPException(status_code=409, detail=_OFFER_GONE)
    return (await get_player(address)).to_dict()


@router.post("/market/offers/{offer_id}/delete")
async def delete_closed_market_offer(offer_id: str, address: str = Depends(get_current_address)):
    """Removes one of the caller's sold, cancelled or expired offers from "My offers"."""
    if not await market.delete_closed_offer(address, offer_id):
        raise HTTPException(status_code=409, detail=_OFFER_GONE)
    return {"ok": True}
