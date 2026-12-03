"""PULSE: minimal-change recovery. Proposals are simulated and run through the
validator; only valid ones are returned. Nothing is saved here."""
import copy, random
from collections import Counter
from .common import Problem
from .engine import seat_room
from .validator import validate


def block(data, kind, ident, slot):
    """Copy of the data with one person or room marked unavailable in a slot."""
    table, column = ("personnel_availability", "person_id") if kind == "person" else ("room_availability", "room_id")
    changed = dict(data)
    changed[table] = [{**r, "available": 0} if r[column] == ident and r["slot_id"] == slot else r for r in data[table]]
    return changed


def person_unavailable(data, schedule, person, slot, limit=5):
    p = Problem(data)
    data = block(data, "person", person, slot)
    duties = schedule["duties"]
    mine = next((i for i, d in enumerate(duties) if d["person_id"] == person and d["slot_id"] == slot), None)
    if mine is None:
        raise ValueError(f"{person} has no duty in {slot}.")
    role = duties[mine]["role"]
    busy = {(d["person_id"], d["slot_id"]) for d in duties}
    loads = Counter(d["person_id"] for d in duties)
    pool = p.assistants if role == "ta" else p.faculty
    free = [q for q in pool if q != person and (q, slot) in p.person_free and (q, slot) not in busy
            and not (p.people[q]["requires_ground_floor"] and not p.is_ground(duties[mine]["room_id"]))]
    candidates = []
    for q in sorted(free, key=lambda q: loads[q]):
        if role == "ta":  # direct hand-over keeps balance if q is lightly loaded
            candidates.append((q, None))
        for j, d in enumerate(duties):  # swap keeps both people's totals unchanged
            if d["person_id"] == q and d["role"] == role and (person, d["slot_id"]) not in busy \
                    and (person, d["slot_id"]) in p.person_free and d["slot_id"] != slot:
                candidates.append((q, j))
    results, used = [], set()
    for q, j in candidates:
        if q in used:
            continue
        new = copy.deepcopy(schedule)
        new["duties"][mine]["person_id"] = q
        changes = [f"{q} covers {role} duty in {duties[mine]['room_id']} ({slot}) instead of {person}"]
        if j is not None:
            new["duties"][j]["person_id"] = person
            changes.append(f"In return {person} takes {q}'s duty in {duties[j]['room_id']} ({duties[j]['slot_id']})")
        if validate(data, new)["valid"]:
            used.add(q)
            results.append({"title": f"{'Swap with' if j is not None else 'Replace with'} {q}",
                            "changes": changes, "schedule": new})
        if len(results) >= limit:
            break
    return data, results


def room_unavailable(data, schedule, room, slot, limit=3):
    data = block(data, "room", room, slot)
    p = Problem(data)
    moving = [x["student_id"] for x in schedule["seating"] if x["room_id"] == room and x["slot_id"] == slot]
    if not moving:
        raise ValueError(f"No students are seated in {room} in {slot}.")
    taken = {x["room_id"] for x in schedule["seating"] if x["slot_id"] == slot}
    results = []
    for other in p.regular_rooms():
        if other in taken or (other, slot) not in p.room_free:
            continue
        if any(p.students[s]["requires_ground_floor"] for s in moving) and not p.is_ground(other):
            continue
        seats = seat_room(p, other, moving, random.Random(7), tries=200)
        if not seats:
            continue
        new = copy.deepcopy(schedule)
        for x in new["seating"]:
            if x["slot_id"] == slot and x["room_id"] == room:
                x["room_id"], x["seat_id"] = other, seats[x["student_id"]]
        here = [d for d in new["duties"] if d["slot_id"] == slot and d["room_id"] == room]
        for d in here:
            d["room_id"] = other
        changes = [f"Move {len(moving)} students and their invigilators from {room} to {other}"]
        extra = p.tas_needed(other) - sum(d["role"] == "ta" for d in here)
        loads = Counter(d["person_id"] for d in new["duties"] if d["role"] == "ta")
        busy = {d["person_id"] for d in new["duties"] if d["slot_id"] == slot}
        for _ in range(max(0, extra)):
            options = [a for a in p.assistants if a not in busy and (a, slot) in p.person_free
                       and not (p.people[a]["requires_ground_floor"] and not p.is_ground(other))]
            if not options:
                break
            a = min(options, key=lambda a: loads[a])
            busy.add(a)
            loads[a] += 1
            new["duties"].append({"person_id": a, "slot_id": slot, "room_id": other, "role": "ta"})
            changes.append(f"Add TA {a} to {other}")
        for _ in range(max(0, -extra)):
            d = max((d for d in here if d["role"] == "ta" and d in new["duties"]), key=lambda d: loads[d["person_id"]])
            new["duties"].remove(d)
            loads[d["person_id"]] -= 1
            changes.append(f"Release TA {d['person_id']}")
        if validate(data, new)["valid"]:
            results.append({"title": f"Relocate to {other}", "changes": changes, "schedule": new})
        if len(results) >= limit:
            break
    return data, results
