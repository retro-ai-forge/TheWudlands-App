"""Worn-item salvage minimum (backend/recycling.py resolve_salvage_preview,
data/item-conditions.json "salvageMinimum"): a damaged or broken item whose
recipe holds more than that condition's minRawUnits raw units gives back at
least `units` of its most common raw material, even when the condition
penalty leaves nothing."""

from pathlib import Path

import pytest

from backend import item_condition, items_catalog, recycling

CHARACTER = {"profession": {}, "gear": {"items": []}, "crafting": {}}
MINIMUM = item_condition.SALVAGE_MINIMUM
TIER = 2


def _preview(family, condition, count=1):
    return recycling.resolve_salvage_preview(family, TIER, CHARACTER, count, condition=condition)


def _family(low: int, high: float) -> str:
    """The first recipe whose raw total per item is above `low` and at most `high`."""
    for family in sorted(recycling._RECIPES_BY_FAMILY):
        try:
            total = sum(m.total_units for m in _preview(family, "new"))
        except ValueError:
            continue
        if low < total <= high:
            return family
    raise AssertionError(f"no recipe with {low} < raw <= {high}")


@pytest.mark.parametrize("condition", ["damaged", "broken"])
def test_a_big_enough_recipe_gives_at_least_one_of_its_most_common_raw(condition):
    rule = MINIMUM[condition]
    materials = _preview(_family(rule["minRawUnits"], float("inf")), condition)
    common = max(materials, key=lambda m: m.total_units)
    assert common.recovered_units >= rule["units"]
    assert all(m.minimum_bonus == 0 for m in materials if m is not common)
    assert recycling.flatten_recovery(materials)  # something to hand back


@pytest.mark.parametrize("condition", ["damaged", "broken"])
def test_a_small_recipe_gets_no_minimum(condition):
    materials = _preview(_family(0, MINIMUM[condition]["minRawUnits"]), condition)
    assert all(m.minimum_bonus == 0 for m in materials)


def test_thresholds_are_15_for_damaged_and_50_for_broken():
    assert MINIMUM["damaged"] == {"minRawUnits": 15, "units": 1}
    assert MINIMUM["broken"] == {"minRawUnits": 50, "units": 1}
    # a recipe between the two: damaged gets the minimum, broken does not
    family = _family(15, 50)
    assert any(m.minimum_bonus for m in _preview(family, "damaged"))
    assert not any(m.minimum_bonus for m in _preview(family, "broken"))


def test_new_and_used_items_get_no_minimum():
    family = _family(MINIMUM["broken"]["minRawUnits"], float("inf"))
    for condition in ("new", "used"):
        assert all(m.minimum_bonus == 0 for m in _preview(family, condition))


def test_minimum_counts_per_item():
    family = _family(MINIMUM["broken"]["minRawUnits"], float("inf"))
    common = max(_preview(family, "broken", count=3), key=lambda m: m.total_units)
    assert common.recovered_units >= 3


def test_a_higher_yield_is_not_cut_back(monkeypatch):
    family = _family(MINIMUM["broken"]["minRawUnits"], float("inf"))
    monkeypatch.setattr(recycling, "resolve_yield", lambda *a, **k: recycling.YieldBreakdown(25, 30, 30, 6))
    common = max(_preview(family, "broken"), key=lambda m: m.total_units)
    assert common.minimum_bonus == 0 and common.recovered_units > 1


def test_raw_clockwork_salvages_into_ore_of_its_tier():
    # A fixed yield (data/salvage-yields.json, decided 2026-12-29): no recipe needed.
    assert recycling.is_salvageable("clockwork") and not recycling.has_recipe("clockwork")
    assert not recycling.is_salvageable("ore")  # other raws stay raws
    (ore,) = _preview("clockwork", "new", count=10)
    assert ore.raw_family_id == "ore" and ore.total_units == 10
    # The usual salvage share applies: 25% with no station, profession or charm, 2.5 rounded up.
    assert recycling.SALVAGE_BASE_PERCENT == 25 and ore.recovered_units == 3
    assert recycling.flatten_recovery([ore]) == {f"ore_{TIER}": ore.recovered_units}


def test_every_fixed_yield_is_for_a_family_without_a_recipe():
    for family, raws in recycling.SALVAGE_YIELDS.items():
        assert not recycling.has_recipe(family), family
        assert all(isinstance(units, int) and units > 0 for units in raws.values())


# --- which station raises which raw's share (data/salvage-yields.json "stations") ---


def test_every_raw_has_its_stations_and_every_station_a_raw():
    raws = {e.family_id for e in items_catalog.ITEM_CATALOG_ENTRIES if "raw_resource" in e.kind}
    stations = {e.family_id for e in items_catalog.ITEM_CATALOG_ENTRIES if "tool" in e.kind}
    assert set(recycling.SALVAGE_STATIONS) == raws and len(raws) == 21
    assert {s for names in recycling.SALVAGE_STATIONS.values() for s in names} == stations and len(stations) == 15


def test_the_players_guide_lists_the_same_stations():
    guide = (Path(__file__).parent.parent / "docs" / "PLAYERS.md").read_text()
    table = guide.split("| Material | Stations that help |\n|---|---|\n")[1].split("\n\n")[0]
    listed = {}
    for line in table.splitlines():
        materials, stations = (cell.strip().lower() for cell in line.strip("|").split("|"))
        for material in materials.split(", "):
            listed[material.replace("monster parts", "monster_part")] = [
                s.replace("'", "").replace(" ", "_") for s in stations.split(", ")]
    assert listed == recycling.SALVAGE_STATIONS


def test_each_raw_takes_its_own_best_station():
    def share(raw, *stations):
        items = [{"itemId": f"{f}_{t}", "familyId": f, "location": where} for f, t, where in stations]
        return recycling.resolve_yield({"profession": {}, "gear": {"items": items}}, raw).tool

    here = [("anvil", 2, "home"), ("furnace", 4, "home"), ("workbench", 6, "home")]
    assert (share("ore", *here), share("clockwork", *here), share("wood", *here), share("herbs", *here)) == (20, 10, 30, 0)
    assert share("ore", ("anvil", 3, "camp")) == 15
    assert not any(share("ore", ("anvil", 6, where)) for where in ("backpack", "saddlepack", "cart", "body", "crafting"))
