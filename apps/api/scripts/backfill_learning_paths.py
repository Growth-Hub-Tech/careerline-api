"""Build a learning path for each person's latest result in a skill that has advice but no
path (results from before learning paths). Paths already there are skipped, so the script can
be run again.

Usage (reads DATABASE_URL from .env):
    python scripts/backfill_learning_paths.py --dry-run     # counts only, writes nothing
    python scripts/backfill_learning_paths.py --batch 200   # builds them, one commit a batch
"""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import AsyncSessionLocal  # noqa: E402
from app.learning import backfill  # noqa: E402

DEFAULT_BATCH = 200


async def main(dry_run: bool, batch: int) -> None:
    async with AsyncSessionLocal() as db:
        missing = await backfill.count_missing(db)
    print(f"Results that would get a learning path: {missing}")
    if dry_run or missing == 0:
        return
    done = 0
    while True:
        async with AsyncSessionLocal() as db:
            built = await backfill.build_missing(db, batch)
            await db.commit()
        if built == 0:
            break
        done += built
        print(f"Built {done}")
    print(f"Done: {done} learning paths built")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="report the count only")
    parser.add_argument("--batch", type=int, default=DEFAULT_BATCH, help="paths per commit")
    args = parser.parse_args()
    if args.batch < 1:
        parser.error("--batch must be at least 1")
    asyncio.run(main(args.dry_run, args.batch))
