"""What a character does: eating, crafting, equipping, binding runes, putting blueprint chips together, reading tomes.
"""

from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel, Field

from backend import chips, food, runes, tomes
from backend.crafting import CraftRefused, finish_craft, start_craft
from backend.equipment import equip_item, equip_item_from_pool, unequip_item
from backend.players import get_player
from backend.routes.deps import get_current_address
from backend.routes.models import PlayerDataResponse

router = APIRouter(prefix="/api/auth", tags=["actions"])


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
    """Which body slot(s) to equip an item into."""

    slots: List[str] = Field(..., description="One slot for an ordinary item, or both for a twoHanded item")
    amount: Optional[int] = Field(None, ge=1, description="Units of a stacking balance item to equip (default 1)")
    location: Optional[str] = Field(None, description="For units of a balance: the bag, home or camp to take them from first")


@router.post("/me/characters/{character_id}/items/{instance_id}/equip", response_model=PlayerDataResponse)
async def equip_item_route(
    character_id: str, instance_id: str, payload: EquipItemRequest, address: str = Depends(get_current_address)
):
    """Equip one of a character's own items into `slots` - also moves a worn one to other slots (swap hands, a dagger to the Girdle)."""
    try:
        player = await equip_item(address, character_id, instance_id, payload.slots, amount=payload.amount, from_location=payload.location)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No such item on that character")
    return player.to_dict()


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
        raise HTTPException(status_code=404, detail="No such item in the shared vault")
    return player.to_dict()


class UnequipItemRequest(BaseModel):
    """Where a worn item goes."""

    destination: str = Field(..., description='"backpack", "saddlepack", "cart", "home" or "camp"')
    amount: Optional[int] = Field(None, ge=1, description="Units of a worn stack to take off (default all)")


@router.post("/me/characters/{character_id}/items/{instance_id}/unequip", response_model=PlayerDataResponse)
async def unequip_item_route(
    character_id: str, instance_id: str, payload: UnequipItemRequest, address: str = Depends(get_current_address)
):
    """Take a worn item off into a bag, home or camp (backend.equipment.unequip_item)."""
    try:
        player = await unequip_item(address, character_id, instance_id, payload.destination, amount=payload.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No such worn item on that character")
    return player.to_dict()


class RuneRequest(BaseModel):
    """The rune to bind, or the one the player saw in the place they break it out of."""

    itemId: str = Field(..., description="Concrete rune id, e.g. rune_mind_3")


@router.post("/me/characters/{character_id}/runes/{place}/bind", response_model=PlayerDataResponse)
async def bind_rune_route(
    character_id: str,
    payload: RuneRequest,
    place: int = Path(..., ge=1, le=10, description="The place's number on the soul page"),
    address: str = Depends(get_current_address),
):
    """Bind a rune from home, the camp or a bag to a free place of the soul (backend.runes.bind_rune)."""
    try:
        player = await runes.bind_rune(address, character_id, place, payload.itemId)
    except runes.RuneRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Character not found")
    return player.to_dict()


@router.post("/me/characters/{character_id}/runes/{place}/break", response_model=PlayerDataResponse)
async def break_rune_route(
    character_id: str,
    payload: RuneRequest,
    place: int = Path(..., ge=1, le=10, description="The place's number on the soul page"),
    address: str = Depends(get_current_address),
):
    """Break a bound rune out of its place, which destroys it (backend.runes.break_rune)."""
    try:
        player = await runes.break_rune(address, character_id, place, payload.itemId)
    except runes.RuneRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Character not found")
    return player.to_dict()


class ChipsRequest(BaseModel):
    """The blueprint's chip, and the higher ones that fill up the set."""

    itemId: str = Field(..., description="Concrete chip id, e.g. chip_anvil_3: its tier is the blueprint's")
    higher: Dict[str, int] = Field(default_factory=dict, description="The chips of higher tiers the player agreed to use up, id -> count")


@router.post("/me/characters/{character_id}/blueprints/join-chips", response_model=PlayerDataResponse)
async def join_chips_route(character_id: str, payload: ChipsRequest, address: str = Depends(get_current_address)):
    """Put a set of blueprint chips together: they are used up and the hero knows the blueprint (backend.chips.join_chips)."""
    try:
        player = await chips.join_chips(address, character_id, payload.itemId, payload.higher)
    except chips.ChipsRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Character not found")
    return player.to_dict()


class TomeRequest(BaseModel):
    """The tome to read."""

    itemId: str = Field(..., description="Concrete tome id, e.g. tome_soul_2: its tier gives the points")


@router.post("/me/characters/{character_id}/read-tome", response_model=PlayerDataResponse)
async def read_tome_route(character_id: str, payload: TomeRequest, address: str = Depends(get_current_address)):
    """Read a tome: it is used up and each attribute of its group rises for good (backend.tomes.read_tome)."""
    try:
        player = await tomes.read_tome(address, character_id, payload.itemId)
    except tomes.TomeRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Character not found")
    return player.to_dict()
