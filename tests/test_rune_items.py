"""The runes as things: items (data/base-items-rune.json), recipes and blueprints,
the same 27 that data/skill-checks.json lists (ARCHITECTURE.md "Runes")."""

import json
from datetime import datetime, timedelta, timezone

from backend import craft_catalog, equipment, items_catalog, recycling
from backend.character import Character
from backend.crafting import _RECIPES_BY_FAMILY, finish_craft, start_craft
from backend.db import get_database
from backend.players import _new_instance, add_character, get_player
from backend.storage import check_in_item_balance, check_out_item_balance, move_balance

ADDRESS = "5TestRuneItems"

CHECKS = json.loads((items_catalog._DATA_DIR / "skill-checks.json").read_text())
STRONG = {rune["id"]: rune["name"] for rune in CHECKS["runes"] + CHECKS["generalRunes"]}
SCRATCHED = {rune["id"]: rune["name"] for rune in CHECKS["scratchedRunes"]}


def _tiers(family):
    return [tier for tier in range(1, 7) if items_catalog.resolve_output_row(family, tier)]


def test_every_rune_of_the_skill_checks_is_an_item_and_no_other():
    runes = {family.family_id: family for family in items_catalog.ITEM_FAMILIES_BY_ID.values() if "rune" in family.kind}
    assert set(runes) == set(STRONG) | set(SCRATCHED)
    for family in runes.values():  # a tiny stack: no condition to wear down, carried as chalk is
        assert not family.needs_item_definition and family.backpackable
        assert family.equip_slots == (("Left Hand",), ("Right Hand",), ("Girdle",), ("Side",))
        assert (family.size_class, family.stack_size) == ("tiny", 10)


def test_great_and_general_runes_have_six_tiers_and_a_blueprint_each():
    for family, name in STRONG.items():
        assert _tiers(family) == [1, 2, 3, 4, 5, 6]
        assert _RECIPES_BY_FAMILY[family]["blueprintFamilyId"] == f"blueprint_{family}"
        assert craft_catalog.blueprint_source(f"blueprint_{family}") == "item"
        assert craft_catalog.family_display_name(f"blueprint_{family}") == f"{name} Rune"
        for tier in range(1, 7):
            item = items_catalog.resolve_output_row(family, tier)
            blueprint = next(b for b in craft_catalog.BLUEPRINT_ITEMS if b.id == f"blueprint_{family}_{tier}")
            assert item["name"].endswith(f" {name} Rune") and blueprint.name == f"Blueprint: {item['name']}"


def test_scratched_runes_have_three_tiers_and_need_a_tool_but_no_blueprint():
    # Tiers 1-3 only (decided 2026-12-29): scratched, carved, polished - mundane, never magic.
    for family, name in SCRATCHED.items():
        assert _tiers(family) == [1, 2, 3]
        assert [items_catalog.resolve_output_row(family, t)["name"] for t in (1, 2, 3)] == [
            name, f"Carved {name}", f"Polished {name}"]
        recipe = _RECIPES_BY_FAMILY[family]
        assert recipe["blueprintFamilyId"] is None and recipe["tool"]
        assert all(ingredient["category"] == "raw" for ingredient in recipe["ingredients"])
    # The young wizard's wooden stick: some need no station, only what is made by hand.
    assert sum("stone_axe" in _RECIPES_BY_FAMILY[family]["tool"] for family in SCRATCHED) == 4
    assert _RECIPES_BY_FAMILY["stone_axe"]["tool"] is None and not _RECIPES_BY_FAMILY["stone_axe"]["blueprintFamilyId"]


def test_every_rune_has_its_own_picture():
    public = items_catalog._DATA_DIR.parents[1] / "public"
    for family in STRONG | SCRATCHED:
        for tier in _tiers(family):
            icon = items_catalog.resolve_output_row(family, tier)["icon"]
            assert icon == f"/images/rune/{family}_t{tier}.png" and (public / icon.lstrip("/")).is_file(), icon


def test_runes_take_no_metal():
    character = {"profession": {}, "gear": {"items": []}, "crafting": {}}
    for family in STRONG | SCRATCHED:
        raws = {m.raw_family_id for m in recycling.resolve_salvage_preview(family, 1, character, 1)}
        assert raws and "ore" not in raws, family


async def _purge(db):
    for name in ("characters", "player_characters", "player_vaults", "character_homes", "character_camp",
                 "character_blueprints", "active_players"):
        await db[name].delete_many({"address": ADDRESS})
    await db.player_skies.delete_one({"_id": ADDRESS})


async def test_a_crafted_rune_is_a_stack_wherever_it_goes(mongodb_uri):
    """The Tiptoe Stone a beginner scratches with a stone axe: three of them, home, bag and vault."""
    db, rune = get_database(), "rune_tiptoe_stone_1"
    await _purge(db)
    try:
        await get_player(ADDRESS)
        cid = (await add_character(ADDRESS, Character(first_name="Young", last_name="Wizard"))).characters[-1]["id"]
        where = {"address": ADDRESS, "characterId": cid}
        await db.character_homes.update_one(where, {"$set": {
            "items": [_new_instance("stone_axe_1", "home")], "itemBalances": {"stone_1": 9, "hide_1": 6}}}, upsert=True)
        backpack = {**_new_instance("backpack_1", "body"), "slotRef": ["Back"]}
        await db.characters.update_one({"address": ADDRESS, "id": cid}, {"$push": {"gear.items": backpack}})

        assert await start_craft(ADDRESS, cid, "rune_tiptoe_stone", 1, count=3) is not None
        past = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
        await db.characters.update_one({"address": ADDRESS, "id": cid}, {"$set": {"crafting.activeCraft.readyAt": past}})
        assert await finish_craft(ADDRESS, cid) is not None
        home = await db.character_homes.find_one(where)
        assert home["itemBalances"].get(rune) == 3 and [i["itemId"] for i in home["items"]] == ["stone_axe_1"]

        assert await move_balance(ADDRESS, cid, rune, 2, "home", "backpack") is not None
        assert await check_in_item_balance(ADDRESS, cid, rune, 1) is not None  # the last one into the vault
        gear = (await db.characters.find_one({"address": ADDRESS, "id": cid}))["gear"]
        assert gear["itemBalances"]["backpack"] == {rune: 2}
        assert (await db.player_vaults.find_one({"address": ADDRESS}))["itemBalances"][rune] == 1
        assert await check_out_item_balance(ADDRESS, cid, rune, 1) is not None
        assert (await db.character_homes.find_one(where))["itemBalances"][rune] == 1
    finally:
        await _purge(db)


async def test_a_rune_goes_into_each_bag_and_onto_the_body(mongodb_uri):
    db, rune = get_database(), "rune_mind_3"
    await _purge(db)
    try:
        await get_player(ADDRESS)
        cid = (await add_character(ADDRESS, Character(first_name="Rune", last_name="Bearer"))).characters[-1]["id"]
        await db.character_homes.update_one({"address": ADDRESS, "characterId": cid},
                                            {"$set": {"items": [], "itemBalances": {rune: 5}}}, upsert=True)
        worn = [{**_new_instance(item, "body"), "slotRef": [slot]} for item, slot in (
            ("steed_mount_1", "Mount"), ("backpack_1", "Back"), ("saddlepack_1", "Saddlepack"), ("cart_1", "Hitch"))]
        await db.characters.update_one({"address": ADDRESS, "id": cid}, {"$set": {"gear.items": worn}})

        async def gear():
            return (await db.characters.find_one({"address": ADDRESS, "id": cid}))["gear"]

        for bag in ("backpack", "saddlepack", "cart"):
            assert await move_balance(ADDRESS, cid, rune, 1, "home", bag) is not None
            assert (await gear())["itemBalances"][bag] == {rune: 1}
        for slot in ("Left Hand", "Right Hand", "Girdle", "Side"):
            assert await equipment.equip_item(ADDRESS, cid, rune, [slot], amount=1, from_location="home") is not None
            held = next(i for i in (await gear())["items"] if i["itemId"] == rune)
            assert held["slotRef"] == [slot] and held.get("quality") is None  # worn, still without a condition
            assert await equipment.unequip_item(ADDRESS, cid, held["instanceId"], "home") is not None
        home = await db.character_homes.find_one({"address": ADDRESS, "characterId": cid})
        assert home["itemBalances"][rune] == 2 and not home.get("items")
    finally:
        await _purge(db)


def test_every_rune_belongs_to_one_set_and_its_skills_fit():
    # Light, grey or dark (decided 2026-12-29): how a rune looks; no evil skill on a light rune.
    runes = CHECKS["runes"] + CHECKS["generalRunes"] + CHECKS["scratchedRunes"]
    assert {rune["side"] for rune in runes} == {"light", "grey", "dark"}
    assert [sum(r["side"] == side for r in CHECKS["runes"]) for side in ("light", "grey", "dark")] == [3, 4, 3]
    evil = {skill["id"] for group in CHECKS["groups"] for skill in group["skills"] if skill.get("genre")}
    for rune in runes:
        if rune["side"] == "light":
            assert not evil & set(rune["skills"]), rune["id"]
    for rune in CHECKS["runes"]:
        assert 5 <= len(rune["skills"]) <= 7, rune["id"]
