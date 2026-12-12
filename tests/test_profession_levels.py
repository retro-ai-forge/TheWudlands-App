"""
Profession levels are one table, hard-coded in backend/crafting.py
(_PROFESSION_LEVEL_TOTAL_XP, decided 2026-12-12). The professions dialog's copy
(app/lib/characterOptions.ts PROFESSION_LEVEL_XP) and the players' guide
(docs/PLAYERS.md "Profession Levels") must show the same numbers. No DB needed.
"""

import re
from pathlib import Path

from backend.crafting import (
    _PROFESSION_LEVEL_TOTAL_XP,
    _profession_daily_xp_cap,
    _profession_level_for_xp,
)

ROOT = Path(__file__).resolve().parent.parent


def test_the_table_has_thirty_rising_levels():
    assert len(_PROFESSION_LEVEL_TOTAL_XP) == 30 and _PROFESSION_LEVEL_TOTAL_XP[0] == 0
    assert all(a < b for a, b in zip(_PROFESSION_LEVEL_TOTAL_XP, _PROFESSION_LEVEL_TOTAL_XP[1:]))


def test_the_professions_dialog_copies_the_server_table():
    source = (ROOT / "app" / "lib" / "characterOptions.ts").read_text(encoding="utf-8")
    block = re.search(r"export const PROFESSION_LEVEL_XP[^=]*=\s*\[(.*?)\];", source, re.S).group(1)
    assert [int(n) for n in re.findall(r"\d+", block)] == _PROFESSION_LEVEL_TOTAL_XP


def test_the_players_guide_shows_the_server_table():
    guide = (ROOT / "docs" / "PLAYERS.md").read_text(encoding="utf-8")
    section = guide.split("## Profession Levels", 1)[1].split("\n## ", 1)[0]
    rows = re.findall(r"^\|\s*(\d+)\s*\|\s*([\d,]+)\s*\|", section, re.M)
    assert [int(level) for level, _ in rows] == list(range(1, 31))
    assert [int(xp.replace(",", "")) for _, xp in rows] == _PROFESSION_LEVEL_TOTAL_XP


def test_levels_and_the_daily_cap_follow_the_table():
    assert _profession_level_for_xp(0) == 1
    assert _profession_level_for_xp(3199) == 11 and _profession_level_for_xp(3200) == 12
    assert _profession_level_for_xp(10**6) == 30
    assert _profession_daily_xp_cap(1) == 30  # 30% of the 100 XP that level 2 costs
    assert _profession_daily_xp_cap(30) == round((100000 - 82000) * 0.30)
