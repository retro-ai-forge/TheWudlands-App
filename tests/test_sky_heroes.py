"""
The star map's record (backend/sky.py). Life stars: every hero has one near their
birth sign, keeps its place, and leaves it behind, grey and with the name, when
deleted. Story stars: next to a lit one, the last result wins.

The flows use the real database (MONGODB_URI).
"""

import asyncio
import random

import pytest
from fastapi import HTTPException

from backend import auth_routes, roles, sky, story_genres
from backend.character import Character
from backend.db import get_database
from backend.players import add_character, delete_character, get_or_create_player

ADDRESS = "5TestSkyHeroes"
COLLECTIONS = ("characters", "player_characters", "player_vaults", "character_homes", "character_camp",
               "character_blueprints", "soul_slots", "active_players")
SIGN = "hearthfinder_sigil"


# ── Places ──────────────────────────────────────────────────────────────────

def hero(place, sign=SIGN, gone=False):
    return {"birthsign": sign, "place": place, **({"goneAt": "2026-12-01"} if gone else {})}


def test_there_is_a_place_for_every_soul_slot():
    from backend.soul_slots import SOUL_SLOTS

    assert len(sky.LIFE_PLACES) == 8
    assert min(sky.LIFE_PLACES.values()) >= len(SOUL_SLOTS)


def test_the_first_free_place_near_the_sign():
    assert sky.free_place({}, SIGN) == 0
    assert sky.free_place({"a": hero(0), "b": hero(2)}, SIGN) == 1
    # Another sign's heroes are somewhere else.
    assert sky.free_place({"a": hero(0, "legend_crest")}, SIGN) == 0


def test_a_shared_place_is_a_gone_heros_not_a_living_ones():
    full = {str(i): hero(i, gone=i == 7) for i in range(sky.LIFE_PLACES[SIGN])}
    assert sky.free_place(full, SIGN) == 7
    # Shared again only after the others are: place 3's heroes are gone too, and fewer.
    assert sky.free_place({**full, "x": hero(7, gone=True), "3": hero(3, gone=True)}, SIGN) == 3


# ── Story stars ─────────────────────────────────────────────────────────────

FIGURES = sky._DATA["figures"]
ALL_GENRES = sorted(story_genres.GENRE_IDS)


def test_every_genre_has_a_region():
    assert set(sky._REGION_OF) == story_genres.GENRE_IDS
    assert set(sky._REGION_OF.values()) == set(sky._FIGURES_OF)


def test_a_story_takes_the_first_star_of_its_first_genres_birth_sign():
    for genre in ALL_GENRES:
        figure, star = sky.free_star({}, [genre, "combat"])
        assert FIGURES[figure]["region"] == sky._REGION_OF[genre]
        assert "birthsign" in FIGURES[figure] and star == 0


def test_every_next_star_lies_beside_a_lit_one_until_the_sky_is_full():
    rolls = random.Random(7)
    total = sum(len(f["stars"]) for f in FIGURES)
    for _ in range(30):
        stories: dict = {}
        for n in range(total):
            genre = rolls.choice(ALL_GENRES)
            figure, star = sky.free_star(stories, [genre])
            lit = {s["star"] for s in stories.values() if s["figure"] == figure}
            assert star not in lit
            if lit:
                assert any({star, other} == set(line) for other in lit for line in FIGURES[figure]["lines"])
            else:
                assert star == 0
            region = FIGURES[figure]["region"]
            # Earlier figures of the region are full before a later one opens.
            for earlier in sky._FIGURES_OF[region][: sky._FIGURES_OF[region].index(figure)]:
                assert sum(s["figure"] == earlier for s in stories.values()) == len(FIGURES[earlier]["stars"])
            stories[str(n)] = {"figure": figure, "star": star}
        assert sky.free_star(stories, ["combat"]) is None


def test_a_full_region_hands_on_to_the_next_genres_region():
    full = {str((f, s)): {"figure": f, "star": s} for f in sky._FIGURES_OF["Heart & Blood"] for s in range(len(FIGURES[f]["stars"]))}
    figure, _ = sky.free_star(full, ["love", "dungeon"])
    assert FIGURES[figure]["region"] == "Roads & Ruins"


# ── The record ──────────────────────────────────────────────────────────────

async def _purge(db):
    for name in COLLECTIONS:
        await db[name].delete_many({"address": ADDRESS})
    await db.player_skies.delete_one({"_id": ADDRESS})


async def _hero(first, sign=SIGN):
    taken = {c["slotNumber"] async for c in get_database().characters.find({"address": ADDRESS}, {"slotNumber": 1})}
    slot = min(set(range(1, 11)) - taken)
    player = await add_character(
        ADDRESS, Character(first_name=first, last_name="Test", birthsign=sign, slot_number=slot)
    )
    return next(c["id"] for c in player.characters if c["firstName"] == first)


@pytest.fixture
async def db(warm_pool):
    await _purge(warm_pool)
    await get_or_create_player(ADDRESS)
    try:
        yield warm_pool
    finally:
        await _purge(warm_pool)


async def _stars():
    return {s["name"].split()[0]: s for s in (await sky.get_sky(ADDRESS))["heroes"]}


async def test_heroes_get_their_stars_when_the_sky_is_looked_at_and_keep_them(db):
    assert (await sky.get_sky(ADDRESS))["heroes"] == []
    assert await db.player_skies.find_one({"_id": ADDRESS}) is None  # nothing to write

    await _hero("Elara")
    await _hero("Grim")
    stars = await _stars()
    assert {n: (s["place"], s["state"], s["birthsign"]) for n, s in stars.items()} == {
        "Elara": (0, "alive", SIGN), "Grim": (1, "alive", SIGN),
    }
    await _hero("Tamsin")
    later = await _stars()
    assert later["Elara"] == stars["Elara"] and later["Grim"] == stars["Grim"] and later["Tamsin"]["place"] == 2


async def test_a_dead_hero_shows_as_dead_and_a_deleted_one_stays_with_the_name(db):
    elara, grim = await _hero("Elara"), await _hero("Grim", "legend_crest")
    await db.characters.update_one({"address": ADDRESS, "id": grim}, {"$set": {"vitalStatus": ["dead", "soulless"]}})
    assert {n: s["state"] for n, s in (await _stars()).items()} == {"Elara": "alive", "Grim": "dead"}

    await delete_character(ADDRESS, elara)
    stars = await _stars()
    assert stars["Elara"] == {"id": elara, "name": "Elara Test", "birthsign": SIGN, "place": 0, "state": "gone"}
    # A new hero under the same sign takes the next place, not the old star.
    await _hero("Nessa")
    assert (await _stars())["Nessa"]["place"] == 1


async def test_a_hero_deleted_before_anyone_looked_is_remembered_too(db):
    first, second = await _hero("Elara"), await _hero("Grim")
    await delete_character(ADDRESS, second)
    stars = await _stars()
    assert (stars["Grim"]["state"], stars["Grim"]["place"]) == ("gone", 1)
    assert (stars["Elara"]["state"], stars["Elara"]["place"]) == ("alive", 0)
    assert first == stars["Elara"]["id"]


async def test_a_hero_without_a_known_sign_has_no_star_and_can_be_deleted(db):
    odd = await _hero("Odd", "")
    assert (await sky.get_sky(ADDRESS))["heroes"] == []
    await delete_character(ADDRESS, odd)
    assert (await sky.get_sky(ADDRESS))["heroes"] == []


async def test_only_so_many_deleted_heroes_are_remembered(db):
    old = {f"old{i:03}": {"birthsign": SIGN, "place": i % 10, "name": f"Old{i:03} Test", "goneAt": f"2026-01-01T00:{i:02}"}
           for i in range(sky.GONE_KEPT)}
    await db.player_skies.update_one({"_id": ADDRESS}, {"$set": {"heroes": old}}, upsert=True)
    await delete_character(ADDRESS, await _hero("Elara"))
    stars = await _stars()
    assert len(stars) == sky.GONE_KEPT and "Elara" in stars and "Old000" not in stars and "Old001" in stars


async def test_two_looks_at_once_give_one_place_each(db):
    await _hero("Elara")
    await _hero("Grim")
    looks = await asyncio.gather(*(sky.get_sky(ADDRESS) for _ in range(5)))
    assert all(sorted(s["place"] for s in look["heroes"]) == [0, 1] for look in looks)
    stored = (await db.player_skies.find_one({"_id": ADDRESS}))["heroes"]
    assert sorted(h["place"] for h in stored.values()) == [0, 1]


async def _stories():
    return {s["id"]: s for s in (await sky.get_sky(ADDRESS))["stories"]}


async def test_the_last_result_counts_for_all_and_for_each_hero(db):
    elara, grim = await _hero("Elara"), await _hero("Grim")
    assert await sky.record(ADDRESS, "s1", "The Wanderer", ["travel"], {elara: "success", grim: "died"}, "2026-12-01T10:00")
    story = (await _stories())["s1"]
    assert story["title"] == "The Wanderer" and story["last"] == story["heroes"] == {elara: "success", grim: "died"}

    await sky.record(ADDRESS, "s1", "The Wanderer", ["travel"], {elara: "alive"}, "2026-12-02T10:00")
    later = (await _stories())["s1"]
    assert (later["figure"], later["star"]) == (story["figure"], story["star"])
    assert later["last"] == {elara: "alive"} and later["heroes"] == {elara: "alive", grim: "died"}

    # An older run told again (a repeated _finalize) changes nothing.
    await sky.record(ADDRESS, "s1", "The Wanderer", ["travel"], {elara: "success", grim: "died"}, "2026-12-01T10:00")
    assert (await _stories())["s1"] == later


async def test_stories_at_the_same_moment_take_different_stars(db):
    hero_id = await _hero("Elara")
    await asyncio.gather(*(sky.record(ADDRESS, f"s{i}", f"S{i}", ["travel"], {hero_id: "success"}) for i in range(5)))
    stories = await _stories()
    assert len(stories) == 5 and len({(s["figure"], s["star"]) for s in stories.values()}) == 5


async def test_only_admins_add_and_clear_test_outcomes(db, monkeypatch):
    hero_id = await _hero("Elara")
    admin = False

    async def is_admin(_address):
        return admin

    monkeypatch.setattr(roles, "is_admin", is_admin)
    ask = auth_routes.SkyTestRequest(characterId=hero_id, storyId=" $The.Salt Bell ", genre="horror", result="success")
    for call in (auth_routes.add_my_sky_test(ask, ADDRESS), auth_routes.clear_my_sky_tests(ADDRESS)):
        with pytest.raises(HTTPException) as refused:
            await call
        assert refused.value.status_code == 403
    assert await _stories() == {}

    admin = True
    [story] = (await auth_routes.add_my_sky_test(ask, ADDRESS))["stories"]
    assert story["title"] == "$The.Salt Bell" and story["id"].startswith(sky.TEST_PREFIX)
    assert story["heroes"] == {hero_id: "success"}

    # The same id is the same star, whatever the genre says now; another id is another.
    again = ask.model_copy(update={"storyId": "$the.salt bell", "genre": "love", "result": "died"})
    [same] = (await auth_routes.add_my_sky_test(again, ADDRESS))["stories"]
    assert same == {**story, "last": {hero_id: "died"}, "heroes": {hero_id: "died"}}
    assert len((await auth_routes.add_my_sky_test(ask.model_copy(update={"storyId": "2"}), ADDRESS))["stories"]) == 2

    await sky.record(ADDRESS, "real", "A real one", ["love"], {hero_id: "success"})
    assert [s["id"] for s in (await auth_routes.clear_my_sky_tests(ADDRESS))["stories"]] == ["real"]
    for wrong, status in (({"characterId": "nobody"}, 404), ({"genre": "pirates"}, 400), ({"storyId": "  "}, 400)):
        with pytest.raises(HTTPException) as refused:
            await auth_routes.add_my_sky_test(ask.model_copy(update=wrong), ADDRESS)
        assert refused.value.status_code == status
