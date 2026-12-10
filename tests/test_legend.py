"""Your Legend: the change rules (backend/legend.py, data/legend-rules.json)
and writing a change straight into the character doc."""

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from backend import legend
from backend.character import Character
from backend.db import get_database
from backend.players import add_character, get_or_create_player

ADDRESS = "5TestLegendPlayer"


def test_a_pair_is_one_scale():
    start = {"mercy": 5}
    out = legend.apply_change(start, "cruelty", 8)
    assert out["mercy"] == 0 and out["cruelty"] == 3  # 5 worn down first
    assert start == {"mercy": 5}  # input untouched
    out = legend.apply_change(out, "mercy", 2)
    assert out["mercy"] == 0 and out["cruelty"] == 1
    out = legend.apply_change(out, "cruelty", -4)  # -= on one side
    assert out["mercy"] == 3 and out["cruelty"] == 0


def test_fame_and_infamy_are_one_scale_too():
    out = legend.apply_change({"fame": 20}, "infamy", 6)
    assert out["fame"] == 14 and out["infamy"] == 0  # fame worn down first
    out = legend.apply_change(out, "infamy", 20)
    assert out["fame"] == 0 and out["infamy"] == 6
    # an echo moves the scale like any change: cruelty's quarter wears fame down
    out = legend.apply_change({"fame": 5}, "cruelty", 8)
    assert out["fame"] == 3 and out["infamy"] == 0


def test_high_values_grow_slowly():
    assert legend.apply_change({"mercy": 40}, "mercy", 30)["mercy"] == 60  # 10 in full, 20 at 2 a point
    assert legend.apply_change({"mercy": 80}, "mercy", 6)["mercy"] == 82  # 3 a point from 70
    assert legend.apply_change({"mercy": 95}, "mercy", 8)["mercy"] == 97  # 4 a point from 90
    assert legend.apply_change({"mercy": 99}, "mercy", 40)["mercy"] == 100  # never past 100


def test_a_step_back_counts_in_full():
    assert legend.apply_change({"mercy": 80}, "mercy", -5)["mercy"] == 75
    out = legend.apply_change({"mercy": 80}, "cruelty", 5)
    assert out["mercy"] == 75 and out["cruelty"] == 0
    # past 0 the other side grows at its own costs: 3 back in full, 47 up to 50, 10 at 2 a point
    out = legend.apply_change({"mercy": 3}, "cruelty", 60)
    assert out["mercy"] == 0 and out["cruelty"] == 53.5


def test_echoes_grow_slowly_too():
    out = legend.apply_change({"infamy": 80}, "cruelty", 12)  # its echo of 3, at 3 a point
    assert out["cruelty"] == 12 and out["infamy"] == 81


def test_small_changes_keep_their_shares():
    # +1 still echoes a quarter - nothing is rounded away
    out = legend.apply_change({}, "fame", 1)
    assert out["fame"] == 1 and out["renown"] == 0.25
    out = legend.apply_changes({}, [("courage", 1)] * 4)
    assert out["courage"] == 4 and out["fame"] == 1  # 4 x 0.25
    assert out["renown"] == 0  # fame's echo doesn't fire again


def test_echoes_once_and_only_on_a_rise():
    out = legend.apply_change({}, "cruelty", 8)
    assert out["infamy"] == 2  # a quarter of 8
    assert out["renown"] == 0  # infamy's own echo doesn't fire
    out = legend.apply_change({"cruelty": 8}, "cruelty", -8)
    assert out["infamy"] == 0 and out["cruelty"] == 0


def test_values_stay_within_0_and_100():
    out = legend.apply_change({"faith": 95}, "faith", 20)
    assert out["faith"] == 100
    out = legend.apply_change({"heresy": 95}, "faith", -40)
    assert out["heresy"] == 100 and out["faith"] == 0
    out = legend.apply_change({}, "fame", -5)
    assert out["fame"] == 0


def test_float_noise_does_not_pile_up():
    out = legend.apply_changes({}, [("mercy", 0.1)] * 3)
    assert out["mercy"] == 0.3


def test_levels():
    assert [legend.level(v) for v in (0, 9.75, 10, 29.9, 30, 49.9, 50, 69.99, 70, 89.99, 90, 100)] == [
        "none", "none", "whispered", "whispered", "known", "known", "heralded", "heralded",
        "storied", "storied", "legendary", "legendary"]


def test_renown_fades_with_time_since_the_last_write():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    stored = {"renown": 10, "mercy": 10}
    out = legend.decayed(stored, start.isoformat(), start + timedelta(days=7))
    assert out["renown"] == 9 and out["mercy"] == 10  # only renown fades
    out = legend.decayed(stored, start.isoformat(), start + timedelta(days=3.5))
    assert out["renown"] == 9.5  # smoothly, not in steps
    assert legend.decayed(stored, None)["renown"] == 10  # no clock yet: nothing faded


def test_once_renown_is_gone_obscurity_grows():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    # 10 weeks take Renown 10 to 0, the next 40 make Obscurity 40.
    out = legend.decayed({"renown": 10}, start.isoformat(), start + timedelta(days=7 * 50))
    assert out["renown"] == 0 and out["obscurity"] == 40
    # Obscurity never fades: it only grows, and slowly at the growth costs (a point
    # costs 2 from 50, so two weeks).
    out = legend.decayed({"obscurity": 50}, start.isoformat(), start + timedelta(days=14))
    assert out["obscurity"] == 51
    out = legend.decayed({"obscurity": 100}, start.isoformat(), start + timedelta(days=700))
    assert out["obscurity"] == 100


def test_the_fade_comes_to_the_same_whenever_it_is_folded_in():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    stored = {"renown": 20, "mercy": 5}
    whole = legend.decayed(stored, start.isoformat(), start + timedelta(days=7 * 100))
    middle = start + timedelta(days=7 * 23 + 3)
    halfway = legend.decayed(stored, start.isoformat(), middle)
    folded = legend.decayed(halfway, middle.isoformat(), start + timedelta(days=7 * 100))
    assert abs(folded["obscurity"] - whole["obscurity"]) < 1e-3
    assert whole["renown"] == 0 and whole["mercy"] == 5
    # 20 weeks to 0, 50 to Obscurity 50, the last 30 weeks at 2 per point: 65.
    assert whole["obscurity"] == 65


def test_an_adventure_start_wears_obscurity_down_first():
    assert legend.apply_changes({}, legend.ADVENTURE_START)["renown"] == 1
    out = legend.apply_changes({"obscurity": 5}, legend.ADVENTURE_START)
    assert out["obscurity"] == 4 and out["renown"] == 0


def test_a_cap_stops_a_rise_and_leaves_higher_values_alone():
    assert legend.apply_change({"renown": 24.5}, "renown", 1, cap=25)["renown"] == 25
    assert legend.apply_change({"renown": 40}, "renown", 1, cap=25)["renown"] == 40
    assert legend.apply_change({"renown": 40}, "renown", -1, cap=25)["renown"] == 39  # a fall isn't capped
    assert legend.apply_change({"obscurity": 3}, "renown", 1, cap=25)["obscurity"] == 2
    assert legend.apply_changes({"renown": 25}, legend.ADVENTURE_START)["renown"] == 25


def test_a_run_moves_courage_and_cowardice_on_one_scale():
    stood = legend.apply_changes({}, legend.RUN_STOOD)
    assert stood["courage"] == 1 and stood["fame"] == 0.25  # Courage echoes into Fame
    assert legend.apply_changes(stood, legend.RUN_AWAY)["courage"] == 0


def test_unknown_name_is_refused():
    with pytest.raises(ValueError):
        legend.apply_change({}, "meta_mercy", 1)


async def _purge(db):
    for name in ("characters", "player_characters", "player_vaults", "character_homes",
                 "character_camp", "character_blueprints", "active_players"):
        await db[name].delete_many({"address": ADDRESS})


@pytest.mark.asyncio
async def test_change_goes_straight_into_the_character(mongodb_uri):
    db = get_database()
    await _purge(db)
    try:
        await get_or_create_player(ADDRESS)
        player = await add_character(ADDRESS, Character(first_name="Lore", slot_number=1))
        cid = player.characters[0]["id"]

        new = await legend.change_legend(ADDRESS, cid, [("mercy", 3)])
        assert new["mercy"] == 3
        # several at once lose none of them
        await asyncio.gather(*(legend.change_legend(ADDRESS, cid, [("mercy", 1)]) for _ in range(4)))
        doc = await db.characters.find_one({"address": ADDRESS, "id": cid})
        assert doc["legend"]["mercy"] == 7
        # several changes in one write
        new = await legend.change_legend(ADDRESS, cid, [("cruelty", 2), ("courage", 1)])
        # echoes on one scale: cruelty's +0.5 infamy, then courage's +0.25 fame
        assert new["mercy"] == 5 and new["courage"] == 1 and new["fame"] == 0 and new["infamy"] == 0.25
        assert await legend.change_legend(ADDRESS, "no-such-character", [("mercy", 1)]) is None

        # a write folds in what faded and restarts the clock, so nothing fades twice
        old = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        await db.characters.update_one(
            {"address": ADDRESS, "id": cid},
            {"$set": {"legend.renown": 10, "legendUpdatedAt": old}},
        )
        new = await legend.change_legend(ADDRESS, cid, [("mercy", 1)])
        assert 8.99 < new["renown"] <= 9
        doc = await db.characters.find_one({"address": ADDRESS, "id": cid})
        assert 8.99 < doc["legend"]["renown"] <= 9
        assert datetime.fromisoformat(doc["legendUpdatedAt"]) > datetime.now(timezone.utc) - timedelta(minutes=5)
    finally:
        await _purge(db)
