"""Give every scored result that has no result number one (results scored before numbers
were issued at scoring). Each result keeps the number it is given; numbered ones are skipped,
so the script can be run again.

Usage (reads DATABASE_URL from .env):
    python scripts/issue_result_numbers.py --dry-run     # counts only, writes nothing
    python scripts/issue_result_numbers.py --batch 500   # numbers them, one commit a batch
"""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.assessments import sharing  # noqa: E402
from app.db.session import AsyncSessionLocal  # noqa: E402

DEFAULT_BATCH = 500


async def main(dry_run: bool, batch: int) -> None:
    async with AsyncSessionLocal() as db:
        skill_tests, org = await sharing.count_unnumbered(db)
    print(f"Without a number: {skill_tests} skill-test results, {org} organisation results")
    if dry_run or skill_tests + org == 0:
        return
    done = 0
    while True:
        async with AsyncSessionLocal() as db:
            numbered = await sharing.issue_unnumbered(db, batch)
            await db.commit()
        if numbered == 0:
            break
        done += numbered
        print(f"Numbered {done}")
    print(f"Done: {done} results numbered")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="report the counts only")
    parser.add_argument("--batch", type=int, default=DEFAULT_BATCH, help="results per commit")
    args = parser.parse_args()
    if args.batch < 1:
        parser.error("--batch must be at least 1")
    asyncio.run(main(args.dry_run, args.batch))
