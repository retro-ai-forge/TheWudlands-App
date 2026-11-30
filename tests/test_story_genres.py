"""The genre list (backend/data/story-genres.json): the genres a story's
$meta_genres may name and the Library shows in groups."""

import re
from pathlib import Path

from backend import story_genres

ROOT = Path(__file__).resolve().parent.parent
ICONS = ROOT / "public" / "icons"


def test_genre_ids_are_unique_lowercase_words():
    ids = [g["id"] for c in story_genres.CATEGORIES for g in c["genres"]]
    assert len(ids) == len(set(ids))
    assert all(i.isalpha() and i == i.lower() for i in ids), ids
    assert set(ids) == story_genres.GENRE_IDS


def test_every_genre_has_an_icon_a_colour_and_a_description():
    for c in story_genres.CATEGORIES:
        for g in c["genres"]:
            assert (ICONS / f"tag-{g['id']}.png").is_file(), g["id"]
            assert g["color"].startswith("#") and len(g["color"]) == 7, g
            assert g["desc"].strip(), g


def test_other_is_the_catch_all_in_a_group_of_its_own():
    uncharted = [c for c in story_genres.CATEGORIES if c["title"] == "Uncharted"]
    assert [g["id"] for g in uncharted[0]["genres"]] == ["other"]


def test_the_groups_are_about_the_same_size():
    sizes = {c["title"]: len(c["genres"]) for c in story_genres.CATEGORIES if c["title"] != "Uncharted"}
    assert all(4 <= n <= 6 for n in sizes.values()), sizes


def test_the_storytellers_document_lists_the_same_groups():
    text = (ROOT / "docs" / "STORYTELLERS.md").read_text(encoding="utf-8")
    section = text.split("## Story Tags\n")[1].split("\n## ")[0]
    groups = {
        title: re.findall(r"`([a-z]+)` \(", line)
        for title, line in re.findall(r"^\*\*(.+?)\*\* — (.+)$", section, re.M)
    }
    assert groups == {c["title"]: [g["id"] for g in c["genres"]] for c in story_genres.CATEGORIES}


def test_is_genre_ignores_case_and_spaces():
    assert story_genres.is_genre(" Horror ")
    assert story_genres.is_genre("other")
    assert not story_genres.is_genre("pirates")
