"""
Runes bound to the soul page's ten places (ARCHITECTURE.md "Runes"; the lists
in data/skill-checks.json).

A hero holds one rune for every 10 points of Soul, counted without wounds, each
in a place of its own: a great rune only in the place that carries its name, a
general or scratched one in any, and never two of the same type (one Road Rune,
whatever its tier). Binding takes one unit of the stack, from home (the camp
while resting on an adventure) or a carried bag, never from the vault, as
crafting does. Breaking a rune out frees its place and destroys the rune: there
is no way to move or swap one.

The character keeps them as `runes`: {"1": "rune_mind_3"}, the place's number and
the item id; a hero who never bound one has none stored. No skill check reads
them yet (skill_checks.py).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from backend import condition, items_catalog
from backend.character import has_soul
from backend.condition import ATTR_GROUPS
from backend.crafting import CRAFT_CARRIED_BUCKETS, _craft_storage_type, _split_craft_take
from backend.db import get_database
from backend.players import (
    BUILD_PLAYER,
    Player,
    _in_transaction,
    _inc_storage_balances,
    _storage_coll,
    _storage_filter,
)

_LISTS = json.loads((Path(__file__).resolve().parent / "data" / "skill-checks.json").read_text())

# Rune family -> the one place it fits, None for any.
FITS: dict[str, Optional[int]] = {
    **{rune["id"]: rune["place"] for rune in _LISTS["runes"]},
    **{rune["id"]: None for rune in _LISTS["generalRunes"] + _LISTS["scratchedRunes"]},
}
PLACES: dict[int, str] = {rune["place"]: rune["name"] for rune in _LISTS["runes"]}
SOUL_PER_RUNE = 10


class RuneRefused(Exception):
    """A rune that can't be bound or broken out - the message is shown to the player."""


def limit(character: dict) -> int:
    """How many runes the hero can hold: one for every 10 Soul, without wounds, up to the ten places."""
    return min(len(PLACES), sum(character["attr"][name] for name in ATTR_GROUPS["soul"]) // SOUL_PER_RUNE)


def bound(character: dict) -> dict[str, str]:
    """The hero's bound runes, {place number as text: item id}."""
    return dict(character.get("runes") or {})


def _workplace(character: dict) -> str:
    """The storage runes are bound at, home or camp. RuneRefused for the dead, the
    soulless (magic needs a soul) and on the road."""
    name = character.get("firstName") or "This character"
    if condition.is_dead(character):
        raise RuneRefused(f"{name} lies cold beneath the earth. The dead bind no runes.")
    if not has_soul(character["vitalStatus"]):
        raise RuneRefused(f"{name} has no soul to bind a rune to. The runes wait in silence until it returns.")
    storage = _craft_storage_type(character)
    if storage is None:
        raise RuneRefused("On the road the soul stays closed. Runes are bound and broken out at home or at camp.")
    return storage


@_in_transaction
async def bind_rune(address: str, character_id: str, place: int, item_id: str) -> Optional[Player]:
    """Bind one unit of `item_id` to the free `place`. None for an unknown
    character, RuneRefused when it can't be done."""
    db = get_database()
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        return None
    storage = _workplace(character)
    if place not in PLACES:
        raise RuneRefused("The soul has no such place")
    entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID.get(item_id)
    if entry is None or entry.family_id not in FITS:
        raise RuneRefused("Only a rune can be bound to the soul")
    home = FITS[entry.family_id]
    if home not in (None, place):
        raise RuneRefused(f"The {PLACES[home]} Rune fits only its own place")
    runes = bound(character)
    if str(place) in runes:
        raise RuneRefused(f"{PLACES[place]} already holds a rune. Break it out first.")
    if entry.family_id in {items_catalog.ITEM_CATALOG_ENTRIES_BY_ID[other].family_id for other in runes.values()}:
        raise RuneRefused("The soul already holds a rune of this type. It takes only one, whatever the tier.")
    if len(runes) >= limit(character):
        raise RuneRefused(f"This soul holds {limit(character)} runes and no more. It takes {SOUL_PER_RUNE} Soul for each.")

    carried = {bag: dict(character["gear"]["itemBalances"].get(bag) or {}) for bag in CRAFT_CARRIED_BUCKETS}
    stored = await _storage_coll(db, storage).find_one(_storage_filter(address, character_id)) or {}
    take = _split_craft_take({item_id: 1}, stored.get("itemBalances", {}), carried)
    if take is None:
        raise RuneRefused(f"There is no {entry.name} at {storage} or in the bags")
    from_storage, from_bags = take
    update: dict = {"$set": {"runes": {**runes, str(place): item_id}}}
    for bag in from_bags:
        left = carried[bag][item_id] - 1
        path = f"gear.itemBalances.{bag}.{item_id}"
        update.update({"$inc": {path: -1}} if left else {"$unset": {path: ""}})
    await db.characters.update_one({"address": address, "id": character_id}, update)
    await _inc_storage_balances(db, storage, address, character_id, {i: -n for i, n in from_storage.items()})
    return BUILD_PLAYER


@_in_transaction
async def break_rune(address: str, character_id: str, place: int, item_id: str) -> Optional[Player]:
    """Break the rune out of `place`: the place is free again, the rune is gone.
    `item_id` is the rune the player saw there: another one is left alone. None
    for an unknown character, RuneRefused when it can't be done."""
    db = get_database()
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        return None
    _workplace(character)
    runes = bound(character)
    if runes.get(str(place)) != item_id:
        raise RuneRefused("That rune is no longer there")
    del runes[str(place)]
    await db.characters.update_one({"address": address, "id": character_id}, {"$set": {"runes": runes}})
    return BUILD_PLAYER
