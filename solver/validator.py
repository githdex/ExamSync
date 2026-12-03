"""Independent checker. Deliberately re-derives every rule from the raw data and
shares no logic with engine.py, so a solver bug cannot approve itself."""
from collections import Counter, defaultdict
from .common import Problem

CHECKS = ["Every registration scheduled once", "No student clash", "Allowed exam days", "Seat validity and uniqueness",
          "Room availability and capacity", "Ground-floor needs", "Department mix and adjacency",
          "Faculty per room", "TA per room", "Sick room and reserves", "Staff availability and clashes",
          "Faculty exact quotas", "TA workload balance"]


def validate(data, schedule):
    p = Problem(data)
    bad = []

    def fail(check, detail):
        bad.append({"check": check, "detail": detail})

    table, seating, duties = schedule["timetable"], schedule["seating"], schedule["duties"]
    seen = Counter((x["student_id"], x["exam_id"]) for x in seating)
    for key in p.registrations:
        if seen[key] != 1:
            fail(CHECKS[0], f"{key[0]} / {key[1]} is seated {seen[key]} times")
    for key in seen:
        if key not in p.registrations:
            fail(CHECKS[0], f"{key[0]} / {key[1]} is seated without a registration")
    for exam, slot in table.items():
        if slot not in p.slots:
            fail(CHECKS[2], f"{exam} is in slot {slot}, which is not on an allowed exam day")
    busy = Counter((x["student_id"], x["slot_id"]) for x in seating)
    for (student, slot), n in busy.items():
        if n > 1:
            fail(CHECKS[1], f"{student} has {n} exams in {slot}")
    occupied = defaultdict(dict)
    for x in seating:
        s, e, t, r, q = (x[k] for k in ("student_id", "exam_id", "slot_id", "room_id", "seat_id"))
        if table.get(e) != t:
            fail(CHECKS[0], f"{s} sits {e} in {t}, but the timetable says {table.get(e)}")
        if r not in p.rooms or q not in p.seats[r] or s not in p.students:
            fail(CHECKS[3], f"Unknown student, room or seat: {s} {r} {q}")
            continue
        if (r, q) in {(r, k) for k in occupied[(t, r)]}:
            fail(CHECKS[3], f"Seat {r} {q} used twice in {t}")
        occupied[(t, r)][q] = s
        if p.rooms[r]["room_type"] != "regular":
            fail(CHECKS[9], f"{s} is routinely seated in {r}")
        if p.students[s]["requires_ground_floor"] and not p.is_ground(r):
            fail(CHECKS[5], f"{s} needs the ground floor but is in {r}")
    need_dept = int(p.num("min_departments_per_regular_room", 2))
    for (t, r), seats in occupied.items():
        if (r, t) not in p.room_free:
            fail(CHECKS[4], f"{r} is not available in {t}")
        if len(seats) > p.rooms[r]["exam_capacity"]:
            fail(CHECKS[4], f"{r} holds {len(seats)} students in {t}")
        grid = {p.seats[r][q]: p.students[s]["department"] for q, s in seats.items()}
        if len(set(grid.values())) < need_dept:
            fail(CHECKS[6], f"{r} in {t} has fewer than {need_dept} departments")
        for (row, col), dept in grid.items():
            if grid.get((row + 1, col)) == dept or grid.get((row, col + 1)) == dept:
                fail(CHECKS[6], f"Same-department neighbours in {r} {t} at row {row}, column {col}")
    on_duty = Counter((d["person_id"], d["slot_id"]) for d in duties)
    for (person, slot), n in on_duty.items():
        if n > 1:
            fail(CHECKS[10], f"{person} has {n} duties in {slot}")
        if (person, slot) not in p.person_free:
            fail(CHECKS[10], f"{person} is not available in {slot}")
    active = {t for t, _ in occupied}
    count = Counter((d["slot_id"], d["room_id"], d["role"]) for d in duties)
    for d in duties:
        person, room, t = p.people.get(d["person_id"]), d["room_id"], d["slot_id"]
        if person is None or room not in p.rooms:
            fail(CHECKS[10], f"Unknown person or room in duty {d}")
            continue
        if (person["designation"] == "Teaching Assistant") != (d["role"] == "ta"):
            fail(CHECKS[7], f"{d['person_id']} cannot serve as {d['role']}")
        if person["requires_ground_floor"] and not p.is_ground(room):
            fail(CHECKS[5], f"{d['person_id']} needs the ground floor but is assigned to {room}")
        if t not in active:
            fail(CHECKS[9], f"Duty in inactive slot {t}")
        elif p.rooms[room]["room_type"] == "regular" and (t, room) not in occupied:
            fail(CHECKS[7], f"Duty in empty room {room} {t}")
    for t, r in occupied:
        if count[(t, r, "faculty")] != int(p.num("faculty_per_regular_room", 1)):
            fail(CHECKS[7], f"{r} {t} has {count[(t, r, 'faculty')]} faculty")
        if count[(t, r, "ta")] != p.tas_needed(r):
            fail(CHECKS[8], f"{r} {t} has {count[(t, r, 'ta')]} TAs, needs {p.tas_needed(r)}")
    low, high = p.num("min_reserve_faculty_per_active_slot", 1), p.num("max_reserve_faculty_per_active_slot", 3)
    for t in active:
        for r in p.sick_rooms():
            if count[(t, r, "faculty")] != int(p.num("faculty_per_sick_room", 1)):
                fail(CHECKS[9], f"Sick room is not staffed correctly in {t}")
            if count[(t, r, "ta")]:
                fail(CHECKS[9], f"Sick room has a TA in {t}")
        n = sum(d["slot_id"] == t and d["role"] == "reserve" for d in duties)
        if not low <= n <= high:
            fail(CHECKS[9], f"{t} has {n} reserve faculty")
    roles = Counter((d["person_id"], d["role"]) for d in duties)
    for f in p.faculty:
        for role, column in (("faculty", "regular_quota"), ("reserve", "reserve_quota")):
            if roles[(f, role)] != (p.people[f][column] or 0):
                fail(CHECKS[11], f"{f} has {roles[(f, role)]} {role} duties, quota {p.people[f][column] or 0}")
    loads = [roles[(a, "ta")] for a in p.assistants]
    if loads and max(loads) - min(loads) > p.num("ta_max_workload_difference", 1):
        fail(CHECKS[12], f"TA workload ranges from {min(loads)} to {max(loads)}")
    failed = Counter(v["check"] for v in bad)
    return {"valid": not bad, "violation_count": len(bad), "violations": bad[:200],
            "checks": [{"name": c, "passed": not failed[c], "count": failed[c]} for c in CHECKS]}
