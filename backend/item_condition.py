"""
Item condition: every quality-tracked item instance carries `quality` 4..1 -
new, used, damaged, broken - the same for every tier. Each use may drop it
one level (a chance, not points). Broken, it is a wreck that does nothing and
wears no further, good only for salvage (`is_wreck`) - except a creature or its
charm: it still works, and below broken (0) it is gone.
Stacked items have no condition - they may lose a unit per use instead.

Rules (all chances) live in data/item-conditions.json.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Optional

from backend import items_catalog

RULES: dict = json.loads((Path(__file__).parent / "data" / "item-conditions.json").read_text())

NEW, USED, DAMAGED, BROKEN = 4, 3, 2, 1
LABELS: dict[int, str] = {int(k): v for k, v in RULES["levels"].items()}

FORAGING: dict = RULES["foraging"]
NIGHTS: dict = RULES["nights"]
CRAFTING: dict = RULES["crafting"]
STILL_WORKS_KINDS: frozenset[str] = frozenset(RULES["brokenStillWorks"]["kinds"])
STILL_WORKS_FAMILIES: frozenset[str] = frozenset(RULES["brokenStillWorks"]["families"])
SALVAGE_SHARE: dict[str, int] = {k: v for k, v in RULES["salvageShare"].items() if not k.startswith("_")}
SALVAGE_WORN_MINIMUM: int = int(RULES["salvageWornMinimum"])
LOST_EQUIPMENT_LEVEL: int = int(RULES.get("lostEquipment", BROKEN))


def level(quality) -> Optional[int]:
    """The condition level of an instance's stored quality, 1..4 - None for
    an item without condition (a stack)."""
    return None if quality is None else int(quality)


def label(quality) -> str:
    """'new' / 'used' / 'damaged' / 'broken' ('new' for items without condition)."""
    lvl = level(quality)
    if lvl is None:
        return "new"
    return LABELS.get(max(lvl, BROKEN), "broken")


def lowest(family_id: str) -> int:
    """The level wear stops at: broken, where a thing stays as a wreck; 0, gone,
    for a creature or its charm."""
    family = items_catalog.ITEM_FAMILIES_BY_ID.get(family_id)
    alive = family is None or family_id in STILL_WORKS_FAMILIES or STILL_WORKS_KINDS & set(family.kind)
    return 0 if alive else BROKEN


def is_wreck(instance: dict) -> bool:
    """Broken for good: it can't be equipped, helps with nothing, crafts nothing
    and holds nothing, only salvage is left."""
    quality = level(instance.get("quality"))
    return quality is not None and quality <= lowest(instance.get("familyId", ""))


def roll(chance: float, rng: random.Random | None = None) -> bool:
    return (rng or random).random() < chance


def crafting_tool_chance(units: int) -> float:
    """Chance a borrowed tool (tool item or crafting station) drops a level
    over a craft of `units`: toolPerUnit for each item crafted, added up
    into one roll, at most toolMax."""
    return min(float(CRAFTING["toolMax"]), float(CRAFTING["toolPerUnit"]) * max(1, units))
