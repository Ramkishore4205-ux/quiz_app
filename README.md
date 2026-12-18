# Quiz Application API

A REST API built with **Python**, **FastAPI**, and **Pydantic** (persisted with SQLite) for managing multiple-choice quizzes.

## Features

- **Create multiple-choice questions**: `POST /questions` (supports 2–6 unique choices, category, difficulty, points, and optional explanation).
- **Display questions**: `GET /questions` and `GET /questions/{question_id}` (supports filtering by `category`/`difficulty` and omits `correct_index` so quiz takers cannot see answers).
- **Submit answers & calculate scores**: `POST /submissions` evaluates each answer, computes points, percentage, letter grade, and pass/fail status, and stores the attempt.
- **Display results**: `GET /results` for result summaries and `GET /results/{submission_id}` for the full per-question breakdown.

## Run Locally

```powershell
cd e:\python__1\quiz_api
& "C:\Users\Harihara Sudhan N\AppData\Local\Programs\Python\Python313\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs`.

## Run Tests

```powershell
cd e:\python__1\quiz_api
& "C:\Users\Harihara Sudhan N\AppData\Local\Programs\Python\Python313\python.exe" -m unittest discover -s tests -v
```
