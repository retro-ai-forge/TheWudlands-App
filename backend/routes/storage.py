"""Moving, destroying and salvaging items between the vault, a character's home or
camp and the carried backpack, saddlepack and cart (backend.players).
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Dict, List, Literal, Optional
from backend.storage import (
    check_in_item_balance,
    check_in_item_instance,
    check_out_item_balance,
    check_out_item_instance,
    destroy_character_item_balance,
    destroy_character_item_instance,
    destroy_item_balance,
    destroy_item_instance,
    move_all_storage_to_bags,
    preview_home_salvage,
    salvage_home,
    bulk_move_vault,
    move_storage_item_to_container,
    move_container_item_to_storage,
    move_container_item,
    load_balance_from_storage,
    unload_balance_to_storage,
    move_container_balance,
    bulk_move_storage,
    destroy_all_storage,
)

from backend.routes.deps import get_current_address
from backend.routes.models import PlayerDataResponse

router = APIRouter(prefix="/api/auth", tags=["storage"])


class TransferAmountRequest(BaseModel):
    """How much of a resource/tool to move between a character and the player's shared vault."""

    amount: int = Field(..., gt=0, description="Quantity to transfer - must be positive")


class ItemBalanceLocationAmountRequest(BaseModel):
    """How much of a character's own flat itemBalances row to act on, and
    which of its two possible buckets (see ItemDetailPopup's own
    `location` prop) to actually target - there's no instance to read the
    real location off of the way an item instance's own row carries it."""

    amount: int = Field(..., gt=0, description="Quantity to move - must be positive")
    location: Literal["home", "camp", "backpack", "saddlepack", "cart"] = Field(
        "home", description="Which of the character's own itemBalances buckets to act on"
    )


@router.post("/me/characters/{character_id}/tools/{tool_id}/check-in", response_model=PlayerDataResponse)
async def check_in_tool_route(
    character_id: str, tool_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    """Move `amount` of `tool_id` from one of the player's characters back into the shared vault."""
    try:
        player = await check_in_item_balance(address, character_id, tool_id, payload.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough on that character")

    return player.to_dict()


@router.post("/me/characters/{character_id}/items/{instance_id}/vault-to-home")
async def check_out_item_instance_to_home_route(
    character_id: str,
    instance_id: str,
    address: str = Depends(get_current_address),
):
    """Move one item instance from the player's shared pool into a character's home (no capacity limit)."""
    try:
        result = await check_out_item_instance(address, character_id, instance_id, "home")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not result:
        raise HTTPException(status_code=404, detail="No matching instance in the shared vault")
    return {"ok": True}


@router.post("/me/characters/{character_id}/items/{instance_id}/to-vault", response_model=PlayerDataResponse)
async def check_in_item_instance_route(character_id: str, instance_id: str, address: str = Depends(get_current_address)):
    """Move one item instance from a character's backpack/saddlepack/home back into the player's shared pool."""
    player = await check_in_item_instance(address, character_id, instance_id)
    if player is None:
        raise HTTPException(status_code=404, detail="No matching instance on that character")

    return player.to_dict()


@router.post("/me/characters/{character_id}/items/{instance_id}/home-to-backpack", response_model=PlayerDataResponse)
async def move_home_item_to_backpack_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_storage_item_to_container(address, character_id, instance_id, "home", "backpack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching home instance on that character")
    return player.to_dict()


@router.post("/me/characters/{character_id}/items/{instance_id}/home-to-saddlepack", response_model=PlayerDataResponse)
async def move_home_item_to_saddlepack_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_storage_item_to_container(address, character_id, instance_id, "home", "saddlepack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching home instance on that character")
    return player.to_dict()


@router.post("/me/characters/{character_id}/items/{instance_id}/backpack-to-home", response_model=PlayerDataResponse)
async def move_backpack_item_to_home_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item_to_storage(address, character_id, instance_id, "backpack", "home")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching backpacked instance on that character")
    return player.to_dict()


@router.post("/me/characters/{character_id}/items/{instance_id}/backpack-to-saddlepack", response_model=PlayerDataResponse)
async def move_backpack_item_to_saddlepack_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item(address, character_id, instance_id, "backpack", "saddlepack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching backpacked instance on that character")
    return player.to_dict()


@router.post("/me/characters/{character_id}/items/{instance_id}/saddlepack-to-backpack", response_model=PlayerDataResponse)
async def move_saddlepack_item_to_backpack_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item(address, character_id, instance_id, "saddlepack", "backpack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching saddlepacked instance on that character")
    return player.to_dict()


@router.post("/me/characters/{character_id}/items/{instance_id}/saddlepack-to-home", response_model=PlayerDataResponse)
async def move_saddlepack_item_to_home_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item_to_storage(address, character_id, instance_id, "saddlepack", "home")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching saddlepacked instance on that character")
    return player.to_dict()


@router.post("/me/characters/{character_id}/items/{instance_id}/cart-to-home", response_model=PlayerDataResponse)
async def move_cart_item_to_home_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item_to_storage(address, character_id, instance_id, "cart", "home")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching cart instance on that character")
    return player.to_dict()


@router.post("/me/characters/{character_id}/items/{instance_id}/cart-to-backpack", response_model=PlayerDataResponse)
async def move_cart_item_to_backpack_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item(address, character_id, instance_id, "cart", "backpack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching cart instance on that character")
    return player.to_dict()


@router.post("/me/characters/{character_id}/items/{instance_id}/cart-to-saddlepack", response_model=PlayerDataResponse)
async def move_cart_item_to_saddlepack_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item(address, character_id, instance_id, "cart", "saddlepack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching cart instance on that character")
    return player.to_dict()


@router.post("/me/characters/{character_id}/items/{instance_id}/home-to-cart", response_model=PlayerDataResponse)
async def move_home_item_to_cart_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    """Move one item instance from home into a character's cart."""
    try:
        player = await move_storage_item_to_container(address, character_id, instance_id, "home", "cart")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if player is None:
        raise HTTPException(status_code=404, detail="No matching home instance on that character")
    return player.to_dict()


@router.post("/me/characters/{character_id}/items/{instance_id}/backpack-to-cart", response_model=PlayerDataResponse)
async def move_backpack_item_to_cart_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item(address, character_id, instance_id, "backpack", "cart")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if player is None:
        raise HTTPException(status_code=404, detail="No matching backpack instance on that character")
    return player.to_dict()


@router.post("/me/characters/{character_id}/items/{instance_id}/saddlepack-to-cart", response_model=PlayerDataResponse)
async def move_saddlepack_item_to_cart_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item(address, character_id, instance_id, "saddlepack", "cart")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if player is None:
        raise HTTPException(status_code=404, detail="No matching saddlepack instance on that character")
    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/vault-to-home", response_model=PlayerDataResponse
)
async def check_out_item_balance_to_home_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    """Move `amount` of `item_id` from the player's shared vault into this character's home (no capacity limit)."""
    try:
        player = await check_out_item_balance(address, character_id, item_id, payload.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the shared vault")

    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/to-vault", response_model=PlayerDataResponse
)
async def check_in_item_balance_route(
    character_id: str,
    item_id: str,
    payload: ItemBalanceLocationAmountRequest,
    address: str = Depends(get_current_address),
):
    """Move `amount` of `item_id` from one of the player's characters (home or backpack) back into the shared vault."""
    try:
        player = await check_in_item_balance(
            address, character_id, item_id, payload.amount, location=payload.location
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough on that character")

    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/home-to-backpack", response_model=PlayerDataResponse
)
async def load_item_balance_to_backpack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await load_balance_from_storage(address, character_id, item_id, payload.amount, "home", "backpack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in home")
    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/backpack-to-home", response_model=PlayerDataResponse
)
async def unload_item_balance_from_backpack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await unload_balance_to_storage(address, character_id, item_id, payload.amount, "backpack", "home")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the backpack")
    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/home-to-saddlepack", response_model=PlayerDataResponse
)
async def load_item_balance_to_saddlepack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await load_balance_from_storage(address, character_id, item_id, payload.amount, "home", "saddlepack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in home")
    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/saddlepack-to-home", response_model=PlayerDataResponse
)
async def unload_item_balance_from_saddlepack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await unload_balance_to_storage(address, character_id, item_id, payload.amount, "saddlepack", "home")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the saddlepack")
    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/backpack-to-saddlepack", response_model=PlayerDataResponse
)
async def move_item_balance_backpack_to_saddlepack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_balance(address, character_id, item_id, payload.amount, "backpack", "saddlepack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the backpack")
    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/saddlepack-to-backpack", response_model=PlayerDataResponse
)
async def move_item_balance_saddlepack_to_backpack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_balance(address, character_id, item_id, payload.amount, "saddlepack", "backpack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the saddlepack")
    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/home-to-cart", response_model=PlayerDataResponse
)
async def load_item_balance_to_cart_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await load_balance_from_storage(address, character_id, item_id, payload.amount, "home", "cart")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in home")
    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/backpack-to-cart", response_model=PlayerDataResponse
)
async def move_item_balance_backpack_to_cart_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_balance(address, character_id, item_id, payload.amount, "backpack", "cart")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the backpack")
    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/saddlepack-to-cart", response_model=PlayerDataResponse
)
async def move_item_balance_saddlepack_to_cart_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_balance(address, character_id, item_id, payload.amount, "saddlepack", "cart")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the saddlepack")
    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/cart-to-home", response_model=PlayerDataResponse
)
async def unload_item_balance_from_cart_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await unload_balance_to_storage(address, character_id, item_id, payload.amount, "cart", "home")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the cart")
    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/cart-to-backpack", response_model=PlayerDataResponse
)
async def move_item_balance_cart_to_backpack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_balance(address, character_id, item_id, payload.amount, "cart", "backpack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the cart")
    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/cart-to-saddlepack", response_model=PlayerDataResponse
)
async def move_item_balance_cart_to_saddlepack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_balance(address, character_id, item_id, payload.amount, "cart", "saddlepack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the cart")
    return player.to_dict()


@router.post("/me/characters/{character_id}/items/{instance_id}/destroy", response_model=PlayerDataResponse)
async def destroy_item_instance_route(character_id: str, instance_id: str, address: str = Depends(get_current_address)):
    """Permanently delete one item instance from the player's shared vault."""
    player = await destroy_item_instance(address, character_id, instance_id)
    if player is None:
        raise HTTPException(status_code=404, detail="No matching instance in the shared vault")

    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/destroy", response_model=PlayerDataResponse
)
async def destroy_item_balance_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    """Permanently delete `amount` of `item_id` from the player's shared vault."""
    try:
        player = await destroy_item_balance(address, character_id, item_id, payload.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the shared vault")

    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/items/{instance_id}/destroy-from-character", response_model=PlayerDataResponse
)
async def destroy_character_item_instance_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    """Permanently delete one item instance from the character's own backpack/body."""
    player = await destroy_character_item_instance(address, character_id, instance_id)
    if player is None:
        raise HTTPException(status_code=404, detail="No matching backpack/body instance on that character")

    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/destroy-from-character", response_model=PlayerDataResponse
)
async def destroy_character_item_balance_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    """Permanently delete `amount` of `item_id` from the character's own itemBalances."""
    try:
        player = await destroy_character_item_balance(address, character_id, item_id, payload.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough on that character")

    return player.to_dict()


class StorageShownSelection(BaseModel):
    """What the storage grid showed when Burn all / Pack all was pressed:
    only these instances and stacked amounts are acted on. No body at all =
    everything in storage."""

    instanceIds: List[str] = Field(default_factory=list)
    balances: Dict[str, int] = Field(default_factory=dict)


def _shown(payload: Optional[StorageShownSelection]) -> dict:
    if payload is None:
        return {}
    return {"instance_ids": payload.instanceIds, "balances": payload.balances}


@router.post("/me/characters/{character_id}/home/burn-all", response_model=PlayerDataResponse)
async def destroy_all_home_route(
    character_id: str,
    payload: Optional[StorageShownSelection] = None,
    address: str = Depends(get_current_address),
):
    player = await destroy_all_storage(address, character_id, "home", **_shown(payload))
    if player is None:
        raise HTTPException(status_code=404, detail="Nothing to burn")
    return player.to_dict()


@router.post("/me/characters/{character_id}/home/move-all-to-bags")
async def move_all_home_to_bags_route(
    character_id: str,
    payload: Optional[StorageShownSelection] = None,
    address: str = Depends(get_current_address),
):
    """Move home contents into bags (cart first, then saddlepack, then backpack)."""
    try:
        result = await move_all_storage_to_bags(address, character_id, "home", **_shown(payload))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="Home is already empty")
    return {"ok": True}


class BulkMoveBalanceEntry(BaseModel):
    id: str
    amount: int = Field(..., gt=0)


class BulkMoveHomeRequest(BaseModel):
    destination: str = Field(..., description="backpack | saddlepack | vault")
    instanceIds: List[str] = Field(default_factory=list)
    balances: List[BulkMoveBalanceEntry] = Field(default_factory=list)


class SalvageYieldResponse(BaseModel):
    """The four components _yield_breakdown.total adds up to - so the
    salvage popup can print each contributing line, not just the total."""

    base: int
    skill: int
    tool: int
    charm: int
    total: int


class SalvageRecoveredLineResponse(BaseModel):
    """One line of a recovery breakdown, e.g. "1 iron bar" or the leftover
    "2 iron ore"."""

    familyId: str
    id: str
    name: str
    tier: int
    category: str
    qty: int


class SalvageMaterialResponse(BaseModel):
    """One raw material's full salvage line: its full recoverable-chain
    total for one unit of the item, the yield% that applies to it, and the
    denomination breakdown of what's actually handed back."""

    rawFamilyId: str
    rawName: str
    totalUnits: int
    yieldBreakdown: SalvageYieldResponse
    recoveredUnits: int
    recovered: List[SalvageRecoveredLineResponse]
    minimumBonus: int = Field(
        0, description="Units added by the damaged/broken minimum (data/item-conditions.json salvageMinimum), already in recoveredUnits",
    )


class SalvagePreviewResponse(BaseModel):
    materials: List[SalvageMaterialResponse]
    condition: str = "new"


def _to_salvage_preview_response(recoveries) -> SalvagePreviewResponse:
    return SalvagePreviewResponse(materials=[
        SalvageMaterialResponse(
            rawFamilyId=r.raw_family_id,
            rawName=r.raw_name,
            totalUnits=r.total_units,
            yieldBreakdown=SalvageYieldResponse(
                base=r.yield_breakdown.base,
                skill=r.yield_breakdown.skill,
                tool=r.yield_breakdown.tool,
                charm=r.yield_breakdown.charm,
                total=r.yield_breakdown.total,
            ),
            recoveredUnits=r.recovered_units,
            minimumBonus=r.minimum_bonus,
            recovered=[
                SalvageRecoveredLineResponse(
                    familyId=line.family_id, id=line.concrete_id, name=line.name,
                    tier=line.tier, category=line.category, qty=line.qty,
                )
                for line in r.recovered
            ],
        )
        for r in recoveries
    ])


class HomeSalvagePreviewRowResponse(BaseModel):
    """One salvageable home item instance/itemBalance - what salvaging ALL
    of it would hand back, "as if" (see preview_home_salvage), not yet
    actually salvaged. `materials` is the exact same per-raw-family
    breakdown (name, yield%, recovered/total units) a single item's own
    salvage-preview popup shows, one row per raw family this thing's own
    recipe chain touches."""

    id: str
    kind: Literal["instance", "balance"]
    name: str
    tier: int
    owned: int
    materials: List[SalvageMaterialResponse]
    preselected: bool = True
    condition: str = "new"


class HomeSalvagePreviewResponse(BaseModel):
    rows: List[HomeSalvagePreviewRowResponse]


class SalvageHomeRequest(BaseModel):
    selected: List[str] = Field(
        ..., description="Ids (instanceId or item_id) of the preview rows to actually salvage"
    )


@router.post("/me/characters/{character_id}/camp/bulk-move", response_model=PlayerDataResponse)
async def bulk_move_camp_route(
    character_id: str, payload: BulkMoveHomeRequest, address: str = Depends(get_current_address)
):
    if payload.destination not in ("backpack", "saddlepack", "cart"):
        raise HTTPException(status_code=400, detail="destination must be backpack, saddlepack, or cart")
    try:
        player = await bulk_move_storage(
            address, character_id, "camp", payload.destination,
            payload.instanceIds,
            [e.model_dump() for e in payload.balances],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Nothing moved")
    return player.to_dict()


@router.post("/me/characters/{character_id}/camp/burn-all", response_model=PlayerDataResponse)
async def destroy_all_camp_route(
    character_id: str,
    payload: Optional[StorageShownSelection] = None,
    address: str = Depends(get_current_address),
):
    player = await destroy_all_storage(address, character_id, "camp", **_shown(payload))
    if player is None:
        raise HTTPException(status_code=404, detail="Nothing to burn")
    return player.to_dict()


@router.get("/me/characters/{character_id}/camp/salvage-preview", response_model=HomeSalvagePreviewResponse)
async def preview_camp_salvage_route(
    character_id: str,
    selected: Optional[str] = None,
    address: str = Depends(get_current_address),
):
    selected_ids = selected.split(",") if selected else None
    rows = await preview_home_salvage(address, character_id, selected_ids=selected_ids, storage_type="camp")
    if rows is None:
        raise HTTPException(status_code=404, detail="No matching character")
    return HomeSalvagePreviewResponse(
        rows=[
            HomeSalvagePreviewRowResponse(
                id=row["id"],
                kind=row["kind"],
                name=row["name"],
                tier=row["tier"],
                owned=row["owned"],
                materials=_to_salvage_preview_response(row["recoveries"]).materials,
                preselected=row.get("preselected", True),
                condition=row.get("condition", "new"),
            )
            for row in rows
        ]
    )


@router.post("/me/characters/{character_id}/camp/salvage-all", response_model=PlayerDataResponse)
async def salvage_camp_route(
    character_id: str, payload: SalvageHomeRequest, address: str = Depends(get_current_address)
):
    player = await salvage_home(address, character_id, payload.selected, storage_type="camp")
    if player is None:
        raise HTTPException(status_code=404, detail="Nothing selected salvaged")
    return player.to_dict()


@router.post("/me/characters/{character_id}/camp/move-all-to-bags")
async def move_all_camp_to_bags_route(
    character_id: str,
    payload: Optional[StorageShownSelection] = None,
    address: str = Depends(get_current_address),
):
    try:
        result = await move_all_storage_to_bags(address, character_id, "camp", **_shown(payload))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="Camp storage is already empty")
    return {"ok": True}


@router.post("/me/characters/{character_id}/items/{instance_id}/camp-to-backpack", response_model=PlayerDataResponse)
async def move_camp_item_to_backpack_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_storage_item_to_container(address, character_id, instance_id, "camp", "backpack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching camp instance on that character")
    return player.to_dict()


@router.post("/me/characters/{character_id}/items/{instance_id}/camp-to-saddlepack", response_model=PlayerDataResponse)
async def move_camp_item_to_saddlepack_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_storage_item_to_container(address, character_id, instance_id, "camp", "saddlepack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching camp instance on that character")
    return player.to_dict()


@router.post("/me/characters/{character_id}/items/{instance_id}/camp-to-cart", response_model=PlayerDataResponse)
async def move_camp_item_to_cart_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_storage_item_to_container(address, character_id, instance_id, "camp", "cart")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching camp instance on that character")
    return player.to_dict()


@router.post("/me/characters/{character_id}/items/{instance_id}/backpack-to-camp", response_model=PlayerDataResponse)
async def move_backpack_item_to_camp_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item_to_storage(address, character_id, instance_id, "backpack", "camp")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching backpacked instance on that character")
    return player.to_dict()


@router.post("/me/characters/{character_id}/items/{instance_id}/saddlepack-to-camp", response_model=PlayerDataResponse)
async def move_saddlepack_item_to_camp_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item_to_storage(address, character_id, instance_id, "saddlepack", "camp")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching saddlepacked instance on that character")
    return player.to_dict()


@router.post("/me/characters/{character_id}/items/{instance_id}/cart-to-camp", response_model=PlayerDataResponse)
async def move_cart_item_to_camp_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item_to_storage(address, character_id, instance_id, "cart", "camp")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching cart instance on that character")
    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/camp-to-backpack", response_model=PlayerDataResponse
)
async def move_camp_balance_to_backpack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await load_balance_from_storage(address, character_id, item_id, payload.amount, "camp", "backpack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Not found")
    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/backpack-to-camp", response_model=PlayerDataResponse
)
async def move_backpack_balance_to_camp_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await unload_balance_to_storage(address, character_id, item_id, payload.amount, "backpack", "camp")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Not found")
    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/camp-to-saddlepack", response_model=PlayerDataResponse
)
async def move_camp_balance_to_saddlepack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await load_balance_from_storage(address, character_id, item_id, payload.amount, "camp", "saddlepack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Not found")
    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/saddlepack-to-camp", response_model=PlayerDataResponse
)
async def move_saddlepack_balance_to_camp_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await unload_balance_to_storage(address, character_id, item_id, payload.amount, "saddlepack", "camp")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Not found")
    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/camp-to-cart", response_model=PlayerDataResponse
)
async def move_camp_balance_to_cart_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await load_balance_from_storage(address, character_id, item_id, payload.amount, "camp", "cart")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Not found")
    return player.to_dict()


@router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/cart-to-camp", response_model=PlayerDataResponse
)
async def move_cart_balance_to_camp_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await unload_balance_to_storage(address, character_id, item_id, payload.amount, "cart", "camp")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Not found")
    return player.to_dict()


@router.get("/me/characters/{character_id}/home/salvage-preview", response_model=HomeSalvagePreviewResponse)
async def preview_home_salvage_route(
    character_id: str,
    selected: Optional[str] = None,
    address: str = Depends(get_current_address),
):
    """What holding the chopping block down would salvage. When `selected` is a comma-separated list of IDs, only those items (plus contents of selected containers) are returned."""
    selected_ids = selected.split(",") if selected else None
    rows = await preview_home_salvage(address, character_id, selected_ids=selected_ids)
    if rows is None:
        raise HTTPException(status_code=404, detail="No matching character")

    return HomeSalvagePreviewResponse(
        rows=[
            HomeSalvagePreviewRowResponse(
                id=row["id"],
                kind=row["kind"],
                name=row["name"],
                tier=row["tier"],
                owned=row["owned"],
                materials=_to_salvage_preview_response(row["recoveries"]).materials,
                preselected=row.get("preselected", True),
                condition=row.get("condition", "new"),
            )
            for row in rows
        ]
    )


@router.post("/me/characters/{character_id}/home/salvage-all", response_model=PlayerDataResponse)
async def salvage_home_route(
    character_id: str, payload: SalvageHomeRequest, address: str = Depends(get_current_address)
):
    """Salvage every selected home item/itemBalance at once, crediting recovered materials straight into home."""
    player = await salvage_home(address, character_id, payload.selected)
    if player is None:
        raise HTTPException(status_code=404, detail="Nothing selected salvaged")

    return player.to_dict()


@router.post("/me/characters/{character_id}/home/bulk-move", response_model=PlayerDataResponse)
async def bulk_move_home_route(
    character_id: str, payload: BulkMoveHomeRequest, address: str = Depends(get_current_address)
):
    if payload.destination not in ("backpack", "saddlepack", "cart", "vault"):
        raise HTTPException(status_code=400, detail="destination must be backpack, saddlepack, cart, or vault")
    try:
        player = await bulk_move_storage(
            address, character_id, "home", payload.destination,
            payload.instanceIds,
            [e.model_dump() for e in payload.balances],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Nothing moved")
    return player.to_dict()


class BulkMoveVaultRequest(BaseModel):
    destination: str = Field(..., description="backpack | saddlepack")
    instanceIds: List[str] = Field(default_factory=list)
    balances: List[BulkMoveBalanceEntry] = Field(default_factory=list)


@router.post("/me/characters/{character_id}/vault/bulk-move", response_model=PlayerDataResponse)
async def bulk_move_vault_route(
    character_id: str, payload: BulkMoveVaultRequest, address: str = Depends(get_current_address)
):
    """Move multiple items from vault to backpack, saddlepack, cart, or home in one call."""
    if payload.destination not in ("backpack", "saddlepack", "cart", "home"):
        raise HTTPException(status_code=400, detail="destination must be backpack, saddlepack, cart, or home")
    player = await bulk_move_vault(
        address, character_id, payload.destination,
        payload.instanceIds,
        [e.model_dump() for e in payload.balances],
    )
    if player is None:
        raise HTTPException(status_code=404, detail="Nothing moved")
    return player.to_dict()
