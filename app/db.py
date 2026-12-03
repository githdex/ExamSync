"""Storage: SQLite by default, PostgreSQL when DATABASE_URL is set. Every dataset table is described once in TABLES; the database,
the admin editor, CSV import and CSV export are all generated from it."""
import json, os, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("EXAMSYNC_DB", ROOT / "data" / "examsync.db"))

# table -> (columns "name:type", key columns). Types: s=text, i=integer, n=optional integer
TABLES = {
    "departments": ("department:s student_count:i", ["department"]),
    "cohorts": ("department:s semester:i student_count:i", ["department", "semester"]),
    "students": ("student_id:s department:s semester:i requires_ground_floor:i", ["student_id"]),
    "subjects": ("exam_id:s department:s semester:i subject_name:s duration_minutes:i credits:n", ["exam_id"]),
    "registrations": ("student_id:s exam_id:s", ["student_id", "exam_id"]),
    "rooms": ("room_id:s building:s floor:i exam_capacity:i rows:i columns:i accessible:i room_type:s required_tas:i", ["room_id"]),
    "seats": ("room_id:s seat_id:s row:i column:i", ["room_id", "seat_id"]),
    "exam_days": ("date:s is_exam_day:i", ["date"]),
    "slots": ("slot_id:s date:s start_time:s end_time:s", ["slot_id"]),
    "personnel": ("person_id:s designation:s department:s requires_ground_floor:i regular_quota:n reserve_quota:n", ["person_id"]),
    "personnel_availability": ("person_id:s slot_id:s available:i", ["person_id", "slot_id"]),
    "personnel_unavailability": ("person_id:s start_date:s end_date:s scope:s", ["person_id", "start_date", "end_date", "scope"]),
    "room_availability": ("room_id:s slot_id:s available:i", ["room_id", "slot_id"]),
    "policy": ("parameter:s value:s", ["parameter"]),
    "holidays": ("date:s title:s", ["date"]),
    "notices": ("notice_id:s title:s body:s category:s audience:s publish_date:s", ["notice_id"]),
    "resources": ("resource_id:s exam_id:s unit:s title:s content:s uploaded_by:s", ["resource_id"]),
    "incidents": ("request_id:s person_id:s slot_id:s note:s status:s", ["request_id"]),
}
SQLTYPE = {"s": "TEXT NOT NULL DEFAULT ''", "i": "INTEGER NOT NULL DEFAULT 0", "n": "INTEGER"}


def columns(table):
    return [tuple(c.split(":")) for c in TABLES[table][0].split()]


def database_url():
    url = os.environ.get("DATABASE_URL", "").strip()
    return url if url.startswith(("postgresql://", "postgres://")) else ""


def integrity_errors():
    if database_url():
        import psycopg
        return psycopg.IntegrityError
    return sqlite3.IntegrityError


def connect():
    if database_url():
        from .pg import Connection
        return Connection(database_url())
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    return con


def init(con):
    postgres = bool(database_url())
    serial = "SERIAL PRIMARY KEY" if postgres else "INTEGER PRIMARY KEY"
    hidden = "rowid SERIAL, " if postgres else ""   # SQLite has rowid built in
    for table, (_, key) in TABLES.items():
        cols = ", ".join(f'"{n}" {SQLTYPE[t]}' for n, t in columns(table))
        keys = ", ".join(f'"{k}"' for k in key)
        con.execute(f'CREATE TABLE IF NOT EXISTS {table} ({hidden}inst INTEGER NOT NULL, {cols}, UNIQUE(inst, {keys}))')
    for definition in (
            f"institutions(id {serial}, code TEXT UNIQUE, name TEXT, join_code TEXT)",
            f"users(id {serial}, inst INTEGER, reg_id TEXT, role TEXT, password TEXT, UNIQUE(inst, reg_id))",
            f"schedules(id {serial}, inst INTEGER, status TEXT, created TEXT, data TEXT)",
            f"audit(id {serial}, inst INTEGER, at TEXT DEFAULT CURRENT_TIMESTAMP, who TEXT, action TEXT, detail TEXT)"):
        con.execute(f"CREATE TABLE IF NOT EXISTS {definition}")


def rows(con, table, inst):
    cols = ", ".join(f'"{n}"' for n, _ in columns(table))
    return [dict(r) for r in con.execute(f"SELECT rowid AS _id, {cols} FROM {table} WHERE inst=? ORDER BY rowid", (inst,))]


def load_all(con, inst):
    """Everything the solver and validator need, as plain lists of dicts."""
    return {t: rows(con, t, inst) for t in TABLES}


def latest_schedule(con, inst, status=None):
    sql, args = "SELECT * FROM schedules WHERE inst=?", [inst]
    if status:
        sql, args = sql + " AND status=?", args + [status]
    row = con.execute(sql + " ORDER BY id DESC LIMIT 1", args).fetchone()
    return None if row is None else {**dict(row), "data": json.loads(row["data"])}


def log(con, inst, who, action, detail=""):
    con.execute("INSERT INTO audit(inst, who, action, detail) VALUES (?,?,?,?)", (inst, who, action, detail))
