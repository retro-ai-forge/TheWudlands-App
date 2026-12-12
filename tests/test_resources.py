"""
Exercises stackable item-balance storage in backend.players: the per-character
crafting staging area (characters.crafting.itemBalances) and the player's shared
vault (player_vaults.itemBalances, the unified pool for every stackable item).
"""

import pytest

from backend.character import Character
from backend.db import get_database
from backend import players
from backend.players import add_character, get_player, grant_home_starter_kit
from backend.resources_catalog import resolve_trapping_options

TEST_ADDRESS = "5TestResourcesAddress"


async def grant_item_balance(address: str, item_id: str, amount: int):
    """Put `amount` of an item into the player's shared vault (tracked items
    as new instances, the rest as a stacked count); the updated player."""
    if amount <= 0:
        raise ValueError("amount must be positive")
    db = get_database()
    if players._is_tracked_item(item_id):
        update = {"$push": {"items": {"$each": [players._new_instance(item_id) for _ in range(amount)]}}}
    else:
        update = {"$inc": {f"itemBalances.{item_id}": amount}}
    await db.player_vaults.update_one({"address": address}, update, upsert=True)
    return await get_player(address)


async def grant_character_item_balance(address: str, character_id: str, item_id: str, amount: int):
    """Add to a character's crafting staging balances; the updated player,
    None for an unknown character."""
    if amount <= 0:
        raise ValueError("amount must be positive")
    db = get_database()
    result = await db.characters.update_one(
        {"address": address, "id": character_id},
        {"$inc": {f"crafting.itemBalances.{item_id}": amount}},
    )
    if result.modified_count == 0:
        return None
    return await get_player(address)

# Every collection a test player's data can land in (docs/DEVELOPERS.md, the collections).
_PLAYER_COLLECTIONS = (
    "characters",
    "player_characters",
    "player_vaults",
    "character_homes",
    "character_camp",
    "character_blueprints",
)


async def _purge_player(db) -> None:
    for name in _PLAYER_COLLECTIONS:
        await db[name].delete_many({"address": TEST_ADDRESS})


async def _new_character(db) -> Character:
    await _purge_player(db)
    await get_player(TEST_ADDRESS)
    character = Character(first_name="Test", last_name="Hero")
    await add_character(TEST_ADDRESS, character)
    return character


async def _vault_balances(db) -> dict:
    vault = await db.player_vaults.find_one({"address": TEST_ADDRESS}) or {}
    return vault.get("itemBalances", {})


@pytest.mark.asyncio
async def test_grant_character_item_balance_accumulates_on_a_character(mongodb_uri):
    db = get_database()
    try:
        character = await _new_character(db)

        await grant_character_item_balance(TEST_ADDRESS, character.id, "wood_1", 10)
        player = await grant_character_item_balance(TEST_ADDRESS, character.id, "wood_1", 5)

        assert player is not None
        stored = next(c for c in player.characters if c["id"] == character.id)
        assert stored["crafting"]["itemBalances"]["wood_1"] == 15
    finally:
        await _purge_player(db)


@pytest.mark.asyncio
async def test_vault_grant_is_independent_of_characters(mongodb_uri):
    db = get_database()
    try:
        character = await _new_character(db)

        await grant_character_item_balance(TEST_ADDRESS, character.id, "herbs_1", 3)
        await grant_item_balance(TEST_ADDRESS, "herbs_1", 7)

        assert (await _vault_balances(db))["herbs_1"] == 7
        char_doc = await db.characters.find_one({"address": TEST_ADDRESS, "id": character.id})
        assert char_doc["crafting"]["itemBalances"]["herbs_1"] == 3
    finally:
        await _purge_player(db)


@pytest.mark.asyncio
async def test_grants_reject_non_positive_amounts(mongodb_uri):
    # Item-id validation lives in the character-creation route (it checks each
    # pick against the profession's trapping pool); these grant helpers trust
    # their caller and only guard the amount.
    db = get_database()
    try:
        character = await _new_character(db)

        with pytest.raises(ValueError):
            await grant_character_item_balance(TEST_ADDRESS, character.id, "wood_1", 0)
        with pytest.raises(ValueError):
            await grant_item_balance(TEST_ADDRESS, "wood_1", -1)
    finally:
        await _purge_player(db)


@pytest.mark.asyncio
async def test_trapping_selection_grants_land_in_the_vault(mongodb_uri):
    # Mirrors the create-character route: a starter-kit pick is granted into
    # the player's shared vault, not onto the character.
    db = get_database()
    try:
        await _new_character(db)

        options = resolve_trapping_options(["farmer"])
        tier1_item = next(item for item in options.items if item.tier == 1)

        await grant_item_balance(TEST_ADDRESS, tier1_item.id, options.tier_pools[1])

        assert (await _vault_balances(db))[tier1_item.id] == options.tier_pools[1]
    finally:
        await _purge_player(db)


def test_resolve_trapping_options_scales_with_profession_count():
    one = resolve_trapping_options(["farmer"])
    assert one.tier_pools == {1: 15}
    assert all(item.tier == 1 for item in one.items)

    two = resolve_trapping_options(["farmer", "blacksmith"])
    assert two.tier_pools == {1: 30, 2: 15}

    three = resolve_trapping_options(["farmer", "blacksmith", "scribe"])
    assert three.tier_pools == {1: 45, 2: 30, 3: 8}


def test_resolve_trapping_options_rejects_unknown_profession():
    with pytest.raises(ValueError):
        resolve_trapping_options(["not_a_real_profession"])


@pytest.mark.asyncio
async def test_starter_kit_lands_in_the_character_home_not_the_vault(mongodb_uri):
    db = get_database()
    try:
        character = await _new_character(db)

        await grant_home_starter_kit(TEST_ADDRESS, character.id, {"wood_1": 6, "hide_1": 4, "anvil_1": 1})

        home = await db.character_homes.find_one({"address": TEST_ADDRESS, "characterId": character.id})
        assert home["itemBalances"] == {"wood_1": 6, "hide_1": 4}
        # A condition-tracked station arrives as one new instance at home.
        assert [(i["itemId"], i["location"]) for i in home["items"]] == [("anvil_1", "home")]
        assert await _vault_balances(db) == {}
    finally:
        await _purge_player(db)
