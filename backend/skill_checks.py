"""Skill checks (ARCHITECTURE.md "Skill checks"): the odds, the roll, and what
comes of it. Every number and the list of skills live in
data/skill-checks.json; Creator Tools shows the same list (app/create/tools/SkillsAndGear.tsx).

A story names the skill, the level and two scenes; its tier comes from
$meta_adventureTier. One hero takes the check. This module only works things
out and writes nothing: a test run shows the result and throws it away, a real
adventure applies it (`harm` through condition.apply_loss, `legend` through
legend.change_legend).

A hero is what a story reads as $char: `might` ... `presence` as they are now,
`equipment` the ids of the items carried (rope_1), and the Legend names.
"""

import json
import math
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

from backend.condition import ATTR_GROUPS, group_of

_DATA = json.loads((Path(__file__).parent / "data" / "skill-checks.json").read_text())
_ODDS = _DATA["odds"]
_GEAR = _ODDS["gear"]
_ATTRIBUTES = _ODDS["attributes"]
_HARM = _DATA["harm"]
_HARM_PER_TIER = _DATA["harmPerTier"]
_OTHER_HALF = _DATA["otherHalf"]

LEVELS = tuple(level["id"] for level in _DATA["levels"])
SKILLS = {skill["id"]: skill for group in _DATA["groups"] for skill in group["skills"]}

# The character docs' short names -> the names stories read.
STORY_NAMES = {
    "migh": "might", "agil": "agility", "endu": "endurance", "prec": "precision",
    "will": "will", "insi": "insight", "lore": "lore", "pres": "presence",
}


@dataclass(frozen=True)
class Result:
    passed: bool
    odds: int  # percent, never shown to a player
    harm: dict = field(default_factory=dict)  # points lost by attribute (short names), only after a failure
    legend: dict = field(default_factory=dict)  # the deed's own points: {"mercy": 1}
    died: bool = False  # the harm took the last Body point
    lost_soul: bool = False  # ... the last Soul point


def gear_help(skill_id: str, tier: int, equipment: Iterable[str]) -> float:
    """How much of its help the best fitting item gives, 0 to 1: all of it when
    it is of the story's tier or better, half as much for each tier below."""
    helpful = SKILLS[skill_id]["gear"]
    best = 0
    for item in equipment:
        family, _, item_tier = item.rpartition("_")
        if family in helpful and item_tier.isdigit():
            best = max(best, int(item_tier))
    return 0.5 ** max(0, tier - best) if best else 0.0


def _attributes_that_count(skill_id: str, hero: dict) -> list:
    """The skill's attributes, without those of a group that is all at 0: a
    soulless hero resists with Endurance alone, a dead one sneaks with Insight
    alone. One attribute at 0 in a living group still counts, as 0."""
    alive = [
        a for a in SKILLS[skill_id]["attributes"]
        if any(math.floor(hero.get(STORY_NAMES[b], 0)) > 0 for b in ATTR_GROUPS[group_of(a)])
    ]
    return alive or SKILLS[skill_id]["attributes"]


def _empty(hero: dict, group: str) -> bool:
    """The whole half is at 0: "soul" for the soulless, "body" for the dead."""
    return all(math.floor(hero.get(STORY_NAMES[a], 0)) <= 0 for a in ATTR_GROUPS[group])


def odds(skill_id: str, level: str, tier: int, hero: dict) -> int:
    """The chance to pass, in percent: 0 for magic a soulless hero tries,
    otherwise between the least and the most."""
    skill = SKILLS[skill_id]
    if skill.get("needsSoul") and _empty(hero, "soul"):
        return 0
    counted = _attributes_that_count(skill_id, hero)
    average = sum(hero.get(STORY_NAMES[a], 0) for a in counted) / len(counted)
    chance = (
        _ODDS["level"][level] - _ODDS["tier"] * (tier - 1)
        + min(_ATTRIBUTES["most"], max(_ATTRIBUTES["least"],
                                       _ATTRIBUTES["perPoint"] * (average - _ATTRIBUTES["average"])))
        + gear_help(skill_id, tier, hero.get("equipment") or ()) * (_GEAR["most"] + _GEAR["perTier"] * (tier - 1))
        + sum(percent * hero.get(name, 0) for name, percent in skill.get("reputation", {}).items())
    )
    return min(_ODDS["most"], max(_ODDS["least"], math.floor(chance + 0.5)))


def harm(skill_id: str, level: str, tier: int, hero: dict, rng: random.Random) -> dict:
    """The points a failure takes, by attribute: rolled, more in a higher tier,
    less with gear that helps. They hit the skill's own attributes, then others
    of the same group, and stop when the group is empty: the blow that kills
    takes no Soul. A half that was empty before passes the blow on, at half
    strength: a curse that finds no soul tears at the body, a fall in the world
    of the dead at the soul."""
    of = SKILLS[skill_id].get("harm")
    if not of:
        return {}
    points = (
        rng.randint(*_HARM[of["size"]][level])
        * (1 + _HARM_PER_TIER * (tier - 1))
        * (1 - _GEAR["softens"] * gear_help(skill_id, tier, hero.get("equipment") or ()))
    )
    half, to = group_of(of["to"][0]), of["to"]
    if _empty(hero, half):
        half = "soul" if half == "body" else "body"
        to = ATTR_GROUPS[half]
        points *= _OTHER_HALF
    group = ATTR_GROUPS[half]
    left = {a: math.floor(hero.get(STORY_NAMES[a], 0)) for a in group}
    lost: dict = {}
    for _ in range(math.ceil(round(points, 6))):
        open_to = [a for a in to if left[a] > 0] or [a for a in group if left[a] > 0]
        if not open_to:
            break
        hit = rng.choice(open_to)
        left[hit] -= 1
        lost[hit] = lost.get(hit, 0) + 1
    return lost


def take(skill_id: str, level: str, tier: int, hero: dict, rng: Optional[random.Random] = None) -> Result:
    """The hero tries it. Drawn fresh from the system's randomness, so nobody
    can work a roll out ahead (`rng`: the tests)."""
    rng = rng or random.SystemRandom()
    chance = odds(skill_id, level, tier, hero)
    passed = rng.randrange(100) < chance
    legend = SKILLS[skill_id].get("legend", {}).get("success" if passed else "failure", {})
    if passed:
        return Result(True, chance, legend=dict(legend))
    lost = harm(skill_id, level, tier, hero, rng)
    emptied = {
        group for group, attributes in ATTR_GROUPS.items()
        if lost.keys() & set(attributes)
        and sum(math.floor(hero.get(STORY_NAMES[a], 0)) - lost.get(a, 0) for a in attributes) <= 0
    }
    return Result(False, chance, lost, dict(legend), died="body" in emptied, lost_soul="soul" in emptied)
