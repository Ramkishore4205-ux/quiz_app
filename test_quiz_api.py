"""Automated tests for the Quiz Application API."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import create_app
from app.scoring import compute_grade


class QuizApiTests(unittest.TestCase):
    """End-to-end tests covering questions, submissions, scoring, and results."""

    def setUp(self) -> None:
        self._temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._temp_dir.name) / "test_quiz.db"
        self.app = create_app(db_path=self.db_path)
        self.client_cm = TestClient(self.app)
        self.client = self.client_cm.__enter__()

    def tearDown(self) -> None:
        self.client_cm.__exit__(None, None, None)
        self._temp_dir.cleanup()

    def _create_sample_questions(self) -> list[dict]:
        samples = [
            {
                "question": "Which keyword defines a function in Python?",
                "options": ["func", "def", "lambda", "fn"],
                "correct_index": 1,
                "category": "Python",
                "difficulty": "easy",
                "points": 2,
                "explanation": "`def` starts a function definition in Python.",
            },
            {
                "question": "Which library does FastAPI use for data validation?",
                "options": ["Marshmallow", "Cerberus", "Pydantic", "Attr"],
                "correct_index": 2,
                "category": "FastAPI",
                "difficulty": "medium",
                "points": 3,
                "explanation": "FastAPI relies on Pydantic models for request/response validation.",
            },
            {
                "question": "What HTTP status code indicates a newly created resource?",
                "options": ["200", "201", "204"],
                "correct_index": 1,
                "category": "HTTP",
                "difficulty": "easy",
                "points": 5,
            },
        ]
        created = []
        for payload in samples:
            resp = self.client.post("/questions", json=payload)
            self.assertEqual(resp.status_code, 201, resp.text)
            created.append(resp.json())
        return created

    def test_health_check(self) -> None:
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"status": "ok"})

    def test_create_and_display_questions_hides_answers(self) -> None:
        created = self._create_sample_questions()
        self.assertEqual(len(created), 3)
        self.assertEqual(created[0]["correct_index"], 1)
        self.assertEqual(created[0]["options"][1], {"index": 1, "text": "def"})

        list_resp = self.client.get("/questions")
        self.assertEqual(list_resp.status_code, 200)
        items = list_resp.json()
        self.assertEqual(len(items), 3)
        for item in items:
            self.assertNotIn("correct_index", item)
            self.assertNotIn("explanation", item)

        filtered_resp = self.client.get("/questions", params={"category": "python", "difficulty": "easy"})
        self.assertEqual(filtered_resp.status_code, 200)
        filtered = filtered_resp.json()
        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]["id"], created[0]["id"])

        single_resp = self.client.get(f"/questions/{created[1]['id']}")
        self.assertEqual(single_resp.status_code, 200)
        single = single_resp.json()
        self.assertEqual(single["question"], created[1]["question"])
        self.assertNotIn("correct_index", single)

        missing_resp = self.client.get("/questions/9999")
        self.assertEqual(missing_resp.status_code, 404)

    def test_question_validation_errors(self) -> None:
        invalid_payloads = [
            # Fewer than 2 options
            {"question": "Only one option?", "options": ["Yes"], "correct_index": 0},
            # Duplicate options (case-insensitive)
            {"question": "Duplicate options?", "options": ["Paris", "paris"], "correct_index": 0},
            # Blank option
            {"question": "Blank option?", "options": ["Valid", "   "], "correct_index": 0},
            # correct_index out of bounds
            {"question": "Out of bounds?", "options": ["A", "B"], "correct_index": 2},
            # Blank question
            {"question": "   ", "options": ["A", "B"], "correct_index": 0},
        ]
        for payload in invalid_payloads:
            resp = self.client.post("/questions", json=payload)
            self.assertEqual(resp.status_code, 422, f"Expected 422 for {payload}, got {resp.text}")

    def test_delete_question(self) -> None:
        created = self._create_sample_questions()
        target_id = created[0]["id"]

        del_resp = self.client.delete(f"/questions/{target_id}")
        self.assertEqual(del_resp.status_code, 204)

        get_resp = self.client.get(f"/questions/{target_id}")
        self.assertEqual(get_resp.status_code, 404)

        del_again = self.client.delete(f"/questions/{target_id}")
        self.assertEqual(del_again.status_code, 404)

    def test_submit_answers_calculate_scores_and_display_results(self) -> None:
        created = self._create_sample_questions()
        q1, q2, q3 = created[0]["id"], created[1]["id"], created[2]["id"]

        # Partial score: q1 correct (2 pts), q2 wrong (0/3 pts), q3 correct (5 pts) => 7/10 = 70.0%, grade C, passed=True
        sub_resp = self.client.post(
            "/submissions",
            json={
                "participant_name": "Alice",
                "answers": [
                    {"question_id": q1, "selected_index": 1},
                    {"question_id": q2, "selected_index": 0},
                    {"question_id": q3, "selected_index": 1},
                ],
            },
        )
        self.assertEqual(sub_resp.status_code, 201, sub_resp.text)
        result = sub_resp.json()
        self.assertEqual(result["participant_name"], "Alice")
        self.assertEqual(result["total_questions"], 3)
        self.assertEqual(result["correct_count"], 2)
        self.assertEqual(result["incorrect_count"], 1)
        self.assertEqual(result["earned_points"], 7)
        self.assertEqual(result["total_points"], 10)
        self.assertEqual(result["percentage"], 70.0)
        self.assertEqual(result["grade"], "C")
        self.assertTrue(result["passed"])
        self.assertEqual(len(result["breakdown"]), 3)
        self.assertFalse(result["breakdown"][1]["is_correct"])
        self.assertEqual(result["breakdown"][1]["selected_option"], "Marshmallow")
        self.assertEqual(result["breakdown"][1]["correct_option"], "Pydantic")

        # Second submission: Bob gets 100% on q1 & q2 (5/5 pts) => A, passed=True
        bob_resp = self.client.post(
            "/submissions",
            json={
                "participant_name": "Bob",
                "answers": [
                    {"question_id": q1, "selected_index": 1},
                    {"question_id": q2, "selected_index": 2},
                ],
            },
        )
        self.assertEqual(bob_resp.status_code, 201, bob_resp.text)
        bob_result = bob_resp.json()
        self.assertEqual(bob_result["percentage"], 100.0)
        self.assertEqual(bob_result["grade"], "A")
        self.assertTrue(bob_result["passed"])

        # List all results (most recent first)
        all_results_resp = self.client.get("/results")
        self.assertEqual(all_results_resp.status_code, 200)
        all_results = all_results_resp.json()
        self.assertEqual(len(all_results), 2)
        self.assertEqual(all_results[0]["participant_name"], "Bob")
        self.assertEqual(all_results[1]["participant_name"], "Alice")
        self.assertNotIn("breakdown", all_results[0])

        # Filter results by participant_name
        alice_list_resp = self.client.get("/results", params={"participant_name": "alice"})
        self.assertEqual(alice_list_resp.status_code, 200)
        self.assertEqual(len(alice_list_resp.json()), 1)
        self.assertEqual(alice_list_resp.json()[0]["submission_id"], result["submission_id"])

        # Retrieve detailed result
        detail_resp = self.client.get(f"/results/{result['submission_id']}")
        self.assertEqual(detail_resp.status_code, 200)
        self.assertEqual(detail_resp.json(), result)

        # Missing result returns 404
        missing_result = self.client.get("/results/9999")
        self.assertEqual(missing_result.status_code, 404)

    def test_submission_validation_and_error_handling(self) -> None:
        created = self._create_sample_questions()
        q1 = created[0]["id"]

        # Empty answers list
        empty_resp = self.client.post("/submissions", json={"participant_name": "Eve", "answers": []})
        self.assertEqual(empty_resp.status_code, 422)

        # Duplicate question_id in same submission
        dup_resp = self.client.post(
            "/submissions",
            json={
                "participant_name": "Eve",
                "answers": [
                    {"question_id": q1, "selected_index": 0},
                    {"question_id": q1, "selected_index": 1},
                ],
            },
        )
        self.assertEqual(dup_resp.status_code, 422)

        # Nonexistent question_id
        missing_q_resp = self.client.post(
            "/submissions",
            json={
                "participant_name": "Eve",
                "answers": [{"question_id": 9999, "selected_index": 0}],
            },
        )
        self.assertEqual(missing_q_resp.status_code, 404)

        # Out-of-range selected_index for question
        bad_idx_resp = self.client.post(
            "/submissions",
            json={
                "participant_name": "Eve",
                "answers": [{"question_id": q1, "selected_index": 10}],
            },
        )
        self.assertEqual(bad_idx_resp.status_code, 422)

    def test_grade_boundaries_failing_submission_and_openapi(self) -> None:
        self.assertEqual(compute_grade(90.0), "A")
        self.assertEqual(compute_grade(89.99), "B")
        self.assertEqual(compute_grade(80.0), "B")
        self.assertEqual(compute_grade(70.0), "C")
        self.assertEqual(compute_grade(60.0), "D")
        self.assertEqual(compute_grade(59.99), "F")
        self.assertEqual(compute_grade(0.0), "F")

        created = self._create_sample_questions()
        q1 = created[0]["id"]

        fail_resp = self.client.post(
            "/submissions",
            json={
                "participant_name": "Charlie",
                "answers": [{"question_id": q1, "selected_index": 0}],
            },
        )
        self.assertEqual(fail_resp.status_code, 201)
        fail_data = fail_resp.json()
        self.assertEqual(fail_data["percentage"], 0.0)
        self.assertEqual(fail_data["grade"], "F")
        self.assertFalse(fail_data["passed"])

        paged_questions = self.client.get("/questions", params={"limit": 2, "offset": 1})
        self.assertEqual(paged_questions.status_code, 200)
        self.assertEqual(len(paged_questions.json()), 2)
        self.assertEqual(paged_questions.json()[0]["id"], created[1]["id"])

        openapi_resp = self.client.get("/openapi.json")
        self.assertEqual(openapi_resp.status_code, 200)
        paths = openapi_resp.json()["paths"]
        for expected_path in ("/questions", "/questions/{question_id}", "/submissions", "/results", "/results/{submission_id}"):
            self.assertIn(expected_path, paths)


if __name__ == "__main__":
    unittest.main()
