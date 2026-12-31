"""
Reading a tome (docs/GAME-SYSTEMS.md "Loot items"; the numbers in
data/tome-rules.json; decided 2026-12-31).

A Body tome raises Might, Agility, Endurance and Precision, a Soul tome Will,
Insight, Lore and Presence, each by its tier's points, the maximum (`attr`) and so
the current value with it: points lost stay lost (backend/condition.py). The tome
is used up, taken from home (the camp while resting on an adventure) or a carried
bag, never from the vault, as crafting does.

A hero reads one tome of each group a year, counted from the last one read of
that group (`tomesRead` on the character: {"body": ISO time, "soul": ISO time}).
The dead read only Soul tomes and the soulless only Body tomes: a book never
brings a drained half back, only stories do.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from backend import condition, items_catalog
from backend.character import has_soul
from backend.crafting import _craft_storage_type, _take_stacks
from backend.db import get_database
from backend.players import BUILD_PLAYER, Player, _in_transaction

RULES: dict = json.loads((Path(__file__).resolve().parent / "data" / "tome-rules.json").read_text())
GROUPS: dict[str, str] = RULES["groups"]
POINTS: dict[int, int] = {int(tier): points for tier, points in RULES["pointsPerAttribute"].items()}
BETWEEN = timedelta(days=RULES["daysBetween"])


class TomeRefused(Exception):
    """A tome that can't be read now - the message is shown to the player."""


def group_of(item_id: str) -> Optional[str]:
    """The attribute group a tome raises (tome_body_2 -> "body"), None for any other item."""
    entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID.get(item_id)
    return GROUPS.get(entry.family_id) if entry else None


def next_reading(character: dict, group: str) -> Optional[datetime]:
    """When the hero can read a tome of this group again, None if now."""
    last = (character.get("tomesRead") or {}).get(group)
    if not last:
        return None
    due = datetime.fromisoformat(last) + BETWEEN
    return due if due > datetime.now(timezone.utc) else None


@_in_transaction
async def read_tome(address: str, character_id: str, item_id: str) -> Optional[Player]:
    """Read a tome: it is used up and each attribute of its group rises by the
    points of its tier, for good. None for an unknown character, TomeRefused when
    it can't be done: a Body tome for the dead, a Soul tome for the soulless, on
    the road, without the tome at hand, and within a year of the last tome of
    that group."""
    db = get_database()
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        return None
    group = group_of(item_id)
    if group is None:
        raise TomeRefused("Only a tome can be read")
    name = character.get("firstName") or "This character"
    if group == "body" and condition.is_dead(character):
        raise TomeRefused(f"{name} lies cold beneath the earth. The dead turn no pages of the body.")
    if group == "soul" and not has_soul(character["vitalStatus"]):
        raise TomeRefused(f"{name} has no soul left to take it in. The tome waits until it returns.")
    due = next_reading(character, group)
    if due is not None:
        raise TomeRefused(
            f"The mind still holds the last {group.capitalize()} tome. Again from {due.day} {due.strftime('%B %Y')}.")
    storage = _craft_storage_type(character)
    if storage is None:
        raise TomeRefused("There is no quiet on the road. A tome is read at home or at camp.")

    from_bags = await _take_stacks(db, address, character, storage, {item_id: 1})
    if from_bags is None:
        raise TomeRefused(f"The tome isn't at {storage} or in the bags")
    points = POINTS[items_catalog.ITEM_CATALOG_ENTRIES_BY_ID[item_id].tier]
    update = {**from_bags}
    update["$inc"] = {**update.get("$inc", {}), **{f"attr.{key}": points for key in condition.ATTR_GROUPS[group]}}
    update["$set"] = {f"tomesRead.{group}": datetime.now(timezone.utc).isoformat()}
    await db.characters.update_one({"address": address, "id": character_id}, update)
    return BUILD_PLAYER
