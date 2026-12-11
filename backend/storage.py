"""Storage: moving items and stacked balances between a character's home or
camp (`character_homes` / `character_camp`), the shared vault and the carried
backpack, saddlepack and cart; bulk moves, burning and salvaging. The storage
documents, the transfer rules and the bags' capacity check are in
backend.players, which the character flows there use too.
"""

import math
from typing import Dict, List, Optional
from pymongo import ReturnDocument
from backend import items_catalog, recycling
from backend.db import find_one_and_update_checked, get_database

from backend.players import (
    BUILD_PLAYER,
    CONTAINER_LOCATIONS,
    Player,
    STORAGE_COLLECTIONS,
    _build_player,
    _check_container_capacity_slots,
    _check_storage_type,
    _check_transfer,
    _get_storage_items,
    _get_vault,
    _in_transaction,
    _inc_storage_balances,
    _inc_vault_itembalances,
    _instance_condition,
    _prune_char_zeros,
    _pull_storage_items,
    _push_storage_items,
    _set_storage_balances,
    _set_storage_items,
    _storage_coll,
    _storage_filter,
    _strip_zeros,
)


@_in_transaction
async def check_out_item_instance(
    address: str, character_id: str, instance_id: str, destination: str = "backpack"
) -> Optional[Player]:
    """
    Move one item instance from `address`'s shared pool (vault.items,
    location:"pool") onto one of their characters' own carry location -
    "backpack" (default), "saddlepack", or "home".

    Backpack and saddlepack are capacity-gated: raises ValueError if the
    character has no container equipped (capacity 0) or the container
    has no free slot for this family's size class. Home is never
    capacity-gated. Either way, also raises ValueError if the character
    is currently out on an adventure (Character.availability.inAdventure)
    - there's no reaching the shared vault mid-adventure, so this is
    checked first, before either container check.

    Returns None if the instance isn't in the pool (an instance borrowed
    for an in-progress craft is location:"crafting", not "pool" - see
    start_craft/finish_craft - so it's naturally excluded here rather than
    needing its own check), or the address/character pair doesn't match.
    """
    db = get_database()
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    character = doc
    if character.get("availability", {}).get("inAdventure", False):
        raise ValueError("Character is out on an adventure - no reaching the shared vault")
    vault_coii = await _get_vault(db, address)
    instance = next(
        (i for i in vault_coii["items"] if i["instanceId"] == instance_id and i.get("location") == "pool"),
        None,
    )
    if instance is None:
        return None

    if destination != "home":
        cost = items_catalog.slot_cost_for_family(instance["familyId"])
        if destination == "cart":
            capacity = items_catalog.cart_capacity(character)
            if capacity == 0:
                raise ValueError("No cart equipped")
            used = items_catalog.cart_slots_used(character)
            if used + cost > capacity:
                raise ValueError("Cart is full")
        elif destination == "saddlepack":
            capacity = items_catalog.saddlepack_capacity(character)
            if capacity == 0:
                raise ValueError("No saddlepack equipped")
            used = items_catalog.saddlepack_slots_used(character)
            if used + cost > capacity:
                raise ValueError("Saddlepack is full")
        else:
            capacity = items_catalog.backpack_capacity(character)
            if capacity == 0:
                raise ValueError("No backpack equipped")
            used = items_catalog.backpack_slots_used(character)
            if used + cost > capacity:
                raise ValueError("Backpack is full")

    moved_instance = {**instance, "location": destination, "slotRef": []}
    # Pull just this one instance (only if it's still in the pool) instead
    # of rewriting the whole vault item list - cheaper on a big vault, and
    # two moves of the same item can't both succeed.
    pulled = await db.player_vaults.update_one(
        {"address": address, "items": {"$elemMatch": {"instanceId": instance_id, "location": "pool"}}},
        {"$pull": {"items": {"instanceId": instance_id}}},
    )
    if pulled.modified_count != 1:
        return None
    if destination == "home":
        await _push_storage_items(db, "home", address, character_id, [moved_instance])
    else:
        doc = await find_one_and_update_checked(
            db.characters,
            {"address": address, "id": character_id},
            {"$push": {"gear.items": moved_instance}},
            return_document=ReturnDocument.AFTER,
        )
        if doc is None:
            return None
    return True


@_in_transaction
async def check_in_item_instance(address: str, character_id: str, instance_id: str) -> Optional[Player]:
    """
    The reverse of check_out_item_instance: move one item instance from a
    character's backpack, saddlepack, or home (see unequip_item) back into the shared
    pool. Never capacity-gated (freeing space always succeeds). Returns
    None if the instance isn't found backpacked/home-stored on this character.

    Checking in a family:"backpack" instance also empties this character's
    whole backpack storage bucket (gear.items location:"backpack",
    gear.itemBalances.backpack) into the vault
    first, in the same update - same cascade unequip_item's own "straight
    to vault" branch does, and for the same reason (see its docstring) -
    but ONLY if no OTHER backpack is currently equipped
    (items_catalog.has_backpack_equipped). If one is, that other backpack's
    storage is what the bucket actually belongs to right now, still
    legitimately in use - left untouched.
    """
    db = get_database()
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    character = doc
    from_home = False
    instance = next(
        (
            i for i in character.get("gear", {}).get("items", [])
            if i["instanceId"] == instance_id and i.get("location") in ("backpack", "saddlepack", "cart")
        ),
        None,
    )
    if instance is None:
        home_items_cii = await _get_storage_items(db, "home", address, character_id)
        instance = next(
            (i for i in home_items_cii if i["instanceId"] == instance_id and i.get("location") == "home"),
            None,
        )
        if instance is not None:
            from_home = True
    if instance is None:
        return None

    pooled_instances = [{**instance, "location": "pool", "slotRef": []}]
    pull_ids = [instance_id]
    vault_balance_inc_cii: Dict[str, int] = {}

    clear_sets: Dict[str, object] = {}
    for fam, bucket, equipped_check in (
        ("backpack", "backpack", not items_catalog.has_backpack_equipped(character)),
        ("saddlepack", "saddlepack", not items_catalog.has_saddlepack_equipped(character)),
        ("cart", "cart", not items_catalog.has_cart_equipped(character)),
    ):
        if instance["familyId"] == fam and equipped_check:
            for other in character.get("gear", {}).get("items", []):
                if other.get("location") == bucket:
                    pooled_instances.append({**other, "location": "pool", "slotRef": []})
                    pull_ids.append(other["instanceId"])
            for item_id, qty in character.get("gear", {}).get("itemBalances", {}).get(bucket, {}).items():
                if qty > 0:
                    vault_balance_inc_cii[item_id] = vault_balance_inc_cii.get(item_id, 0) + qty
            clear_sets[f"gear.itemBalances.{bucket}"] = {}

    if from_home:
        await _pull_storage_items(db, "home", address, character_id, [instance_id])
        gear_pull_ids = [iid for iid in pull_ids if iid != instance_id]
        if gear_pull_ids or clear_sets:
            update_cii: Dict = {}
            if gear_pull_ids:
                update_cii["$pull"] = {"gear.items": {"instanceId": {"$in": gear_pull_ids}}}
            if clear_sets:
                update_cii["$set"] = clear_sets
            if update_cii:
                await db.characters.update_one(
                    {"address": address, "id": character_id}, update_cii,
                )
        doc = character
    else:
        update_cii = {
            "$pull": {"gear.items": {"instanceId": {"$in": pull_ids}}},
        }
        if clear_sets:
            update_cii["$set"] = clear_sets
        doc = await find_one_and_update_checked(
            db.characters,
            {"address": address, "id": character_id, "gear.items.instanceId": instance_id},
            update_cii,
            return_document=ReturnDocument.AFTER,
        )
        if doc is None:
            return None

    if vault_balance_inc_cii:
        await _inc_vault_itembalances(db, address, vault_balance_inc_cii)
    if pooled_instances:
        await db.player_vaults.update_one(
            {"address": address},
            {"$push": {"items": {"$each": pooled_instances}}},
            upsert=True,
        )
    return BUILD_PLAYER


@_in_transaction
async def move_storage_item_to_container(
    address: str, character_id: str, instance_id: str,
    storage_type: str, container: str,
) -> Optional[Player]:
    db = get_database()
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    character = doc
    in_adv = character.get("availability", {}).get("inAdventure", False)
    rest_ok = character.get("availability", {}).get("resting", False)
    if not _check_transfer(storage_type, container, in_adv, rest_ok):
        raise ValueError(f"Transfer from {storage_type} to {container} not allowed")

    storage_items = await _get_storage_items(db, storage_type, address, character_id)
    instance = next(
        (i for i in storage_items if i["instanceId"] == instance_id and i.get("location") == storage_type),
        None,
    )
    if instance is None:
        return None

    cost = items_catalog.slot_cost_for_family(instance["familyId"])
    _check_container_capacity_slots(character, container, cost)

    moved = {**instance, "location": container, "slotRef": []}
    await _pull_storage_items(db, storage_type, address, character_id, [instance_id])
    doc = await find_one_and_update_checked(
        db.characters,
        {"address": address, "id": character_id},
        {"$push": {"gear.items": moved}},
        return_document=ReturnDocument.AFTER,
    )
    if doc is None:
        return None
    return BUILD_PLAYER


@_in_transaction
async def move_container_item_to_storage(
    address: str, character_id: str, instance_id: str,
    container: str, storage_type: str,
) -> Optional[Player]:
    db = get_database()
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    character = doc
    in_adv = character.get("availability", {}).get("inAdventure", False)
    rest_ok = character.get("availability", {}).get("resting", False)
    if not _check_transfer(container, storage_type, in_adv, rest_ok):
        raise ValueError(f"Transfer from {container} to {storage_type} not allowed")

    instance = next(
        (i for i in character.get("gear", {}).get("items", [])
         if i["instanceId"] == instance_id and i.get("location") == container),
        None,
    )
    if instance is None:
        return None

    moved = {**instance, "location": storage_type, "slotRef": []}
    doc = await find_one_and_update_checked(
        db.characters,
        {"address": address, "id": character_id,
         "gear.items": {"$elemMatch": {"instanceId": instance_id, "location": container}}},
        {"$pull": {"gear.items": {"instanceId": instance_id}}},
        return_document=ReturnDocument.AFTER,
    )
    if doc is None:
        return None
    await _push_storage_items(db, storage_type, address, character_id, [moved])
    return BUILD_PLAYER


async def move_container_item(
    address: str, character_id: str, instance_id: str,
    from_container: str, to_container: str,
) -> Optional[Player]:
    db = get_database()
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    character = doc
    in_adv = character.get("availability", {}).get("inAdventure", False)
    rest_ok = character.get("availability", {}).get("resting", False)
    if not _check_transfer(from_container, to_container, in_adv, rest_ok):
        raise ValueError(f"Transfer from {from_container} to {to_container} not allowed")

    instance = next(
        (i for i in character.get("gear", {}).get("items", [])
         if i["instanceId"] == instance_id and i.get("location") == from_container),
        None,
    )
    if instance is None:
        return None

    cost = items_catalog.slot_cost_for_family(instance["familyId"])
    _check_container_capacity_slots(character, to_container, cost)

    moved = {**instance, "location": to_container, "slotRef": []}
    doc = await find_one_and_update_checked(
        db.characters,
        {"address": address, "id": character_id,
         "gear.items": {"$elemMatch": {"instanceId": instance_id, "location": from_container}}},
        {"$set": {"gear.items.$[item]": moved}},
        array_filters=[{"item.instanceId": instance_id, "item.location": from_container}],
        return_document=ReturnDocument.AFTER,
    )
    if doc is None:
        return None
    return await _build_player(db, address, character_id)


@_in_transaction
async def load_balance_from_storage(
    address: str, character_id: str, item_id: str, amount: int,
    storage_type: str, container: str,
) -> Optional[Player]:
    if amount <= 0:
        raise ValueError("amount must be positive")
    db = get_database()
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    character = doc
    in_adv = character.get("availability", {}).get("inAdventure", False)
    rest_ok = character.get("availability", {}).get("resting", False)
    if not _check_transfer(storage_type, container, in_adv, rest_ok):
        raise ValueError(f"Transfer from {storage_type} to {container} not allowed")

    storage_doc = await _storage_coll(db, storage_type).find_one(
        _storage_filter(address, character_id)
    )
    if (storage_doc or {}).get("itemBalances", {}).get(item_id, 0) < amount:
        return None

    stack_size, slot_cost = items_catalog.resolve_item_balance_stack(item_id)
    existing = character.get("gear", {}).get("itemBalances", {}).get(container, {}).get(item_id, 0)
    marginal = (
        math.ceil((existing + amount) / stack_size) - math.ceil(existing / stack_size)
    ) * slot_cost
    _check_container_capacity_slots(character, container, marginal)

    doc = await find_one_and_update_checked(
        db.characters,
        {"address": address, "id": character_id},
        {"$inc": {f"gear.itemBalances.{container}.{item_id}": amount}},
        return_document=ReturnDocument.AFTER,
    )
    if doc is None:
        return None
    await _inc_storage_balances(db, storage_type, address, character_id, {item_id: -amount})
    return BUILD_PLAYER


@_in_transaction
async def unload_balance_to_storage(
    address: str, character_id: str, item_id: str, amount: int,
    container: str, storage_type: str,
) -> Optional[Player]:
    if amount <= 0:
        raise ValueError("amount must be positive")
    db = get_database()
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        return None
    in_adv = character.get("availability", {}).get("inAdventure", False)
    rest_ok = character.get("availability", {}).get("resting", False)
    if not _check_transfer(container, storage_type, in_adv, rest_ok):
        raise ValueError(f"Transfer from {container} to {storage_type} not allowed")

    doc = await find_one_and_update_checked(
        db.characters,
        {"address": address, "id": character_id,
         f"gear.itemBalances.{container}.{item_id}": {"$gte": amount}},
        {"$inc": {f"gear.itemBalances.{container}.{item_id}": -amount}},
        return_document=ReturnDocument.AFTER,
    )
    if doc is None:
        return None
    await _prune_char_zeros(db, address, character_id, doc, [f"gear.itemBalances.{container}.{item_id}"])
    await _inc_storage_balances(db, storage_type, address, character_id, {item_id: amount})
    return BUILD_PLAYER


async def move_container_balance(
    address: str, character_id: str, item_id: str, amount: int,
    from_container: str, to_container: str,
) -> Optional[Player]:
    if amount <= 0:
        raise ValueError("amount must be positive")
    db = get_database()
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    character = doc
    if character.get("gear", {}).get("itemBalances", {}).get(from_container, {}).get(item_id, 0) < amount:
        return None

    stack_size, slot_cost = items_catalog.resolve_item_balance_stack(item_id)
    existing = character.get("gear", {}).get("itemBalances", {}).get(to_container, {}).get(item_id, 0)
    marginal = (
        math.ceil((existing + amount) / stack_size) - math.ceil(existing / stack_size)
    ) * slot_cost
    _check_container_capacity_slots(character, to_container, marginal)

    doc = await find_one_and_update_checked(
        db.characters,
        {"address": address, "id": character_id,
         f"gear.itemBalances.{from_container}.{item_id}": {"$gte": amount}},
        {"$inc": {
            f"gear.itemBalances.{from_container}.{item_id}": -amount,
            f"gear.itemBalances.{to_container}.{item_id}": amount,
        }},
        return_document=ReturnDocument.AFTER,
    )
    if doc is None:
        return None
    await _prune_char_zeros(db, address, character_id, doc, [f"gear.itemBalances.{from_container}.{item_id}"])
    return await _build_player(db, address, character_id)


@_in_transaction
async def bulk_move_storage(
    address: str, character_id: str,
    storage_type: str,
    destination: str,
    instance_ids: List[str],
    balance_entries: List[dict],
) -> Optional[Player]:
    db = get_database()
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    character = doc
    in_adv = character.get("availability", {}).get("inAdventure", False)
    rest_ok = character.get("availability", {}).get("resting", False)
    if not _check_transfer(storage_type, destination, in_adv, rest_ok):
        raise ValueError(f"Transfer from {storage_type} to {destination} not allowed")

    gear = character.get("gear", {})
    storage_doc = await _storage_coll(db, storage_type).find_one(
        _storage_filter(address, character_id)
    )
    storage_items_list = (storage_doc or {}).get("items", [])
    storage_items_by_iid = {i["instanceId"]: i for i in storage_items_list}
    storage_balances = (storage_doc or {}).get("itemBalances", {})

    to_bag = destination in CONTAINER_LOCATIONS

    if to_bag:
        if destination == "backpack":
            capacity = items_catalog.backpack_capacity(character)
            used = items_catalog.backpack_slots_used(character)
        elif destination == "saddlepack":
            capacity = items_catalog.saddlepack_capacity(character)
            used = items_catalog.saddlepack_slots_used(character)
        else:
            capacity = items_catalog.cart_capacity(character)
            used = items_catalog.cart_slots_used(character)
        if capacity == 0:
            return None
        remaining = capacity - used
    elif destination == "vault":
        remaining = float("inf")
    else:
        remaining = float("inf")

    moved_instance_ids: set = set()
    moved_balance_ids: Dict[str, int] = {}

    for iid in instance_ids:
        inst = storage_items_by_iid.get(iid)
        if inst is None:
            continue
        family_id = inst.get("familyId", "")
        if to_bag:
            family = items_catalog.ITEM_FAMILIES_BY_ID.get(family_id)
            if family and not family.backpackable:
                continue
            cost = items_catalog.slot_cost_for_family(family_id)
            if cost > remaining:
                continue
            remaining -= cost
        moved_instance_ids.add(iid)

    for entry in balance_entries:
        item_id = entry["id"]
        amount = entry.get("amount", 0)
        held = storage_balances.get(item_id, 0)
        if amount <= 0 or held < amount:
            continue
        if to_bag:
            catalog_entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID.get(item_id)
            if catalog_entry:
                family = items_catalog.ITEM_FAMILIES_BY_ID.get(catalog_entry.family_id)
                if family and not family.backpackable:
                    continue
            stack_size, slot_cost = items_catalog.resolve_item_balance_stack(item_id)
            existing = gear.get("itemBalances", {}).get(destination, {}).get(item_id, 0)
            marginal = (
                math.ceil((existing + amount) / stack_size) - math.ceil(existing / stack_size)
            ) * slot_cost
            if marginal > remaining:
                continue
            remaining -= marginal
        moved_balance_ids[item_id] = amount

    if not moved_instance_ids and not moved_balance_ids:
        return None

    remaining_storage_items = [i for i in storage_items_list if i["instanceId"] not in moved_instance_ids]

    if destination == "vault":
        pooled = [
            {**storage_items_by_iid[iid], "location": "pool", "slotRef": []}
            for iid in moved_instance_ids
        ]
        await _set_storage_items(db, storage_type, address, character_id, remaining_storage_items)
        if moved_balance_ids:
            await _inc_storage_balances(db, storage_type, address, character_id,
                                        {k: -v for k, v in moved_balance_ids.items()})
        if moved_balance_ids:
            await _inc_vault_itembalances(db, address, dict(moved_balance_ids))
        if pooled:
            await db.player_vaults.update_one(
                {"address": address},
                {"$push": {"items": {"$each": pooled}}},
                upsert=True,
            )
    else:
        to_gear = [
            {**storage_items_by_iid[iid], "location": destination, "slotRef": []}
            for iid in moved_instance_ids
        ]
        update_op: Dict = {}
        if to_gear:
            update_op["$push"] = {"gear.items": {"$each": to_gear}}
        dest_inc: Dict[str, int] = {}
        for item_id, amount in moved_balance_ids.items():
            dest_inc[f"gear.itemBalances.{destination}.{item_id}"] = amount
        if dest_inc:
            update_op["$inc"] = dest_inc
        if update_op:
            doc = await find_one_and_update_checked(
                db.characters,
                {"address": address, "id": character_id},
                update_op,
                return_document=ReturnDocument.AFTER,
            )
            if doc is None:
                return None
        await _set_storage_items(db, storage_type, address, character_id, remaining_storage_items)
        if moved_balance_ids:
            await _inc_storage_balances(db, storage_type, address, character_id,
                                        {k: -v for k, v in moved_balance_ids.items()})

    return BUILD_PLAYER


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


@_in_transaction
async def check_out_item_balance(address: str, character_id: str, item_id: str, amount: int = 1) -> Optional[Player]:
    """
    Move `amount` of `item_id` (a concrete crafted-item id) from
    `address`'s shared vault.itemBalances onto one of their characters'
    own itemBalances. Never capacity-gated - unlike resources/tools,
    itemBalances was never part of the crafting-vault redesign (nothing a
    recipe consumes ever lives there), so a character carrying crafted
    goods directly is still a normal, ungated transfer. Raises ValueError
    if the character is currently out on an adventure (Character.
    availability.inAdventure) - there's no reaching the shared vault
    mid-adventure, same as equip_item_from_pool/check_out_item_instance.
    """
    if amount <= 0:
        raise ValueError("amount must be positive")
    db = get_database()
    character_doc = await db.characters.find_one(
        {"address": address, "id": character_id}
    )
    if character_doc is None:
        return None
    if character_doc.get("availability", {}).get("inAdventure", False):
        raise ValueError("Character is out on an adventure - no reaching the shared vault")
    vault_coib = await _get_vault(db, address)
    if vault_coib["itemBalances"].get(item_id, 0) < amount:
        return None
    await _inc_vault_itembalances(db, address, {item_id: -amount})
    await _inc_storage_balances(db, "home", address, character_id, {item_id: amount})
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    return BUILD_PLAYER


@_in_transaction
async def check_in_item_balance(
    address: str, character_id: str, item_id: str, amount: int = 1, location: str = "home"
) -> Optional[Player]:
    """
    The reverse of check_out_item_balance - `location` ("home",
    "backpack", "saddlepack", or "cart") picks which bucket to deduct
    from. Home lives in the character_homes collection; the others are
    embedded in the player doc.
    """
    if amount <= 0:
        raise ValueError("amount must be positive")
    db = get_database()
    if location == "home":
        # Check home has enough, decrement it, then increment vault.
        home_doc = await db.character_homes.find_one({"address": address, "characterId": character_id})
        if not home_doc or home_doc.get("itemBalances", {}).get(item_id, 0) < amount:
            return None
        await _inc_storage_balances(db, "home", address, character_id, {item_id: -amount})
        await _inc_vault_itembalances(db, address, {item_id: amount})
        doc = await db.characters.find_one({"address": address, "id": character_id})
    else:
        doc = await find_one_and_update_checked(
            db.characters,
            {"address": address, "id": character_id, f"gear.itemBalances.{location}.{item_id}": {"$gte": amount},
            },
            {"$inc": {
                f"gear.itemBalances.{location}.{item_id}": -amount,
            }},
            return_document=ReturnDocument.AFTER,
        )
        if doc is not None:
            await _prune_char_zeros(db, address, character_id, doc, [f"gear.itemBalances.{location}.{item_id}"])
            await _inc_vault_itembalances(db, address, {item_id: amount})
    if doc is None:
        return None
    return BUILD_PLAYER


async def destroy_item_instance(address: str, character_id: str, instance_id: str) -> Optional[Player]:
    """
    Permanently remove one item instance from `address`'s shared pool
    (vault.items, location:"pool") - the Inventory tab's Vault grid
    "hold 5s to destroy" action (see InventoryTab.tsx). Only ever deletes
    from the pool, mirroring check_out_item_instance's own location:"pool"
    match, so an instance currently backpacked/equipped/borrowed for a
    craft (not reachable from that grid in the first place) can't be
    destroyed through this path. Returns None if no matching pooled
    instance exists, or the address/character pair doesn't match.
    """
    db = get_database()
    character_doc = await db.characters.find_one(
        {"address": address, "id": character_id}, {"_id": 1}
    )
    if character_doc is None:
        return None
    vault_dii = await _get_vault(db, address)
    instance = next(
        (i for i in vault_dii["items"] if i["instanceId"] == instance_id and i.get("location") == "pool"),
        None,
    )
    if instance is None:
        return None
    new_vault_items_dii = [i for i in vault_dii["items"] if i["instanceId"] != instance_id]
    await db.player_vaults.update_one(
        {"address": address},
        {"$set": {"items": new_vault_items_dii}},
        upsert=True,
    )
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    return await _build_player(db, address, character_id)


async def destroy_item_balance(address: str, character_id: str, item_id: str, amount: int = 1) -> Optional[Player]:
    """Permanently remove `amount` of `item_id` from `address`'s shared
    vault.itemBalances - the item-balance counterpart to
    destroy_item_instance."""
    if amount <= 0:
        raise ValueError("amount must be positive")
    db = get_database()
    character_doc = await db.characters.find_one(
        {"address": address, "id": character_id}, {"_id": 1}
    )
    if character_doc is None:
        return None
    vault_dib = await _get_vault(db, address)
    if vault_dib["itemBalances"].get(item_id, 0) < amount:
        return None
    await _inc_vault_itembalances(db, address, {item_id: -amount})
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    return await _build_player(db, address, character_id)


@_in_transaction
async def destroy_character_item_instance(address: str, character_id: str, instance_id: str) -> Optional[Player]:
    """
    Permanently remove one item instance from `character_id`'s own backpack,
    body, or home (not "crafting", borrowed for an in-progress craft) -
    character-owned counterpart to destroy_item_instance (which is vault-
    pool-only). Returns None if no matching instance exists on this
    character.
    """
    db = get_database()
    doc = await find_one_and_update_checked(
        db.characters,
        {"address": address, "id": character_id,
            "gear.items": {"$elemMatch": {"instanceId": instance_id, "location": {"$in": ["backpack", "body", "saddlepack"]}}},
        },
        {"$pull": {"gear.items": {"instanceId": instance_id}}},
        return_document=ReturnDocument.AFTER,
    )
    if doc is None:
        home_items_dci = await _get_storage_items(db, "home", address, character_id)
        found = any(i["instanceId"] == instance_id for i in home_items_dci)
        if not found:
            return None
        await _pull_storage_items(db, "home", address, character_id, [instance_id])
    return BUILD_PLAYER


async def destroy_character_item_balance(address: str, character_id: str, item_id: str, amount: int = 1) -> Optional[Player]:
    """Permanently remove `amount` of `item_id` from `character_id`'s own
    home itemBalances (character_homes collection)."""
    if amount <= 0:
        raise ValueError("amount must be positive")
    db = get_database()
    home_doc = await db.character_homes.find_one({"address": address, "characterId": character_id})
    if not home_doc or home_doc.get("itemBalances", {}).get(item_id, 0) < amount:
        return None
    await _inc_storage_balances(db, "home", address, character_id, {item_id: -amount})
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    return await _build_player(db, address, character_id)


def _max_move_amount(existing: int, stack_size: int, slot_cost: int, free_slots: int, available: int) -> int:
    """
    Same math as check_out_resource_to_backpack's own marginal-slot check,
    solved for the largest amount instead of checked against one fixed
    amount - see move_all_home_to_backpack, the only caller. Capped at
    `available` and never negative; 0 if there's no room for even one
    more unit.
    """
    if free_slots <= 0:
        return 0
    max_new_stacks = free_slots // slot_cost
    existing_stacks = math.ceil(existing / stack_size) if existing else 0
    max_total = (existing_stacks + max_new_stacks) * stack_size
    return max(0, min(available, max_total - existing))


@_in_transaction
async def move_all_storage_to_bags(
    address: str, character_id: str, storage_type: str = "home",
    instance_ids: Optional[List[str]] = None,
    balances: Optional[Dict[str, int]] = None,
) -> Optional[Player]:
    """
    Best-effort bulk move: everything in storage (home or camp) moves into
    bags (cart first, then saddlepack, then backpack) - only the given
    instances and stacked amounts when a selection is passed (see
    _storage_selection). Whatever doesn't fit stays in storage.
    """
    _check_storage_type(storage_type)
    db = get_database()
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    character = doc

    gear = character.get("gear", {})
    coll = db[STORAGE_COLLECTIONS[storage_type]]
    storage_doc = await coll.find_one({"address": address, "characterId": character_id})
    chosen_iids, chosen_balances = _storage_selection(storage_doc, instance_ids, balances)
    storage_instances = [
        i for i in (storage_doc or {}).get("items", [])
        if i.get("familyId") not in _CONTAINER_FAMILIES and i["instanceId"] in chosen_iids
    ]
    storage_item_balances = (storage_doc or {}).get("itemBalances", {})

    if not storage_instances and not chosen_balances:
        return None

    ct_cap = items_catalog.cart_capacity(character)
    ct_free = max(0, ct_cap - items_catalog.cart_slots_used(character)) if ct_cap else 0
    sp_cap = items_catalog.saddlepack_capacity(character)
    sp_free = max(0, sp_cap - items_catalog.saddlepack_slots_used(character)) if sp_cap else 0
    bp_cap = items_catalog.backpack_capacity(character)
    bp_free = max(0, bp_cap - items_catalog.backpack_slots_used(character)) if bp_cap else 0
    if ct_cap == 0 and sp_cap == 0 and bp_cap == 0:
        raise ValueError("No bags equipped")

    moved_to_cart: list = []
    moved_to_saddlepack: list = []
    moved_to_backpack: list = []
    moved_ids: set = set()
    for instance in storage_instances:
        fam = instance["familyId"]
        cost = items_catalog.slot_cost_for_family(fam)
        backpackable = items_catalog.ITEM_FAMILIES_BY_ID.get(fam)
        is_backpackable = backpackable.backpackable if backpackable else True
        if is_backpackable and cost <= ct_free:
            moved_to_cart.append({**instance, "location": "cart", "slotRef": []})
            moved_ids.add(instance["instanceId"])
            ct_free -= cost
        elif is_backpackable and cost <= sp_free:
            moved_to_saddlepack.append({**instance, "location": "saddlepack", "slotRef": []})
            moved_ids.add(instance["instanceId"])
            sp_free -= cost
        elif is_backpackable and cost <= bp_free:
            moved_to_backpack.append({**instance, "location": "backpack", "slotRef": []})
            moved_ids.add(instance["instanceId"])
            bp_free -= cost

    to_gear = moved_to_cart + moved_to_saddlepack + moved_to_backpack

    new_ct_balances = dict(gear.get("itemBalances", {}).get("cart", {}))
    new_sp_balances = dict(gear.get("itemBalances", {}).get("saddlepack", {}))
    new_bp_balances = dict(gear.get("itemBalances", {}).get("backpack", {}))
    new_storage_balances = dict(storage_item_balances)
    for item_id, qty in chosen_balances.items():
        if qty <= 0:
            continue
        remaining = qty
        stack_size, slot_cost = items_catalog.resolve_item_balance_stack(item_id)

        if remaining > 0 and ct_free > 0:
            existing = new_ct_balances.get(item_id, 0)
            move = _max_move_amount(existing, stack_size, slot_cost, ct_free, remaining)
            if move > 0:
                new_ct_balances[item_id] = existing + move
                remaining -= move
                ct_free -= (math.ceil((existing + move) / stack_size) - math.ceil(existing / stack_size)) * slot_cost

        if remaining > 0 and sp_free > 0:
            existing = new_sp_balances.get(item_id, 0)
            move = _max_move_amount(existing, stack_size, slot_cost, sp_free, remaining)
            if move > 0:
                new_sp_balances[item_id] = existing + move
                remaining -= move
                sp_free -= (math.ceil((existing + move) / stack_size) - math.ceil(existing / stack_size)) * slot_cost

        if remaining > 0 and bp_free > 0:
            existing = new_bp_balances.get(item_id, 0)
            move = _max_move_amount(existing, stack_size, slot_cost, bp_free, remaining)
            if move > 0:
                new_bp_balances[item_id] = existing + move
                remaining -= move
                bp_free -= (math.ceil((existing + move) / stack_size) - math.ceil(existing / stack_size)) * slot_cost

        # Only part of the stack may have been chosen - the rest stays put.
        new_storage_balances[item_id] = storage_item_balances.get(item_id, 0) - (qty - remaining)

    update_op: Dict = {"$set": {
        "gear.itemBalances.cart": _strip_zeros(new_ct_balances),
        "gear.itemBalances.saddlepack": _strip_zeros(new_sp_balances),
        "gear.itemBalances.backpack": _strip_zeros(new_bp_balances),
    }}
    if to_gear:
        update_op["$push"] = {"gear.items": {"$each": to_gear}}
    doc = await find_one_and_update_checked(
        db.characters,
        {"address": address, "id": character_id},
        update_op,
        return_document=ReturnDocument.AFTER,
    )
    if doc is None:
        return None
    remaining_items = [i for i in (storage_doc or {}).get("items", []) if i["instanceId"] not in moved_ids]
    await _set_storage_items(db, storage_type, address, character_id, remaining_items)
    await _set_storage_balances(db, storage_type, address, character_id, new_storage_balances)
    return True


_CONTAINER_FAMILIES = frozenset({"backpack", "saddlepack", "cart"})


def _recyclable_home_entries(character: dict, storage_type: str = "home"):
    """
    Yields (kind, id, entry, count, preselected, bucket) for every item
    instance (location matching storage_type) and itemBalances entry
    whose family has a recipe to salvage. Also yields the contents of
    containers (backpack/saddlepack/cart) sitting in storage, plus the
    containers themselves. `bucket` is where the thing lies: storage_type,
    or the container family for its contents.

    A character owns at most one backpack, saddlepack and cart, so a
    stored container's contents are its own. As a safety net, contents are
    never offered for a family that is also equipped (location "body") -
    an equipped bag's contents are never salvaged from storage. A stack
    inside a container gets the id "<family>:<itemId>", so it never merges
    with the same item lying loose in storage.
    """
    gear = character.get("gear", {})

    # Equipped = sitting in an equip slot (Back, the mount's bag slot, the
    # mount's Hitch): location "body" with a slotRef. Either one counts.
    equipped_containers = {
        instance.get("familyId") for instance in gear.get("items", [])
        if instance.get("familyId") in _CONTAINER_FAMILIES
        and (instance.get("location") == "body" or instance.get("slotRef"))
    }
    # Which containers are sitting in storage right now (and not worn)?
    home_containers: list[str] = []
    for instance in gear.get("items", []):
        if (
            instance.get("location") == storage_type
            and instance.get("familyId") in _CONTAINER_FAMILIES
            and instance["familyId"] not in equipped_containers
            and instance["familyId"] not in home_containers
        ):
            home_containers.append(instance["familyId"])

    for instance in gear.get("items", []):
        if instance.get("location") != storage_type:
            continue
        entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID.get(instance["itemId"])
        if entry is None:
            continue
        if instance.get("familyId") in _CONTAINER_FAMILIES:
            if recycling.has_recipe(entry.family_id):
                yield "instance", instance["instanceId"], entry, 1, True, storage_type
            continue
        if not recycling.has_recipe(entry.family_id):
            continue
        yield "instance", instance["instanceId"], entry, 1, True, storage_type

    # Contents of containers sitting in storage.
    for container_fam in home_containers:
        for instance in gear.get("items", []):
            if instance.get("location") != container_fam:
                continue
            entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID.get(instance["itemId"])
            if entry is None or not recycling.has_recipe(entry.family_id):
                continue
            yield "instance", instance["instanceId"], entry, 1, True, container_fam
        for item_id, qty in gear.get("itemBalances", {}).get(container_fam, {}).items():
            if qty <= 0:
                continue
            entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID.get(item_id)
            if entry is None or not recycling.has_recipe(entry.family_id):
                continue
            yield "balance", f"{container_fam}:{item_id}", entry, qty, True, container_fam

    # Storage's own balances (not inside a container).
    for item_id, qty in gear.get("itemBalances", {}).get(storage_type, {}).items():
        if qty <= 0:
            continue
        entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID.get(item_id)
        if entry is None or not recycling.has_recipe(entry.family_id):
            continue
        yield "balance", item_id, entry, qty, True, storage_type


async def preview_home_salvage(
    address: str, character_id: str, selected_ids: Optional[List[str]] = None,
    storage_type: str = "home",
) -> Optional[List[Dict[str, object]]]:
    """
    Read-only: every recyclable thing currently sitting in a character's
    own storage (see _recyclable_home_entries), one row per distinct thing,
    with what recycling ALL of it would hand back.

    When selected_ids is provided, only items whose id is in the set are
    included — plus the contents of any selected container (backpack,
    saddlepack, cart). This powers the multi-select salvage flow.
    """
    db = get_database()
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    character = doc
    storage_doc = await _storage_coll(db, storage_type).find_one(
        _storage_filter(address, character_id)
    )
    character.setdefault("gear", {})
    character["gear"].setdefault("itemBalances", {})
    character["gear"]["itemBalances"][storage_type] = (storage_doc or {}).get("itemBalances", {})
    character["gear"]["items"] = character["gear"].get("items", []) + (storage_doc or {}).get("items", [])

    # When filtering by selection, expand selected containers to include
    # their contents: find which container families are selected, then
    # include any entry whose location matches one of those families.
    allow_ids: Optional[set] = None
    allow_locations: set = set()
    if selected_ids is not None:
        allow_ids = set(selected_ids)
        gear = character.get("gear", {})
        for instance in gear.get("items", []):
            if instance["instanceId"] in allow_ids and instance.get("familyId") in _CONTAINER_FAMILIES:
                allow_locations.add(instance["familyId"])

    rows: List[Dict[str, object]] = []
    instances_by_id = {i["instanceId"]: i for i in character.get("gear", {}).get("items", [])}
    for kind, entry_id, entry, count, preselected, bucket in _recyclable_home_entries(character, storage_type):
        if allow_ids is not None:
            # Lying in storage: only when selected itself. Inside a stored
            # container: only when that container is selected.
            if bucket == storage_type:
                if entry_id not in allow_ids:
                    continue
            elif bucket not in allow_locations:
                continue
        condition = _instance_condition(instances_by_id.get(entry_id), entry) if kind == "instance" else "new"
        try:
            recoveries = recycling.resolve_salvage_preview(entry.family_id, entry.tier, character, count, condition=condition)
        except ValueError:
            continue
        if not recoveries:
            continue
        rows.append({
            "id": entry_id,
            "kind": kind,
            "name": entry.name,
            "tier": entry.tier,
            "owned": count,
            "recoveries": recoveries,
            "preselected": preselected,
            "condition": condition,
        })
    return rows


@_in_transaction
async def salvage_home(address: str, character_id: str, selected_ids: List[str], storage_type: str = "home") -> Optional[Player]:
    """
    The chopping block's own bulk action (see HomeView.tsx): salvages
    every selected storage item instance/itemBalance entry (ids from
    preview_home_salvage's own rows) at once, crediting ALL the recovered
    raw/processed materials straight into the same storage - never the
    backpack. Together with the multi-select bar (same popup, a chosen
    set) this is the only way to salvage. Computed once as a
    full replacement of gear.items/itemBalances in a single $set rather
    than per-id calls. An id that no longer qualifies (already gone, or
    no longer has a recipe) is silently skipped rather than failing the
    whole batch. Returns None if nothing in `selected_ids` actually
    salvaged (none given, or none of it still qualifies), or the
    address/character pair doesn't match.
    """
    if not selected_ids:
        return None
    selected = set(selected_ids)
    db = get_database()
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    character = doc
    storage_sc_doc = await _storage_coll(db, storage_type).find_one(
        _storage_filter(address, character_id)
    )
    character.setdefault("gear", {})
    character["gear"].setdefault("itemBalances", {})
    character["gear"]["itemBalances"][storage_type] = (storage_sc_doc or {}).get("itemBalances", {})
    home_items_sc = (storage_sc_doc or {}).get("items", [])
    home_item_iids = {i["instanceId"] for i in home_items_sc}
    character["gear"]["items"] = character["gear"].get("items", []) + home_items_sc

    salvaged_instance_ids: set = set()
    salvaged_balance_ids: set = set()
    recovered_totals: Dict[str, int] = {}

    instances_by_id = {i["instanceId"]: i for i in character.get("gear", {}).get("items", [])}
    for kind, entry_id, entry, count, _preselected, bucket in _recyclable_home_entries(character, storage_type):
        if entry_id not in selected:
            continue
        condition = _instance_condition(instances_by_id.get(entry_id), entry) if kind == "instance" else "new"
        try:
            recoveries = recycling.resolve_salvage_preview(entry.family_id, entry.tier, character, count, condition=condition)
        except ValueError:
            continue
        amounts = recycling.flatten_recovery(recoveries) if recoveries else {}
        for rid, qty in amounts.items():
            recovered_totals[rid] = recovered_totals.get(rid, 0) + qty
        if kind == "instance":
            salvaged_instance_ids.add(entry_id)
        else:
            salvaged_balance_ids.add((bucket, entry.id))

    if not salvaged_instance_ids and not salvaged_balance_ids:
        return None

    gear = character.get("gear", {})
    salvaged_from_home = salvaged_instance_ids & home_item_iids
    salvaged_from_gear = salvaged_instance_ids - home_item_iids

    new_gear_items = [
        instance for instance in gear.get("items", [])
        if instance["instanceId"] not in home_item_iids
        and not (instance.get("location") in ("backpack", "saddlepack", "cart") and instance["instanceId"] in salvaged_from_gear)
    ]
    new_home_items_sc = [i for i in home_items_sc if i["instanceId"] not in salvaged_from_home]

    update_sets: Dict[str, object] = {}
    for bucket in ("backpack", "saddlepack", "cart"):
        old_balances = gear.get("itemBalances", {}).get(bucket, {})
        if not old_balances:
            continue
        new_balances = {
            item_id: qty for item_id, qty in old_balances.items()
            if (bucket, item_id) not in salvaged_balance_ids and qty > 0
        }
        if new_balances != old_balances:
            update_sets[f"gear.itemBalances.{bucket}"] = new_balances

    old_home = character["gear"]["itemBalances"].get(storage_type, {})
    new_home_balances = {
        item_id: qty for item_id, qty in old_home.items()
        if (storage_type, item_id) not in salvaged_balance_ids and qty > 0
    }
    for rid, qty in recovered_totals.items():
        new_home_balances[rid] = new_home_balances.get(rid, 0) + qty

    sets: Dict[str, object] = {"gear.items": new_gear_items}
    sets.update(update_sets)
    doc = await find_one_and_update_checked(
        db.characters,
        {"address": address, "id": character_id},
        {"$set": sets},
        return_document=ReturnDocument.AFTER,
    )
    if doc is None:
        return None
    await _set_storage_items(db, storage_type, address, character_id, new_home_items_sc)
    await _set_storage_balances(db, storage_type, address, character_id, new_home_balances)
    return BUILD_PLAYER


@_in_transaction
async def bulk_move_vault(
    address: str, character_id: str,
    destination: str,
    instance_ids: List[str],
    balance_entries: List[dict],
) -> Optional[Player]:
    """
    Move multiple items from the player's shared vault to a destination
    in one DB operation.

    destination: "backpack" | "saddlepack" | "cart" | "home"

    instance_ids: list of instanceIds from vault.items
    balance_entries: list of {"id": item_id, "amount": int} from vault.itemBalances

    For backpack/saddlepack/cart: backpackable items fill the container up to
    capacity; anything that doesn't fit (or isn't backpackable) overflows
    into home. For home: everything goes straight to home.
    """
    db = get_database()
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    character = doc
    if character.get("availability", {}).get("inAdventure", False):
        return None

    vault_bmv = await _get_vault(db, address)
    vault_items = vault_bmv["items"]
    vault_items_by_iid = {i["instanceId"]: i for i in vault_items}
    vault_balances = vault_bmv["itemBalances"]

    capacity_gated = destination != "home"
    remaining = 0
    if capacity_gated:
        if destination == "backpack":
            capacity = items_catalog.backpack_capacity(character)
            used = items_catalog.backpack_slots_used(character)
        elif destination == "saddlepack":
            capacity = items_catalog.saddlepack_capacity(character)
            used = items_catalog.saddlepack_slots_used(character)
        else:
            capacity = items_catalog.cart_capacity(character)
            used = items_catalog.cart_slots_used(character)
        remaining = max(0, capacity - used)

    dest_instance_ids: set = set()
    home_instance_ids: set = set()
    dest_balance_ids: Dict[str, int] = {}
    home_balance_ids: Dict[str, int] = {}

    for iid in instance_ids:
        inst = vault_items_by_iid.get(iid)
        if inst is None:
            continue
        family_id = inst.get("familyId", "")
        if capacity_gated:
            family = items_catalog.ITEM_FAMILIES_BY_ID.get(family_id)
            if family and not family.backpackable:
                home_instance_ids.add(iid)
                continue
            cost = items_catalog.slot_cost_for_family(family_id)
            if cost > remaining:
                home_instance_ids.add(iid)
                continue
            remaining -= cost
            dest_instance_ids.add(iid)
        else:
            dest_instance_ids.add(iid)

    for entry in balance_entries:
        item_id = entry["id"]
        amount = entry.get("amount", 0)
        held = vault_balances.get(item_id, 0)
        if amount <= 0 or held < amount:
            continue
        if capacity_gated:
            catalog_entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID.get(item_id)
            if catalog_entry:
                family = items_catalog.ITEM_FAMILIES_BY_ID.get(catalog_entry.family_id)
                if family and not family.backpackable:
                    home_balance_ids[item_id] = amount
                    continue
            stack_size, slot_cost = items_catalog.resolve_item_balance_stack(item_id)
            existing_dest = character.get("gear", {}).get("itemBalances", {}).get(destination, {}).get(item_id, 0)
            marginal = (
                math.ceil((existing_dest + amount) / stack_size) - math.ceil(existing_dest / stack_size)
            ) * slot_cost
            if marginal > remaining:
                home_balance_ids[item_id] = amount
                continue
            remaining -= marginal
            dest_balance_ids[item_id] = amount
        else:
            dest_balance_ids[item_id] = amount

    all_moved_iids = dest_instance_ids | home_instance_ids
    if not all_moved_iids and not dest_balance_ids and not home_balance_ids:
        return None

    new_vault_items = [i for i in vault_items if i["instanceId"] not in all_moved_iids]

    gear_bound = [
        {**vault_items_by_iid[iid], "location": destination, "slotRef": []}
        for iid in dest_instance_ids
        if destination != "home"
    ]
    home_bound_instances = [
        {**vault_items_by_iid[iid], "location": "home", "slotRef": []}
        for iid in home_instance_ids
    ]
    if destination == "home":
        home_bound_instances += [
            {**vault_items_by_iid[iid], "location": "home", "slotRef": []}
            for iid in dest_instance_ids
        ]

    char_inc: Dict[str, int] = {}
    vault_dec_bmv: Dict[str, int] = {}
    for item_id, amount in dest_balance_ids.items():
        vault_dec_bmv[item_id] = vault_dec_bmv.get(item_id, 0) - amount
        if destination != "home":
            char_inc[f"gear.itemBalances.{destination}.{item_id}"] = amount
    for item_id, amount in home_balance_ids.items():
        vault_dec_bmv[item_id] = vault_dec_bmv.get(item_id, 0) - amount

    update: Dict = {}
    if gear_bound:
        update["$push"] = {"gear.items": {"$each": gear_bound}}
    if char_inc:
        update["$inc"] = char_inc

    if update:
        doc = await find_one_and_update_checked(
            db.characters,
            {"address": address, "id": character_id},
            update,
            return_document=ReturnDocument.AFTER,
        )
    else:
        doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None

    await db.player_vaults.update_one(
        {"address": address},
        {"$set": {"items": new_vault_items}},
        upsert=True,
    )
    if vault_dec_bmv:
        await _inc_vault_itembalances(db, address, vault_dec_bmv)
    if home_bound_instances:
        await _push_storage_items(db, "home", address, character_id, home_bound_instances)
    home_credits = {}
    if destination == "home":
        home_credits.update(dest_balance_ids)
    home_credits.update(home_balance_ids)
    if home_credits:
        await _inc_storage_balances(db, "home", address, character_id, home_credits)
    return BUILD_PLAYER
