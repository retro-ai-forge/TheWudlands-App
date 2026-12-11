"""
A higher-tier material can always fill a lower-tier requirement; the craft's
own tier (the lowest allowed) decides the outcome. Exact tier is used first,
then the next tiers up.
"""

import pytest

from backend import crafting, players

CROWBAR = crafting._RECIPES_BY_FAMILY["crowbar"]   # 2x refined_ore, anvil


def recipe_takes(family, stock, tier=1, count=1):
    """What crafting `count` of `family` at `tier` would take from `stock`
    ({id: qty}), ingredient by ingredient as a craft chooses them (tools,
    blueprints and kept ingredients aside); None when the stock falls short.
    Shared by the ingredient tests (test_material_alternatives, test_light_recipes)."""
    stock = dict(stock)
    takes = {}
    for ingredient in crafting._RECIPES_BY_FAMILY[family]["ingredients"]:
        options = [o for o in ingredient.get("alternatives") or [ingredient] if o.get("consumed", True)]
        plan = crafting._choose_ingredient_option(options, tier, {}, stock, count)
        if plan is None:
            return None
        for concrete_id, qty in plan["parts"]:
            stock[concrete_id] -= qty
            takes[concrete_id] = takes.get(concrete_id, 0) + qty
    return takes


def _resolve(tier, stock, count=1):
    return recipe_takes("crowbar", stock, tier, count)


def test_higher_tier_fills_a_lower_requirement():
    assert _resolve(2, {"refined_ore_4": 5}) == {"refined_ore_4": 2}


def test_exact_tier_first_then_the_lowest_higher_one():
    takes = _resolve(2, {"refined_ore_2": 1, "refined_ore_3": 1, "refined_ore_5": 3}, count=2)
    assert takes == {"refined_ore_2": 1, "refined_ore_3": 1, "refined_ore_5": 2}


def test_lower_tier_never_fills_a_higher_requirement():
    assert _resolve(3, {"refined_ore_2": 10}) is None


def test_every_tool_and_kept_ingredient_is_a_tracked_item():
    """Crafting borrows tools and kept ingredients (a dagger) as item instances
    only (crafting._resolve_tool_for_craft): a recipe naming a stacked family as
    either could never be crafted."""
    from backend import items_catalog
    for family, recipe in crafting._RECIPES_BY_FAMILY.items():
        tool = recipe.get("tool") or []
        for tool_family in [tool] if isinstance(tool, str) else tool:
            assert items_catalog.ITEM_FAMILIES_BY_ID[tool_family].needs_item_definition, (family, tool_family)
        for ingredient in recipe["ingredients"]:
            for option in ingredient.get("alternatives") or [ingredient]:
                if not option.get("consumed", True):
                    assert option["category"] == "final", (family, option)
                    assert items_catalog.ITEM_FAMILIES_BY_ID[option["familyId"]].needs_item_definition, (family, option)


def test_tier_ids_run_from_the_exact_tier_up():
    assert crafting._ingredient_tier_ids("refined_ore", 5) == ["refined_ore_5", "refined_ore_6"]
    with pytest.raises(ValueError):
        crafting._ingredient_tier_ids("no_such_family", 1)


# ── Where crafting takes from ──────────────────────────────────────────


def test_craft_storage_is_home_or_resting_camp():
    assert crafting._craft_storage_type({"availability": {"inAdventure": False}}) == "home"
    assert crafting._craft_storage_type({"availability": {"inAdventure": True, "resting": True}}) == "camp"
    assert crafting._craft_storage_type({"availability": {"inAdventure": True, "resting": False}}) is None


def test_take_from_storage_first_then_carried_bags():
    split = crafting._split_craft_take(
        {"ore_1": 7, "anvil_1": 1},
        {"ore_1": 3, "anvil_1": 1},
        {"backpack": {"ore_1": 2}, "saddlepack": {}, "cart": {"ore_1": 5}},
    )
    assert split == ({"ore_1": 3, "anvil_1": 1}, {"backpack": {"ore_1": 2}, "cart": {"ore_1": 2}})
    assert crafting._split_craft_take({"ore_1": 20}, {"ore_1": 3}, {"backpack": {"ore_1": 2}}) is None


def test_camp_craft_returns_home_once_the_adventure_is_over():
    camp = {"crafting": {"activeCraft": {"storage": "camp"}}}
    assert crafting._craft_return_storage({**camp, "availability": {"inAdventure": True}}) == "camp"
    assert crafting._craft_return_storage({**camp, "availability": {"inAdventure": False}}) == "home"



# ── Item condition ─────────────────────────────────────────────────────

from backend import item_condition  # noqa: E402


def test_condition_levels_and_labels():
    assert [item_condition.label(q) for q in (4, 3, 2, 1)] == ["new", "used", "damaged", "broken"]
    assert item_condition.label(None) == "new"            # a stack has no condition
    assert item_condition.level(180) == 4                 # an unmigrated point value counts as new


def test_crafting_tool_chance_grows_with_the_batch_up_to_the_cap():
    assert item_condition.crafting_tool_chance(1) == pytest.approx(0.02)
    assert item_condition.crafting_tool_chance(10) == pytest.approx(0.2)
    assert item_condition.crafting_tool_chance(50) == pytest.approx(0.5)


def test_salvage_penalty_by_condition():
    from backend import recycling
    assert recycling.CONDITION_PENALTY == {"new": 0, "used": 10, "damaged": 25, "broken": 50}


def test_stations_are_tracked_items_that_craft_their_tier_and_below():
    assert players._is_tracked_item("anvil_1") and not players._is_tracked_item("ore_1")
    t1_anvil = {"instanceId": "a", "itemId": "anvil_1", "familyId": "anvil", "quality": 4, "location": "home"}
    character = {"gear": {"items": [t1_anvil]}}
    assert crafting._resolve_tool_for_craft(character, ["anvil"], 5) is None  # T1 anvil, T5 recipe
    t5_anvil = {**t1_anvil, "instanceId": "b", "itemId": "anvil_5"}
    found = crafting._resolve_tool_for_craft({"gear": {"items": [t1_anvil, t5_anvil]}}, ["anvil"], 3)
    assert found == ("instance_move", "b", "home", [])   # T5 anvil does a T3 recipe
    t1_axe = {"instanceId": "x", "itemId": "axe_1", "familyId": "axe", "quality": 4, "location": "home"}
    assert crafting._resolve_tool_for_craft({"gear": {"items": [t1_axe]}}, ["axe"], 3) is None


def test_station_wear_adds_up_per_item_like_any_tool():
    # 2% per item crafted, one roll for the batch, capped at 50%.
    assert item_condition.crafting_tool_chance(1) == pytest.approx(0.02)
    assert item_condition.crafting_tool_chance(10) == pytest.approx(0.2)
    assert item_condition.crafting_tool_chance(40) == pytest.approx(0.5)
