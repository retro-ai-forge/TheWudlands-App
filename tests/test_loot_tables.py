"""The loot tables (data/loot-tables.json, ARCHITECTURE.md "Loot"), rolled by
backend/loot.py (tests/test_loot.py). The writer picks a place and a level: the level sets the
worth, the place only the kind of goods, so the places must stay about even. Weapons,
armour, clothes and potions come from beaten enemies, in a place only as a rare find."""

import json
import re

from backend import item_condition, items_catalog
from backend.item_condition import SALVAGE_SHARE
from scripts import generate_loot_tables as tables

T = tables.TABLES
PLACES, GOODS, LEVELS, STEPS = T["places"], T["goods"], T["levels"], T["steps"]
FOES = {name: foe for name, foe in T["foes"].items() if name != "_comment"}
RULES = json.loads((items_catalog._DATA_DIR / "loot-rules.json").read_text())


def _rows():
    """Every table with weights: the places, the foes and what the containers hold."""
    return {**PLACES, **FOES, **T["containers"]["kinds"]}


def _dropped(goods_id):
    return {f for row in [*PLACES.values(), *FOES.values()] if any(goods_id in row[g] for g in tables.GRADES)
            for f in tables.families(row, goods_id)}


def test_every_goods_family_exists_in_all_six_tiers_but_the_pages():
    for goods_id, goods in GOODS.items():
        assert goods["grade"] in tables.GRADES
        assert sum(goods.get("condition", {"new": 100}).values()) == 100
        assert set(goods.get("condition", {})) <= set(SALVAGE_SHARE)
        for family, (least, most) in goods["families"].items():
            assert 1 <= least <= most, family
            # A container is a family per lock level; the lock is rolled when it drops.
            real = [f"{family}_{lock}" for lock in T["containers"]["locks"]] if goods_id == "containers" else [family]
            # Knowledge pages come in tiers 1 to 3 (decided 2026-12-31): a higher story gives tier 3.
            tiers = range(1, 4) if goods_id == "pages" else range(1, 7)
            for f in real:
                assert all(items_catalog.resolve_output_row(f, tier) for tier in tiers), f


def test_worn_things_have_a_condition_and_stacks_have_none():
    for goods_id, goods in GOODS.items():
        for family in goods["families"] if goods_id != "containers" else []:
            if items_catalog.ITEM_FAMILIES_BY_ID[family].needs_item_definition:
                assert "condition" in goods and goods["families"][family] == [1, 1], family


def test_each_place_gives_all_three_grades_and_narrows_only_what_it_gives():
    groups = {g["id"] for g in T["groups"]}
    for name, row in _rows().items():
        assert re.fullmatch(r"[a-z]+(_[a-z]+)*", name)
        for grade in tables.GRADES:
            assert row[grade], (name, grade)
            assert all(GOODS[g]["grade"] == grade and w > 0 for g, w in row[grade].items()), name
        given = {g for grade in (*tables.GRADES, "rare") for g in row.get(grade, {})}
        assert set(row["only"]) <= given, name
        for goods_id, chosen in row["only"].items():
            assert chosen and len(set(chosen)) == len(chosen)
            assert set(chosen) <= set(GOODS[goods_id]["families"]), (name, goods_id)
        assert "raws" not in given or "raws" in row["only"], name  # never any raw anywhere
    assert {p["group"] for p in PLACES.values()} == groups and len(PLACES) == 43


def test_foes_are_kinds_of_enemies_in_groups():
    assert {foe["group"] for foe in FOES.values()} == {g["id"] for g in T["foeGroups"]}
    assert len(FOES) == 14 and {"soldier", "outlaw", "wild_animal", "ghost", "undead", "monster_humanoid", "monster_land",
                                "monster_underground", "monster_water", "monster_air"} <= set(FOES)
    named = [example for foe in FOES.values() for example in foe["examples"]]
    assert all(foe["examples"] for foe in FOES.values()) and len(set(named)) == len(named)  # each belongs to one kind
    # The kind says what an enemy carries, not how strong it is: none is the one to farm.
    for grade in tables.GRADES:
        worths = {name: tables.grade_worth(foe, grade) for name, foe in FOES.items()}
        middle = tables.average(worths.values())
        uneven = {n: round(w) for n, w in worths.items() if abs(w / middle - 1) > 0.2}
        assert not uneven, (grade, round(middle), uneven)


def test_weapons_and_the_like_come_from_enemies_and_only_rarely_from_a_place():
    useful = {g for g, goods in GOODS.items() if goods.get("fromEnemies")}
    kinds = {"weapon", "armor", "shield", "potion"}
    for goods_id, goods in GOODS.items():
        if goods_id == "containers" or goods.get("salvageOnly"):
            continue
        for family in goods["families"]:
            kind = set(items_catalog.ITEM_FAMILIES_BY_ID[family].kind)
            # Arrows and bolts are supplies, a stack that is used up.
            stack = not items_catalog.ITEM_FAMILIES_BY_ID[family].needs_item_definition
            assert (goods_id in useful) == bool(kind & kinds and (not stack or "potion" in kind)), family
    for name, place in PLACES.items():
        assert not useful & {g for grade in tables.GRADES for g in place[grade]}, name
        assert place["rare"] and set(place["rare"]) <= useful, name
    for kind in T["containers"]["kinds"].values():
        assert not useful & {g for grade in tables.GRADES for g in kind[grade]} and "rare" not in kind
    for goods_id in useful:  # every one of them is carried by some enemy
        carried = {f for foe in FOES.values() if goods_id in foe[GOODS[goods_id]["grade"]] for f in tables.families(foe, goods_id)}
        assert carried == set(GOODS[goods_id]["families"]), goods_id
    chances = [level["rare"] for level in LEVELS.values()]
    assert chances == sorted(chances) and chances[-2] <= 3 and chances[-1] <= 10
    assert not set(PLACES) & set(FOES)


def test_ammunition_drops_wherever_something_that_shoots_it_can():
    # A good drop of its own (decided 2026-12-31), no longer one of many kinds of gear.
    # The sling takes fired clay shot as well as stones (2026-12-31): both lie wherever either does.
    shoots = {"bow": {"arrow"}, "crossbow": {"bolt"}, "sling": {"sling_stone", "clay_shot"}}
    assert set(GOODS["ammunition"]["families"]) == set().union(*shoots.values())
    assert not set().union(*shoots.values()) & set(GOODS["gear"]["families"])
    giving = {}
    for name, row in {**PLACES, **FOES}.items():
        needed = set().union(*(shoots[w] for w in row["only"].get("weapons", []) if w in shoots))
        assert not ({"sling_stone", "clay_shot"} & set(row["only"].get("ammunition", []))) or {
            "sling_stone", "clay_shot"} <= set(row["only"]["ammunition"]), name
        given = set(tables.families(row, "ammunition")) if "ammunition" in row["common"] else set()
        assert needed <= given, name
        if given:
            giving[name] = row["common"]["ammunition"] / sum(row["common"].values())
    # Most of all where armies and their enemies are.
    assert all(giving[name] > 0.2 for name in ("soldier", "battlefield", "army_camp", "quartermasters_store", "watchtower"))
    assert max(giving.values()) < 0.4 and len(set(giving) & set(PLACES)) == 14 and len(set(giving) & set(FOES)) == 5


def test_broken_weapons_and_armour_lie_where_scrap_lies():
    # Broken for good, they are only salvaged, as loot is (decided 2026-12-31).
    broken = GOODS["broken_gear"]
    assert [g for g, goods in GOODS.items() if goods.get("salvageOnly")] == ["broken_gear"]
    assert broken["grade"] == "fine" and broken["condition"] == {"broken": 100}  # for the raws in them, above scrap
    assert all(item_condition.lowest(f) == item_condition.BROKEN for f in broken["families"])
    holding = {name for name, place in PLACES.items() if "broken_gear" in place["fine"]}
    assert len(holding) == 12 and all("scrap" in PLACES[name]["common"] for name in holding)
    # What an enemy carries is often broken already.
    assert all(GOODS[g]["condition"]["broken"] >= 40 for g in ("weapons", "great_weapons", "armour"))


def test_all_loot_raws_and_chips_can_be_found_somewhere():
    loot = {f.family_id for f in items_catalog.ITEM_FAMILIES_BY_ID.values() if "loot" in f.kind}
    found = set().union(*(_dropped(g) for g in GOODS if g != "containers")) | {"coin", T["bits"]["family"]}
    found |= {f"{kind}_{lock}" for kind in _dropped("containers") for lock in T["containers"]["locks"]}
    assert loot - found == set()
    raws = {f.family_id for f in items_catalog.ITEM_FAMILIES_BY_ID.values() if "raw_resource" in f.kind}
    assert _dropped("raws") == raws


def test_old_coins_lie_in_most_places_more_often_than_not():
    chances = [p["coins"] for p in PLACES.values()]
    assert min(chances) >= 50 and max(chances) <= 100
    assert sum(c >= 75 for c in chances) > len(chances) / 2


def test_the_level_sets_the_worth_not_the_place():
    for level in LEVELS:
        worths = {name: tables.find_worth(p, level) for name, p in PLACES.items()}
        middle = tables.average(worths.values())
        uneven = {n: round(w) for n, w in worths.items() if abs(w / middle - 1) > 0.2}
        assert not uneven, (level, round(middle), uneven)


def test_small_finds_bring_the_most_raws_for_their_points():
    # Big finds win by what they are, small ones by the amount (decided 2026-12-30).
    per_point = [tables.average(tables.find_worth(p, lv) for p in PLACES.values()) / level["points"]
                 for lv, level in LEVELS.items()]
    assert list(LEVELS) == ["low", "medium", "high", "epic"]
    assert per_point == sorted(per_point, reverse=True) and per_point[-1] < 0.7 * per_point[0]


def test_the_ladder_only_goes_down():
    assert [s["from"] for s in STEPS] == sorted({s["from"] for s in STEPS}) and STEPS[0]["from"] == 1
    for level in LEVELS:
        worths = [tables.average(tables.find_worth(p, level, s) for p in PLACES.values()) for s in STEPS]
        assert all(a > b for a, b in zip(worths, worths[1:])), level
    for step in STEPS:
        assert len(step["tiers"]) == 3 and sum(step["tiers"]) == 100
    # Even an untouched run brings about what an adventure uses up (70 raw units): fights add
    # their own loot. Runs nobody paid for start where it is well below that.
    def run(step):
        return T["pointsPerRun"] * tables.average(tables.find_worth(p, lv, step) / LEVELS[lv]["points"]
                                                  for p in PLACES.values() for lv in ("low", "medium", "high"))
    free = STEPS[T["freeRuns"]["startStep"] - 1]
    assert 70 < run(STEPS[0]) < 100 and free["treasure"] == 0 and run(free) < 35


def test_levels_and_containers_add_up():
    for level in LEVELS.values():
        assert all(sum(thing.values()) == 100 and set(thing) <= set(tables.GRADES) for thing in level["gives"])
        assert sum(level["wear"].values()) == 100 and set(level["wear"]) <= set(SALVAGE_SHARE)
    box = T["containers"]
    assert sum(box["locks"].values()) == sum(box["grades"].values()) == 100
    locked = {k: v["lockLevels"] for k, v in RULES["containers"].items() if v["lockLevels"]}
    assert set(box["kinds"]) == set(locked) == set(GOODS["containers"]["families"])
    assert all(list(box["locks"]) == levels == list(box["things"]) for levels in locked.values())
    assert list(box["things"].values()) == sorted(box["things"].values())  # a harder lock holds more
    assert all("containers" not in row["treasure"] for row in box["kinds"].values())  # none inside another


def test_the_readable_tables_are_up_to_date():
    assert tables.DOC.read_text() == tables.render(), "run python scripts/generate_loot_tables.py"
