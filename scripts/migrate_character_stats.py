"""
Gives every hero the two counters the stats tab shows since 2026-12-13, so the
code reads them without fallbacks:

- stats.adventureStories: the different stories whose run ended for the hero,
  stood or ran (its story_history docs with a finishedAt, test runs left out).
  Each such doc gets firstRun "migrated", so a replay never counts the story
  again (story_history.counts_as_new_story);
- stats.salvaged: 0 (salvaging wasn't counted before).

Run once after deploying the code that counts them; delete this script once it
has run on every database. Safe to run again: it only fills what is missing.

Usage:
    source .venv/bin/activate
    python scripts/migrate_character_stats.py           # dry run: shows what would change
    python scripts/migrate_character_stats.py --apply   # writes the changes
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

from backend.db import get_database  # noqa: E402

ENDED = {"finishedAt": {"$exists": True, "$ne": None}, "test": {"$ne": True}}


async def main(apply: bool) -> None:
    db = get_database()

    heroes = [
        c async for c in db.characters.find(
            {"$or": [{"stats.adventureStories": {"$exists": False}}, {"stats.salvaged": {"$exists": False}}]},
            {"address": 1, "id": 1, "stats": 1},
        )
    ]
    ended: dict = {}
    async for h in db.story_history.find(ENDED, {"address": 1, "characterId": 1}):
        ended.setdefault((h["address"], h["characterId"]), []).append(h["_id"])
    unmarked = await db.story_history.count_documents({**ENDED, "firstRun": {"$exists": False}})

    print(f"{len(heroes)} hero(es) without both counters; {unmarked} ended story_history doc(s) without firstRun.")
    for c in heroes:
        stats = c.get("stats") or {}
        stories = len(ended.get((c["address"], c["id"]), []))
        print(f"  {c['address'][:10]}… {c['id']}: adventureStories "
              f"{stats.get('adventureStories', f'-> {stories}')}, salvaged {stats.get('salvaged', '-> 0')}")
    if not apply:
        print("Dry run - nothing written. Run with --apply to write.")
        return

    # Mark first, so a story counted here is never counted again by a replay.
    await db.story_history.update_many({**ENDED, "firstRun": {"$exists": False}}, {"$set": {"firstRun": "migrated"}})
    for c in heroes:
        stats = c.get("stats") or {}
        fill = {}
        if "adventureStories" not in stats:
            fill["stats.adventureStories"] = len(ended.get((c["address"], c["id"]), []))
        if "salvaged" not in stats:
            fill["stats.salvaged"] = 0
        await db.characters.update_one({"address": c["address"], "id": c["id"]}, {"$set": fill})
    print("Done.")


if __name__ == "__main__":
    asyncio.run(main("--apply" in sys.argv[1:]))
