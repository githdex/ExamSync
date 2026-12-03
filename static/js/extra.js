/* Analytics, calendar and hall tickets. */
const bars = (list, key) => { const max = Math.max(1, ...list.map(x => x[key])); return `<div class="hbars">${list.map((x, i) => `<div><span>${esc(x.label)}</span><i><u style="width:${x[key] / max * 100}%;animation-delay:${i * 60}ms"></u></i><b>${x[key]}</b></div>`).join("")}</div>`; };

async function analyticsView(m) {
  const d = await api("/analytics");
  m.innerHTML = head("Analytics", "Resource use and student preparation, from the latest schedule.")
    + `<div class="grid">${[["Seat utilisation %", d.fill], ["Room sessions", d.sessions], ["Exam slots", d.slots.length], ["Ground-floor students", d.ground]].map(x => `<div class="card stat"><span class="muted">${x[0]}</span><b data-n="${x[1]}">0</b></div>`).join("")}</div>
    <div class="card"><h2>Room utilisation heatmap</h2><div class="scroll"><div class="heat" style="grid-template-columns:70px repeat(${d.slots.length},minmax(30px,1fr))"><span></span>${d.slots.map(s => `<small>${s}</small>`).join("")}
    ${d.heat.map(r => `<small>${esc(r.room)}</small>${r.cells.map(c => `<span class="cell ${c.open ? "" : "shut"}" style="--p:${c.pct / 100}" title="${r.room} ${c.slot}: ${c.open ? c.n + " students (" + c.pct + "%)" : "unavailable"}">${c.n || ""}</span>`).join("")}`).join("")}</div></div></div>
    <div class="two"><div class="card"><h2>Free days between exams (student pairs)</h2>${bars(d.gaps, "n")}</div><div class="card"><h2>Average gap by department (days)</h2>${bars(d.departments, "avg")}</div></div>
    <div class="card"><h2>Staff workload</h2>${table(["ID", "Designation", "Room duties", "Reserve", "TA duties"], d.staff.map(s => [esc(s.id), esc(s.designation), s.faculty, s.reserve, s.ta]))}</div>`;
}

async function calendarView(m) {
  const d = await api("/calendar"), off = Object.fromEntries(d.holidays.map(h => [h.date, h.title])), exam = Object.fromEntries(d.days.map(x => [x.date, x.is_exam_day]));
  const months = [...new Set([...Object.keys(exam), ...Object.keys(off)].map(x => x.slice(0, 7)))].sort();
  m.innerHTML = head("Academic calendar", "Exam days, non-exam days and holidays.", '<span class="tag">Exam day</span><span class="tag bad">Holiday</span><span class="tag warn">No exam</span>')
    + `<div class="two">${months.map(mo => { const [y, n] = mo.split("-").map(Number), lead = (new Date(y, n - 1, 1).getDay() + 6) % 7, len = new Date(y, n, 0).getDate();
      return `<div class="card"><h2>${new Date(y, n - 1).toLocaleString("en", {month: "long", year: "numeric"})}</h2><div class="cal">${["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"].map(x => `<small>${x}</small>`).join("")}${"<span></span>".repeat(lead)}${Array.from({length: len}, (_, i) => { const k = `${mo}-${String(i + 1).padStart(2, "0")}`; return `<span class="${off[k] ? "hol" : exam[k] === 1 ? "exam" : exam[k] === 0 ? "rest" : ""}" title="${esc(off[k] || "")}">${i + 1}</span>`; }).join("")}</div>
      ${d.holidays.filter(h => h.date.startsWith(mo)).map(h => `<p class="muted">${h.date} · ${esc(h.title)}</p>`).join("")}</div>`; }).join("") || '<div class="card muted">No dates yet.</div>'}</div>`;
}

const ticketHtml = (id, p, items) => `<div class="ticket"><div class="bar" style="justify-content:space-between"><div><h2>${esc(me.institution)}</h2><p class="muted">Examination hall ticket</p></div><div style="text-align:right"><h2>${esc(id)}</h2><p class="muted">${esc(p?.department)} · Semester ${esc(p?.semester)}</p></div></div>
  ${table(["Date", "Time", "Course", "Subject", "Room", "Seat"], items.map(x => [x.date, `${x.start_time}–${x.end_time}`, esc(x.exam_id), esc(x.subject), esc(x.room), esc(x.seat)]))}</div>`;

function printTicket(id, profile, items) {
  $("#print")?.remove();
  document.body.insertAdjacentHTML("beforeend", `<div id="print">${ticketHtml(id, profile, items)}</div>`);
  window.print();
}

async function ticketsView(m) {
  m.innerHTML = head("Hall tickets", "Look up any student or staff member in the published schedule.")
    + '<form class="card" id="lf"><div class="bar"><input name="id" value="CSE1-001" aria-label="Student or staff ID" required><button class="btn">Search</button></div></form><div id="res"></div>';
  $("#lf", m).onsubmit = e => { e.preventDefault(); act(e.submitter, async () => {
    const r = await api("/lookup?id=" + encodeURIComponent(fields(e.target).id));
    const box = $("#res", m);
    if (!r.items.length) box.innerHTML = '<div class="card muted">No entries. Publish a schedule first.</div>';
    else if (r.role === "student") { box.innerHTML = `<div class="card">${ticketHtml(r.id, r.profile, r.items)}<p><button class="btn" id="pr">🖨 Print</button></p></div>`; $("#pr", m).onclick = () => printTicket(r.id, r.profile, r.items); }
    else box.innerHTML = `<div class="card"><h2>${esc(r.id)} · ${esc(r.profile.designation)}</h2>${table(["Date", "Time", "Room", "Role"], r.items.map(x => [x.date, x.start_time, esc(x.room), esc(x.role)]))}</div>`;
  }); };
}

Object.assign(VIEWS, {"Analytics": analyticsView, "Calendar": calendarView, "Hall tickets": ticketsView});
