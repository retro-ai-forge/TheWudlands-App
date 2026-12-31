"""Basic recipes that take an overflowing raw as well as the scarce one:
leather tans from hide or skin (1 to 1, at the tanning rack), and rope is
braided from leather (so from hide or skin) or spun from fiber."""

from backend import crafting
from tests.test_craft_tiers import recipe_takes as _resolve


def test_leather_tans_from_hide_or_skin_at_the_tanning_rack():
    recipe = crafting._RECIPES_BY_FAMILY["leather"]
    assert recipe["tool"] == "tanning_rack"
    assert _resolve("leather", {"hide_1": 6, "skin_1": 6}) == {"hide_1": 6}          # hide first
    assert _resolve("leather", {"skin_1": 6}) == {"skin_1": 6}
    assert _resolve("leather", {"hide_1": 3, "skin_1": 3}) is None                 # no mixing in one slot


def test_rope_from_leather_or_fiber():
    assert _resolve("rope", {"leather_1": 1, "fiber_1": 6}) == {"leather_1": 1}      # leather on hand first
    assert _resolve("rope", {"fiber_1": 6}) == {"fiber_1": 6}
    assert _resolve("rope", {"fiber_1": 5}) is None


def test_glass_pane_from_sand_or_crystal_at_the_kiln():
    recipe = crafting._RECIPES_BY_FAMILY["glass_pane"]
    assert recipe["tool"] == "kiln"
    assert _resolve("glass_pane", {"crystal_1": 6, "sand_1": 6}) == {"sand_1": 6}      # sand first
    assert _resolve("glass_pane", {"crystal_1": 6}) == {"crystal_1": 6}


def test_firewood_is_the_fuel_and_comes_from_wood_only():
    # Firewood took coal's place as the fuel of the furnace and of ink (2026-12-30).
    assert _resolve("firewood", {"wood_1": 5, "monster_part_1": 5}) == {"wood_1": 5}
    assert _resolve("firewood", {"monster_part_1": 5}) is None
    for family in ("metal_ingot", "metal_bar", "ink"):
        assert any(i.get("familyId") == "firewood" for i in crafting._RECIPES_BY_FAMILY[family]["ingredients"]), family


def test_sand_and_sling_stones_are_ground_from_stone_at_the_grinding_stone():
    for family, stone in (("sand", 4), ("sling_stone", 2)):
        recipe = crafting._RECIPES_BY_FAMILY[family]
        assert recipe["tool"] == "grinding_stone" and recipe["blueprintFamilyId"] is None
        assert _resolve(family, {"stone_1": stone}) == {"stone_1": stone}


def test_the_kiln_fires_clay_into_sling_shot_and_crocks():
    # Decided 2026-12-31: work for the potter's kiln beside glass, and a use for clay.
    for family, clay in (("clay_shot", 2), ("clay_crock", 4)):
        recipe = crafting._RECIPES_BY_FAMILY[family]
        assert recipe["tool"] == "kiln" and recipe["blueprintFamilyId"] is None
        assert _resolve(family, {"clay_2": clay}, tier=2) == {"clay_2": clay}
    # Pickled fish keeps in crocks (2, as it took 2 glass panes), so glass is left for potions
    # and ink; 4 clay a crock keeps it dearer than fresh food (tests/test_food.py).
    takes = [i["familyId"] for i in crafting._RECIPES_BY_FAMILY["pickled_fish"]["ingredients"]]
    assert "clay_crock" in takes and "glass_pane" not in takes


def test_arrow_shaft_from_bone_reed_or_wood_fletching_from_feather_or_hide():
    recipe = crafting._RECIPES_BY_FAMILY["arrow"]
    assert recipe["tool"] is None and recipe["blueprintFamilyId"] is None
    stock = {"bone_1": 1, "reed_1": 1, "wood_1": 1, "feather_1": 1, "hide_1": 1}
    assert _resolve("arrow", stock) == {"bone_1": 1, "feather_1": 1}                 # surplus raws first
    assert _resolve("arrow", {"reed_1": 1, "wood_1": 1, "hide_1": 1}) == {"reed_1": 1, "hide_1": 1}
    assert _resolve("arrow", {"wood_1": 10, "feather_1": 10}, count=10) == {"wood_1": 10, "feather_1": 10}
    assert _resolve("arrow", {"wood_1": 1}) is None                                  # no fletching


def test_bolt_shaft_from_bone_or_wood_head_from_stone_monster_part_crystal_or_ore():
    recipe = crafting._RECIPES_BY_FAMILY["bolt"]
    assert recipe["tool"] is None and recipe["blueprintFamilyId"] is None
    stock = {"bone_1": 1, "wood_1": 1, "stone_1": 1, "monster_part_1": 1, "crystal_1": 1, "ore_1": 1}
    assert _resolve("bolt", stock) == {"bone_1": 1, "stone_1": 1}                    # surplus raws first
    assert _resolve("bolt", {"wood_1": 1, "monster_part_1": 1}) == {"wood_1": 1, "monster_part_1": 1}
    assert _resolve("bolt", {"wood_1": 1, "crystal_1": 1, "ore_1": 1}) == {"wood_1": 1, "crystal_1": 1}
    assert _resolve("bolt", {"wood_1": 1, "ore_1": 1}) == {"wood_1": 1, "ore_1": 1}
    assert _resolve("bolt", {"bone_1": 1}) is None                                   # no head
