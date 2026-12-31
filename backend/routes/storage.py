"""Moving, destroying and salvaging items between the vault, a character's home or
camp and the carried backpack, saddlepack and cart (backend.storage). What may
move where is the transfer rules' call (backend.players._TRANSFER_RULES).

The moves between home or camp and the bags, and between bags, are one route
per pair, made from a table below:

- `POST /me/characters/{character_id}/items/{instance_id}/{source}-to-{target}`
- `POST /me/characters/{character_id}/item-balances/{item_id}/{source}-to-{target}` (body: amount)

with source and target any two of home, camp, backpack, saddlepack, cart that
aren't both home or camp (e.g. `home-to-backpack`, `cart-to-saddlepack`). The
bulk actions exist once per storage: `/me/characters/{character_id}/{home|camp}/...`.
"""

from typing import Awaitable, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.players import CONTAINER_LOCATIONS, STORAGE_COLLECTIONS, Player
from backend.routes.deps import get_current_address
from backend.routes.models import PlayerDataResponse
from backend.storage import (
    bulk_move_storage,
    bulk_move_vault,
    check_in_item_balance,
    check_in_item_instance,
    check_out_item_balance,
    check_out_item_instance,
    destroy_all_storage,
    destroy_item_balance,
    destroy_item_instance,
    move_all_storage_to_bags,
    move_balance,
    move_item,
    preview_home_salvage,
    salvage_home,
)

router = APIRouter(prefix="/api/auth", tags=["storage"])

STORAGES = tuple(STORAGE_COLLECTIONS)  # home, camp


class TransferAmountRequest(BaseModel):
    """How much of a stacked item to act on."""

    amount: int = Field(..., gt=0, description="Quantity - must be positive")


async def _answer(flow: Awaitable[Optional[Player]], missing: str) -> dict:
    """A storage flow's answer: the player, 400 with the reason it was refused,
    404 (`missing`) when it found nothing to act on."""
    try:
        player = await flow
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if player is None:
        raise HTTPException(status_code=404, detail=missing)
    return player.to_dict()


# --- vault <-> home ------------------------------------------------------------------


@router.post("/me/characters/{character_id}/items/{instance_id}/vault-to-home", response_model=PlayerDataResponse)
async def check_out_item_instance_route(character_id: str, instance_id: str, address: str = Depends(get_current_address)):
    """Move one item instance from the player's shared vault into a character's home."""
    return await _answer(check_out_item_instance(address, character_id, instance_id), "No such item in the shared vault")


@router.post("/me/characters/{character_id}/items/{instance_id}/to-vault", response_model=PlayerDataResponse)
async def check_in_item_instance_route(character_id: str, instance_id: str, address: str = Depends(get_current_address)):
    """Move one item instance from a character's home into the player's shared vault."""
    return await _answer(check_in_item_instance(address, character_id, instance_id), "No such item at home")


@router.post("/me/characters/{character_id}/item-balances/{item_id}/vault-to-home", response_model=PlayerDataResponse)
async def check_out_item_balance_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    """Move `amount` of `item_id` from the player's shared vault into a character's home."""
    return await _answer(
        check_out_item_balance(address, character_id, item_id, payload.amount), "Not that many in the shared vault"
    )


@router.post("/me/characters/{character_id}/item-balances/{item_id}/to-vault", response_model=PlayerDataResponse)
async def check_in_item_balance_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    """Move `amount` of `item_id` from a character's home into the player's shared vault."""
    return await _answer(check_in_item_balance(address, character_id, item_id, payload.amount), "Not that many at home")


class BulkMoveBalanceEntry(BaseModel):
    id: str
    amount: int = Field(..., gt=0)


class BulkMoveVaultRequest(BaseModel):
    destination: Literal["home"] = Field("home", description="Always home: the vault reaches only home")
    instanceIds: List[str] = Field(default_factory=list)
    balances: List[BulkMoveBalanceEntry] = Field(default_factory=list)


@router.post("/me/characters/{character_id}/vault/bulk-move", response_model=PlayerDataResponse)
async def bulk_move_vault_route(
    character_id: str, payload: BulkMoveVaultRequest, address: str = Depends(get_current_address)
):
    """Move several things from the player's shared vault into a character's home at once."""
    balances = [e.model_dump() for e in payload.balances]
    return await _answer(bulk_move_vault(address, character_id, payload.instanceIds, balances), "Nothing moved")


# --- home or camp <-> bags, bag <-> bag (one route per pair) -----------------------------


def _add_move_routes(source: str, target: str) -> None:
    async def item_route(character_id: str, instance_id: str, address: str = Depends(get_current_address)):
        return await _answer(move_item(address, character_id, instance_id, source, target), f"No such item in the {source}")

    async def balance_route(
        character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
    ):
        return await _answer(
            move_balance(address, character_id, item_id, payload.amount, source, target), f"Not that many in the {source}"
        )

    for kind, route in (("items/{instance_id}", item_route), ("item-balances/{item_id}", balance_route)):
        route.__name__ = f"move_{kind.split('/')[0].replace('-', '_')}_{source}_to_{target}_route"
        route.__doc__ = f"Move from the character's {source} to their {target}."
        router.add_api_route(
            f"/me/characters/{{character_id}}/{kind}/{source}-to-{target}", route,
            methods=["POST"], response_model=PlayerDataResponse,
        )


for _source in (*STORAGES, *CONTAINER_LOCATIONS):
    for _target in (*STORAGES, *CONTAINER_LOCATIONS):
        if _source != _target and not (_source in STORAGES and _target in STORAGES):
            _add_move_routes(_source, _target)


# --- destroying --------------------------------------------------------------------------


@router.post("/me/characters/{character_id}/items/{instance_id}/destroy", response_model=PlayerDataResponse)
async def destroy_item_instance_route(character_id: str, instance_id: str, address: str = Depends(get_current_address)):
    """Permanently delete one item instance from the player's shared vault."""
    return await _answer(destroy_item_instance(address, character_id, instance_id), "No such item in the shared vault")


@router.post("/me/characters/{character_id}/item-balances/{item_id}/destroy", response_model=PlayerDataResponse)
async def destroy_item_balance_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    """Permanently delete `amount` of `item_id` from the player's shared vault."""
    return await _answer(
        destroy_item_balance(address, character_id, item_id, payload.amount), "Not that many in the shared vault"
    )


# --- bulk actions on home or camp (one route each per storage) ------------------------------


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


class BulkMoveStorageRequest(BaseModel):
    destination: Literal["backpack", "saddlepack", "cart", "vault"]
    instanceIds: List[str] = Field(default_factory=list)
    balances: List[BulkMoveBalanceEntry] = Field(default_factory=list)


class SalvageYieldResponse(BaseModel):
    """The four parts of a salvage yield and their total, so the salvage
    popup can print each line."""

    base: int
    skill: int
    tool: int
    charm: int
    total: int


class SalvageRecoveredLineResponse(BaseModel):
    """One line of what salvage hands back, e.g. "1 iron bar" or the leftover "2 iron ore"."""

    familyId: str
    id: str
    name: str
    tier: int
    category: str
    qty: int


class SalvageMaterialResponse(BaseModel):
    """One raw material's salvage line: the units in one item's whole recipe
    chain, the yield that applies and what is handed back."""

    rawFamilyId: str
    rawName: str
    totalUnits: int
    yieldBreakdown: SalvageYieldResponse
    recoveredUnits: int
    recovered: List[SalvageRecoveredLineResponse]
    minimumBonus: int = Field(
        0, description="Units added by the minimum for worn items (data/item-conditions.json salvageWornMinimum), already in recoveredUnits",
    )


def _salvage_materials(recoveries) -> List[SalvageMaterialResponse]:
    return [
        SalvageMaterialResponse(
            rawFamilyId=r.raw_family_id,
            rawName=r.raw_name,
            totalUnits=r.total_units,
            yieldBreakdown=SalvageYieldResponse(
                base=r.yield_breakdown.base, skill=r.yield_breakdown.skill, tool=r.yield_breakdown.tool,
                charm=r.yield_breakdown.charm, total=r.yield_breakdown.total,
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
    ]


class HomeSalvagePreviewRowResponse(BaseModel):
    """One salvageable instance or stacked item in storage: what salvaging
    all of it would hand back, per raw material, before anything is salvaged."""

    id: str
    kind: Literal["instance", "balance"]
    name: str
    tier: int
    owned: int
    materials: List[SalvageMaterialResponse]
    condition: str = "new"


class HomeSalvagePreviewResponse(BaseModel):
    rows: List[HomeSalvagePreviewRowResponse]


class SalvageHomeRequest(BaseModel):
    selected: List[str] = Field(..., description="Ids (instanceId or item id) of the preview rows to salvage")


def _add_storage_routes(storage: str) -> None:
    base = f"/me/characters/{{character_id}}/{storage}"

    async def burn_all(
        character_id: str, payload: Optional[StorageShownSelection] = None, address: str = Depends(get_current_address)
    ):
        return await _answer(destroy_all_storage(address, character_id, storage, **_shown(payload)), "Nothing to burn")

    async def move_all_to_bags(
        character_id: str, payload: Optional[StorageShownSelection] = None, address: str = Depends(get_current_address)
    ):
        return await _answer(
            move_all_storage_to_bags(address, character_id, storage, **_shown(payload)), f"Nothing in the {storage}"
        )

    async def bulk_move(character_id: str, payload: BulkMoveStorageRequest, address: str = Depends(get_current_address)):
        balances = [e.model_dump() for e in payload.balances]
        return await _answer(
            bulk_move_storage(address, character_id, storage, payload.destination, payload.instanceIds, balances),
            "Nothing moved",
        )

    async def salvage_preview(character_id: str, selected: Optional[str] = None, address: str = Depends(get_current_address)):
        rows = await preview_home_salvage(
            address, character_id, selected_ids=selected.split(",") if selected else None, storage_type=storage
        )
        if rows is None:
            raise HTTPException(status_code=404, detail="No matching character")
        return HomeSalvagePreviewResponse(rows=[
            HomeSalvagePreviewRowResponse(
                id=row["id"], kind=row["kind"], name=row["name"], tier=row["tier"], owned=row["owned"],
                materials=_salvage_materials(row["recoveries"]), condition=row["condition"],
            )
            for row in rows
        ])

    async def salvage_all(character_id: str, payload: SalvageHomeRequest, address: str = Depends(get_current_address)):
        return await _answer(
            salvage_home(address, character_id, payload.selected, storage_type=storage), "Nothing selected salvaged"
        )

    routes = (
        ("burn-all", burn_all, "POST", PlayerDataResponse, "Burn all: destroy what the {} holds (what the grid showed)."),
        ("move-all-to-bags", move_all_to_bags, "POST", PlayerDataResponse,
         "Pack all: move what the {} holds into the bags (cart, then saddlepack, then backpack) as far as it fits."),
        ("bulk-move", bulk_move, "POST", PlayerDataResponse, "Move several things from the {} into one bag or the vault."),
        ("salvage-preview", salvage_preview, "GET", HomeSalvagePreviewResponse,
         "What salvaging would hand back - only the `selected` ids (comma-separated) and their contents when given."),
        ("salvage-all", salvage_all, "POST", PlayerDataResponse,
         "Salvage every selected row; what is recovered goes into the {}."),
    )
    for path, route, method, model, doc in routes:
        route.__name__ = f"{path.replace('-', '_')}_{storage}_route"
        route.__doc__ = doc.format(storage)
        router.add_api_route(f"{base}/{path}", route, methods=[method], response_model=model)


for _storage in STORAGES:
    _add_storage_routes(_storage)
