"""Analytics, synthetic demo content and person lookup."""
from collections import Counter, defaultdict
from datetime import date
from flask import Blueprint, g, jsonify, request
from solver.common import Problem, day_gap
from . import data, db
from .routes import my_items
from .web import ApiError, require

insights = Blueprint("insights", __name__)
TOPICS = ["Foundations and terminology", "Core methods", "Analysis and problem solving", "Design and applications", "Revision and case studies"]


@insights.get("/analytics")
@require("admin")
def analytics():
    everything = db.load_all(g.con, g.inst)
    found = db.latest_schedule(g.con, g.inst)
    if not found:
        raise ApiError("Generate a schedule to see analytics.", 404)
    p, s = Problem(everything), found["data"]
    used = Counter((x["room_id"], x["slot_id"]) for x in s["seating"])
    heat = [{"room": r, "cells": [{"slot": t, "n": used[(r, t)], "pct": round(100 * used[(r, t)] / max(1, p.rooms[r]["exam_capacity"])),
                                   "open": (r, t) in p.room_free} for t in p.slots]} for r in p.regular_rooms()]
    duties = Counter((d["person_id"], d["role"]) for d in s["duties"])
    staff = [{"id": k, "designation": v["designation"], "faculty": duties[(k, "faculty")], "reserve": duties[(k, "reserve")],
              "ta": duties[(k, "ta")]} for k, v in p.people.items()]
    gaps = Counter()
    departments = defaultdict(list)
    for student, courses in p.courses_of.items():
        days = sorted(p.slots[s["timetable"][c]]["date"] for c in courses if s["timetable"].get(c) in p.slots)
        for a, b in zip(days, days[1:]):
            gap = day_gap(a, b)
            gaps["4+" if gap >= 4 else str(gap)] += 1
            departments[p.students[student]["department"]].append(gap)
    seats = sum(p.rooms[r]["exam_capacity"] for r, t in used)
    return jsonify(heat=heat, staff=staff, slots=list(p.slots),
                   gaps=[{"label": k, "n": gaps[k]} for k in ("0", "1", "2", "3", "4+")],
                   departments=[{"label": k, "avg": round(sum(v) / len(v), 2)} for k, v in sorted(departments.items())],
                   fill=round(100 * len(s["seating"]) / max(1, seats)), sessions=len(used),
                   ground=sum(r["requires_ground_floor"] for r in everything["students"]))


@insights.post("/demo-data")
@require("admin")
def demo_data():
    """Fill fields the organisers' dataset does not provide. Everything is labelled SYNTHETIC and fills gaps only."""
    everything = db.load_all(g.con, g.inst)
    added = Counter()
    for s in everything["subjects"]:
        if s["credits"] is None:
            value = (4, 4, 3, 3, 2, 2)[sum(map(ord, s["exam_id"])) % 6]
            g.con.execute("UPDATE subjects SET credits=? WHERE inst=? AND exam_id=?", (value, g.inst, s["exam_id"]))
            added["credits"] += 1
    have = {r["resource_id"] for r in everything["resources"]}
    for s in everything["subjects"]:
        ident = "SYN-" + s["exam_id"]
        if ident not in have:
            text = f"SYNTHETIC syllabus for {s['exam_id']}, {s['subject_name']}. " + " ".join(f"Unit {i}: {t}." for i, t in enumerate(TOPICS, 1))
            data.insert(g.con, g.inst, "resources", {"resource_id": ident, "exam_id": s["exam_id"], "unit": "Syllabus",
                        "title": f"SYNTHETIC syllabus {s['exam_id']}", "content": text, "uploaded_by": "synthetic"})
            added["resources"] += 1
    holidays = {h["date"] for h in everything["holidays"]}
    for day, title in (("2027-01-26", "Republic Day"), ("2027-08-15", "Independence Day"), ("2027-10-02", "Gandhi Jayanti"),
                       ("2027-03-08", "SYNTHETIC mid-semester break")):
        if day not in holidays:
            data.insert(g.con, g.inst, "holidays", {"date": day, "title": title})
            added["holidays"] += 1
    notices = {n["notice_id"] for n in everything["notices"]}
    for ident, title, body, kind, audience in (
            ("S1", "SYNTHETIC: Hall ticket and ID card", "Carry your hall ticket and college ID to every examination.", "Exam", "students"),
            ("S2", "SYNTHETIC: Invigilator briefing", "A briefing for all invigilators will be announced by the exam office.", "Event", "faculty"),
            ("S3", "SYNTHETIC: Syllabus published", "Subject syllabi are available under Resources.", "Syllabus", "all")):
        if ident not in notices:
            data.insert(g.con, g.inst, "notices", {"notice_id": ident, "title": title, "body": body, "category": kind,
                        "audience": audience, "publish_date": date.today().isoformat()})
            added["notices"] += 1
    db.log(g.con, g.inst, g.user["reg_id"], "synthetic data", str(dict(added)))
    return jsonify(added=added)


@insights.get("/calendar")
@require()
def calendar():
    everything = db.load_all(g.con, g.inst)
    return jsonify(days=everything["exam_days"], holidays=everything["holidays"])


@insights.get("/lookup")
@require("admin")
def lookup():
    ident = request.args.get("id", "").strip().upper()
    everything = db.load_all(g.con, g.inst)
    for table, column, role in (("students", "student_id", "student"), ("personnel", "person_id", "faculty")):
        profile = next((r for r in everything[table] if r[column].upper() == ident), None)
        if profile:
            return jsonify(role=role, id=profile[column], profile=profile, items=my_items(everything, profile[column], role))
    raise ApiError("No student or staff member has that ID.", 404)
