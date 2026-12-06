"""The sky of souls (ARCHITECTURE.md): what one player's star map holds. A memory:
nothing in the game reads it to decide anything.

Life stars: every hero has one near their birth sign, for good. Grey while the hero
lives, red when dead, a grey ring once deleted ("gone") - then this record is all that
is left of the hero.

Story stars and openings: every region shows three sets of figures (data/sky.json,
version 2): large, middle and grey. A story takes a star when a hero first lives it,
in the large set of its first genre's region, figure by figure, next to one already
taken; it keeps it for all the player's heroes and shows the last result. When every
star of the large set is taken (any colour), the region opens: the large set shrinks
to middle, the middle to grey, the grey leaves, a new large set comes; after five
openings the sky is the start again. Large and middle stars can still be lived again
(their colour follows the last run); a grey one is frozen - a story lived again then
takes a new star in the large set, its old one stays as it was. `record` is for the end
of a run; until players can start adventures only an admin's test buttons call it
(routes /me/sky/test).

`player_skies`, one document per player (`_id` = address):
  heroes:  {characterId: {birthsign, place, name?, goneAt?}}
  levels:  {region: openings so far}, opened: {region: when it last opened}
  stories: {storyId: {title, region, opening, figure, star, last: {at, heroes: {characterId:
            result}}, heroes: {characterId: {result, at}}, past?: [{region, opening, figure,
            star, last, heroes}]}}
A story's star is `region`, the `opening` at which its set was large (its set's figures:
`set_index(opening)`), `figure` and `star` in that set. `past`: its earlier stars, grey
now (dropped once they leave the sky). `place` counts the sign's "lifePlaces". A living
hero's name and state are read from the character; `name` and `goneAt` are written when
it is deleted. Heroes made before this record existed, and new ones, get their place when
the sky is first looked at (or at the deletion, if that comes first). Stories stored by
the old sky's `figure` and `star` (before openings) are moved on when read (`_upgraded`).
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

CYCLE: int = _DATA["cycle"]
REGION_NAMES: list[str] = [r["group"] for r in _DATA["regions"]]
_SETS: dict[str, list[list[dict]]] = {r["group"]: r["sets"] for r in _DATA["regions"]}

# Birth sign -> how many places for life stars lie near it.
LIFE_PLACES: dict[str, int] = {sign: len(places) for sign, places in _DATA["lifePlaces"].items()}

# How a run can end for a hero: gold (success); silver, back alive without a success - "came
# back" (alive: a failure, or a story left alone) or "ran" (ran away); red (died).
RESULTS = ("success", "alive", "ran", "died")

# Genre -> its region.
_REGION_OF: dict[str, str] = {g["id"]: c["title"] for c in story_genres.CATEGORIES for g in c["genres"]}

# The sky before openings had 22 figures, stored by their number: where each one is now
# (region, figure in its start set), None for the two the centres no longer start with.
_BEFORE_OPENINGS: list[Optional[tuple[str, int]]] = [
    ("Uncharted", 0), None, ("Roads & Ruins", 0), ("Roads & Ruins", 1), ("Roads & Ruins", 2),
    ("Sea, Fire & Ice", 0), ("Sea, Fire & Ice", 1), ("Sea, Fire & Ice", 2),
    ("Guile, Wits & Reward", 0), ("Guile, Wits & Reward", 1), ("Guile, Wits & Reward", 2),
    ("Crown & Song", 0), None, ("Combat & Peril", 0), ("Combat & Peril", 1), ("Combat & Peril", 2),
    ("Magic & the Uncanny", 0), ("Magic & the Uncanny", 1), ("Magic & the Uncanny", 2),
    ("Heart & Blood", 0), ("Heart & Blood", 1), ("Heart & Blood", 2),
]

# So many deleted heroes are remembered, the longest gone are forgotten first.
GONE_KEPT = 60

_CHARACTER_FIELDS = {"_id": 0, "id": 1, "firstName": 1, "lastName": 1, "birthsign": 1, "vitalStatus": 1, "slotNumber": 1}


def set_index(opening: int) -> int:
    """Which of a region's five sets is large at this opening (the cycle starts again after five)."""
    return (-opening) % CYCLE


def size_of(level: int, opening: int) -> int:
    """How a star taken at `opening` shows at the region's `level`: 0 large, 1 middle, 2 grey, 3+ gone."""
    return level - opening


def is_active(level: int, opening: int) -> bool:
    """Large or middle: it can be tapped and lived again. Grey and gone are frozen."""
    return 0 <= level - opening <= 1


def figures_at(region: str, opening: int) -> list[dict]:
    return _SETS[region][set_index(opening)]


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


def _taken(stories: dict, region: str, opening: int) -> dict[int, set[int]]:
    """Figure -> its stars that stories hold now, in one region's set of one opening."""
    taken: dict[int, set[int]] = defaultdict(set)
    for s in stories.values():
        if s.get("region") == region and s.get("opening") == opening:
            taken[s["figure"]].add(s["star"])
    return taken


def is_full(stories: dict, region: str, opening: int) -> bool:
    """Every star of that set is taken: the region opens."""
    taken = _taken(stories, region, opening)
    return all(len(taken.get(i, ())) == len(f["stars"]) for i, f in enumerate(figures_at(region, opening)))


def open_full(stories: dict, levels: dict) -> list[str]:
    """Every region whose large set is full opens (again, while full): `levels` changes;
    the regions that opened. A new star that fills a set opens it at once; this catches
    sets filled otherwise (stories moved from the sky before openings)."""
    opened = []
    for region in REGION_NAMES:
        for _ in range(CYCLE * 4):
            level = int(levels.get(region, 0))
            if not is_full(stories, region, level):
                break
            levels[region] = level + 1
            opened.append(region)
    return opened


def free_star(
    stories: dict, levels: dict, genres: Iterable[str], region: Optional[str] = None
) -> Optional[tuple[str, int, int, int]]:
    """The star a new story takes, as (region, opening, figure, star): in the large set of
    `region` (a story lived again keeps its own) or else of its first known genre's region,
    always - openings give every region endless room (a full large set opens first,
    `open_full`). None for a story without a known genre (a story lists 1-5 curated
    genres, so only bad data). In the set's open figure (the first that isn't full) it is
    a free star with a line to one already taken, or the figure's first star if none is."""
    known = [region] if region in _SETS else [_REGION_OF[g] for g in genres if g in _REGION_OF]
    for region in known[:1]:
        opening = int(levels.get(region, 0))
        taken = _taken(stories, region, opening)
        for index, figure in enumerate(figures_at(region, opening)):
            lit = taken.get(index, set())
            if len(lit) == len(figure["stars"]):
                continue
            if not lit:
                return region, opening, index, 0
            beside = {b for line in figure["lines"] for a, b in (line, line[::-1]) if a in lit and b not in lit}
            return region, opening, index, random.choice(sorted(beside))
    return None


def _upgraded(stories: dict, levels: dict) -> tuple[dict, bool, list[str]]:
    """Stories stored before openings (`figure` of the old 22, no `region`) moved to the
    start sets: the same figure and star where the figure is still there, a new star in
    their region otherwise. And true when anything changed, and the regions that opened
    to make room (`levels` raised)."""
    out, changed, opened = {}, False, []
    for story_id, s in stories.items():
        if "region" in s:
            out[story_id] = s
            continue
        changed = True
        where = _BEFORE_OPENINGS[s["figure"]] if 0 <= s.get("figure", -1) < len(_BEFORE_OPENINGS) else None
        if where and s.get("star", 99) < len(figures_at(where[0], 0)[where[1]]["stars"]) \
                and s["star"] not in _taken(out, where[0], 0).get(where[1], set()):
            out[story_id] = {**s, "region": where[0], "opening": 0, "figure": where[1]}
    for story_id, s in stories.items():  # the rest: a new star in the region they were in
        if story_id in out:
            continue
        figure = s.get("figure", -1)
        region = _old_region(figure) if 0 <= figure < len(_BEFORE_OPENINGS) else REGION_NAMES[0]
        opened += open_full(out, levels)  # its region full already: it opens, so there is room
        place = free_star(out, levels, [g for g, r in _REGION_OF.items() if r == region][:1])
        if place is None:
            continue
        out[story_id] = {**s, "region": place[0], "opening": place[1], "figure": place[2], "star": place[3]}
    return out, changed, opened


def _old_region(figure: int) -> str:
    """The region of one of the 22 figures before openings (a centre's second figure,
    which the centre no longer starts with: the region of its sign, the one before it)."""
    return [r for r in _BEFORE_OPENINGS[: figure + 1] if r][-1][0]


async def _read(db, address: str) -> tuple[dict, list[dict], dict, dict]:
    sky = await db.player_skies.find_one({"_id": address}) or {}
    characters = [c async for c in db.characters.find({"address": address}, _CHARACTER_FIELDS)]
    characters.sort(key=lambda c: (c.get("slotNumber") or 0, c["id"]))
    return sky.get("heroes") or {}, characters, sky.get("stories") or {}, sky


def _place(heroes: dict, characters: list[dict]) -> dict:
    """Gives every character without a star its place; the new entries."""
    new = {}
    for character in _missing(heroes, characters):
        sign = character["birthsign"]
        new[character["id"]] = {"birthsign": sign, "place": free_place({**heroes, **new}, sign)}
    return new


@transactional
async def _settle(address: str) -> tuple[dict, list[dict], dict, dict]:
    """New heroes their places, old stories their new stars, full sets opened - written once."""
    db = get_database()
    heroes, characters, stories, doc = await _read(db, address)
    new = _place(heroes, characters)
    levels = dict(doc.get("levels") or {})
    upgraded, changed, opened = _upgraded(stories, levels)
    opened += open_full(upgraded, levels)
    update = {f"heroes.{i}": hero for i, hero in new.items()}
    if changed:
        update["stories"] = upgraded
    if changed or opened:
        update["levels"] = levels
    now = datetime.now(timezone.utc).isoformat()
    update.update({f"opened.{region}": now for region in opened})
    if update:
        await db.player_skies.update_one({"_id": address}, {"$set": update}, upsert=True)
    return {**heroes, **new}, characters, upgraded, {
        **doc, "levels": levels, "opened": {**(doc.get("opened") or {}), **{r: now for r in opened}},
    }


def _unsettled(heroes: dict, characters: list[dict], stories: dict, doc: dict) -> bool:
    """Anything to write before the sky can be shown: a new hero, an old story, a full set."""
    levels = doc.get("levels") or {}
    return bool(_missing(heroes, characters)) or any("region" not in s for s in stories.values()) \
        or any(is_full(stories, r, int(levels.get(r, 0))) for r in REGION_NAMES)


def _star(s: dict) -> dict:
    return {"region": s["region"], "opening": s["opening"], "figure": s["figure"], "star": s["star"]}


async def get_sky(address: str) -> dict:
    """The player's sky: `heroes`, every life star as {id, name, birthsign, place, state},
    state being "alive", "dead" or "gone" (deleted); `levels`: each region's openings so
    far, `opened`: when each last opened; `stories`, every story star as {id, title,
    region, opening, figure, star, last: {characterId: result} of the last run, heroes:
    {characterId: result} of each hero's own last one, past: its earlier stars still in
    the sky (grey), each {region, opening, figure, star, last}}."""
    heroes, characters, stories, doc = await _read(get_database(), address)
    if _unsettled(heroes, characters, stories, doc):
        heroes, characters, stories, doc = await _settle(address)
    levels = {r: int((doc.get("levels") or {}).get(r, 0)) for r in REGION_NAMES}

    def shown(s: dict) -> bool:
        """A star still in the sky (large, middle or grey); none in a region that isn't
        there (renamed: stored skies keep region names - see CLAUDE.md)."""
        return s.get("region") in levels and size_of(levels[s["region"]], s["opening"]) <= 2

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
        "levels": levels,
        "opened": dict(doc.get("opened") or {}),
        "stories": [
            {
                "id": story_id, "title": s["title"], **_star(s),
                "last": s["last"]["heroes"], "heroes": {i: h["result"] for i, h in s["heroes"].items()},
                "past": [{**_star(p), "last": p["last"]["heroes"]} for p in s.get("past") or [] if shown(p)],
            }
            # (its past stars are older than its own: once its star has left, so have they)
            for story_id, s in stories.items() if shown(s)
        ],
    }


@transactional
async def record(
    address: str, story_id: str, title: str, genres: Iterable[str], results: dict[str, str], at: Optional[str] = None
) -> bool:
    """A run of a story has ended, with a result (RESULTS) per hero of the player in it.
    A story whose star is large or middle keeps it (its colour follows the last run); one
    whose star is grey or gone takes a new star in the large set of its region, the old one
    stays as it was. When the new star fills its set, the region opens. A new story goes
    to its first genre's region, never another. False when it has no known genre. `at` is
    when the run ended: an older run told again never overwrites a newer one."""
    db = get_database()
    doc = await db.player_skies.find_one({"_id": address}) or {}
    levels = dict(doc.get("levels") or {})
    stories, _, opened_before = _upgraded(doc.get("stories") or {}, levels)
    now = datetime.now(timezone.utc).isoformat()
    at = at or now
    opened_before += open_full(stories, levels)  # a set filled another way opens before anything is placed
    story = stories.get(story_id)
    past, region = [], None
    if story is not None and not is_active(int(levels.get(story["region"], 0)), story["opening"]):
        region = story["region"]  # lived again: a new star, in the same region
        past = [p for p in story.get("past") or [] if size_of(int(levels.get(p["region"], 0)), p["opening"]) <= 2]
        if size_of(int(levels.get(story["region"], 0)), story["opening"]) <= 2:  # still in the sky, grey
            past.append({**_star(story), "last": story["last"], "heroes": story["heroes"]})
        story = None
    opened = None
    if story is None:
        place = free_star(stories, levels, genres, region)
        if place is None:
            return False
        region, opening, figure, star = place
        story = {"title": title, "region": region, "opening": opening, "figure": figure, "star": star,
                 "last": {"at": "", "heroes": {}}, "heroes": {}}
        if past:
            story["past"] = past
        stories[story_id] = story
        if opening == int(levels.get(region, 0)) and is_full(stories, region, opening):
            levels[region] = opening + 1
            opened = region
    if story["last"]["at"] <= at:
        story["last"] = {"at": at, "heroes": dict(results)}
    for hero_id, result in results.items():
        if story["heroes"].get(hero_id, {"at": ""})["at"] <= at:
            story["heroes"][hero_id] = {"result": result, "at": at}
    update = {"stories": stories, "levels": levels}
    for region in opened_before + ([opened] if opened else []):
        update[f"opened.{region}"] = now
    await db.player_skies.update_one({"_id": address}, {"$set": update}, upsert=True)
    return True


# ── An admin's made-up outcomes (the buttons below a hero's star map) ──────

TEST_PREFIX = "test-"


async def forget_tests(address: str) -> None:
    """The test stories go. With no other story left, the regions are back at the start
    too (only tests opened them)."""
    db = get_database()
    doc = await db.player_skies.find_one({"_id": address}) or {}
    stories = doc.get("stories") or {}
    tests = {f"stories.{i}": "" for i in stories if i.startswith(TEST_PREFIX)}
    if not tests:
        return
    if all(i.startswith(TEST_PREFIX) for i in stories):
        tests.update({"levels": "", "opened": ""})
    await db.player_skies.update_one({"_id": address}, {"$unset": tests})


async def fill_tests(address: str, character_id: str, genre: str) -> int:
    """Admins: test stories with random results take every free star of the large set of
    a genre's region, so it opens. How many were added."""
    doc = await get_database().player_skies.find_one({"_id": address}) or {}
    region = _REGION_OF[genre]
    opening = int((doc.get("levels") or {}).get(region, 0))
    added = 0
    while added < 60:
        doc = await get_database().player_skies.find_one({"_id": address}) or {}
        if int((doc.get("levels") or {}).get(region, 0)) != opening:
            break
        stamp = datetime.now(timezone.utc).strftime("%H%M%S%f")
        story_id = f"{TEST_PREFIX}fill-{stamp}-{added}"
        title = f"Test {region} {opening + 1}.{added + 1}"
        if not await record(address, story_id, title, [genre], {character_id: random.choice(RESULTS)}):
            break
        added += 1
    return added


async def remember(db, address: str, character: dict) -> None:
    """A hero is being deleted (players.delete_character, inside its transaction):
    the life star stays, with the name."""
    heroes, characters, _, _ = await _read(db, address)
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
