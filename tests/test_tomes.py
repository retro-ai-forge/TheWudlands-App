"""Knowledge pages and tomes (backend/tomes.py, data/tome-rules.json, docs/GAME-SYSTEMS.md
"Loot items", decided 2026-12-31): a scribe binds four pages into a Body or Soul tome,
and reading one raises each attribute of its group by its tier, one of each group a year."""

import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple

import pytest

from backend import craft_catalog, items_catalog, recycling, tomes
from backend.character import AttributeStats, Character
from backend.crafting import _RECIPES_BY_FAMILY
from backend.db import get_database
from backend.players import add_character
from backend.tomes import TomeRefused, read_tome
from tests.test_craft_tiers import recipe_takes

DATA = Path(tomes.__file__).parent / "data"
BODY = ("migh", "agil", "endu", "prec")
SOUL = ("will", "insi", "lore", "pres")
PAGES = {"body": ("might", "agility", "endurance", "precision"), "soul": ("will", "insight", "lore", "presence")}


class Hero(NamedTuple):
    address: str
    id: str


# --- the items and the binding (no database) ---


def test_pages_and_tomes_come_in_tiers_1_to_3():
    for family in [f"page_{a}" for group in PAGES.values() for a in group] + ["tome_body", "tome_soul"]:
        assert [items_catalog.resolve_output_row(family, t) is not None for t in range(1, 7)] == [True] * 3 + [False] * 3
    assert tomes.POINTS == {1: 1, 2: 2, 3: 3} and tomes.BETWEEN == timedelta(days=365)
    texts = json.loads((DATA / "base-items-tome.json").read_text())
    assert all(f"by {row['tier']} each" in row["description"] for row in texts)


def test_a_scribe_binds_one_page_of_each_attribute_at_the_scriptorium():
    for group, attributes in PAGES.items():
        recipe = _RECIPES_BY_FAMILY[f"tome_{group}"]
        assert (recipe["tool"], recipe["blueprintFamilyId"]) == ("scriptorium", f"blueprint_tome_{group}")
        assert {f"page_{a}" for a in attributes} | {"leather", "thread"} == {i["familyId"] for i in recipe["ingredients"]}
        assert "scribe" in craft_catalog.blueprint_owners(f"blueprint_tome_{group}")
        # The lowest page sets the tier: a tier 2 tome takes pages of tier 2 or higher, never lower.
        stock = {"page_will_2": 1, "page_insight_3": 1, "page_lore_2": 1, "page_presence_3": 1, "leather_2": 1, "thread_2": 1}
        if group == "soul":
            assert recipe_takes("tome_soul", stock, tier=2) == stock
            assert recipe_takes("tome_soul", stock, tier=3) is None
            assert recipe_takes("tome_soul", {**stock, "page_lore_2": 0, "page_lore_1": 1}, tier=2) is None


def test_pages_break_up_like_chips_and_a_tome_into_its_leather_and_thread():
    assert recycling.SALVAGE_YIELDS["page_lore"] == recycling.SALVAGE_YIELDS["chip_anvil"]
    nobody = {"profession": {}, "gear": {"items": []}}
    back = recycling.flatten_recovery(recycling.resolve_salvage_preview("tome_body", 2, nobody, 4))
    assert back and all(item.endswith("_2") for item in back) and not any(item.startswith("page_") for item in back)


# --- reading (the database) ---


async def _purge(db, address):
    for name in ("characters", "player_characters", "player_vaults", "character_homes", "character_camp",
                 "character_blueprints", "active_players"):
        await db[name].delete_many({"address": address})
    await db.player_skies.delete_one({"_id": address})


@pytest.fixture
async def hero(mongodb_uri, request):
    """A hero with tomes at home, in the backpack and in the vault. Each test has a
    player of its own, so they may run side by side."""
    db, address = get_database(), f"5{request.node.name}"
    await _purge(db, address)
    cid = (await add_character(address, Character(
        first_name="Tome", last_name="Reader",
        attr=AttributeStats(might=12, agility=11, endurance=12, precision=10, will=11, insight=12, lore=11, presence=11),
    ))).characters[-1]["id"]
    await asyncio.gather(
        db.character_homes.update_one({"address": address, "characterId": cid}, {"$set": {"itemBalances": {
            "tome_body_2": 1, "tome_soul_1": 1, "page_might_1": 3}}}, upsert=True),
        db.characters.update_one({"address": address, "id": cid}, {"$set": {"gear.itemBalances.backpack": {
            "tome_body_2": 2, "tome_soul_3": 1}}}),
        db.player_vaults.update_one({"address": address}, {"$set": {"itemBalances": {"tome_body_3": 1}}}, upsert=True),
    )
    yield Hero(address, cid)
    await _purge(db, address)


async def _doc(hero):
    return await get_database().characters.find_one({"address": hero.address, "id": hero.id})


async def _set(hero, fields):
    await get_database().characters.update_one({"address": hero.address, "id": hero.id}, {"$set": fields})


async def test_a_body_tome_raises_each_body_attribute_by_its_tier_and_is_used_up(hero):
    before = (await _doc(hero))["attr"]
    player = await read_tome(*hero, "tome_body_2")
    after = (await _doc(hero))["attr"]
    assert {k: after[k] - before[k] for k in BODY + SOUL} == {**{k: 2 for k in BODY}, **{k: 0 for k in SOUL}}
    assert player.characters[0]["attr"]["migh"] == before["migh"] + 2
    home = await get_database().character_homes.find_one({"address": hero.address, "characterId": hero.id})
    assert "tome_body_2" not in {k for k, n in home["itemBalances"].items() if n > 0}   # home first
    assert (await _doc(hero))["gear"]["itemBalances"]["backpack"]["tome_body_2"] == 2
    read_at = datetime.fromisoformat((await _doc(hero))["tomesRead"]["body"])
    assert abs(datetime.now(timezone.utc) - read_at) < timedelta(minutes=1)


async def test_one_tome_of_each_group_a_year(hero):
    await read_tome(*hero, "tome_body_2")
    with pytest.raises(TomeRefused, match="Again from"):
        await read_tome(*hero, "tome_body_2")
    await read_tome(*hero, "tome_soul_3")   # the other group has its own year, from the backpack
    assert (await _doc(hero))["attr"]["will"] == 14
    # A year after the last one, the next.
    await _set(hero, {"tomesRead.body": (datetime.now(timezone.utc) - timedelta(days=366)).isoformat()})
    await read_tome(*hero, "tome_body_2")
    assert (await _doc(hero))["attr"]["migh"] == 16


async def test_points_lost_stay_lost_the_maximum_rises(hero):
    await _set(hero, {"attrLost": {"migh": 3}})
    await read_tome(*hero, "tome_body_2")
    doc = await _doc(hero)
    assert doc["attr"]["migh"] == 14 and doc["attrLost"] == {"migh": 3}


async def test_the_dead_read_only_the_soul_tome_and_the_soulless_only_the_body_tome(hero):
    await _set(hero, {"vitalStatus": ["dead"]})
    with pytest.raises(TomeRefused, match="The dead turn no pages"):
        await read_tome(*hero, "tome_body_2")
    await read_tome(*hero, "tome_soul_1")
    await _set(hero, {"vitalStatus": ["alive", "soulless"], "tomesRead": {}})
    with pytest.raises(TomeRefused, match="no soul left"):
        await read_tome(*hero, "tome_soul_3")
    await read_tome(*hero, "tome_body_2")
    assert (await _doc(hero))["attr"]["will"] == 12   # only the one Soul tome, read while dead


async def test_a_tome_is_read_at_home_or_at_camp_and_must_be_at_hand(hero):
    with pytest.raises(TomeRefused, match="isn't at home"):   # only in the vault
        await read_tome(*hero, "tome_body_3")
    with pytest.raises(TomeRefused, match="Only a tome"):
        await read_tome(*hero, "page_might_1")
    await _set(hero, {"availability.inAdventure": True, "availability.resting": False})
    with pytest.raises(TomeRefused, match="on the road"):
        await read_tome(*hero, "tome_body_2")
    assert await read_tome(hero.address, "no-such-hero", "tome_body_2") is None
    assert (await _doc(hero))["attr"]["migh"] == 12 and not (await _doc(hero)).get("tomesRead")
