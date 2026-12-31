"""
Blueprint chips put together (docs/GAME-SYSTEMS.md "Loot items"; the number in
data/loot-rules.json).

Five chips of one station make that station's blueprint, of the lowest tier among
them: a chip of a higher tier takes the place of a missing one (decided
2026-12-31), but is used up for the lower blueprint, so the player is warned and
has to agree to each (`higher` in join_chips).
The blueprint is bound to the soul of the hero who puts them together, like the
one picked at creation: it joins their `character_blueprints` and never moves
again, so chips are the one way to a blueprint through trade. The chips are used
up, taken from home (the camp while resting on an adventure) or a carried bag,
never from the vault, as crafting does.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Dict, Optional

from backend import condition, items_catalog
from backend.character import has_soul
from backend.crafting import (
    _BLUEPRINT_ID_BY_FAMILY_TIER,
    _BLUEPRINT_MAX_TIER,
    CRAFT_CARRIED_BUCKETS,
    _craft_storage_type,
    _owns_blueprint_at_or_above,
    _take_stacks,
)
from backend.db import get_database
from backend.players import BUILD_PLAYER, Player, _in_transaction, _storage_coll, _storage_filter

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


def chip_set(item_id: str, held: Dict[str, int]) -> Optional[Dict[str, int]]:
    """The five of the chips held ({id: count}) that make the blueprint of
    `item_id`'s tier: its own chips first, then higher ones of the same station,
    the lowest of them first. None without five, or without one of its own tier:
    higher chips alone make a better blueprint, which covers this one too."""
    chip = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID[item_id]
    takes: Dict[str, int] = {}
    missing = CHIPS_PER_BLUEPRINT
    for tier in range(chip.tier, _BLUEPRINT_MAX_TIER + 1):
        chip_id = items_catalog.resolve_output_row(chip.family_id, tier)["id"]
        take = min(held.get(chip_id, 0), missing)
        if take > 0:
            takes[chip_id] = take
            missing -= take
    return takes if not missing and item_id in takes else None


@_in_transaction
async def join_chips(
    address: str, character_id: str, item_id: str, higher: Optional[Dict[str, int]] = None
) -> Optional[Player]:
    """Put five chips together into the blueprint of `item_id` (see chip_set):
    the chips are gone and the hero knows the blueprint. `higher` are the chips
    of higher tiers the player was shown and agreed to use up ({id: count}); any
    other set is refused, so nobody loses one unwarned. None for an unknown
    character, ChipsRefused when it can't be done: for the dead, the soulless (a
    blueprint is bound to the soul), on the road, and for a blueprint the hero
    already knows at that tier or a higher one, which would waste the chips."""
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
    stored = await _storage_coll(db, storage).find_one(_storage_filter(address, character_id)) or {}
    held: Counter = Counter(stored.get("itemBalances") or {})
    for bag in CRAFT_CARRIED_BUCKETS:
        held.update(character["gear"]["itemBalances"].get(bag) or {})
    takes = chip_set(item_id, held)
    if takes is None:
        raise ChipsRefused(
            f"It takes {CHIPS_PER_BLUEPRINT} chips of this kind, or of higher tiers beside it, at {storage} or in the bags")
    if {chip_id: count for chip_id, count in takes.items() if chip_id != item_id} != (higher or {}):
        raise ChipsRefused("The chips at hand have changed. Look again at what would be used up.")
    from_bags = await _take_stacks(db, address, character, storage, takes)
    if from_bags:
        await db.characters.update_one({"address": address, "id": character_id}, from_bags)
    await db.character_blueprints.update_one(
        where, {"$addToSet": {"blueprints": _BLUEPRINT_ID_BY_FAMILY_TIER[family, chip.tier]}}, upsert=True)
    return BUILD_PLAYER
