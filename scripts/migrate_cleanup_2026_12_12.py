"""
Brings stored data to the one form today's code reads (2026-12-12), so the code
needs no fallbacks for older forms:

- portraitUrl "empty" (the old "no portrait" placeholder) becomes "" on
  characters and their player_characters entries;
- story_history docs of a character that no longer exists are deleted
  (leftovers of test runs);
- nonces without created_at are deleted (the TTL index never expires them).

Run once after deploying the code that reads "" as no portrait; delete this
script once it has run. Safe to run again.

Usage:
    source .venv/bin/activate
    python scripts/migrate_cleanup_2026_12_12.py           # dry run: shows what would change
    python scripts/migrate_cleanup_2026_12_12.py --apply   # writes the changes
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

from backend.db import get_database  # noqa: E402

OLD_PORTRAIT = "empty"


async def main(apply: bool) -> None:
    db = get_database()

    portraits = await db.characters.count_documents({"portraitUrl": OLD_PORTRAIT})
    entries = sum([
        sum(1 for e in doc.get("characters", []) if e.get("portraitUrl") == OLD_PORTRAIT)
        async for doc in db.player_characters.find({"characters.portraitUrl": OLD_PORTRAIT})
    ])
    characters = {(c["address"], c["id"]) async for c in db.characters.find({}, {"address": 1, "id": 1})}
    orphans = [h["_id"] async for h in db.story_history.find({}, {"address": 1, "characterId": 1})
               if (h["address"], h["characterId"]) not in characters]
    nonces = await db.nonces.count_documents({"created_at": {"$exists": False}})

    print(f"{portraits} character portrait(s) and {entries} player_characters entr(ies) with \"{OLD_PORTRAIT}\", "
          f"{len(orphans)} story_history doc(s) without their character, {nonces} nonce(s) without created_at.")
    if not apply:
        print("Dry run - nothing written. Run with --apply to write.")
        return

    await db.characters.update_many({"portraitUrl": OLD_PORTRAIT}, {"$set": {"portraitUrl": ""}})
    await db.player_characters.update_many(
        {"characters.portraitUrl": OLD_PORTRAIT},
        {"$set": {"characters.$[e].portraitUrl": ""}},
        array_filters=[{"e.portraitUrl": OLD_PORTRAIT}],
    )
    if orphans:
        await db.story_history.delete_many({"_id": {"$in": orphans}})
    await db.nonces.delete_many({"created_at": {"$exists": False}})
    print("Done.")


if __name__ == "__main__":
    asyncio.run(main("--apply" in sys.argv[1:]))
