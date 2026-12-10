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
(their colour follows the last run). A star whose set turns grey is deleted (decided
2026-12-11: the grey figures are drawn without anyone's stars), so a story lived again
after that takes a new star in the large set, like a new one. `record` is for the end
of a run; until players can start adventures only an admin's test buttons call it
(routes /me/sky/test).

`player_skies`, one document per player (`_id` = address):
  heroes:  {characterId: {birthsign, place, name?, goneAt?}}
  levels:  {region: openings so far}, opened: {region: when it last opened}
  stories: {storyId: {title, region, opening, figure, star, last: {at, heroes: {characterId:
            result}}, heroes: {characterId: {result, at}}}}
  hadReal: true once a deleted star was no test's (see `forget_tests`)
  filled:  {"region:opening:figure": {at, refilledAt?, test?, keyFull?}}: the constellations that
           were all gold on the sky of all heroes - each earned the player one gift (backend/gifts.py),
           none with keyFull (a key account already holding its gifts, gifts.has_room), and never
           earns another; deleted with the figure's set when it turns grey (its key never
           comes back: `opening` only goes up)
  freeStars: {storyId: when}: the free stories (`$meta_access` free) that had a star - a free
           story gives a player one star ever (decided 2026-12-11)
A story's star is `region`, the `opening` at which its set was large (its set's figures:
`set_index(opening)`), `figure` and `star` in that set. `place` counts the sign's "lifePlaces". A living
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

from backend import gifts, story_genres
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
    """Large or middle: it can be tapped and lived again. A star of any other set is deleted."""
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


def free_star(stories: dict, levels: dict, genres: Iterable[str]) -> Optional[tuple[str, int, int, int]]:
    """The star a new story takes, as (region, opening, figure, star): in the large set of
    its first known genre's region,
    always - openings give every region endless room (a full large set opens first,
    `open_full`). None for a story without a known genre (a story lists 1-5 curated
    genres, so only bad data). In the set's open figure (the first that isn't full) it is
    a free star with a line to one already taken, or the figure's first star if none is."""
    known = [_REGION_OF[g] for g in genres if g in _REGION_OF]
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


def _prune(stories: dict, levels: dict) -> tuple[dict, bool, bool]:
    """The stories whose star is still large or middle (grey ones go, and the `past`
    stars stored before they did); true when anything was dropped, and true when a
    story that was no test's was. A region that isn't there (renamed) is left alone."""
    kept, changed, real = {}, False, False
    for story_id, s in stories.items():
        if s.get("region") in REGION_NAMES and not is_active(int(levels.get(s["region"], 0)), s["opening"]):
            changed, real = True, real or not story_id.startswith(TEST_PREFIX)
            continue
        changed = changed or "past" in s
        kept[story_id] = {k: v for k, v in s.items() if k != "past"}
    return kept, changed, real


def figure_key(region: str, opening: int, figure: int) -> str:
    """A constellation: one figure of one region's set at one opening (ARCHITECTURE.md "Gifts")."""
    return f"{region}:{opening}:{figure}"


def _split_key(key: str) -> tuple[str, int, int]:
    region, opening, figure = key.rsplit(":", 2)
    return region, int(opening), int(figure)


def _is_gold(story: dict, heroes: dict) -> bool:
    """Gold on the sky of all heroes, as the map draws it (`storyState` in app/lib/sky.ts):
    the last run a success, nobody died, and a hero of it still there (not deleted)."""
    results = story.get("last", {}).get("heroes") or {}
    if not any("goneAt" not in (heroes.get(i) or {}) for i in results):
        return False
    return "died" not in results.values() and "success" in results.values()


def _figure_stories(stories: dict, region: str, opening: int, figure: int) -> dict:
    return {i: s for i, s in stories.items()
            if s.get("region") == region and s.get("opening") == opening and s.get("figure") == figure}


def _figure_gold(stories: dict, heroes: dict, region: str, opening: int, figure: int) -> bool:
    """Every star of the figure holds a story, and every one of them is gold."""
    held = _figure_stories(stories, region, opening, figure)
    stars = len(figures_at(region, opening)[figure]["stars"])
    return len({s["star"] for s in held.values()}) == stars and all(_is_gold(s, heroes) for s in held.values())


def _prune_filled(filled: dict, levels: dict) -> tuple[dict, bool]:
    """The markers of constellations still large or middle; true when one was dropped. A
    region that isn't there (renamed) is left alone, as in `_prune`."""
    kept = {}
    for key, marker in filled.items():
        region, opening, _ = _split_key(key)
        if region in REGION_NAMES and not is_active(int(levels.get(region, 0)), opening):
            continue
        kept[key] = marker
    return kept, len(kept) != len(filled)


async def _access(db, story_id: str) -> Optional[str]:
    """How players get runs of a live story (`$meta_access`, read each time: a free story may
    become trial or paid, never back): "free", "trial" or "paid" (none given counts as paid,
    as `adventures._story_access`); None for a story that isn't live (tests, quests)."""
    if story_id.startswith(TEST_PREFIX):
        return None
    live = await db.twine_live.find_one({"_id": story_id}, {"metadata.meta_access": 1})
    if live is None:
        return None
    value = (live.get("metadata") or {}).get("meta_access")
    return value if value in ("free", "trial", "paid") else "paid"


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
    upgraded, pruned, real = _prune(upgraded, levels)
    filled, filled_pruned = _prune_filled(doc.get("filled") or {}, levels)
    update = {f"heroes.{i}": hero for i, hero in new.items()}
    if real:
        update["hadReal"] = True
    if changed or pruned:
        update["stories"] = upgraded
    if filled_pruned:
        update["filled"] = filled
    if changed or opened:
        update["levels"] = levels
    now = datetime.now(timezone.utc).isoformat()
    update.update({f"opened.{region}": now for region in opened})
    if update:
        await db.player_skies.update_one({"_id": address}, {"$set": update}, upsert=True)
    return {**heroes, **new}, characters, upgraded, {
        **doc, "levels": levels, "opened": {**(doc.get("opened") or {}), **{r: now for r in opened}}, "filled": filled,
    }


def _unsettled(heroes: dict, characters: list[dict], stories: dict, doc: dict) -> bool:
    """Anything to write before the sky can be shown: a new hero, an old story, a full set,
    a star or a constellation's marker to delete."""
    levels = doc.get("levels") or {}
    return bool(_missing(heroes, characters)) or any("region" not in s for s in stories.values()) \
        or any(is_full(stories, r, int(levels.get(r, 0))) for r in REGION_NAMES) or _prune(stories, levels)[1] \
        or _prune_filled(doc.get("filled") or {}, levels)[1]


def _star(s: dict) -> dict:
    return {"region": s["region"], "opening": s["opening"], "figure": s["figure"], "star": s["star"]}


async def get_sky(address: str) -> dict:
    """The player's sky: `heroes`, every life star as {id, name, birthsign, place, state},
    state being "alive", "dead" or "gone" (deleted); `levels`: each region's openings so
    far, `opened`: when each last opened; `stories`, every story star as {id, title,
    region, opening, figure, star, last: {characterId: result} of the last run, heroes:
    {characterId: result} of each hero's own last one}; `filled`, the constellations that
    earned a gift as {region, opening, figure, at, refilledAt, keyFull} (the map's popups;
    keyFull: none, the key account held its gifts already)."""
    heroes, characters, stories, doc = await _read(get_database(), address)
    if _unsettled(heroes, characters, stories, doc):
        heroes, characters, stories, doc = await _settle(address)
    levels = {r: int((doc.get("levels") or {}).get(r, 0)) for r in REGION_NAMES}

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
            }
            # None in a region that isn't there (renamed: stored skies keep region names - see CLAUDE.md).
            for story_id, s in stories.items() if s.get("region") in levels
        ],
        "filled": [
            {"region": region, "opening": opening, "figure": figure,
             "at": marker.get("at"), "refilledAt": marker.get("refilledAt"), "keyFull": bool(marker.get("keyFull"))}
            for key, marker in (doc.get("filled") or {}).items()
            for region, opening, figure in [_split_key(key)] if region in levels
        ],
    }


@transactional
async def record(
    address: str, story_id: str, title: str, genres: Iterable[str], results: dict[str, str], at: Optional[str] = None,
    access: Optional[str] = None,
) -> bool:
    """A run of a story has ended, with a result (RESULTS) per hero of the player in it.
    A story with a star keeps it (its colour follows the last run); any other takes one in
    the large set of its first genre's region, never another. When that fills the set, the
    region opens and the stars that turn grey are deleted. False when it has no known genre, or
    is a free story whose one star for this player is gone (`freeStars`). `at` is
    when the run ended: an older run told again never overwrites a newer one.

    Gifts (ARCHITECTURE.md "Gifts of the sky"): when the story's figure is all gold now and
    has no marker in `filled`, it gets one and the player a gift (gifts.add, in this same
    transaction); gold again after it was lost only marks `refilledAt` - no new gift.

    `access` stands in for the live story's (the Stories tab's try runs, whose made-up
    stories aren't live); otherwise it is read from `twine_live`."""
    db = get_database()
    doc = await db.player_skies.find_one({"_id": address}) or {}
    access = access or await _access(db, story_id)
    free_stars = dict(doc.get("freeStars") or {})
    levels = dict(doc.get("levels") or {})
    stories, _, opened_before = _upgraded(doc.get("stories") or {}, levels)
    now = datetime.now(timezone.utc).isoformat()
    at = at or now
    opened_before += open_full(stories, levels)  # a set filled another way opens before anything is placed
    stories, _, real = _prune(stories, levels)
    heroes = doc.get("heroes") or {}
    story = stories.get(story_id)
    opened = None
    if story is None:
        if access == "free" and story_id in free_stars:
            return False  # a free story's one star was this player's already
        place = free_star(stories, levels, genres)
        if place is None:
            return False
        region, opening, figure, star = place
        story = {"title": title, "region": region, "opening": opening, "figure": figure, "star": star,
                 "last": {"at": "", "heroes": {}}, "heroes": {}}
        stories[story_id] = story
        if access == "free":
            free_stars[story_id] = at
        if opening == int(levels.get(region, 0)) and is_full(stories, region, opening):
            levels[region] = opening + 1
            opened = region
    if access in ("trial", "paid"):
        free_stars.pop(story_id, None)  # switched from free: a new star after grey, like any paid one
    where = (story["region"], story["opening"], story["figure"])
    was_gold = _figure_gold(stories, heroes, *where)
    if story["last"]["at"] <= at:
        story["last"] = {"at": at, "heroes": dict(results)}
    for hero_id, result in results.items():
        if story["heroes"].get(hero_id, {"at": ""})["at"] <= at:
            story["heroes"][hero_id] = {"result": result, "at": at}
    filled = dict(doc.get("filled") or {})
    key = figure_key(*where)
    new_gift = False
    if _figure_gold(stories, heroes, *where):
        if key not in filled:
            test = any(i.startswith(TEST_PREFIX) for i in _figure_stories(stories, *where))
            # A key account already holding its gifts earns none for it, ever (gifts.has_room).
            new_gift = await gifts.has_room(address)
            filled[key] = {"at": now, **({"test": True} if test else {}), **({} if new_gift else {"keyFull": True})}
        elif not was_gold:
            filled[key] = {**filled[key], "refilledAt": now}
    stories, _, now_grey = _prune(stories, levels)
    filled, _ = _prune_filled(filled, levels)
    update = {"stories": stories, "levels": levels, "filled": filled}
    if free_stars != (doc.get("freeStars") or {}):
        update["freeStars"] = free_stars
    if real or now_grey:
        update["hadReal"] = True
    for region in opened_before + ([opened] if opened else []):
        update[f"opened.{region}"] = now
    await db.player_skies.update_one({"_id": address}, {"$set": update}, upsert=True)
    if new_gift and key in filled:
        await gifts.add(address, key, *where, test=bool(filled[key].get("test")))
    return True


# ── An admin's made-up outcomes (the buttons below a hero's star map) ──────

TEST_PREFIX = "test-"


async def forget_tests(address: str) -> None:
    """The test stories go. With no other story left, or deleted before (`hadReal`), the
    regions are back at the start too (only tests opened them). So do the constellations test
    stories helped to fill, with their gifts."""
    db = get_database()
    await gifts.forget_tests(address)  # also those whose test stars turned grey and went
    doc = await db.player_skies.find_one({"_id": address}) or {}
    stories = doc.get("stories") or {}
    tests = {f"stories.{i}": "" for i in stories if i.startswith(TEST_PREFIX)}
    tests.update({f"filled.{k}": "" for k, m in (doc.get("filled") or {}).items() if m.get("test")})
    tests.update({f"freeStars.{i}": "" for i in doc.get("freeStars") or {} if i.startswith(TEST_PREFIX)})
    if not tests:
        return
    if not doc.get("hadReal") and all(i.startswith(TEST_PREFIX) for i in stories):
        tests.update({"levels": "", "opened": ""})
    await db.player_skies.update_one({"_id": address}, {"$unset": tests})


async def forget_test_runs(address: str) -> None:
    """Every test run of a player goes (the admins' Clear tests, scripts/reset_try_runs.py):
    the sky's test stories, their constellations and gifts (`forget_tests`), and on every hero
    the weeks used, the test run dots and the test stories' endings - only test runs write
    `weeksUsed` and `recentRuns` so far."""
    await forget_tests(address)
    characters = get_database().characters
    async for doc in characters.find({"address": address}, {"id": 1, "weeksUsed": 1, "recentRuns": 1, "storyEndings": 1}):
        runs = [run for run in doc.get("recentRuns") or [] if not run.get("test")]
        tests = {f"storyEndings.{k}": "" for k in doc.get("storyEndings") or {} if k.startswith(TEST_PREFIX)}
        if doc.get("weeksUsed") or runs != (doc.get("recentRuns") or []) or tests:
            update: dict = {"$set": {"weeksUsed": 0, "recentRuns": runs}}
            if tests:
                update["$unset"] = tests
            await characters.update_one({"address": address, "id": doc["id"]}, update)


async def fill_tests(address: str, character_id: str, genre: str, result: Optional[str] = None) -> int:
    """Admins: test stories take every free star of the large set of a genre's region, so it
    opens - all with `result`, or a random one each. How many were added."""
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
        if not await record(address, story_id, title, [genre], {character_id: result or random.choice(RESULTS)}):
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
