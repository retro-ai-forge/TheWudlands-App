"""Equipping and unequipping: an item goes onto a character's body slots from
their bags, their home or camp, or the player's shared vault, and off again
into a bag, home or camp.

- What is in reach follows the transfer rules (players._TRANSFER_RULES):
  home and vault only off an adventure, camp only resting on one.
- An item instance (condition-tracked gear) moves as it is. Units of a
  balance (chalk, a tinderbox: no condition) become one instance on the body
  - a stack with a quantity when the family stacks, never above its stack
  size - and go back to a balance when taken off.
- A worn backpack, saddlepack or cart goes only home or to camp, with what it
  holds; so does a mount or companion, with the gear in its own slots (and
  what that holds). One of each bag is worn at a time.

Each flow runs in one transaction (players._in_transaction): it reads the
character, decides and writes whole fields. A refusal raises ValueError
(HTTP 400), a missing item returns None (404), success answers with the
character (BUILD_PLAYER).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

from backend import item_condition, items_catalog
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
    _in_transaction,
    _inc_storage_balances,
    _inc_vault_itembalances,
    _pull_storage_items,
    _push_storage_items,
    _storage_coll,
    _storage_filter,
)

BAGS = CONTAINER_LOCATIONS  # the carry places on a character, and the families worn as them
STORAGES = tuple(STORAGE_COLLECTIONS)  # home, camp
# The slots an animal's own gear sits in: taking the animal off takes that along.
ANIMAL_SLOTS = {
    "Mount": frozenset({"Bridle", "Saddle", "Barding", "Saddlepack", "Hitch"}),
    "Companion": frozenset({"Charm", "Rune"}),
}


@dataclass
class _Found:
    """The item to equip: where it is (body, a bag, home, camp or vault) and
    either the instance or, for units of a balance, how many there are."""

    place: str
    item_id: str
    instance: Optional[dict] = None
    units: int = 1


def _items(character: dict) -> list:
    return character.setdefault("gear", {}).setdefault("items", [])


def _check_amount(amount: Optional[int]) -> None:
    if amount is not None and amount < 1:
        raise ValueError("Amount must be at least 1")


async def _storage(db, storage: str, address: str, character_id: str) -> dict:
    return await _storage_coll(db, storage).find_one(_storage_filter(address, character_id)) or {}


async def _find_own(db, character: dict, address: str, character_id: str, wanted: str,
                    preferred: Optional[str]) -> Optional[_Found]:
    """An instance the character wears or keeps in a bag, at home or at camp;
    else units of a balance in a bag, at home or at camp (`preferred` first)."""
    for item in _items(character):
        if item["instanceId"] == wanted and item.get("location") in ("body", *BAGS):
            return _Found(item["location"], item["itemId"], item)
    storages = {}
    for storage in STORAGES:
        storages[storage] = await _storage(db, storage, address, character_id)
        for item in storages[storage].get("items", []):
            if item["instanceId"] == wanted and item.get("location") == storage:
                return _Found(storage, item["itemId"], item)
    places = ["backpack", "home", "camp", "saddlepack", "cart"]
    if preferred in places:
        places.remove(preferred)
        places.insert(0, preferred)
    for place in places:
        balances = storages[place].get("itemBalances", {}) if place in STORAGES else _bag_balances(character, place)
        if balances.get(wanted, 0) > 0:
            return _Found(place, wanted, units=balances[wanted])
    return None


async def _find_in_vault(db, address: str, wanted: str) -> Optional[_Found]:
    vault = await db.player_vaults.find_one({"address": address}) or {}
    for item in vault.get("items", []):
        if item["instanceId"] == wanted and item.get("location") == "pool":
            return _Found("vault", item["itemId"], item)
    units = vault.get("itemBalances", {}).get(wanted, 0)
    return _Found("vault", wanted, units=units) if units > 0 else None


def _family_of(found: _Found):
    if found.instance is not None:
        return items_catalog.ITEM_FAMILIES_BY_ID.get(found.instance["familyId"])
    entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID.get(found.item_id)
    return entry and items_catalog.ITEM_FAMILIES_BY_ID.get(entry.family_id)


def _check_slots(worn: list, family, slots: List[str]) -> None:
    """`slots` must be exactly one of the family's slot groups, and an
    animal's own slots need the animal worn."""
    if not family.equip_slots:
        raise ValueError(f"{family.family_id} can't be equipped")
    if not any(sorted(slots) == sorted(group) for group in family.equip_slots):
        options = " or ".join("+".join(group) for group in family.equip_slots)
        raise ValueError(f"{family.family_id} must be equipped into one of: {options}")
    for animal, animal_slots in ANIMAL_SLOTS.items():
        if animal_slots & set(slots) and not any(animal in i.get("slotRef", []) for i in worn):
            raise ValueError(f"Equip a {animal.lower()} first")


async def _take(db, address: str, character_id: str, character: dict, found: _Found, units: int, sets: dict) -> None:
    """Take what is being equipped away from where it was, off the body."""
    if found.instance is not None:
        if found.place in STORAGES:
            await _pull_storage_items(db, found.place, address, character_id, [found.instance["instanceId"]])
        elif found.place == "vault":
            await db.player_vaults.update_one(
                {"address": address}, {"$pull": {"items": {"instanceId": found.instance["instanceId"]}}}
            )
    elif found.place in BAGS:
        bag = _bag_balances(character, found.place)
        bag[found.item_id] -= units
        if bag[found.item_id] <= 0:
            del bag[found.item_id]
        sets[f"gear.itemBalances.{found.place}"] = bag
    elif found.place in STORAGES:
        await _inc_storage_balances(db, found.place, address, character_id, {found.item_id: -units})
    else:
        await _inc_vault_itembalances(db, address, {found.item_id: -units})


async def _equip(db, address: str, character_id: str, character: dict, found: _Found,
                 slots: List[str], amount: Optional[int]):
    _check_amount(amount)
    _check_reach(character, found.place, "body")
    family = _family_of(found)
    if family is None:
        return None
    items = _items(character)
    moving = found.instance
    if moving is not None and item_condition.is_wreck(moving):
        raise ValueError("Broken: only good for salvage")
    moving_id = moving["instanceId"] if moving else None
    others = [i for i in items if i.get("location") == "body" and i["instanceId"] != moving_id]
    _check_slots(others, family, slots)
    if family.family_id in BAGS and found.place != "body" and any(i.get("familyId") == family.family_id for i in others):
        raise ValueError(f"The character already wears a {family.family_id}")

    stacks = family.stack_size > 1
    # More of an item joins its stack already in these slots.
    stack = next(
        (i for i in others if stacks and i.get("itemId") == found.item_id and sorted(i.get("slotRef", [])) == sorted(slots)),
        None,
    ) if moving is None or found.place == "body" else None
    if stack is None:
        for slot in slots:
            if any(slot in i.get("slotRef", []) for i in others):
                raise ValueError(f"{slot} is taken")

    sets: dict = {}
    if moving is None or stack is not None:
        have = found.units if moving is None else moving.get("quantity", 1)
        units = min(amount or (1 if moving is None else have), have, family.stack_size) if stacks else 1
        if stack is not None:
            room = family.stack_size - stack.get("quantity", 1)
            if room <= 0:
                raise ValueError("Stack is full")
            units = min(units, room)
            stack["quantity"] = stack.get("quantity", 1) + units
        if moving is not None:  # a worn stack joining another
            if units < have:
                moving["quantity"] = have - units
            else:
                items.remove(moving)
        else:
            if stack is None:
                instance = {
                    "instanceId": uuid.uuid4().hex,
                    "itemId": found.item_id,
                    "familyId": family.family_id,
                    "quality": None,
                    "location": "body",
                    "slotRef": list(slots),
                    "createdAt": datetime.now(timezone.utc).isoformat(),
                }
                if stacks:
                    instance["quantity"] = units
                items.append(instance)
            await _take(db, address, character_id, character, found, units, sets)
    else:
        placed = {**moving, "location": "body", "slotRef": list(slots)}
        if found.place in ("body", *BAGS):
            items[next(n for n, i in enumerate(items) if i["instanceId"] == moving_id)] = placed
        else:
            items.append(placed)
            await _take(db, address, character_id, character, found, 1, sets)
    sets["gear.items"] = items
    await db.characters.update_one({"address": address, "id": character_id}, {"$set": sets})
    return BUILD_PLAYER


@_in_transaction
async def equip_item(address: str, character_id: str, instance_id: str, slots: List[str],
                     amount: Optional[int] = None, from_location: Optional[str] = None) -> Optional[Player]:
    """Equip one of the character's own items into `slots`: exactly one of its
    family's slot groups (both hands at once for a two-handed item).
    `instance_id` names an instance worn (it moves to other slots), in a bag,
    at home or at camp - or, for units of a balance, the item id:
    `from_location` names the bag, home or camp to take them from first,
    `amount` how many of a stacking family (1 by default)."""
    db = get_database()
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        return None
    found = await _find_own(db, character, address, character_id, instance_id, from_location)
    if found is None:
        return None
    return await _equip(db, address, character_id, character, found, slots, amount)


@_in_transaction
async def equip_item_from_pool(address: str, character_id: str, instance_id: str, slots: List[str],
                               amount: Optional[int] = None) -> Optional[Player]:
    """Equip an item straight from the player's shared vault - an instance,
    or units of a balance by item id - off an adventure only. Never through a
    bag, so a hero without a backpack can still take a sword in hand."""
    db = get_database()
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        return None
    found = await _find_in_vault(db, address, instance_id)
    if found is None:
        return None
    return await _equip(db, address, character_id, character, found, slots, amount)


def _carried_along(items: list, worn: dict, animal: Optional[str]) -> tuple[list, list]:
    """What goes with `worn` when it goes home or to camp: (instances, bags
    whose balances go too) - a bag's own contents; an animal's gear in its
    slots, and the contents of a bag among that gear."""
    gear = [
        i for i in items
        if animal and i.get("location") == "body" and i is not worn and set(i.get("slotRef", [])) & ANIMAL_SLOTS[animal]
    ]
    bags = [family for family in (worn["familyId"], *(i["familyId"] for i in gear)) if family in BAGS]
    return gear + [i for i in items if i.get("location") in bags], bags


@_in_transaction
async def unequip_item(address: str, character_id: str, instance_id: str, destination: Optional[str],
                       amount: Optional[int] = None) -> Optional[Player]:
    """Take a worn item off into `destination`: a bag (backpack, saddlepack or
    cart, room permitting), home or camp. A backpack, saddlepack or cart goes
    only home or to camp and takes what it holds; a mount or companion too,
    with the gear in its own slots and what that holds. Units of a balance go
    back to a balance there: `amount` of a stack, all by default."""
    if destination not in (*BAGS, *STORAGES):
        raise ValueError("Unequip into a backpack, saddlepack, cart, home or camp")
    _check_amount(amount)
    db = get_database()
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        return None
    items = _items(character)
    worn = next((i for i in items if i["instanceId"] == instance_id and i.get("location") == "body"), None)
    family = worn and items_catalog.ITEM_FAMILIES_BY_ID.get(worn["familyId"])
    if not family:
        return None
    _check_reach(character, "body", destination)
    animal = next((a for a in ANIMAL_SLOTS if a in worn.get("slotRef", [])), None)
    refusal = destination in BAGS and _bag_refusal(family.family_id, destination)
    if refusal:
        raise ValueError(refusal)

    sets: dict = {}
    if not family.needs_item_definition:  # units of a balance go back to one
        have = worn.get("quantity", 1)
        units = min(amount or have, have)
        if destination in BAGS:
            bag = _bag_balances(character, destination)
            before = bag.get(worn["itemId"], 0)
            _check_container_capacity_slots(character, destination, _added_slots(worn["itemId"], before, units))
            sets[f"gear.itemBalances.{destination}"] = {**bag, worn["itemId"]: before + units}
        else:
            await _inc_storage_balances(db, destination, address, character_id, {worn["itemId"]: units})
        if units < have:
            worn["quantity"] = have - units
        else:
            items.remove(worn)
    elif destination in BAGS:
        _check_fits_bag(character, worn, destination)
        items[items.index(worn)] = {**worn, "location": destination, "slotRef": []}
    else:
        along, emptied = _carried_along(items, worn, animal)
        going = [worn, *along]
        going_ids = {i["instanceId"] for i in going}
        items[:] = [i for i in items if i["instanceId"] not in going_ids]
        balances: dict = {}
        for bag in emptied:
            for item_id, qty in _bag_balances(character, bag).items():
                if qty > 0:
                    balances[item_id] = balances.get(item_id, 0) + qty
            sets[f"gear.itemBalances.{bag}"] = {}
        await _push_storage_items(
            db, destination, address, character_id, [{**i, "location": destination, "slotRef": []} for i in going]
        )
        await _inc_storage_balances(db, destination, address, character_id, balances)
    sets["gear.items"] = items
    await db.characters.update_one({"address": address, "id": character_id}, {"$set": sets})
    return BUILD_PLAYER
