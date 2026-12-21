"""The list of skill checks (backend/data/skill-checks.json), shown in Creator
Tools and read by the server once it rolls them (ARCHITECTURE.md "Skill checks").
Everything it names must exist: attributes, items, Legend names, genres.
"""

import json
import re
from pathlib import Path

from backend.items_catalog import _FINAL_CATALOG_FILES
from backend.legend import LEGEND_KEYS

DATA = Path(__file__).parent.parent / "backend" / "data"
CHECKS = json.loads((DATA / "skill-checks.json").read_text())
SKILLS = [skill for group in CHECKS["groups"] for skill in group["skills"]]
LEVELS = [level["id"] for level in CHECKS["levels"]]
ATTRIBUTES = {"migh", "agil", "endu", "prec", "will", "insi", "lore", "pres"}


def test_names_are_single_words_that_never_clash():
    # <<check climb hard ...>>: a skill and a level stand side by side.
    names = [skill["id"] for skill in SKILLS] + LEVELS
    assert len(names) == len(set(names))
    assert all(re.fullmatch(r"[a-z]+", name) for name in names)
    assert LEVELS == ["easy", "fair", "hard", "insane"]


def test_every_skill_averages_two_attributes_and_has_gear_that_exists():
    families = {
        row["familyId"] for name in _FINAL_CATALOG_FILES for row in json.loads((DATA / name).read_text())
    }
    for skill in SKILLS:
        assert skill["use"], skill["id"]
        assert len(set(skill["attributes"])) == 2 and set(skill["attributes"]) <= ATTRIBUTES, skill["id"]
        # Without gear that helps, a hard check would never be fair.
        assert skill["gear"] and set(skill["gear"]) <= families, skill["id"]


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
    torture = next(skill for skill in SKILLS if skill["id"] == "torture")
    assert torture["legend"]["success"] == torture["legend"]["failure"] and torture["genre"] == "gore"
