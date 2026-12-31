"""
Equipping and unequipping (backend/equipment.py): an item goes onto body
slots from the character's bags, home or camp, or the shared vault, and off
again into a bag, home or camp. A worn backpack, saddlepack or cart takes
what it holds along, a mount or companion the gear in its own slots. The
transfer rules (backend.players._TRANSFER_RULES) decide what is in reach:
home and vault only off an adventure, camp only resting on one.

Real database (MONGODB_URI).
"""

import pytest

from backend import equipment, item_condition, items_catalog
from backend.character import Character
from backend.players import _new_instance, add_character, get_player

ADDRESS = "5TestEquipment"
ROPE_SLOTS = items_catalog.ITEM_FAMILIES_BY_ID["rope"].equip_slots[0]
COLLECTIONS = (
    "characters", "player_characters", "player_vaults", "character_homes",
    "character_camp", "character_blueprints", "soul_slots", "active_players",
)


async def _purge(db) -> None:
    for name in COLLECTIONS:
        await db[name].delete_many({"address": ADDRESS})
    await db.player_skies.delete_one({"_id": ADDRESS})


async def _new_character(first_name: str, slot: int = 0) -> str:
    character = Character(first_name=first_name, last_name="Test", slot_number=slot)
    await add_character(ADDRESS, character)
    return character.id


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
    return await _new_character("Gear")


def _worn(item_id: str, *slots: str) -> dict:
    return {**_new_instance(item_id, "body"), "slotRef": list(slots)}


async def _give(db, character_id: str, *, items=(), bags=None, availability=None) -> None:
    update = {"gear.items": list(items)}
    for bag, balances in (bags or {}).items():
        update[f"gear.itemBalances.{bag}"] = balances
    for key, value in (availability or {}).items():
        update[f"availability.{key}"] = value
    await db.characters.update_one({"address": ADDRESS, "id": character_id}, {"$set": update})


async def _store(db, storage: str, character_id: str, *, items=(), balances=None) -> None:
    collection = {"home": db.character_homes, "camp": db.character_camp}[storage]
    await collection.update_one(
        {"address": ADDRESS, "characterId": character_id},
        {"$set": {"items": list(items), "itemBalances": balances or {}}},
        upsert=True,
    )


async def _vault(db, *, items=(), balances=None) -> None:
    await db.player_vaults.update_one(
        {"address": ADDRESS}, {"$set": {"items": list(items), "itemBalances": balances or {}}}, upsert=True
    )


async def _gear(db, character_id: str) -> dict:
    return (await db.characters.find_one({"address": ADDRESS, "id": character_id}))["gear"]


async def _body(db, character_id: str) -> dict:
    """What the character wears: item id -> slots (and quantity for a stack)."""
    out = {}
    for item in (await _gear(db, character_id))["items"]:
        if item["location"] == "body":
            out[item["itemId"]] = (sorted(item["slotRef"]), item.get("quantity"))
    return out


async def _storage(db, storage: str, character_id: str) -> dict:
    collection = {"home": db.character_homes, "camp": db.character_camp}[storage]
    return (await collection.find_one({"address": ADDRESS, "characterId": character_id})) or {}


async def _vault_doc(db) -> dict:
    return (await db.player_vaults.find_one({"address": ADDRESS})) or {}


def _ids(items) -> list:
    return sorted(i["itemId"] for i in items)


def _balances(balances: dict) -> dict:
    return {k: v for k, v in (balances or {}).items() if v}


# --- items -------------------------------------------------------------------


async def test_an_item_goes_from_the_vault_onto_a_hand_and_home_again(db, hero):
    dagger = _new_instance("dagger_1", "pool")
    await _vault(db, items=[dagger])

    player = await equipment.equip_item_from_pool(ADDRESS, hero, dagger["instanceId"], ["Right Hand"])

    assert player is not None and [c["id"] for c in player.characters] == [hero]
    assert await _body(db, hero) == {"dagger_1": (["Right Hand"], None)}
    assert (await _vault_doc(db))["items"] == []

    assert await equipment.unequip_item(ADDRESS, hero, dagger["instanceId"], "home") is not None
    assert await _body(db, hero) == {}
    home_items = (await _storage(db, "home", hero))["items"]
    assert [(i["instanceId"], i["location"], i["slotRef"]) for i in home_items] == [(dagger["instanceId"], "home", [])]


async def test_an_item_goes_from_home_onto_the_body_and_into_the_backpack(db, hero):
    dagger = _new_instance("dagger_1", "home")
    await _give(db, hero, items=[_worn("backpack_1", "Back")])
    await _store(db, "home", hero, items=[dagger])

    assert await equipment.equip_item(ADDRESS, hero, dagger["instanceId"], ["Left Hand"]) is not None
    assert (await _storage(db, "home", hero))["items"] == []
    assert (await _body(db, hero))["dagger_1"] == (["Left Hand"], None)

    assert await equipment.unequip_item(ADDRESS, hero, dagger["instanceId"], "backpack") is not None
    packed = [i for i in (await _gear(db, hero))["items"] if i["instanceId"] == dagger["instanceId"]]
    assert [(i["location"], i["slotRef"]) for i in packed] == [("backpack", [])]


async def test_a_worn_item_moves_to_another_of_its_slots(db, hero):
    dagger = _worn("dagger_1", "Right Hand")
    await _give(db, hero, items=[dagger])

    assert await equipment.equip_item(ADDRESS, hero, dagger["instanceId"], ["Girdle"]) is not None
    assert await _body(db, hero) == {"dagger_1": (["Girdle"], None)}


async def test_a_broken_thing_goes_into_no_slot_but_still_comes_off(db, hero):
    broken = {"quality": item_condition.BROKEN}
    dagger, helmet = {**_new_instance("dagger_1", "home"), **broken}, {**_new_instance("metal_head_armor_1", "pool"), **broken}
    worn, horse = {**_worn("dagger_1", "Right Hand"), **broken}, {**_new_instance("steed_mount_1", "home"), **broken}
    backpack = {**_new_instance("backpack_1", "home"), **broken}
    await _give(db, hero, items=[worn])
    await _store(db, "home", hero, items=[dagger, horse, backpack])
    await _vault(db, items=[helmet])

    with pytest.raises(ValueError, match="Broken: only good for salvage"):
        await equipment.equip_item(ADDRESS, hero, dagger["instanceId"], ["Left Hand"])
    with pytest.raises(ValueError, match="Broken: only good for salvage"):
        await equipment.equip_item_from_pool(ADDRESS, hero, helmet["instanceId"], ["Head"])
    with pytest.raises(ValueError, match="Broken: only good for salvage"):
        await equipment.equip_item(ADDRESS, hero, backpack["instanceId"], ["Back"])
    with pytest.raises(ValueError, match="Broken: only good for salvage"):  # it broke in the hand: no other slot either
        await equipment.equip_item(ADDRESS, hero, worn["instanceId"], ["Girdle"])
    assert await equipment.equip_item(ADDRESS, hero, horse["instanceId"], ["Mount"]) is not None  # dying, it still carries
    assert await equipment.unequip_item(ADDRESS, hero, worn["instanceId"], "home") is not None
    assert _ids((await _storage(db, "home", hero))["items"]) == ["backpack_1", "dagger_1", "dagger_1"]


async def test_a_two_handed_item_takes_both_hands(db, hero):
    sword = _new_instance("greatsword_1", "home")
    dagger = _new_instance("dagger_1", "home")
    await _store(db, "home", hero, items=[sword, dagger])

    with pytest.raises(ValueError, match="must be equipped into one of"):
        await equipment.equip_item(ADDRESS, hero, sword["instanceId"], ["Left Hand"])
    assert await equipment.equip_item(ADDRESS, hero, sword["instanceId"], ["Right Hand", "Left Hand"]) is not None
    with pytest.raises(ValueError, match="Left Hand is taken"):
        await equipment.equip_item(ADDRESS, hero, dagger["instanceId"], ["Left Hand"])
    assert _ids((await _storage(db, "home", hero))["items"]) == ["dagger_1"]


async def test_mount_and_companion_gear_need_their_animal(db, hero):
    saddle = _new_instance("saddle_1", "home")
    charm = _new_instance("flying_charm_1", "home")
    await _store(db, "home", hero, items=[saddle, charm])

    with pytest.raises(ValueError, match="Equip a mount first"):
        await equipment.equip_item(ADDRESS, hero, saddle["instanceId"], ["Saddle"])
    with pytest.raises(ValueError, match="Equip a companion first"):
        await equipment.equip_item(ADDRESS, hero, charm["instanceId"], ["Charm"])

    await _give(db, hero, items=[_worn("steed_mount_1", "Mount")])
    assert await equipment.equip_item(ADDRESS, hero, saddle["instanceId"], ["Saddle"]) is not None


async def test_only_one_backpack_is_worn_at_a_time(db, hero):
    second = _new_instance("backpack_1", "pool")
    await _give(db, hero, items=[_worn("backpack_1", "Back")])
    await _vault(db, items=[second])

    with pytest.raises(ValueError, match="already wears a backpack"):
        await equipment.equip_item_from_pool(ADDRESS, hero, second["instanceId"], ["Back"])
    assert len((await _vault_doc(db))["items"]) == 1


async def test_a_missing_item_is_none(db, hero):
    assert await equipment.equip_item(ADDRESS, hero, "no-such-instance", ["Left Hand"]) is None
    assert await equipment.equip_item_from_pool(ADDRESS, hero, "no-such-instance", ["Left Hand"]) is None
    assert await equipment.unequip_item(ADDRESS, hero, "no-such-instance", "home") is None


# --- units of a balance ---------------------------------------------------------


async def test_units_of_a_balance_become_one_worn_stack_and_go_back(db, hero):
    await _give(db, hero, items=[_worn("backpack_1", "Back")], bags={"backpack": {"chalk_1": 5}})

    assert await equipment.equip_item(ADDRESS, hero, "chalk_1", ["Left Hand"], amount=3, from_location="backpack") is not None
    assert (await _body(db, hero))["chalk_1"] == (["Left Hand"], 3)
    assert _balances((await _gear(db, hero))["itemBalances"]["backpack"]) == {"chalk_1": 2}

    # More of the same into the same hand joins the stack.
    assert await equipment.equip_item(ADDRESS, hero, "chalk_1", ["Left Hand"], amount=2, from_location="backpack") is not None
    assert (await _body(db, hero))["chalk_1"] == (["Left Hand"], 5)
    assert _balances((await _gear(db, hero))["itemBalances"]["backpack"]) == {}

    stack = next(i for i in (await _gear(db, hero))["items"] if i["itemId"] == "chalk_1")
    assert await equipment.unequip_item(ADDRESS, hero, stack["instanceId"], "home", amount=2) is not None
    assert (await _body(db, hero))["chalk_1"] == (["Left Hand"], 3)
    assert _balances((await _storage(db, "home", hero))["itemBalances"]) == {"chalk_1": 2}

    assert await equipment.unequip_item(ADDRESS, hero, stack["instanceId"], "home") is not None
    assert "chalk_1" not in await _body(db, hero)
    assert _balances((await _storage(db, "home", hero))["itemBalances"]) == {"chalk_1": 5}


async def test_a_full_stack_takes_no_more(db, hero):
    stack = {**_worn("chalk_1", "Left Hand"), "quality": None, "quantity": 10}
    await _give(db, hero, items=[stack], bags={"backpack": {"chalk_1": 4}})

    with pytest.raises(ValueError, match="Stack is full"):
        await equipment.equip_item(ADDRESS, hero, "chalk_1", ["Left Hand"], amount=2, from_location="backpack")
    assert _balances((await _gear(db, hero))["itemBalances"]["backpack"]) == {"chalk_1": 4}


async def test_joining_a_stack_never_touches_another_character(db, hero):
    # Both heroes of one player carry chalk; only the one equipping changes.
    other = await _new_character("Other", slot=1)
    await _give(db, other, items=[_worn("backpack_1", "Back")], bags={"backpack": {"chalk_1": 6}})
    stack = {**_worn("chalk_1", "Right Hand"), "quality": None, "quantity": 1}
    await _give(db, hero, items=[_worn("backpack_1", "Back"), stack], bags={"backpack": {"chalk_1": 6}})
    before = await _gear(db, other)

    assert await equipment.equip_item(ADDRESS, hero, "chalk_1", ["Right Hand"], amount=4, from_location="backpack") is not None

    assert await _gear(db, other) == before
    assert (await _body(db, hero))["chalk_1"] == (["Right Hand"], 5)
    assert _balances((await _gear(db, hero))["itemBalances"]["backpack"]) == {"chalk_1": 2}


async def test_a_single_unit_item_goes_back_to_its_balance(db, hero):
    await _store(db, "home", hero, balances={"tinderbox_1": 1})

    assert await equipment.equip_item(ADDRESS, hero, "tinderbox_1", ["Girdle"], from_location="home") is not None
    assert (await _body(db, hero))["tinderbox_1"] == (["Girdle"], None)
    assert _balances((await _storage(db, "home", hero))["itemBalances"]) == {}

    worn = next(i for i in (await _gear(db, hero))["items"] if i["itemId"] == "tinderbox_1")
    assert await equipment.unequip_item(ADDRESS, hero, worn["instanceId"], "home") is not None
    assert await _body(db, hero) == {}
    assert _balances((await _storage(db, "home", hero))["itemBalances"]) == {"tinderbox_1": 1}
    assert (await _storage(db, "home", hero))["items"] == []


async def test_units_come_straight_from_the_vault(db, hero):
    await _vault(db, balances={"metal_spikes_1": 7})

    assert await equipment.equip_item_from_pool(ADDRESS, hero, "metal_spikes_1", ["Side"], amount=4) is not None
    assert (await _body(db, hero))["metal_spikes_1"] == (["Side"], 4)
    assert _balances((await _vault_doc(db))["itemBalances"]) == {"metal_spikes_1": 3}


# --- what goes along ------------------------------------------------------------


async def test_a_backpack_taken_home_takes_its_contents(db, hero):
    backpack = _worn("backpack_1", "Back")
    dagger = _new_instance("dagger_1", "backpack")
    await _give(db, hero, items=[backpack, dagger], bags={"backpack": {"chalk_1": 3}})

    assert await equipment.unequip_item(ADDRESS, hero, backpack["instanceId"], "home") is not None

    gear = await _gear(db, hero)
    assert gear["items"] == [] and _balances(gear["itemBalances"]["backpack"]) == {}
    home = await _storage(db, "home", hero)
    assert sorted((i["itemId"], i["location"], tuple(i["slotRef"])) for i in home["items"]) == [
        ("backpack_1", "home", ()), ("dagger_1", "home", ()),
    ]
    assert _balances(home["itemBalances"]) == {"chalk_1": 3}


async def test_a_mount_taken_home_takes_its_gear_and_their_contents(db, hero):
    mount = _worn("steed_mount_1", "Mount")
    saddlepack = _worn("saddlepack_1", "Saddlepack")
    cart = _worn("cart_1", "Hitch")
    packed = _new_instance("dagger_1", "saddlepack")
    sword = _worn("greatsword_1", "Left Hand", "Right Hand")
    await _give(
        db, hero, items=[mount, saddlepack, cart, packed, sword],
        bags={"saddlepack": {"chalk_1": 2}, "cart": {"wood_1": 5}},
    )

    assert await equipment.unequip_item(ADDRESS, hero, mount["instanceId"], "home") is not None

    assert await _body(db, hero) == {"greatsword_1": (["Left Hand", "Right Hand"], None)}
    gear = await _gear(db, hero)
    assert _balances(gear["itemBalances"]["saddlepack"]) == {} and _balances(gear["itemBalances"]["cart"]) == {}
    home = await _storage(db, "home", hero)
    assert _ids(home["items"]) == ["cart_1", "dagger_1", "saddlepack_1", "steed_mount_1"]
    assert all(i["location"] == "home" and i["slotRef"] == [] for i in home["items"])
    assert _balances(home["itemBalances"]) == {"chalk_1": 2, "wood_1": 5}


async def test_a_container_or_animal_goes_only_home_or_to_camp(db, hero):
    backpack = _worn("backpack_1", "Back")
    await _give(db, hero, items=[backpack, _worn("saddlepack_1", "Saddlepack"), _worn("steed_mount_1", "Mount")])

    with pytest.raises(ValueError, match="only to home or camp"):
        await equipment.unequip_item(ADDRESS, hero, backpack["instanceId"], "saddlepack")


async def test_a_bag_takes_only_what_fits(db, hero):
    sword = _worn("greatsword_1", "Left Hand", "Right Hand")
    await _give(db, hero, items=[_worn("backpack_1", "Back"), sword], bags={"backpack": {"chalk_1": 10}})

    with pytest.raises(ValueError, match="Backpack is full"):
        await equipment.unequip_item(ADDRESS, hero, sword["instanceId"], "backpack")
    with pytest.raises(ValueError, match="No saddlepack equipped"):
        await equipment.unequip_item(ADDRESS, hero, sword["instanceId"], "saddlepack")


# --- what is in reach -------------------------------------------------------------


async def test_home_and_vault_are_out_of_reach_on_an_adventure(db, hero):
    at_home = _new_instance("dagger_1", "home")
    in_vault = _new_instance("dagger_1", "pool")
    worn = _worn("sickle_1", "Right Hand")
    await _give(db, hero, items=[worn], availability={"inAdventure": True})
    await _store(db, "home", hero, items=[at_home])
    await _vault(db, items=[in_vault])

    with pytest.raises(ValueError, match="from home to body not allowed"):
        await equipment.equip_item(ADDRESS, hero, at_home["instanceId"], ["Left Hand"])
    with pytest.raises(ValueError, match="from vault to body not allowed"):
        await equipment.equip_item_from_pool(ADDRESS, hero, in_vault["instanceId"], ["Left Hand"])
    with pytest.raises(ValueError, match="from body to home not allowed"):
        await equipment.unequip_item(ADDRESS, hero, worn["instanceId"], "home")
    assert await _body(db, hero) == {"sickle_1": (["Right Hand"], None)}


async def test_camp_is_in_reach_only_resting_on_an_adventure(db, hero):
    at_camp = _new_instance("dagger_1", "camp")
    await _give(db, hero, availability={"inAdventure": True, "resting": False})
    await _store(db, "camp", hero, items=[at_camp])

    with pytest.raises(ValueError, match="from camp to body not allowed"):
        await equipment.equip_item(ADDRESS, hero, at_camp["instanceId"], ["Left Hand"])

    await _give(db, hero, availability={"inAdventure": True, "resting": True})
    assert await equipment.equip_item(ADDRESS, hero, at_camp["instanceId"], ["Left Hand"]) is not None
    assert await equipment.unequip_item(ADDRESS, hero, at_camp["instanceId"], "camp") is not None
    assert _ids((await _storage(db, "camp", hero))["items"]) == ["dagger_1"]


@pytest.mark.parametrize("destination", [None, "pool", "vault", "body", "nowhere"])
async def test_an_unequipped_item_needs_a_real_destination(db, hero, destination):
    worn = _worn("dagger_1", "Right Hand")
    await _give(db, hero, items=[worn])

    with pytest.raises(ValueError):
        await equipment.unequip_item(ADDRESS, hero, worn["instanceId"], destination)
    assert await _body(db, hero) == {"dagger_1": (["Right Hand"], None)}
