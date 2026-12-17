"""
Bring home every hero the removed buttons left out (decided 2026-12-17):

- **Foraging trips:** the foraging page and its routes are gone, so nobody can collect a trip.
  Each trip that is back is collected as the page's Collect did (foraging.finish_forage: the
  finds and any old gear go to the hero's home storage, the night's toll and an accident
  land, the healing clock starts). A trip still out, or lost in the dark, is left and listed:
  run the script again after the time it names.
- **The dev adventure toggle:** heroes the Stories tab's Start Adventure left "in adventure"
  (no running adventure session behind it) are switched back to free, as End Adventure did,
  but without counting a deed (no Stood, no Ran). Their camp is dropped when empty; a camp
  that still holds something is left alone and listed, so nothing is lost.

Run it once the deploy that removed the buttons and routes is live. Safe to run again. Once
it has run on every database, delete it.

Usage:
    source .venv/bin/activate
    python scripts/bring_heroes_home.py           # dry run: shows what would change
    python scripts/bring_heroes_home.py --apply   # writes the changes
"""

import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

from backend import condition, foraging  # noqa: E402
from backend.db import get_database, run_in_transaction  # noqa: E402


def _camp_is_empty(camp: dict | None) -> bool:
    return not camp or (not camp.get("items") and not any((camp.get("itemBalances") or {}).values()))


async def _collect_trips(apply: bool) -> None:
    db = get_database()
    now = datetime.now(timezone.utc)
    found = 0
    async for doc in db.characters.find(
        {"foraging.activeForage": {"$ne": None}}, {"address": 1, "id": 1, "firstName": 1, "foraging.activeForage": 1}
    ):
        active = (doc.get("foraging") or {}).get("activeForage")
        if not active:
            continue
        found += 1
        who = f"{doc['address']} {doc['id']} ({doc.get('firstName') or '?'})"
        if foraging.return_at(active) > now:
            print(f"  still out until {foraging.return_at(active).isoformat()}: {who}")
            continue
        if not apply:
            print(f"  would collect {active.get('familyId')}: {who}")
            continue
        try:
            out = await foraging.finish_forage(doc["address"], doc["id"])
            print(f"  collected {out['result'].get('total', 0)} unit(s) of {active.get('familyId')}: {who}")
        except foraging.ForagingError as exc:
            print(f"  not collected ({exc}): {who}")
    print(f"Foraging trips found: {found}")


async def _switch_off(address: str, character_id: str) -> bool | None:
    """One hero out of the dev toggle, in one transaction. None: no longer in it, or its camp
    holds something (nothing written)."""
    db = get_database()
    camp = await db.character_camp.find_one({"address": address, "characterId": character_id})
    if not _camp_is_empty(camp):
        return None
    res = await db.characters.update_one(
        {"address": address, "id": character_id, "availability.inAdventure": True, "availability.adventure": None},
        {"$set": {"availability.inAdventure": False, "availability.resting": False, "availability.restLocation": None}},
    )
    if not res.modified_count:
        return None
    entry = {"address": address, "characters.characterId": character_id}
    for status in ("adventuring", "resting"):
        await db.player_characters.update_one(entry, {"$pull": {"characters.$.status": status}})
    await db.player_characters.update_one(entry, {
        "$addToSet": {"characters.$.status": "free"},
        "$set": {
            "characters.$.availability.inAdventure": False,
            "characters.$.availability.resting": False,
            "characters.$.availability.restLocation": None,
        },
    })
    if camp:
        await db.character_camp.delete_one({"address": address, "characterId": character_id})
    await condition.resume_healing(address, character_id, db)
    return True


async def _end_toggles(apply: bool) -> None:
    db = get_database()
    found = 0
    async for doc in db.characters.find(
        {"availability.inAdventure": True, "availability.adventure": None}, {"address": 1, "id": 1, "firstName": 1}
    ):
        found += 1
        who = f"{doc['address']} {doc['id']} ({doc.get('firstName') or '?'})"
        camp = await db.character_camp.find_one({"address": doc["address"], "characterId": doc["id"]})
        if not _camp_is_empty(camp):
            print(f"  camp still holds something, left alone: {who}")
            continue
        if not apply:
            print(f"  would switch off: {who}")
            continue
        done = await run_in_transaction(lambda: _switch_off(doc["address"], doc["id"]))
        print(f"  {'switched off' if done else 'changed meanwhile, left alone'}: {who}")
    print(f"Heroes in the dev toggle found: {found}")


async def main(apply: bool) -> None:
    print("Foraging trips:")
    await _collect_trips(apply)
    print("The dev adventure toggle:")
    await _end_toggles(apply)
    if not apply:
        print("Dry run - nothing written. Run with --apply to write.")


if __name__ == "__main__":
    asyncio.run(main("--apply" in sys.argv))
