"""
What may go into a bag and how much (players._bag_refusal and the room in a
worn bag, used by every move in backend/storage.py and backend/equipment.py):
bags, mounts and companions go into none; a backpack or saddlepack takes only
what is backpackable, the cart a ladder too; Pack all and a bulk move pack as
much as fits and leave the rest. Also the vault's Destroy.

Real database (MONGODB_URI).
"""

import pytest

from backend import storage
from backend.character import Character
from backend.players import _bag_refusal, _new_instance, add_character, get_player

ADDRESS = "5TestBagRules"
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
    character = Character(first_name="Bag", last_name="Test")
    await add_character(ADDRESS, character)
    return character.id


def _worn(item_id: str, slot: str) -> dict:
    return {**_new_instance(item_id, "body"), "slotRef": [slot]}


async def _set(db, hero, *, worn=(), bags=None, home_items=(), home_balances=None):
    await db.characters.update_one(
        {"address": ADDRESS, "id": hero},
        {"$set": {"availability.inAdventure": False, "gear.items": list(worn), "gear.itemBalances": bags or {}}},
    )
    await db.character_homes.update_one(
        {"address": ADDRESS, "characterId": hero},
        {"$set": {"items": list(home_items), "itemBalances": home_balances or {}}}, upsert=True,
    )


async def _gear(db, hero) -> dict:
    return (await db.characters.find_one({"address": ADDRESS, "id": hero}))["gear"]


async def _home(db, hero) -> dict:
    return await db.character_homes.find_one({"address": ADDRESS, "characterId": hero})


def test_what_goes_into_which_bag():
    assert _bag_refusal("steed_mount", "cart") == "A steed_mount goes only to home or camp"
    assert _bag_refusal("fey_companion", "saddlepack") == "A fey_companion goes only to home or camp"
    assert _bag_refusal("backpack", "cart") == "A backpack goes only to home or camp"
    assert _bag_refusal("ladder", "backpack") == "A ladder doesn't fit in a backpack"
    assert _bag_refusal("ladder", "cart") is None
    assert _bag_refusal("dagger", "backpack") is None


def test_a_full_bag_still_fills_its_last_stack():
    assert storage._units_that_fit("wood_1", have=3, free_slots=0, wanted=50) == 37
    assert storage._units_that_fit("wood_1", have=0, free_slots=2, wanted=100) == 80
    assert storage._units_that_fit("wood_1", have=40, free_slots=-1, wanted=5) == 0


async def test_a_mount_goes_into_no_bag_and_a_ladder_only_into_the_cart(db, hero):
    mount = _new_instance("steed_mount_1", "home")
    ladder = _new_instance("ladder_1", "home")
    await _set(db, hero, worn=[_worn("backpack_2", "Back"), _worn("cart_2", "Hitch")], home_items=[mount, ladder])

    with pytest.raises(ValueError, match="goes only to home or camp"):
        await storage.move_item(ADDRESS, hero, mount["instanceId"], "home", "cart")
    with pytest.raises(ValueError, match="doesn't fit in a backpack"):
        await storage.move_item(ADDRESS, hero, ladder["instanceId"], "home", "backpack")
    assert await storage.move_item(ADDRESS, hero, ladder["instanceId"], "home", "cart") is not None
    with pytest.raises(ValueError, match="doesn't fit in a backpack"):
        await storage.move_item(ADDRESS, hero, ladder["instanceId"], "cart", "backpack")

    gear = await _gear(db, hero)
    assert [i["location"] for i in gear["items"] if i["instanceId"] == ladder["instanceId"]] == ["cart"]
    assert [i["instanceId"] for i in (await _home(db, hero))["items"]] == [mount["instanceId"]]


async def test_pack_all_leaves_what_no_bag_takes(db, hero):
    mount = _new_instance("steed_mount_1", "home")
    ladder = _new_instance("ladder_1", "home")
    await _set(db, hero, worn=[_worn("backpack_2", "Back"), _worn("cart_1", "Hitch")],
               home_items=[mount, ladder], home_balances={"wood_1": 50})

    assert await storage.move_all_storage_to_bags(ADDRESS, hero, "home") is not None

    gear = await _gear(db, hero)
    assert [i["location"] for i in gear["items"] if i["instanceId"] == ladder["instanceId"]] == ["cart"]
    assert gear["itemBalances"]["cart"] == {"wood_1": 50}  # the cart first: 4 slots ladder, 2 slots wood
    home = await _home(db, hero)
    assert [i["instanceId"] for i in home["items"]] == [mount["instanceId"]]
    assert home["itemBalances"] == {}


async def test_a_bulk_move_packs_as_much_as_fits(db, hero):
    await _set(db, hero, worn=[_worn("backpack_1", "Back")], bags={"backpack": {"wood_1": 10}},
               home_balances={"wood_1": 200})

    # backpack_1 has 4 slots of 40 wood: 150 more beside the 10.
    assert await storage.bulk_move_storage(
        ADDRESS, hero, "home", "backpack", [], [{"id": "wood_1", "amount": 200}]
    ) is not None

    assert (await _gear(db, hero))["itemBalances"]["backpack"] == {"wood_1": 160}
    assert (await _home(db, hero))["itemBalances"] == {"wood_1": 50}
    with pytest.raises(ValueError, match="No cart equipped"):
        await storage.bulk_move_storage(ADDRESS, hero, "home", "cart", [], [{"id": "wood_1", "amount": 1}])


async def test_stacks_move_between_bags(db, hero):
    await _set(db, hero, worn=[_worn("backpack_1", "Back"), _worn("cart_1", "Hitch")],
               bags={"backpack": {"wood_1": 30}})

    assert await storage.move_balance(ADDRESS, hero, "wood_1", 30, "backpack", "cart") is not None
    balances = (await _gear(db, hero))["itemBalances"]
    assert balances["backpack"] == {}
    assert balances["cart"] == {"wood_1": 30}

    assert await storage.move_balance(ADDRESS, hero, "wood_1", 31, "cart", "backpack") is None
    with pytest.raises(ValueError, match="No saddlepack equipped"):
        await storage.move_balance(ADDRESS, hero, "wood_1", 1, "cart", "saddlepack")


async def test_destroying_in_the_vault(db, hero):
    dagger = _new_instance("dagger_1", "pool")
    kept = _new_instance("dagger_1", "pool")
    await db.player_vaults.update_one(
        {"address": ADDRESS}, {"$set": {"items": [dagger, kept], "itemBalances": {"wood_1": 5}}}, upsert=True
    )

    assert await storage.destroy_item_instance(ADDRESS, hero, dagger["instanceId"]) is not None
    assert await storage.destroy_item_instance(ADDRESS, hero, dagger["instanceId"]) is None
    assert await storage.destroy_item_balance(ADDRESS, hero, "wood_1", 5) is not None
    assert await storage.destroy_item_balance(ADDRESS, hero, "wood_1", 1) is None

    vault = await db.player_vaults.find_one({"address": ADDRESS})
    assert [i["instanceId"] for i in vault["items"]] == [kept["instanceId"]]
    assert vault["itemBalances"] == {}
