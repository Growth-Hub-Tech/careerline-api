"""Question versions: an immutable snapshot each time a question's content changes.

A question row always holds its latest content; question_versions keeps every earlier one, so
an attempt (attempt_question / assessment_questions .question_version_id) can always show what
was really served. snapshot() adds a version only when the digest changed, so calling it again
is harmless.
"""

import hashlib
import json
from collections.abc import Iterable
from typing import Any

from sqlalchemy import Connection, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import Option, Question
from app.models.question_bank import QuestionVersion


def content_of(question: Question, options: Iterable[Option]) -> dict[str, Any]:
    return {
        "format": question.format or "single_choice",
        "prompt": question.question_text,
        "difficulty": getattr(question.difficulty_level, "value", question.difficulty_level),
        "options": [
            {"option_id": o.option_id, "text": o.option_text, "is_correct": bool(o.is_correct)}
            for o in sorted(options, key=lambda o: o.option_id)
        ],
        "answer_key": question.answer_key,
        "rubric": question.rubric,
        "explanation": question.explanation,
    }


def digest(content: dict[str, Any]) -> str:
    canonical = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


async def latest(db: AsyncSession, question_ids: Iterable[int]) -> dict[int, QuestionVersion]:
    ids = sorted(set(question_ids))
    if not ids:
        return {}
    newest = (
        select(QuestionVersion.question_id, func.max(QuestionVersion.version_no).label("n"))
        .where(QuestionVersion.question_id.in_(ids))
        .group_by(QuestionVersion.question_id)
        .subquery()
    )
    rows = await db.scalars(
        select(QuestionVersion).join(
            newest,
            (newest.c.question_id == QuestionVersion.question_id)
            & (newest.c.n == QuestionVersion.version_no),
        )
    )
    return {v.question_id: v for v in rows}


async def latest_id(db: AsyncSession, question_id: int) -> int | None:
    version = (await latest(db, [question_id])).get(question_id)
    return version.id if version else None


async def snapshot(
    db: AsyncSession, question: Question, *, created_by: str | None = None
) -> QuestionVersion:
    """The question's current version, adding one when its content changed since the last.
    Lock the question row first when two writers could race (the unique version number
    turns a lost race into an error, never into two versions with one number)."""
    options = (
        await db.scalars(select(Option).where(Option.question_id == question.question_id))
    ).all()
    content = content_of(question, options)
    current = (await latest(db, [question.question_id])).get(question.question_id)
    if current is not None and current.digest == digest(content):
        return current
    version = QuestionVersion(
        question_id=question.question_id,
        version_no=(current.version_no + 1) if current else 1,
        content=content,
        digest=digest(content),
        created_by=created_by,
    )
    db.add(version)
    question.current_version = version.version_no
    await db.flush()
    return version


def sync_seed_versions(conn: Connection) -> int:
    """For the seed loader (a sync connection): give every question whose content changed (or
    that has no version yet) a new version. Returns how many versions were added."""
    questions = conn.execute(
        text(
            "SELECT question_id, question_text, difficulty_level::text AS difficulty, format, "
            "answer_key, rubric, explanation FROM questions ORDER BY question_id"
        )
    ).all()
    options: dict[int, list[dict[str, Any]]] = {}
    for row in conn.execute(
        text(
            "SELECT question_id, option_id, option_text, is_correct FROM options "
            "ORDER BY question_id, option_id"
        )
    ):
        options.setdefault(row.question_id, []).append(
            {
                "option_id": row.option_id,
                "text": row.option_text,
                "is_correct": bool(row.is_correct),
            }
        )
    newest = {
        row.question_id: (row.version_no, row.digest)
        for row in conn.execute(
            text(
                "SELECT DISTINCT ON (question_id) question_id, version_no, digest "
                "FROM question_versions ORDER BY question_id, version_no DESC"
            )
        )
    }
    added = []
    for q in questions:
        content = {
            "format": q.format,
            "prompt": q.question_text,
            "difficulty": q.difficulty,
            "options": options.get(q.question_id, []),
            "answer_key": q.answer_key,
            "rubric": q.rubric,
            "explanation": q.explanation,
        }
        number, old = newest.get(q.question_id, (0, None))
        if old == digest(content):
            continue
        added.append(
            {
                "question_id": q.question_id,
                "version_no": number + 1,
                "content": json.dumps(content),
                "digest": digest(content),
            }
        )
    for start in range(0, len(added), 1000):
        chunk = added[start : start + 1000]
        conn.execute(
            text(
                "INSERT INTO question_versions (question_id, version_no, content, digest, "
                "created_by) VALUES (:question_id, :version_no, CAST(:content AS jsonb), "
                ":digest, 'seed') ON CONFLICT (question_id, version_no) DO NOTHING"
            ),
            chunk,
        )
        conn.execute(
            text("UPDATE questions SET current_version = :version_no WHERE question_id = :qid"),
            [{"version_no": r["version_no"], "qid": r["question_id"]} for r in chunk],
        )
    return len(added)
