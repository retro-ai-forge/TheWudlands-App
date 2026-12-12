"""A player's characters, as the client reads them and as the character flows
change them. There is no player document: a Player is assembled on read
(`_build_player`) from `characters`, `player_characters`, `character_homes` /
`character_camp`, and `character_blueprints`; the shared vault is
`player_vaults`, read on its own. Every public function that writes two or
more collections runs in one transaction (`_in_transaction`) - here and in
the flows built on it: crafting, equipment and storage.
"""

import asyncio
import functools
import inspect
import math
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional

from pymongo import ReturnDocument

from backend import (
    character_creation,
    condition,
    foraging,
    item_condition,
    items_catalog,
    legend,
    sky,
    soul_slots,
    story_history,
)
from backend.character import Character
from backend.db import find_one_and_update_checked, get_database, run_in_transaction


@dataclass
class Player:
    """A player record, keyed by wallet address."""

    address: str
    characters: List[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "address": self.address,
            "characters": self.characters,
        }


# The sums the client shows beside a character's gear, worked out on every read
# (with each bag's backpackSlotsUsed / backpackCapacity ..., see _derive).
_GEAR_SUMS = (
    ("carryWeightUsed", items_catalog.carry_weight_used),
    ("carryWeightCapacity", items_catalog.carry_weight_capacity),
    ("bodyGearWeight", items_catalog.body_gear_weight),
    ("encumbranceState", items_catalog.encumbrance_state),
    ("mountCarryWeightUsed", items_catalog.mount_carry_weight_used),
    ("mountCarryWeightCapacity", items_catalog.mount_carry_weight_capacity),
    ("mountGearWeight", items_catalog.mount_gear_weight),
)


def _derive(character: dict) -> None:
    """What the client reads beside the stored character: the Legend faded to now, the
    attributes healed to now (condition.annotate), the gear sums, and a running foraging
    trip without its secret outcome or a lost character's real return (backend.foraging)."""
    character["legend"] = legend.decayed(character.get("legend"), character.get("legendUpdatedAt"))
    condition.annotate(character)
    for key, measure in _GEAR_SUMS:
        character["gear"][key] = measure(character)
    for bag in CONTAINER_LOCATIONS:
        character["gear"][f"{bag}SlotsUsed"] = items_catalog.bag_slots_used(character, bag)
        character["gear"][f"{bag}Capacity"] = items_catalog.bag_capacity(character, bag)
    active_forage = (character.get("foraging") or {}).get("activeForage")
    if isinstance(active_forage, dict):
        character["foraging"]["activeForage"] = foraging.hide_pending_result(active_forage)


async def _build_player(db, address: str, character_id: Optional[str] = None) -> Player:
    """Build a Player from the characters collection and related tables: every
    character, or only `character_id`. A free character's home storage joins its
    gear, a resting one's camp.

    Vault data is never fetched here — the frontend lazy-loads it via
    GET /api/auth/me/vault when the vault tab is actually opened.
    """
    one = {"address": address, **({"characterId": character_id} if character_id else {})}

    async def _by_character(collection) -> dict:
        return {doc["characterId"]: doc async for doc in collection.find(one)}

    async def _characters() -> list:
        query = {"address": address, **({"id": character_id} if character_id else {})}
        return [doc async for doc in db.characters.find(query, {"_id": 0})]

    characters, homes, camps, blueprints = await asyncio.gather(
        _characters(),
        _by_character(db.character_homes),
        _by_character(db.character_camp),
        _by_character(db.character_blueprints),
    )
    for character in characters:
        cid = character["id"]
        availability = character.get("availability") or {}
        gear = character["gear"]
        character["blueprints"] = blueprints.get(cid, {}).get("blueprints", [])
        character["vault"] = {"items": [], "itemBalances": {}}
        if not availability.get("inAdventure"):
            home = homes.get(cid, {})
            gear["itemBalances"]["home"] = home.get("itemBalances", {})
            gear["items"] = gear["items"] + home.get("items", [])
        elif availability.get("resting") and cid in camps:
            camp = camps[cid]
            gear["itemBalances"]["camp"] = camp.get("itemBalances", {})
            gear["items"] = gear["items"] + camp.get("items", [])
        _derive(character)

    return Player(address=address, characters=characters)


def _strip_zeros(d: dict) -> dict:
    return {k: v for k, v in d.items() if v > 0}


STORAGE_COLLECTIONS = {
    "home": "character_homes",
    "camp": "character_camp",
}


def _check_storage_type(storage_type: str) -> None:
    if storage_type not in STORAGE_COLLECTIONS:
        raise ValueError(f"Unknown storage_type: {storage_type}")


CONTAINER_LOCATIONS = ("backpack", "saddlepack", "cart")


def _storage_coll(db, storage_type: str):
    return db[STORAGE_COLLECTIONS[storage_type]]


def _storage_filter(address: str, character_id: str) -> dict:
    return {"address": address, "characterId": character_id}


_TRANSFER_RULES = {
    ("vault", "home"):       "not_in_adventure",
    ("vault", "camp"):       "never",
    ("vault", "backpack"):   "never",
    ("vault", "saddlepack"): "never",
    ("vault", "cart"):       "never",
    ("vault", "body"):       "not_in_adventure",

    ("home", "vault"):       "not_in_adventure",
    ("home", "camp"):        "never",
    ("home", "backpack"):    "not_in_adventure",
    ("home", "saddlepack"):  "not_in_adventure",
    ("home", "cart"):        "not_in_adventure",
    ("home", "body"):        "not_in_adventure",

    ("camp", "vault"):       "never",
    ("camp", "home"):        "never",
    ("camp", "backpack"):    "in_adventure_and_rest",
    ("camp", "saddlepack"):  "in_adventure_and_rest",
    ("camp", "cart"):        "in_adventure_and_rest",
    ("camp", "body"):        "in_adventure_and_rest",

    ("backpack", "vault"):      "never",
    ("backpack", "home"):       "not_in_adventure",
    ("backpack", "camp"):       "in_adventure_and_rest",
    ("backpack", "saddlepack"): "always",
    ("backpack", "cart"):       "always",
    ("backpack", "body"):       "always",

    ("saddlepack", "vault"):    "never",
    ("saddlepack", "home"):     "not_in_adventure",
    ("saddlepack", "camp"):     "in_adventure_and_rest",
    ("saddlepack", "backpack"): "always",
    ("saddlepack", "cart"):     "always",
    ("saddlepack", "body"):     "always",

    ("cart", "vault"):       "never",
    ("cart", "home"):        "not_in_adventure",
    ("cart", "camp"):        "in_adventure_and_rest",
    ("cart", "backpack"):    "always",
    ("cart", "saddlepack"):  "always",
    ("cart", "body"):        "always",

    ("body", "vault"):       "never",
    ("body", "home"):        "not_in_adventure",
    ("body", "camp"):        "in_adventure_and_rest",
    ("body", "backpack"):    "always",
    ("body", "saddlepack"):  "always",
    ("body", "cart"):        "always",
    ("body", "body"):        "always",
}


def _check_transfer(from_loc: str, to_loc: str, in_adventure: bool, rest_allowed: bool) -> bool:
    rule = _TRANSFER_RULES.get((from_loc, to_loc))
    if rule is None or rule == "never":
        return False
    if rule == "always":
        return True
    if rule == "not_in_adventure":
        return not in_adventure
    if rule == "in_adventure_and_rest":
        return in_adventure and rest_allowed
    return False


def _check_reach(character: dict, source: str, target: str) -> None:
    """ValueError unless the transfer rules let this character move something
    from `source` to `target` now (home and vault off an adventure, camp
    resting on one)."""
    availability = character.get("availability") or {}
    in_adventure = availability.get("inAdventure", False)
    if not _check_transfer(source, target, in_adventure, availability.get("resting", False)):
        raise ValueError(f"Transfer from {source} to {target} not allowed")


def _bag_balances(character: dict, bag: str) -> dict:
    """A copy of the stacked items in the character's `bag`."""
    return dict(character.get("gear", {}).get("itemBalances", {}).get(bag) or {})


def _added_slots(item_id: str, before: int, units: int) -> int:
    """The bag slots `units` more of a stacked item take beside `before` units
    of it already there: whole stacks, each its slot cost."""
    stack_size, slot_cost = items_catalog.resolve_item_balance_stack(item_id)
    return (math.ceil((before + units) / stack_size) - math.ceil(before / stack_size)) * slot_cost


def _free_bag_slots(character: dict, bag: str) -> Optional[int]:
    """The free slots in the character's worn `bag`, None when none is worn."""
    capacity = items_catalog.bag_capacity(character, bag)
    return capacity - items_catalog.bag_slots_used(character, bag) if capacity else None


def _check_container_capacity_slots(character: dict, container: str, slot_cost: int) -> None:
    """ValueError unless the worn `container` (backpack, saddlepack or cart) has
    `slot_cost` slots free."""
    free = _free_bag_slots(character, container)
    if free is None:
        raise ValueError(f"No {container} equipped")
    if slot_cost > free:
        raise ValueError(f"{container.capitalize()} is full")


_IN_NO_BAG = frozenset({"mount", "companion"})  # family kinds


def _bag_refusal(family_id: str, bag: str) -> Optional[str]:
    """Why an item of `family_id` can't go into `bag`, or None. Bags, mounts and
    companions go into none, only home or camp; a backpack or saddlepack takes
    what is backpackable, the cart a ladder too."""
    family = items_catalog.ITEM_FAMILIES_BY_ID.get(family_id)
    if family is None:
        return None
    if family_id in CONTAINER_LOCATIONS or _IN_NO_BAG & set(family.kind):
        return f"A {family_id} goes only to home or camp"
    if bag != "cart" and not family.backpackable:
        return f"A {family_id} doesn't fit in a {bag}"
    return None


def _check_fits_bag(character: dict, instance: dict, bag: str) -> None:
    """ValueError unless the item instance may go into the worn `bag` and fits."""
    refusal = _bag_refusal(instance["familyId"], bag)
    if refusal:
        raise ValueError(refusal)
    _check_container_capacity_slots(
        character, bag, items_catalog.slot_cost_for_item(instance["itemId"], instance["familyId"])
    )


async def _set_storage_balances(db, storage_type: str, address: str, character_id: str, balances: dict) -> None:
    await _storage_coll(db, storage_type).update_one(
        _storage_filter(address, character_id),
        {"$set": {"itemBalances": _strip_zeros(balances)}},
        upsert=True,
    )


async def _inc_storage_balances(db, storage_type: str, address: str, character_id: str, amounts: Dict[str, int]) -> None:
    nonzero = {k: v for k, v in amounts.items() if v != 0}
    if not nonzero:
        return
    coll = _storage_coll(db, storage_type)
    filt = _storage_filter(address, character_id)
    await coll.update_one(
        filt,
        {"$inc": {f"itemBalances.{k}": v for k, v in nonzero.items()}},
        upsert=True,
    )
    doc = await coll.find_one(filt)
    if doc:
        zeros = [k for k, v in doc.get("itemBalances", {}).items() if v <= 0]
        if zeros:
            await coll.update_one(filt, {"$unset": {f"itemBalances.{k}": "" for k in zeros}})


async def _get_storage_items(db, storage_type: str, address: str, character_id: str) -> list:
    doc = await _storage_coll(db, storage_type).find_one(_storage_filter(address, character_id))
    return (doc or {}).get("items", [])


async def _push_storage_items(db, storage_type: str, address: str, character_id: str, items: list) -> None:
    if not items:
        return
    await _storage_coll(db, storage_type).update_one(
        _storage_filter(address, character_id),
        {"$push": {"items": {"$each": items}}},
        upsert=True,
    )


async def _pull_storage_items(db, storage_type: str, address: str, character_id: str, instance_ids) -> None:
    ids = list(instance_ids)
    if not ids:
        return
    await _storage_coll(db, storage_type).update_one(
        _storage_filter(address, character_id),
        {"$pull": {"items": {"instanceId": {"$in": ids}}}},
    )


async def _set_storage_items(db, storage_type: str, address: str, character_id: str, items: list) -> None:
    await _storage_coll(db, storage_type).update_one(
        _storage_filter(address, character_id),
        {"$set": {"items": items}},
        upsert=True,
    )


BUILD_PLAYER = object()


def _in_transaction(fn):
    """Runs a flow in one transaction (backend.db.run_in_transaction). A flow
    that returns BUILD_PLAYER is answered with the player read after the
    commit - only the character it acted on when it takes a `character_id`
    (the client applies an answer to the character it shows), else all."""
    signature = inspect.signature(fn)

    @functools.wraps(fn)
    async def wrapper(*args, **kwargs):
        arguments = signature.bind(*args, **kwargs).arguments
        result = await run_in_transaction(lambda: fn(*args, **kwargs))
        if result is BUILD_PLAYER:
            return await _build_player(get_database(), arguments["address"], arguments.get("character_id"))
        return result

    return wrapper


async def _get_vault(db, address: str) -> dict:
    """Fetch the vault doc for a player, defaulting to empty."""
    doc = await db.player_vaults.find_one({"address": address}) or {}
    return {"items": doc.get("items", []), "itemBalances": doc.get("itemBalances", {})}


async def _inc_vault_itembalances(db, address: str, amounts: Dict[str, int]) -> None:
    """$inc player_vaults.itemBalances, prune zeros."""
    nonzero = {k: v for k, v in amounts.items() if v != 0}
    if not nonzero:
        return
    await db.player_vaults.update_one(
        {"address": address},
        {"$inc": {f"itemBalances.{k}": v for k, v in nonzero.items()}},
        upsert=True,
    )
    vault_doc = await db.player_vaults.find_one({"address": address})
    if vault_doc:
        zeros = [k for k, v in vault_doc.get("itemBalances", {}).items() if v <= 0]
        if zeros:
            await db.player_vaults.update_one(
                {"address": address},
                {"$unset": {f"itemBalances.{k}": "" for k in zeros}},
            )


async def _create_pc_entry(
    db,
    address: str,
    character_id: str,
    name: str,
    vital_status: Optional[List[str]] = None,
    *,
    slot_number: int = 0,
    portrait_url: str = "",
    portrait_face_area: Optional[dict] = None,
    portrait_frame_area: Optional[dict] = None,
) -> None:
    entry = {
        "characterId": character_id,
        "name": name,
        "status": ["free"],
        "tags": list(vital_status),
        "timers": {},
        "slotNumber": slot_number,
        "availability": {"inAdventure": False, "resting": False, "restLocation": None, "adventure": None},
        "portraitUrl": portrait_url,
        "portraitFaceArea": portrait_face_area,
        "portraitFrameArea": portrait_frame_area,
        "activeCraft": None,
    }
    await db.player_characters.update_one(
        {"address": address},
        {"$push": {"characters": entry}},
        upsert=True,
    )


async def _remove_pc_entry(db, address: str, character_id: str) -> None:
    await db.player_characters.update_one(
        {"address": address},
        {"$pull": {"characters": {"characterId": character_id}}},
    )


async def _update_pc_status(db, address: str, character_id: str, remove: str, add: str) -> None:
    await db.player_characters.update_one(
        {"address": address, "characters.characterId": character_id},
        {"$pull": {"characters.$.status": remove}},
    )
    await db.player_characters.update_one(
        {"address": address, "characters.characterId": character_id},
        {"$addToSet": {"characters.$.status": add}},
    )


async def _add_pc_status(db, address: str, character_id: str, status: str) -> None:
    await db.player_characters.update_one(
        {"address": address, "characters.characterId": character_id},
        {"$addToSet": {"characters.$.status": status}},
    )


async def _remove_pc_status(db, address: str, character_id: str, status: str) -> None:
    await db.player_characters.update_one(
        {"address": address, "characters.characterId": character_id},
        {"$pull": {"characters.$.status": status}},
    )


async def _set_pc_timer(db, address: str, character_id: str, key: str, value) -> None:
    if value is None:
        await db.player_characters.update_one(
            {"address": address, "characters.characterId": character_id},
            {"$unset": {f"characters.$.timers.{key}": ""}},
        )
    else:
        await db.player_characters.update_one(
            {"address": address, "characters.characterId": character_id},
            {"$set": {f"characters.$.timers.{key}": value}},
        )


async def _update_pc_portrait(
    db, address: str, character_id: str,
    portrait_url: str,
    portrait_face_area: Optional[dict],
    portrait_frame_area: Optional[dict],
) -> None:
    await db.player_characters.update_one(
        {"address": address, "characters.characterId": character_id},
        {"$set": {
            "characters.$.portraitUrl": portrait_url,
            "characters.$.portraitFaceArea": portrait_face_area,
            "characters.$.portraitFrameArea": portrait_frame_area,
        }},
    )


async def _update_pc_availability(db, address: str, character_id: str, in_adventure: bool) -> None:
    await db.player_characters.update_one(
        {"address": address, "characters.characterId": character_id},
        {"$set": {"characters.$.availability.inAdventure": in_adventure}},
    )


async def _update_pc_resting(db, address: str, character_id: str, resting: bool, rest_location: Optional[str] = None) -> None:
    await db.player_characters.update_one(
        {"address": address, "characters.characterId": character_id},
        {"$set": {
            "characters.$.availability.resting": resting,
            "characters.$.availability.restLocation": rest_location if resting else None,
        }},
    )


async def _update_pc_active_craft(db, address: str, character_id: str, active_craft: Optional[dict]) -> None:
    if active_craft is None:
        await db.player_characters.update_one(
            {"address": address, "characters.characterId": character_id},
            {"$set": {"characters.$.activeCraft": None}},
        )
    else:
        await db.player_characters.update_one(
            {"address": address, "characters.characterId": character_id},
            {"$set": {"characters.$.activeCraft": {
                "familyId": active_craft.get("familyId"),
                "tier": active_craft.get("tier"),
                "count": active_craft.get("count"),
                "readyAt": active_craft.get("readyAt"),
            }}},
        )


async def get_player(address: str, character_id: Optional[str] = None) -> Optional[Player]:
    """Every character of the player, or only `character_id`."""
    return await _build_player(get_database(), address, character_id)


async def get_character_previews(address: str) -> list[dict]:
    """Return lightweight preview data from player_characters only — one query."""
    db = get_database()
    doc = await db.player_characters.find_one({"address": address})
    if not doc:
        return []
    # A lost character's real return stays on the server (backend.foraging).
    return [foraging.public_pc_entry(e) for e in doc.get("characters", [])]


async def get_single_character(address: str, character_id: str) -> Optional[dict]:
    """Fetch one fully-assembled character (with its blueprints).

    Home, camp, and vault data are NOT included — the frontend lazy-loads
    those from their own endpoints.
    """
    db = get_database()
    char_doc, bp_doc = await asyncio.gather(
        db.characters.find_one({"address": address, "id": character_id}, {"_id": 0}),
        db.character_blueprints.find_one({"address": address, "characterId": character_id}),
    )
    if char_doc is None:
        return None
    char_doc["blueprints"] = (bp_doc or {}).get("blueprints", [])
    char_doc["vault"] = {"items": [], "itemBalances": {}}
    char_doc["gear"]["itemBalances"].setdefault("home", {})
    char_doc["gear"]["itemBalances"].setdefault("camp", {})
    _derive(char_doc)
    return char_doc


async def get_character_home(address: str, character_id: str) -> dict:
    """Return home items and itemBalances for one character."""
    db = get_database()
    doc = await db.character_homes.find_one({"address": address, "characterId": character_id})
    if not doc:
        return {"items": [], "itemBalances": {}}
    return {"items": doc.get("items", []), "itemBalances": doc.get("itemBalances", {})}


async def get_character_camp(address: str, character_id: str) -> dict:
    """Return camp items and itemBalances for one character."""
    db = get_database()
    doc = await db.character_camp.find_one({"address": address, "characterId": character_id})
    if not doc:
        return {"items": [], "itemBalances": {}}
    return {"items": doc.get("items", []), "itemBalances": doc.get("itemBalances", {})}


async def get_player_vault(address: str) -> dict:
    """Return only the player vault (items + itemBalances)."""
    return await _get_vault(get_database(), address)


@_in_transaction
async def add_character(address: str, character: Character) -> Optional[Player]:
    """The tests' way to make a character: inserted as given, without the slot
    check, blueprints or starter kit (the game uses save_new_character).
    Answers with all the player's characters."""
    await _insert_character(address, character)
    return BUILD_PLAYER


@_in_transaction
async def save_new_character(
    address: str, character: Character, resources: Dict[str, int], blueprints: List[str]
) -> Optional[bool]:
    """A character from the Soul Creation wizard, checked already
    (backend.character_creation), saved with everything it starts with - or
    none of it: its soul slot entry, its blueprints, the slot's starter kit
    and foraging pool. The slot is read in here, so two requests can't both
    take it: one the wallet has unlocked and empty, else InvalidCharacter.

    The starter kit comes once per soul slot, ever (soul_slots), so deleting
    and recreating a character never mints materials; it lands in the new
    character's home. A foraging pool left by a deleted character in the slot
    is inherited (foraging.ensure_slot_pool). Blueprints are soulbound to the
    character, in character_blueprints."""
    pc = await get_database().player_characters.find_one({"address": address}, {"characters": 1})
    problem = character_creation.slot_problem(
        character.slot_number,
        soul_slots.unlocked_slot_numbers(await soul_slots.get_stored_slots(address)),
        [entry.get("slotNumber") for entry in (pc or {}).get("characters", [])],
    )
    if problem:
        raise character_creation.InvalidCharacter(problem)
    await _insert_character(address, character)
    if blueprints:
        await get_database().character_blueprints.update_one(
            {"address": address, "characterId": character.id}, {"$set": {"blueprints": list(blueprints)}}, upsert=True
        )
    if not await soul_slots.has_claimed_starter_kit(address, character.slot_number):
        await grant_home_starter_kit(address, character.id, dict(resources))
        await soul_slots.mark_starter_kit_claimed(address, character.slot_number)
    professions = character.profession
    await foraging.ensure_slot_pool(
        address, character.slot_number, [professions.profession_1, professions.profession_2, professions.profession_3]
    )
    return True


async def _insert_character(address: str, character: Character) -> None:
    """The character's doc and its soul slot entry - for a flow that already
    runs in a transaction (save_new_character, add_character)."""
    db = get_database()
    char_dict = character.to_dict()
    char_dict["address"] = address
    await db.characters.insert_one(char_dict)
    name = f"{character.first_name} {character.last_name}".strip()
    frame_area = character.portrait_frame_area.to_dict() if character.portrait_frame_area else None
    face_area = character.portrait_face_area.to_dict() if character.portrait_face_area else None
    await _create_pc_entry(
        db, address, character.id, name, character.vital_status,
        slot_number=character.slot_number,
        portrait_url=character.portrait_url,
        portrait_face_area=face_area,
        portrait_frame_area=frame_area,
    )


@_in_transaction
async def delete_character(address: str, character_id: str) -> Optional[Player]:
    """
    Delete a character. Dumps all gear and home items into the shared vault
    first, then deletes blueprints, home doc, camp doc (discarded without
    salvage), and the character doc. Its name stays in the player's sky
    (backend/sky.py).
    """
    db = get_database()

    char_doc = await db.characters.find_one({"address": address, "id": character_id})
    if char_doc is None:
        return BUILD_PLAYER
    if char_doc.get("availability", {}).get("adventure"):
        raise ValueError("Character is in a running adventure and can't be deleted")

    gear = char_doc.get("gear", {})
    gear_items = gear.get("items", [])
    gear_balances = gear.get("itemBalances", {})

    # --- instances (body, backpack, saddlepack, cart, home) → vault ---
    pooled_instances = [
        {**item, "location": "pool", "slotRef": []}
        for item in gear_items
    ]
    if pooled_instances:
        await db.player_vaults.update_one(
            {"address": address},
            {"$push": {"items": {"$each": pooled_instances}}},
            upsert=True,
        )

    # --- stackable balances (backpack, saddlepack, cart) → vault ---
    vault_balance_inc: Dict[str, int] = {}
    for bucket in ("backpack", "saddlepack", "cart"):
        for item_id, qty in gear_balances.get(bucket, {}).items():
            if qty > 0:
                vault_balance_inc[item_id] = vault_balance_inc.get(item_id, 0) + qty

    # --- home items + balances → vault, then delete home doc ---
    home_doc = await db.character_homes.find_one(
        {"address": address, "characterId": character_id}
    )
    if home_doc:
        home_instances = [
            {**item, "location": "pool", "slotRef": []}
            for item in home_doc.get("items", [])
        ]
        if home_instances:
            await db.player_vaults.update_one(
                {"address": address},
                {"$push": {"items": {"$each": home_instances}}},
                upsert=True,
            )
        for item_id, qty in home_doc.get("itemBalances", {}).items():
            if qty > 0:
                vault_balance_inc[item_id] = vault_balance_inc.get(item_id, 0) + qty
        await db.character_homes.delete_one(
            {"address": address, "characterId": character_id}
        )

    # --- camp doc deleted without salvage (temporary adventure loot) ---
    await db.character_camp.delete_one(
        {"address": address, "characterId": character_id}
    )
    await story_history.forget_character(db, address, character_id)

    if vault_balance_inc:
        await _inc_vault_itembalances(db, address, vault_balance_inc)

    # --- delete blueprints ---
    await db.character_blueprints.delete_one(
        {"address": address, "characterId": character_id}
    )

    # --- its life star stays in the player's sky, grey ---
    await sky.remember(db, address, char_doc)

    # --- delete character doc ---
    await db.characters.delete_one({"address": address, "id": character_id})
    await _remove_pc_entry(db, address, character_id)

    return BUILD_PLAYER


@_in_transaction
async def update_character_portrait(
    address: str,
    character_id: str,
    portrait_url: str,
    portrait_zoom: float,
    portrait_pan: Dict[str, float],
    portrait_frame_area: Optional[dict],
    portrait_face_area: Optional[dict],
) -> Optional[Player]:
    """
    Overwrite one of `address`'s characters' portrait fields - the standalone
    re-framing editor opened from the character preview page (as opposed to
    the Soul Creation wizard, which sets these once at creation). Returns None if the address/character pair doesn't match
    any player document.
    """
    db = get_database()

    doc = await find_one_and_update_checked(
        db.characters,
        {"address": address, "id": character_id},
        {
            "$set": {
                "portraitUrl": portrait_url,
                "portraitZoom": portrait_zoom,
                "portraitPan": portrait_pan,
                "portraitFrameArea": portrait_frame_area,
                "portraitFaceArea": portrait_face_area,
            }
        },
        return_document=ReturnDocument.AFTER,
    )

    if doc is None:
        return None

    await _update_pc_portrait(db, address, character_id, portrait_url, portrait_face_area, portrait_frame_area)
    return True


_PRIME_PROFESSION_SLOTS = ("prof1", "prof2", "prof3", "none")


async def set_prime_profession(address: str, character_id: str, slot: str) -> Optional[Player]:
    """
    Sets which profession slot ("prof1"|"prof2"|"prof3", or "none" to
    clear) is this character's prime profession - the sole slot that
    receives final-item assembly-bonus XP on finishing a blueprint-gated
    item (see finish_craft). Raises ValueError for an unrecognized slot
    name, or for a real slot ("prof1".."prof3") that doesn't actually have
    a profession assigned (character.profession.profN == "none") - nothing
    to mark prime there. Returns None if the address/character pair
    doesn't match any player document.
    """
    if slot not in _PRIME_PROFESSION_SLOTS:
        raise ValueError(f"Unknown profession slot: {slot}")
    db = get_database()
    doc = await db.characters.find_one({"address": address, "id": character_id})
    if doc is None:
        return None
    character = doc
    if slot != "none":
        prof_field = {"prof1": "prof1", "prof2": "prof2", "prof3": "prof3"}[slot]
        if character.get("profession", {}).get(prof_field, "none") == "none":
            raise ValueError(f"Character has no profession assigned to {slot}")

    doc = await find_one_and_update_checked(
        db.characters,
        {"address": address, "id": character_id},
        {"$set": {"profession.prime": slot}},
        return_document=ReturnDocument.AFTER,
    )
    if doc is None:
        return None
    return await _build_player(db, address, character_id)


def _is_tracked_item(item_id: str) -> bool:
    """True for an item id whose family is condition-tracked (one instance
    per piece - weapons, armor, crafting stations...), never a stacked count."""
    entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID.get(item_id)
    family = items_catalog.ITEM_FAMILIES_BY_ID.get(entry.family_id) if entry else None
    return bool(family and family.needs_item_definition)


def _new_instance(item_id: str, location: str = "pool") -> dict:
    """A fresh item instance in new condition (backend.item_condition)."""
    entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID[item_id]
    return {
        "instanceId": uuid.uuid4().hex,
        "itemId": item_id,
        "familyId": entry.family_id,
        "quality": item_condition.NEW,
        "location": location,
        "slotRef": [],
        "createdAt": datetime.now(timezone.utc).isoformat(),
    }


async def grant_home_starter_kit(address: str, character_id: str, resources: Dict[str, int]) -> None:
    """A new character's starter materials, chosen at creation: they land in
    the character's own home storage (character_homes), the campfire screen
    it starts at - not the shared vault. Condition-tracked items arrive as
    new instances, everything else as stacked counts. Writes one collection;
    the creation route runs it inside its transaction."""
    db = get_database()
    balances: Dict[str, int] = {}
    instances: list = []
    for item_id, amount in resources.items():
        if amount <= 0:
            raise ValueError("amount must be positive")
        if _is_tracked_item(item_id):
            instances.extend(_new_instance(item_id, "home") for _ in range(amount))
        else:
            balances[item_id] = balances.get(item_id, 0) + amount
    await _inc_storage_balances(db, "home", address, character_id, balances)
    await _push_storage_items(db, "home", address, character_id, instances)


def _instance_condition(instance: Optional[dict], entry) -> str:
    """Condition of an item instance: "new", "used", "damaged" or "broken"
    (backend.item_condition). Balance items (no instance) are always "new"."""
    if instance is None:
        return "new"
    return item_condition.label(instance.get("quality"))


def _instance_tier(instance: dict) -> Optional[int]:
    """An item instance's own tier, resolved from its stored itemId via
    items_catalog.ITEM_CATALOG_ENTRIES_BY_ID - None if somehow not found
    in the catalog (never blocks a match on its own; only used where a
    tier requirement is being actively checked)."""
    entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID.get(instance.get("itemId"))
    return entry.tier if entry else None


@_in_transaction
async def set_in_adventure(
    address: str, character_id: str, in_adventure: bool, reason: str = "stop"
) -> bool | None:
    """
    Lightweight toggle — flips Character.availability.inAdventure and
    updates the player_characters status summary. Does NOT rebuild the
    full Player (the vault and other heavy docs haven't changed); the
    route returns ``{"ok": true}`` and the frontend patches its local
    state.

    Returns True on success, None if the address/character pair doesn't
    match, raises ValueError if the character has a craft still running, or
    is in a running adventure session (backend.adventures) - a session is
    entered and left through the story, never by this toggle.
    """
    db = get_database()
    character_doc = await db.characters.find_one(
        {"address": address, "id": character_id}
    )
    if character_doc is None:
        return None
    if character_doc.get("availability", {}).get("adventure"):
        raise ValueError("Character is in a running adventure - it ends through the story")
    if in_adventure:
        active = character_doc.get("crafting", {}).get("activeCraft")
        if active and datetime.fromisoformat(active["readyAt"]) > datetime.now(timezone.utc):
            raise ValueError("Character is still crafting")
        if foraging.forage_active(character_doc):
            raise ValueError("Character is out foraging")

    update: dict = {"$set": {"availability.inAdventure": in_adventure}}
    if not in_adventure:
        update["$set"]["availability.resting"] = False
        update["$set"]["availability.restLocation"] = None
        if reason in ("stop", "run_away"):
            counter = "stats.adventureFinished" if reason == "stop" else "stats.adventureRunAway"
            update.setdefault("$inc", {})[counter] = 1

    doc = await find_one_and_update_checked(
        db.characters,
        {"address": address, "id": character_id},
        update,
        return_document=ReturnDocument.AFTER,
    )
    if doc is None:
        return None
    if in_adventure:
        await condition.pause_healing(address, character_id, db)
        await asyncio.gather(
            _update_pc_status(db, address, character_id, "free", "adventuring"),
            _update_pc_availability(db, address, character_id, True),
        )
    else:
        await condition.resume_healing(address, character_id, db)
        await asyncio.gather(
            _update_pc_status(db, address, character_id, "adventuring", "free"),
            _remove_pc_status(db, address, character_id, "resting"),
            _update_pc_availability(db, address, character_id, False),
            _update_pc_resting(db, address, character_id, False),
            db.character_camp.delete_one(
                {"address": address, "characterId": character_id}
            ),
        )
    return True


@_in_transaction
async def set_resting(
    address: str, character_id: str, resting: bool, location: Optional[str] = None
) -> bool | None:
    """Toggle resting state for a character that is currently in adventure.

    When starting rest, ensures a ``character_camp`` doc exists. When
    stopping rest, clears the flag but
    leaves the camp doc in place (items may still be there — the doc
    is only deleted when the adventure itself ends).

    Returns True on success, None if the character doesn't exist or
    isn't in adventure.
    """
    db = get_database()
    character_doc = await db.characters.find_one({"address": address, "id": character_id})
    if character_doc is None:
        return None
    if not character_doc.get("availability", {}).get("inAdventure", False):
        return None

    set_fields: dict = {
        "availability.resting": resting,
        "availability.restLocation": location if resting else None,
    }
    await db.characters.update_one(
        {"address": address, "id": character_id},
        {"$set": set_fields},
    )

    pc_tasks = [_update_pc_resting(db, address, character_id, resting, location)]
    if resting:
        pc_tasks.append(_add_pc_status(db, address, character_id, "resting"))
        pc_tasks.append(
            db.character_camp.update_one(
                {"address": address, "characterId": character_id},
                {"$setOnInsert": {
                    "address": address,
                    "characterId": character_id,
                    "items": [],
                    "itemBalances": {},
                }},
                upsert=True,
            )
        )
    else:
        pc_tasks.append(_remove_pc_status(db, address, character_id, "resting"))
    await asyncio.gather(*pc_tasks)
    return True
