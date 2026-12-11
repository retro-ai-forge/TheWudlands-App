"""What a character does: foraging, eating, crafting, equipping.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import List, Optional
from backend import food, foraging
from backend.equipment import equip_item, equip_item_from_pool, unequip_item
from backend.crafting import finish_craft, CraftRefused, start_craft
from backend.players import get_player

from backend.routes.deps import get_current_address
from backend.routes.models import PlayerDataResponse

router = APIRouter(prefix="/api/auth", tags=["actions"])


class StartForageRequest(BaseModel):
    missionId: str = Field(..., description="Foraging mission id (see GET .../foraging - each site's mission.id)")


def _foraging_http_error(exc: "foraging.ForagingError") -> HTTPException:
    return HTTPException(status_code=exc.status, detail=str(exc))


@router.get("/me/characters/{character_id}/foraging")
async def get_foraging_route(character_id: str, address: str = Depends(get_current_address)):
    """The character's foraging sites (one per resource family its
    professions cover, each with a suggested mission and its remaining
    pool), plus any trip in progress and the last trip's finds."""
    try:
        return await foraging.get_foraging_state(address, character_id)
    except foraging.ForagingError as exc:
        raise _foraging_http_error(exc)


@router.post("/me/characters/{character_id}/foraging/start")
async def start_foraging_route(
    character_id: str, payload: StartForageRequest, address: str = Depends(get_current_address)
):
    """Send the character on a timed foraging trip. Collect with .../foraging/finish once it's back."""
    try:
        return await foraging.start_forage(address, character_id, payload.missionId)
    except foraging.ForagingError as exc:
        raise _foraging_http_error(exc)


@router.post("/me/characters/{character_id}/foraging/finish")
async def finish_foraging_route(character_id: str, address: str = Depends(get_current_address)):
    """Collect a returned trip - the finds go to the shared vault. Returns {result, state}."""
    try:
        return await foraging.finish_forage(address, character_id)
    except foraging.ForagingError as exc:
        raise _foraging_http_error(exc)


class ForgetSiteRequest(BaseModel):
    familyId: str = Field(..., description="The site's resource family (see GET .../foraging - each site's familyId)")


@router.post("/me/characters/{character_id}/foraging/forget")
async def forget_foraging_site_route(
    character_id: str, payload: ForgetSiteRequest, address: str = Depends(get_current_address)
):
    """Give up a foraging site for good - what it still holds is gone for the slot. Returns the state."""
    try:
        return await foraging.forget_site(address, character_id, payload.familyId)
    except foraging.ForagingError as exc:
        raise _foraging_http_error(exc)


class EatRequest(BaseModel):
    """One unit of preserved food to eat, and where it's taken from."""

    itemId: str = Field(..., description="Concrete food id, e.g. jerky_2")
    location: str = Field(..., description="'home' | 'camp' | 'backpack' | 'saddlepack' | 'cart'")


@router.post("/me/characters/{character_id}/eat", response_model=PlayerDataResponse)
async def eat_route(character_id: str, payload: EatRequest, address: str = Depends(get_current_address)):
    """Eat one unit of preserved food (backend.food.eat_preserved): it heals
    lost points in its group. The meal is on the character as meals.last."""
    try:
        await food.eat_preserved(address, character_id, payload.itemId, payload.location)
    except food.FoodError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))
    return (await get_player(address, character_id)).to_dict()


class CraftItemRequest(BaseModel):
    """Which tier of a recipe's output to craft, and how many units in one batch."""

    tier: int = Field(..., gt=0, description="Tier of the item to craft")
    count: int = Field(1, ge=1, description="How many units to craft in one batch - ingredients scale, the timer doesn't")


@router.post("/me/characters/{character_id}/craft/{family_id}/start", response_model=PlayerDataResponse)
async def start_craft_route(
    character_id: str, family_id: str, payload: CraftItemRequest, address: str = Depends(get_current_address)
):
    """
    Begins crafting `family_id` at the given tier for one of the player's
    characters: checks ingredients/tool/blueprint against the player's
    shared vault, transfers whatever's needed onto the character, and
    starts a timer, its length scaled by the recipe's own raw-material
    cost (see `backend.crafting._craft_chain_duration_seconds`), returned as the
    character's `activeCraft.readyAt`. The output isn't produced yet - call
    `.../craft/finish` once that timer elapses.
    """
    try:
        player = await start_craft(address, character_id, family_id, payload.tier, payload.count)
    except CraftRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if player is None:
        raise HTTPException(status_code=404, detail="Character not found")

    return player.to_dict()


@router.post("/me/characters/{character_id}/craft/finish", response_model=PlayerDataResponse)
async def finish_craft_route(character_id: str, address: str = Depends(get_current_address)):
    """
    Completes one of the player's character's in-progress craft, once its
    `activeCraft.readyAt` timer has elapsed. The crafted output lands in
    the player's shared vault, not on the character directly - check it
    out afterward.
    """
    try:
        player = await finish_craft(address, character_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if player is None:
        raise HTTPException(status_code=404, detail="No craft in progress on that character, or its timer isn't up yet")

    return player.to_dict()


class EquipItemRequest(BaseModel):
    """Which body slot(s) to equip an item instance into."""

    slots: List[str] = Field(..., description="One slot for an ordinary item, or both for a twoHanded item")
    amount: Optional[int] = Field(None, description="For stackable balance items: how many to equip (default 1)")
    location: Optional[str] = Field(None, description="Source bucket for balance equips: home, backpack, saddlepack, cart")


@router.post("/me/characters/{character_id}/items/{instance_id}/equip")
async def equip_item_route(
    character_id: str, instance_id: str, payload: EquipItemRequest, address: str = Depends(get_current_address)
):
    """Equip one of a character's own item instances into `slots` - also doubles as the reslot action for an already-equipped instance (e.g. swap hands, move a dagger to its Girdle slot)."""
    try:
        result = await equip_item(address, character_id, instance_id, payload.slots, amount=payload.amount, from_location=payload.location)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if result is None:
        raise HTTPException(status_code=404, detail="No matching instance on that character, or slot(s) occupied")

    return {"ok": True}


@router.post(
    "/me/characters/{character_id}/items/{instance_id}/equip-from-pool", response_model=PlayerDataResponse
)
async def equip_item_from_pool_route(
    character_id: str, instance_id: str, payload: EquipItemRequest, address: str = Depends(get_current_address)
):
    """Equip one item instance straight from the player's shared vault into `slots`, without routing through the backpack."""
    try:
        player = await equip_item_from_pool(address, character_id, instance_id, payload.slots, amount=payload.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if player is None:
        raise HTTPException(status_code=404, detail="No matching instance in the shared vault, or slot(s) occupied")

    return player.to_dict()


class UnequipItemRequest(BaseModel):
    """Optional explicit move destination - omit for the automatic in-adventure-driven vault/home choice."""

    destination: Optional[str] = Field(
        None,
        description='"backpack" or "saddlepack" to skip the automatic vault/home choice and stay on this character',
    )
    amount: Optional[int] = Field(None, description="For stackable balance items: how many to unequip (default all)")


@router.post("/me/characters/{character_id}/items/{instance_id}/unequip")
async def unequip_item_route(
    character_id: str,
    instance_id: str,
    payload: Optional[UnequipItemRequest] = None,
    address: str = Depends(get_current_address),
):
    """
    Unequip one of a character's item instances. With no body (or an
    empty one), the destination is automatic - home while the character
    is in_adventure, the shared vault otherwise (see unequip_item). Pass
    {"destination": "backpack"} or {"destination": "saddlepack"} to send
    it straight to one of this character's own carry locations instead.
    """
    try:
        result = await unequip_item(address, character_id, instance_id, payload.destination if payload else None, amount=payload.amount if payload else None)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="No matching equipped instance on that character")

    return {"ok": True}
