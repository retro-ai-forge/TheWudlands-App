"""
Burn all / pack all / salvage all at home act only on what the storage grid showed
(backend.storage.destroy_all_storage / move_all_storage_to_bags with a
selection) - tools and raw materials hidden behind a filter stay put.
Without a selection both still act on everything.
"""

import pytest

from backend.character import Character
from backend.db import get_database
from backend.players import add_character, get_player
from backend.storage import (
    destroy_all_storage,
    move_all_storage_to_bags,
    preview_home_salvage,
    salvage_home,
)

TEST_ADDRESS = "5TestStorageBulkSelection"

_PLAYER_COLLECTIONS = (
    "characters",
    "player_characters",
    "player_vaults",
    "character_homes",
    "character_camp",
    "character_blueprints",
    "soul_slots",
)


async def _purge_player(db) -> None:
    for name in _PLAYER_COLLECTIONS:
        await db[name].delete_many({"address": TEST_ADDRESS})


def _instance(iid: str) -> dict:
    return {"instanceId": iid, "itemId": "test_thing", "familyId": "test_thing", "location": "home", "slotRef": [], "quality": 4}


async def _character_with_home(db, balances: dict, items: list) -> Character:
    await _purge_player(db)
    await get_player(TEST_ADDRESS)
    character = Character(first_name="Test", last_name="Hero")
    await add_character(TEST_ADDRESS, character)
    await db.character_homes.update_one(
        {"address": TEST_ADDRESS, "characterId": character.id},
        {"$set": {"itemBalances": balances, "items": items}},
        upsert=True,
    )
    return character


async def _home(db, character_id: str) -> dict:
    return await db.character_homes.find_one({"address": TEST_ADDRESS, "characterId": character_id}) or {}


@pytest.mark.asyncio
async def test_burn_all_with_selection_only_burns_what_was_shown(mongodb_uri):
    db = get_database()
    try:
        character = await _character_with_home(
            db, {"wood_1": 10, "hide_1": 5}, [_instance("a"), _instance("b")]
        )

        player = await destroy_all_storage(
            TEST_ADDRESS, character.id, "home", instance_ids=["a"], balances={"wood_1": 4}
        )

        assert player is not None
        home = await _home(db, character.id)
        assert [i["instanceId"] for i in home["items"]] == ["b"]
        assert home["itemBalances"] == {"wood_1": 6, "hide_1": 5}
    finally:
        await _purge_player(db)


@pytest.mark.asyncio
async def test_burn_all_caps_amount_and_skips_what_is_gone(mongodb_uri):
    db = get_database()
    try:
        character = await _character_with_home(db, {"wood_1": 3}, [_instance("a")])

        # More than held burns what is there; an id no longer there is ignored.
        player = await destroy_all_storage(
            TEST_ADDRESS, character.id, "home", instance_ids=["gone"], balances={"wood_1": 99, "hide_1": 2}
        )

        assert player is not None
        home = await _home(db, character.id)
        assert [i["instanceId"] for i in home["items"]] == ["a"]
        assert home["itemBalances"].get("wood_1", 0) == 0
    finally:
        await _purge_player(db)


@pytest.mark.asyncio
async def test_burn_all_with_empty_selection_burns_nothing(mongodb_uri):
    db = get_database()
    try:
        character = await _character_with_home(db, {"wood_1": 3}, [_instance("a")])

        player = await destroy_all_storage(TEST_ADDRESS, character.id, "home", instance_ids=[], balances={})

        assert player is None
        home = await _home(db, character.id)
        assert home["itemBalances"] == {"wood_1": 3}
        assert len(home["items"]) == 1
    finally:
        await _purge_player(db)


@pytest.mark.asyncio
async def test_burn_all_without_selection_burns_everything(mongodb_uri):
    db = get_database()
    try:
        character = await _character_with_home(db, {"wood_1": 3}, [_instance("a")])

        player = await destroy_all_storage(TEST_ADDRESS, character.id, "home")

        assert player is not None
        home = await _home(db, character.id)
        assert home["items"] == []
        assert not any(home["itemBalances"].values())
    finally:
        await _purge_player(db)


async def _wear_backpack(db, character_id: str) -> None:
    await db.characters.update_one(
        {"address": TEST_ADDRESS, "id": character_id},
        {"$push": {"gear.items": {
            "instanceId": "pack", "itemId": "backpack_3", "familyId": "backpack",
            "location": "body", "slotRef": ["Back"], "quality": 4,
        }}},
    )


@pytest.mark.asyncio
async def test_pack_all_with_selection_only_packs_what_was_shown(mongodb_uri):
    db = get_database()
    try:
        character = await _character_with_home(db, {"wood_1": 10, "hide_1": 5}, [])
        await _wear_backpack(db, character.id)

        result = await move_all_storage_to_bags(
            TEST_ADDRESS, character.id, "home", instance_ids=[], balances={"hide_1": 5, "wood_1": 4}
        )

        assert result
        doc = await db.characters.find_one({"address": TEST_ADDRESS, "id": character.id})
        assert doc["gear"]["itemBalances"]["backpack"] == {"hide_1": 5, "wood_1": 4}
        home = await _home(db, character.id)
        assert home["itemBalances"] == {"wood_1": 6}
    finally:
        await _purge_player(db)


@pytest.mark.asyncio
async def test_pack_all_with_empty_selection_packs_nothing(mongodb_uri):
    db = get_database()
    try:
        character = await _character_with_home(db, {"wood_1": 10}, [])
        await _wear_backpack(db, character.id)

        result = await move_all_storage_to_bags(TEST_ADDRESS, character.id, "home", instance_ids=[], balances={})

        assert result is None
        home = await _home(db, character.id)
        assert home["itemBalances"] == {"wood_1": 10}
    finally:
        await _purge_player(db)


# --- Salvage all (backend.storage.preview_home_salvage / salvage_home) ---


@pytest.mark.asyncio
async def test_salvage_at_home_leaves_the_worn_backpack_alone(mongodb_uri):
    """Salvaging planks at home must not touch the planks in the worn
    backpack - they are neither shown nor salvaged."""
    db = get_database()
    try:
        character = await _character_with_home(db, {"plank_1": 3}, [])
        await _wear_backpack(db, character.id)
        await db.characters.update_one(
            {"address": TEST_ADDRESS, "id": character.id},
            {"$set": {"gear.itemBalances.backpack": {"plank_1": 2}}},
        )

        rows = await preview_home_salvage(TEST_ADDRESS, character.id)
        assert [row["id"] for row in rows] == ["plank_1"]

        player = await salvage_home(TEST_ADDRESS, character.id, ["plank_1"])

        assert player is not None
        doc = await db.characters.find_one({"address": TEST_ADDRESS, "id": character.id})
        assert doc["gear"]["itemBalances"]["backpack"] == {"plank_1": 2}
        home = await _home(db, character.id)
        assert home["itemBalances"].get("plank_1", 0) == 0
        assert doc["stats"]["salvaged"] == 3  # every piece counts, the worn bag's none
    finally:
        await _purge_player(db)


@pytest.mark.asyncio
async def test_a_backpack_lying_at_home_salvages_alone(mongodb_uri):
    """A bag at home is empty (taking it off emptied it there): salvaging it
    and the planks beside it takes both and leaves what they give back."""
    db = get_database()
    try:
        stored_pack = {
            "instanceId": "pack", "itemId": "backpack_1", "familyId": "backpack",
            "location": "home", "slotRef": [], "quality": 4,
        }
        character = await _character_with_home(db, {"plank_1": 3}, [stored_pack])

        assert [row["id"] for row in await preview_home_salvage(TEST_ADDRESS, character.id, selected_ids=["pack"])] == ["pack"]
        rows = await preview_home_salvage(TEST_ADDRESS, character.id)
        assert sorted(row["id"] for row in rows) == ["pack", "plank_1"]

        assert await salvage_home(TEST_ADDRESS, character.id, ["pack", "plank_1"]) is not None
        home = await _home(db, character.id)
        assert home["items"] == []
        assert "plank_1" not in home["itemBalances"]
        assert home["itemBalances"]  # what they gave back
        doc = await db.characters.find_one({"address": TEST_ADDRESS, "id": character.id})
        assert doc["stats"]["salvaged"] == 4  # the bag and three planks
    finally:
        await _purge_player(db)


@pytest.mark.asyncio
async def test_raw_clockwork_at_home_salvages_into_ore(mongodb_uri):
    """Raw clockwork has a fixed yield (data/salvage-yields.json): it is listed and
    broken into ore of its tier; other raws beside it are never offered."""
    db = get_database()
    try:
        character = await _character_with_home(db, {"clockwork_2": 10, "ore_2": 4}, [])
        rows = await preview_home_salvage(TEST_ADDRESS, character.id)
        assert [row["id"] for row in rows] == ["clockwork_2"]

        assert await salvage_home(TEST_ADDRESS, character.id, ["clockwork_2", "ore_2"]) is not None
        home = await _home(db, character.id)
        assert home["itemBalances"].get("clockwork_2", 0) == 0
        assert home["itemBalances"]["ore_2"] == 4 + 3  # 10 units at the base 25%, rounded up
    finally:
        await _purge_player(db)


def _station(tier: int, where: str) -> dict:
    return {"instanceId": f"anvil{tier}", "itemId": f"anvil_{tier}", "familyId": "anvil", "location": where, "slotRef": [], "quality": 4}


@pytest.mark.asyncio
async def test_a_station_at_camp_counts_for_salvage_at_camp(mongodb_uri):
    """The best station standing where the salvage happens raises the share: 5% a tier at camp as
    at home. The one left at home doesn't reach the camp, and one carried or worn never counts."""
    db = get_database()
    try:
        character = await _character_with_home(db, {"clockwork_3": 20}, [_station(6, "home")])
        camp = {"address": TEST_ADDRESS, "characterId": character.id}
        await db.character_camp.update_one(camp, {"$set": {"itemBalances": {"clockwork_3": 20}, "items": []}}, upsert=True)

        async def shares(storage):
            (row,) = await preview_home_salvage(TEST_ADDRESS, character.id, ["clockwork_3"], storage)
            return {(m.yield_breakdown.tool, m.yield_breakdown.total) for m in row["recoveries"]}

        assert await shares("home") == {(30, 55)}
        assert await shares("camp") == {(0, 25)}
        for carried in ("backpack", "saddlepack", "cart", "body"):
            await db.characters.update_one(
                {"address": TEST_ADDRESS, "id": character.id}, {"$set": {"gear.items": [_station(5, carried)]}})
            assert await shares("camp") == {(0, 25)}, carried
        await db.character_camp.update_one(camp, {"$set": {"items": [_station(3, "camp")]}})
        assert await shares("camp") == {(15, 40)}
        assert await shares("home") == {(30, 55)}

        # And it is paid out: 20 ore at 40%, the station stays.
        assert await salvage_home(TEST_ADDRESS, character.id, ["clockwork_3"], "camp") is not None
        left = await db.character_camp.find_one(camp)
        assert {k: n for k, n in left["itemBalances"].items() if n} == {"ore_3": 8}
        assert [i["itemId"] for i in left["items"]] == ["anvil_3"]
    finally:
        await _purge_player(db)
