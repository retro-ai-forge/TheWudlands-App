"""Gifts of the sky (ARCHITECTURE.md "Gifts of the sky", decided 2026-12-11).

A figure all gold on a player's sky of all heroes earns the player one gift, once per
constellation: `sky.record` notices it and calls `add` in its own transaction, beside the
marker it keeps in `player_skies.filled` (deleted with the figure's set when it turns grey;
the gift is not). Any living hero of the player may claim the gift, now or later; what a
gift gives is not decided yet, so a claim only records who took it.

`player_gifts`, one document per gift:
  _id:      "<address>|<region>:<opening>:<figure>" (the constellation; never earned twice)
  address, region, opening, figure, earnedAt (datetime)
  expiresAt (datetime, or None): set only for a key account that no wallet has signed in
            for - after KEEP_GIFT_DAYS_WITHOUT_WALLET days the gift is lost; the first wallet
            sign-in sets it to None on the gifts still in time (key_accounts._login)
  test:     true when a test story (sky.TEST_PREFIX) lit a star of the figure: scripts/reset_try_runs.py
            takes it back (test stories are no longer made)
  claimedBy, claimedAt: null until a hero takes it

A key account can't claim (a wallet first, like the market) and holds at most
key_accounts.GIFTS_WITHOUT_WALLET (3) gifts at once: a constellation filled while they wait
earns none (`has_room`; sky.record marks it `keyFull`), also not after a wallet signs in -
a backstop: a key gives its heroes at most 16 quest stars, which fill exactly three figures
(tutorials.claim_open_stars; decided 2026-12-11). Overdue gifts are deleted
when the gifts are read (no background jobs on Cloud Run); every read treats them as
gone before that.
"""

from datetime import datetime, timedelta, timezone

from backend import key_accounts
from backend.character import is_alive
from backend.db import get_database

WALLET_NEEDED = "Claiming a gift needs a wallet. Move your key into a wallet first (Guide, Keep your heroes)."


class GiftRefused(Exception):
    """A claim that can't be made; `status` is the HTTP status to answer with."""

    def __init__(self, message: str, status: int):
        super().__init__(message)
        self.status = status


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(when: datetime) -> datetime:
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def gift_id(address: str, key: str) -> str:
    return f"{address}|{key}"


async def has_room(address: str) -> bool:
    """Whether a new gift may be earned: always with a wallet; a key account
    only while fewer than GIFTS_WITHOUT_WALLET wait (unclaimed, still in time)."""
    if not await key_accounts.has_no_wallet(address):
        return True
    held = await get_database().player_gifts.count_documents(
        {"address": address, "claimedBy": None, "expiresAt": {"$gt": _now()}})
    return held < key_accounts.GIFTS_WITHOUT_WALLET


async def add(address: str, key: str, region: str, opening: int, figure: int, test: bool) -> None:
    """A constellation was filled for the first time (sky.record, inside its transaction)."""
    db = get_database()
    now = _now()
    doc = {
        "_id": gift_id(address, key), "address": address, "region": region, "opening": opening, "figure": figure,
        "earnedAt": now, "claimedBy": None, "claimedAt": None,
    }
    if test:
        doc["test"] = True
    # Always written, None without a timer: a query can't count on matching a missing field.
    doc["expiresAt"] = (
        now + timedelta(days=key_accounts.KEEP_GIFT_DAYS_WITHOUT_WALLET)
        if await key_accounts.has_no_wallet(address) else None
    )
    # Never twice, never over an existing one (and never failing the run's record for it).
    await db.player_gifts.update_one({"_id": doc.pop("_id")}, {"$setOnInsert": doc}, upsert=True)


def _public(doc: dict) -> dict:
    expires = doc.get("expiresAt")
    return {
        "id": doc["_id"].split("|", 1)[1], "region": doc["region"], "opening": doc["opening"], "figure": doc["figure"],
        "earnedAt": _aware(doc["earnedAt"]).isoformat(),
        "expiresAt": _aware(expires).isoformat() if expires else None,
        "test": bool(doc.get("test")),
    }


async def waiting(address: str) -> dict:
    """The gifts no hero has claimed yet, the one running out first first (those with no
    timer last); `canClaim`: false for a key account no wallet has signed in for;
    `keepDays`: how long such an account keeps a gift, `keyLimit`: how many it holds at
    once, `keyQuestStars`: how many quest stars it may give its heroes (the quest page's
    n/16). Deletes the overdue ones."""
    db = get_database()
    now = _now()
    await db.player_gifts.delete_many({"address": address, "claimedBy": None, "expiresAt": {"$lte": now}})
    docs = [
        d async for d in db.player_gifts.find({"address": address, "claimedBy": None})
        if not d.get("expiresAt") or _aware(d["expiresAt"]) > now
    ]
    far = datetime.max.replace(tzinfo=timezone.utc)
    docs.sort(key=lambda d: (_aware(d["expiresAt"]) if d.get("expiresAt") else far, _aware(d["earnedAt"])))
    return {
        "gifts": [_public(d) for d in docs],
        "canClaim": not await key_accounts.has_no_wallet(address),
        "keepDays": key_accounts.KEEP_GIFT_DAYS_WITHOUT_WALLET,
        "keyLimit": key_accounts.GIFTS_WITHOUT_WALLET,
        "keyQuestStars": key_accounts.QUEST_STARS_WITHOUT_WALLET,
    }


async def claim(address: str, key: str, character_id: str) -> dict:
    """One gift to one of the player's living heroes. Exactly one claim wins, also when two
    arrive at once (a conditional write, checked on modified_count - see docs/DEVELOPERS.md, "Database")."""
    db = get_database()
    if await key_accounts.has_no_wallet(address):
        raise GiftRefused(WALLET_NEEDED, 403)
    hero = await db.characters.find_one({"address": address, "id": character_id}, {"vitalStatus": 1})
    if hero is None:
        raise GiftRefused("No such hero", 404)
    if not is_alive(hero["vitalStatus"]):
        raise GiftRefused("A hero who has died can't take a gift", 400)
    now = _now()
    gone = GiftRefused("This gift was claimed already, or is gone", 409)
    doc = await db.player_gifts.find_one({"_id": gift_id(address, key), "address": address})
    if doc is None or doc.get("claimedBy") is not None or _expired(doc, now):
        raise gone
    # Conditional on what was read: a claim or a wallet sign-in in between makes this one miss.
    result = await db.player_gifts.update_one(
        {"_id": doc["_id"], "claimedBy": None, "expiresAt": doc.get("expiresAt")},
        {"$set": {"claimedBy": character_id, "claimedAt": now}},
    )
    if not result.modified_count:
        raise gone
    return {"claimed": key, "characterId": character_id, **await waiting(address)}


async def forget_tests(address: str) -> None:
    """scripts/reset_try_runs.py: the gifts test stories helped to earn go."""
    await get_database().player_gifts.delete_many({"address": address, "test": True})


def _expired(doc: dict, now: datetime) -> bool:
    expires = doc.get("expiresAt")
    return bool(expires) and _aware(expires) <= now
