"""Skill checks (ARCHITECTURE.md "Skill checks"): the odds, the roll, and what
comes of it. Every number and the list of skills live in
data/skill-checks.json; Creator Tools shows the same list (app/create/tools/SkillsAndGear.tsx).

A story names the skill, the level and two scenes; its tier comes from
$meta_adventureTier. One hero takes the check, or the party together
(`take_together`). This module only works things out and writes nothing: a
test run applies it to its own copy of the test party, a real adventure to
the heroes (`harm` through condition.apply_loss, `legend` through
legend.change_legend).

A hero is what a story reads as $char: `might` ... `presence` as they are now,
`equipment` the ids of the items carried (rope_1), and the Legend names; and
beside it `runes`, the ids of the runes bound to the soul (rune_mind_3), which
no story reads. All of it is in memory, so a check loads nothing, and nothing
is worked out ahead (ARCHITECTURE.md "What a check reads").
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
_RUNES = _ODDS["runes"]
_ATTRIBUTES = _ODDS["attributes"]
_HARM = _DATA["harm"]
_HARM_PER_TIER = _DATA["harmPerTier"]
_OTHER_HALF = _DATA["otherHalf"]
_PARTY = _DATA["party"]

LEVELS = tuple(level["id"] for level in _DATA["levels"])
SKILLS = {skill["id"]: skill for group in _DATA["groups"] for skill in group["skills"]}

# Rune family -> its numbers (great, general or scratched) and the skills it helps.
_RUNE_FAMILIES = {
    rune["id"]: (_RUNES[kind], frozenset(rune["skills"]))
    for kind, runes in (("great", "runes"), ("general", "generalRunes"), ("scratched", "scratchedRunes"))
    for rune in _DATA[runes]
}

# The character docs' short names -> the names stories read.
STORY_NAMES = {
    "migh": "might", "agil": "agility", "endu": "endurance", "prec": "precision",
    "will": "will", "insi": "insight", "lore": "lore", "pres": "presence",
}


@dataclass(frozen=True)
class Result:
    passed: bool
    odds: int  # percent, shown to a player only with Show odds on
    harm: dict = field(default_factory=dict)  # points lost by attribute (short names), only after a failure
    legend: dict = field(default_factory=dict)  # the deed's own points: {"mercy": 1}
    died: bool = False  # the harm took the last Body point
    lost_soul: bool = False  # ... the last Soul point
    roll: int = 0  # 0 to 99: passed when below the odds


@dataclass(frozen=True)
class Outcome:
    """A check taken by one hero or by the party together: one roll for all,
    and for each hero who took part (by id) what came of it for them."""
    passed: bool
    odds: int
    roll: int
    heroes: dict  # hero id -> Result


def _strength(tier: int, own: int) -> float:
    """How much of its help an item or a rune of tier `own` gives, 0 to 1: all of
    it when it is of the story's tier or better, two thirds for each tier below."""
    return _ODDS["tierBelow"] ** max(0, tier - own)


def gear_help(skill_id: str, tier: int, equipment: Iterable[str]) -> float:
    """How much of its help the best fitting item gives, 0 to 1."""
    helpful = SKILLS[skill_id]["gear"]
    best = 0
    for item in equipment:
        family, _, item_tier = item.rpartition("_")
        if family in helpful and item_tier.isdigit():
            best = max(best, int(item_tier))
    return _strength(tier, best) if best else 0.0


def _little(most: float, strength: float) -> float:
    """What something adds beside a better one: however old, never under 1."""
    return max(_ODDS["always"], most * strength)


def _help(skill_id: str, tier: int, gear: float, runes: Iterable[str]) -> tuple:
    """What the best item (`gear`: its strength) and one hero's bound runes add to
    the chance, and how far they lift the least chance. The better of the item
    and the best rune counts in full, the other adds a little, and so does every
    further rune that helps."""
    def in_full(numbers: dict, strength: float) -> tuple:
        return (numbers["most"] + numbers["perTier"] * (tier - 1)) * strength, numbers["beside"], strength

    helping = []
    for rune in runes:
        family, _, own = rune.rpartition("_")
        numbers, skills = _RUNE_FAMILIES.get(family, (None, ()))
        if skill_id in skills:
            helping.append(in_full(numbers, _strength(tier, int(own))))
    helping.sort(reverse=True)
    first = sorted(([in_full(_GEAR, gear)] if gear else []) + helping[:1], reverse=True)
    if not first:
        return 0, 0
    beside = [(most, strength) for _, most, strength in first]
    further = [(min(most, _ODDS["moreRunes"]), strength) for _, most, strength in helping[1:]]
    return (
        first[0][0] + sum(_little(most, strength) for most, strength in beside[1:] + further),
        sum(_little(most * _ODDS["lifts"], strength) for most, strength in beside + further),
    )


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


def _value(skill_id: str, hero: dict) -> float:
    """The hero's value for the skill: the average of the attributes that count."""
    counted = _attributes_that_count(skill_id, hero)
    return sum(hero.get(STORY_NAMES[a], 0) for a in counted) / len(counted)


def _together(values: list) -> float:
    """A party's value: the members' average plus a share of the way to the
    strongest (17, 11 and 11 make 13 + 1 = 14). One hero's value is their own."""
    average = sum(values) / len(values)
    return average + _PARTY * (max(values) - average)


def _chance(skill_id: str, level: str, tier: int, value: float, added: float, lifted: float, reputation: dict) -> int:
    """The chance in percent from a value, what item and runes add to it and to the
    least chance (`_help`), and the Legend that counts."""
    chance = (
        _ODDS["level"][level] - _ODDS["tier"] * (tier - 1)
        + min(_ATTRIBUTES["most"], max(_ATTRIBUTES["least"],
                                       _ATTRIBUTES["perPoint"] * (value - _ATTRIBUTES["average"])))
        + added
        + sum(percent * reputation.get(name, 0) for name, percent in SKILLS[skill_id].get("reputation", {}).items())
    )
    return min(_ODDS["most"], max(math.floor(_ODDS["least"] + lifted + 0.5), math.floor(chance + 0.5)))


def _can_try(skill_id: str, hero: dict) -> bool:
    """False for magic a soulless hero tries: they always fail it."""
    return not (SKILLS[skill_id].get("needsSoul") and _empty(hero, "soul"))


def can_act(hero: dict) -> bool:
    """Some Body is left: the hero can lead and take checks in a body adventure
    (ARCHITECTURE.md "When characters die"; soul adventures aren't built)."""
    return not _empty(hero, "body")


def odds(skill_id: str, level: str, tier: int, hero: dict) -> int:
    """The chance to pass, in percent: 0 for magic a soulless hero tries,
    otherwise between the least and the most."""
    return party_odds(skill_id, level, tier, [hero])


def _best_gear(skill_id: str, tier: int, heroes: list) -> float:
    """The best helpful item any of them carries: it counts once."""
    return max(gear_help(skill_id, tier, hero.get("equipment") or ()) for hero in heroes)


def _best_help(skill_id: str, tier: int, heroes: list) -> tuple:
    """Their best item with the runes of the one hero whose runes help most: a
    party doesn't pile up its runes. A soulless hero's runes are silent."""
    gear = _best_gear(skill_id, tier, heroes)
    return max(_help(skill_id, tier, gear, () if _empty(hero, "soul") else hero.get("runes") or ()) for hero in heroes)


def party_odds(skill_id: str, level: str, tier: int, heroes: list) -> int:
    """The chance of the heroes trying together (ARCHITECTURE.md "Who takes
    the check", `party`): their value together, the best item any of them
    carries, the runes of one of them, their Legend together for the skills
    that read it. A soulless member adds nothing to magic; with nobody else it
    fails (0)."""
    able = [hero for hero in heroes if _can_try(skill_id, hero)]
    if not able:
        return 0
    names = SKILLS[skill_id].get("reputation", {})
    reputation = {name: _together([hero.get(name, 0) for hero in able]) for name in names}
    return _chance(skill_id, level, tier, _together([_value(skill_id, hero) for hero in able]),
                   *_best_help(skill_id, tier, heroes), reputation)


def harm(skill_id: str, level: str, tier: int, hero: dict, rng: random.Random, gear: Optional[float] = None) -> dict:
    """The points a failure takes, by attribute: rolled, more in a higher tier,
    less with gear that helps. They hit the skill's own attributes, then others
    of the same group, and stop when the group is empty: the blow that kills
    takes no Soul. A half that was empty before passes the blow on, at half
    strength: a curse that finds no soul tears at the body, a fall in the world
    of the dead at the soul. `gear`: the help of the item that softens it, when
    another member of the party carries it (the hero's own best item otherwise)."""
    of = SKILLS[skill_id].get("harm")
    if not of:
        return {}
    points = (
        rng.randint(*_HARM[of["size"]][level])
        * (1 + _HARM_PER_TIER * (tier - 1))
        * (1 - _GEAR["softens"] * (gear if gear is not None else gear_help(skill_id, tier, hero.get("equipment") or ())))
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


def _result_for(skill_id: str, level: str, tier: int, hero: dict, passed: bool, chance: int, roll: int,
                gear: float, rng: random.Random) -> Result:
    legend = SKILLS[skill_id].get("legend", {}).get("success" if passed else "failure", {})
    if passed:
        return Result(True, chance, legend=dict(legend), roll=roll)
    lost = harm(skill_id, level, tier, hero, rng, gear)
    emptied = {
        group for group, attributes in ATTR_GROUPS.items()
        if lost.keys() & set(attributes)
        and sum(math.floor(hero.get(STORY_NAMES[a], 0)) - lost.get(a, 0) for a in attributes) <= 0
    }
    return Result(False, chance, lost, dict(legend), died="body" in emptied, lost_soul="soul" in emptied, roll=roll)


def take_together(skill_id: str, level: str, tier: int, heroes: list, rng: Optional[random.Random] = None) -> Outcome:
    """One hero, or the party together, tries it: one roll, and after a
    failure each of them gets harm of their own (softened by the best item any
    of them carries); a deed's Legend goes to each. `heroes` have an `id`.
    Drawn fresh from the system's randomness, so nobody can work a roll out
    ahead (`rng`: the tests)."""
    rng = rng or random.SystemRandom()
    chance = party_odds(skill_id, level, tier, heroes)
    roll = rng.randrange(100)
    passed = roll < chance
    gear = _best_gear(skill_id, tier, heroes)
    return Outcome(passed, chance, roll, {
        hero["id"]: _result_for(skill_id, level, tier, hero, passed, chance, roll, gear, rng) for hero in heroes
    })


def take(skill_id: str, level: str, tier: int, hero: dict, rng: Optional[random.Random] = None) -> Result:
    """The hero tries it alone (see take_together)."""
    return take_together(skill_id, level, tier, [{**hero, "id": "hero"}], rng).heroes["hero"]
