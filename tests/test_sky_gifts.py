"""
Gifts of the sky (backend/gifts.py, sky.record; ARCHITECTURE.md "Gifts of the sky"):
a figure all gold on the sky of all heroes earns the player one gift per constellation,
never again for the same one; the marker goes with the grey set, the gift doesn't; any
living hero claims it, exactly once; a key account can't claim and loses it after its
days unless a wallet signs in first. And a free story gives a player one star ever.

The flows use the real database (MONGODB_URI).
"""

import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from backend import gifts, key_accounts, roles, sky
from backend.routes import sky as sky_routes
from backend.character import Character
from backend.db import get_database
from backend.players import add_character, get_player

ADDRESS = "5TestSkyGifts"
COLLECTIONS = ("characters", "player_characters", "player_vaults", "character_homes", "character_camp",
               "character_blueprints", "soul_slots", "active_players", "player_gifts", "story_history")
GENRE = "love"
REGION = sky._REGION_OF[GENRE]


def _first_figure_size(opening: int = 0) -> int:
    return len(sky.figures_at(REGION, opening)[0]["stars"])


async def _purge(db):
    for name in COLLECTIONS:
        await db[name].delete_many({"address": ADDRESS})
    await db.player_skies.delete_one({"_id": ADDRESS})
    await db.key_accounts.delete_one({"_id": ADDRESS})
    await db.twine_live.delete_many({"_id": {"$regex": "^gift-free"}})


async def _hero(first):
    taken = {c["slotNumber"] async for c in get_database().characters.find({"address": ADDRESS}, {"slotNumber": 1})}
    player = await add_character(
        ADDRESS, Character(first_name=first, last_name="Test", birthsign="hearthfinder_sigil",
                           slot_number=min(set(range(1, 11)) - taken))
    )
    return next(c["id"] for c in player.characters if c["firstName"] == first)


@pytest.fixture
async def db(warm_pool):
    await _purge(warm_pool)
    await get_player(ADDRESS)
    try:
        yield warm_pool
    finally:
        await _purge(warm_pool)


async def _fill_first_figure(hero_id, result="success", prefix="s"):
    """Stories enough for the first figure of the region's start set."""
    for n in range(_first_figure_size()):
        assert await sky.record(ADDRESS, f"{prefix}{n}", f"{prefix} {n}", [GENRE], {hero_id: result})


async def _gifts():
    return [d async for d in get_database().player_gifts.find({"address": ADDRESS})]


async def _filled():
    return (await sky.get_sky(ADDRESS))["filled"]


# ── Earning ─────────────────────────────────────────────────────────────────

async def test_a_figure_all_gold_earns_one_gift_and_a_marker(db):
    elara = await _hero("Elara")
    for n in range(_first_figure_size() - 1):
        await sky.record(ADDRESS, f"s{n}", f"s {n}", [GENRE], {elara: "success"})
    assert await _gifts() == [] and await _filled() == []  # one star still dark

    await sky.record(ADDRESS, "last", "Last", [GENRE], {elara: "success"})
    [gift] = await _gifts()
    key = sky.figure_key(REGION, 0, 0)
    assert gift["_id"] == gifts.gift_id(ADDRESS, key) and gift["claimedBy"] is None
    assert gift["expiresAt"] is None and not gift.get("test")  # a wallet account: no timer
    [marker] = await _filled()
    assert (marker["region"], marker["opening"], marker["figure"], marker["refilledAt"]) == (REGION, 0, 0, None)


async def test_gold_lost_and_won_back_marks_a_refill_and_earns_nothing_new(db):
    elara = await _hero("Elara")
    await _fill_first_figure(elara)
    await sky.record(ADDRESS, "s0", "s 0", [GENRE], {elara: "ran"}, "2030-01-01T00:00")
    [marker] = await _filled()
    assert marker["refilledAt"] is None  # not gold now: nothing to mark

    await sky.record(ADDRESS, "s0", "s 0", [GENRE], {elara: "success"}, "2030-01-02T00:00")
    [marker] = await _filled()
    assert marker["refilledAt"]
    assert len(await _gifts()) == 1

    # Lived again while still gold: no new refill either.
    before = marker["refilledAt"]
    await sky.record(ADDRESS, "s1", "s 1", [GENRE], {elara: "success"}, "2030-01-03T00:00")
    assert (await _filled())[0]["refilledAt"] == before


async def test_a_death_or_heroes_all_gone_never_fill_a_figure(db):
    elara, grim = await _hero("Elara"), await _hero("Grim")
    for n in range(_first_figure_size()):
        results = {elara: "success", grim: "died"} if n == 0 else {elara: "success"}
        await sky.record(ADDRESS, f"s{n}", f"s {n}", [GENRE], results)
    assert await _gifts() == []

    # The last run of the dark star only by a hero who was deleted since: grey, not gold.
    await sky.get_sky(ADDRESS)  # the heroes get their life stars
    await get_database().player_skies.update_one(
        {"_id": ADDRESS}, {"$set": {f"heroes.{grim}.goneAt": "2026-12-01"}}
    )
    await sky.record(ADDRESS, "s0", "s 0", [GENRE], {grim: "success"}, "2030-01-01T00:00")
    assert await _gifts() == []


async def test_a_grey_set_drops_the_marker_never_the_gift(db):
    elara = await _hero("Elara")
    await _fill_first_figure(elara)
    key = sky.figure_key(REGION, 0, 0)
    for prefix in ("a", "b"):  # two openings: the start set turns grey
        level = (await sky.get_sky(ADDRESS))["levels"][REGION]
        n = 0
        while (await sky.get_sky(ADDRESS))["levels"][REGION] == level:
            await sky.record(ADDRESS, f"{prefix}{n}", f"{prefix} {n}", [GENRE], {elara: "alive"})
            n += 1
            assert n < 80
    stored = await get_database().player_skies.find_one({"_id": ADDRESS})
    assert key not in stored["filled"]
    assert gifts.gift_id(ADDRESS, key) in {g["_id"] for g in await _gifts()}


async def test_test_stories_earn_test_gifts_that_clear_tests_takes_back(db, monkeypatch):
    elara = await _hero("Elara")
    await _fill_first_figure(elara, prefix=sky.TEST_PREFIX)
    [gift] = await _gifts()
    assert gift["test"] is True

    async def admin(_):
        return True
    monkeypatch.setattr(roles, "is_admin", admin)
    await sky_routes.clear_my_sky_tests(ADDRESS)
    assert await _gifts() == [] and await _filled() == []


# ── Claiming ────────────────────────────────────────────────────────────────

async def test_any_living_hero_claims_a_gift_exactly_once(db):
    elara, grim = await _hero("Elara"), await _hero("Grim")
    await _fill_first_figure(elara)
    [waiting] = (await gifts.waiting(ADDRESS))["gifts"]
    assert waiting["id"] == sky.figure_key(REGION, 0, 0)

    # Two claims at once (two taps, two tabs): one wins.
    outcomes = await asyncio.gather(
        *(gifts.claim(ADDRESS, waiting["id"], hero) for hero in (grim, elara, grim)), return_exceptions=True,
    )
    won = [o for o in outcomes if isinstance(o, dict)]
    assert len(won) == 1 and all(isinstance(o, gifts.GiftRefused) and o.status == 409 for o in outcomes if o not in won)
    assert (await gifts.waiting(ADDRESS))["gifts"] == []
    [gift] = await _gifts()
    assert gift["claimedBy"] == won[0]["characterId"]


async def test_only_a_living_hero_of_the_players_claims(db):
    elara = await _hero("Elara")
    await _fill_first_figure(elara)
    key = sky.figure_key(REGION, 0, 0)
    await get_database().characters.update_one({"address": ADDRESS, "id": elara}, {"$set": {"vitalStatus": ["dead"]}})
    for hero, status in ((elara, 400), ("someone-elses", 404)):
        with pytest.raises(gifts.GiftRefused) as refused:
            await gifts.claim(ADDRESS, key, hero)
        assert refused.value.status == status
    with pytest.raises(HTTPException) as refused:
        await sky_routes.claim_my_gift(sky_routes.GiftClaimRequest(giftId="nope", characterId=elara), ADDRESS)
    assert refused.value.status_code in (400, 409)


# ── Key accounts ────────────────────────────────────────────────────────────

async def _key_account(db):
    now = datetime.now(timezone.utc)
    await db.key_accounts.insert_one(
        {"_id": ADDRESS, "address": ADDRESS, "createdAt": now, "lastVisitAt": now, "walletLoginAt": None}
    )


async def test_a_key_account_keeps_a_gift_for_its_days_and_cant_claim_it(db):
    await _key_account(db)
    elara = await _hero("Elara")
    await _fill_first_figure(elara)
    [gift] = await _gifts()
    left = gifts._aware(gift["expiresAt"]) - datetime.now(timezone.utc)
    assert timedelta(days=key_accounts.KEEP_GIFT_DAYS_WITHOUT_WALLET - 1) < left <= timedelta(days=key_accounts.KEEP_GIFT_DAYS_WITHOUT_WALLET)

    seen = await gifts.waiting(ADDRESS)
    assert seen["canClaim"] is False and seen["keepDays"] == 30 and seen["gifts"][0]["expiresAt"]
    with pytest.raises(gifts.GiftRefused) as refused:
        await gifts.claim(ADDRESS, seen["gifts"][0]["id"], elara)
    assert refused.value.status == 403

    # Past its days: gone at the next read.
    await db.player_gifts.update_one({"_id": gift["_id"]}, {"$set": {"expiresAt": datetime.now(timezone.utc) - timedelta(seconds=1)}})
    assert (await gifts.waiting(ADDRESS))["gifts"] == []
    assert await _gifts() == []


async def test_a_wallet_sign_in_keeps_the_gifts_in_time_for_good(db):
    await _key_account(db)
    elara = await _hero("Elara")
    await _fill_first_figure(elara)
    now = datetime.now(timezone.utc)
    late = {"_id": gifts.gift_id(ADDRESS, "late"), "address": ADDRESS, "region": REGION, "opening": 0, "figure": 9,
            "earnedAt": now - timedelta(days=40), "expiresAt": now - timedelta(days=10), "claimedBy": None, "claimedAt": None}
    await db.player_gifts.insert_one(late)

    assert await key_accounts.note_login(ADDRESS, key=False, network=None) == "upgraded"
    [kept] = await _gifts()
    assert kept["_id"] == gifts.gift_id(ADDRESS, sky.figure_key(REGION, 0, 0)) and kept["expiresAt"] is None
    assert (await gifts.waiting(ADDRESS))["canClaim"] is True
    assert (await gifts.claim(ADDRESS, sky.figure_key(REGION, 0, 0), elara))["claimed"]


def _held(n, days=10, **more):
    """A key account's waiting gift for figure `n` of some far opening, `days` left."""
    now = datetime.now(timezone.utc)
    return {"_id": gifts.gift_id(ADDRESS, f"held{n}"), "address": ADDRESS, "region": REGION, "opening": 9, "figure": n,
            "earnedAt": now, "expiresAt": now + timedelta(days=days), "claimedBy": None, "claimedAt": None, **more}


async def test_a_key_account_holds_three_gifts_and_a_figure_filled_beyond_earns_none(db):
    await _key_account(db)
    elara = await _hero("Elara")
    await db.player_gifts.insert_many([_held(n) for n in range(key_accounts.GIFTS_WITHOUT_WALLET)])
    assert (await gifts.waiting(ADDRESS))["keyLimit"] == 3
    await _fill_first_figure(elara)
    assert len(await _gifts()) == 3  # no fourth
    [marker] = await _filled()
    assert marker["keyFull"] is True

    # Not even after a wallet signs in: the figure's gift is gone for good.
    assert await key_accounts.note_login(ADDRESS, key=False, network=None) == "upgraded"
    await sky.record(ADDRESS, "again", "Again", [GENRE], {elara: "success"})
    assert len(await _gifts()) == 3


async def test_a_lost_gift_makes_room_on_a_key(db):
    await _key_account(db)
    elara = await _hero("Elara")
    await db.player_gifts.insert_many([_held(0), _held(1), _held(2, days=-1)])  # the third ran out
    await _fill_first_figure(elara)
    assert gifts.gift_id(ADDRESS, sky.figure_key(REGION, 0, 0)) in {g["_id"] for g in await _gifts()}
    [marker] = await _filled()
    assert marker["keyFull"] is False


async def test_a_wallet_account_has_no_limit(db):
    elara = await _hero("Elara")
    await db.player_gifts.insert_many([_held(n, expiresAt=None) for n in range(5)])
    await _fill_first_figure(elara)
    assert len(await _gifts()) == 6


# ── Free stories ────────────────────────────────────────────────────────────

async def _live(db, story_id, access):
    await db.twine_live.update_one({"_id": story_id}, {"$set": {"metadata": {"meta_access": access}}}, upsert=True)


async def test_a_free_story_gives_a_player_one_star_ever_until_it_is_paid(db):
    elara = await _hero("Elara")
    story = "gift-free-1"
    await _live(db, story, "free")
    assert await sky.record(ADDRESS, story, "Free", [GENRE], {elara: "success"})
    stored = await db.player_skies.find_one({"_id": ADDRESS})
    assert story in stored["freeStars"] and story in stored["stories"]

    # Its star deleted (its set turned grey - here by hand): never another one.
    await db.player_skies.update_one({"_id": ADDRESS}, {"$unset": {f"stories.{story}": ""}})
    assert not await sky.record(ADDRESS, story, "Free", [GENRE], {elara: "success"}, "2030-01-01T00:00")
    assert story not in (await db.player_skies.find_one({"_id": ADDRESS}))["stories"]

    # Switched to paid: a new star, and the free entry goes.
    await _live(db, story, "paid")
    assert await sky.record(ADDRESS, story, "Free", [GENRE], {elara: "success"}, "2030-01-02T00:00")
    stored = await db.player_skies.find_one({"_id": ADDRESS})
    assert story in stored["stories"] and story not in stored["freeStars"]


async def test_trial_and_paid_stories_take_a_new_star_after_grey(db):
    elara = await _hero("Elara")
    story = "gift-free-2"
    await _live(db, story, "trial")
    assert await sky.record(ADDRESS, story, "Trial", [GENRE], {elara: "success"})
    await db.player_skies.update_one({"_id": ADDRESS}, {"$unset": {f"stories.{story}": ""}})
    assert await sky.record(ADDRESS, story, "Trial", [GENRE], {elara: "success"}, "2030-01-01T00:00")
    assert not (await db.player_skies.find_one({"_id": ADDRESS})).get("freeStars")


# ── Try runs (the Stories tab, open to every player for a while) ────────────

async def test_a_try_run_gives_a_real_star_a_week_and_a_run_dot_and_the_reset_takes_it_back(db, monkeypatch):
    elara = await _hero("Elara")
    monkeypatch.setattr(sky_routes, "TRY_RUNS_OPEN", True)
    ask = sky_routes.TryRunRequest(characterId=elara, title="The Salt Bell", genre=GENRE, result="success", free=True)
    look = await sky_routes.try_my_story(ask, ADDRESS)
    [story] = look["stories"]
    assert look["star"] is True and story["title"] == "The Salt Bell" and story["region"] == REGION
    assert story["id"].startswith(sky.TEST_PREFIX) and story["heroes"] == {elara: "success"}
    assert look["weeksUsed"] == 1 and look["recentRuns"][-1]["result"] == "success"
    stored = await get_database().player_skies.find_one({"_id": ADDRESS})
    assert story["id"] in stored["freeStars"]

    # Its star gone: the free story never gives another, the run still counts.
    await get_database().player_skies.update_one({"_id": ADDRESS}, {"$unset": {f"stories.{story['id']}": ""}})
    again = await sky_routes.try_my_story(ask, ADDRESS)
    assert again["star"] is False and again["stories"] == [] and again["weeksUsed"] == 2

    await sky.forget_test_runs(ADDRESS)
    stored = await get_database().player_skies.find_one({"_id": ADDRESS})
    assert not stored.get("stories") and not stored.get("freeStars")
    doc = await get_database().characters.find_one({"address": ADDRESS, "id": elara})
    assert doc["weeksUsed"] == 0 and doc["recentRuns"] == []
    assert await get_database().story_history.count_documents({"address": ADDRESS}) == 0


async def test_closed_try_runs_are_for_admins_only(db, monkeypatch):
    elara = await _hero("Elara")
    monkeypatch.setattr(sky_routes, "TRY_RUNS_OPEN", False)

    async def not_admin(_):
        return False
    monkeypatch.setattr(roles, "is_admin", not_admin)
    ask = sky_routes.TryRunRequest(characterId=elara, title="Closed", genre=GENRE, result="ran")
    with pytest.raises(HTTPException) as refused:
        await sky_routes.try_my_story(ask, ADDRESS)
    assert refused.value.status_code == 403
