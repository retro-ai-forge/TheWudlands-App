"""
Exercises the player and character storage in backend.players: characters
stay when the player goes offline (active_players is separate), Legend on
read, crafting chains, worn tools, and saving a new character.
"""

from datetime import datetime, timedelta, timezone

import pytest

from backend import item_condition, legend
from backend.active_players import mark_active, remove_active_player
from backend.character import Character
from backend.db import get_database
from backend.crafting import CraftRefused, finish_craft, start_craft
from backend.players import _is_tracked_item, _new_instance, add_character, get_player

TEST_ADDRESS = "5TestPlayerAddress"
CRAFT_TEST_ADDRESS = "5TestCraftChainAddress"

# Every collection a player's data lives in (docs/DEVELOPERS.md, the
# collections): cleanup sweeps each of them, or a failed run leaves characters
# behind that break the next run's "starts empty" assumptions.
_PLAYER_COLLECTIONS = (
    "characters",
    "player_characters",
    "player_vaults",
    "character_homes",
    "character_camp",
    "character_blueprints",
    "active_players",
)


async def _purge_player(db, address: str) -> None:
    for name in _PLAYER_COLLECTIONS:
        await db[name].delete_many({"address": address})


@pytest.mark.asyncio
async def test_characters_persist_after_active_player_is_removed(mongodb_uri):
    db = get_database()
    await _purge_player(db, TEST_ADDRESS)
    try:
        player = await get_player(TEST_ADDRESS)
        assert player.address == TEST_ADDRESS
        assert player.characters == []

        # Calling it again (simulating a second login) must not invent
        # characters out of nothing.
        again = await get_player(TEST_ADDRESS)
        assert again.characters == []

        with_char = await add_character(
            TEST_ADDRESS, Character(first_name="Test", last_name="Hero", slot_number=1)
        )
        with_char = await add_character(
            TEST_ADDRESS, Character(first_name="Second", last_name="Hero", slot_number=2)
        )
        assert with_char is not None
        assert len(with_char.characters) == 2
        # Characters come back in no guaranteed order (the UI places them by
        # slotNumber), so compare by name.
        assert sorted(c["firstName"] for c in with_char.characters) == ["Second", "Test"]

        # Simulate the active-session ending (logout).
        await mark_active(TEST_ADDRESS, force=True)
        await remove_active_player(TEST_ADDRESS)

        # The permanent record - and its characters - must still be there.
        fetched = await get_player(TEST_ADDRESS)
        assert fetched is not None
        assert len(fetched.characters) == 2
    finally:
        await _purge_player(db, TEST_ADDRESS)


@pytest.mark.asyncio
async def test_a_new_character_has_every_legend_name_and_a_partial_one_reads_whole(mongodb_uri):
    db = get_database()
    await _purge_player(db, TEST_ADDRESS)
    try:
        await get_player(TEST_ADDRESS)
        player = await add_character(
            TEST_ADDRESS, Character(first_name="Legend", last_name="Test", slot_number=1)
        )
        char = player.characters[0]
        assert char["legend"] == legend.default_legend()
        assert len(char["legend"]) == 20 and "mercy" in char["legend"]
        assert not any(k.startswith("meta_") for k in char["legend"])

        # A legend missing names (one added to the game later) reads back
        # with every name, keeping what it had: no migration needed.
        await db.characters.update_one(
            {"address": TEST_ADDRESS, "id": char["id"]},
            {"$set": {"legend": {"mercy": 7}}},
        )
        fetched = await get_player(TEST_ADDRESS)
        read = fetched.characters[0]["legend"]
        assert read["mercy"] == 7 and read["cruelty"] == 0
        assert set(read) == set(legend.LEGEND_KEYS)
    finally:
        await _purge_player(db, TEST_ADDRESS)


async def _setup_craft_character(db, item_balances=None, blueprints=()) -> str:
    """
    Fresh player + one character for the full-chain-auto-crafting tests
    below - seeds the character's home storage (character_homes.itemBalances, the
    unified pool for raw materials, processed materials and flat-count tools
    alike) that start_craft draws the shortfall from. Returns the new
    character's id.
    """
    await _purge_player(db, CRAFT_TEST_ADDRESS)
    await get_player(CRAFT_TEST_ADDRESS)
    player = await add_character(CRAFT_TEST_ADDRESS, Character(first_name="Crafter", last_name="Test"))
    character_id = player.characters[-1]["id"]
    # Crafting works from the character's home storage (not the vault). A
    # condition-tracked item (a crafting station like the anvil) goes in as
    # an item instance, everything else as a stacked count.
    balances = {i: n for i, n in (item_balances or {}).items() if not _is_tracked_item(i)}
    items = [_new_instance(i, "home") for i, n in (item_balances or {}).items() if _is_tracked_item(i) for _ in range(n)]
    await db.character_homes.update_one(
        {"address": CRAFT_TEST_ADDRESS, "characterId": character_id},
        {"$set": {"items": items, "itemBalances": balances}},
        upsert=True,
    )
    if blueprints:
        await db.character_blueprints.update_one(
            {"address": CRAFT_TEST_ADDRESS, "characterId": character_id},
            {"$set": {"blueprints": list(blueprints)}},
            upsert=True,
        )
    return character_id


async def _home_item_ids(db) -> list:
    home = await db.character_homes.find_one({"address": CRAFT_TEST_ADDRESS}) or {}
    return sorted(i["itemId"] for i in home.get("items", []))


async def _vault_balances(db) -> dict:
    """The home storage crafting draws from and returns to (name kept from
    when crafting used the shared vault)."""
    home = await db.character_homes.find_one({"address": CRAFT_TEST_ADDRESS}) or {}
    return home.get("itemBalances", {})


async def _character_doc(db, character_id: str) -> dict:
    return await db.characters.find_one({"address": CRAFT_TEST_ADDRESS, "id": character_id})


async def _force_craft_ready(db, character_id: str) -> None:
    """Backdates activeCraft.readyAt so finish_craft doesn't need a real sleep."""
    past = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    await db.characters.update_one(
        {"address": CRAFT_TEST_ADDRESS, "id": character_id},
        {"$set": {"crafting.activeCraft.readyAt": past}},
    )


@pytest.mark.asyncio
async def test_craft_chain_auto_crafts_missing_intermediate_from_raw(mongodb_uri):
    # crowbar (tool: anvil, blueprint_crowbar learned) <- 2x refined_ore (processed, no
    # tool) <- 5x raw ore per refined_ore - a clean 2-level chain with no
    # processed material pre-owned, so the whole thing must be auto-crafted
    # from raw in one start_craft call.
    db = get_database()
    try:
        character_id = await _setup_craft_character(
            db, item_balances={"ore_1": 100, "anvil_1": 1},
            blueprints=["blueprint_crowbar_1"],
        )
        result = await start_craft(CRAFT_TEST_ADDRESS, character_id, "crowbar", 1, count=1)
        assert result is not None
        character = result.characters[0]
        active = character["crafting"]["activeCraft"]
        assert active["familyId"] == "crowbar"
        assert active["count"] == 1
        chain = active["chain"]
        assert len(chain) == 1
        assert chain[0]["familyId"] == "refined_ore"
        assert chain[0]["count"] == 2
        # 600s: 300 (30 CRAFT_SECONDS_PER_RAW * tier 1 * 10 raw ore - 5 per
        # refined_ore * 2 needed) for the auto-crafted refined_ore step's
        # own direct-only time, PLUS 300 for crowbar's own step - crowbar
        # (the actually-requested item) always uses its full recursive
        # chain (2 refined_ore * 5 ore = 10, same 10-raw-material total),
        # added separately on top rather than replaced by a direct-only
        # calc - crowbar's own assembly time doesn't disappear just
        # because the refined_ore it needs got auto-crafted in the same
        # action instead of a separate one beforehand.
        ready_at = datetime.fromisoformat(active["readyAt"])
        started_at = ready_at - timedelta(seconds=600)
        assert abs((datetime.now(timezone.utc) - started_at).total_seconds()) < 5

        # 10 ore spent (5 per refined_ore * 2), pulled from home storage
        # into the character's own crafting staging area; the anvil (an
        # item instance) borrowed from home.
        vault = await _vault_balances(db)
        assert vault.get("ore_1", 0) == 90
        assert await _home_item_ids(db) == []
        char_doc = await _character_doc(db, character_id)
        assert char_doc["crafting"]["itemBalances"].get("ore_1", 0) == 10
        assert [i["itemId"] for i in char_doc["gear"]["items"] if i.get("location") == "crafting"] == ["anvil_1"]

        await _force_craft_ready(db, character_id)
        finished = await finish_craft(CRAFT_TEST_ADDRESS, character_id)
        assert finished is not None
        finished_char = finished.characters[0]
        assert finished_char["crafting"].get("activeCraft") is None
        # The anvil (never consumed, just borrowed) is back home, next to
        # the crafted crowbar.
        assert await _home_item_ids(db) == ["anvil_1", "crowbar_1"]
    finally:
        await _purge_player(db, CRAFT_TEST_ADDRESS)


@pytest.mark.asyncio
async def test_craft_chain_skips_already_owned_processed_material(mongodb_uri):
    # Same crowbar/refined_ore pair, but with the processed intermediate
    # already fully owned - the chain collapses to just the top-level step
    # (no refined_ore step at all, and no ore touched), but crowbar's own
    # step still costs its usual full-chain-based time (see
    # _craft_final_duration_seconds) - owning the refined_ore saves the
    # smelting step, not the forging time crowbar's own assembly always
    # costs, matching a plain single-recipe craft's behavior from before
    # this feature existed.
    db = get_database()
    try:
        character_id = await _setup_craft_character(
            db, item_balances={"refined_ore_1": 5, "anvil_1": 1},
            blueprints=["blueprint_crowbar_1"],
        )
        result = await start_craft(CRAFT_TEST_ADDRESS, character_id, "crowbar", 1, count=1)
        assert result is not None
        active = result.characters[0]["crafting"]["activeCraft"]
        assert active["chain"] == []
        ready_at = datetime.fromisoformat(active["readyAt"])
        started_at = ready_at - timedelta(seconds=300)
        assert abs((datetime.now(timezone.utc) - started_at).total_seconds()) < 5

        # 2 of the 5 pre-owned refined_ore pulled onto the character - none
        # manufactured, no ore touched at all.
        vault = await _vault_balances(db)
        assert vault.get("refined_ore_1", 0) == 3
        assert vault.get("ore_1", 0) == 0
    finally:
        await _purge_player(db, CRAFT_TEST_ADDRESS)


@pytest.mark.asyncio
async def test_craft_chain_fails_atomically_on_missing_intermediate_tool(mongodb_uri):
    # beam (tool: workbench) <- 3x plank (processed) <- raw wood, but plank
    # itself needs an instance-tracked stone_axe/axe the player has none
    # of - the whole chain must fail outright (start_craft raises CraftRefused),
    # with nothing staged, even though beam's own tool (workbench) IS
    # available.
    db = get_database()
    try:
        character_id = await _setup_craft_character(
            db, item_balances={"wood_1": 100, "workbench_1": 1}
        )
        with pytest.raises(CraftRefused):
            await start_craft(CRAFT_TEST_ADDRESS, character_id, "beam", 1, count=1)

        char_doc = await _character_doc(db, character_id)
        assert char_doc["crafting"]["activeCraft"] is None
        assert char_doc["crafting"]["itemBalances"] == {}
        vault = await _vault_balances(db)
        assert vault.get("wood_1", 0) == 100
        assert await _home_item_ids(db) == ["workbench_1"]         # the workbench item stayed home
    finally:
        await _purge_player(db, CRAFT_TEST_ADDRESS)


@pytest.mark.asyncio
async def test_craft_chain_multi_count_only_manufactures_the_shortfall(mongodb_uri):
    # count=3 crowbars need 6 refined_ore total; 2 already owned, so only
    # the remaining 4 should be auto-crafted (not 6, and not per-unit
    # double-credited for the 2 already on hand).
    db = get_database()
    try:
        character_id = await _setup_craft_character(
            db, item_balances={"refined_ore_1": 2, "ore_1": 100, "anvil_1": 1},
            blueprints=["blueprint_crowbar_1"],
        )
        result = await start_craft(CRAFT_TEST_ADDRESS, character_id, "crowbar", 1, count=3)
        assert result is not None
        active = result.characters[0]["crafting"]["activeCraft"]
        assert active["count"] == 3
        chain = active["chain"]
        assert len(chain) == 1
        assert chain[0]["familyId"] == "refined_ore"
        assert chain[0]["count"] == 4

        # 2 pre-owned refined_ore moved onto the character's own staging
        # area + 20 ore spent making the other 4 (5 each).
        vault = await _vault_balances(db)
        assert vault.get("ore_1", 0) == 80
        assert vault.get("refined_ore_1", 0) == 0
        char_doc = await _character_doc(db, character_id)
        assert char_doc["crafting"]["itemBalances"].get("refined_ore_1", 0) == 2
        assert char_doc["crafting"]["itemBalances"].get("ore_1", 0) == 20
    finally:
        await _purge_player(db, CRAFT_TEST_ADDRESS)


@pytest.mark.asyncio
async def test_craft_takes_from_home_then_backpack_and_finishes_into_home(mongodb_uri):
    # crowbar = 2x refined_ore + anvil. One refined_ore at home, one in the
    # backpack, the anvil at home; the vault holds plenty but is never used.
    db = get_database()
    try:
        character_id = await _setup_craft_character(db, item_balances={"refined_ore_1": 1, "anvil_1": 1}, blueprints=["blueprint_crowbar_1"])
        await db.characters.update_one(
            {"address": CRAFT_TEST_ADDRESS, "id": character_id},
            {"$set": {"gear.itemBalances.backpack": {"refined_ore_1": 1}}},
        )
        await db.player_vaults.update_one(
            {"address": CRAFT_TEST_ADDRESS}, {"$set": {"itemBalances": {"refined_ore_1": 50}}}, upsert=True)

        result = await start_craft(CRAFT_TEST_ADDRESS, character_id, "crowbar", 1, count=1)
        assert result is not None
        char_doc = await _character_doc(db, character_id)
        assert char_doc["crafting"]["activeCraft"]["storage"] == "home"
        assert char_doc["crafting"]["itemBalances"] == {"refined_ore_1": 2}
        anvil = next(i for i in char_doc["gear"]["items"] if i["itemId"] == "anvil_1")
        assert anvil["location"] == "crafting"                     # the anvil item is borrowed
        assert "refined_ore_1" not in (char_doc["gear"]["itemBalances"].get("backpack") or {})
        assert await _vault_balances(db) == {}                     # home emptied
        vault = await db.player_vaults.find_one({"address": CRAFT_TEST_ADDRESS})
        assert vault["itemBalances"]["refined_ore_1"] == 50          # vault untouched

        await _force_craft_ready(db, character_id)
        assert await finish_craft(CRAFT_TEST_ADDRESS, character_id) is not None
        assert await _vault_balances(db) == {}
        assert await _home_item_ids(db) == ["anvil_1", "crowbar_1"]  # the anvil came back home
        home = await db.character_homes.find_one({"address": CRAFT_TEST_ADDRESS, "characterId": character_id})
        crowbar = next(i for i in home["items"] if i["itemId"] == "crowbar_1")   # tracked item: an instance
        assert crowbar["location"] == "home" and crowbar["quality"] == 4   # condition: new
    finally:
        await _purge_player(db, CRAFT_TEST_ADDRESS)


async def _wear_every_tool(monkeypatch):
    """Every borrowed tool loses its level (the wear roll at start always hits)."""
    monkeypatch.setattr(item_condition, "roll", lambda chance, rng=None: True)


@pytest.mark.asyncio
async def test_a_kept_dagger_goes_back_to_its_hand_one_level_worn(mongodb_uri, monkeypatch):
    # clean_fish = 1 fish + (a bone_blade used up, or a dagger kept): the dagger
    # in the right hand is borrowed, and comes back there after the craft.
    db = get_database()
    try:
        character_id = await _setup_craft_character(db, item_balances={"fish_1": 2})
        dagger = {**_new_instance("dagger_1", "body"), "slotRef": ["Right Hand"]}
        await db.characters.update_one(
            {"address": CRAFT_TEST_ADDRESS, "id": character_id}, {"$push": {"gear.items": dagger}})
        await _wear_every_tool(monkeypatch)

        assert await start_craft(CRAFT_TEST_ADDRESS, character_id, "clean_fish", 1, count=1) is not None
        char_doc = await _character_doc(db, character_id)
        active = char_doc["crafting"]["activeCraft"]
        assert [b["instanceId"] for b in active["borrowedInstances"]] == [dagger["instanceId"]]
        held = next(i for i in char_doc["gear"]["items"] if i["instanceId"] == dagger["instanceId"])
        assert held["location"] == "crafting" and held["slotRef"] == []

        await _force_craft_ready(db, character_id)
        assert await finish_craft(CRAFT_TEST_ADDRESS, character_id) is not None
        char_doc = await _character_doc(db, character_id)
        back = next(i for i in char_doc["gear"]["items"] if i["instanceId"] == dagger["instanceId"])
        assert (back["location"], back["slotRef"], back["quality"]) == ("body", ["Right Hand"], 3)
        assert char_doc["crafting"]["itemBalances"] == {}
        assert await _vault_balances(db) == {"fish_1": 1, "clean_fish_1": 1}
    finally:
        await _purge_player(db, CRAFT_TEST_ADDRESS)


@pytest.mark.asyncio
async def test_a_tool_worn_below_broken_is_gone_and_a_second_start_waits_for_collecting(mongodb_uri, monkeypatch):
    db = get_database()
    try:
        character_id = await _setup_craft_character(db, item_balances={"refined_ore_1": 4},
                                                    blueprints=["blueprint_crowbar_1"])
        anvil = {**_new_instance("anvil_1", "home"), "quality": 1}   # broken: one more wear and it's gone
        await db.character_homes.update_one(
            {"address": CRAFT_TEST_ADDRESS, "characterId": character_id}, {"$push": {"items": anvil}})
        await _wear_every_tool(monkeypatch)

        assert await start_craft(CRAFT_TEST_ADDRESS, character_id, "crowbar", 1, count=1) is not None
        await _force_craft_ready(db, character_id)
        with pytest.raises(CraftRefused, match="Collect the finished craft first"):
            await start_craft(CRAFT_TEST_ADDRESS, character_id, "crowbar", 1, count=1)

        assert await finish_craft(CRAFT_TEST_ADDRESS, character_id) is not None
        assert await _home_item_ids(db) == ["crowbar_1"]            # the anvil broke for good
        char_doc = await _character_doc(db, character_id)
        assert not any(i["instanceId"] == anvil["instanceId"] for i in char_doc["gear"]["items"])
        assert await _vault_balances(db) == {"refined_ore_1": 2}
    finally:
        await _purge_player(db, CRAFT_TEST_ADDRESS)



SAVE_TEST_ADDRESS = "5TestSaveNewCharacter"


async def test_a_new_character_takes_a_free_slot_and_its_kit_once(mongodb_uri):
    # players.save_new_character: the creation route's transaction.
    from backend import character_creation
    from backend.character import ProfStats
    from backend.players import save_new_character
    from backend.soul_slots import FREE_SLOT_NUMBERS

    db = get_database()

    async def purge():
        await _purge_player(db, SAVE_TEST_ADDRESS)
        await db.soul_slots.delete_many({"address": SAVE_TEST_ADDRESS})
        await db.player_skies.delete_one({"_id": SAVE_TEST_ADDRESS})

    def hero(slot):
        return Character(first_name="New", last_name="Hero", slot_number=slot,
                         profession=ProfStats(profession_1="miner", level_1=1, prime="prof1"))

    await purge()
    try:
        await get_player(SAVE_TEST_ADDRESS)
        slot = FREE_SLOT_NUMBERS[0]
        first = hero(slot)
        assert await save_new_character(SAVE_TEST_ADDRESS, first, {"wood_1": 2}, ["blueprint_crowbar_1"]) is True
        home = await db.character_homes.find_one({"address": SAVE_TEST_ADDRESS, "characterId": first.id})
        assert home["itemBalances"] == {"wood_1": 2}
        blueprints = await db.character_blueprints.find_one({"address": SAVE_TEST_ADDRESS, "characterId": first.id})
        assert blueprints["blueprints"] == ["blueprint_crowbar_1"]

        with pytest.raises(character_creation.InvalidCharacter):
            await save_new_character(SAVE_TEST_ADDRESS, hero(slot), {"wood_1": 2}, [])
        with pytest.raises(character_creation.InvalidCharacter):
            await save_new_character(SAVE_TEST_ADDRESS, hero(9999), {"wood_1": 2}, [])
        assert await db.characters.count_documents({"address": SAVE_TEST_ADDRESS}) == 1

        # The kit comes once per slot: a new hero there after a delete gets none.
        await db.characters.delete_many({"address": SAVE_TEST_ADDRESS})
        await db.player_characters.update_one({"address": SAVE_TEST_ADDRESS}, {"$set": {"characters": []}})
        again = hero(slot)
        assert await save_new_character(SAVE_TEST_ADDRESS, again, {"wood_1": 2}, []) is True
        assert await db.character_homes.find_one({"address": SAVE_TEST_ADDRESS, "characterId": again.id}) is None
    finally:
        await purge()
