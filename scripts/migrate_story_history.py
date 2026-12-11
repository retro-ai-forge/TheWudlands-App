"""
Moves what heroes did with stories off their character docs into story_history
(backend/story_history.py, decided 2026-12-11): each story ending kept as
`storyEndings.<storyId>` and each free story mark `freeStoryLegend.<storyId>`
becomes one story_history doc per hero and story; then `completedStories`,
`storyEndings` and `freeStoryLegend` are removed from every character doc (a
story in completedStories without an ending gets its doc too, with no time).

Run once after deploying the code that reads story_history; delete this script
once it has run. Safe to run again.

Usage:
    source .venv/bin/activate
    python scripts/migrate_story_history.py           # dry run: shows what would change
    python scripts/migrate_story_history.py --apply   # writes the changes
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

from backend import sky  # noqa: E402
from backend.db import get_database  # noqa: E402

OLD_FIELDS = ("completedStories", "storyEndings", "freeStoryLegend")


def history_docs(character: dict) -> list[dict]:
    """The story_history docs one character doc's old fields become."""
    address, character_id = character["address"], character["id"]
    docs: dict = {}

    def doc(story_id: str) -> dict:
        return docs.setdefault(story_id, {
            "_id": f"{address}:{character_id}:{story_id}",
            "address": address, "characterId": character_id, "storyId": story_id,
        })

    for story_id in character.get("completedStories") or []:
        doc(story_id).setdefault("finishedAt", None)
    for story_id, ending in (character.get("storyEndings") or {}).items():
        entry = doc(story_id)
        entry["finishedAt"] = ending.get("at")
        entry["ending"] = ending
        if story_id.startswith(sky.TEST_PREFIX):
            entry["test"] = True
    for story_id, marks in (character.get("freeStoryLegend") or {}).items():
        doc(story_id)["freeLegend"] = dict(marks)
    return list(docs.values())


async def main(apply: bool) -> None:
    db = get_database()
    query = {"$or": [{field: {"$exists": True}} for field in OLD_FIELDS]}
    characters = moved = 0
    async for character in db.characters.find(query, {"address": 1, "id": 1, **{f: 1 for f in OLD_FIELDS}}):
        characters += 1
        docs = history_docs(character)
        moved += len(docs)
        if docs:
            print(f"{character['address']} {character['id']}: {len(docs)} story/stories")
        if apply:
            for entry in docs:
                await db.story_history.update_one({"_id": entry["_id"]}, {"$set": entry}, upsert=True)
            await db.characters.update_one(
                {"address": character["address"], "id": character["id"]},
                {"$unset": {field: "" for field in OLD_FIELDS}},
            )
    print(f"{characters} character doc(s) {'cleaned' if apply else 'to clean'}, "
          f"{moved} story_history doc(s) {'written' if apply else 'to write'}.")
    if not apply:
        print("Dry run - nothing written. Run with --apply to write.")


if __name__ == "__main__":
    asyncio.run(main("--apply" in sys.argv))
