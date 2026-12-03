# ExamSync: Adaptive Examination Intelligence

Runs on Python 3.10+ with SQLite. No paid service and no build step.

## Run it
```bash
pip install -r requirements.txt
python run.py                 # open http://127.0.0.1:5000
python -m pytest -q           # tests
```
The first start loads the judges' V4 dataset from `data/dataset/`.

| Demo login (institution `DEMO`) | Role |
|---|---|
| admin | exam office |
| F013 | faculty |
| CSE1-001 | student |

Password: `exam@123` (every dataset student and staff ID has a demo account). Change this before any real deployment.

PostgreSQL: see `POSTGRES.md`.

## Five-minute demo
0. admin → Overview → **Fill missing data** adds labelled synthetic credits, syllabi, holidays and notices. Also show Analytics, Calendar, Hall tickets and the light/dark switch.
1. admin → Overview → **Generate schedule**; show the 13 independent checks.
2. **Publish** (choose OK to show the notice immediately).
3. Schedule → open a room to show the mixed-department seating grid.
4. PULSE → mark an invigilator unavailable → approve a fix.
5. Data → edit a subject's credits → regenerate.
6. Sign in as CSE1-001: personal exams, seats, preparation gaps.
7. Assistant → "When are my exams?" and "What are the sick room rules?"

## Files
| Path | What it does |
|---|---|
| `app/db.py` | table definitions (one place) |
| `app/data.py` | CSV/ZIP import, validation, export, exam-window rebuild |
| `app/routes.py` | all API endpoints and permissions |
| `app/web.py`, `app/seed.py` | app setup, first-run data |
| `solver/engine.py` | timetable → rooms → seats → staff |
| `solver/validator.py` | independent rule checker |
| `solver/recovery.py` | PULSE minimal-change recovery |
| `ai/assistant.py` | stateless document search, optional Gemini |
| `static/` | animated UI (plain HTML, CSS, JS; works offline) |
| `tests/` | solver, validator, PULSE, permission and isolation tests |

## How scheduling works
The dataset needs no model training: it is the solver's input.
1. **Timetable:** greedy placement plus local search; no student clashes; spacing penalty `credits × shortfall`, target gap `min(max_gap, base + weight × credits)` in free calendar days.
2. **Rooms:** the number of room sessions is chosen so faculty regular quotas add up exactly.
3. **Seats:** ground-floor needs, at least two departments per room, no same-department neighbours.
4. **Staff:** max-flow assignment for exact faculty and reserve quotas and balanced TA load.
Nothing is saved unless the validator passes. Otherwise the reason is reported.

## Optional Gemini answers
Copy `.env.example` to `.env`, set `GEMINI_API_KEY` and `GEMINI_MODEL`. Without them the assistant returns the closest passage with its source. Retrieved documents are sent to Google when enabled; personal schedule questions are answered locally. The live Gemini call has **not** been tested here.

## Limits and assumptions
- The dataset has **no credits**; `default_credits` (3) applies until you enter them in Data → subjects.
- The UI uses a local copy of Bootstrap 5.3.2 (Bootswatch build, MIT) in `static/vendor/`.
- Resources and the welcome notice are marked SAMPLE; replace them.
- PULSE room relocation needs a free suitable room in that slot. If none exists it says so; mark the room unavailable and regenerate.
- Pending PULSE proposals are held in memory and expire on restart.
- Ground-floor requirement is the only accommodation in the dataset.
- Search is keyword (BM25), not semantic embeddings. PDF upload needs `pypdf` and has not been tested here.
- `python run.py` is a development server; use HTTPS and a production server for deployment, and add login rate limiting.
