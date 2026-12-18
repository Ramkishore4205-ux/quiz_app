"""Score calculation and answer evaluation logic."""

from __future__ import annotations

from typing import Any

from app.schemas import AnswerItem

PASS_THRESHOLD_PERCENT = 60.0


class QuestionNotFoundError(Exception):
    """Raised when one or more submitted question IDs do not exist."""

    def __init__(self, missing_ids: list[int]) -> None:
        self.missing_ids = missing_ids
        super().__init__(f"Questions not found: {missing_ids}")


class InvalidOptionError(Exception):
    """Raised when a selected option index is out of range for a question."""

    def __init__(self, question_id: int, selected_index: int, option_count: int) -> None:
        self.question_id = question_id
        self.selected_index = selected_index
        self.option_count = option_count
        super().__init__(
            f"selected_index {selected_index} is out of range for question {question_id} "
            f"(valid range: 0..{option_count - 1})."
        )


def compute_grade(percentage: float) -> str:
    """Map a percentage score to a letter grade."""
    if percentage >= 90.0:
        return "A"
    if percentage >= 80.0:
        return "B"
    if percentage >= 70.0:
        return "C"
    if percentage >= 60.0:
        return "D"
    return "F"


def evaluate_submission(
    participant_name: str,
    answers: list[AnswerItem],
    questions_by_id: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    """Validate submitted answers against stored questions and calculate scores."""
    missing_ids = [item.question_id for item in answers if item.question_id not in questions_by_id]
    if missing_ids:
        raise QuestionNotFoundError(missing_ids)

    breakdown: list[dict[str, Any]] = []
    correct_count = 0
    earned_points = 0
    total_points = 0

    for item in answers:
        question = questions_by_id[item.question_id]
        options = question["options"]
        if item.selected_index >= len(options):
            raise InvalidOptionError(item.question_id, item.selected_index, len(options))

        correct_index = question["correct_index"]
        is_correct = item.selected_index == correct_index
        max_points = question["points"]
        points_earned = max_points if is_correct else 0

        if is_correct:
            correct_count += 1
        earned_points += points_earned
        total_points += max_points

        breakdown.append(
            {
                "question_id": question["id"],
                "question": question["question"],
                "selected_index": item.selected_index,
                "selected_option": options[item.selected_index]["text"],
                "correct_index": correct_index,
                "correct_option": options[correct_index]["text"],
                "is_correct": is_correct,
                "points_earned": points_earned,
                "max_points": max_points,
                "explanation": question.get("explanation"),
            }
        )

    total_questions = len(answers)
    percentage = round((earned_points / total_points) * 100.0, 2) if total_points > 0 else 0.0

    return {
        "participant_name": participant_name,
        "total_questions": total_questions,
        "correct_count": correct_count,
        "incorrect_count": total_questions - correct_count,
        "earned_points": earned_points,
        "total_points": total_points,
        "percentage": percentage,
        "grade": compute_grade(percentage),
        "passed": percentage >= PASS_THRESHOLD_PERCENT,
        "breakdown": breakdown,
    }
