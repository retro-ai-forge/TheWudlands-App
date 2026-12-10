"""
The star map's record (backend/sky.py). Life stars: every hero has one near their
birth sign, keeps its place, and leaves it behind, grey and with the name, when
deleted. Story stars: next to a lit one in the large set of their region, the last
result wins; a full large set opens the region; a grey star is frozen.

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
               "character_blueprints", "soul_slots", "active_players", "player_gifts")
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


# ── Story stars and openings ────────────────────────────────────────────────

ALL_GENRES = sorted(story_genres.GENRE_IDS)


def test_every_genre_has_a_region():
    assert set(sky._REGION_OF) == story_genres.GENRE_IDS
    assert set(sky._REGION_OF.values()) == set(sky.REGION_NAMES)


def test_the_five_sets_take_turns_and_a_star_shows_large_middle_then_grey():
    assert [sky.set_index(n) for n in range(7)] == [0, 4, 3, 2, 1, 0, 4]
    assert [sky.size_of(3, m) for m in (3, 2, 1, 0)] == [0, 1, 2, 3]
    assert [sky.is_active(3, m) for m in (3, 2, 1, 0)] == [True, True, False, False]


def test_a_story_without_a_known_genre_gets_no_star_never_another_regions():
    assert sky.free_star({}, {}, ["pirates"]) is None
    assert sky.free_star({}, {}, ["pirates", "love"])[0] == sky._REGION_OF["love"]


def test_a_story_takes_the_first_star_of_its_first_genres_birth_sign():
    for genre in ALL_GENRES:
        region, opening, figure, star = sky.free_star({}, {}, [genre, "combat"])
        assert region == sky._REGION_OF[genre] and (opening, figure, star) == (0, 0, 0)
        assert "birthsign" in sky.figures_at(region, 0)[0]


def test_every_next_star_lies_beside_a_lit_one_and_a_full_set_opens_its_region():
    rolls = random.Random(7)
    for _ in range(4):
        stories: dict = {}
        levels: dict = {}
        for n in range(1200):
            genre = rolls.choice(ALL_GENRES)
            region, opening, figure, star = sky.free_star(stories, levels, [genre])
            # Always in the large set of the genre's region.
            assert region == sky._REGION_OF[genre] and opening == levels.get(region, 0)
            lines = sky.figures_at(region, opening)[figure]["lines"]
            lit = sky._taken(stories, region, opening).get(figure, set())
            assert star not in lit
            if lit:
                assert any({star, other} == set(line) for other in lit for line in lines)
            else:
                assert star == 0
            # Earlier figures of the set are full before a later one opens.
            for earlier, f in enumerate(sky.figures_at(region, opening)[:figure]):
                assert len(sky._taken(stories, region, opening).get(earlier, ())) == len(f["stars"])
            stories[str(n)] = {"region": region, "opening": opening, "figure": figure, "star": star}
            if sky.is_full(stories, region, opening):
                levels[region] = opening + 1
        assert max(levels.values()) >= 5  # round the cycle: the start again


def test_stories_before_openings_keep_their_star_or_take_a_new_one_in_their_region():
    old = {
        "a": {"figure": 2, "star": 1, "title": "A"},  # Roads & Ruins' birth sign
        "b": {"figure": 1, "star": 3, "title": "B"},  # The Living Current: the centre no longer starts with it
        "c": {"region": "Heart & Blood", "opening": 0, "figure": 0, "star": 0, "title": "C"},
    }
    levels: dict = {}
    stories, changed, _ = sky._upgraded(old, levels)
    assert changed
    assert {k: stories["a"][k] for k in ("region", "opening", "figure", "star")} == \
        {"region": "Roads & Ruins", "opening": 0, "figure": 0, "star": 1}
    assert stories["b"]["region"] == "Uncharted" and stories["b"]["opening"] == 0
    assert stories["c"] == old["c"]
    assert sky._upgraded(stories, levels) == (stories, False, [])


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
    assert (later["region"], later["opening"], later["figure"], later["star"]) == (story["region"], story["opening"], story["figure"], story["star"])
    assert later["last"] == {elara: "alive"} and later["heroes"] == {elara: "alive", grim: "died"}

    # An older run told again (a repeated _finalize) changes nothing.
    await sky.record(ADDRESS, "s1", "The Wanderer", ["travel"], {elara: "success", grim: "died"}, "2026-12-01T10:00")
    assert (await _stories())["s1"] == later


async def test_a_test_run_keeps_how_the_hero_ended_it_until_the_tests_are_cleared(db, monkeypatch):
    elara = await _hero("Elara")
    story = sky.TEST_PREFIX + "abc"
    await auth_routes._record_test_run(ADDRESS, elara, story, "ran")
    doc = await get_database().characters.find_one({"address": ADDRESS, "id": elara})
    assert {k: v for k, v in doc["storyEndings"][story].items() if k != "at"} == {"ending": "failure", "ran": True, "died": False}

    async def admin(_):
        return True
    monkeypatch.setattr(roles, "is_admin", admin)
    await auth_routes.clear_my_sky_tests(ADDRESS)
    doc = await get_database().characters.find_one({"address": ADDRESS, "id": elara})
    assert story not in (doc.get("storyEndings") or {})


async def test_running_away_is_its_own_result(db):
    """Ran away: kept as "ran" (silver on the map like "alive", worded "ran", not "came back")."""
    assert "ran" in sky.RESULTS
    elara, grim = await _hero("Elara"), await _hero("Grim")
    assert await sky.record(ADDRESS, "s1", "The Wanderer", ["travel"], {elara: "ran", grim: "alive"}, "2026-12-01T10:00")
    story = (await _stories())["s1"]
    assert story["last"] == story["heroes"] == {elara: "ran", grim: "alive"}


async def test_stories_at_the_same_moment_take_different_stars(db):
    hero_id = await _hero("Elara")
    await asyncio.gather(*(sky.record(ADDRESS, f"s{i}", f"S{i}", ["travel"], {hero_id: "success"}) for i in range(5)))
    stories = await _stories()
    assert len(stories) == 5 and len({(s["region"], s["opening"], s["figure"], s["star"]) for s in stories.values()}) == 5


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


async def _fill(region_genre, hero_id, prefix):
    """Stories enough to fill the large set of a genre's region: it opens."""
    region = sky._REGION_OF[region_genre]
    before = (await sky.get_sky(ADDRESS))["levels"][region]
    n = 0
    while (await sky.get_sky(ADDRESS))["levels"][region] == before:
        assert await sky.record(ADDRESS, f"{prefix}{n}", f"{prefix} {n}", [region_genre], {hero_id: "success"})
        n += 1
        assert n < 60
    return n


async def test_a_full_large_set_opens_the_region_and_the_next_stories_go_to_the_new_one(db):
    hero_id = await _hero("Elara")
    region = sky._REGION_OF["love"]
    n = await _fill("love", hero_id, "a")
    assert n == sum(len(f["stars"]) for f in sky.figures_at(region, 0))
    look = await sky.get_sky(ADDRESS)
    assert look["levels"][region] == 1 and region in look["opened"]
    assert all(v == 0 for r, v in look["levels"].items() if r != region)
    await sky.record(ADDRESS, "next", "Next", ["love"], {hero_id: "alive"})
    nxt = (await _stories())["next"]
    assert (nxt["region"], nxt["opening"], nxt["figure"], nxt["star"]) == (region, 1, 0, 0)


async def test_a_middle_star_is_lived_again_a_grey_one_is_deleted_and_the_story_takes_a_new_one(db):
    hero_id = await _hero("Elara")
    region = sky._REGION_OF["love"]
    await _fill("love", hero_id, "a")  # a0... now middle
    await sky.record(ADDRESS, "a0", "a 0", ["love"], {hero_id: "died"}, "2030-01-01T00:00")
    middle = (await _stories())["a0"]
    assert (middle["opening"], middle["last"]) == (0, {hero_id: "died"})

    await _fill("love", hero_id, "b")  # a0... now grey: deleted by the star that opened the region
    stored = await db.player_skies.find_one({"_id": ADDRESS})
    assert all(s["opening"] == 1 for s in stored["stories"].values()) and "a0" not in stored["stories"]
    assert stored["hadReal"] and "a0" not in await _stories()

    await sky.record(ADDRESS, "a0", "a 0", ["love"], {hero_id: "success"}, "2030-02-01T00:00")
    again = (await _stories())["a0"]
    assert (again["region"], again["opening"]) == (region, 2) and again["heroes"] == {hero_id: "success"}


async def test_grey_stars_and_past_ones_stored_earlier_are_deleted_when_the_sky_is_read(db):
    hero_id = await _hero("Elara")
    await sky.record(ADDRESS, "kept", "Kept", ["love"], {hero_id: "success"})
    region = sky._REGION_OF["love"]
    kept = (await db.player_skies.find_one({"_id": ADDRESS}))["stories"]["kept"]
    grey = {**kept, "opening": -2}
    await db.player_skies.update_one(
        {"_id": ADDRESS}, {"$set": {"stories.grey": grey, "stories.kept.past": [grey], "levels": {region: 0}}})
    assert list(await _stories()) == ["kept"]
    stored = (await db.player_skies.find_one({"_id": ADDRESS}))["stories"]
    assert list(stored) == ["kept"] and "past" not in stored["kept"]


async def test_clearing_tests_keeps_the_openings_once_a_real_star_was_deleted(db, monkeypatch):
    hero_id = await _hero("Elara")
    region = sky._REGION_OF["love"]
    await _fill("love", hero_id, "a")
    await _fill("love", hero_id, "test-b")  # the real stars are grey now, and deleted
    await sky.forget_tests(ADDRESS)
    look = await sky.get_sky(ADDRESS)
    assert look["stories"] == [] and look["levels"][region] == 2


async def test_a_star_in_a_region_that_isnt_there_is_left_out(db):
    """A renamed region (stored skies keep names): its stars vanish, the sky still loads."""
    hero_id = await _hero("Elara")
    gone = {"title": "Old", "region": "No Such Region", "opening": 0, "figure": 0, "star": 0,
            "last": {"at": "2026-12-01", "heroes": {hero_id: "success"}}, "heroes": {hero_id: {"result": "success", "at": "2026-12-01"}}}
    await get_database().player_skies.update_one({"_id": ADDRESS}, {"$set": {"stories.old": gone}}, upsert=True)
    assert "old" not in await _stories()


async def test_clearing_the_test_stories_takes_their_openings_back(db, monkeypatch):
    hero_id = await _hero("Elara")

    async def is_admin(_address):
        return True

    monkeypatch.setattr(roles, "is_admin", is_admin)
    region = sky._REGION_OF["horror"]
    look = await auth_routes.fill_my_sky_test(auth_routes.SkyFillRequest(characterId=hero_id, genre="horror"), ADDRESS)
    assert look["levels"][region] == 1 and look["added"] == sum(len(f["stars"]) for f in sky.figures_at(region, 0))
    cleared = await auth_routes.clear_my_sky_tests(ADDRESS)
    assert cleared["stories"] == [] and all(v == 0 for v in cleared["levels"].values())


async def test_a_region_full_before_openings_opens_and_its_next_story_stays_in_it(db):
    """Old stories filling a region (before openings it handed on to the next region) open it
    when read; the next story of its genre goes to its new large set, not to another region."""
    hero_id = await _hero("Elara")
    region = "Guile, Wits & Reward"
    old = [i for i, w in enumerate(sky._BEFORE_OPENINGS) if w and w[0] == region]
    stories = {
        f"old{f}-{s}": {"title": f"Old {f} {s}", "figure": f, "star": s,
                        "last": {"at": "2026-11-01", "heroes": {hero_id: "success"}}, "heroes": {hero_id: {"result": "success", "at": "2026-11-01"}}}
        for f in old for s in range(len(sky.figures_at(region, 0)[sky._BEFORE_OPENINGS[f][1]]["stars"]))
    }
    await db.player_skies.update_one({"_id": ADDRESS}, {"$set": {"stories": stories}}, upsert=True)
    look = await sky.get_sky(ADDRESS)
    assert look["levels"][region] == 1 and region in look["opened"]
    genre = next(g for g, r in sky._REGION_OF.items() if r == region)
    assert await sky.record(ADDRESS, "new", "New", [genre], {hero_id: "alive"})
    new = (await _stories())["new"]
    assert (new["region"], new["opening"]) == (region, 1)
