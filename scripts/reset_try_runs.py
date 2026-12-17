"""
Take back every test run, for every player: the Stories tab's try runs (open to all players
for a while) and the admins' sky test buttons, both removed on 2026-12-17.

Per player (sky.forget_test_runs): the sky's test stories (ids "test-..."), the constellations
they helped to fill and those gifts, the free-story entries of test stories, and - with only
test stories in the sky - its openings; the test stories' endings (story_history); on every hero
the weeks used and the test run dots. Quest stars and anything else stay. Then any test gift
left anywhere.

Run it once the deploy that removed them is live, so nobody adds runs meanwhile. Safe to
run again. Once it has run on every database, delete it together with the test handling in
backend/sky.py, gifts.py and story_history.py.

Usage:
    source .venv/bin/activate
    python scripts/reset_try_runs.py           # dry run: shows what would change
    python scripts/reset_try_runs.py --apply   # writes the changes
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

from backend import sky  # noqa: E402
from backend.db import get_database  # noqa: E402


def _has_tests(doc: dict) -> bool:
    return any(i.startswith(sky.TEST_PREFIX) for i in (doc.get("stories") or {})) \
        or any(m.get("test") for m in (doc.get("filled") or {}).values()) \
        or any(i.startswith(sky.TEST_PREFIX) for i in (doc.get("freeStars") or {}))


async def main(apply: bool) -> None:
    db = get_database()
    addresses = {d["_id"] async for d in db.player_skies.find({}, {"stories": 1, "filled": 1, "freeStars": 1}) if _has_tests(d)}
    addresses |= {d["address"] async for d in db.characters.find(
        {"$or": [{"weeksUsed": {"$gt": 0}}, {"recentRuns.test": True}]}, {"address": 1})}
    addresses |= {d["address"] async for d in db.player_gifts.find({"test": True}, {"address": 1})}
    addresses |= {d["address"] async for d in db.story_history.find({"test": True}, {"address": 1})}
    for address in sorted(addresses):
        print(address)
        if apply:
            await sky.forget_test_runs(address)
    if apply:
        left = await db.player_gifts.delete_many({"test": True})
        if left.deleted_count:
            print(f"{left.deleted_count} more test gift(s) removed")
    print(f"{len(addresses)} player(s) {'reset' if apply else 'would be reset'}.")
    if not apply:
        print("Dry run - nothing written. Run with --apply to write.")


if __name__ == "__main__":
    asyncio.run(main("--apply" in sys.argv))
