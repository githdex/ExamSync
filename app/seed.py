"""First-run setup: loads the judges' dataset and adds clearly labelled sample content."""
import os, secrets
from datetime import date
from werkzeug.security import generate_password_hash
from . import data, db

SAMPLES = [
    ("CSE101", "Unit 1", "SAMPLE syllabus CSE101", "Sample placeholder syllabus for CSE101. Unit 1 covers problem solving and algorithms. Unit 2 covers arrays, functions and recursion. Unit 3 covers searching and sorting."),
    ("CSE101", "Unit 3", "SAMPLE notes CSE101 sorting", "Sample revision notes. Merge sort divides a list and merges sorted halves in n log n time. Binary search needs a sorted list."),
    ("ME101", "Unit 1", "SAMPLE syllabus ME101", "Sample placeholder syllabus for ME101. Unit 1 covers statics and free body diagrams. Unit 2 covers friction and trusses."),
]


def load_dataset(con, inst):
    folder = db.ROOT / "data" / "dataset"
    data.import_files(con, inst, {f.name: f.read_text(encoding="utf-8-sig") for f in folder.glob("*.csv")})
    con.execute("DELETE FROM schedules WHERE inst=?", (inst,))


def add_content(con, inst):
    for table in ("notices", "resources"):
        con.execute(f"DELETE FROM {table} WHERE inst=?", (inst,))
    readme = db.ROOT / "data" / "dataset" / "README.txt"
    items = list(SAMPLES) + [("", "Policy", "Examination rules (dataset README)", readme.read_text(encoding="utf-8-sig"))]
    for number, (exam, unit, title, text) in enumerate(items, 1):
        data.insert(con, inst, "resources", {"resource_id": f"D{number}", "exam_id": exam, "unit": unit, "title": title, "content": text, "uploaded_by": "admin"})
    today = date.today().isoformat()
    data.insert(con, inst, "notices", {"notice_id": "N1", "title": "SAMPLE: Welcome to ExamSync", "body": "Your exam dates, seats and study resources appear here once the schedule is published.", "category": "General", "audience": "all", "publish_date": today})


def add_accounts(con, inst, password):
    hashed = generate_password_hash(password)
    people = [("admin", "admin")] + [(s["student_id"], "student") for s in db.rows(con, "students", inst)] \
        + [(p["person_id"], "faculty") for p in db.rows(con, "personnel", inst)]
    for reg, role in people:
        con.execute("INSERT INTO users(inst,reg_id,role,password) VALUES (?,?,?,?) ON CONFLICT DO NOTHING", (inst, reg, role, hashed))


def first_run():
    con = db.connect()
    with con:
        db.init(con)
        if not con.execute("SELECT 1 FROM institutions").fetchone():
            inst = con.execute("INSERT INTO institutions(code,name,join_code) VALUES (?,?,?) RETURNING id",
                               ("DEMO", "Demo Institute of Technology", secrets.token_hex(4))).fetchone()[0]
            load_dataset(con, inst)
            add_content(con, inst)
            add_accounts(con, inst, os.environ.get("DEMO_PASSWORD", "exam@123"))
    con.close()
