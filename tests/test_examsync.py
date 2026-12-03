import copy, os, sys, tempfile
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["EXAMSYNC_DB"] = str(Path(tempfile.mkdtemp()) / "test.db")
os.environ.pop("GEMINI_API_KEY", None)
# tests never touch your real database; set TEST_DATABASE_URL to an EMPTY Postgres database to test there
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "")

from app import db
from app.web import create_app
from solver import recovery
from solver.engine import generate
from solver.validator import validate

H = {"X-ExamSync": "1"}


@pytest.fixture(scope="module")
def app():
    return create_app()


@pytest.fixture(scope="module")
def dataset(app):
    con = db.connect()
    yield db.load_all(con, 1)
    con.close()


@pytest.fixture(scope="module")
def schedule(dataset):
    return generate(dataset)


def client(app, who):
    c = app.test_client()
    assert c.post("/api/login", json={"code": "DEMO", "reg_id": who, "password": "exam@123"}, headers=H).status_code == 200
    return c


def test_judges_dataset_is_solved_and_valid(dataset, schedule):
    assert validate(dataset, schedule)["valid"]
    assert len(schedule["seating"]) == len(dataset["registrations"]) == 3016


@pytest.mark.parametrize("damage", ["clash", "seat", "faculty", "missing"])
def test_validator_catches_damage(dataset, schedule, damage):
    bad = copy.deepcopy(schedule)
    if damage == "clash":
        student = bad["seating"][0]["student_id"]
        a, b = [x for x in bad["seating"] if x["student_id"] == student][:2]
        bad["timetable"][b["exam_id"]] = b["slot_id"] = a["slot_id"]
    elif damage == "seat":
        a = bad["seating"][0]
        bad["seating"][1].update(slot_id=a["slot_id"], room_id=a["room_id"], seat_id=a["seat_id"])
    elif damage == "faculty":
        bad["duties"].remove(next(d for d in bad["duties"] if d["role"] == "faculty"))
    else:
        bad["seating"].pop()
    assert not validate(dataset, bad)["valid"]


@pytest.mark.parametrize("role", ["faculty", "reserve", "ta"])
def test_pulse_replaces_staff_without_breaking_rules(dataset, schedule, role):
    duty = next(d for d in schedule["duties"] if d["role"] == role)
    changed, options = recovery.person_unavailable(dataset, schedule, duty["person_id"], duty["slot_id"])
    assert options and validate(changed, options[0]["schedule"])["valid"]


def test_permissions_and_flow(app):
    student, admin = client(app, "CSE1-001"), client(app, "admin")
    assert student.get("/api/tables/students").status_code == 403
    assert app.test_client().get("/api/portal").status_code == 401
    assert admin.post("/api/generate", json={}).status_code == 403          # missing header
    assert admin.post("/api/generate", json={}, headers=H).status_code == 200
    assert student.get("/api/portal").json["items"] == []                   # draft is private
    assert admin.post("/api/publish", json={"announce_now": True}, headers=H).status_code == 200
    assert 4 <= len(student.get("/api/portal").json["items"]) <= 6
    assert student.get("/api/document/D3").status_code == 404               # another course
    reply = student.post("/api/ask", json={"question": "When are my exams?"}, headers=H).json
    assert reply["mode"] == "local records"
    for name in ("exam_schedule", "daywise_course_timetable", "seating_plan", "duty_roster", "validation_report"):
        assert admin.get(f"/api/output/{name}").status_code == 200
    duty = next(d for d in admin.get("/api/schedule").json["duties"] if d["role"] == "faculty")
    found = admin.post("/api/pulse/propose", json={"kind": "person", "id": duty["person_id"], "slot": duty["slot_id"]}, headers=H).json
    assert admin.post("/api/pulse/approve", json={"token": found["options"][0]["token"]}, headers=H).status_code == 200
    assert admin.get("/api/dashboard").json["schedule"]["report"]["valid"]


def test_admin_edits_and_college_isolation(app):
    admin = client(app, "admin")
    row = admin.get("/api/tables/subjects?q=CSE101").json["rows"][0]
    assert admin.put(f"/api/tables/subjects/{row['_id']}", json={**row, "credits": 4}, headers=H).status_code == 200
    assert admin.post("/api/tables/registrations", json={"student_id": "nobody", "exam_id": "CSE101"}, headers=H).status_code == 400
    other = app.test_client()
    other.post("/api/institutions", json={"code": "ABC", "name": "Another", "password": "password1"}, headers=H)
    other.post("/api/login", json={"code": "ABC", "reg_id": "admin", "password": "password1"}, headers=H)
    assert other.get("/api/tables/students").json["total"] == 0
    assert other.delete(f"/api/tables/subjects/{row['_id']}", headers=H).status_code == 404


def test_synthetic_data_analytics_and_lookup(app):
    admin, student = client(app, "admin"), client(app, "CSE1-001")
    assert student.get("/api/lookup?id=CSE1-002").status_code == 403
    assert admin.post("/api/demo-data", json={}, headers=H).json["added"]["resources"] == 161
    assert admin.post("/api/demo-data", json={}, headers=H).json["added"] == {}
    assert admin.post("/api/generate", json={}, headers=H).status_code == 200
    assert admin.post("/api/publish", json={}, headers=H).status_code == 200
    assert admin.get("/api/analytics").json["sessions"] == 88
    assert admin.get("/api/lookup?id=cse1-001").json["items"]
    assert student.get("/api/calendar").json["holidays"]
