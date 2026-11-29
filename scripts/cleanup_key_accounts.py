"""
Cleanup: key accounts nobody has opened for 30 days (backend/key_accounts.py).

A player without a wallet gets a login key; such an account is kept while it
is visited within `deleteAfterDaysAway` days (backend/data/key-account-rules.json,
30), then deleted with everything it owns. Never deleted:
  - an account that ever logged in through a wallet,
  - one with a reviewer/admin role, a running adventure, a story waiting for
    review, a live story or an open market offer,
  - one that holds DOT, WUD or an NFT - or whose holdings can't be read
    (needs SUBSCAN_API_KEY; without it nothing is deleted).
Each deletion reads all of that again inside one transaction, so a visit
between the list and the delete keeps the account.

Run it weekly (there are no background jobs on Cloud Run).

Usage:
    source .venv/bin/activate
    python scripts/cleanup_key_accounts.py           # dry run: lists what would go
    python scripts/cleanup_key_accounts.py --apply   # deletes it
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


async def main(apply: bool) -> int:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    from backend.key_accounts import DELETE_AFTER_DAYS_AWAY, run_cleanup

    rows = await run_cleanup(apply)
    print(f"Key accounts without a visit for {DELETE_AFTER_DAYS_AWAY} days: {len(rows)}")
    for row in rows:
        line = f"  {row['address']}  last visit {row['lastVisitAt'][:10]}  "
        if row["action"] == "keep":
            line += f"KEEP ({row['reason']})"
        elif row["action"] == "delete":
            line += "would be deleted"
        else:
            line += "deleted: " + ", ".join(f"{k} {v}" for k, v in row["deleted"].items())
        print(line)
    deleting = sum(r["action"] in ("delete", "deleted") for r in rows)
    if not apply and deleting:
        print(f"\nDry run: {deleting} would be deleted. Run again with --apply to delete them.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="delete (default: dry run, only list)")
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.apply)))
