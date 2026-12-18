"""FastAPI application for the Quiz Application API."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Response, status

from app import database as db
from app.schemas import (
    DifficultyLevel,
    QuestionCreate,
    QuestionCreated,
    QuestionDisplay,
    ResultDetail,
    ResultSummary,
    SubmissionCreate,
)
from app.scoring import InvalidOptionError, QuestionNotFoundError, evaluate_submission


def create_app(db_path: Path | str = db.DEFAULT_DB_PATH) -> FastAPI:
    """Create and configure the Quiz Application FastAPI instance."""

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        db.init_db(db_path)
        yield

    application = FastAPI(
        title="Quiz Application API",
        description=(
            "REST API for creating multiple-choice questions, displaying questions, "
            "submitting answers, calculating scores, and viewing results."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )

    @application.get("/health", tags=["Health"])
    def health_check() -> dict[str, str]:
        """Basic service health check."""
        return {"status": "ok"}

    @application.post(
        "/questions",
        response_model=QuestionCreated,
        status_code=status.HTTP_201_CREATED,
        tags=["Questions"],
        summary="Create a multiple-choice question",
    )
    def create_question(payload: QuestionCreate) -> dict:
        """Create and persist a new multiple-choice question."""
        return db.create_question(payload, db_path=db_path)

    @application.get(
        "/questions",
        response_model=list[QuestionDisplay],
        tags=["Questions"],
        summary="Display multiple-choice questions",
    )
    def list_questions(
        category: str | None = Query(default=None, description="Filter by category (case-insensitive)."),
        difficulty: DifficultyLevel | None = Query(default=None, description="Filter by difficulty."),
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
    ) -> list[dict]:
        """List questions for quiz takers without revealing correct answers."""
        return db.list_questions(
            category=category,
            difficulty=difficulty,
            limit=limit,
            offset=offset,
            db_path=db_path,
        )

    @application.get(
        "/questions/{question_id}",
        response_model=QuestionDisplay,
        tags=["Questions"],
        summary="Display a single question",
    )
    def get_question(question_id: int) -> dict:
        """Fetch a single question by ID without revealing the correct answer."""
        question = db.get_question(question_id, db_path=db_path)
        if question is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Question {question_id} not found.",
            )
        return question

    @application.delete(
        "/questions/{question_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["Questions"],
        summary="Delete a question",
    )
    def delete_question(question_id: int) -> Response:
        """Delete an existing question by ID."""
        deleted = db.delete_question(question_id, db_path=db_path)
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Question {question_id} not found.",
            )
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @application.post(
        "/submissions",
        response_model=ResultDetail,
        status_code=status.HTTP_201_CREATED,
        tags=["Submissions & Results"],
        summary="Submit answers and calculate score",
    )
    def submit_answers(payload: SubmissionCreate) -> dict:
        """Evaluate submitted answers against stored questions, store the result, and return the score."""
        question_ids = [item.question_id for item in payload.answers]
        questions_by_id = db.get_questions_by_ids(question_ids, db_path=db_path)
        try:
            evaluated = evaluate_submission(
                participant_name=payload.participant_name,
                answers=payload.answers,
                questions_by_id=questions_by_id,
            )
        except QuestionNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown question_id(s): {exc.missing_ids}",
            ) from exc
        except InvalidOptionError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc

        return db.save_submission(evaluated, db_path=db_path)

    @application.get(
        "/results",
        response_model=list[ResultSummary],
        tags=["Submissions & Results"],
        summary="Display quiz results",
    )
    def list_results(
        participant_name: str | None = Query(
            default=None,
            description="Filter results by participant name (case-insensitive).",
        ),
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
    ) -> list[dict]:
        """List stored quiz result summaries, ordered by most recent first."""
        return db.list_results(
            participant_name=participant_name,
            limit=limit,
            offset=offset,
            db_path=db_path,
        )

    @application.get(
        "/results/{submission_id}",
        response_model=ResultDetail,
        tags=["Submissions & Results"],
        summary="Display a detailed quiz result",
    )
    def get_result(submission_id: int) -> dict:
        """Fetch a single quiz result including per-question breakdown."""
        result = db.get_result(submission_id, db_path=db_path)
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Result {submission_id} not found.",
            )
        return result

    return application


app = create_app()
