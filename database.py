"""SQLite persistence layer for quiz questions and submission results."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any, Iterator

from app.schemas import QuestionCreate

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "quiz.db"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def _get_connection(db_path: Path | str) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection with row access and guaranteed cleanup."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    """Create database tables if they do not already exist."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with _get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                options_json TEXT NOT NULL,
                correct_index INTEGER NOT NULL,
                category TEXT NOT NULL,
                difficulty TEXT NOT NULL,
                points INTEGER NOT NULL,
                explanation TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS submissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                participant_name TEXT NOT NULL,
                total_questions INTEGER NOT NULL,
                correct_count INTEGER NOT NULL,
                incorrect_count INTEGER NOT NULL,
                earned_points INTEGER NOT NULL,
                total_points INTEGER NOT NULL,
                percentage REAL NOT NULL,
                grade TEXT NOT NULL,
                passed INTEGER NOT NULL,
                breakdown_json TEXT NOT NULL,
                submitted_at TEXT NOT NULL
            )
            """
        )


def _row_to_question(row: sqlite3.Row) -> dict[str, Any]:
    raw_options: list[str] = json.loads(row["options_json"])
    return {
        "id": row["id"],
        "question": row["question"],
        "options": [{"index": idx, "text": text} for idx, text in enumerate(raw_options)],
        "correct_index": row["correct_index"],
        "category": row["category"],
        "difficulty": row["difficulty"],
        "points": row["points"],
        "explanation": row["explanation"],
        "created_at": row["created_at"],
    }


def _row_to_result(row: sqlite3.Row, include_breakdown: bool = True) -> dict[str, Any]:
    result: dict[str, Any] = {
        "submission_id": row["id"],
        "participant_name": row["participant_name"],
        "total_questions": row["total_questions"],
        "correct_count": row["correct_count"],
        "incorrect_count": row["incorrect_count"],
        "earned_points": row["earned_points"],
        "total_points": row["total_points"],
        "percentage": row["percentage"],
        "grade": row["grade"],
        "passed": bool(row["passed"]),
        "submitted_at": row["submitted_at"],
    }
    if include_breakdown:
        result["breakdown"] = json.loads(row["breakdown_json"])
    return result


def create_question(payload: QuestionCreate, db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any]:
    """Insert a new multiple-choice question and return the stored record."""
    created_at = _utc_now_iso()
    with _get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO questions (
                question, options_json, correct_index, category,
                difficulty, points, explanation, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.question,
                json.dumps(payload.options),
                payload.correct_index,
                payload.category,
                payload.difficulty,
                payload.points,
                payload.explanation,
                created_at,
            ),
        )
        row = conn.execute(
            "SELECT * FROM questions WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
    return _row_to_question(row)


def list_questions(
    category: str | None = None,
    difficulty: str | None = None,
    limit: int = 50,
    offset: int = 0,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """Fetch questions with optional category/difficulty filters."""
    clauses: list[str] = []
    params: list[Any] = []
    if category:
        clauses.append("LOWER(category) = LOWER(?)")
        params.append(category.strip())
    if difficulty:
        clauses.append("difficulty = ?")
        params.append(difficulty)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.extend([limit, offset])

    with _get_connection(db_path) as conn:
        rows = conn.execute(
            f"SELECT * FROM questions {where_sql} ORDER BY id ASC LIMIT ? OFFSET ?",
            params,
        ).fetchall()
    return [_row_to_question(row) for row in rows]


def get_question(question_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any] | None:
    """Fetch a single question by ID, or None if not found."""
    with _get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM questions WHERE id = ?",
            (question_id,),
        ).fetchone()
    return _row_to_question(row) if row else None


def get_questions_by_ids(
    question_ids: list[int],
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[int, dict[str, Any]]:
    """Fetch multiple questions mapped by their IDs."""
    if not question_ids:
        return {}
    placeholders = ", ".join("?" for _ in question_ids)
    with _get_connection(db_path) as conn:
        rows = conn.execute(
            f"SELECT * FROM questions WHERE id IN ({placeholders})",
            question_ids,
        ).fetchall()
    return {row["id"]: _row_to_question(row) for row in rows}


def delete_question(question_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> bool:
    """Delete a question by ID. Returns True if a row was deleted."""
    with _get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM questions WHERE id = ?", (question_id,))
    return cursor.rowcount > 0


def save_submission(evaluated: dict[str, Any], db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any]:
    """Persist a scored submission and return the complete result record."""
    submitted_at = _utc_now_iso()
    with _get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO submissions (
                participant_name, total_questions, correct_count, incorrect_count,
                earned_points, total_points, percentage, grade, passed,
                breakdown_json, submitted_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                evaluated["participant_name"],
                evaluated["total_questions"],
                evaluated["correct_count"],
                evaluated["incorrect_count"],
                evaluated["earned_points"],
                evaluated["total_points"],
                evaluated["percentage"],
                evaluated["grade"],
                int(evaluated["passed"]),
                json.dumps(evaluated["breakdown"]),
                submitted_at,
            ),
        )
        row = conn.execute(
            "SELECT * FROM submissions WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
    return _row_to_result(row, include_breakdown=True)


def list_results(
    participant_name: str | None = None,
    limit: int = 50,
    offset: int = 0,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """Fetch submission summaries ordered by most recent first."""
    clauses: list[str] = []
    params: list[Any] = []
    if participant_name:
        clauses.append("LOWER(participant_name) = LOWER(?)")
        params.append(participant_name.strip())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.extend([limit, offset])

    with _get_connection(db_path) as conn:
        rows = conn.execute(
            f"SELECT * FROM submissions {where_sql} ORDER BY id DESC LIMIT ? OFFSET ?",
            params,
        ).fetchall()
    return [_row_to_result(row, include_breakdown=False) for row in rows]


def get_result(submission_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any] | None:
    """Fetch a single detailed submission result by ID."""
    with _get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM submissions WHERE id = ?",
            (submission_id,),
        ).fetchone()
    return _row_to_result(row, include_breakdown=True) if row else None
