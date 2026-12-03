"""Import, edit and export dataset rows, with type checks."""
import csv, io, zipfile
from datetime import date, timedelta
from . import db

APP_DEFAULTS = {  # ExamSync's own settings (design proposals, editable in the Policy table)
    "base_gap_days": "0", "credit_gap_weight": "0.5", "max_gap_days": "3",
    "default_credits": "3", "notice_lead_days": "10",
}
LINKS = {"exam_id": "subjects", "student_id": "students", "room_id": "rooms", "slot_id": "slots", "person_id": "personnel"}
FLAGS = {"requires_ground_floor", "accessible", "available", "is_exam_day"}


def clean(table, raw):
    """Convert one incoming row to the right types or raise ValueError."""
    out = {}
    for name, kind in db.columns(table):
        value = str(raw.get(name, "") if raw.get(name) is not None else "").strip()
        if kind == "s":
            out[name] = value
        elif value == "" and kind == "n":
            out[name] = None
        else:
            try:
                number = float(value)
            except ValueError:
                raise ValueError(f"{table}.{name} must be a whole number (got '{value}')")
            if number != int(number) or number < 0:
                raise ValueError(f"{table}.{name} must be a non-negative whole number (got '{value}')")
            out[name] = int(number)
        if name in FLAGS and out[name] not in (0, 1):
            raise ValueError(f"{table}.{name} must be 0 or 1")
        if name == "date" or name.endswith("_date"):
            date.fromisoformat(out[name])
    for key in db.TABLES[table][1]:
        if out[key] in ("", None):
            raise ValueError(f"{table}.{key} is required")
    return out


def check_links(con, inst, table, row):
    for column, target in LINKS.items():
        if column in row and target != table and row[column]:
            found = con.execute(f"SELECT 1 FROM {target} WHERE inst=? AND {column}=?", (inst, row[column])).fetchone()
            if not found:
                raise ValueError(f"{column} '{row[column]}' does not exist in {target}")


def insert(con, inst, table, row):
    names = [n for n, _ in db.columns(table)]
    cols = ",".join(f'"{n}"' for n in names)
    marks = ",".join("?" * (len(names) + 1))
    con.execute(f"INSERT INTO {table}(inst,{cols}) VALUES ({marks})", [inst] + [row[n] for n in names])


def import_csv(con, inst, table, text):
    """Replace one table with the contents of a CSV. Returns the row count."""
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    have = {(h or "").strip().lower() for h in reader.fieldnames or []}
    missing = [n for n, t in db.columns(table) if t != "n" and n not in have]
    if missing:
        raise ValueError(f"{table}.csv is missing columns: {', '.join(missing)}")
    parsed = [clean(table, {(k or "").strip().lower(): v for k, v in r.items()}) for r in reader]
    con.execute(f"DELETE FROM {table} WHERE inst=?", (inst,))
    for row in parsed:
        insert(con, inst, table, row)
    return len(parsed)


def import_files(con, inst, files):
    """files = {filename: text}. Unknown files are ignored."""
    done = {}
    for table in db.TABLES:
        if f"{table}.csv" in files:
            done[table] = import_csv(con, inst, table, files[f"{table}.csv"])
    for key, value in APP_DEFAULTS.items():
        con.execute("INSERT INTO policy(inst,parameter,value) VALUES (?,?,?) ON CONFLICT DO NOTHING", (inst, key, value))
    return done


def read_zip(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        if sum(i.file_size for i in z.infolist()) > 30_000_000:
            raise ValueError("ZIP is too large")
        return {n.split("/")[-1]: z.read(n).decode("utf-8-sig") for n in z.namelist() if n.endswith(".csv")}


def export_csv(header, records):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(header)
    for record in records:
        # prefix formula-like text so spreadsheets do not execute it
        writer.writerow([("'" + v) if isinstance(v, str) and v[:1] in "=+-@" else v for v in (record.get(h) for h in header)])
    return out.getvalue()


def sync_availability(con, inst):
    """Rebuild the personnel availability matrix from the unavailability periods."""
    slots = db.rows(con, "slots", inst)
    off = db.rows(con, "personnel_unavailability", inst)
    con.execute("DELETE FROM personnel_availability WHERE inst=?", (inst,))
    for person in db.rows(con, "personnel", inst):
        for s in slots:
            part = "morning" if s["start_time"] < "12:00" else "afternoon"
            busy = any(u["person_id"] == person["person_id"] and u["start_date"] <= s["date"] <= u["end_date"]
                       and u["scope"] in ("full_day", part) for u in off)
            insert(con, inst, "personnel_availability",
                   {"person_id": person["person_id"], "slot_id": s["slot_id"], "available": int(not busy)})


def rebuild_window(con, inst, start, days):
    """New exam window: regenerate days, slots and both availability matrices.
    Weekends and listed holidays are excluded. Rooms start as available."""
    first = date.fromisoformat(start)
    if not 1 <= days <= 60:
        raise ValueError("Window must be 1-60 days")
    old = db.rows(con, "slots", inst)
    times = sorted({(s["start_time"], s["end_time"]) for s in old}) or [("09:00", "12:00"), ("14:00", "17:00")]
    holidays = {h["date"] for h in db.rows(con, "holidays", inst)}
    for table in ("exam_days", "slots", "room_availability"):
        con.execute(f"DELETE FROM {table} WHERE inst=?", (inst,))
    number = 0
    for offset in range(days):
        day = first + timedelta(offset)
        open_day = day.weekday() < 5 and day.isoformat() not in holidays
        insert(con, inst, "exam_days", {"date": day.isoformat(), "is_exam_day": int(open_day)})
        for begin, end in times if open_day else []:
            number += 1
            sid = f"T{number:02d}"
            insert(con, inst, "slots", {"slot_id": sid, "date": day.isoformat(), "start_time": begin, "end_time": end})
            for room in db.rows(con, "rooms", inst):
                insert(con, inst, "room_availability", {"room_id": room["room_id"], "slot_id": sid, "available": 1})
    for key, value in (("exam_start_date", start), ("exam_calendar_days", str(days))):
        con.execute("INSERT INTO policy(inst,parameter,value) VALUES (?,?,?) "
                    "ON CONFLICT(inst,parameter) DO UPDATE SET value=excluded.value", (inst, key, value))
    sync_availability(con, inst)
