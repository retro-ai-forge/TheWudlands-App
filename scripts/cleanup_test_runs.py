"""
Cleanup: test runs nobody touched for 7 days, and the story copies no test run
plays (backend/test_runs.py).

Play on server pins a copy of the submission for the run (story_snapshots,
`test:owner:storyId:hash`), and End deletes both. This catches what End never
got to: a tester who closed the tab, and the copies made before End deleted
them (2026-12-21). Never touched:
  - a run moved within `TEST_RUN_DAYS` (7) days, and the copy it plays,
  - the copies adventures play,
  - the test log of Break the thread: it is kept for the story's author.
Each deletion reads the run or copy again inside one transaction, so a run
begun between the list and the delete keeps its copy.

Run it now and then (there are no background jobs on Cloud Run).

Usage:
    source .venv/bin/activate
    python scripts/cleanup_test_runs.py           # dry run: lists what would go
    python scripts/cleanup_test_runs.py --apply   # deletes it
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ACTIONS = {
    "keep": "kept",
    "changed": "KEPT (changed since the list was made)",
    "delete": "would be deleted",
    "deleted": "deleted",
}


async def main(apply: bool) -> int:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    from backend.test_runs import TEST_RUN_DAYS, cleanup_test_runs

    found = await cleanup_test_runs(apply)
    print(f"Test runs ({len(found['runs'])}; they go after {TEST_RUN_DAYS} days untouched):")
    for run in found["runs"]:
        print(f"  {run['tester'][:8]}…  {run['storyId']}  {run['status']}, last touched {run['updatedAt'][:10]}  "
              f"{ACTIONS[run['action']]}")
    print(f"\nStory copies for test runs ({len(found['copies'])}; they go when no test run plays them):")
    for copy in found["copies"]:
        print(f"  {copy.get('name')}  made {(copy.get('createdAt') or '?')[:16]}  {copy['_id'].split(':')[-1]}  "
              f"{ACTIONS[copy['action']]}")
    if not apply and any(entry["action"] == "delete" for entry in found["runs"] + found["copies"]):
        print("\nDry run: nothing deleted. Run again with --apply to delete them.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="delete (default: dry run, only list)")
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.apply)))
