"""Schedule generator. Four stages:
1. timetable  - give every course a slot (no student clash, credit-aware spacing)
2. rooms      - choose rooms per slot so faculty quotas add up exactly
3. seating    - seat students (ground floor needs, mixed departments, no same-dept neighbours)
4. staffing   - assign faculty, reserves, sick room and TAs with a max-flow model
Randomised with a fixed seed, so a run can be reproduced."""
import itertools, math, random, time
from collections import Counter, defaultdict, deque
from .common import Problem, day_gap, gap_report
from .validator import validate


class Infeasible(Exception):
    pass


# ---------------------------------------------------------------- 1. timetable
def build_timetable(p, rng, steps=8000):
    slots = list(p.slots)
    if not slots:
        raise Infeasible("There are no exam slots on allowed days.")
    courses = [c for c in p.subjects if p.takers.get(c)]
    clash = defaultdict(set)
    for mine in p.courses_of.values():
        for a, b in itertools.permutations(mine, 2):
            clash[a].add(b)
    size = {c: len(p.takers[c]) for c in courses}
    ground = {c: sum(p.students[s]["requires_ground_floor"] for s in p.takers[c]) for c in courses}
    rooms = p.regular_rooms()
    cap = {t: sum(p.rooms[r]["exam_capacity"] for r in rooms if (r, t) in p.room_free) for t in slots}
    gcap = {t: sum(p.rooms[r]["exam_capacity"] for r in rooms if (r, t) in p.room_free and p.is_ground(r)) for t in slots}
    target = sum(size.values()) / len(slots)
    table, load, gload = {}, Counter(), Counter()

    def allowed(c, t):
        return (all(table.get(o) != t for o in clash[c]) and load[t] + size[c] <= cap[t] * 0.96
                and gload[t] + ground[c] <= gcap[t])

    def cost(c, t):
        date = p.slots[t]["date"]
        value = ((load[t] + size[c] - target) ** 2 - (load[t] - target) ** 2) / 1000
        for o in clash[c]:
            if o in table:
                gap = day_gap(date, p.slots[table[o]]["date"])
                short = max(0, max(p.target_gap(c), p.target_gap(o)) - gap)
                value += short * max(p.credits(c), p.credits(o))
                if p.slots[table[o]]["date"] == date:
                    value += 40
        return value

    def place(c, t, sign=1):
        load[t] += sign * size[c]
        gload[t] += sign * ground[c]
        if sign > 0:
            table[c] = t
        else:
            del table[c]

    order = sorted(courses, key=lambda c: (-len(clash[c]), -size[c], rng.random()))
    for c in order:
        options = [t for t in slots if allowed(c, t)]
        if not options:
            raise Infeasible(f"No clash-free slot with enough seats for {c}. Add slots or rooms.")
        place(c, min(options, key=lambda t: cost(c, t) + rng.random()))
    for _ in range(steps):  # local improvement: move one course if it helps
        c = rng.choice(courses)
        old = table[c]
        place(c, old, -1)
        options = [t for t in slots if allowed(c, t)]
        place(c, min(options, key=lambda t: cost(c, t) + rng.random() * 0.01))
    return table


# ---------------------------------------------------------------- 2 + 3. rooms and seats
def seat_room(p, room, students, rng, tries=60):
    """Place students on the grid so side/front neighbours differ in department."""
    seats = sorted(p.seats[room], key=lambda s: ((sum(p.seats[room][s]) % 2), p.seats[room][s]))
    if len(students) > min(len(seats), p.rooms[room]["exam_capacity"]):
        return None
    for attempt in range(tries):
        pools = defaultdict(list)
        for s in students:
            pools[p.students[s]["department"]].append(s)
        placed, used = {}, {}
        order = seats if attempt % 3 else sorted(seats, key=lambda s: p.seats[room][s])
        for seat in order:
            left = sum(map(len, pools.values()))
            if not left:
                break
            r, c = p.seats[room][seat]
            near = {used.get(n) for n in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1))}
            fits = [d for d in pools if pools[d] and d not in near]
            if fits:
                d = max(fits, key=lambda d: len(pools[d]) + rng.random() * (attempt % 7))
                placed[pools[d].pop()] = seat
                used[(r, c)] = d
        if len(placed) == len(students):
            return placed
    return None


def fill_rooms(p, chosen, students, rng):
    """Split a slot's students across the chosen rooms and seat them."""
    caps = {r: min(p.rooms[r]["exam_capacity"], len(p.seats[r])) for r in chosen}
    if sum(caps.values()) < len(students):
        return None
    for _ in range(12):
        groups = {r: [] for r in chosen}
        dept = Counter(p.students[s]["department"] for s in students)
        queue = sorted(students, key=lambda s: (-p.students[s]["requires_ground_floor"],
                                                -dept[p.students[s]["department"]], p.students[s]["department"], rng.random()))
        for s in queue:
            d = p.students[s]["department"]
            options = [r for r in chosen if len(groups[r]) < caps[r]
                       and (not p.students[s]["requires_ground_floor"] or p.is_ground(r))]
            if not options:
                break
            best = min(options, key=lambda r: (sum(p.students[x]["department"] == d for x in groups[r]) / caps[r],
                                               len(groups[r]) / caps[r], rng.random()))
            groups[best].append(s)
        if sum(map(len, groups.values())) != len(students):
            continue
        need = int(p.num("min_departments_per_regular_room", 2))
        if any(len({p.students[s]["department"] for s in g}) < need for g in groups.values()):
            continue
        result = {r: seat_room(p, r, g, rng) for r, g in groups.items()}
        if all(result.values()):
            return result
    return None


def room_plan(p, table, rng):
    """Decide how many rooms each active slot uses, then pick and seat them."""
    sitting = defaultdict(list)
    for exam, slot in table.items():
        for s in p.takers[exam]:
            sitting[slot].append(s)
    active = sorted(sitting)
    sick = len(p.sick_rooms()) * int(p.num("faculty_per_sick_room", 1))
    quota = sum(p.people[f]["regular_quota"] or 0 for f in p.faculty)
    per_room = int(p.num("faculty_per_regular_room", 1))
    total_rooms, rest = divmod(quota - sick * len(active), per_room)
    if rest:
        raise Infeasible("Faculty regular quotas cannot be split exactly across rooms.")
    options = {}
    for t in active:
        free = [r for r in p.regular_rooms() if (r, t) in p.room_free]
        ground_need = sum(p.students[s]["requires_ground_floor"] for s in sitting[t])
        options[t] = defaultdict(list)
        for k in range(1, len(free) + 1):
            for combo in itertools.combinations(free, k):
                seats = sum(p.rooms[r]["exam_capacity"] for r in combo)
                ground = sum(p.rooms[r]["exam_capacity"] for r in combo if p.is_ground(r))
                if seats >= len(sitting[t]) and ground >= ground_need:
                    options[t][k].append(combo)
        if not options[t]:
            raise Infeasible(f"Slot {t} has {len(sitting[t])} students but not enough available rooms.")
        for combos in options[t].values():  # tightest rooms first (fewer TAs)
            combos.sort(key=lambda c: sum(p.rooms[r]["exam_capacity"] for r in c))
    count = {t: min(options[t]) for t in active}
    spare = total_rooms - sum(count.values())
    if spare < 0:
        raise Infeasible(f"Rooms needed exceed faculty regular quota by {-spare} room sessions.")
    while spare:
        grow = [t for t in active if count[t] + 1 in options[t]]
        if not grow:
            raise Infeasible("Faculty quotas require more room sessions than can be opened.")
        t = max(grow, key=lambda t: len(sitting[t]) / count[t] + rng.random())
        count[t] += 1
        spare -= 1
    plan = {}
    for t in active:
        combos = options[t][count[t]]
        for combo in combos[:6] + rng.sample(combos, len(combos)):
            plan[t] = fill_rooms(p, combo, sitting[t], rng)
            if plan[t]:
                break
        if not plan[t]:
            raise Infeasible(f"Could not satisfy seating rules in slot {t}.")
    return plan


# ---------------------------------------------------------------- 4. staffing
class Flow:
    """Small max-flow (augmenting paths) used for exact duty quotas."""
    def __init__(self):
        self.cap = defaultdict(dict)

    def edge(self, a, b, c):
        self.cap[a][b] = self.cap[a].get(b, 0) + c
        self.cap[b].setdefault(a, 0)

    def run(self, source, sink):
        total = 0
        while True:
            parent, queue = {source: None}, deque([source])
            while queue and sink not in parent:
                a = queue.popleft()
                for b, c in self.cap[a].items():
                    if c > 0 and b not in parent:
                        parent[b] = a
                        queue.append(b)
            if sink not in parent:
                return total
            node = sink
            while node != source:
                prev = parent[node]
                self.cap[prev][node] -= 1
                self.cap[node][prev] += 1
                node = prev
            total += 1


def match(p, people, quota, demand, rng, blocked=frozenset(), limit=None):
    """demand = {(slot, zone): n}, zone is 'ground', 'upper' or 'any'.
    limit raises quotas in a second pass (used to balance TAs)."""
    f = Flow()
    people = rng.sample(people, len(people))
    for person in people:
        f.edge("S", person, quota[person])
        needs = p.people[person]["requires_ground_floor"]
        for slot, zone in rng.sample(list(demand), len(demand)):
            if (person, slot) not in p.person_free or (person, slot) in blocked or (needs and zone == "upper"):
                continue
            f.edge(person, (person, slot, "x"), 0 if (person, slot, "x") in f.cap[person] else 1)
            f.edge((person, slot, "x"), (slot, zone), 1)
    for key, n in demand.items():
        f.edge(key, "T", n)
    got = f.run("S", "T")
    if limit:
        for person in people:
            f.edge("S", person, limit - quota[person])
        got += f.run("S", "T")
    pairs = [(person, key[0], key[1]) for person in people for key in demand
             if f.cap.get(key, {}).get((person, key[0], "x"), 0) > 0]
    return pairs, got == sum(demand.values())


def staff_plan(p, plan, rng):
    active = sorted(plan)
    sick = p.sick_rooms()
    faculty, tas = p.faculty, p.assistants
    reg_quota = {f: p.people[f]["regular_quota"] or 0 for f in faculty}
    res_quota = {f: p.people[f]["reserve_quota"] or 0 for f in faculty}
    low = int(p.num("min_reserve_faculty_per_active_slot", 1))
    high = int(p.num("max_reserve_faculty_per_active_slot", 3))
    total = sum(res_quota.values())
    if not low * len(active) <= total <= high * len(active):
        raise Infeasible(f"Reserve quotas ({total}) cannot give {low}-{high} reserves in {len(active)} active slots.")
    per_room = int(p.num("faculty_per_regular_room", 1))
    regular = {}
    for t in active:
        up = sum(not p.is_ground(r) for r in plan[t]) * per_room
        ground = (len(plan[t]) * per_room - up) + len(sick) * int(p.num("faculty_per_sick_room", 1))
        regular[(t, "ground")] = ground
        if up:
            regular[(t, "upper")] = up
    for _ in range(80):
        reserve = {(t, "any"): low for t in active}
        for _ in range(total - low * len(active)):
            reserve[rng.choice([k for k in reserve if reserve[k] < high])] += 1
        res, ok = match(p, faculty, res_quota, reserve, rng)
        if not ok:
            continue
        reg, ok = match(p, faculty, reg_quota, regular, rng, blocked={(a, t) for a, t, _ in res})
        if ok:
            break
    else:
        raise Infeasible("No faculty roster meets the exact regular and reserve quotas with current availability.")
    duties = [{"person_id": a, "slot_id": t, "room_id": sick[0] if sick else "SICK", "role": "reserve"} for a, t, _ in res]
    seats_for = defaultdict(list)
    for t in active:
        for zone in ("ground", "upper"):
            places = [r for r in plan[t] if p.is_ground(r) == (zone == "ground")] * per_room
            if zone == "ground":
                places += sick * int(p.num("faculty_per_sick_room", 1))
            seats_for[(t, zone)] = places
    duties += [{"person_id": a, "slot_id": t, "room_id": seats_for[(t, z)].pop(), "role": "faculty"} for a, t, z in reg]
    demand = Counter()
    places = defaultdict(list)
    for t in active:
        for r in plan[t]:
            key = (t, "ground" if p.is_ground(r) else "upper")
            demand[key] += p.tas_needed(r)
            places[key] += [r] * p.tas_needed(r)
    need = sum(demand.values())
    if need:
        if not tas:
            raise Infeasible("Teaching assistants are required but none exist.")
        base = need // len(tas)
        pairs, ok = match(p, tas, {t: base for t in tas}, demand, rng, limit=math.ceil(need / len(tas)))
        loads = Counter(a for a, _, _ in pairs)
        spread = max(loads[a] for a in tas) - min(loads[a] for a in tas)
        if not ok or spread > int(p.num("ta_max_workload_difference", 1)):
            raise Infeasible("TA availability cannot cover every room with balanced workload.")
        duties += [{"person_id": a, "slot_id": t, "room_id": places[(t, z)].pop(), "role": "ta"} for a, t, z in pairs]
    return duties


# ---------------------------------------------------------------- orchestration
def generate(data, seed=1, attempts=8):
    p = Problem(data)
    began, last = time.time(), "unknown"
    for attempt in range(attempts):
        rng = random.Random(seed * 1000 + attempt)
        try:
            table = build_timetable(p, rng)
            plan = room_plan(p, table, rng)
            duties = staff_plan(p, plan, rng)
        except Infeasible as problem_found:
            last = str(problem_found)
            continue
        schedule = {
            "timetable": table,
            "seating": [{"student_id": s, "exam_id": e, "slot_id": t, "room_id": r, "seat_id": plan[t][r][s]}
                        for e, t in table.items() for s in p.takers[e]
                        for r in plan[t] if s in plan[t][r]],
            "duties": duties,
        }
        report = validate(data, schedule)
        if report["valid"]:
            schedule["metrics"] = {**gap_report(p, table), "seconds": round(time.time() - began, 2),
                                   "attempts": attempt + 1, "seed": seed,
                                   "room_sessions": sum(map(len, plan.values())), "active_slots": len(plan)}
            return schedule
        last = report["violations"][0]["detail"]
    raise Infeasible(last)
