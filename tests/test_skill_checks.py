"""Skill checks (ARCHITECTURE.md "Skill checks").

- The list (backend/data/skill-checks.json), shown in Creator Tools: everything
  it names must exist - attributes, items, Legend names, genres.
- The rolling (backend/skill_checks.py): the odds and the harm are those the
  plan promises, for the average hero of 90 points and for weak and strong ones.
"""

import ast
import json
import math
import random
import re
from pathlib import Path

import pytest

from backend import recycling, skill_checks
from backend.condition import group_of
from backend.items_catalog import _FINAL_CATALOG_FILES
from backend.legend import LEGEND_KEYS

DATA = Path(__file__).parent.parent / "backend" / "data"
CHECKS = json.loads((DATA / "skill-checks.json").read_text())
SKILLS = [skill for group in CHECKS["groups"] for skill in group["skills"]]
LEVELS = [level["id"] for level in CHECKS["levels"]]
ATTRIBUTES = {"migh", "agil", "endu", "prec", "will", "insi", "lore", "pres"}


def test_names_need_no_quotes_and_never_clash():
    # <<check climb_up hard ...>>: a skill and a level stand side by side.
    names = [skill["id"] for skill in SKILLS] + LEVELS
    assert len(names) == len(set(names))
    assert all(re.fullmatch(r"[a-z]+(_[a-z]+)?", name) for name in names)
    assert LEVELS == ["easy", "fair", "hard", "insane"]


def test_every_skill_averages_two_attributes_and_has_gear_that_exists():
    families = {
        row["familyId"] for name in _FINAL_CATALOG_FILES for row in json.loads((DATA / name).read_text())
    }
    for group in CHECKS["groups"]:
        if group["name"] == "Attributes":
            continue
        for skill in group["skills"]:
            assert skill["use"], skill["id"]
            assert len(set(skill["attributes"])) == 2 and set(skill["attributes"]) <= ATTRIBUTES, skill["id"]
            # Without gear that helps, a hard check would never be fair.
            assert skill["gear"] and set(skill["gear"]) <= families, skill["id"]


def test_every_attribute_has_a_check_of_its_own_that_no_item_helps():
    checks = next(group for group in CHECKS["groups"] if group["name"] == "Attributes")["skills"]
    # Named as stories read them: <<check might hard ...>>, like $char[1].might.
    assert [check["id"] for check in checks] == list(skill_checks.STORY_NAMES.values())
    for check in checks:
        assert check["use"] and check["gear"] == [], check["id"]
        assert [skill_checks.STORY_NAMES[a] for a in check["attributes"]] == [check["id"]]


def _skills(runes):
    return [skill for rune in runes for skill in rune["skills"]]


def test_each_great_rune_has_its_own_place_and_field():
    runes = CHECKS["runes"]
    assert [rune["place"] for rune in runes] == list(range(1, 11))  # the places on the soul page
    page = (DATA.parents[1] / "app/main/welcome/character-preview/chakras.ts").read_text()
    named = re.findall(r'number: (\d+), label: "([^"]+)"', page)
    assert named == [(str(rune["place"]), rune["name"]) for rune in runes]
    # Its own field: a few skills, and only calling a soul back belongs to two, Spirit and Life.
    assert all(5 <= len(rune["skills"]) <= 7 for rune in runes)
    helped = _skills(runes)
    assert {skill for skill in helped if helped.count(skill) > 1} == {"channel"}


def _drawn():
    """The numbers scripts/draw_soul_lines.py draws the soul page from (read, not run: it needs numpy)."""
    source = (DATA.parents[1] / "scripts/draw_soul_lines.py").read_text()
    return {node.targets[0].id: ast.literal_eval(node.value) for node in ast.parse(source).body
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in ("LINES", "WOUND", "PLACES", "CROSSROADS")}


def test_the_soul_page_puts_each_place_on_its_ring_in_the_picture():
    page = (DATA.parents[1] / "app/main/welcome/character-preview/chakras.ts").read_text()
    drawn = _drawn()
    places = [(float(left) * 8.66, float(top) * 14.93) for top, left in re.findall(r"top: ([\d.]+), left: ([\d.]+)", page)]
    assert len(places) == len(drawn["PLACES"]) == 10
    assert all(abs(a - b) < 1 for place, ring in zip(places, drawn["PLACES"]) for a, b in zip(place, ring))
    crossroads = [(name, float(top) * 14.93) for name, top in re.findall(r'name: "(\w+)",\s+top: ([\d.]+)', page)]
    assert [(name, round(top)) for name, top in crossroads] == [(name, y) for name, (_, y) in drawn["CROSSROADS"].items()]


def test_the_lines_that_wake_are_the_lines_that_hold_a_rune():
    root = DATA.parents[1]
    page = (root / "app/main/welcome/character-preview/chakras.ts").read_text()
    straight = {name: (int(a), int(b)) for name, a, b in re.findall(r'name: "(\w+)", joins: \[(\d+), (\d+)\]', page)}
    crossings = [re.findall(r'name: "(\w+)", place: (\d+)', part) for part in page.split("lines: [")[1:]]
    assert sorted(map(list, CHECKS["runeLines"])) == sorted(
        [list(ends) for ends in straight.values()] + [[int(place) for _, place in crossing] for crossing in crossings])
    # Wound: one of the two lines of each two places that share two.
    drawn, lines = _drawn(), CHECKS["runeLines"]
    pairs = {(a, b) for a in range(1, 11) for b in range(a + 1, 11) if sum(a in ends and b in ends for ends in lines) == 2}
    assert sorted(straight[name] for name in drawn["WOUND"]) == sorted(pairs)
    # Each line is drawn, and has its picture.
    assert set(drawn["LINES"]) == set(straight) | {name for crossing in crossings for name, _ in crossing}
    for name in [*drawn["LINES"], *drawn["CROSSROADS"], "web"]:
        assert (root / f"public/images/character/soul/{name}.webp").is_file(), name


def test_each_line_at_a_ring_counts_one():
    names = {rune["place"]: rune["name"] for rune in CHECKS["runes"]}
    lines = [{names[place] for place in ends} for ends in CHECKS["runeLines"]]

    def held(name, *others):  # as runeConnections in app/lib/runes.ts
        return sum(name in ends and bool((ends - {name}) & set(others)) for ends in lines)

    # The most a place can have (decided 2026-12-30): the lines that end at its ring, a wound pair is one line.
    assert {name: held(name, *(set(names.values()) - {name})) for name in names.values()} == {
        "Mind": 1, "Senses": 2, "Voice": 2, "Heart": 4, "Force": 2, "Spirit": 2, "Life": 6, "Motion": 1, "Craft": 1, "Shadow": 1,
    }
    # A crossroads holds with one line, however many meet there; the wound line beside it is the second.
    assert held("Shadow", "Motion") == held("Shadow", "Motion", "Craft", "Life") == 1
    assert held("Voice", "Mind") == held("Voice", "Senses") == 1 and held("Voice", "Heart") == held("Heart", "Voice") == 2
    assert held("Force", "Life") == held("Life", "Spirit") == 2 and held("Life", "Heart") == 1
    assert held("Force", "Spirit", "Shadow", "Heart") == 0  # nothing but Life reaches it


def test_every_skill_has_a_great_or_a_general_rune_and_an_attribute_check_none():
    great, general = CHECKS["runes"], CHECKS["generalRunes"]
    assert set(_skills(great + general)) == {
        skill["id"] for group in CHECKS["groups"] if group["name"] != "Attributes" for skill in group["skills"]
    }
    # At home nowhere, for the everyday skills: most of each rune's are in no great rune, the others may be.
    assert len(general) == 5 and not any("place" in rune for rune in general)
    for rune in general:
        everyday = set(rune["skills"]) - set(_skills(great))
        assert 4 <= len(rune["skills"]) <= 5 and len(everyday) * 2 >= len(rune["skills"]), rune["id"]
    assert len(_skills(general)) == len(set(_skills(general)))


def test_scratched_runes_help_with_one_skill_of_the_stronger_ones():
    strong, scratched = CHECKS["runes"] + CHECKS["generalRunes"], CHECKS["scratchedRunes"]
    every = strong + scratched
    assert len({rune["id"] for rune in every}) == len(every)
    assert all(rune["id"] == "rune_" + rune["name"].lower().replace(" ", "_") for rune in every)
    assert all(len(rune["skills"]) == len(set(rune["skills"])) for rune in every)
    # For beginners: one skill each, no two alike, and a stronger rune has it too.
    assert all(len(rune["skills"]) == 1 for rune in scratched) and not any("place" in rune for rune in scratched)
    assert len(_skills(scratched)) == len(set(_skills(scratched))) and set(_skills(scratched)) <= set(_skills(strong))


def test_no_kind_of_hero_is_left_out():
    used = [attribute for skill in SKILLS for attribute in skill["attributes"]]
    assert min(used.count(attribute) for attribute in ATTRIBUTES) >= 8


def test_harm_grows_with_its_size_and_the_level():
    # Each level: the least and the most points a failure takes in a tier 1 story.
    points = [[CHECKS["harm"][size][level] for level in LEVELS] for size in ("light", "medium", "heavy")]
    for row in points:
        assert all(0 <= least <= most for least, most in row) and row == sorted(row)
    for smaller, bigger in zip(points, points[1:]):
        assert all(a[0] <= b[0] and a[1] <= b[1] for a, b in zip(smaller, bigger)) and smaller[-1] < bigger[-1]
    assert CHECKS["harmPerTier"] > 0
    for skill in SKILLS:
        if "harm" in skill:
            assert skill["harm"]["size"] in CHECKS["harm"], skill["id"]
            assert skill["harm"]["to"] and set(skill["harm"]["to"]) <= ATTRIBUTES, skill["id"]
            # It never crosses from Body to Soul.
            assert len({group_of(attribute) for attribute in skill["harm"]["to"]}) == 1, skill["id"]


def test_deeds_and_warnings_name_what_exists():
    genres = {
        genre["id"] for category in json.loads((DATA / "story-genres.json").read_text())["categories"]
        for genre in category["genres"]
    }
    for skill in SKILLS:
        legend = skill.get("legend", {})
        assert set(legend) <= {"success", "failure"}, skill["id"]
        assert all(name in LEGEND_KEYS and points > 0 for part in legend.values() for name, points in part.items())
        assert skill.get("genre") is None or skill["genre"] in genres, skill["id"]
    # Trying it is the deed, whatever comes of it, and its readers are warned.
    dark = {skill["id"]: skill for skill in SKILLS if skill.get("genre")}
    assert {name: skill["genre"] for name, skill in dark.items()} == {
        "torture": "gore", "punish": "gore", "use_poison": "evil", "tempt": "evil", "raise_dead": "evil", "possess": "evil",
        "drain": "evil", "curse": "evil", "dominate": "evil",
    }
    assert all(skill["legend"]["success"] == skill["legend"]["failure"] for skill in dark.values())


# --- the rolling ---------------------------------------------------------------

def _hero(attribute=11, *equipment, body=None, **more):
    """A hero with the same points in every attribute; the average one has 11."""
    hero = {name: attribute for name in skill_checks.STORY_NAMES.values()}
    if body is not None:
        share, rest = divmod(body, 4)
        names = ("might", "agility", "endurance", "precision")
        hero.update({name: share + (i < rest) for i, name in enumerate(names)})
    return {**hero, "equipment": list(equipment), **more}


def _odds(hero, tier=1, skill="climb_up"):
    return [skill_checks.odds(skill, level, tier, hero) for level in LEVELS]


def test_the_odds_of_the_plan():
    assert _odds(_hero()) == [80, 60, 30, 5]
    assert _odds(_hero(), tier=6) == [40, 20, 5, 5]
    for tier in range(1, 7):  # the right gear is worth the same in every tier
        assert _odds(_hero(11, f"ladder_{tier}"), tier) == [95, 78, 48, 23]
        assert _odds(_hero(17, f"ladder_{tier}"), tier) == [95, 90, 60, 35]
        # With the great rune beside it, as much as an item alone gave before there were runes.
        assert _odds(_hero(11, f"ladder_{tier}", runes=[f"rune_motion_{tier}"]), tier) == [95, 85, 55, 30]


def test_gear_one_tier_old_still_helps():
    assert _odds(_hero(11, "ladder_5"), tier=6) == [79, 59, 29, 7]
    assert _odds(_hero(11, "ladder_4"), tier=6) == [66, 46, 16, 7]
    # And takes half of the harm off instead of three quarters: 36-126 points without gear.
    falls = [sum(skill_checks.harm("climb_up", "insane", 6, _hero(100, "ladder_5"), random.Random(n)).values()) for n in range(300)]
    assert 18 <= min(falls) and max(falls) <= 63 and max(falls) > 126 / 4


def _run(tier, item=0, *runes):
    """An average hero's chances to `run` (Motion, Road and Puffing Pebble help) with an item and runes."""
    return _odds(_hero(11, *([f"waterskin_{item}"] if item else []), runes=runes), tier, "run")


def test_what_each_rune_gives():
    # Fair at the rune's own tier; every tier of the story takes 8 (ARCHITECTURE.md "Runes").
    def adds(rune, tiers):
        return [_run(tier, 0, f"{rune}_{tier}")[1] - (60 - 8 * (tier - 1)) for tier in tiers]

    assert adds("rune_motion", range(1, 7)) == [12, 20, 28, 36, 44, 52]
    assert adds("rune_road", range(1, 7)) == [6, 14, 22, 30, 38, 46]
    assert adds("rune_puffing_pebble", range(1, 4)) == [3, 11, 19]
    # So a rune of the story's tier is worth the same in every tier, a scratched one too as far as it goes.
    for rune, most, chances in (("rune_motion", 6, [92, 72, 42, 17]), ("rune_road", 6, [86, 66, 36, 11]),
                                ("rune_puffing_pebble", 3, [83, 63, 33, 8])):
        assert all(_run(tier, 0, f"{rune}_{tier}") == chances for tier in range(1, most + 1)), rune
    assert [_run(3, 0, f"rune_puffing_pebble_{own}") for own in (1, 2)] == [[72, 52, 22, 6], [77, 57, 27, 6]]
    # Two thirds for each tier below the story's, never more for one above it.
    assert [_run(6, 0, f"rune_motion_{own}")[0] - 40 for own in range(1, 7)] == [7, 10, 15, 23, 35, 52]
    assert _run(2, 0, "rune_motion_6") == _run(2, 0, "rune_motion_2")
    # Only the skills of its own list, and never an attribute check.
    assert _odds(_hero(runes=["rune_motion_6", "rune_road_6"]), 6, "decipher") == _odds(_hero(), 6, "decipher")
    assert _odds(_hero(runes=["rune_motion_6", "rune_force_6"]), 6, "might") == _odds(_hero(), 6, "might")


def test_item_and_rune_the_better_one_counts_and_the_other_adds_a_little():
    assert {(item, rune): _run(6, item, *([f"rune_motion_{rune}"] if rune else [])) for item in (0, 5, 6) for rune in (0, 5, 6)} == {
        (0, 0): [40, 20, 5, 5], (0, 5): [75, 55, 25, 7], (5, 0): [79, 59, 29, 7], (5, 5): [83, 63, 33, 10],
        (0, 6): [92, 72, 42, 17], (5, 6): [95, 77, 47, 22], (6, 0): [95, 78, 48, 23], (6, 5): [95, 83, 53, 28],
        (6, 6): [95, 85, 55, 30],
    }
    fair = _run(1, 1)[1]
    assert [_run(1, 1, rune)[1] - fair for rune in ("rune_motion_1", "rune_road_1", "rune_puffing_pebble_1")] == [7, 5, 2]


def test_every_further_rune_adds_a_little():
    motion, road, pebble = "rune_motion_6", "rune_road_6", "rune_puffing_pebble_3"
    assert [_run(6, 0, *runes) for runes in ((motion,), (motion, road), (road, motion, pebble))] == [
        [92, 72, 42, 17], [95, 75, 45, 20], [95, 76, 46, 21]]
    assert _run(6, 6, motion, road) == [95, 88, 58, 33]
    # The extra 3 fades with the rune's age, and a scratched one never adds more than its 2.
    assert [_run(6, 0, motion, f"rune_road_{own}")[1] - 72 for own in range(1, 7)] == [1, 1, 1, 1, 2, 3]
    assert _run(1, 0, "rune_motion_1", "rune_puffing_pebble_1")[1] == 60 + 12 + 2
    # Beside a better item the old general rune (5 * 2/3) goes before the new scratched one (2), stronger alone.
    assert _run(2, 0, "rune_puffing_pebble_2")[1] > _run(2, 0, "rune_road_1")[1]
    assert [_run(2, 1, *runes)[1] for runes in ((), ("rune_road_1",), ("rune_road_1", "rune_puffing_pebble_2"))] == [69, 73, 75]


def test_one_more_that_helps_always_adds_at_least_one():
    runes = [None, *(f"rune_motion_{t}" for t in range(1, 7)), *(f"rune_road_{t}" for t in range(1, 7)),
             *(f"rune_puffing_pebble_{t}" for t in range(1, 4))]
    for tier in range(1, 7):
        for item in range(7):
            for i, one in enumerate(runes):
                for two in runes[i + 1:]:
                    if one and one[:-1] == two[:-1]:
                        continue
                    before, after = _run(tier, item, *filter(None, [one])), _run(tier, item, *filter(None, [one, two]))
                    assert all(b > a or b == 95 for a, b in zip(before, after)), (tier, item, one, two)
        # A better one is never worse.
        for family, most in (("rune_motion", 6), ("rune_road", 6), ("rune_puffing_pebble", 3)):
            for item in range(7):
                chances = [_run(tier, item, f"{family}_{own}") for own in range(1, most + 1)]
                assert all(a <= b for old, new in zip(chances, chances[1:]) for a, b in zip(old, new)), (tier, family, item)


def test_a_soulless_heros_runes_are_silent_and_a_party_uses_those_of_one_hero():
    soulless = dict(will=0, insight=0, lore=0, presence=0)
    assert _odds(_hero(**soulless, runes=["rune_motion_1"])) == _odds(_hero(**soulless))
    # The dead keep their soul, and its runes.
    assert _odds(_hero(body=0, runes=["rune_shadow_1"]), skill="sneak") == [92, 72, 42, 17]

    def party(*runes):
        return skill_checks.party_odds("run", "fair", 6, [_hero(runes=list(of)) for of in runes])

    alone = party(["rune_motion_6", "rune_road_6"], [], [])
    assert alone == 75
    assert party(["rune_motion_6", "rune_road_6"], ["rune_motion_6"], ["rune_road_6", "rune_puffing_pebble_3"]) == alone
    # One hero's item and another's runes help together.
    assert skill_checks.party_odds("run", "fair", 6, [_hero(11, "waterskin_6", runes=[]), _hero(runes=["rune_motion_6"])]) == 85
    # Runes soften no harm.
    falls = [sum(skill_checks.harm("climb_up", "insane", 6, _hero(100, runes=runes), random.Random(3)).values())
             for runes in ([], ["rune_motion_6"])]
    assert falls[0] == falls[1]


def test_a_charm_at_the_neck_adds_its_own_tier_to_every_check():
    def charmed(tier, **more):
        return _hero(charm=f"hunters_charm_{tier}", **more)

    # Plainly 1 to 6, whatever the story's tier and the skill, an attribute check too.
    for own in range(1, 7):
        for story in (1, 2):
            assert _odds(charmed(own), story)[:3] == [chance + own for chance in _odds(_hero(), story)[:3]]
        assert _odds(charmed(own), 1, "might")[0] == 80 + own
    # The least chance rises by half of it, at least 1; the most stays.
    assert [_odds(charmed(own), 6)[3] for own in range(1, 7)] == [6, 6, 7, 7, 8, 8]
    assert _odds(charmed(6), 6) == [46, 26, 8, 8]
    assert _run(6, 6, "rune_motion_6") == [95, 85, 55, 30]
    best = _hero(11, "waterskin_6", runes=["rune_motion_6"], charm="hunters_charm_6")
    assert _odds(best, 6, "run") == [95, 91, 61, 36]
    # Only worn, only the hunter's charm; the whistle and the symbol hang there too.
    assert _odds(_hero(11, "hunters_charm_6")) == _odds(_hero(charm=None)) == _odds(_hero())
    # In a bag it does nothing: it is no item for any skill.
    assert not any("hunters_charm" in skill["gear"] for skill in skill_checks.SKILLS.values())
    assert _odds(_hero(charm="holy_symbol_6")) == _odds(_hero(charm="signal_whistle_6")) == _odds(_hero())
    # A party has the best one, once; magic without a soul fails all the same; no harm is softened.
    assert skill_checks.party_odds("climb_up", "fair", 1, [charmed(2), charmed(5), _hero()]) == 65
    soulless = dict(will=0, insight=0, lore=0, presence=0)
    assert _odds(charmed(6, **soulless), skill="pray") == [0, 0, 0, 0]
    falls = [sum(skill_checks.harm("climb_up", "insane", 6, {**_hero(100), "charm": charm}, random.Random(3)).values())
             for charm in (None, "hunters_charm_6")]
    assert falls[0] == falls[1]


def test_the_charm_is_the_one_salvage_counts():
    charm = CHECKS["odds"]["charm"]
    assert (charm["family"], charm["perTier"]) == (recycling.CHARM_FAMILY_ID, recycling.CHARM_PERCENT_PER_TIER)
    items = json.loads((DATA / "item-inventory-properties.json").read_text())
    assert next(item for item in items if item["familyId"] == charm["family"])["equipSlots"] == [["Neck"]]
    # Its descriptions say what it adds, and that it must be worn.
    rows = json.loads((DATA / "base-items-adventuring-gear.json").read_text())
    texts = {row["tier"]: row["description"] for row in rows if row["familyId"] == charm["family"]}
    assert sorted(texts) == [1, 2, 3, 4, 5, 6]
    for tier, text in texts.items():
        assert f"only when worn openly at the neck: +{charm['perTier'] * tier}% to every skill check" in text


def test_gear_counts_once_never_above_the_storys_tier_and_two_thirds_for_each_tier_below():
    def help_(tier, *equipment):
        return skill_checks.gear_help("climb_up", tier, equipment)

    assert [help_(4, f"grappling_hook_{t}") for t in range(1, 7)] == pytest.approx([8 / 27, 4 / 9, 2 / 3, 1, 1, 1], abs=1e-3)
    assert help_(4, "metal_spikes_2", "ladder_3", "grappling_hook_1") == pytest.approx(2 / 3, abs=1e-3)  # the best one
    assert help_(4, "grappling_hook_4", "ladder_4", "metal_spikes_4") == 1  # not three times
    assert help_(4, "crowbar_6", "ladder", "rope_4") == 0  # nothing that helps on the way up
    assert skill_checks.gear_help("climb_down", 4, ["rope_4"]) == 1


def test_only_the_skills_own_attributes_count():
    weak = _hero(5, might=20, agility=20)
    assert _odds(weak, skill="climb_up") > _odds(weak, skill="decipher")
    # Never a sure thing, never without hope.
    assert _odds(_hero(60, "ladder_6"))[0] == 95 and _odds(_hero(0), tier=6)[3] == 5


def test_the_dead_and_the_soulless_use_what_is_left():
    soulless = _hero(11, will=0, insight=0, lore=0, presence=0)
    dead = _hero(11, body=0)
    # resist: Will + Endurance, Endurance alone counts; sneak: Agility + Insight, Insight alone.
    assert _odds(soulless, skill="resist") == _odds(_hero(), skill="resist") == [80, 60, 30, 5]
    assert _odds(dead, skill="sneak") == [80, 60, 30, 5]
    # A skill of the empty group alone: nothing to try it with but 0.
    assert _odds(soulless, skill="convince") == _odds(_hero(0), skill="convince") == [70, 50, 20, 5]
    # One attribute at 0 in a living group is no gift: it counts as 0.
    wounded = _hero(11, agility=0)
    assert _odds(wounded, skill="sneak") == [70, 50, 20, 5]  # (0 + 11) / 2: the -10 floor


def test_an_attribute_check_is_a_skill_with_empty_hands():
    # Only its one attribute counts, and the tier weighs as on a skill without gear.
    strong = _hero(11, "crowbar_6", "ladder_6", might=26)
    assert _odds(strong, skill="might") == [95, 90, 60, 35]
    assert _odds(strong, tier=6, skill="might") == [70, 50, 20, 5]
    assert _odds(strong, skill="lore") == _odds(_hero(), skill="climb_up") == [80, 60, 30, 5]
    assert _odds(_hero(), tier=6, skill="lore") == [40, 20, 5, 5]
    # The dead and the soulless: an attribute of the empty half is tried with 0, like a skill.
    dead, soulless = _hero(11, body=0), _hero(11, will=0, insight=0, lore=0, presence=0)
    assert _odds(dead, skill="might") == _odds(soulless, skill="lore") == [70, 50, 20, 5]
    assert _odds(dead, skill="lore") == _odds(soulless, skill="might") == [80, 60, 30, 5]
    # Strained, not crushed: a failed lift hurts like a forced door.
    rng = random.Random(7)
    lost = [skill_checks.harm("might", "hard", 1, _hero(), rng) for _ in range(200)]
    assert all(1 <= sum(points.values()) <= 3 and set(points) <= {"migh", "endu"} for points in lost)
    assert skill_checks.harm("lore", "insane", 6, _hero(), rng) == {}


def test_magic_needs_a_soul():
    soulless = _hero(11, "wand_6", "holy_symbol_6", will=0, insight=0, lore=0, presence=0)
    needs = sorted(skill["id"] for skill in SKILLS if skill.get("needsSoul"))
    assert needs == ["arcana", "channel", "curse", "dominate", "drain", "exorcise", "possess", "pray", "raise_dead", "revive"]
    for skill in needs:
        assert _odds(soulless, skill=skill) == [0, 0, 0, 0]
        assert not any(skill_checks.take(skill, "easy", 1, soulless).passed for _ in range(50))
    # One soul point is enough to try, and a defence against magic is no magic.
    assert _odds(_hero(11, will=1, insight=0, lore=0, presence=0), skill="arcana")[0] == 70
    assert _odds(_hero(11, will=0, insight=0, lore=0, presence=0), skill="ward")[0] == 70


def test_cruelty_loosens_tongues_and_mercy_does_not():
    plain, cruel, kind = (_odds(_hero(11, **legend), skill="torture") for legend in ({}, {"cruelty": 50}, {"mercy": 50}))
    assert [c - p for c, p in zip(cruel, plain)][:3] == [10, 10, 10]
    assert [k - p for k, p in zip(kind, plain)][:3] == [-10, -10, -10]


def _falls(hero, tier, level="insane", skill="climb_up"):
    """The points of every roll a failure can draw."""
    class Fixed(random.Random):
        def randint(self, least, most):
            return self.points
    size = CHECKS["harm"][next(s for s in SKILLS if s["id"] == skill)["harm"]["size"]][level]
    out = []
    for points in range(size[0], size[1] + 1):
        rng = Fixed(1)
        rng.points = points
        out.append(sum(skill_checks.harm(skill, level, tier, hero, rng).values()))
    return out


def test_a_fall_hurts_more_in_a_higher_tier_and_a_quarter_as_much_with_the_right_gear():
    tough = _hero(100)
    bare = [(min(f), max(f)) for f in (_falls(tough, tier) for tier in range(1, 7))]
    assert bare == [(6, 21), (12, 42), (18, 63), (24, 84), (30, 105), (36, 126)]
    geared = [(min(f), max(f)) for f in (_falls(_hero(100, f"ladder_{tier}"), tier) for tier in range(1, 7))]
    assert geared == [(2, 6), (3, 11), (5, 16), (6, 21), (8, 27), (9, 32)]


def test_the_prepared_survive_one_fall_and_the_unprepared_often_do_not():
    def dead(tier, body, *equipment):
        falls = _falls(_hero(11, *equipment, body=body), tier)
        return round(100 * sum(points >= body for points in falls) / len(falls))

    assert [dead(tier, 45) for tier in range(1, 7)] == [0, 0, 44, 62, 81, 88]
    assert [dead(tier, 45, f"ladder_{tier}") for tier in range(1, 7)] == [0] * 6
    # Decided: a weak hero with tier 1 gear may well die in a tier 3 story.
    assert dead(3, 25, "ladder_1") == 56


def test_harm_hits_the_skills_attributes_first_and_stops_at_an_empty_group():
    rng = random.Random(3)
    lost = skill_checks.harm("climb_up", "insane", 1, _hero(40), rng)
    assert set(lost) == {"agil", "endu"}
    # A wounded hero: all of Body goes, nothing of Soul.
    assert skill_checks.harm("climb_up", "insane", 6, _hero(11, body=6), rng) == {"migh": 2, "agil": 2, "endu": 1, "prec": 1}
    assert skill_checks.harm("trade", "insane", 6, _hero(), rng) == {}


def test_a_half_already_gone_passes_the_blow_on_at_half_strength():
    soulless = dict(will=0, insight=0, lore=0, presence=0)
    rng = random.Random(5)
    # A curse that finds no soul tears at the body; a fall in the world of the dead, at the soul.
    assert set(skill_checks.harm("ward", "insane", 1, _hero(11, **soulless), rng)) <= {"migh", "agil", "endu", "prec"}
    assert set(skill_checks.harm("climb_up", "insane", 1, _hero(11, body=0), rng)) <= {"will", "insi", "lore", "pres"}
    # Half as much, rounded up: an insane fall takes 6-21 points in tier 1, 3-11 from the dead.
    halved = [(min(f), max(f)) for f in (_falls(_hero(100, body=0), tier) for tier in (1, 6))]
    assert halved == [(3, 11), (18, 63)]

    def dead(tier):  # a soulless average hero (45 Body) fails an insane ward without a charm
        falls = _falls(_hero(11, body=45, **soulless), tier, skill="ward")
        return round(100 * sum(points >= 45 for points in falls) / len(falls))

    assert [dead(tier) for tier in range(1, 7)] == [0, 0, 0, 0, 25, 44]  # a fall: 0, 0, 44, 62, 81, 88
    # Magic without a soul always fails, and its harm finds the body.
    burnt = skill_checks.take("arcana", "insane", 6, _hero(11, body=10, **soulless), _Roll(99))
    assert burnt.died and not burnt.lost_soul
    lost = skill_checks.take("climb_up", "insane", 6, _hero(4, body=0), _Roll(99))
    assert lost.lost_soul and not lost.died


class _Roll(random.Random):
    """Every check rolls this number (0-99); lower than the odds passes."""
    def __init__(self, roll):
        super().__init__(7)
        self.roll = roll

    def randrange(self, *args):
        return self.roll if args == (100,) else super().randrange(*args)  # the harm's own roll stays a roll


def test_taking_a_check():
    passed = skill_checks.take("climb_up", "hard", 1, _hero(), _Roll(29))
    assert (passed.passed, passed.odds, passed.harm, passed.legend) == (True, 30, {}, {})
    failed = skill_checks.take("climb_up", "hard", 1, _hero(), _Roll(30))
    assert not failed.passed and 3 <= sum(failed.harm.values()) <= 7 and not failed.died

    fallen = skill_checks.take("jump", "insane", 6, _hero(11, body=20), _Roll(99))
    assert fallen.died and not fallen.lost_soul and sum(fallen.harm.values()) == 20
    hollow = skill_checks.take("resist", "insane", 6, _hero(1), _Roll(99))
    assert hollow.lost_soul and not hollow.died


def test_a_soul_drain_may_take_the_whole_soul_and_only_the_soul():
    drained = skill_checks.take("keep_soul", "insane", 3, _hero(3), _Roll(99))
    assert drained.lost_soul and not drained.died
    assert set(drained.harm) == {"will", "insi", "lore", "pres"} and sum(drained.harm.values()) == 12
    # Old magic bites like a fall.
    assert skill_checks.take("arcana", "insane", 3, _hero(3), _Roll(99)).lost_soul
    # Poison has a skill of its own: the antidote helps there, not in a drinking contest.
    assert skill_checks.gear_help("poison", 2, ["antidote_potion_2"]) == 1
    assert skill_checks.gear_help("drink", 2, ["antidote_potion_2"]) == 0


@pytest.mark.parametrize("skill, roll, legend", [
    ("comfort", 0, {"mercy": 1}), ("comfort", 99, {}), ("steal", 0, {}), ("steal", 99, {"shame": 1}),
    ("torture", 0, {"cruelty": 2}), ("torture", 99, {"cruelty": 2}), ("climb_up", 0, {}),
    ("drain", 0, {"corruption": 2}), ("raise_dead", 99, {"heresy": 2}), ("possess", 99, {"heresy": 2}), ("mock", 0, {}), ("channel", 0, {}),
    ("revive", 0, {"mercy": 2}), ("revive", 99, {}), ("exorcise", 0, {"faith": 2}), ("exorcise", 99, {}),
])
def test_some_deeds_leave_a_mark(skill, roll, legend):
    assert skill_checks.take(skill, "fair", 1, _hero(), _Roll(roll)).legend == legend


def test_every_skill_can_be_tried_at_every_level_and_tier():
    rng = random.Random(11)
    for skill in SKILLS:
        for level in LEVELS:
            for tier in range(1, 7):
                # With the right gear, or empty hands for an attribute check: never a death for an unhurt hero.
                gear = [f"{family}_{tier}" for family in skill["gear"][:1]]
                result = skill_checks.take(skill["id"], level, tier, _hero(11, *gear), rng)
                assert 5 <= result.odds <= 95 and (result.passed or not result.died)


def test_the_rolls_follow_the_odds():
    rng = random.Random(5)
    passed = sum(skill_checks.take("climb_up", "fair", 1, _hero(), rng).passed for _ in range(4000))
    assert 0.57 < passed / 4000 < 0.63
    # Without a given one, the system's own randomness: two hundred rolls never agree.
    assert len({skill_checks.take("climb_up", "fair", 1, _hero()).passed for _ in range(200)}) == 2


def test_the_party_together_helps_the_weak():
    # Values of 17, 11 and 11 make 13 + 1 = 14: a hard tier 1 climb with the right
    # gear passes 54 times in 100, the strongest alone 60, an average hero 48.
    party = [_hero(17, "ladder_1"), _hero(11), _hero(11)]
    assert skill_checks.party_odds("climb_up", "hard", 1, party) == 54
    assert skill_checks.party_odds("climb_up", "hard", 1, party[:1]) == 60
    assert skill_checks.party_odds("climb_up", "hard", 1, [_hero(11, "ladder_1")]) == 48
    # One hero is a party of one.
    assert skill_checks.party_odds("climb_up", "hard", 1, [_hero(13)]) == skill_checks.odds("climb_up", "hard", 1, _hero(13))
    # A soulless member adds nothing to magic; alone they always fail it.
    hollow = _hero(11, body=44) | {"will": 0, "insight": 0, "lore": 0, "presence": 0}
    assert skill_checks.party_odds("arcana", "fair", 1, [_hero(11), hollow]) == skill_checks.odds("arcana", "fair", 1, _hero(11))
    assert skill_checks.party_odds("arcana", "fair", 1, [hollow]) == 0


def test_a_party_check_rolls_once_and_hurts_each_with_the_best_item_softening_all():
    heroes = [{**_hero(11, "ladder_1"), "id": "a"}, {**_hero(11), "id": "b"}]
    failed = skill_checks.take_together("climb_up", "insane", 1, heroes, _Roll(99))
    assert not failed.passed and failed.roll == 99 and set(failed.heroes) == {"a", "b"}
    # The ladder softens both: an insane tier 1 fall of 6-21 becomes 2-6 for each.
    for result in failed.heroes.values():
        assert not result.passed and 2 <= sum(result.harm.values()) <= 6
    passed = skill_checks.take_together("comfort", "fair", 1, heroes, _Roll(0))
    assert passed.passed and all(r.legend == {"mercy": 1} and not r.harm for r in passed.heroes.values())
