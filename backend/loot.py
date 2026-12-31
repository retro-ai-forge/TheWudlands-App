"""
Loot (ARCHITECTURE.md "Loot"): rolls what a find in a story gives, by the
tables of data/loot-tables.json (readable in docs/balance/loot-tables.md).

A writer names a place and a level (`<<loot crypt medium>>`), never an item.
The level says how much and how good, the place what kind, and the step of the
ladder how much of it is left for this player in this story:

- `step_at(points)`: the step for a player who has had `points` loot points
  from the story so far; `epic_step(taken)`: the same for epic, by its own
  count.
- `leftover(tier, step)`: what lies there once the run's points are used up, a
  few coins.
- `find(place, level, tier, step)`: one find, a list of things, each
  {"id", "family", "tier", "amount"} and, for what wears, "condition".

Nothing here reads or writes the database: who has had how much, and where the
things go, is the caller's (today only backend/test_runs.py). The foes' tables
and what a container holds aren't rolled yet.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import List, Optional

from backend import items_catalog

TABLES: dict = json.loads((Path(__file__).parent / "data" / "loot-tables.json").read_text())

PLACES: dict = TABLES["places"]
LEVELS: dict = TABLES["levels"]
STEPS: list = TABLES["steps"]
GOODS: dict = TABLES["goods"]
POINTS_PER_RUN: int = TABLES["pointsPerRun"]
LEFTOVERS_PER_RUN: int = TABLES["leftover"]["perRun"]
EPIC = "epic"
COIN = "coin"
BITS: str = TABLES["bits"]["family"]
TOP_TIER = 6


_TOP_TIERS: dict = {}
for _family, _tier in items_catalog.FINAL_ITEM_ROWS_BY_FAMILY_TIER:
    _TOP_TIERS[_family] = max(_TOP_TIERS.get(_family, 0), _tier)


def step_at(points: int) -> dict:
    """The step of the ladder for the next find of a player who has had `points`
    loot points from this story."""
    return [step for step in STEPS if step["from"] <= points + 1][-1]


def epic_step(taken: int) -> dict:
    """The step of the next epic: each one taken from this story is one down."""
    return STEPS[min(taken, len(STEPS) - 1)]


def _weighted(weights: dict, rng: random.Random) -> str:
    names = list(weights)
    return rng.choices(names, [weights[name] for name in names])[0]


def _amount(least: int, most: int, percent: int, rng: random.Random) -> int:
    """`percent` of an amount from least to most, rounded by chance, never under 1."""
    exact = rng.randint(least, most) * percent / 100
    return max(1, int(exact) + (rng.random() < exact % 1))


def _tier(story_tier: int, step: dict, rng: random.Random) -> int:
    """The story's tier, one below or one above it, by the step's `tiers`."""
    return min(TOP_TIER, max(1, story_tier + rng.choices((-1, 0, 1), step["tiers"])[0]))


def _thing(family: str, tier: int, amount: int, condition: Optional[str] = None) -> dict:
    # A family made in fewer tiers (the knowledge pages: 1 to 3) gives its highest.
    tier = min(tier, _TOP_TIERS[family])
    row = items_catalog.resolve_output_row(family, tier)
    thing = {"id": row["id"], "family": family, "tier": tier, "amount": amount}
    return {**thing, "condition": condition} if condition else thing


def _one_of(place: dict, grade: str, tier: int, step: dict, rng: random.Random, wear: Optional[dict] = None) -> dict:
    """One thing of a grade (or the place's `rare`). `wear`: the level's chances
    for the condition of what is worn in a fight, instead of the goods' own."""
    goods_id = _weighted(place[grade], rng)
    goods = GOODS[goods_id]
    family = rng.choice(place["only"].get(goods_id) or list(goods["families"]))
    least, most = goods["families"][family]
    if goods_id == "containers":
        # A container is a family per lock, the lock rolled as it drops.
        family = f"{family}_{_weighted(TABLES['containers']['locks'], rng)}"
    condition = None
    if items_catalog.ITEM_FAMILIES_BY_ID[family].needs_item_definition and "condition" in goods:
        fought_in = goods.get("fromEnemies") or goods.get("salvageOnly")
        condition = _weighted(wear if wear and fought_in else goods["condition"], rng)
    return _thing(family, tier, _amount(least, most, step["amount"], rng), condition)


def _grade(chances: dict, step: dict, sure: bool, rng: random.Random) -> str:
    """The grade the level gives, thinned out by the step."""
    grade = _weighted(chances, rng)
    if grade == "treasure" and not sure and rng.randrange(100) >= step["treasure"]:
        grade = "fine"
    if grade == "fine" and rng.randrange(100) >= step["fine"]:
        grade = "common"
    return grade


def find(place_id: str, level_id: str, story_tier: int, step: dict, rng: Optional[random.Random] = None) -> List[dict]:
    """What lies in this place at this level, on this step of the ladder: the
    things, then the old coins or clockwork bits beside them ([] when nothing
    is left). Drawn fresh from the system's randomness (`rng`: the tests)."""
    rng = rng or random.SystemRandom()
    place, level = PLACES[place_id], LEVELS[level_id]
    if rng.random() * 100 < level["rare"] * step["treasure"] / 100:
        grades = ["rare"]
    else:
        sure = level_id == EPIC and TABLES["epic"]["sure"] and step["treasure"] > 0
        grades = [_grade(chances, step, sure and i == 0, rng) for i, chances in enumerate(level["gives"])]
    tiers, things = [], []
    for grade in grades:
        if rng.randrange(100) >= step["nothing"]:
            tiers.append(_tier(story_tier, step, rng))
            things.append(_one_of(place, grade, tiers[-1], step, rng, level["wear"]))
    beside = _beside(place, rng)
    if beside:
        least, most = TABLES["coins" if beside == COIN else "bits"]["perPoint"]
        amount = sum(_amount(least, most, step["amount"], rng) for _ in range(level["points"]))
        # Of the find's tier (as rolled, before a page is held to tier 3); alone, of a tier of their own.
        things.append(_thing(beside, tiers[0] if tiers else _tier(story_tier, step, rng), amount))
    return things


def _beside(place: dict, rng: random.Random) -> Optional[str]:
    """What lies beside the find, by one roll: old coins, clockwork bits (only
    where the place has a `bits` chance) or nothing."""
    roll = rng.randrange(100)
    if roll < place["coins"]:
        return COIN
    return BITS if roll < place["coins"] + place.get("bits", 0) else None


def leftover(story_tier: int, step: dict, rng: Optional[random.Random] = None) -> List[dict]:
    """What a find holds once the run's points are used up: a few old coins. The
    caller gives it only LEFTOVERS_PER_RUN times a run, later finds are empty."""
    rng = rng or random.SystemRandom()
    least, most = TABLES["leftover"]["coins"]
    return [_thing(COIN, _tier(story_tier, step, rng), _amount(least, most, step["amount"], rng))]
