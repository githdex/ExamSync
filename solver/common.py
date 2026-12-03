"""Turns raw dataset rows into the lookups used by the solver, validator and PULSE."""
from collections import defaultdict
from datetime import date


class Problem:
    def __init__(self, data):
        self.policy = {r["parameter"]: r["value"] for r in data["policy"]}
        self.students = {r["student_id"]: r for r in data["students"]}
        self.subjects = {r["exam_id"]: r for r in data["subjects"]}
        self.rooms = {r["room_id"]: r for r in data["rooms"]}
        self.people = {r["person_id"]: r for r in data["personnel"]}
        holidays = {h["date"] for h in data["holidays"]}
        open_days = {d["date"] for d in data["exam_days"] if d["is_exam_day"]} - holidays
        self.slots = {s["slot_id"]: s for s in sorted(data["slots"], key=lambda s: (s["date"], s["start_time"]))
                      if s["date"] in open_days}
        self.seats = defaultdict(dict)
        for s in data["seats"]:
            self.seats[s["room_id"]][s["seat_id"]] = (s["row"], s["column"])
        self.takers = defaultdict(list)
        self.courses_of = defaultdict(list)
        self.registrations = set()
        for r in data["registrations"]:
            self.takers[r["exam_id"]].append(r["student_id"])
            self.courses_of[r["student_id"]].append(r["exam_id"])
            self.registrations.add((r["student_id"], r["exam_id"]))
        self.person_free = {(r["person_id"], r["slot_id"]) for r in data["personnel_availability"] if r["available"]}
        self.room_free = {(r["room_id"], r["slot_id"]) for r in data["room_availability"] if r["available"]}

    def num(self, key, default):
        try:
            return float(self.policy.get(key, default))
        except ValueError:
            return float(default)

    @property
    def faculty(self):
        return [p for p, r in self.people.items() if r["designation"] != "Teaching Assistant"]

    @property
    def assistants(self):
        return [p for p, r in self.people.items() if r["designation"] == "Teaching Assistant"]

    def regular_rooms(self):
        return [r for r, v in self.rooms.items() if v["room_type"] == "regular"]

    def sick_rooms(self):
        return [r for r, v in self.rooms.items() if v["room_type"] == "sick"]

    def is_ground(self, room):
        r = self.rooms[room]
        return r["floor"] == int(self.num("ground_floor_number", 0)) and r["accessible"] == 1

    def tas_needed(self, room):
        per = int(self.num("ta_students_per_assistant", 20))
        return -(-self.rooms[room]["exam_capacity"] // per)

    def credits(self, exam):
        value = self.subjects[exam]["credits"]
        return value if value is not None else self.num("default_credits", 3)

    def target_gap(self, exam):
        """R_j = min(G_max, B + alpha * C_j)  -- preferred free days before an exam."""
        return min(self.num("max_gap_days", 3),
                   self.num("base_gap_days", 0) + self.num("credit_gap_weight", 0.5) * self.credits(exam))


def day_gap(a, b):
    """Calendar days strictly between two exam dates."""
    return max(0, abs((date.fromisoformat(b) - date.fromisoformat(a)).days) - 1)


def gap_report(problem, timetable):
    """Credit-weighted preparation-gap penalty: sum(C_j * shortfall_j) over students."""
    penalty = same_day = pairs = total = 0
    by_exam = defaultdict(float)
    cache = {}
    for student, courses in problem.courses_of.items():
        key = tuple(sorted(courses))
        if key not in cache:
            ordered = sorted((problem.slots[timetable[c]]["date"], timetable[c], c) for c in key if c in timetable)
            cache[key] = [(day_gap(p[0], n[0]), p[0] == n[0], n[2]) for p, n in zip(ordered, ordered[1:])]
        for gap, same, exam in cache[key]:
            short = max(0.0, problem.target_gap(exam) - gap)
            penalty += problem.credits(exam) * short
            by_exam[exam] += short
            same_day += same
            total += gap
            pairs += 1
    worst = sorted(by_exam, key=by_exam.get, reverse=True)[:8]
    return {"penalty": round(penalty, 1), "same_day_pairs": same_day,
            "average_gap_days": round(total / pairs, 2) if pairs else 0,
            "tightest_subjects": [{"exam_id": e, "credits": problem.credits(e), "shortfall": round(by_exam[e], 1)}
                                  for e in worst if by_exam[e] > 0]}
