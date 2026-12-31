"""Rolling loot (backend/loot.py) by the tables of data/loot-tables.json, and the
list of places writers read. The tables themselves: tests/test_loot_tables.py; loot
in a test run: tests/test_test_runs.py."""

import random
import re
from collections import Counter
from pathlib import Path

from backend import items_catalog, loot
from scripts import generate_loot_tables as tables

UNTOUCHED, PICKED_OVER, THINNED_OUT, NEARLY_BARE, BARE = loot.STEPS
GEAR_THAT_WEARS = {f for goods in loot.GOODS.values() if "condition" in goods for f in goods["families"]
                   if items_catalog.ITEM_FAMILIES_BY_ID[f].needs_item_definition}


def _things(place, level, tier, step, times, seed=1):
    rng = random.Random(seed)
    return [thing for _ in range(times) for thing in loot.find(place, level, tier, step, rng)]


def _worth(thing):
    family, condition = thing["family"], thing.get("condition")
    if family == loot.COIN:
        return thing["amount"] * tables.COIN_WORTH
    if family == loot.BITS:
        return thing["amount"] * tables.BITS_WORTH
    kind = re.sub(r"_(easy|fair|hard|insane)$", "", family)
    if kind in loot.GOODS["containers"]["families"]:
        return tables.unit_worth("containers", kind)
    goods = next(g for g, row in loot.GOODS.items() if family in row["families"])
    if condition and goods != "gear":
        return tables.worn_worth(family, condition)
    return thing["amount"] * tables.unit_worth(goods, family)


def test_the_step_follows_the_points_had_so_far():
    assert [loot.step_at(points)["name"] for points in (0, 11, 12, 23, 24, 36, 48, 500)] == [
        "untouched", "untouched", "picked over", "picked over", "thinned out", "nearly bare", "bare", "bare"]
    assert [loot.epic_step(taken)["name"] for taken in (0, 1, 4, 9)] == ["untouched", "picked over", "bare", "bare"]


def test_every_place_and_level_gives_real_things_of_about_the_story_tier():
    rng = random.Random(5)
    for place in loot.PLACES:
        for level in loot.LEVELS:
            for _ in range(20):
                things = loot.find(place, level, 4, UNTOUCHED, rng)
                assert 1 <= len(things) <= 2 and sum(t["family"] in (loot.COIN, loot.BITS) for t in things) <= 1
                for thing in things:
                    entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID[thing["id"]]
                    assert (entry.family_id, entry.tier) == (thing["family"], thing["tier"]) and thing["amount"] >= 1
                    assert thing["tier"] in (4, 5) or (thing["family"].startswith("page_") and thing["tier"] == 3)
                    assert ("condition" in thing) == (thing["family"] in GEAR_THAT_WEARS), thing


def test_what_is_rolled_is_worth_what_the_tables_say():
    # The doc's numbers (scripts/generate_loot_tables.py) are worked out apart from the roller.
    rng = random.Random(11)
    for level in loot.LEVELS:
        for step in (UNTOUCHED, THINNED_OUT):
            expected = tables.average(tables.find_worth(p, level, step) for p in loot.PLACES.values())
            rounds = 60
            total = sum(_worth(t) for place in loot.PLACES for _ in range(rounds) for t in loot.find(place, level, 6, step, rng))
            assert abs(total / (rounds * len(loot.PLACES)) / expected - 1) < 0.12, (level, step["name"])


def test_a_find_is_of_the_story_tier_or_one_beside_it():
    # Decided 2026-12-31: a bit of the next tier while the story is fresh, and never two tiers below.
    for step in loot.STEPS:
        for story_tier in range(1, 7):
            around = [min(6, max(1, story_tier + off)) for off in (-1, 0, 1)]
            tiers = [t["tier"] for t in _things("forest", "low", story_tier, step, 1500) if t["family"] != loot.COIN]
            for tier in range(1, 7):
                expected = sum(p for t, p in zip(around, step["tiers"]) if t == tier) / 100
                assert abs(tiers.count(tier) / len(tiers) - expected) < 0.06, (step["name"], story_tier, tier)
                assert expected or tier not in tiers, (step["name"], story_tier, tier)


def test_lower_steps_give_lower_tiers_and_no_treasure():
    treasures = {f for g, goods in loot.GOODS.items() if goods["grade"] == "treasure" and g != "containers" for f in goods["families"]}
    for step, tiers in ((PICKED_OVER, {4, 5, 6}), (THINNED_OUT, {4}), (NEARLY_BARE, {4}), (BARE, {4})):
        things = _things("army_camp", "high", 5, step, 300)
        assert {t["tier"] for t in things} == tiers, step["name"]
        if step is not PICKED_OVER:
            # Worn-out armour is a fine find, for its raws.
            assert not treasures - set(loot.GOODS["broken_gear"]["families"]) & {t["family"] for t in things}
            assert not any(t["family"].startswith("strongbox") for t in things)
    assert {t["tier"] for t in _things("army_camp", "low", 1, NEARLY_BARE, 100)} == {1}  # never below tier 1


def test_an_epic_never_gives_a_broken_thing_and_small_finds_nothing_better_than_damaged():
    # Decided 2026-12-31, for weapons, armour, shields and clothes; a rope or a bedroll keeps its own chances.
    fought_in = {f for goods in loot.GOODS.values() if goods.get("fromEnemies") or goods.get("salvageOnly") for f in goods["families"]}
    found = {level: Counter() for level in loot.LEVELS}
    for level in loot.LEVELS:
        for step in loot.STEPS[:4]:
            for place in ("battlefield", "crypt"):
                things = _things(place, level, 3, step, 6000 if level in ("low", "epic") else 2000)
                found[level].update(t["condition"] for t in things if t["family"] in fought_in and "condition" in t)
    for level in ("low", "medium"):
        assert set(found[level]) == {"damaged", "broken"}
        assert found[level]["damaged"] < 0.12 * found[level]["broken"]
    assert set(found["epic"]) == {"new", "used", "damaged"}
    assert found["epic"]["damaged"] > 4 * (found["epic"]["used"] + found["epic"]["new"])
    assert found["epic"]["used"] > found["epic"]["new"]
    assert found["high"]["broken"] > 3 * (found["high"]["used"] + found["high"]["damaged"]) and "new" not in found["high"]


def test_clockwork_bits_lie_beside_a_find_only_where_the_place_has_them():
    # Decided 2026-12-31: they share the one roll with the coins.
    with_bits = {name for name, place in loot.PLACES.items() if place.get("bits")}
    assert with_bits == {"smithy", "workshop", "battlefield", "watchtower", "thieves_den", "clockwork_vault"}
    assert all(place["coins"] + place.get("bits", 0) <= 100 for place in loot.PLACES.values())
    for place in loot.PLACES:
        families = Counter(t["family"] for t in _things(place, "medium", 3, UNTOUCHED, 400, seed=3))
        if place in with_bits:
            share = families[loot.BITS] / 400 * 100
            assert abs(share - loot.PLACES[place]["bits"]) < 8, place
            assert all(t["amount"] >= 2 for t in _things(place, "medium", 3, UNTOUCHED, 50) if t["family"] == loot.BITS)
        else:
            assert not families[loot.BITS], place


def test_knowledge_pages_never_come_above_tier_3():
    # Pages are made in tiers 1 to 3 (decided 2026-12-31): a tier 6 library gives tier 3 pages.
    pages = [t for t in _things("library", "high", 6, UNTOUCHED, 400, seed=9) if t["family"].startswith("page_")]
    assert pages and {t["tier"] for t in pages} == {3}
    assert {t["id"] for t in pages} <= {f"page_{a}_3" for a in (
        "might", "agility", "endurance", "precision", "will", "insight", "lore", "presence")}


def test_leftovers_are_a_few_coins():
    rng = random.Random(2)
    for step in loot.STEPS:
        left = [loot.leftover(3, step, rng) for _ in range(300)]
        assert all(len(things) == 1 and things[0]["family"] == loot.COIN for things in left)
        assert {things[0]["amount"] for things in left} == ({1, 2, 3} if step in (UNTOUCHED, PICKED_OVER) else
                                                            {1, 2} if step is THINNED_OUT else {1})
        assert {things[0]["tier"] for things in left} <= {2, 3, 4}


def test_epic_is_a_treasure_or_the_rare_find():
    kinds = set(loot.PLACES["crypt"]["treasure"]) | set(loot.PLACES["crypt"]["rare"])
    fitting = {f for g in kinds for f in tables.families(loot.PLACES["crypt"], g)}
    for step in (UNTOUCHED, PICKED_OVER):
        for thing in _things("crypt", loot.EPIC, 3, step, 200):
            family = re.sub(r"_(easy|fair|hard|insane)$", "", thing["family"])
            assert family in fitting or family == loot.COIN


def test_the_handbook_lists_the_places_of_the_tables():
    text = (Path(__file__).resolve().parent.parent / "app" / "create" / "tools" / "lootPlaces.ts").read_text()
    listed = re.findall(r'group: "([^"]+)",\s*places: \[(.*?)\]', text, re.S)
    assert {group: re.findall(r'"([a-z_]+)"', places) for group, places in listed} == {
        g["name"]: [p for p, row in loot.PLACES.items() if row["group"] == g["id"]] for g in loot.TABLES["groups"]}
    handbook = (Path(__file__).resolve().parent.parent / "app" / "create" / "tools" / "Loot.tsx").read_text()
    for level, row in loot.LEVELS.items():
        points = "none" if level == loot.EPIC else row["points"]
        assert f"<td className={{styles.highlight}}>{level}</td>\n            <td>{points}</td>" in handbook
    assert f"A run pays out {loot.POINTS_PER_RUN} loot points" in handbook
