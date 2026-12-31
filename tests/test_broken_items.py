"""Broken things (decided 2026-12-31, data/item-conditions.json "brokenStillWorks"):
new, used and damaged are the levels a thing can be used in; broken, it does
nothing any more and waits for the chopping block. Only creatures still work,
and are gone below broken. Equipping is tested in test_equipment.py, crafting
in test_players.py."""

import re
from pathlib import Path

from backend import crafting, foraging, item_condition, items_catalog, recycling

INVENTORY = Path(__file__).parent.parent / "app/main/welcome/character-preview/inventory"
FAMILIES = items_catalog.ITEM_FAMILIES_BY_ID


def _piece(family: str, quality, location: str = "backpack") -> dict:
    return {"instanceId": f"{family}-{quality}", "itemId": f"{family}_1", "familyId": family,
            "quality": quality, "location": location, "slotRef": []}


def _creature(family) -> bool:
    """A mount or a companion itself, not what it wears."""
    return any({"Mount", "Companion"} & set(group) for group in family.equip_slots)


def test_everything_with_a_condition_breaks_for_good_except_creatures():
    for family, info in FAMILIES.items():
        if info.needs_item_definition:
            wrecks = [item_condition.is_wreck(_piece(family, q)) for q in (4, 3, 2, 1)]
            assert wrecks == [False, False, False, not _creature(info)], family
    creatures = {f for f, info in FAMILIES.items() if _creature(info)}
    assert len(creatures) == 11 and {"steed_mount", "dark_companion"} <= creatures
    assert not {"hunters_charm", "ghost_charm", "saddle", "cart"} & creatures
    assert not item_condition.is_wreck({**_piece("arrow", None), "quantity": 5})  # a stack has no condition


def test_a_wreck_is_salvaged_and_wears_no_further():
    for family, info in FAMILIES.items():
        if info.needs_item_definition and not _creature(info):
            assert recycling.is_salvageable(family), family
    # A craft that borrowed them before the rule can't wear them away either.
    borrowed = [{"instanceId": f"{f}-1", "source": "home", "slotRef": [], "wear": 1} for f in ("axe", "anvil")]
    kept, returned = crafting._release([_piece("axe", 1, "crafting"), _piece("anvil", 1, "crafting")], borrowed, "home")
    assert kept == [] and [(i["familyId"], i["quality"]) for i in returned] == [("axe", item_condition.BROKEN), ("anvil", item_condition.BROKEN)]


def test_a_broken_station_raises_no_salvage_share():
    def share(*stations):
        return recycling.resolve_yield({"gear": {"items": [_piece(f, q, "home") for f, q in stations]}}, "ore").tool
    assert share(("anvil", item_condition.DAMAGED)) == 5
    assert share(("anvil", item_condition.BROKEN)) == 0
    assert share(("anvil", item_condition.BROKEN), ("furnace", item_condition.USED)) == 5


def test_a_broken_bag_holds_nothing_more():
    for bag, tiers in items_catalog.BAG_CAPACITY_BY_ID.items():
        worn = [{"gear": {"items": [_piece(bag, q, "body")]}} for q in (item_condition.DAMAGED, item_condition.BROKEN)]
        assert [items_catalog.bag_capacity(c, bag) for c in worn] == [tiers[f"{bag}_1"], 0], bag


def test_broken_gear_helps_no_trip():
    doc = {"gear": {"items": [_piece(f, 1) for f in ("pickaxe", "cart", "grappling_hook")] + [_piece("winged_companion", 1)]}}
    assert not any(foraging._carries_family(doc, f) for f in ("pickaxe", "cart", "grappling_hook"))
    assert foraging._carries_family(doc, "winged_companion")  # dying, it still helps


def test_a_companions_broken_charm_helps_no_more():
    def charm_and_hint(quality):
        worn = [{**_piece("winged_companion", 1, "body"), "slotRef": ["Companion"]},
                {**_piece("flying_charm", quality, "body"), "slotRef": ["Charm"]}]
        return foraging._companion_charm({"gear": {"items": worn}}, "feather")
    assert charm_and_hint(item_condition.DAMAGED)[0]["familyId"] == "flying_charm"  # on a dying companion too
    assert charm_and_hint(item_condition.BROKEN) == (None, None)


def test_a_broken_hunters_charm_brings_no_luck():
    def share(quality):
        charm = {**_piece("hunters_charm", quality, "body"), "slotRef": ["Neck"]}
        return recycling.resolve_yield({"gear": {"items": [charm]}}, "ore").charm
    assert (share(item_condition.DAMAGED), share(item_condition.BROKEN)) == (1, 0)


def test_the_browser_follows_the_same_rule():
    text = (INVENTORY / "condition.ts").read_text()
    still = re.search(r"const STILL_WORKS_SLOTS = \[(.*?)\];", text).group(1)
    assert set(re.findall(r'"(\w+)"', still)) == item_condition.STILL_WORKS_SLOTS
    block = re.search(r"const WRECK_TEXT.*?= \{(.*?)\n\};", text, re.S).group(1)
    kinds = {k for info in FAMILIES.values() for k in info.kind}
    assert set(re.findall(r"^  (\w+):", block, re.M)) <= kinds | set(FAMILIES)
    default = re.search(r'const WRECK_DEFAULT = "(.*?)";', text).group(1)
    assert all("salvage" in line for line in [*block.strip().splitlines(), default])
