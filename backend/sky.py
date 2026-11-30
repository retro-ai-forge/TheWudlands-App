"""The sky of souls (ARCHITECTURE.md): what one player's star map holds. A memory:
nothing in the game reads it to decide anything.

Life stars: every hero has one near their birth sign, for good. Silver while the
hero lives, red when dead, grey once deleted - then this record is all that is left
of the hero.

Story stars: a story takes a star when a hero first lives it, next to one already
taken in its region, and keeps it for all the player's heroes. It shows the last
result, whatever came before. `record` is for the end of a run; until players can
start adventures only an admin's test buttons call it (routes /me/sky/test).

`player_skies`, one document per player (`_id` = address):
  heroes:  {characterId: {birthsign, place, name?, goneAt?}}
  stories: {storyId: {title, figure, star, last: {at, heroes: {characterId: result}},
            heroes: {characterId: {result, at}}}}
`place` counts the sign's "lifePlaces" in data/sky.json, `figure` and `star` its
figures and their stars. A living hero's name and state are read from the character;
`name` and `goneAt` are written when it is deleted. Heroes made before this record
existed, and new ones, get their place when the sky is first looked at (or at the
deletion, if that comes first).
"""

import json
import random
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional

from backend import story_genres
from backend.character import is_alive
from backend.db import get_database, transactional

_DATA = json.loads((Path(__file__).resolve().parent / "data" / "sky.json").read_text(encoding="utf-8"))

# Birth sign -> how many places for life stars lie near it.
LIFE_PLACES: dict[str, int] = {
    f["birthsign"]: len(f["lifePlaces"]) for f in _DATA["figures"] if "birthsign" in f
}

# How a run can end for a hero: gold, silver (back alive without a success), red.
RESULTS = ("success", "alive", "died")

# Genre -> its region, and every region's figures in the order they open.
_REGION_OF: dict[str, str] = {g["id"]: c["title"] for c in story_genres.CATEGORIES for g in c["genres"]}
_FIGURES_OF: dict[str, list[int]] = {
    r["group"]: [i for i, f in enumerate(_DATA["figures"]) if f["region"] == r["group"]] for r in _DATA["regions"]
}

# So many deleted heroes are remembered, the longest gone are forgotten first.
GONE_KEPT = 60

_CHARACTER_FIELDS = {"_id": 0, "id": 1, "firstName": 1, "lastName": 1, "birthsign": 1, "vitalStatus": 1, "slotNumber": 1}


def _name(character: dict) -> str:
    return f"{character.get('firstName') or ''} {character.get('lastName') or ''}".strip()


def free_place(heroes: dict, birthsign: str) -> int:
    """The first free place near a sign. With none free a place is shared, with
    heroes long gone rather than with the living."""
    living: dict[int, int] = defaultdict(int)
    total: dict[int, int] = defaultdict(int)
    for hero in heroes.values():
        if hero["birthsign"] == birthsign:
            total[hero["place"]] += 1
            living[hero["place"]] += "goneAt" not in hero
    return min(range(LIFE_PLACES[birthsign]), key=lambda p: (total[p] > 0, living[p], total[p], p))


def _missing(heroes: dict, characters: list[dict]) -> list[dict]:
    """Characters without a star yet (an unknown birth sign gets none)."""
    return [c for c in characters if c["id"] not in heroes and c.get("birthsign") in LIFE_PLACES]


def free_star(stories: dict, genres: Iterable[str]) -> Optional[tuple[int, int]]:
    """The star a new story takes, as (figure, star): in the region of its first genre,
    with that one full the next genre's, then any; None when the whole sky is full.
    In the region's open figure (the first that isn't full) it is a free star with a
    line to one already taken, or the figure's first star if none is."""
    regions = dict.fromkeys([_REGION_OF[g] for g in genres if g in _REGION_OF] + list(_FIGURES_OF))
    for region in regions:
        for index in _FIGURES_OF[region]:
            figure = _DATA["figures"][index]
            taken = {s["star"] for s in stories.values() if s["figure"] == index}
            if len(taken) == len(figure["stars"]):
                continue
            if not taken:
                return index, 0
            beside = {b for line in figure["lines"] for a, b in (line, line[::-1]) if a in taken and b not in taken}
            return index, random.choice(sorted(beside))
    return None


async def _read(db, address: str) -> tuple[dict, list[dict], dict]:
    sky = await db.player_skies.find_one({"_id": address}) or {}
    characters = [c async for c in db.characters.find({"address": address}, _CHARACTER_FIELDS)]
    characters.sort(key=lambda c: (c.get("slotNumber") or 0, c["id"]))
    return sky.get("heroes") or {}, characters, sky.get("stories") or {}


def _place(heroes: dict, characters: list[dict]) -> dict:
    """Gives every character without a star its place; the new entries."""
    new = {}
    for character in _missing(heroes, characters):
        sign = character["birthsign"]
        new[character["id"]] = {"birthsign": sign, "place": free_place({**heroes, **new}, sign)}
    return new


@transactional
async def _settle(address: str) -> tuple[dict, list[dict], dict]:
    db = get_database()
    heroes, characters, stories = await _read(db, address)
    new = _place(heroes, characters)
    if new:
        await db.player_skies.update_one(
            {"_id": address}, {"$set": {f"heroes.{i}": hero for i, hero in new.items()}}, upsert=True
        )
    return {**heroes, **new}, characters, stories


async def get_sky(address: str) -> dict:
    """The player's sky: `heroes`, every life star as {id, name, birthsign, place,
    state}, state being "alive", "dead" or "gone" (deleted); `stories`, every story
    star as {id, title, figure, star, last: {characterId: result} of the last run,
    heroes: {characterId: result} of each hero's own last one}."""
    heroes, characters, stories = await _read(get_database(), address)
    if _missing(heroes, characters):
        heroes, characters, stories = await _settle(address)
    there = {c["id"]: c for c in characters}
    stars = []
    for hero_id, hero in heroes.items():
        character = there.get(hero_id)
        if character is not None:
            name, state = _name(character), "alive" if is_alive(character.get("vitalStatus")) else "dead"
        elif "goneAt" in hero:
            name, state = hero.get("name", ""), "gone"
        else:
            continue  # gone without a word (a cleaned-up test, a hand edit)
        stars.append({"id": hero_id, "name": name, "birthsign": hero["birthsign"], "place": hero["place"], "state": state})
    return {
        "heroes": stars,
        "stories": [
            {
                "id": story_id, "title": s["title"], "figure": s["figure"], "star": s["star"],
                "last": s["last"]["heroes"], "heroes": {i: h["result"] for i, h in s["heroes"].items()},
            }
            for story_id, s in stories.items()
        ],
    }


@transactional
async def record(
    address: str, story_id: str, title: str, genres: Iterable[str], results: dict[str, str], at: Optional[str] = None
) -> bool:
    """A run of a story has ended, with a result (RESULTS) per hero of the player in it.
    False when the story has no star and the sky is full. `at` is when the run ended: an
    older run told again never overwrites a newer one."""
    db = get_database()
    stories = (await db.player_skies.find_one({"_id": address}) or {}).get("stories") or {}
    at = at or datetime.now(timezone.utc).isoformat()
    story = stories.get(story_id)
    if story is None:
        place = free_star(stories, genres)
        if place is None:
            return False
        story = {"title": title, "figure": place[0], "star": place[1], "last": {"at": "", "heroes": {}}, "heroes": {}}
    if story["last"]["at"] <= at:
        story["last"] = {"at": at, "heroes": dict(results)}
    for hero_id, result in results.items():
        if story["heroes"].get(hero_id, {"at": ""})["at"] <= at:
            story["heroes"][hero_id] = {"result": result, "at": at}
    await db.player_skies.update_one({"_id": address}, {"$set": {f"stories.{story_id}": story}}, upsert=True)
    return True


# ── An admin's made-up outcomes (the buttons below a hero's star map) ──────

TEST_PREFIX = "test-"


async def forget_tests(address: str) -> None:
    db = get_database()
    stories = (await db.player_skies.find_one({"_id": address}) or {}).get("stories") or {}
    tests = {f"stories.{i}": "" for i in stories if i.startswith(TEST_PREFIX)}
    if tests:
        await db.player_skies.update_one({"_id": address}, {"$unset": tests})


async def remember(db, address: str, character: dict) -> None:
    """A hero is being deleted (players.delete_character, inside its transaction):
    the life star stays, with the name."""
    heroes, characters, _ = await _read(db, address)
    heroes = {**heroes, **_place(heroes, characters)}
    if character["id"] not in heroes:
        return
    heroes[character["id"]] = {
        **heroes[character["id"]], "name": _name(character), "goneAt": datetime.now(timezone.utc).isoformat(),
    }
    gone = sorted((h["goneAt"], i) for i, h in heroes.items() if "goneAt" in h)
    for _, hero_id in gone[:-GONE_KEPT]:
        del heroes[hero_id]
    await db.player_skies.update_one({"_id": address}, {"$set": {"heroes": heroes}}, upsert=True)
