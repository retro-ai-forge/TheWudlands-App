"""Storage: moving items and stacked balances between a character's home or
camp (`character_homes` / `character_camp`), the shared vault and the carried
backpack, saddlepack and cart; bulk moves, burning and salvaging. The storage
documents, the transfer rules and the bag rules (what may go into which bag,
the room in it) are in backend.players, which the character flows there use
too.

Every flow runs in one transaction: a refusal raises ValueError (HTTP 400),
nothing to act on returns None (404), success answers with the character
(BUILD_PLAYER).
"""

import math
from typing import Dict, List, Optional

from backend import items_catalog, recycling
from backend.db import get_database
from backend.players import (
    BUILD_PLAYER,
    CONTAINER_LOCATIONS,
    STORAGE_COLLECTIONS,
    Player,
    _added_slots,
    _bag_balances,
    _bag_refusal,
    _check_container_capacity_slots,
    _check_fits_bag,
    _check_reach,
    _check_storage_type,
    _free_bag_slots,
    _get_storage_items,
    _get_vault,
    _in_transaction,
    _inc_storage_balances,
    _inc_vault_itembalances,
    _instance_condition,
    _pull_storage_items,
    _push_storage_items,
    _set_storage_balances,
    _set_storage_items,
    _storage_coll,
    _storage_filter,
    _strip_zeros,
)

_PLACES = (*STORAGE_COLLECTIONS, *CONTAINER_LOCATIONS)  # what move_item and move_balance move between


# --- the shared vault <-> home ---------------------------------------------------------


@_in_transaction
async def check_out_item_instance(address: str, character_id: str, instance_id: str) -> Optional[Player]:
    """Move one item instance from the player's shared vault into the
    character's home (off an adventure only). None if it isn't in the vault."""
    db = get_database()
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        return None
    _check_reach(character, "vault", "home")
    vault = await _get_vault(db, address)
    instance = next((i for i in vault["items"] if i["instanceId"] == instance_id and i.get("location") == "pool"), None)
    if instance is None:
        return None
    await db.player_vaults.update_one({"address": address}, {"$pull": {"items": {"instanceId": instance_id}}})
    await _push_storage_items(db, "home", address, character_id, [{**instance, "location": "home", "slotRef": []}])
    return BUILD_PLAYER


@_in_transaction
async def check_in_item_instance(address: str, character_id: str, instance_id: str) -> Optional[Player]:
    """Move one item instance from the character's home into the player's
    shared vault (off an adventure only). None if it isn't at home."""
    db = get_database()
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        return None
    _check_reach(character, "home", "vault")
    home_items = await _get_storage_items(db, "home", address, character_id)
    instance = next((i for i in home_items if i["instanceId"] == instance_id and i.get("location") == "home"), None)
    if instance is None:
        return None
    await _pull_storage_items(db, "home", address, character_id, [instance_id])
    await db.player_vaults.update_one(
        {"address": address}, {"$push": {"items": {**instance, "location": "pool", "slotRef": []}}}, upsert=True
    )
    return BUILD_PLAYER


@_in_transaction
async def check_out_item_balance(address: str, character_id: str, item_id: str, amount: int = 1) -> Optional[Player]:
    """Move `amount` of `item_id` from the player's shared vault into the
    character's home (off an adventure only). None if the vault holds less."""
    if amount <= 0:
        raise ValueError("amount must be positive")
    db = get_database()
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        return None
    _check_reach(character, "vault", "home")
    if (await _get_vault(db, address))["itemBalances"].get(item_id, 0) < amount:
        return None
    await _inc_vault_itembalances(db, address, {item_id: -amount})
    await _inc_storage_balances(db, "home", address, character_id, {item_id: amount})
    return BUILD_PLAYER


@_in_transaction
async def check_in_item_balance(address: str, character_id: str, item_id: str, amount: int = 1) -> Optional[Player]:
    """Move `amount` of `item_id` from the character's home into the player's
    shared vault (off an adventure only). None if home holds less."""
    if amount <= 0:
        raise ValueError("amount must be positive")
    db = get_database()
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        return None
    _check_reach(character, "home", "vault")
    home = await _storage_coll(db, "home").find_one(_storage_filter(address, character_id)) or {}
    if home.get("itemBalances", {}).get(item_id, 0) < amount:
        return None
    await _inc_storage_balances(db, "home", address, character_id, {item_id: -amount})
    await _inc_vault_itembalances(db, address, {item_id: amount})
    return BUILD_PLAYER


@_in_transaction
async def bulk_move_vault(
    address: str, character_id: str, instance_ids: List[str], balance_entries: List[dict],
) -> Optional[Player]:
    """Move several things from the player's shared vault into the character's
    home at once (off an adventure only): instances by id, stacked items as
    {"id", "amount"} entries the vault holds enough of. None when nothing moved."""
    db = get_database()
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        return None
    _check_reach(character, "vault", "home")
    vault = await _get_vault(db, address)
    wanted = set(instance_ids)
    moving = [i for i in vault["items"] if i["instanceId"] in wanted]
    amounts = {
        entry["id"]: entry["amount"] for entry in balance_entries
        if 0 < entry.get("amount", 0) <= vault["itemBalances"].get(entry["id"], 0)
    }
    if not moving and not amounts:
        return None
    if moving:
        await db.player_vaults.update_one(
            {"address": address}, {"$pull": {"items": {"instanceId": {"$in": [i["instanceId"] for i in moving]}}}}
        )
        await _push_storage_items(
            db, "home", address, character_id, [{**i, "location": "home", "slotRef": []} for i in moving]
        )
    if amounts:
        await _inc_vault_itembalances(db, address, {k: -v for k, v in amounts.items()})
        await _inc_storage_balances(db, "home", address, character_id, amounts)
    return BUILD_PLAYER


# --- home or camp <-> bags, bag <-> bag --------------------------------------------------


def _check_places(source: str, target: str) -> None:
    if source not in _PLACES or target not in _PLACES:
        raise ValueError(f"Transfer from {source} to {target} not allowed")


@_in_transaction
async def move_item(address: str, character_id: str, instance_id: str, source: str, target: str) -> Optional[Player]:
    """Move one item instance between home or camp and a bag (backpack,
    saddlepack, cart), or from bag to bag, as the transfer rules allow; into a
    bag only what may go there and fits. None if it isn't in `source`."""
    _check_places(source, target)
    db = get_database()
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        return None
    _check_reach(character, source, target)
    items = character.setdefault("gear", {}).setdefault("items", [])
    held = await _get_storage_items(db, source, address, character_id) if source in STORAGE_COLLECTIONS else items
    instance = next((i for i in held if i["instanceId"] == instance_id and i.get("location") == source), None)
    if instance is None:
        return None
    if target in CONTAINER_LOCATIONS:
        _check_fits_bag(character, instance, target)
    moved = {**instance, "location": target, "slotRef": []}
    if source in STORAGE_COLLECTIONS:
        await _pull_storage_items(db, source, address, character_id, [instance_id])
        items.append(moved)
    elif target in STORAGE_COLLECTIONS:
        items.remove(instance)
        await _push_storage_items(db, target, address, character_id, [moved])
    else:
        items[items.index(instance)] = moved
    await db.characters.update_one({"address": address, "id": character_id}, {"$set": {"gear.items": items}})
    return BUILD_PLAYER


@_in_transaction
async def move_balance(
    address: str, character_id: str, item_id: str, amount: int, source: str, target: str,
) -> Optional[Player]:
    """Move `amount` units of a stacked item the ways move_item moves an
    instance, into a bag only as far as its room allows. None if `source`
    holds fewer."""
    if amount <= 0:
        raise ValueError("amount must be positive")
    _check_places(source, target)
    db = get_database()
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        return None
    _check_reach(character, source, target)
    if source in STORAGE_COLLECTIONS:
        stored = await _storage_coll(db, source).find_one(_storage_filter(address, character_id)) or {}
        held = stored.get("itemBalances", {})
    else:
        held = _bag_balances(character, source)
    if held.get(item_id, 0) < amount:
        return None
    sets: dict = {}
    if target in CONTAINER_LOCATIONS:
        into = _bag_balances(character, target)
        _check_container_capacity_slots(character, target, _added_slots(item_id, into.get(item_id, 0), amount))
        sets[f"gear.itemBalances.{target}"] = {**into, item_id: into.get(item_id, 0) + amount}
    else:
        await _inc_storage_balances(db, target, address, character_id, {item_id: amount})
    if source in CONTAINER_LOCATIONS:
        sets[f"gear.itemBalances.{source}"] = _strip_zeros({**held, item_id: held[item_id] - amount})
    else:
        await _inc_storage_balances(db, source, address, character_id, {item_id: -amount})
    if sets:
        await db.characters.update_one({"address": address, "id": character_id}, {"$set": sets})
    return BUILD_PLAYER


# --- storage-wide: pack all, bulk move, burn all ----------------------------------------


def _storage_selection(
    storage_doc: Optional[dict],
    instance_ids: Optional[List[str]],
    balances: Optional[Dict[str, int]],
) -> tuple:
    """
    What a storage-wide bulk action (burn all, pack all) works on: the
    instances and stacked amounts the player had on screen. Both None =
    everything in storage. A stacked amount is capped at what storage still
    holds, so something that arrived after the grid was drawn is left alone.
    Returns (instance id set, {item id: amount}).
    """
    items = (storage_doc or {}).get("items", [])
    held = (storage_doc or {}).get("itemBalances", {})
    if instance_ids is None and balances is None:
        return (
            {i["instanceId"] for i in items},
            {k: q for k, q in held.items() if q > 0},
        )
    wanted = set(instance_ids or [])
    chosen_instances = {i["instanceId"] for i in items if i["instanceId"] in wanted}
    chosen_balances = {
        k: min(q, held.get(k, 0))
        for k, q in (balances or {}).items()
        if q > 0 and held.get(k, 0) > 0
    }
    return chosen_instances, chosen_balances


def _units_that_fit(item_id: str, have: int, free_slots: int, wanted: int) -> int:
    """How many of `wanted` more units of a stacked item fit beside `have` of
    it in a bag with `free_slots` free: what its last stack has room for, then
    whole new stacks."""
    stack_size, slot_cost = items_catalog.resolve_item_balance_stack(item_id)
    stacks = math.ceil(have / stack_size) + max(0, free_slots) // slot_cost
    return max(0, min(wanted, stacks * stack_size - have))


class _Packing:
    """Fills the character's worn bags, in the order given, from home or camp:
    what may go into a bag and fits goes, the rest stays."""

    def __init__(self, character: dict, bags: tuple):
        self.free = {bag: free for bag in bags if (free := _free_bag_slots(character, bag)) is not None}
        self.balances = {bag: _bag_balances(character, bag) for bag in self.free}
        self.instances: list = []  # packed, with their new location
        self.units: Dict[str, int] = {}  # item id -> units packed

    def add_instance(self, instance: dict) -> None:
        cost = items_catalog.slot_cost_for_item(instance["itemId"], instance["familyId"])
        for bag, free in self.free.items():
            if cost <= free and _bag_refusal(instance["familyId"], bag) is None:
                self.free[bag] -= cost
                self.instances.append({**instance, "location": bag, "slotRef": []})
                return

    def add_units(self, item_id: str, wanted: int) -> None:
        for bag in self.free:
            have = self.balances[bag].get(item_id, 0)
            fits = _units_that_fit(item_id, have, self.free[bag], wanted - self.units.get(item_id, 0))
            if fits:
                self.free[bag] -= _added_slots(item_id, have, fits)
                self.balances[bag][item_id] = have + fits
                self.units[item_id] = self.units.get(item_id, 0) + fits


async def _pack(
    db, address: str, character_id: str, character: dict, storage_type: str, stored: dict,
    bags: tuple, chosen_ids: set, chosen_units: Dict[str, int],
):
    """Moves the chosen things from storage into `bags` as far as they fit.
    None when nothing was chosen or nothing fit."""
    if not chosen_ids and not chosen_units:
        return None
    packing = _Packing(character, bags)
    if not packing.free:
        raise ValueError(f"No {bags[0]} equipped" if len(bags) == 1 else "No bags equipped")
    for instance in stored.get("items", []):
        if instance["instanceId"] in chosen_ids:
            packing.add_instance(instance)
    for item_id, units in chosen_units.items():
        packing.add_units(item_id, units)
    if not packing.instances and not packing.units:
        return None
    update: dict = {"$set": {f"gear.itemBalances.{bag}": _strip_zeros(b) for bag, b in packing.balances.items()}}
    if packing.instances:
        update["$push"] = {"gear.items": {"$each": packing.instances}}
    await db.characters.update_one({"address": address, "id": character_id}, update)
    await _pull_storage_items(db, storage_type, address, character_id, [i["instanceId"] for i in packing.instances])
    await _inc_storage_balances(db, storage_type, address, character_id, {k: -v for k, v in packing.units.items()})
    return BUILD_PLAYER


@_in_transaction
async def move_all_storage_to_bags(
    address: str, character_id: str, storage_type: str = "home",
    instance_ids: Optional[List[str]] = None,
    balances: Optional[Dict[str, int]] = None,
) -> Optional[Player]:
    """Pack all: what home or camp holds - only the given instances and stacked
    amounts when a selection is passed (see _storage_selection) - goes into the
    worn bags, the cart first, then the saddlepack, then the backpack, as far
    as there is room. The rest stays."""
    _check_storage_type(storage_type)
    db = get_database()
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        return None
    _check_reach(character, storage_type, "backpack")  # the same rule for every bag
    stored = await _storage_coll(db, storage_type).find_one(_storage_filter(address, character_id)) or {}
    chosen_ids, chosen_units = _storage_selection(stored, instance_ids, balances)
    return await _pack(
        db, address, character_id, character, storage_type, stored, ("cart", "saddlepack", "backpack"),
        chosen_ids, chosen_units,
    )


@_in_transaction
async def bulk_move_storage(
    address: str, character_id: str, storage_type: str, destination: str,
    instance_ids: List[str], balance_entries: List[dict],
) -> Optional[Player]:
    """Move the chosen instances and stacked amounts ({"id", "amount"}
    entries) from home or camp into one bag, as far as it has room (the rest
    stays), or from home into the shared vault. None when nothing moved."""
    db = get_database()
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        return None
    _check_reach(character, storage_type, destination)
    stored = await _storage_coll(db, storage_type).find_one(_storage_filter(address, character_id)) or {}
    chosen_ids, chosen_units = _storage_selection(
        stored, instance_ids, {entry["id"]: entry["amount"] for entry in balance_entries}
    )
    if destination in CONTAINER_LOCATIONS:
        return await _pack(db, address, character_id, character, storage_type, stored, (destination,), chosen_ids, chosen_units)
    moving = [{**i, "location": "pool", "slotRef": []} for i in stored.get("items", []) if i["instanceId"] in chosen_ids]
    if not moving and not chosen_units:
        return None
    await _pull_storage_items(db, storage_type, address, character_id, chosen_ids)
    await _inc_storage_balances(db, storage_type, address, character_id, {k: -v for k, v in chosen_units.items()})
    await _inc_vault_itembalances(db, address, chosen_units)
    if moving:
        await db.player_vaults.update_one({"address": address}, {"$push": {"items": {"$each": moving}}}, upsert=True)
    return BUILD_PLAYER


@_in_transaction
async def destroy_all_storage(
    address: str, character_id: str, storage_type: str,
    instance_ids: Optional[List[str]] = None,
    balances: Optional[Dict[str, int]] = None,
) -> Optional[Player]:
    """Burn all: destroys what storage holds - only the given instances and
    stacked amounts when a selection is passed (see _storage_selection)."""
    _check_storage_type(storage_type)
    db = get_database()
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    storage_doc = await _storage_coll(db, storage_type).find_one(
        _storage_filter(address, character_id)
    )
    burn_iids, burn_balances = _storage_selection(storage_doc, instance_ids, balances)
    if not burn_iids and not burn_balances:
        return None
    if burn_iids:
        remaining = [i for i in (storage_doc or {}).get("items", []) if i["instanceId"] not in burn_iids]
        await _set_storage_items(db, storage_type, address, character_id, remaining)
    if burn_balances:
        held = (storage_doc or {}).get("itemBalances", {})
        await _set_storage_balances(
            db, storage_type, address, character_id,
            {k: q - burn_balances.get(k, 0) for k, q in held.items()},
        )
    return BUILD_PLAYER


# --- destroying in the vault ----------------------------------------------------------------


@_in_transaction
async def destroy_item_instance(address: str, character_id: str, instance_id: str) -> Optional[Player]:
    """Destroy one item instance in the player's shared vault (the Vault grid's
    Destroy). None if the vault doesn't hold it."""
    db = get_database()
    if await db.characters.find_one({"address": address, "id": character_id}, {"_id": 1}) is None:
        return None
    vault = await _get_vault(db, address)
    if not any(i["instanceId"] == instance_id and i.get("location") == "pool" for i in vault["items"]):
        return None
    await db.player_vaults.update_one({"address": address}, {"$pull": {"items": {"instanceId": instance_id}}})
    return BUILD_PLAYER


@_in_transaction
async def destroy_item_balance(address: str, character_id: str, item_id: str, amount: int = 1) -> Optional[Player]:
    """Destroy `amount` of a stacked item in the player's shared vault. None if
    it holds fewer."""
    if amount <= 0:
        raise ValueError("amount must be positive")
    db = get_database()
    if await db.characters.find_one({"address": address, "id": character_id}, {"_id": 1}) is None:
        return None
    vault = await _get_vault(db, address)
    if vault["itemBalances"].get(item_id, 0) < amount:
        return None
    await _inc_vault_itembalances(db, address, {item_id: -amount})
    return BUILD_PLAYER


# --- salvage -----------------------------------------------------------------------------


def _salvageable(stored: dict):
    """(kind, id, catalog entry, count, instance) for every instance and stack in
    home or camp whose family can be salvaged: it has a recipe or a fixed yield
    (raw clockwork, recycling.SALVAGE_YIELDS). A bag lying there is empty: taking
    it off emptied it into storage."""
    for instance in stored.get("items", []):
        entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID.get(instance["itemId"])
        if entry and recycling.is_salvageable(entry.family_id):
            yield "instance", instance["instanceId"], entry, 1, instance
    for item_id, qty in stored.get("itemBalances", {}).items():
        entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID.get(item_id)
        if qty > 0 and entry and recycling.is_salvageable(entry.family_id):
            yield "balance", item_id, entry, qty, None


async def _salvage_rows(db, address: str, character_id: str, storage_type: str, wanted: Optional[set]):
    """(the storage doc, one row per salvageable thing in home or camp - only the
    `wanted` ids when given - with what salvaging all of it hands back), None
    without the character. The character's stations, those in storage too, set
    the yield (backend.recycling)."""
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        return None
    stored = await _storage_coll(db, storage_type).find_one(_storage_filter(address, character_id)) or {}
    gear = character.setdefault("gear", {})
    gear["items"] = gear.get("items", []) + stored.get("items", [])
    rows = []
    for kind, thing_id, entry, count, instance in _salvageable(stored):
        if wanted is not None and thing_id not in wanted:
            continue
        condition = _instance_condition(instance, entry)
        recoveries = recycling.resolve_salvage_preview(entry.family_id, entry.tier, character, count, condition=condition)
        if recoveries:
            rows.append({
                "id": thing_id, "kind": kind, "name": entry.name, "tier": entry.tier, "owned": count,
                "recoveries": recoveries, "condition": condition,
            })
    return stored, rows


async def preview_home_salvage(
    address: str, character_id: str, selected_ids: Optional[List[str]] = None, storage_type: str = "home",
) -> Optional[List[Dict[str, object]]]:
    """What salvaging would hand back: one row per salvageable instance or
    stack in home or camp, only the `selected_ids` when given. None without
    the character."""
    wanted = set(selected_ids) if selected_ids is not None else None
    found = await _salvage_rows(get_database(), address, character_id, storage_type, wanted)
    return None if found is None else found[1]


@_in_transaction
async def salvage_home(address: str, character_id: str, selected_ids: List[str], storage_type: str = "home") -> Optional[Player]:
    """Salvage the selected rows of preview_home_salvage at once (the chopping
    block, HomeView.tsx): they leave home or camp, and what they hand back goes
    there. An id no longer there is skipped; None when nothing was salvaged.
    The hero counts every piece salvaged (stats.salvaged, the stats tab)."""
    if not selected_ids:
        return None
    db = get_database()
    found = await _salvage_rows(db, address, character_id, storage_type, set(selected_ids))
    if found is None or not found[1]:
        return None
    stored, rows = found
    gone = {row["id"] for row in rows if row["kind"] == "instance"}
    balances = dict(stored.get("itemBalances", {}))
    for row in rows:
        if row["kind"] == "balance":
            balances[row["id"]] -= row["owned"]
        for item_id, qty in recycling.flatten_recovery(row["recoveries"]).items():
            balances[item_id] = balances.get(item_id, 0) + qty
    kept = [i for i in stored.get("items", []) if i["instanceId"] not in gone]
    await _set_storage_items(db, storage_type, address, character_id, kept)
    await _set_storage_balances(db, storage_type, address, character_id, balances)
    pieces = sum(1 if row["kind"] == "instance" else row["owned"] for row in rows)
    await db.characters.update_one({"address": address, "id": character_id}, {"$inc": {"stats.salvaged": pieces}})
    return BUILD_PLAYER
