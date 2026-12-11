"""
Key accounts: players who came in with a login key instead of a wallet.

The key is a real Polkadot account made in the browser (app/lib/loginKey.mjs,
app/lib/keyAccount.mjs), so it logs in through the same signed challenge as a
wallet (backend/auth.py) and the server never sees the key. This module adds
what the server keeps about such accounts:

- `key_accounts`: one doc per key account, the address as its `_id` (so two
  first logins at once can't make two), `{_id, address, createdAt,
  lastVisitAt, walletLoginAt}`.
  - Recorded at the first key login, and only for an address with no player
    data yet: an account that already plays is never turned into a key account
    (someone may have written their wallet's own words down as a key).
  - `lastVisitAt` moves on every key login. A session lasts 72 hours, so a
    player who keeps playing is never more than 72 hours behind; the cleanup
    (scripts/cleanup_key_accounts.py) deletes after `deleteAfterDaysAway` days.
  - `walletLoginAt` is set once the same address logs in through a wallet (the
    player imported the key into a wallet app). From then on it is a wallet
    account for good: the cleanup never touches it.
- `key_account_quota`: new key accounts per network address per day (UTC),
  `{_id: "<network hash>:<day>", count, expiresAt}`, removed by a TTL index after
  two days. The network address is stored only as a salted hash
  (NETWORK_HASH_SALT); an IPv6 address counts by its /64.

The browser says whether a login came from a key: the server can't tell a key
from a wallet, both sign the same way. A client that claims "wallet" skips the
quota and the cleanup - which any made-up account could already do before
keys existed. The quota stops the easy road, scripts that use the site's own
key button; the cleanup keeps abandoned key accounts from piling up.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal, Optional, Union

from pymongo.errors import DuplicateKeyError

from backend.db import get_database, transactional

RULES = json.loads((Path(__file__).parent / "data" / "key-account-rules.json").read_text())
NEW_PER_NETWORK_PER_DAY: int = RULES["newPerNetworkPerDay"]
DELETE_AFTER_DAYS_AWAY: int = RULES["deleteAfterDaysAway"]
# A key account's gift of the sky (backend/gifts.py) is lost so many days after it was earned.
KEEP_GIFT_DAYS_WITHOUT_WALLET: int = RULES["keepGiftDaysWithoutWallet"]
GIFTS_WITHOUT_WALLET: int = RULES["giftsWithoutWallet"]
# How many quest stars a key account may give its heroes (backend/tutorials.py claim_open_stars).
QUEST_STARS_WITHOUT_WALLET: int = RULES["questStarsWithoutWallet"]

QUOTA_REFUSED = "No new keys from here today. Try again tomorrow."

# Without a configured salt, hashes only last for this process: the quota then
# counts per instance and restart (weaker, still safe). Production sets it.
_SALT = os.getenv("NETWORK_HASH_SALT") or secrets.token_hex(16)
if not os.getenv("NETWORK_HASH_SALT"):
    print("[key-accounts] NETWORK_HASH_SALT not set - the daily key quota counts per instance")

LoginOutcome = Literal["new", "returning", "upgraded", "wallet", "refused"]


# ── The visitor's network address ───────────────────────────────────────────

def _public(value: str) -> Optional[Union[ipaddress.IPv4Address, ipaddress.IPv6Address]]:
    """The address if it is a public one; None for our own hops (private,
    loopback, link-local, carrier-shared) and anything that isn't an address."""
    try:
        ip = ipaddress.ip_address(value.strip().strip("[]"))
    except ValueError:
        return None
    return ip if ip.is_global else None


def network_of(forwarded_for: Optional[str], peer: Optional[str], skip_hops: int = 0) -> Optional[str]:
    """The visitor's network as text ("203.0.113.7" or "2001:db8:1:2::/64"), or None.

    In production a request passes Google's front end, then the Next server,
    then reaches us on localhost, so the visitor is only named in
    X-Forwarded-For. A visitor can put anything at the start of that header,
    but each proxy adds the address it saw at the end - so the list is read
    from the right, skipping private addresses (our own hops) and `skip_hops`
    public ones (KEY_QUOTA_SKIP_HOPS, for a load balancer in front).
    """
    candidates = [part for part in (forwarded_for or "").split(",") if part.strip()]
    if peer:
        candidates.append(peer)
    skipped = 0
    for part in reversed(candidates):
        ip = _public(part)
        if ip is None:
            continue
        if skipped < skip_hops:
            skipped += 1
            continue
        if ip.version == 6:
            return str(ipaddress.ip_network(f"{ip}/64", strict=False))
        return str(ip)
    return None


def _network_hash(network: str) -> str:
    return hmac.new(_SALT.encode(), network.encode(), hashlib.sha256).hexdigest()[:24]


# ── Logins ──────────────────────────────────────────────────────────────────

def _now() -> datetime:
    return datetime.now(timezone.utc)


@transactional
async def _login(address: str, key: bool, network: Optional[str]) -> LoginOutcome:
    """note_login's decision, in one transaction: a race for the last place of
    the day has one winner, and two first logins of one key record it once."""
    db = get_database()
    now = _now()
    if not key:
        result = await db.key_accounts.update_one(
            {"_id": address, "walletLoginAt": None}, {"$set": {"walletLoginAt": now}}
        )
        if not result.modified_count:
            return "wallet"
        # Gifts of the sky still in time are kept for good now; those past it stay gone.
        await db.player_gifts.delete_many({"address": address, "claimedBy": None, "expiresAt": {"$lte": now}})
        await db.player_gifts.update_many(
            {"address": address, "expiresAt": {"$gt": now}}, {"$set": {"expiresAt": None}}
        )
        return "upgraded"
    if await db.key_accounts.find_one({"_id": address}) is not None:
        await db.key_accounts.update_one({"_id": address}, {"$set": {"lastVisitAt": now}})
        return "returning"
    # An address that already plays stays what it is: never a key account.
    if (await db.player_characters.find_one({"address": address}) is not None
            or await db.soul_slots.find_one({"address": address}) is not None):
        return "wallet"

    if network is not None:
        day = now.strftime("%Y-%m-%d")
        quota_id = f"{_network_hash(network)}:{day}"
        doc = await db.key_account_quota.find_one({"_id": quota_id})
        if doc is not None and doc.get("count", 0) >= NEW_PER_NETWORK_PER_DAY:
            return "refused"
        await db.key_account_quota.update_one(
            {"_id": quota_id},
            {"$inc": {"count": 1}, "$setOnInsert": {"expiresAt": now + timedelta(days=2)}},
            upsert=True,
        )

    await db.key_accounts.insert_one(
        {"_id": address, "address": address, "createdAt": now, "lastVisitAt": now, "walletLoginAt": None}
    )
    # No address and no network in the log; "not seen" in production means the
    # daily quota isn't counting (see network_of, KEY_QUOTA_SKIP_HOPS).
    print(f"[key-accounts] new key account, network {'seen' if network else 'not seen'}")
    return "new"


async def note_login(address: str, *, key: bool, network: Optional[str]) -> LoginOutcome:
    """Called by the login once the signature checked out, before the session.

    key=True (the browser signed with a login key): "new" (recorded now),
    "returning", "wallet" (the address already plays, left as it is) or
    "refused" (today's quota for this network is used up - no session then).
    key=False (a wallet signed): "upgraded" when this key account now has a
    wallet, otherwise "wallet".
    """
    try:
        return await _login(address, key, network)
    except DuplicateKeyError:
        # The same new key logged in twice at once (a double tap) and the other
        # login recorded it first: run again, which now finds it ("returning").
        return await _login(address, key, network)


# What needs a wallet (strategy paper, decision 4): the market and submitting a
# story - free key accounts must not farm starter kits, and an author's share
# needs an address in a wallet. Paid stories need a purchase anyway.
WALLET_NEEDED_MARKET = "The market needs a wallet. Move your key into a wallet first (Guide, Keep your heroes)."
WALLET_NEEDED_SUBMIT = "Submitting a story needs a wallet. Move your key into a wallet first (Guide, Keep your heroes)."


async def has_no_wallet(address: str) -> bool:
    """A key account that no wallet has signed in for yet."""
    doc = await get_database().key_accounts.find_one({"_id": address}, {"walletLoginAt": 1})
    return doc is not None and doc.get("walletLoginAt") is None


async def key_account_info(address: str) -> Optional[dict]:
    """What the account menu shows: None for a wallet account that never had a key."""
    doc = await get_database().key_accounts.find_one({"_id": address})
    if doc is None:
        return None
    since = doc["createdAt"]
    if since.tzinfo is None:
        since = since.replace(tzinfo=timezone.utc)
    return {
        "since": since.isoformat(),
        "hasWallet": doc.get("walletLoginAt") is not None,
        "deleteAfterDaysAway": DELETE_AFTER_DAYS_AWAY,
    }


# ── The 30-day cleanup (scripts/cleanup_key_accounts.py) ───────────────────
#
# A key account nobody has opened for DELETE_AFTER_DAYS_AWAY days is deleted,
# with everything it owns - never while someone still plays (a login every 72
# hours moves lastVisitAt), never once a wallet signed for it, and never when
# something else still depends on it (cleanup_blockers) or it holds DOT, WUD or
# an NFT (balances.holds_any_asset; "can't tell" counts as holding).
# adventure_log (history of the runs) and twine_rejected (the public
# "returned" list) stay. The editor's images of its stories become
# orphans that scripts/cleanup_story_images.py removes after its own 30 days.

# Everything an account owns, found by its address field.
ACCOUNT_COLLECTIONS = (
    "characters", "player_characters", "player_vaults", "soul_slots", "character_homes",
    "character_camp", "character_blueprints", "story_plays", "twine_stories",
    "sessions", "active_players", "tutorial_progress", "player_gifts", "story_history",
)


def _aware(when: datetime) -> datetime:
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def cleanup_cutoff(now: Optional[datetime] = None) -> datetime:
    return (now or _now()) - timedelta(days=DELETE_AFTER_DAYS_AWAY)


async def abandoned_key_accounts(cutoff: datetime) -> list[dict]:
    """Key accounts without a wallet login and without a visit since `cutoff`."""
    db = get_database()
    return [doc async for doc in db.key_accounts.find({"walletLoginAt": None, "lastVisitAt": {"$lt": cutoff}})]


async def cleanup_blockers(address: str) -> list[str]:
    """What keeps a quiet account anyway (read only)."""
    db = get_database()
    checks = [
        (db.roles.find_one({"address": address}), "has a reviewer or admin role"),
        (db.adventure_sessions.find_one({"members.address": address}), "is in a running adventure"),
        (db.twine_review.find_one({"address": address, "status": "submitted"}), "has a story waiting for review"),
        (db.twine_live.find_one({"address": address}), "wrote a live story"),
        (db.market_offers.find_one({"sellerAddress": address, "status": "open"}), "has an open market offer"),
    ]
    reasons = []
    for query, reason in checks:
        if await query is not None:
            reasons.append(reason)
    return reasons


@transactional
async def delete_abandoned_key_account(address: str, cutoff: datetime) -> Optional[dict]:
    """Delete one abandoned key account and all it owns, in one transaction.

    Reads everything it decides on again first: a visit, a wallet login or a
    new blocker since the list was made keeps the account (returns None).
    Returns the number of documents deleted per collection.
    """
    db = get_database()
    doc = await db.key_accounts.find_one({"_id": address})
    if doc is None or doc.get("walletLoginAt") is not None:
        return None
    if _aware(doc["lastVisitAt"]) >= cutoff or await cleanup_blockers(address):
        return None
    deleted: dict[str, int] = {}
    for name in ACCOUNT_COLLECTIONS:
        result = await db[name].delete_many({"address": address})
        if result.deleted_count:
            deleted[name] = result.deleted_count
    # Only closed offers are left (an open one is a blocker): records the seller kept.
    result = await db.market_offers.delete_many({"sellerAddress": address})
    if result.deleted_count:
        deleted["market_offers"] = result.deleted_count
    if (await db.player_skies.delete_one({"_id": address})).deleted_count:
        deleted["player_skies"] = 1
    await db.key_accounts.delete_one({"_id": address})
    deleted["key_accounts"] = 1
    return deleted


async def run_cleanup(
    apply: bool,
    holds_any_asset=None,
    now: Optional[datetime] = None,
    only: Optional[set[str]] = None,
) -> list[dict]:
    """The cleanup's plan, and with apply=True its deletions.

    One row per abandoned key account: {address, lastVisitAt, action, ...} where
    action is "delete" (dry run), "deleted" (with the counts), or "keep" with
    the reason. `holds_any_asset` defaults to balances.holds_any_asset; `only`
    limits the run to these addresses (tests use it on a shared database).
    """
    if holds_any_asset is None:
        from backend.balances import holds_any_asset
    cutoff = cleanup_cutoff(now)
    rows = []
    for doc in await abandoned_key_accounts(cutoff):
        address = doc["_id"]
        if only is not None and address not in only:
            continue
        row = {"address": address, "lastVisitAt": _aware(doc["lastVisitAt"]).isoformat()}
        reasons = await cleanup_blockers(address)
        if not reasons:
            holds = await holds_any_asset(address)
            if holds is None:
                reasons = ["its holdings can't be read"]
            elif holds:
                reasons = ["holds DOT, WUD or an NFT"]
        if reasons:
            rows.append({**row, "action": "keep", "reason": "; ".join(reasons)})
        elif not apply:
            rows.append({**row, "action": "delete"})
        else:
            deleted = await delete_abandoned_key_account(address, cutoff)
            rows.append({**row, "action": "deleted", "deleted": deleted} if deleted
                        else {**row, "action": "keep", "reason": "changed since the list was made"})
    return rows
