"""Equipping and unequipping items on a character's body, mount and companion."""

import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional
from pymongo import ReturnDocument
from backend import items_catalog
from backend.db import find_one_and_update_checked, get_database

from backend.players import (
    BUILD_PLAYER,
    Player,
    STORAGE_COLLECTIONS,
    _get_storage_items,
    _get_vault,
    _in_transaction,
    _inc_storage_balances,
    _inc_vault_itembalances,
    _pull_storage_items,
    _push_storage_items,
    _set_storage_balances,
)


_MOUNT_SUB_SLOTS = frozenset({"Bridle", "Saddle", "Barding", "Saddlepack", "Hitch"})


_COMPANION_SUB_SLOTS = frozenset({"Charm", "Rune"})


def _has_parent_equipped(character: dict, parent_slot: str) -> bool:
    """True when the character has something equipped in the given slot."""
    return any(
        i.get("location") == "body" and parent_slot in i.get("slotRef", [])
        for i in character.get("gear", {}).get("items", [])
    )


@_in_transaction
async def equip_item(address: str, character_id: str, instance_id: str, slots: List[str], amount: Optional[int] = None, from_location: Optional[str] = None) -> Optional[Player]:
    """
    Equip one of a character's own item instances into `slots` - exactly
    the slot names its family requires: one slot for an ordinary item, or
    both of a twoHanded family's two named slots at once (order doesn't
    matter). Once equipped, slotRef holds every slot name the instance
    occupies - for a twoHanded item, both at once - which is what makes the
    occupancy check below correctly block a later attempt to equip
    something else into just one of those slots.

    Raises ValueError if `slots` doesn't exactly match one of the instance's
    family's equip_slots groups (e.g. both hands together for a two-handed
    item, or a single named slot for an ordinary one - see items_catalog.
    ItemFamily.equip_slots). Returns None if the instance isn't
    found backpacked/home-stored/saddlepacked/equipped on this character (a
    location:"crafting" one is borrowed for an in-progress craft and can't
    be touched until it's released - see start_craft/finish_craft), or if
    any of `slots` is already occupied by another equipped instance.

    Source location:"body" is allowed too - not just backpack/home/
    saddlepack - so this same function doubles as the reslot action: moving
    an already-equipped instance to a DIFFERENT one of its own family's
    equip_slots groups (swap hands, move a dagger from Left Hand to Girdle,
    ...) without unequipping it first. The occupancy check below already
    excludes this instance's own id from "already occupied by another
    instance", so reslotting into overlapping slots (e.g. Left Hand ->
    Right Hand while nothing else is equipped there) works with no special
    casing.
    """
    db = get_database()
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    character = doc
    # "home"/"saddlepack" count as equippable sources too - unequip_item can
    # leave an instance there, and there's no other path back to "body" for
    # it, so it must be re-equippable directly from either. "body" itself is
    # also allowed - see the reslot note above.
    instance = next(
        (
            i for i in character.get("gear", {}).get("items", [])
            if i["instanceId"] == instance_id and i.get("location") in ("backpack", "saddlepack", "cart", "body")
        ),
        None,
    )
    if instance is None:
        home_items_eq = await _get_storage_items(db, "home", address, character_id)
        instance = next(
            (i for i in home_items_eq if i["instanceId"] == instance_id and i.get("location") == "home"),
            None,
        )
    if instance is None:
        camp_items_eq = await _get_storage_items(db, "camp", address, character_id)
        instance = next(
            (i for i in camp_items_eq if i["instanceId"] == instance_id and i.get("location") == "camp"),
            None,
        )

    is_balance_equip = False
    is_balance_merge = False
    equip_qty = 1
    balance_bucket: Optional[str] = None
    existing_equipped: Optional[dict] = None
    if instance is None:
        balance_id = instance_id
        buckets = ("backpack", "home", "camp", "saddlepack", "cart")
        if from_location and from_location in buckets:
            buckets = (from_location,) + tuple(b for b in buckets if b != from_location)
        for bucket in buckets:
            if bucket in ("home", "camp"):
                stor_doc = await db[STORAGE_COLLECTIONS[bucket]].find_one({"address": address, "characterId": character_id})
                qty = (stor_doc or {}).get("itemBalances", {}).get(balance_id, 0)
                if qty > 0:
                    balance_bucket = bucket
                    break
            else:
                qty = character.get("gear", {}).get("itemBalances", {}).get(bucket, {}).get(balance_id, 0)
                if qty > 0:
                    balance_bucket = bucket
                    break
        if balance_bucket is None:
            return None
        entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID.get(balance_id)
        if entry is None:
            return None
        family = items_catalog.ITEM_FAMILIES_BY_ID.get(entry.family_id)
        if family is None:
            return None
        if family.stack_size > 1 and not family.equip_slots:
            raise ValueError("Stackable items cannot be equipped")
        equip_qty = min(amount or 1, qty) if family.stack_size > 1 else 1
        existing_equipped = next(
            (i for i in character.get("gear", {}).get("items", [])
             if i.get("itemId") == balance_id and i.get("location") == "body"
             and sorted(i.get("slotRef", [])) == sorted(slots)),
            None,
        ) if family.stack_size > 1 else None
        if existing_equipped:
            current_qty = existing_equipped.get("quantity", 1)
            room = family.stack_size - current_qty
            if room <= 0:
                raise ValueError("Stack is full")
            equip_qty = min(equip_qty, room)
            instance = existing_equipped
            is_balance_equip = True
            source_location = balance_bucket
            is_balance_merge = True
        else:
            instance = {
                "instanceId": uuid.uuid4().hex,
                "itemId": balance_id,
                "familyId": entry.family_id,
                "quality": None,
                "location": balance_bucket,
                "slotRef": [],
                "createdAt": datetime.now(timezone.utc).isoformat(),
            }
            if family.stack_size > 1:
                instance["quantity"] = equip_qty
            is_balance_equip = True
            source_location = balance_bucket
            is_balance_merge = False
    else:
        source_location = instance["location"]
        family = items_catalog.ITEM_FAMILIES_BY_ID.get(instance["familyId"])

    if family is None:
        raise ValueError(f"Unknown item family: {instance['familyId']}")

    if not any(sorted(slots) == sorted(group) for group in family.equip_slots):
        options = " or ".join("+".join(group) for group in family.equip_slots)
        raise ValueError(f"{family.family_id} must be equipped into one of: {options}")

    slot_set = frozenset(slots)
    if slot_set & _MOUNT_SUB_SLOTS and not _has_parent_equipped(character, "Mount"):
        raise ValueError("Equip a mount first")
    if slot_set & _COMPANION_SUB_SLOTS and not _has_parent_equipped(character, "Companion"):
        raise ValueError("Equip a companion first")

    # One backpack (and separately, one saddlepack) per character, total -
    # see equip_item_from_pool's identical check for why. Only relevant
    # when this instance is actually MOVING onto the body from somewhere
    # else (home/backpack/saddlepack) - a pure body->body reslot
    # (source_location == "body") is the SAME already-worn one changing
    # slots, never a second one appearing, so that case is exempt.
    if family.family_id in ("backpack", "saddlepack", "cart") and source_location != "body":
        other = next(
            (i for i in character.get("gear", {}).get("items", [])
             if i.get("location") == "body"
             and i.get("familyId") == family.family_id
             and i["instanceId"] != instance_id),
            None,
        )
        if other is None:
            home_items_chk = await _get_storage_items(db, "home", address, character_id)
            other = next(
                (i for i in home_items_chk
                 if i.get("familyId") == family.family_id
                 and i["instanceId"] != instance_id),
                None,
            )
        if other:
            where = "equipped" if other.get("location") == "body" else "in your home"
            raise ValueError(f"You already have a {family.family_id} {where}")

    # Replaces the whole matched array element in one $set, rather than two
    # separate dotted-path $set keys (location, slotRef) both routed
    # through the same $[item] array filter - see unequip_item's identical
    # fix for why (this environment's Firestore MongoDB-compatible backend
    # was observed silently dropping the second of two array-filtered $set
    # keys in one update).
    equipped_instance = {**instance, "location": "body", "slotRef": slots}

    if is_balance_equip and is_balance_merge:
        item_idx = next(
            i for i, it in enumerate(character.get("gear", {}).get("items", []))
            if it["instanceId"] == existing_equipped["instanceId"]
        )
        qty_path = f"gear.items.{item_idx}.quantity"
        if balance_bucket in ("home", "camp"):
            await _inc_storage_balances(db, balance_bucket, address, character_id, {balance_id: -equip_qty})
            doc = await find_one_and_update_checked(
                db.characters,
                {"address": address, "id": character_id},
                {"$inc": {qty_path: equip_qty}},
                return_document=ReturnDocument.AFTER,
            )
        else:
            balance_path = f"gear.itemBalances.{balance_bucket}.{balance_id}"
            doc = await find_one_and_update_checked(
                db.characters,
                {
                    "address": address,
                    balance_path: {"$gte": equip_qty},
                },
                {
                    "$inc": {balance_path: -equip_qty, qty_path: equip_qty},
                },
                return_document=ReturnDocument.AFTER,
            )
    elif is_balance_equip:
        if balance_bucket in ("home", "camp"):
            await _inc_storage_balances(db, balance_bucket, address, character_id, {balance_id: -equip_qty})
            doc = await find_one_and_update_checked(
                db.characters,
                {"address": address, "id": character_id,
                    "gear.items": {
                        "$not": {
                            "$elemMatch": {
                                "slotRef": {"$in": slots}},
                        }
                    },
                },
                {
                    "$push": {"gear.items": equipped_instance},
                },
                return_document=ReturnDocument.AFTER,
            )
            if doc is None:
                await _inc_storage_balances(db, balance_bucket, address, character_id, {balance_id: equip_qty})
        else:
            balance_path = f"gear.itemBalances.{balance_bucket}.{balance_id}"
            doc = await find_one_and_update_checked(
                db.characters,
                {"address": address, "id": character_id,
                            "gear.items": {
                                "$not": {
                                    "$elemMatch": {
                                        "slotRef": {"$in": slots}},
                        }
                    },
                    balance_path: {"$gte": equip_qty},
                },
                {
                    "$inc": {balance_path: -equip_qty},
                    "$push": {"gear.items": equipped_instance},
                },
                return_document=ReturnDocument.AFTER,
            )
    elif (
        source_location == "body"
        and family is not None
        and family.stack_size > 1
        and instance.get("quantity", 1) > 0
    ):
        target_instance = next(
            (i for i in character.get("gear", {}).get("items", [])
             if i["instanceId"] != instance_id
             and i.get("itemId") == instance.get("itemId")
             and i.get("location") == "body"
             and any(s in (i.get("slotRef") or []) for s in slots)),
            None,
        )
        if target_instance:
            src_qty = instance.get("quantity", 1)
            tgt_qty = target_instance.get("quantity", 1)
            room = family.stack_size - tgt_qty
            transfer = min(amount or src_qty, src_qty, room)
            if transfer <= 0:
                raise ValueError("Stack is full")
            leftover = src_qty - transfer
            filt = {"address": address, "id": character_id}
            src_iid = instance_id
            tgt_iid = target_instance["instanceId"]
            if leftover > 0:
                await db.characters.update_one(
                    {**filt, "gear.items.instanceId": src_iid},
                    {"$set": {"gear.items.$.quantity": leftover}},
                )
                doc = await find_one_and_update_checked(
                    db.characters,
                    {**filt, "gear.items.instanceId": tgt_iid},
                    {"$set": {"gear.items.$.quantity": tgt_qty + transfer}},
                    return_document=ReturnDocument.AFTER,
                )
            else:
                await db.characters.update_one(
                    {**filt, "gear.items.instanceId": tgt_iid},
                    {"$set": {"gear.items.$.quantity": tgt_qty + transfer}},
                )
                doc = await find_one_and_update_checked(
                    db.characters,
                    filt,
                    {"$pull": {"gear.items": {"instanceId": src_iid}}},
                    return_document=ReturnDocument.AFTER,
                )
        else:
            doc = await find_one_and_update_checked(
                db.characters,
                {
                    "address": address,
                    "id": character_id,
                    "$and": [
                        {"gear.items": {"$elemMatch": {"instanceId": instance_id, "location": source_location}}},
                        {"gear.items": {"$not": {"$elemMatch": {"instanceId": {"$ne": instance_id}, "slotRef": {"$in": slots}}}}},
                    ],
                },
                {"$set": {"gear.items.$[item]": equipped_instance}},
                array_filters=[{"item.instanceId": instance_id, "item.location": source_location}],
                return_document=ReturnDocument.AFTER,
            )
    elif source_location in ("home", "camp"):
        await _pull_storage_items(db, source_location, address, character_id, [instance_id])
        doc = await find_one_and_update_checked(
            db.characters,
            {
                "address": address,
                "id": character_id,
                "gear.items": {"$not": {"$elemMatch": {"instanceId": {"$ne": instance_id}, "slotRef": {"$in": slots}}}},
            },
            {"$push": {"gear.items": equipped_instance}},
            return_document=ReturnDocument.AFTER,
        )
        if doc is None:
            await _push_storage_items(db, source_location, address, character_id, [{**instance, "location": source_location, "slotRef": []}])
    else:
        doc = await find_one_and_update_checked(
            db.characters,
            {
                "address": address,
                "id": character_id,
                "$and": [
                    {"gear.items": {"$elemMatch": {"instanceId": instance_id, "location": source_location}}},
                    {"gear.items": {"$not": {"$elemMatch": {"instanceId": {"$ne": instance_id}, "slotRef": {"$in": slots}}}}},
                ],
            },
            {"$set": {"gear.items.$[item]": equipped_instance}},
            array_filters=[{"item.instanceId": instance_id, "item.location": source_location}],
            return_document=ReturnDocument.AFTER,
        )
    if doc is None:
        return None
    return True


@_in_transaction
async def equip_item_from_pool(address: str, character_id: str, instance_id: str, slots: List[str], amount: Optional[int] = None) -> Optional[Player]:
    """
    Equip one item instance straight from `address`'s shared pool
    (vault.items, location:"pool") into `slots` on one of their
    characters - unlike the check-out-then-equip flow (still used by the
    frontend's "Move to backpack" action), this never routes through the
    backpack at all, so it's never gated by backpack_capacity(): an item
    landing straight in a hand/body slot never occupies a backpack slot in
    the first place (backpack_slots_used only counts location:"backpack"
    instances), so requiring backpack room for it was never correct - it
    also meant a character with no backpack yet worn couldn't equip even a
    bare weapon into an empty hand, a chicken-and-egg gate purely from
    routing through an unrelated intermediate step.

    Same validation as equip_item otherwise: raises ValueError if `slots`
    doesn't exactly match one of the family's equip_slots groups, or a
    the
    character is currently out on an adventure (Character.availability.
    inAdventure - there's no reaching the shared vault mid-adventure, same
    reasoning as unequip_item never sending a freed item back to it while
    that's true). Returns None if the instance isn't in the pool, the
    address/character pair doesn't match, or any of `slots` is already
    occupied by another equipped instance.
    """
    db = get_database()
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    character = doc
    if character.get("availability", {}).get("inAdventure", False):
        raise ValueError("Character is out on an adventure - no reaching the shared vault")
    vault_efp = await _get_vault(db, address)
    instance = next(
        (i for i in vault_efp["items"] if i["instanceId"] == instance_id),
        None,
    )

    # Balance-item path: instance_id is actually a concrete item id (e.g.
    # "rope_1") living in vault.itemBalances rather than vault.items.
    # Promote units to a temporary instance so they can be equipped, or
    # merge into an existing equipped stack of the same item.
    is_balance_equip = False
    is_balance_merge = False
    equip_qty = 1
    balance_id: Optional[str] = None
    existing_equipped: Optional[dict] = None
    if instance is None:
        balance_id = instance_id
        balance_qty = vault_efp["itemBalances"].get(balance_id, 0)
        if balance_qty <= 0:
            return None
        entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID.get(balance_id)
        if entry is None:
            return None
        family = items_catalog.ITEM_FAMILIES_BY_ID.get(entry.family_id)
        if family is None:
            return None
        if family.stack_size > 1 and not family.equip_slots:
            raise ValueError("Stackable items cannot be equipped")
        equip_qty = min(amount or 1, balance_qty) if family.stack_size > 1 else 1
        existing_equipped = next(
            (i for i in character.get("gear", {}).get("items", [])
             if i.get("itemId") == balance_id and i.get("location") == "body"
             and sorted(i.get("slotRef", [])) == sorted(slots)),
            None,
        ) if family.stack_size > 1 else None
        if existing_equipped:
            current_qty = existing_equipped.get("quantity", 1)
            room = family.stack_size - current_qty
            if room <= 0:
                raise ValueError("Stack is full")
            equip_qty = min(equip_qty, room)
            instance = existing_equipped
            is_balance_equip = True
            is_balance_merge = True
        else:
            instance = {
                "instanceId": uuid.uuid4().hex,
                "itemId": balance_id,
                "familyId": entry.family_id,
                "quality": None,
                "location": "pool",
                "slotRef": [],
                "createdAt": datetime.now(timezone.utc).isoformat(),
            }
            if family.stack_size > 1:
                instance["quantity"] = equip_qty
            is_balance_equip = True
    else:
        family = items_catalog.ITEM_FAMILIES_BY_ID.get(instance["familyId"])

    if family is None:
        raise ValueError(f"Unknown item family: {instance['familyId']}")

    if not any(sorted(slots) == sorted(group) for group in family.equip_slots):
        options = " or ".join("+".join(group) for group in family.equip_slots)
        raise ValueError(f"{family.family_id} must be equipped into one of: {options}")

    slot_set = frozenset(slots)
    if slot_set & _MOUNT_SUB_SLOTS and not _has_parent_equipped(character, "Mount"):
        raise ValueError("Equip a mount first")
    if slot_set & _COMPANION_SUB_SLOTS and not _has_parent_equipped(character, "Companion"):
        raise ValueError("Equip a companion first")

    for container_fam, checker in (
        ("backpack", items_catalog.has_backpack_available),
        ("saddlepack", items_catalog.has_saddlepack_available),
        ("cart", items_catalog.has_cart_available),
    ):
        if instance["familyId"] == container_fam and checker(character):
            existing = next(
                (i for i in character.get("gear", {}).get("items", [])
                 if i.get("familyId") == container_fam and i.get("location") == "body"),
                None,
            )
            if existing is None:
                home_items_efp = await _get_storage_items(db, "home", address, character_id)
                existing = next(
                    (i for i in home_items_efp if i.get("familyId") == container_fam), None,
                )
            where = "equipped" if existing and existing.get("location") == "body" else "in your home"
            raise ValueError(f"You already have a {container_fam} {where}")

    equipped_instance = {**instance, "location": "body", "slotRef": slots}

    if is_balance_equip and is_balance_merge:
        if vault_efp["itemBalances"].get(balance_id, 0) < equip_qty:
            return None
        item_idx = next(
            i for i, it in enumerate(character.get("gear", {}).get("items", []))
            if it["instanceId"] == existing_equipped["instanceId"]
        )
        qty_path = f"gear.items.{item_idx}.quantity"
        await _inc_vault_itembalances(db, address, {balance_id: -equip_qty})
        doc = await find_one_and_update_checked(
            db.characters,
            {"address": address, "id": character_id},
            {"$inc": {qty_path: equip_qty}},
            return_document=ReturnDocument.AFTER,
        )
    elif is_balance_equip:
        if vault_efp["itemBalances"].get(balance_id, 0) < equip_qty:
            return None
        await _inc_vault_itembalances(db, address, {balance_id: -equip_qty})
        doc = await find_one_and_update_checked(
            db.characters,
            {"address": address, "id": character_id,
                        "gear.items": {
                            "$not": {
                                "$elemMatch": {
                                    "slotRef": {"$in": slots}},
                    }
                },
            },
            {"$push": {"gear.items": equipped_instance}},
            return_document=ReturnDocument.AFTER,
        )
        if doc is None:
            await _inc_vault_itembalances(db, address, {balance_id: equip_qty})
    else:
        # Pull instance from vault, push to character gear.
        pool_instance_efp = next(
            (i for i in vault_efp["items"] if i["instanceId"] == instance_id and i.get("location") == "pool"),
            None,
        )
        if pool_instance_efp is None:
            return None
        new_vault_items_efp = [i for i in vault_efp["items"] if i["instanceId"] != instance_id]
        await db.player_vaults.update_one(
            {"address": address},
            {"$set": {"items": new_vault_items_efp}},
            upsert=True,
        )
        doc = await find_one_and_update_checked(
            db.characters,
            {"address": address, "id": character_id,
                        "gear.items": {
                            "$not": {
                                "$elemMatch": {
                                    "instanceId": {"$ne": instance_id},
                                    "slotRef": {"$in": slots}},
                    }
                },
            },
            {"$push": {"gear.items": equipped_instance}},
            return_document=ReturnDocument.AFTER,
        )
    if doc is None:
        return None
    return BUILD_PLAYER


@_in_transaction
async def unequip_item(
    address: str, character_id: str, instance_id: str, destination: Optional[str] = None, amount: Optional[int] = None
) -> Optional[Player]:
    """
    Unequip one of a character's item instances - clears slotRef to []
    (freeing both slots at once for a two-handed item) either way.

    `destination` picks where it lands:
    - None (default) - automatic, based on Character.in_adventure
      (player-toggled - see set_in_adventure): "home" while True (still
      this character's own, but NOT counted against backpack capacity -
      there's no shared vault to send it back to mid-adventure), or the
      player's shared vault (location:"pool") while False - safely at
      base, there's no reason to keep it personally held at all.
    - "backpack" / "saddlepack" - skips the vault/home choice entirely,
      landing straight in one of this character's own carry locations
      instead, regardless of in_adventure. Raises ValueError if the
      character doesn't actually have that container equipped (a worn
      backpack for "backpack"; a mount's saddlebags - see
      items_catalog.has_saddlepack_equipped - for "saddlepack").

    Never capacity-gated either way (see the item-instance plan's
    "Backpack capacity" section). Returns None if the instance isn't found
    equipped ("body") on this character - a location:"crafting" one is
    borrowed for an in-progress craft and can't be touched until it's
    released (see start_craft/finish_craft).

    Unequipping a family:"backpack" or family:"saddlepack" instance
    straight to the shared vault (target_location "pool") also empties the
    corresponding storage bucket into the vault first, in the same update.
    Unequipping either container to "home" cascades its contents to home
    too (gear.items location:"backpack/saddlepack" → "home",
    gear.itemBalances.backpack/saddlepack merged into
    gear.itemBalances.home) so items land at home
    individually rather than staying locked inside an unequipped container.

    Unequipping a mount or companion (slotRef contains "Mount"/"Companion")
    also cascades every item in its sub-slots (Bridle, Saddle, Barding,
    Saddlepack, Hitch, Charm) to the same destination - vault when not in
    adventure, home when in adventure.  If a saddlepack or cart is among
    those sub-items its own storage bucket is emptied the same way as if it
    were unequipped directly.
    """
    db = get_database()
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    character = doc
    instance = next(
        (i for i in character.get("gear", {}).get("items", []) if i["instanceId"] == instance_id and i.get("location") == "body"),
        None,
    )
    if instance is None:
        return None

    family_obj = items_catalog.ITEM_FAMILIES_BY_ID.get(instance.get("familyId", ""))
    is_balance_origin = (
        family_obj is not None
        and not family_obj.needs_item_definition
        and (family_obj.stack_size <= 1 or bool(family_obj.equip_slots))
    )

    if destination == "backpack" and not items_catalog.has_backpack_available(character):
        raise ValueError("No backpack equipped")
    if destination == "saddlepack":
        sp_cap = items_catalog.saddlepack_capacity(character)
        if sp_cap == 0:
            raise ValueError("No saddlepack equipped")
        sp_cost = items_catalog.slot_cost_for_family(instance["familyId"])
        if items_catalog.saddlepack_slots_used(character) + sp_cost > sp_cap:
            raise ValueError("Saddlepack is full")
    if destination == "cart":
        cart_cap = items_catalog.cart_capacity(character)
        if cart_cap == 0:
            raise ValueError("No cart equipped")
        cart_cost = items_catalog.slot_cost_for_family(instance["familyId"])
        if items_catalog.cart_slots_used(character) + cart_cost > cart_cap:
            raise ValueError("Cart is full")

    target_location = destination or ("home" if character.get("availability", {}).get("inAdventure", False) else "pool")

    # Which sub-slots to cascade depends on what's being unequipped:
    # mount strips mount gear, companion strips companion gear.
    instance_slots = set(instance.get("slotRef", []))
    is_mount = "Mount" in instance_slots
    is_companion = "Companion" in instance_slots
    cascade_sub_slots: frozenset[str] = frozenset()
    if is_mount:
        cascade_sub_slots = _MOUNT_SUB_SLOTS
    elif is_companion:
        cascade_sub_slots = _COMPANION_SUB_SLOTS
    is_mount_or_companion = is_mount or is_companion

    if target_location == "pool":
        pooled_instances: list = [] if is_balance_origin else [{**instance, "location": "pool", "slotRef": []}]
        pull_ids = [instance_id]
        vault_balance_inc: Dict[str, int] = {}
        if is_balance_origin:
            vault_balance_inc[instance['itemId']] = instance.get("quantity", 1)

        # This instance IS the currently-equipped backpack (location:
        # "body" was just required to find it above), so its storage
        # bucket is unambiguously "in use" right now - cascade whatever's
        # in it along with it. See this function's own docstring.
        clear_sets: Dict[str, object] = {}
        if instance["familyId"] == "backpack":
            for other in character.get("gear", {}).get("items", []):
                if other.get("location") == "backpack":
                    pooled_instances.append({**other, "location": "pool", "slotRef": []})
                    pull_ids.append(other["instanceId"])
            for item_id, qty in character.get("gear", {}).get("itemBalances", {}).get("backpack", {}).items():
                if qty > 0:
                    vault_balance_inc[item_id] = vault_balance_inc.get(item_id, 0) + qty
            clear_sets["gear.itemBalances.backpack"] = {}

        if instance["familyId"] == "saddlepack":
            for other in character.get("gear", {}).get("items", []):
                if other.get("location") == "saddlepack":
                    pooled_instances.append({**other, "location": "pool", "slotRef": []})
                    pull_ids.append(other["instanceId"])
            for item_id, qty in character.get("gear", {}).get("itemBalances", {}).get("saddlepack", {}).items():
                if qty > 0:
                    vault_balance_inc[item_id] = vault_balance_inc.get(item_id, 0) + qty
            clear_sets["gear.itemBalances.saddlepack"] = {}

        if instance["familyId"] == "cart":
            for other in character.get("gear", {}).get("items", []):
                if other.get("location") == "cart":
                    pooled_instances.append({**other, "location": "pool", "slotRef": []})
                    pull_ids.append(other["instanceId"])
            for item_id, qty in character.get("gear", {}).get("itemBalances", {}).get("cart", {}).items():
                if qty > 0:
                    vault_balance_inc[item_id] = vault_balance_inc.get(item_id, 0) + qty
            clear_sets["gear.itemBalances.cart"] = {}

        if is_mount_or_companion:
            # Cascade every item occupying a mount/companion sub-slot to the vault.
            # For saddlepack or cart among those, also empty their storage.
            for other in character.get("gear", {}).get("items", []):
                if other.get("location") == "body" and other["instanceId"] != instance_id:
                    if set(other.get("slotRef", [])) & cascade_sub_slots:
                        pooled_instances.append({**other, "location": "pool", "slotRef": []})
                        pull_ids.append(other["instanceId"])
                        if other["familyId"] == "saddlepack":
                            for si in character.get("gear", {}).get("items", []):
                                if si.get("location") == "saddlepack":
                                    pooled_instances.append({**si, "location": "pool", "slotRef": []})
                                    pull_ids.append(si["instanceId"])
                            for item_id, qty in character.get("gear", {}).get("itemBalances", {}).get("saddlepack", {}).items():
                                if qty > 0:
                                    vault_balance_inc[item_id] = vault_balance_inc.get(item_id, 0) + qty
                            clear_sets["gear.itemBalances.saddlepack"] = {}
                        if other["familyId"] == "cart":
                            for ci in character.get("gear", {}).get("items", []):
                                if ci.get("location") == "cart":
                                    pooled_instances.append({**ci, "location": "pool", "slotRef": []})
                                    pull_ids.append(ci["instanceId"])
                            for item_id, qty in character.get("gear", {}).get("itemBalances", {}).get("cart", {}).items():
                                if qty > 0:
                                    vault_balance_inc[item_id] = vault_balance_inc.get(item_id, 0) + qty
                            clear_sets["gear.itemBalances.cart"] = {}

        update: Dict = {
            "$pull": {"gear.items": {"instanceId": {"$in": pull_ids}}},
        }
        if clear_sets:
            update["$set"] = clear_sets

        doc = await find_one_and_update_checked(
            db.characters,
            {"address": address, "id": character_id, "gear.items": {"$elemMatch": {"instanceId": instance_id, "location": "body"}}},
            update,
            return_document=ReturnDocument.AFTER,
        )
        if doc is not None:
            if vault_balance_inc:
                await _inc_vault_itembalances(db, address, vault_balance_inc)
            if pooled_instances:
                await db.player_vaults.update_one(
                    {"address": address},
                    {"$push": {"items": {"$each": pooled_instances}}},
                    upsert=True,
                )
    else:
        # "home", "backpack", or "saddlepack" - all three stay on this
        # character, just changing location/slotRef.
        moved_instance = {**instance, "location": target_location, "slotRef": []}

        # Container unequipped to home: cascade its contents to home too.
        # Mount/companion unequipped to home: cascade all sub-slot items to home.
        if (instance["familyId"] in ("backpack", "saddlepack", "cart") or is_mount_or_companion) and target_location in ("home", "camp"):
            stor = target_location
            gear = character.get("gear", {})
            sub_slot_ids: set[str] = set()
            sub_buckets_to_clear: set[str] = set()
            if is_mount_or_companion:
                for other in gear.get("items", []):
                    if other.get("location") == "body" and other["instanceId"] != instance_id:
                        if set(other.get("slotRef", [])) & cascade_sub_slots:
                            sub_slot_ids.add(other["instanceId"])
                            if other["familyId"] in ("saddlepack", "cart"):
                                sub_buckets_to_clear.add(other["familyId"])

            new_items = []
            storage_bound: list = []
            for it in gear.get("items", []):
                if it["instanceId"] == instance_id:
                    storage_bound.append(moved_instance)
                elif it["instanceId"] in sub_slot_ids:
                    storage_bound.append({**it, "location": stor, "slotRef": []})
                elif not is_mount_or_companion and it.get("location") == instance["familyId"]:
                    storage_bound.append({**it, "location": stor, "slotRef": []})
                elif it.get("location") in sub_buckets_to_clear:
                    storage_bound.append({**it, "location": stor, "slotRef": []})
                else:
                    new_items.append(it)

            stor_coll = STORAGE_COLLECTIONS[stor]
            stor_doc = await db[stor_coll].find_one({"address": address, "characterId": character_id})
            stor_balances = dict(stor_doc.get("itemBalances", {}) if stor_doc else {})
            extra_sets: Dict[str, object] = {}

            if not is_mount_or_companion:
                bucket = instance["familyId"]
                for item_id, qty in gear.get("itemBalances", {}).get(bucket, {}).items():
                    if qty > 0:
                        stor_balances[item_id] = stor_balances.get(item_id, 0) + qty
                extra_sets[f"gear.itemBalances.{bucket}"] = {}

            for bucket in sub_buckets_to_clear:
                for item_id, qty in gear.get("itemBalances", {}).get(bucket, {}).items():
                    if qty > 0:
                        stor_balances[item_id] = stor_balances.get(item_id, 0) + qty
                extra_sets[f"gear.itemBalances.{bucket}"] = {}

            doc = await find_one_and_update_checked(
                db.characters,
                {"address": address, "id": character_id, "gear.items": {"$elemMatch": {"instanceId": instance_id, "location": "body"}}},
                {"$set": {
                    "gear.items": new_items,
                    **extra_sets,
                }},
                return_document=ReturnDocument.AFTER,
            )
            if doc is not None:
                await _set_storage_balances(db, stor, address, character_id, stor_balances)
                await _push_storage_items(db, stor, address, character_id, storage_bound)
        elif is_balance_origin:
            total_qty = instance.get("quantity", 1)
            unequip_qty = min(amount, total_qty) if amount is not None else total_qty
            leftover = total_qty - unequip_qty
            if target_location in ("home", "camp"):
                if leftover > 0:
                    item_idx = next(
                        i for i, it in enumerate(character.get("gear", {}).get("items", []))
                        if it["instanceId"] == instance_id
                    )
                    doc = await find_one_and_update_checked(
                        db.characters,
                        {"address": address, "id": character_id, "gear.items": {"$elemMatch": {"instanceId": instance_id, "location": "body"}}},
                        {"$set": {f"gear.items.{item_idx}.quantity": leftover}},
                        return_document=ReturnDocument.AFTER,
                    )
                else:
                    doc = await find_one_and_update_checked(
                        db.characters,
                        {"address": address, "id": character_id, "gear.items": {"$elemMatch": {"instanceId": instance_id, "location": "body"}}},
                        {"$pull": {"gear.items": {"instanceId": instance_id}}},
                        return_document=ReturnDocument.AFTER,
                    )
                if doc is not None:
                    await _inc_storage_balances(db, target_location, address, character_id, {instance["itemId"]: unequip_qty})
            else:
                if leftover > 0:
                    item_idx = next(
                        i for i, it in enumerate(character.get("gear", {}).get("items", []))
                        if it["instanceId"] == instance_id
                    )
                    doc = await find_one_and_update_checked(
                        db.characters,
                        {"address": address, "id": character_id, "gear.items": {"$elemMatch": {"instanceId": instance_id, "location": "body"}}},
                        {
                            "$set": {f"gear.items.{item_idx}.quantity": leftover},
                            "$inc": {f"gear.itemBalances.{target_location}.{instance['itemId']}": unequip_qty},
                        },
                        return_document=ReturnDocument.AFTER,
                    )
                else:
                    doc = await find_one_and_update_checked(
                        db.characters,
                        {"address": address, "id": character_id, "gear.items": {"$elemMatch": {"instanceId": instance_id, "location": "body"}}},
                        {
                            "$pull": {"gear.items": {"instanceId": instance_id}},
                            "$inc": {f"gear.itemBalances.{target_location}.{instance['itemId']}": unequip_qty},
                        },
                        return_document=ReturnDocument.AFTER,
                    )
        elif target_location in ("home", "camp"):
            doc = await find_one_and_update_checked(
                db.characters,
                {"address": address, "id": character_id, "gear.items": {"$elemMatch": {"instanceId": instance_id, "location": "body"}}},
                {"$pull": {"gear.items": {"instanceId": instance_id}}},
                return_document=ReturnDocument.AFTER,
            )
            if doc is not None:
                await _push_storage_items(db, target_location, address, character_id, [moved_instance])
        else:
            doc = await find_one_and_update_checked(
                db.characters,
                {"address": address, "id": character_id, "gear.items": {"$elemMatch": {"instanceId": instance_id, "location": "body"}}},
                {"$set": {"gear.items.$[item]": moved_instance}},
                array_filters=[{"item.instanceId": instance_id, "item.location": "body"}],
                return_document=ReturnDocument.AFTER,
            )
    if doc is None:
        return None
    return True
