"""Runes bound to the soul page's places (backend/runes.py, ARCHITECTURE.md
"Runes"): what may be bound where, what it takes, and that breaking one out
destroys it."""

import asyncio
from typing import NamedTuple

import pytest
from fastapi import HTTPException

from backend import runes
from backend.character import AttributeStats, Character
from backend.db import get_database
from backend.players import add_character, get_single_character
from backend.runes import RuneRefused, bind_rune, break_rune

class Hero(NamedTuple):
    address: str
    id: str


async def _purge(db, address):
    for name in ("characters", "player_characters", "player_vaults", "character_homes", "character_camp",
                 "character_blueprints", "active_players"):
        await db[name].delete_many({"address": address})
    await db.player_skies.delete_one({"_id": address})


@pytest.fixture
async def hero(mongodb_uri, request):
    """A hero with 35 Soul (three runes), runes at home, in the backpack and in
    the vault. Each test has a player of its own, so they may run side by side."""
    db, address = get_database(), f"5{request.node.name}"
    await _purge(db, address)
    cid = (await add_character(address, Character(
        first_name="Rune", last_name="Bearer", attr=AttributeStats(will=11, insight=8, lore=8, presence=8),
    ))).characters[-1]["id"]
    await asyncio.gather(
        db.character_homes.update_one({"address": address, "characterId": cid}, {"$set": {"itemBalances": {
            "rune_mind_3": 1, "rune_road_2": 2, "rune_road_5": 1, "rune_force_1": 1, "stone_1": 4}}}, upsert=True),
        db.characters.update_one({"address": address, "id": cid}, {"$set": {"gear.itemBalances.backpack": {
            "rune_road_2": 1, "rune_glitter_stone_1": 2, "rune_shadow_6": 1}}}),
        db.player_vaults.update_one({"address": address}, {"$set": {"itemBalances": {"rune_life_1": 1}}}, upsert=True),
    )
    yield Hero(address, cid)
    await _purge(db, address)


async def _stock(hero):
    db = get_database()
    home = await db.character_homes.find_one({"address": hero.address, "characterId": hero.id})
    doc = await db.characters.find_one({"address": hero.address, "id": hero.id})
    return home["itemBalances"], doc["gear"]["itemBalances"]["backpack"], doc.get("runes")


def test_only_great_runes_have_a_place_of_their_own():
    assert {family: place for family, place in runes.FITS.items() if place} == {
        f"rune_{name.lower()}": place for place, name in runes.PLACES.items()}
    assert len(runes.FITS) == 27 and list(runes.PLACES) == list(range(1, 11))


def test_a_hero_holds_one_rune_for_every_ten_soul_wounds_not_counted():
    def limit(*soul):
        return runes.limit({"attr": dict(zip(("will", "insi", "lore", "pres"), soul)), "attrLost": {"will": 5}})

    assert [limit(3, 3, 2, 1), limit(3, 3, 2, 2), limit(12, 12, 12, 13), limit(40, 40, 40, 40)] == [0, 1, 4, 10]


async def test_binding_takes_one_from_home_first_then_from_a_bag(hero):
    player = await bind_rune(*hero, 1, "rune_mind_3")
    assert player.characters[0]["runes"] == {"1": "rune_mind_3"}
    home, bag, bound = await _stock(hero)
    assert "rune_mind_3" not in home and home["stone_1"] == 4 and bound == {"1": "rune_mind_3"}

    await bind_rune(*hero, 9, "rune_road_2")  # a general rune, in any place: from home, though the bag has one
    await bind_rune(*hero, 4, "rune_glitter_stone_1")  # only in the bag
    home, bag, bound = await _stock(hero)
    assert home["rune_road_2"] == 1 and bag == {"rune_road_2": 1, "rune_glitter_stone_1": 1, "rune_shadow_6": 1}
    assert bound == {"1": "rune_mind_3", "9": "rune_road_2", "4": "rune_glitter_stone_1"}
    assert (await get_single_character(*hero))["runes"] == bound

    with pytest.raises(RuneRefused, match="holds 3 runes"):  # 35 Soul
        await bind_rune(*hero, 10, "rune_shadow_6")


async def test_what_can_not_be_bound(hero):
    for place, item, why in (
        (7, "rune_mind_3", "only its own place"),
        (7, "rune_life_1", "no Faint Life Rune at home"),  # the vault is out of reach
        (1, "stone_1", "Only a rune"),
        (1, "nonsense", "Only a rune"),
        (11, "rune_road_2", "no such place"),
    ):
        with pytest.raises(RuneRefused, match=why):
            await bind_rune(*hero, place, item)
    await bind_rune(*hero, 2, "rune_road_2")
    with pytest.raises(RuneRefused, match="Break it out first"):  # no swapping
        await bind_rune(*hero, 2, "rune_glitter_stone_1")
    with pytest.raises(RuneRefused, match="only one, whatever the tier"):
        await bind_rune(*hero, 3, "rune_road_5")
    home, bag, bound = await _stock(hero)
    assert bound == {"2": "rune_road_2"} and home["rune_road_5"] == 1 and bag["rune_glitter_stone_1"] == 2
    assert await bind_rune(hero.address, "nobody", 1, "rune_mind_3") is None


async def test_breaking_a_rune_out_destroys_it_and_frees_the_place(hero):
    await bind_rune(*hero, 2, "rune_road_2")
    before = await _stock(hero)
    with pytest.raises(RuneRefused, match="no longer there"):  # not the rune the player saw
        await break_rune(*hero, 2, "rune_road_5")
    with pytest.raises(RuneRefused, match="no longer there"):
        await break_rune(*hero, 3, "rune_road_2")
    player = await break_rune(*hero, 2, "rune_road_2")
    assert player.characters[0]["runes"] == {}
    home, bag, bound = await _stock(hero)
    assert (home, bag) == before[:2] and bound == {}  # it came back nowhere
    await bind_rune(*hero, 2, "rune_road_5")  # the place and the type are free again
    assert (await _stock(hero))[2] == {"2": "rune_road_5"}
    assert await break_rune(hero.address, "nobody", 2, "rune_road_5") is None


async def test_not_for_the_dead_the_soulless_or_on_the_road(hero):
    db, where = get_database(), {"address": hero.address, "id": hero.id}
    await bind_rune(*hero, 2, "rune_road_2")
    for change, why in (
        ({"vitalStatus": ["dead"]}, "The dead bind no runes"),
        ({"vitalStatus": ["alive", "soulless"]}, "has no soul"),
        ({"vitalStatus": ["alive"], "availability.inAdventure": True, "availability.resting": False}, "On the road"),
    ):
        await db.characters.update_one(where, {"$set": change})
        with pytest.raises(RuneRefused, match=why):
            await bind_rune(*hero, 1, "rune_mind_3")
        with pytest.raises(RuneRefused, match=why):
            await break_rune(*hero, 2, "rune_road_2")

    # At camp the runes come from the camp and the bags, not from home.
    await db.characters.update_one(where, {"$set": {"availability.resting": True}})
    await db.character_camp.update_one({"address": hero.address, "characterId": hero.id},
                                       {"$set": {"itemBalances": {"rune_force_4": 1}}}, upsert=True)
    with pytest.raises(RuneRefused, match="at camp or in the bags"):
        await bind_rune(*hero, 1, "rune_mind_3")
    await bind_rune(*hero, 5, "rune_force_4")
    camp = await db.character_camp.find_one({"address": hero.address, "characterId": hero.id})
    assert "rune_force_4" not in camp["itemBalances"]
    assert (await break_rune(*hero, 2, "rune_road_2")).characters[0]["runes"] == {"5": "rune_force_4"}


async def test_two_taps_at_once_bind_one_rune(hero, warm_pool):
    """Six requests for the last mind rune and for one road rune in two places: one of each wins."""
    results = await asyncio.gather(
        *(bind_rune(*hero, 1, "rune_mind_3") for _ in range(3)),
        *(bind_rune(*hero, place, "rune_road_2") for place in (2, 3, 2)),
        return_exceptions=True)
    won = [r for r in results if not isinstance(r, BaseException)]
    assert len(won) == 2 and all(isinstance(r, RuneRefused) for r in results if isinstance(r, BaseException)), results
    home, bag, bound = await _stock(hero)
    assert sorted(bound.values()) == ["rune_mind_3", "rune_road_2"]
    assert "rune_mind_3" not in home and home["rune_road_2"] == 1 and bag["rune_road_2"] == 1


async def test_the_routes_answer_the_hero_or_why_not(hero):
    from backend.routes.actions import RuneRequest, bind_rune_route, break_rune_route

    road = RuneRequest(itemId="rune_road_2")
    answer = await bind_rune_route(hero.id, road, 2, hero.address)
    assert answer["characters"][0]["runes"] == {"2": "rune_road_2"}
    assert (await break_rune_route(hero.id, road, 2, hero.address))["characters"][0]["runes"] == {}
    for route, character, status in (
        (break_rune_route, hero.id, 409), (bind_rune_route, "nobody", 404), (break_rune_route, "nobody", 404),
    ):
        with pytest.raises(HTTPException) as refused:
            await route(character, road, 2, hero.address)
        assert refused.value.status_code == status
