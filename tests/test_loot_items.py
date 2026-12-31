"""Loot items (data/base-items-loot.json, the kind `loot`): never crafted, only dropped
in stories, then salvaged, opened or put together (ARCHITECTURE.md "Loot",
docs/GAME-SYSTEMS.md "Loot items")."""

import json

from backend import craft_catalog, items_catalog, recycling
from backend.crafting import _RECIPES_BY_FAMILY

DATA = items_catalog._DATA_DIR
LOOT = json.loads((DATA / "base-items-loot.json").read_text())
RULES = json.loads((DATA / "loot-rules.json").read_text())
# The crafting stations: the tools a recipe names whose kind is only `tool` (not the
# axe, dagger or wrench, which are weapons first).
STATIONS = {
    tool
    for recipe in _RECIPES_BY_FAMILY.values()
    for tool in ([recipe["tool"]] if isinstance(recipe.get("tool"), str) else recipe.get("tool") or [])
    if items_catalog.ITEM_FAMILIES_BY_ID[tool].kind == ("tool",)
}


def _loot_families():
    return {f.family_id: f for f in items_catalog.ITEM_FAMILIES_BY_ID.values() if "loot" in f.kind}


def test_every_crafting_station_has_a_chip_in_each_of_its_tiers():
    # One chip per station and tier (decided 2026-12-29): a set is gathered by drops and trade.
    # The wrench too (2026-12-31), the one tool that works as a station with nothing in its
    # place: the stone axe, which needs no blueprint, does the work of the axe and the dagger.
    assert len(STATIONS) == 15
    chips = {f for f in _loot_families() if f.startswith("chip_")}
    assert chips == {f"chip_{station}" for station in STATIONS | {"wrench"}}
    for station in STATIONS | {"wrench"}:
        for tier in range(1, 7):
            chip = items_catalog.resolve_output_row(f"chip_{station}", tier)
            tool = items_catalog.resolve_output_row(station, tier)
            assert chip["name"] == f"{tool['name']} Chip"
            # What a full set makes: the station's own blueprint of that tier.
            assert any(b.id == f"blueprint_{station}_{tier}" for b in craft_catalog.BLUEPRINT_ITEMS)


def test_containers_come_in_six_tiers_and_a_family_per_lock_level():
    checks = json.loads((DATA / "skill-checks.json").read_text())
    levels = [level["id"] for level in checks["levels"]]
    skills = {skill["id"] for group in checks["groups"] for skill in group["skills"]}
    families = set(_loot_families())
    for kind, container in RULES["containers"].items():
        assert set(container["opensWith"]) <= skills, kind
        assert container["lockLevels"] in ([], levels), kind  # no lock, or all four check levels
        assert bool(container["opensWith"]) == bool(container["lockLevels"]), kind
        kind_families = [f"{kind}_{level}" for level in container["lockLevels"]] or [kind]
        assert {f for f in families if f == kind or f.startswith(f"{kind}_")} == set(kind_families)
        for family in kind_families:
            assert [items_catalog.resolve_output_row(family, t)["id"] for t in range(1, 7)] == [
                f"{family}_{t}" for t in range(1, 7)]
    assert RULES["containers"]["coin_pouch"]["lockLevels"] == []


def test_loot_is_never_crafted_and_carried_as_stacks():
    families = _loot_families()
    assert set(families) == {row["familyId"] for row in LOOT}
    for family_id, family in families.items():
        assert family_id not in _RECIPES_BY_FAMILY, family_id
        assert not family.needs_item_definition and family.backpackable and not family.equip_slots
        if family_id.startswith("chip_"):
            assert (family.size_class, family.stack_size) == ("tiny", 20)
    # Chips (15 stations and the wrench), containers, the coin pouch, loot to salvage, coins, clockwork
    # bits, and the knowledge pages (8 attributes in tiers 1 to 3).
    assert len({row["name"] for row in LOOT}) == len(LOOT) == 16 * 6 + 4 * 6 * 4 + 6 + 19 * 6 + 6 + 6 + 8 * 3
    assert all(row["description"] for row in LOOT)


def test_a_set_of_chips_has_a_size():
    assert isinstance(RULES["chipsPerBlueprint"], int) and RULES["chipsPerBlueprint"] >= 2


def test_every_loot_picture_exists():
    # In public/images/loot/, one per kind and tier: a container's four lock levels share it.
    public = DATA.parent.parent / "public"
    for row in LOOT:
        assert row["icon"].startswith("/images/loot/") and (public / row["icon"].lstrip("/")).is_file(), row["id"]


def test_loot_to_salvage_has_a_yield_of_raws_and_six_tiers():
    # Everything that is neither a chip nor a container is broken up (decided 2026-12-29).
    containers = set(RULES["containers"])
    raws = {row["familyId"] for row in json.loads((DATA / "base-resources.json").read_text())}
    to_salvage = {
        f for f in _loot_families()
        if not f.startswith(("chip_", "page_")) and f not in ("coin", "clockwork_bits") and not any(f == c or f.startswith(f"{c}_") for c in containers)
    }
    assert len(to_salvage) == 19
    for family in to_salvage:
        assert recycling.is_salvageable(family), family
        yields = recycling.SALVAGE_YIELDS[family]
        assert yields and set(yields) <= raws, family
        # Units follow the room it takes: a bag slot of loot holds about a slot of raws (40).
        size = items_catalog.ITEM_FAMILIES_BY_ID[family].size_class
        assert sum(yields.values()) in {"tiny": (3, 4), "light": (12,), "medium": (25,)}[size], family
        assert [items_catalog.resolve_output_row(family, t)["id"] for t in range(1, 7)] == [f"{family}_{t}" for t in range(1, 7)]
    # Containers are opened, not broken up; coins are smelted, clockwork bits fitted together.
    chips = {f for f in _loot_families() if f.startswith(("chip_", "page_"))}
    assert not any(recycling.is_salvageable(f) for f in set(_loot_families()) - to_salvage - chips)


def test_a_blueprint_chip_breaks_into_reed_skin_and_herbs():
    # What parchment, leather and ink are made of (decided 2026-12-30), the same for every station.
    chips = [f for f in _loot_families() if f.startswith("chip_")]
    assert len(chips) == 16
    assert all(recycling.SALVAGE_YIELDS[f] == {"reed": 2, "skin": 1, "herbs": 1} for f in chips)
    nobody = {"profession": {}, "gear": {"items": []}}
    back = lambda count: recycling.flatten_recovery(recycling.resolve_salvage_preview("chip_loom", 3, nobody, count))
    assert back(1) == {"reed_3": 1}   # a single chip is worth something, even at the base share of 25%
    assert back(4) == {"reed_3": 2, "skin_3": 1, "herbs_3": 1}


def test_dice_are_the_one_loot_that_helps_with_a_check():
    # In the bag they help to gamble (decided 2026-12-30), and their descriptions say so.
    groups = json.loads((DATA / "skill-checks.json").read_text())["groups"]
    helps = {(family, skill["id"]) for group in groups for skill in group["skills"] for family in skill["gear"]}
    assert {(family, skill) for family, skill in helps if family in _loot_families()} == {("dice", "gamble")}
    texts = [row["description"] for row in LOOT if row["familyId"] == "dice"]
    assert len(texts) == 6 and all("help with Gamble checks" in text for text in texts)


def test_a_hundred_coins_smelt_into_an_ingot_of_their_tier():
    # Coins are no currency (decided 2026-12-29): only smelted, at the furnace.
    from tests.test_craft_tiers import recipe_takes
    assert [items_catalog.resolve_output_row("coin", t)["id"] for t in range(1, 7)] == [f"coin_{t}" for t in range(1, 7)]
    assert not recycling.is_salvageable("coin")
    assert crafting_recipe("metal_ingot")["tool"] == "furnace"
    stock = {"coin_3": 100, "firewood_3": 1}
    assert recipe_takes("metal_ingot", stock, tier=3) == {"coin_3": 100, "firewood_3": 1}
    assert recipe_takes("metal_ingot", {"coin_2": 100, "firewood_3": 1}, tier=3) is None   # never a lower tier
    # Ore comes first, so salvage still walks an ingot back to its ore.
    options = crafting_recipe("metal_ingot")["ingredients"][0]["alternatives"]
    assert [o["familyId"] for o in options] == ["ore", "coin"]


def test_ten_clockwork_bits_make_one_clockwork_at_the_wrench():
    # Decided 2026-12-31: dropped beside a find instead of coins in a few places.
    from tests.test_craft_tiers import recipe_takes
    assert [items_catalog.resolve_output_row("clockwork_bits", t)["id"] for t in range(1, 7)] == [
        f"clockwork_bits_{t}" for t in range(1, 7)]
    assert not recycling.is_salvageable("clockwork_bits")
    recipe = crafting_recipe("clockwork")
    assert (recipe["tool"], recipe["blueprintFamilyId"]) == ("wrench", None)  # anyone with a wrench
    assert recipe_takes("clockwork", {"clockwork_bits_4": 10}, tier=4) == {"clockwork_bits_4": 10}
    assert recipe_takes("clockwork", {"clockwork_bits_3": 10}, tier=4) is None   # never a lower tier
    assert recipe_takes("clockwork", {"clockwork_bits_4": 9}, tier=4) is None


def crafting_recipe(family):
    return _RECIPES_BY_FAMILY[family]
