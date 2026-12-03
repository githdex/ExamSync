"""All JSON endpoints, grouped: accounts, admin data, scheduling, PULSE, portals, AI."""
import io, json, secrets, zipfile
from collections import Counter
from datetime import date, datetime, timedelta
from flask import Blueprint, Response, g, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash
from ai import assistant
from solver import recovery
from solver.common import Problem, day_gap
from solver.engine import Infeasible, generate
from solver.validator import validate
from . import data, db, seed
from .web import ApiError, require

api = Blueprint("api", __name__)
PROPOSALS = {}   # token -> pending PULSE proposal (kept in memory until approved)


def body():
    return request.get_json(silent=True) or {}


def new_id(prefix):
    return prefix + secrets.token_hex(3).upper()


# ------------------------------------------------------------ accounts
def me_payload(user):
    inst = g.con.execute("SELECT * FROM institutions WHERE id=?", (user["inst"],)).fetchone()
    out = {"reg_id": user["reg_id"], "role": user["role"], "institution": inst["name"], "code": inst["code"]}
    if user["role"] == "admin":
        out["join_code"] = inst["join_code"]
    return out


def find_institution(code):
    inst = g.con.execute("SELECT * FROM institutions WHERE code=?", (str(code).strip().upper(),)).fetchone()
    if not inst:
        raise ApiError("Unknown institution code.")
    return inst


@api.post("/login")
def login():
    b = body()
    inst = find_institution(b.get("code", ""))
    user = g.con.execute("SELECT * FROM users WHERE inst=? AND reg_id=?", (inst["id"], str(b.get("reg_id", "")).strip())).fetchone()
    if not user or not check_password_hash(user["password"], str(b.get("password", ""))):
        raise ApiError("Wrong registration ID or password.", 401)
    session.clear()
    session["uid"] = user["id"]
    return jsonify(me_payload(dict(user)))


@api.post("/register")
def register():
    """Students and staff already in the dataset activate an account with the college join code."""
    b = body()
    inst = find_institution(b.get("code", ""))
    reg, password = str(b.get("reg_id", "")).strip(), str(b.get("password", ""))
    if not secrets.compare_digest(str(b.get("join_code", "")).encode(), inst["join_code"].encode()):
        raise ApiError("Wrong join code. Ask your exam office.", 403)
    if len(password) < 8:
        raise ApiError("Password needs at least 8 characters.")
    role = None
    for table, column, kind in (("students", "student_id", "student"), ("personnel", "person_id", "faculty")):
        if g.con.execute(f"SELECT 1 FROM {table} WHERE inst=? AND {column}=?", (inst["id"], reg)).fetchone():
            role = kind
    if not role:
        raise ApiError("That ID is not in the college records.")
    if g.con.execute("SELECT 1 FROM users WHERE inst=? AND reg_id=?", (inst["id"], reg)).fetchone():
        raise ApiError("An account already exists for that ID.", 409)
    g.con.execute("INSERT INTO users(inst,reg_id,role,password) VALUES (?,?,?,?)", (inst["id"], reg, role, generate_password_hash(password)))
    return jsonify(ok=True)


@api.post("/institutions")
def new_institution():
    b = body()
    code, name, password = str(b.get("code", "")).strip().upper(), str(b.get("name", "")).strip(), str(b.get("password", ""))
    if not (code.isalnum() and name and len(password) >= 8):
        raise ApiError("Give a short code, a name and a password of 8+ characters.")
    if g.con.execute("SELECT 1 FROM institutions WHERE code=?", (code,)).fetchone():
        raise ApiError("That code is taken.", 409)
    inst = g.con.execute("INSERT INTO institutions(code,name,join_code) VALUES (?,?,?) RETURNING id", (code, name, secrets.token_hex(4))).fetchone()[0]
    data.import_files(g.con, inst, {})
    g.con.execute("INSERT INTO users(inst,reg_id,role,password) VALUES (?,?,?,?)", (inst, "admin", "admin", generate_password_hash(password)))
    return jsonify(ok=True)


@api.post("/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@api.get("/me")
@require()
def me():
    return jsonify(me_payload(g.user))


# ------------------------------------------------------------ admin: dataset editor
def known(table):
    if table not in db.TABLES:
        raise ApiError("Unknown table.", 404)
    return table


@api.get("/tables")
@require("admin")
def tables():
    return jsonify([{"name": t, "columns": db.columns(t), "key": db.TABLES[t][1],
                     "count": g.con.execute(f"SELECT COUNT(*) FROM {t} WHERE inst=?", (g.inst,)).fetchone()[0]} for t in db.TABLES])


@api.get("/tables/<table>")
@require("admin")
def table_rows(table):
    items = db.rows(g.con, known(table), g.inst)
    query = request.args.get("q", "").lower()
    if query:
        items = [r for r in items if any(query in str(v).lower() for k, v in r.items() if k != "_id")]
    page = max(0, request.args.get("page", 0, type=int))
    return jsonify(total=len(items), rows=items[page * 25:page * 25 + 25])


def after_edit(table, row=None):
    if table == "personnel_unavailability":
        data.sync_availability(g.con, g.inst)
    db.log(g.con, g.inst, g.user["reg_id"], "data edit", f"{table} {json.dumps(row)[:200] if row else ''}")


@api.post("/tables/<table>")
@require("admin")
def add_row(table):
    row = data.clean(known(table), body())
    data.check_links(g.con, g.inst, table, row)
    data.insert(g.con, g.inst, table, row)
    after_edit(table, row)
    return jsonify(ok=True)


@api.put("/tables/<table>/<int:rowid>")
@require("admin")
def edit_row(table, rowid):
    row = data.clean(known(table), body())
    data.check_links(g.con, g.inst, table, row)
    sets = ",".join(f'"{n}"=?' for n in row)
    cur = g.con.execute(f"UPDATE {table} SET {sets} WHERE rowid=? AND inst=?", [*row.values(), rowid, g.inst])
    if not cur.rowcount:
        raise ApiError("Row not found.", 404)
    after_edit(table, row)
    return jsonify(ok=True)


@api.delete("/tables/<table>/<int:rowid>")
@require("admin")
def delete_row(table, rowid):
    cur = g.con.execute(f"DELETE FROM {known(table)} WHERE rowid=? AND inst=?", (rowid, g.inst))
    if not cur.rowcount:
        raise ApiError("Row not found.", 404)
    after_edit(table)
    return jsonify(ok=True)


@api.post("/import")
@require("admin")
def import_upload():
    upload = request.files.get("file")
    if not upload:
        raise ApiError("Choose a .zip or .csv file.")
    name = upload.filename.lower().split("/")[-1]
    try:
        files = data.read_zip(upload.read()) if name.endswith(".zip") else {name: upload.read().decode("utf-8-sig")}
    except (zipfile.BadZipFile, UnicodeDecodeError):
        raise ApiError("The file could not be read. Use UTF-8 CSV files.")
    done = data.import_files(g.con, g.inst, files)
    if not done:
        raise ApiError("No recognised CSV names. A single file must be named like students.csv.")
    db.log(g.con, g.inst, g.user["reg_id"], "import", json.dumps(done))
    return jsonify(imported=done)


@api.get("/export/<table>")
@require("admin")
def export_table(table):
    header = [n for n, _ in db.columns(known(table))]
    return csv_response(f"{table}.csv", data.export_csv(header, db.rows(g.con, table, g.inst)))


def csv_response(name, text):
    return Response(text, mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename={name}"})


@api.post("/reset")
@require("admin")
def reset():
    if g.con.execute("SELECT code FROM institutions WHERE id=?", (g.inst,)).fetchone()[0] != "DEMO":
        raise ApiError("Only the demo institution can be reset.")
    seed.load_dataset(g.con, g.inst)
    seed.add_content(g.con, g.inst)
    db.log(g.con, g.inst, g.user["reg_id"], "reset", "judges' dataset restored")
    return jsonify(ok=True)


@api.post("/window")
@require("admin")
def window():
    b = body()
    data.rebuild_window(g.con, g.inst, str(b.get("start", "")), int(b.get("days", 14)))
    db.log(g.con, g.inst, g.user["reg_id"], "exam window rebuilt", json.dumps(b))
    return jsonify(ok=True)


# ------------------------------------------------------------ scheduling
def current(status=None):
    found = db.latest_schedule(g.con, g.inst, status)
    if not found:
        raise ApiError("No schedule yet. Generate one first.", 404)
    return found


def store(schedule, status):
    if status == "published":
        g.con.execute("UPDATE schedules SET status='archived' WHERE inst=? AND status='published'", (g.inst,))
    g.con.execute("INSERT INTO schedules(inst,status,created,data) VALUES (?,?,?,?)",
                  (g.inst, status, datetime.now().isoformat(timespec="seconds"), json.dumps(schedule)))


@api.post("/generate")
@require("admin")
def make_schedule():
    try:
        schedule = generate(db.load_all(g.con, g.inst), seed=int(body().get("seed", 1)))
    except Infeasible as reason:
        raise ApiError(f"No valid schedule: {reason}", 422)
    store(schedule, "draft")
    db.log(g.con, g.inst, g.user["reg_id"], "generated", f"penalty {schedule['metrics']['penalty']}")
    return jsonify(metrics=schedule["metrics"])


@api.get("/dashboard")
@require("admin")
def dashboard():
    everything = db.load_all(g.con, g.inst)
    p = Problem(everything)
    out = {"counts": {"Students": len(p.students), "Courses": len(p.subjects), "Registrations": len(p.registrations),
                      "Rooms": len(p.rooms), "Staff": len(p.people), "Slots": len(p.slots)}, "schedule": None}
    found = db.latest_schedule(g.con, g.inst)
    if found:
        s = found["data"]
        load = Counter(x["slot_id"] for x in s["seating"])
        duty = Counter(d["person_id"] for d in s["duties"])
        out["schedule"] = {"id": found["id"], "status": found["status"], "created": found["created"], "metrics": s["metrics"],
                           "report": validate(everything, s),
                           "load": [{"slot": t, "date": v["date"], "students": load[t]} for t, v in p.slots.items()],
                           "duty_load": sorted(({"person": k, "n": n} for k, n in duty.items()), key=lambda x: x["person"])}
    out["incidents"] = [r for r in everything["incidents"] if r["status"] == "open"]
    out["audit"] = [dict(r) for r in g.con.execute("SELECT at,who,action,detail FROM audit WHERE inst=? ORDER BY id DESC LIMIT 8", (g.inst,))]
    return jsonify(out)


@api.get("/schedule")
@require("admin")
def schedule_view():
    found = current()
    p = Problem(db.load_all(g.con, g.inst))
    s = found["data"]
    per = Counter((x["slot_id"], x["exam_id"]) for x in s["seating"])
    slots = [{**v, "exams": [{"exam_id": e, "students": per[(t, e)], "department": p.subjects.get(e, {}).get("department", "")}
                             for e, st in sorted(s["timetable"].items()) if st == t],
              "rooms": sorted({x["room_id"] for x in s["seating"] if x["slot_id"] == t})} for t, v in p.slots.items()]
    return jsonify(status=found["status"], slots=slots, duties=s["duties"])


@api.get("/room")
@require("admin")
def room_view():
    found = current()
    slot, room = request.args.get("slot"), request.args.get("room")
    everything = db.load_all(g.con, g.inst)
    p = Problem(everything)
    seats = {x["seat_id"]: x for x in found["data"]["seating"] if x["slot_id"] == slot and x["room_id"] == room}
    if room not in p.rooms:
        raise ApiError("Unknown room.", 404)
    return jsonify(rows=p.rooms[room]["rows"], columns=p.rooms[room]["columns"],
                   seats=[{"row": rc[0], "column": rc[1], "seat_id": q,
                           **({"student": seats[q]["student_id"], "exam": seats[q]["exam_id"],
                               "department": p.students.get(seats[q]["student_id"], {}).get("department", "")} if q in seats else {})}
                          for q, rc in p.seats[room].items()],
                   duties=[d for d in found["data"]["duties"] if d["slot_id"] == slot and d["room_id"] == room])


@api.post("/publish")
@require("admin")
def publish():
    found = current()
    everything = db.load_all(g.con, g.inst)
    if not validate(everything, found["data"])["valid"]:
        raise ApiError("This schedule fails validation. Regenerate it first.", 422)
    p = Problem(everything)
    first = date.fromisoformat(min(p.slots[t]["date"] for t in found["data"]["timetable"].values()))
    when = first - timedelta(int(p.num("notice_lead_days", 10)))
    holidays = {h["date"] for h in everything["holidays"]}
    while when.weekday() >= 5 or when.isoformat() in holidays:   # move earlier off non-working days
        when -= timedelta(1)
    if body().get("announce_now"):
        when = date.today()
    store(found["data"], "published")
    g.con.execute("DELETE FROM notices WHERE inst=? AND notice_id='EXAM'", (g.inst,))
    data.insert(g.con, g.inst, "notices", {"notice_id": "EXAM", "title": "Examination schedule published", "category": "Exam",
                "body": f"Examinations begin on {first:%d %B %Y}. Check My Exams for your dates, rooms and seat numbers.",
                "audience": "all", "publish_date": when.isoformat()})
    db.log(g.con, g.inst, g.user["reg_id"], "published", f"notice date {when}")
    return jsonify(notice_date=when.isoformat())


@api.get("/output/<name>")
@require("admin")
def outputs(name):
    found = current()
    everything = db.load_all(g.con, g.inst)
    p = Problem(everything)
    s = found["data"]
    when = lambda t: p.slots.get(t, {"date": "", "start_time": "", "end_time": ""})
    if name == "exam_schedule":
        header = "exam_id slot_id date start_time end_time".split()
        records = [{"exam_id": e, **when(t), "slot_id": t} for e, t in sorted(s["timetable"].items())]
    elif name == "daywise_course_timetable":
        header = "date start_time end_time department semester exam_id subject_name students".split()
        records = sorted(({**p.subjects[e], **when(t), "students": len(p.takers[e])} for e, t in s["timetable"].items() if e in p.subjects),
                         key=lambda r: (r["date"], r["start_time"], r["exam_id"]))
    elif name == "seating_plan":
        header = "student_id exam_id slot_id room_id seat_id".split()
        records = s["seating"]
    elif name == "duty_roster":
        header = "person_id slot_id date room_id role".split()
        records = sorted(({**d, "date": when(d["slot_id"])["date"]} for d in s["duties"]), key=lambda d: (d["slot_id"], d["room_id"]))
    elif name == "validation_report":
        header = "check passed count".split()
        records = validate(everything, s)["checks"]
    else:
        raise ApiError("Unknown output.", 404)
    return csv_response(f"{name}.csv", data.export_csv(header, records))


# ------------------------------------------------------------ PULSE
@api.post("/pulse/propose")
@require("admin")
def propose():
    b = body()
    found = current()
    kind, ident, slot = b.get("kind"), str(b.get("id", "")), str(b.get("slot", ""))
    action = recovery.person_unavailable if kind == "person" else recovery.room_unavailable
    _, options = action(db.load_all(g.con, g.inst), found["data"], ident, slot)
    out = []
    for option in options:
        token = secrets.token_hex(8)
        PROPOSALS[token] = {"inst": g.inst, "base": found["id"], "status": found["status"], "kind": kind, "id": ident, "slot": slot, **option}
        out.append({"token": token, "title": option["title"], "changes": option["changes"]})
    return jsonify(options=out, message="" if out else
                   "No minimal change satisfies every rule. Mark the resource unavailable in Data and generate a new schedule.")


@api.post("/pulse/approve")
@require("admin")
def approve():
    plan = PROPOSALS.pop(str(body().get("token")), None)
    if not plan or plan["inst"] != g.inst:
        raise ApiError("This proposal has expired. Create it again.", 404)
    if current()["id"] != plan["base"]:
        raise ApiError("The schedule changed since this proposal. Create it again.", 409)
    table, column = ("personnel_availability", "person_id") if plan["kind"] == "person" else ("room_availability", "room_id")
    g.con.execute(f"UPDATE {table} SET available=0 WHERE inst=? AND {column}=? AND slot_id=?", (g.inst, plan["id"], plan["slot"]))
    report = validate(db.load_all(g.con, g.inst), plan["schedule"])
    if not report["valid"]:
        raise ApiError("Data changed and the proposal is no longer valid.", 409)
    store(plan["schedule"], plan["status"])
    g.con.execute("UPDATE incidents SET status='resolved' WHERE inst=? AND person_id=? AND slot_id=?", (g.inst, plan["id"], plan["slot"]))
    db.log(g.con, g.inst, g.user["reg_id"], "PULSE approved", "; ".join(plan["changes"]))
    return jsonify(ok=True)


# ------------------------------------------------------------ portals
def visible(everything):
    """Notices and documents this user may see."""
    user, today = g.user, date.today().isoformat()
    if user["role"] == "admin":
        return everything["notices"], everything["resources"]
    table, column = ("students", "student_id") if user["role"] == "student" else ("personnel", "person_id")
    profile = next((r for r in everything[table] if r[column] == user["reg_id"]), {})
    audiences = {"all", user["role"] + "s", user["role"], str(profile.get("department", "")).lower()}
    notices = [n for n in everything["notices"] if n["publish_date"] <= today and n["audience"].lower() in audiences]
    if user["role"] == "student":
        mine = {r["exam_id"] for r in everything["registrations"] if r["student_id"] == user["reg_id"]}
        return notices, [r for r in everything["resources"] if not r["exam_id"] or r["exam_id"] in mine]
    return notices, everything["resources"]


def my_items(everything, reg=None, role=None):
    found = db.latest_schedule(g.con, g.inst, "published")
    if not found:
        return []
    p, s, reg = Problem(everything), found["data"], reg or g.user["reg_id"]
    if (role or g.user["role"]) == "student":
        items = [{**p.slots[x["slot_id"]], "exam_id": x["exam_id"], "room": x["room_id"], "seat": x["seat_id"],
                  "subject": p.subjects[x["exam_id"]]["subject_name"], "credits": p.credits(x["exam_id"]), "target": p.target_gap(x["exam_id"])}
                 for x in s["seating"] if x["student_id"] == reg and x["slot_id"] in p.slots and x["exam_id"] in p.subjects]
    else:
        items = [{**p.slots[d["slot_id"]], "room": d["room_id"], "role": d["role"]}
                 for d in s["duties"] if d["person_id"] == reg and d["slot_id"] in p.slots]
    items.sort(key=lambda x: (x["date"], x["start_time"]))
    for previous, item in zip(items, items[1:]):
        item["gap"] = day_gap(previous["date"], item["date"])
    return items


@api.get("/portal")
@require()
def portal():
    everything = db.load_all(g.con, g.inst)
    notices, resources = visible(everything)
    profile = next((r for r in everything["students"] + everything["personnel"]
                    if g.user["reg_id"] in (r.get("student_id"), r.get("person_id"))), None)
    return jsonify(profile=profile, items=my_items(everything), today=date.today().isoformat(),
                   notices=sorted(notices, key=lambda n: n["publish_date"], reverse=True),
                   resources=resources, subjects=[{"exam_id": s["exam_id"], "name": s["subject_name"], "semester": s["semester"]} for s in everything["subjects"]],
                   requests=[r for r in everything["incidents"] if r["person_id"] == g.user["reg_id"]])


@api.post("/notices")
@require("admin")
def add_notice():
    b = body()
    row = data.clean("notices", {**b, "notice_id": new_id("N"), "publish_date": b.get("publish_date") or date.today().isoformat()})
    data.insert(g.con, g.inst, "notices", row)
    return jsonify(ok=True)


@api.post("/resources")
@require("admin", "faculty")
def add_resource():
    form, upload = request.form, request.files.get("file")
    text = form.get("content", "")
    if upload and upload.filename:
        name, blob = upload.filename.lower(), upload.read()
        if name.endswith((".txt", ".md")):
            text = blob.decode("utf-8", "replace")
        elif name.endswith(".pdf"):
            try:
                from pypdf import PdfReader
                text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(blob)).pages)
            except Exception:
                raise ApiError("Could not read that PDF. Install pypdf or paste the text instead.")
        else:
            raise ApiError("Upload a .txt, .md or .pdf file.")
    if not text.strip() or not form.get("title", "").strip():
        raise ApiError("A title and readable text are required.")
    row = data.clean("resources", {"resource_id": new_id("D"), "exam_id": form.get("exam_id", ""), "unit": form.get("unit", ""),
                                   "title": form["title"], "content": text[:200_000], "uploaded_by": g.user["reg_id"]})
    data.check_links(g.con, g.inst, "resources", row)
    data.insert(g.con, g.inst, "resources", row)
    db.log(g.con, g.inst, g.user["reg_id"], "resource added", row["title"])
    return jsonify(ok=True)


@api.post("/unavailable")
@require("faculty")
def report_unavailable():
    b = body()
    row = {"request_id": new_id("Q"), "person_id": g.user["reg_id"], "slot_id": str(b.get("slot", "")), "note": str(b.get("note", ""))[:200], "status": "open"}
    data.check_links(g.con, g.inst, "incidents", row)
    data.insert(g.con, g.inst, "incidents", row)
    return jsonify(ok=True)


# ------------------------------------------------------------ AI assistant (stateless)
def documents(everything):
    notices, resources = visible(everything)
    docs = [{"id": r["resource_id"], "title": r["title"], "course": r["exam_id"], "text": r["content"]} for r in resources]
    return docs + [{"id": n["notice_id"], "title": n["title"], "course": "", "text": f"{n['body']} Published {n['publish_date']}."} for n in notices]


@api.post("/ask")
@require()
def ask():
    question = str(body().get("question", "")).strip()[:500]
    if not question:
        raise ApiError("Type a question.")
    everything = db.load_all(g.con, g.inst)
    personal = [{"course": x.get("exam_id", ""), "text": f"{x.get('exam_id', x.get('role', ''))} on {x['date']} {x['start_time']}-{x['end_time']}, room {x['room']}"
                 + (f", seat {x['seat']}" if "seat" in x else "")} for x in my_items(everything)] if g.user["role"] != "admin" else []
    return jsonify(assistant.answer(question, documents(everything), personal))


@api.get("/graph")
@require()
def graph():
    everything = db.load_all(g.con, g.inst)
    docs = documents(everything)
    subjects = {s["exam_id"]: s for s in everything["subjects"]}
    nodes, edges = {"inst": {"id": "inst", "label": "Institution", "type": "root"}}, []
    for d in docs:
        nodes[d["id"]] = {"id": d["id"], "label": d["title"], "type": "document"}
        course = d["course"]
        if course in subjects:
            dept = subjects[course]["department"]
            if dept not in nodes:
                nodes[dept] = {"id": dept, "label": dept, "type": "department"}
                edges.append([dept, "inst"])
            if course not in nodes:
                nodes[course] = {"id": course, "label": course, "type": "course"}
                edges.append([course, dept])
            edges.append([d["id"], course])
        else:
            edges.append([d["id"], "inst"])
    return jsonify(nodes=list(nodes.values()), edges=edges)


@api.get("/document/<ident>")
@require()
def document(ident):
    doc = next((d for d in documents(db.load_all(g.con, g.inst)) if d["id"] == ident), None)
    if not doc:
        raise ApiError("Document not found or not permitted.", 404)
    return jsonify(doc)
