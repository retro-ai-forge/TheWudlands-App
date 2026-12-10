"""
Migration: take quest stars nobody has claimed out of the stored skies (decided 2026-12-11).

Until 2026-12-11 finishing a quest placed its star in the player's sky at once, with no
hero ("Not claimed yet"). Now a quest's star reaches the sky only when a hero claims it
(backend/tutorials.py `claim_open_stars`), so a waiting one lights no figure and can't be
lost to a set turning grey. This removes the stars placed the old way that still have no
hero; the quest progress keeps `starAt`, so the claim card still offers them, and claiming
gives each a new star. Openings they helped to cause stay (a region never closes).

Run it once AFTER the new code is deployed: the old code places new ones. Safe to run
again - it only removes a quest star with no hero, read again inside each player's
transaction.

Usage:
    source .venv/bin/activate
    python scripts/remove_unclaimed_quest_stars.py           # dry run: shows what would change
    python scripts/remove_unclaimed_quest_stars.py --apply   # writes the changes
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

from backend.db import get_database, run_in_transaction  # noqa: E402
from backend.tutorials import STAR_PREFIX  # noqa: E402


def unclaimed(stories: dict) -> list[str]:
    """The quest stars in a stored sky that no hero has claimed."""
    return sorted(
        story_id for story_id, s in (stories or {}).items()
        if story_id.startswith(STAR_PREFIX) and not (s or {}).get("heroes")
    )


async def remove_for(address: str) -> list[str]:
    """Remove one player's unclaimed quest stars, deciding on a fresh read in a transaction."""
    async def flow():
        db = get_database()
        doc = await db.player_skies.find_one({"_id": address}, {"stories": 1})
        ids = unclaimed((doc or {}).get("stories"))
        if ids:
            await db.player_skies.update_one(
                {"_id": address}, {"$unset": {f"stories.{story_id}": "" for story_id in ids}}
            )
        return ids
    return await run_in_transaction(flow) or []


async def main(apply: bool) -> None:
    db = get_database()
    players = stars = 0
    async for doc in db.player_skies.find({}, {"stories": 1}):
        ids = unclaimed(doc.get("stories"))
        if not ids:
            continue
        if apply:
            ids = await remove_for(doc["_id"])
            if not ids:
                continue
        players += 1
        stars += len(ids)
        print(f"{doc['_id']}: {', '.join(ids)}")
    verb = "removed" if apply else "would be removed"
    print(f"{stars} unclaimed quest star(s) of {players} player(s) {verb}.")
    if not apply:
        print("Dry run - nothing written. Run with --apply to write.")


if __name__ == "__main__":
    asyncio.run(main("--apply" in sys.argv))
