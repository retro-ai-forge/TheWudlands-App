"""
The 30-day cleanup of key accounts (backend.key_accounts.run_cleanup,
scripts/cleanup_key_accounts.py). Runs against the real database configured via
MONGODB_URI with made-up accounts only: every run is limited to them (`only=`),
since a shared database may hold real abandoned key accounts.
"""

import secrets
from datetime import datetime, timedelta, timezone

import pytest

from backend import key_accounts
from backend.db import get_database
from backend.key_accounts import (
    ACCOUNT_COLLECTIONS,
    DELETE_AFTER_DAYS_AWAY,
    cleanup_cutoff,
    delete_abandoned_key_account,
    run_cleanup,
)


async def _holds_nothing(address):
    return False


async def _holds_something(address):
    return True


async def _cannot_tell(address):
    return None


def _days_ago(days: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days)


@pytest.fixture
async def account(mongodb_uri):
    """A key account last seen 40 days ago, owning a little of everything."""
    db = get_database()
    address = f"1TestCleanup{secrets.token_hex(6)}"
    await db.key_accounts.insert_one(
        {"_id": address, "address": address, "createdAt": _days_ago(60),
         "lastVisitAt": _days_ago(DELETE_AFTER_DAYS_AWAY + 10), "walletLoginAt": None}
    )
    for name in ACCOUNT_COLLECTIONS:
        await db[name].insert_one({"address": address, "testCleanup": True})
    await db.market_offers.insert_one({"sellerAddress": address, "status": "taken", "testCleanup": True})
    await db.player_skies.insert_one({"_id": address, "heroes": {}})
    log_id = f"{address}-log"
    await db.adventure_log.insert_one({"_id": log_id, "storyId": "test-cleanup", "members": [{"address": address}]})
    yield address
    await db.key_accounts.delete_one({"_id": address})
    for name in ACCOUNT_COLLECTIONS:
        await db[name].delete_many({"address": address})
    await db.market_offers.delete_many({"sellerAddress": address})
    await db.player_skies.delete_one({"_id": address})
    await db.adventure_log.delete_one({"_id": log_id})
    await db.twine_live.delete_many({"address": address})


async def _left(address) -> dict:
    db = get_database()
    counts = {name: await db[name].count_documents({"address": address}) for name in ACCOUNT_COLLECTIONS}
    counts["market_offers"] = await db.market_offers.count_documents({"sellerAddress": address})
    counts["key_accounts"] = await db.key_accounts.count_documents({"_id": address})
    counts["player_skies"] = await db.player_skies.count_documents({"_id": address})
    return {k: v for k, v in counts.items() if v}


@pytest.mark.asyncio
async def test_a_dry_run_lists_it_and_deletes_nothing(account):
    rows = await run_cleanup(False, _holds_nothing, only={account})
    assert [(r["address"], r["action"]) for r in rows] == [(account, "delete")]
    assert len(await _left(account)) == len(ACCOUNT_COLLECTIONS) + 3


@pytest.mark.asyncio
async def test_apply_deletes_everything_it_owns_but_keeps_the_history(account):
    rows = await run_cleanup(True, _holds_nothing, only={account})

    assert rows[0]["action"] == "deleted"
    assert rows[0]["deleted"]["key_accounts"] == 1
    assert rows[0]["deleted"]["market_offers"] == 1
    assert rows[0]["deleted"]["player_skies"] == 1
    assert await _left(account) == {}
    assert await get_database().adventure_log.find_one({"_id": f"{account}-log"}) is not None


@pytest.mark.asyncio
async def test_a_recent_visit_or_a_wallet_login_keeps_it_off_the_list(account):
    db = get_database()
    await db.key_accounts.update_one({"_id": account}, {"$set": {"lastVisitAt": _days_ago(DELETE_AFTER_DAYS_AWAY - 1)}})
    assert await run_cleanup(True, _holds_nothing, only={account}) == []

    await db.key_accounts.update_one(
        {"_id": account},
        {"$set": {"lastVisitAt": _days_ago(DELETE_AFTER_DAYS_AWAY + 10), "walletLoginAt": _days_ago(20)}},
    )
    assert await run_cleanup(True, _holds_nothing, only={account}) == []
    assert "key_accounts" in await _left(account)


@pytest.mark.asyncio
async def test_holdings_or_unknown_holdings_keep_it(account):
    rows = await run_cleanup(True, _holds_something, only={account})
    assert rows[0]["action"] == "keep" and "holds" in rows[0]["reason"]

    rows = await run_cleanup(True, _cannot_tell, only={account})
    assert rows[0]["action"] == "keep" and "can't be read" in rows[0]["reason"]
    assert "key_accounts" in await _left(account)


@pytest.mark.asyncio
async def test_a_live_story_keeps_it(account):
    await get_database().twine_live.insert_one({"_id": f"test-cleanup-{account}", "address": account, "storyId": "x"})
    rows = await run_cleanup(True, _holds_nothing, only={account})
    assert rows[0]["action"] == "keep" and "live story" in rows[0]["reason"]
    assert "characters" in await _left(account)


@pytest.mark.asyncio
async def test_a_visit_between_the_list_and_the_delete_keeps_it(account):
    cutoff = cleanup_cutoff()
    await get_database().key_accounts.update_one({"_id": account}, {"$set": {"lastVisitAt": datetime.now(timezone.utc)}})
    assert await delete_abandoned_key_account(account, cutoff) is None
    assert "key_accounts" in await _left(account)


def test_the_cleanup_waits_the_days_the_rules_say():
    assert key_accounts.DELETE_AFTER_DAYS_AWAY == 30
