"""Blueprint chips put together (backend/chips.py, docs/GAME-SYSTEMS.md "Loot
items"): five of one station become a blueprint bound to the hero, who can craft
with it from then on; chips of a higher tier fill up a set of a lower one."""

import asyncio
import json
from pathlib import Path
from typing import NamedTuple

import pytest
from fastapi import HTTPException

from backend import chips
from backend.character import AttributeStats, Character
from backend.chips import ChipsRefused, join_chips
from backend.crafting import _BLUEPRINT_ID_BY_FAMILY_TIER, _RECIPES_BY_FAMILY, CraftRefused, start_craft
from backend.db import get_database
from backend.players import add_character, get_single_character

LOOT = json.loads((Path(chips.__file__).parent / "data" / "base-items-loot.json").read_text())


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
    """A hero with chips at home, in the backpack and in the vault, and no
    blueprint. Each test has a player of its own, so they may run side by side."""
    db, address = get_database(), f"5{request.node.name}"
    await _purge(db, address)
    cid = (await add_character(address, Character(
        first_name="Chip", last_name="Gatherer", attr=AttributeStats(will=11, insight=8, lore=8, presence=8),
    ))).characters[-1]["id"]
    await asyncio.gather(
        db.character_homes.update_one({"address": address, "characterId": cid}, {"$set": {"itemBalances": {
            "chip_oven_2": 11, "chip_anvil_1": 3, "chip_anvil_3": 5, "chip_kiln_1": 4,
            "stone_1": 5, "plank_1": 2, "stone_2": 5, "plank_2": 2, "stone_3": 5, "plank_3": 2}}}, upsert=True),
        db.characters.update_one({"address": address, "id": cid}, {"$set": {"gear.itemBalances.backpack": {
            "chip_anvil_1": 3, "chip_loom_4": 5}}}),
        db.player_vaults.update_one({"address": address}, {"$set": {"itemBalances": {"chip_kiln_1": 5}}}, upsert=True),
    )
    yield Hero(address, cid)
    await _purge(db, address)


async def _stock(hero):
    """The chips at home and in the backpack, and the blueprints."""
    db = get_database()
    home = await db.character_homes.find_one({"address": hero.address, "characterId": hero.id})
    doc = await db.characters.find_one({"address": hero.address, "id": hero.id})
    known = await db.character_blueprints.find_one({"address": hero.address, "characterId": hero.id}) or {}

    def only_chips(balances):
        return {i: n for i, n in balances.items() if i.startswith("chip_")}

    return only_chips(home["itemBalances"]), only_chips(doc["gear"]["itemBalances"]["backpack"]), known.get("blueprints", [])


def test_every_chip_is_a_piece_of_a_blueprint_a_recipe_asks_for():
    pieces = [row for row in LOOT if row["familyId"].startswith("chip_")]
    assert len(pieces) == 96  # 15 stations and the wrench (2026-12-31), 6 tiers each
    for row in pieces:
        family = chips.blueprint_family(row["id"])
        assert (family, row["tier"]) in _BLUEPRINT_ID_BY_FAMILY_TIER, row["id"]
        assert _RECIPES_BY_FAMILY[family.removeprefix("blueprint_")]["blueprintFamilyId"] == family
        # The description names the number.
        assert chips.CHIPS_PER_BLUEPRINT == 5 and "Five of these chips fit together into its blueprint" in row["description"]
    assert chips.blueprint_family("dice_1") is chips.blueprint_family("anvil_1") is chips.blueprint_family("nonsense") is None


def test_a_set_takes_its_own_chips_first_then_the_lowest_higher_ones():
    two, three, four, six = (f"chip_anvil_{tier}" for tier in (2, 3, 4, 6))
    for held, takes in (
        ({two: 7, four: 5}, {two: 5}),
        ({two: 3, four: 2}, {two: 3, four: 2}),
        ({two: 1, three: 1, four: 2, six: 9}, {two: 1, three: 1, four: 2, six: 1}),
        ({two: 2, four: 2}, None),
        ({four: 5}, None),  # none of tier 2: they make the tier 4 blueprint
        ({two: 4, "chip_anvil_1": 5, "chip_oven_4": 5}, None),  # a lower tier or another station never fits
    ):
        assert chips.chip_set(two, held) == takes, held


async def test_higher_chips_fill_up_a_set_once_the_player_agreed(hero):
    db = get_database()
    await db.character_homes.update_one({"address": hero.address, "characterId": hero.id}, {"$set": {"itemBalances": {
        "chip_anvil_1": 1, "chip_anvil_3": 5, "chip_anvil_5": 5, "chip_oven_2": 3, "chip_oven_4": 1}}})
    await db.characters.update_one({"address": hero.address, "id": hero.id}, {"$set": {"gear.itemBalances.backpack": {
        "chip_anvil_1": 2, "chip_oven_4": 3}}})
    before = await _stock(hero)
    for agreed in (None, {}, {"chip_oven_4": 1}, {"chip_oven_4": 3}, {"chip_oven_3": 2}):
        with pytest.raises(ChipsRefused, match="Look again"):
            await join_chips(*hero, "chip_oven_2", agreed)
    with pytest.raises(ChipsRefused, match="Look again"):  # its own five are there: nothing higher is used up
        await join_chips(*hero, "chip_anvil_3", {"chip_anvil_5": 1})
    assert await _stock(hero) == before

    await join_chips(*hero, "chip_oven_2", {"chip_oven_4": 2})  # one of them at home, one in the backpack
    home, bag, known = await _stock(hero)
    assert known == ["blueprint_oven_2"] and bag == {"chip_anvil_1": 2, "chip_oven_4": 2}
    assert not any(chip.startswith("chip_oven") for chip in home)
    with pytest.raises(CraftRefused):  # the tier 4 chips add nothing to the tier
        await start_craft(*hero, "oven", 3)

    await join_chips(*hero, "chip_anvil_1", {"chip_anvil_3": 2})  # tier 3 goes before tier 5
    home, bag, known = await _stock(hero)
    assert home == {"chip_anvil_3": 3, "chip_anvil_5": 5} and bag == {"chip_oven_4": 2}
    assert known == ["blueprint_oven_2", "blueprint_anvil_1"]


async def test_five_chips_become_a_blueprint_the_hero_crafts_with(hero):
    with pytest.raises(CraftRefused):
        await start_craft(*hero, "oven", 2)
    player = await join_chips(*hero, "chip_oven_2")
    assert player.characters[0]["blueprints"] == ["blueprint_oven_2"]
    home, _, known = await _stock(hero)
    assert home["chip_oven_2"] == 6 and known == ["blueprint_oven_2"]
    assert (await get_single_character(*hero))["blueprints"] == known
    with pytest.raises(CraftRefused):  # a tier above it is still out of reach
        await start_craft(*hero, "oven", 3)
    assert (await start_craft(*hero, "oven", 2)).characters[0]["crafting"]["activeCraft"]["familyId"] == "oven"


async def test_the_chips_come_from_home_first_then_from_the_bags(hero):
    await join_chips(*hero, "chip_anvil_1")  # 3 at home and 3 in the backpack
    home, bag, known = await _stock(hero)
    assert "chip_anvil_1" not in home and bag == {"chip_anvil_1": 1, "chip_loom_4": 5}
    await join_chips(*hero, "chip_loom_4")  # all in the backpack: the stack is gone
    home, bag, known = await _stock(hero)
    assert bag == {"chip_anvil_1": 1} and known == ["blueprint_anvil_1", "blueprint_loom_4"]


async def test_what_can_not_be_put_together(hero):
    before = await _stock(hero)
    for item, why in (
        ("chip_kiln_1", "It takes 5 chips of this kind, .* at home or in the bags"),  # 4 at home, the vault is out of reach
        ("chip_oven_1", "It takes 5 chips"),  # higher chips alone make a better blueprint
        ("chip_oven_3", "It takes 5 chips"),  # lower ones never fill up
        ("stone_1", "Only blueprint chips"),
        ("nonsense", "Only blueprint chips"),
    ):
        with pytest.raises(ChipsRefused, match=why):
            await join_chips(*hero, item)
    assert await _stock(hero) == before
    assert await join_chips(hero.address, "nobody", "chip_oven_2") is None


async def test_a_blueprint_already_known_keeps_the_chips(hero):
    await join_chips(*hero, "chip_oven_2")
    with pytest.raises(ChipsRefused, match="already knows this blueprint"):
        await join_chips(*hero, "chip_oven_2")
    await join_chips(*hero, "chip_anvil_3")
    with pytest.raises(ChipsRefused, match="or a better one"):  # tier 3 crafts tier 1 too
        await join_chips(*hero, "chip_anvil_1")
    home, bag, known = await _stock(hero)
    assert home["chip_oven_2"] == 6 and (home["chip_anvil_1"], bag["chip_anvil_1"]) == (3, 3)
    assert known == ["blueprint_oven_2", "blueprint_anvil_3"]


async def test_not_for_the_dead_the_soulless_or_on_the_road(hero):
    db, where = get_database(), {"address": hero.address, "id": hero.id}
    for change, why in (
        ({"vitalStatus": ["dead"]}, "The dead learn nothing new"),
        ({"vitalStatus": ["alive", "soulless"]}, "has no soul"),
        ({"vitalStatus": ["alive"], "availability.inAdventure": True, "availability.resting": False}, "at home or at camp"),
    ):
        await db.characters.update_one(where, {"$set": change})
        with pytest.raises(ChipsRefused, match=why):
            await join_chips(*hero, "chip_oven_2")

    # At camp the chips come from the camp and the bags, not from home.
    await db.characters.update_one(where, {"$set": {"availability.resting": True}})
    await db.character_camp.update_one({"address": hero.address, "characterId": hero.id},
                                       {"$set": {"itemBalances": {"chip_anvil_1": 2}}}, upsert=True)
    with pytest.raises(ChipsRefused, match="at camp or in the bags"):
        await join_chips(*hero, "chip_oven_2")
    await join_chips(*hero, "chip_anvil_1")
    camp = await db.character_camp.find_one({"address": hero.address, "characterId": hero.id})
    home, bag, known = await _stock(hero)
    assert camp["itemBalances"] == {} and home["chip_anvil_1"] == 3 and "chip_anvil_1" not in bag
    assert known == ["blueprint_anvil_1"]


async def test_taps_at_once_use_one_set_and_lose_no_blueprint(hero, warm_pool):
    """Eleven oven chips would do for two sets: one tap wins, and two other sets at the same moment are all kept."""
    results = await asyncio.gather(
        *(join_chips(*hero, "chip_oven_2") for _ in range(4)),
        join_chips(*hero, "chip_anvil_3"), join_chips(*hero, "chip_loom_4"),
        return_exceptions=True)
    assert sum(isinstance(r, ChipsRefused) for r in results) == 3, results
    assert not any(isinstance(r, Exception) and not isinstance(r, ChipsRefused) for r in results), results
    home, bag, known = await _stock(hero)
    assert home["chip_oven_2"] == 6 and "chip_anvil_3" not in home and "chip_loom_4" not in bag
    assert sorted(known) == ["blueprint_anvil_3", "blueprint_loom_4", "blueprint_oven_2"]


async def test_the_route_answers_the_hero_or_why_not(hero):
    from backend.routes.actions import ChipsRequest, join_chips_route

    oven = ChipsRequest(itemId="chip_oven_2")
    answer = await join_chips_route(hero.id, oven, hero.address)
    assert answer["characters"][0]["blueprints"] == ["blueprint_oven_2"]
    for character, status in ((hero.id, 409), ("nobody", 404)):
        with pytest.raises(HTTPException) as refused:
            await join_chips_route(character, oven, hero.address)
        assert refused.value.status_code == status
