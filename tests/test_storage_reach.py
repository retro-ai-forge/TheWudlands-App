"""
What the storage moves reach (backend/storage.py, players._TRANSFER_RULES):
the shared vault and home trade only with each other and only off an
adventure; Pack all follows the same rules as a single move into a bag.

Real database (MONGODB_URI).
"""

import pytest

from backend import storage
from backend.character import Character
from backend.players import _new_instance, add_character, get_player

ADDRESS = "5TestStorageReach"
COLLECTIONS = (
    "characters", "player_characters", "player_vaults", "character_homes",
    "character_camp", "character_blueprints", "soul_slots", "active_players",
)


async def _purge(db) -> None:
    for name in COLLECTIONS:
        await db[name].delete_many({"address": ADDRESS})
    await db.player_skies.delete_one({"_id": ADDRESS})


@pytest.fixture
async def db(warm_pool):
    await _purge(warm_pool)
    await get_player(ADDRESS)
    try:
        yield warm_pool
    finally:
        await _purge(warm_pool)


@pytest.fixture
async def hero(db):
    character = Character(first_name="Reach", last_name="Test")
    await add_character(ADDRESS, character)
    return character.id


async def _set(db, hero, *, in_adventure=False, home_items=(), home_balances=None, vault_items=(), vault_balances=None):
    await db.characters.update_one(
        {"address": ADDRESS, "id": hero},
        {"$set": {"availability.inAdventure": in_adventure,
                  "gear.items": [{**_new_instance("backpack_1", "body"), "slotRef": ["Back"]}]}},
    )
    await db.character_homes.update_one(
        {"address": ADDRESS, "characterId": hero},
        {"$set": {"items": list(home_items), "itemBalances": home_balances or {}}}, upsert=True,
    )
    await db.player_vaults.update_one(
        {"address": ADDRESS}, {"$set": {"items": list(vault_items), "itemBalances": vault_balances or {}}}, upsert=True
    )


async def _home(db, hero) -> dict:
    return await db.character_homes.find_one({"address": ADDRESS, "characterId": hero})


async def _vault(db) -> dict:
    return await db.player_vaults.find_one({"address": ADDRESS})


async def test_vault_and_home_trade_both_ways(db, hero):
    dagger = _new_instance("dagger_1", "pool")
    await _set(db, hero, vault_items=[dagger], vault_balances={"wood_1": 5})

    assert await storage.check_out_item_instance(ADDRESS, hero, dagger["instanceId"]) is not None
    assert await storage.bulk_move_vault(ADDRESS, hero, [], [{"id": "wood_1", "amount": 3}]) is not None
    home = await _home(db, hero)
    assert [(i["instanceId"], i["location"]) for i in home["items"]] == [(dagger["instanceId"], "home")]
    assert home["itemBalances"] == {"wood_1": 3}

    assert await storage.check_in_item_instance(ADDRESS, hero, dagger["instanceId"]) is not None
    assert await storage.check_in_item_balance(ADDRESS, hero, "wood_1", 3) is not None
    vault = await _vault(db)
    assert [(i["instanceId"], i["location"]) for i in vault["items"]] == [(dagger["instanceId"], "pool")]
    assert vault["itemBalances"] == {"wood_1": 5}


async def test_vault_and_home_are_out_of_reach_on_an_adventure(db, hero):
    at_home = _new_instance("dagger_1", "home")
    in_vault = _new_instance("dagger_1", "pool")
    await _set(db, hero, in_adventure=True, home_items=[at_home], home_balances={"wood_1": 2},
               vault_items=[in_vault], vault_balances={"wood_1": 2})

    for move in (
        storage.check_out_item_instance(ADDRESS, hero, in_vault["instanceId"]),
        storage.check_out_item_balance(ADDRESS, hero, "wood_1", 1),
        storage.bulk_move_vault(ADDRESS, hero, [in_vault["instanceId"]], []),
        storage.check_in_item_instance(ADDRESS, hero, at_home["instanceId"]),
        storage.check_in_item_balance(ADDRESS, hero, "wood_1", 1),
        storage.move_all_storage_to_bags(ADDRESS, hero, "home"),
    ):
        with pytest.raises(ValueError, match="not allowed"):
            await move
    assert [i["instanceId"] for i in (await _home(db, hero))["items"]] == [at_home["instanceId"]]
    assert [i["instanceId"] for i in (await _vault(db))["items"]] == [in_vault["instanceId"]]


async def test_only_home_items_go_to_the_vault(db, hero):
    packed = _new_instance("dagger_1", "backpack")
    await _set(db, hero)
    await db.characters.update_one({"address": ADDRESS, "id": hero}, {"$push": {"gear.items": packed}})

    assert await storage.check_in_item_instance(ADDRESS, hero, packed["instanceId"]) is None
