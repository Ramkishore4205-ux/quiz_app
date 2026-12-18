"""Pydantic schemas for the Quiz Application API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DifficultyLevel = Literal["easy", "medium", "hard"]


def _require_non_blank(value: str, field_name: str) -> str:
    """Strip whitespace and ensure the resulting string is non-empty."""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} must not be blank.")
    return cleaned


class QuestionCreate(BaseModel):
    """Request payload for creating a multiple-choice question."""

    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(..., min_length=3, max_length=500, description="The question prompt.")
    options: list[str] = Field(
        ...,
        min_length=2,
        max_length=6,
        description="Between 2 and 6 distinct answer choices.",
    )
    correct_index: int = Field(
        ...,
        ge=0,
        description="Zero-based index of the correct option in `options`.",
    )
    category: str = Field(default="General", min_length=1, max_length=80)
    difficulty: DifficultyLevel = Field(default="medium")
    points: int = Field(default=1, ge=1, le=100)
    explanation: str | None = Field(default=None, max_length=500)

    @field_validator("question", "category")
    @classmethod
    def validate_non_blank_text(cls, value: str, info) -> str:
        return _require_non_blank(value, info.field_name)

    @field_validator("explanation")
    @classmethod
    def validate_explanation(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("options")
    @classmethod
    def validate_options(cls, options: list[str]) -> list[str]:
        cleaned_options: list[str] = []
        seen: set[str] = set()
        for idx, option in enumerate(options):
            cleaned = _require_non_blank(option, f"options[{idx}]")
            key = cleaned.casefold()
            if key in seen:
                raise ValueError("options must be distinct (case-insensitive).")
            seen.add(key)
            cleaned_options.append(cleaned)
        return cleaned_options

    @model_validator(mode="after")
    def validate_correct_index_bounds(self) -> QuestionCreate:
        if self.correct_index >= len(self.options):
            raise ValueError(
                f"correct_index ({self.correct_index}) must be less than "
                f"the number of options ({len(self.options)})."
            )
        return self


class OptionOut(BaseModel):
    """Single selectable choice presented to a quiz taker."""

    index: int = Field(..., ge=0)
    text: str


class QuestionDisplay(BaseModel):
    """Public question representation without the answer key."""

    id: int
    question: str
    options: list[OptionOut]
    category: str
    difficulty: DifficultyLevel
    points: int
    created_at: str


class QuestionCreated(QuestionDisplay):
    """Question representation returned upon creation, including answer metadata."""

    correct_index: int
    explanation: str | None = None


class AnswerItem(BaseModel):
    """Single submitted answer referencing a question and chosen option index."""

    question_id: int = Field(..., gt=0)
    selected_index: int = Field(..., ge=0)


class SubmissionCreate(BaseModel):
    """Request payload for submitting quiz answers."""

    model_config = ConfigDict(str_strip_whitespace=True)

    participant_name: str = Field(default="Anonymous", min_length=1, max_length=100)
    answers: list[AnswerItem] = Field(..., min_length=1)

    @field_validator("participant_name")
    @classmethod
    def validate_participant_name(cls, value: str) -> str:
        return _require_non_blank(value, "participant_name")

    @field_validator("answers")
    @classmethod
    def validate_unique_question_ids(cls, answers: list[AnswerItem]) -> list[AnswerItem]:
        seen: set[int] = set()
        for item in answers:
            if item.question_id in seen:
                raise ValueError(f"Duplicate answer for question_id {item.question_id}.")
            seen.add(item.question_id)
        return answers


class QuestionResultDetail(BaseModel):
    """Per-question evaluation included in a quiz result."""

    question_id: int
    question: str
    selected_index: int
    selected_option: str
    correct_index: int
    correct_option: str
    is_correct: bool
    points_earned: int
    max_points: int
    explanation: str | None = None


class ResultSummary(BaseModel):
    """Summary of a scored quiz submission."""

    submission_id: int
    participant_name: str
    total_questions: int
    correct_count: int
    incorrect_count: int
    earned_points: int
    total_points: int
    percentage: float
    grade: str
    passed: bool
    submitted_at: str


class ResultDetail(ResultSummary):
    """Full quiz result including per-question breakdown."""

    breakdown: list[QuestionResultDetail]
