"""
Blueprint chips put together (docs/GAME-SYSTEMS.md "Loot items"; the number in
data/loot-rules.json).

Five chips of one station and tier make that station's blueprint of the tier.
The blueprint is bound to the soul of the hero who puts them together, like the
one picked at creation: it joins their `character_blueprints` and never moves
again, so chips are the one way to a blueprint through trade. The chips are used
up, taken from home (the camp while resting on an adventure) or a carried bag,
never from the vault, as crafting does.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from backend import condition, items_catalog
from backend.character import has_soul
from backend.crafting import (
    _BLUEPRINT_ID_BY_FAMILY_TIER,
    _craft_storage_type,
    _owns_blueprint_at_or_above,
    _take_stack,
)
from backend.db import get_database
from backend.players import BUILD_PLAYER, Player, _in_transaction

CHIPS_PER_BLUEPRINT: int = json.loads(
    (Path(__file__).resolve().parent / "data" / "loot-rules.json").read_text())["chipsPerBlueprint"]


class ChipsRefused(Exception):
    """Chips that can't be put together - the message is shown to the player."""


def blueprint_family(item_id: str) -> Optional[str]:
    """The blueprint family a chip is a piece of (chip_anvil_3 -> blueprint_anvil), None for any other item."""
    entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID.get(item_id)
    if entry is None or not entry.family_id.startswith("chip_"):
        return None
    return f"blueprint_{entry.family_id.removeprefix('chip_')}"


@_in_transaction
async def join_chips(address: str, character_id: str, item_id: str) -> Optional[Player]:
    """Put a full set of `item_id` together: the chips are gone and the hero
    knows the blueprint. None for an unknown character, ChipsRefused when it
    can't be done: for the dead, the soulless (a blueprint is bound to the soul),
    on the road, and for a blueprint the hero already knows at that tier or a
    higher one, which would waste the chips."""
    db = get_database()
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        return None
    family = blueprint_family(item_id)
    if family is None:
        raise ChipsRefused("Only blueprint chips can be put together")
    chip = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID[item_id]
    name = character.get("firstName") or "This character"
    if condition.is_dead(character):
        raise ChipsRefused(f"{name} lies cold beneath the earth. The dead learn nothing new.")
    if not has_soul(character["vitalStatus"]):
        raise ChipsRefused(f"{name} has no soul to bind a blueprint to. The chips wait until it returns.")
    storage = _craft_storage_type(character)
    if storage is None:
        raise ChipsRefused("The wind of the road would scatter them. Chips are put together at home or at camp.")

    where = {"address": address, "characterId": character_id}
    known = await db.character_blueprints.find_one(where) or {}
    if _owns_blueprint_at_or_above(known, family, chip.tier):
        raise ChipsRefused(f"{name} already knows this blueprint, or a better one. The chips are kept.")
    from_bags = await _take_stack(db, address, character, storage, item_id, CHIPS_PER_BLUEPRINT)
    if from_bags is None:
        raise ChipsRefused(f"It takes {CHIPS_PER_BLUEPRINT} chips of this kind at {storage} or in the bags")
    if from_bags:
        await db.characters.update_one({"address": address, "id": character_id}, from_bags)
    await db.character_blueprints.update_one(
        where, {"$addToSet": {"blueprints": _BLUEPRINT_ID_BY_FAMILY_TIER[family, chip.tier]}}, upsert=True)
    return BUILD_PLAYER
