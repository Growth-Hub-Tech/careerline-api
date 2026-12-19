"""Rewrite the WRONG options of length-biased questions so they match the correct one.

Nothing is written to the database. The script produces two files to review:
    rebalanced_review.csv   - old vs new wrong options, side by side
    rebalanced_updates.sql  - UPDATE statements; run it only after reviewing:
                              psql "$DATABASE_URL" -f rebalanced_updates.sql

Usage (reads DATABASE_URL from .env; the AI goes through app/ai like every other AI call, so
it uses the provider and model set for the distractor_rewrite task, and is recorded and
counted against the AI budgets):
    python scripts/check_questions.py --review-file review.csv --skill 3
    python scripts/rebalance_distractors.py review.csv --limit 50

Use the same rules (app/ai/tasks/distractor_rewrite.DISTRACTOR_RULES) in any prompt that
GENERATES new questions, so the bias doesn't come back.
"""

import argparse
import asyncio
import csv
import os
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))


def db_url():
    url = os.getenv("DATABASE_URL")
    if not url:
        sys.exit("DATABASE_URL is not set (see .env.example)")
    for prefix in ("postgresql+asyncpg://", "postgres://"):
        if url.startswith(prefix):
            url = "postgresql://" + url[len(prefix) :]
    return url


async def ask_model(question, correct, wrong):
    from app.ai import gateway
    from app.ai.context import AIContext

    result = await gateway.run_task(
        "distractor_rewrite",
        {"question": question, "correct": correct, "wrong": wrong},
        AIContext(feature="rebalance_distractors_script"),
    )
    return result.output.wrong_options


def acceptable(correct, new_wrong, n_needed):
    if len(new_wrong) != n_needed or len(set(new_wrong)) != n_needed:
        return False
    if any(w.lower() == correct.lower() for w in new_wrong):
        return False
    lo, hi = 0.8 * len(correct), 1.2 * len(correct)
    in_range = sum(1 for w in new_wrong if lo <= len(w) <= hi)
    # correct option must not be the single longest any more
    return in_range >= n_needed - 1 and max(len(w) for w in new_wrong) >= len(correct)


def sql_str(s):
    return "'" + s.replace("'", "''") + "'"


def main():
    load_dotenv()
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "flagged_csv",
        help="CSV written by check_questions.py --review-file (only question_id is read)",
    )
    ap.add_argument(
        "--limit", type=int, default=25, help="how many questions to rewrite (worst first)"
    )
    ap.add_argument("--out-csv", default="rebalanced_review.csv")
    ap.add_argument("--out-sql", default="rebalanced_updates.sql")
    args = ap.parse_args()

    with open(args.flagged_csv, encoding="utf-8") as f:
        ids = [int(r["question_id"]) for r in csv.DictReader(f)][: args.limit]

    conn = psycopg2.connect(db_url())
    cur = conn.cursor()
    review, updates, skipped = [], [], []
    loop = asyncio.new_event_loop()

    for qid in ids:
        cur.execute("SELECT question_text FROM questions WHERE question_id = %s", (qid,))
        row = cur.fetchone()
        if not row:
            continue
        cur.execute(
            "SELECT option_id, option_text, is_correct FROM options WHERE question_id = %s ORDER BY option_id",
            (qid,),
        )
        opts = cur.fetchall()
        correct = [o for o in opts if o[2]]
        wrong = [o for o in opts if not o[2]]
        if len(correct) != 1:
            skipped.append((qid, "not exactly one correct option"))
            continue
        new_wrong = []
        for _ in range(2):  # one retry if the model ignores the length rule
            try:
                new_wrong = loop.run_until_complete(
                    ask_model(row[0], correct[0][1], [w[1] for w in wrong])
                )
            except Exception as e:  # AI unavailable, refused or over budget: skip it
                print(f"  question {qid}: model call failed: {e}")
                new_wrong = []
            if acceptable(correct[0][1], new_wrong, len(wrong)):
                break
        if not acceptable(correct[0][1], new_wrong, len(wrong)):
            skipped.append((qid, "model output did not meet the length rules"))
            continue
        for (oid, old_text, _), new_text in zip(wrong, new_wrong, strict=True):
            review.append(
                {
                    "question_id": qid,
                    "question": row[0],
                    "correct_option": correct[0][1],
                    "option_id": oid,
                    "old_wrong_option": old_text,
                    "new_wrong_option": new_text,
                }
            )
            updates.append(
                f"UPDATE options SET option_text = {sql_str(new_text)} "
                f"WHERE option_id = {oid} AND question_id = {qid} AND is_correct = false;"
            )
        print(f"  question {qid}: rewritten")
    conn.close()
    loop.close()

    with open(args.out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "question_id",
                "question",
                "correct_option",
                "option_id",
                "old_wrong_option",
                "new_wrong_option",
            ],
        )
        w.writeheader()
        w.writerows(review)
    with open(args.out_sql, "w", encoding="utf-8") as f:
        f.write(
            '-- Review rebalanced_review.csv first. Then: psql "$DATABASE_URL" -f '
            + args.out_sql
            + "\n"
        )
        f.write("BEGIN;\n" + "\n".join(updates) + "\nCOMMIT;\n")
    print(
        f"\n{len(set(r['question_id'] for r in review))} questions rewritten, {len(skipped)} skipped"
    )
    for qid, why in skipped:
        print(f"  skipped {qid}: {why}")
    print(f"Review {args.out_csv}, then apply {args.out_sql}")


if __name__ == "__main__":
    main()
