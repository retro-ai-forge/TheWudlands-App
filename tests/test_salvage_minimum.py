"""What an item's condition leaves of its salvage (backend/recycling.py
resolve_salvage_preview, data/item-conditions.json, decided 2026-12-31): a share
of the yield skill, station and charm give, and always at least one of the most
common raw material. And which station works which raw."""

import re
from pathlib import Path

import pytest

from backend import item_condition, items_catalog, recycling

CHARACTER = {"profession": {}, "gear": {"items": []}, "crafting": {}}
TIER = 2
CONDITIONS = ("new", "used", "damaged", "broken")
# Everything with a condition that can be salvaged.
WORN = sorted(f.family_id for f in items_catalog.ITEM_FAMILIES_BY_ID.values()
              if f.needs_item_definition and recycling.is_salvageable(f.family_id))


def _preview(family, condition, count=1):
    return recycling.resolve_salvage_preview(family, TIER, CHARACTER, count, condition=condition)


def _units(family, condition, count=1):
    return sum(m.recovered_units for m in _preview(family, condition, count))


@pytest.mark.parametrize("total, sword", [(25, (64, 54, 38, 19)), (55, (140, 119, 84, 42)), (91, (231, 196, 139, 69))])
def test_the_condition_takes_its_share_of_the_yield(monkeypatch, total, sword):
    # A sword gives back at most 254 raw units (the firewood of its 314 is burned); a
    # beginner's, a middling and the best yield.
    monkeypatch.setattr(recycling, "resolve_yield", lambda *a, **k: recycling.YieldBreakdown(total, 0, 0, 0))
    assert recycling.CONDITION_SHARE == {"new": 100, "used": 85, "damaged": 60, "broken": 30}
    assert sum(m.total_units for m in _preview("sword", "new")) == 254
    for condition, units in zip(CONDITIONS, sword):
        assert _units("sword", condition) == pytest.approx(units, abs=1), condition  # each raw is rounded alone


def test_everything_worn_gives_at_least_one_raw_and_never_more_the_worse_it_is():
    assert {"rope", "backpack", "anvil", "sword", "saddle", "fishing_pole"} <= set(WORN)
    for family in WORN:
        units = [_units(family, condition) for condition in CONDITIONS]
        assert units == sorted(units, reverse=True) and units[-1] >= 1, (family, units)
        assert recycling.flatten_recovery(_preview(family, "broken")), family  # something to hand back


def test_whatever_is_salvaged_gives_at_least_one_raw():
    # New ones and single units of a stack too (decided 2026-12-31): one arrow, one amulet.
    offered = {f: materials for f in items_catalog.ITEM_FAMILIES_BY_ID
               if recycling.is_salvageable(f) and (materials := _preview(f, "new"))}
    assert {"arrow", "torch", "clockwork", "amulet", "sword"} <= set(offered)
    assert set(filter(recycling.is_salvageable, items_catalog.ITEM_FAMILIES_BY_ID)) - set(offered) == {"firewood"}  # burned, never offered
    for family, materials in offered.items():
        assert recycling.flatten_recovery(materials), family


def test_the_minimum_is_one_of_the_most_common_raw_and_once_per_stack():
    materials = _preview("fishing_pole", "broken")
    common = max(materials, key=lambda m: m.total_units)
    assert common.recovered_units == 1 and common.minimum_bonus == 1
    assert all(m.minimum_bonus == 0 for m in materials if m is not common)
    assert all(m.minimum_bonus == 0 for m in _preview("sword", "broken"))  # its share is more
    assert [_units("clockwork", "new", count) for count in (1, 2, 40)] == [1, 1, 10]  # 40 give their 25%, not 40


def test_the_browser_shows_the_same_shares():
    popup = (Path(__file__).parent.parent / "app/main/welcome/character-preview/inventory/ChopBlockPopup.tsx").read_text()
    copy = re.search(r"SALVAGE_CONDITION_SHARE[^=]*= \{ (.*?) \};", popup).group(1)
    assert {k: int(v) for k, v in (pair.split(": ") for pair in copy.split(", "))} == item_condition.SALVAGE_SHARE


def test_raw_clockwork_salvages_into_ore_of_its_tier():
    # A fixed yield (data/salvage-yields.json, decided 2026-12-29). Ten clockwork bits
    # make one (2026-12-31), but the fixed yield wins: never back into the bits.
    assert recycling.is_salvageable("clockwork") and recycling.has_recipe("clockwork")
    assert not recycling.is_salvageable("ore")  # other raws stay raws
    (ore,) = _preview("clockwork", "new", count=10)
    assert ore.raw_family_id == "ore" and ore.total_units == 10
    # The usual salvage share applies: 25% with no station, profession or charm, 2.5 rounded up.
    assert recycling.SALVAGE_BASE_PERCENT == 25 and ore.recovered_units == 3
    assert recycling.flatten_recovery([ore]) == {f"ore_{TIER}": ore.recovered_units}


def test_every_fixed_yield_is_for_a_family_without_a_recipe_or_a_raw():
    for family, raws in recycling.SALVAGE_YIELDS.items():
        raw = "raw_resource" in items_catalog.ITEM_FAMILIES_BY_ID[family].kind
        assert not recycling.has_recipe(family) or raw, family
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
