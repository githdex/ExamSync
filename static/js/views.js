/* One function per screen. */
const fields = el => Object.fromEntries($$("[name]", el).map(i => [i.name, i.value]));
const head = (title, sub, actions = "") => `<div class="head"><div><h1>${title}</h1><p class="muted">${sub}</p></div><div class="bar">${actions}</div></div>`;
const field = (name, label, value = "", type = "text") => `<label for="f_${name}">${label}</label><input id="f_${name}" name="${name}" type="${type}" value="${esc(value)}">`;
const table = (cols, rows) => `<div class="scroll"><table><thead><tr>${cols.map(c => `<th>${c}</th>`).join("")}</tr></thead><tbody>${rows.map(r => `<tr>${r.map(c => `<td>${c}</td>`).join("")}</tr>`).join("") || `<tr><td colspan="${cols.length}" class="muted">Nothing here yet.</td></tr>`}</tbody></table></div>`;

function showLogin(mode = "login") {
  const forms = {
    login: [field("code", "Institution code", "DEMO") + field("reg_id", "Registration ID") + field("password", "Password", "", "password"), "Sign in"],
    register: [field("code", "Institution code") + field("reg_id", "Registration ID") + field("join_code", "College join code") + field("password", "New password (8+)", "", "password"), "Activate account"],
    institutions: [field("name", "College name") + field("code", "Short code") + field("password", "Admin password (8+)", "", "password"), "Create college"]
  };
  $("#app").innerHTML = `<div class="login"><section class="hero"><div class="logo"><span class="mark">E</span>ExamSync</div>
    <div><h1>Every exam.<br>Every seat.<br><em>In sync.</em></h1>
    <p>Timetables, seating, invigilation and last-minute recovery, independently validated before anyone sees them.</p>
    <ul><li>13 automated rule checks on every schedule</li><li>One-click recovery when staff drop out</li><li>Personal hall tickets and study resources</li></ul></div><small>Adaptive Examination Intelligence</small></section>
    <section class="side"><button type="button" class="btn ghost small theme" onclick="toggleTheme()">◐ Theme</button><form id="auth"><h2>${forms[mode][1]}</h2><p class="muted">Use your institution registration ID.</p>${forms[mode][0]}<p style="margin:18px 0"><button class="btn" style="width:100%">${forms[mode][1]}</button></p>
    <div class="bar">${[["login", "Sign in"], ["register", "Activate account"], ["institutions", "New college"]].filter(x => x[0] !== mode).map(x => `<button type="button" class="btn ghost small" data-mode="${x[0]}">${x[1]}</button>`).join("")}</div>
    ${mode === "login" ? '<p class="muted" style="margin-top:16px;font-size:13px">Demo IDs: <b>admin</b>, <b>CSE1-001</b>, <b>F013</b> · password <b>exam@123</b></p>' : ""}</form></section></div>`;
  $$("[data-mode]").forEach(b => b.onclick = () => showLogin(b.dataset.mode));
  $("#auth").onsubmit = e => {
    e.preventDefault();
    act(e.submitter, async () => {
      const result = await api("/" + mode, fields(e.target));
      if (mode === "login") { me = result; showApp(); }
      else { toast("Done. Sign in now."); showLogin(); }
    });
  };
}

async function overview(m) {
  const d = await api("/dashboard"), s = d.schedule;
  const max = s ? Math.max(1, ...s.load.map(x => x.students)) : 1;
  m.innerHTML = head("Command centre", `${esc(me.institution)} · join code <b>${esc(me.join_code)}</b>`,
    `<button class="btn ghost" id="syn">✨ Fill missing data</button><button class="btn" id="gen">⚡ Generate schedule</button>${s ? '<button class="btn ghost" id="pub">Publish</button>' : ""}`)
    + `<div class="grid">${Object.entries(d.counts).map(([k, v]) => `<div class="card stat"><b data-n="${v}">0</b><span class="muted">${k}</span></div>`).join("")}</div>`
    + (!s ? '<div class="card"><h2>No schedule yet</h2><p class="muted">Press Generate schedule. It usually takes a few seconds.</p></div>' : `
    <div class="two"><div class="card"><h2>Independent validation <span class="tag ${s.report.valid ? "ok" : "bad"}">${s.report.valid ? "All rules pass" : s.report.violation_count + " violations"}</span></h2>
      ${s.report.checks.map((c, i) => `<div class="check" style="animation-delay:${i * 45}ms"><span>${c.name}</span><span class="tag ${c.passed ? "ok" : "bad"}">${c.passed ? "✓" : c.count}</span></div>`).join("")}
      ${s.report.violations.slice(0, 5).map(v => `<p class="muted">• ${esc(v.detail)}</p>`).join("")}</div>
    <div><div class="card"><h2>Students per slot <span class="tag">${esc(s.status)}</span></h2><div class="bars">${s.load.map((x, i) => `<div style="height:${x.students / max * 100}%;animation-delay:${i * 35}ms" title="${x.slot} ${x.date}: ${x.students} students"></div>`).join("")}</div></div>
    <div class="card"><h2>Preparation gaps</h2><p>Average free days between exams: <b>${s.metrics.average_gap_days}</b><br>Same-day exam pairs: <b>${s.metrics.same_day_pairs}</b><br>Credit-weighted penalty (lower is better): <b>${s.metrics.penalty}</b><br><span class="muted">Solved in ${s.metrics.seconds}s · ${s.metrics.room_sessions} room sessions. Credits not supplied by the dataset use the default; edit them under Data → subjects.</span></p></div></div></div>
    <div class="card"><h2>Download official outputs</h2><div class="bar">${["exam_schedule", "daywise_course_timetable", "seating_plan", "duty_roster", "validation_report"].map(n => `<a class="btn ghost small" href="/api/output/${n}">${n}.csv</a>`).join("")}</div></div>`)
    + `<div class="card"><h2>Recent activity</h2>${table(["When (UTC)", "Who", "Action", "Detail"], d.audit.map(a => [a.at, a.who, a.action, a.detail].map(esc)))}</div>`;
  $("#syn", m).onclick = e => confirm("Add SYNTHETIC credits, syllabi, holidays and notices where the dataset has none? Regenerate afterwards.") && act(e.target, async () => {
    const r = await api("/demo-data", {}); toast("Added: " + (Object.entries(r.added).map(x => x[1] + " " + x[0]).join(", ") || "nothing, already filled")); go("Overview");
  });
  $("#gen", m).onclick = e => act(e.target, async () => {
    toast("Solving timetable, seats and duties…");
    await api("/generate", {seed: Math.floor(Math.random() * 1000)});
    toast("Valid schedule generated"); go("Overview");
  });
  if (s) $("#pub", m).onclick = e => act(e.target, async () => {
    const now = confirm("Show the exam notice to students immediately?\nOK = now, Cancel = on the scheduled date (about 10 days before exams).");
    const r = await api("/publish", {announce_now: now});
    toast("Published. Notice date: " + r.notice_date); go("Overview");
  });
}

async function scheduleView(m) {
  const d = await api("/schedule");
  m.innerHTML = head("Schedule", `Status: ${esc(d.status)} · click a room to see its seating plan`, '<input id="find" placeholder="Filter by course, e.g. CSE3">')
    + `<div class="two">${d.slots.map((s, i) => `<div class="card slot" style="animation-delay:${i * 30}ms" data-text="${esc(s.exams.map(e => e.exam_id).join(" "))}">
      <h2>${s.date} <span class="muted">${s.start_time} · ${s.slot_id}</span></h2>${s.exams.map(e => `<span class="chip" style="--h:${hue(e.department)}">${esc(e.exam_id)} · ${e.students}</span>`).join("")}
      <div class="bar" style="margin-top:10px">${s.rooms.map(r => `<button class="btn ghost small" data-slot="${s.slot_id}" data-room="${esc(r)}">${esc(r)}</button>`).join("")}</div></div>`).join("")}</div>`;
  $("#find", m).oninput = e => $$(".slot", m).forEach(c => c.hidden = !c.dataset.text.includes(e.target.value.toUpperCase()));
  $$("[data-room]", m).forEach(b => b.onclick = () => act(b, async () => {
    const r = await api(`/room?slot=${b.dataset.slot}&room=${encodeURIComponent(b.dataset.room)}`);
    modal(`<h2>${esc(b.dataset.room)} · ${b.dataset.slot}</h2><p class="muted">${r.duties.map(x => esc(`${x.person_id} (${x.role})`)).join(", ")}</p>
      <div class="hall" style="grid-template-columns:repeat(${r.columns},1fr)">${r.seats.map((s, i) => `<div class="seat ${s.student ? "full" : ""}" style="grid-row:${s.row};grid-column:${s.column};--h:${hue(s.department)};animation-delay:${i * 8}ms">${s.student ? `<b>${esc(s.student)}</b>${esc(s.exam)}` : esc(s.seat_id)}</div>`).join("")}</div>`);
  }));
}

async function pulse(m) {
  const [d, dash] = await Promise.all([api("/schedule"), api("/dashboard")]);
  m.innerHTML = head("PULSE recovery", "Smallest possible change, validated first, applied only when you approve.")
    + (dash.incidents.length ? `<div class="card"><h2>Reported by staff</h2>${dash.incidents.map(r => `<p><button class="btn small" data-fix="${esc(r.person_id)}|${esc(r.slot_id)}">Find cover</button> ${esc(r.person_id)} · ${esc(r.slot_id)} · ${esc(r.note)}</p>`).join("")}</div>` : "")
    + `<div class="card"><div class="bar"><select id="kind" aria-label="Incident type"><option value="person">Staff member unavailable</option><option value="room">Room unavailable</option></select>
       <select id="slot" aria-label="Slot">${d.slots.map(s => `<option value="${s.slot_id}">${s.slot_id} · ${s.date} ${s.start_time}</option>`).join("")}</select>
       <select id="who" aria-label="Person or room"></select><button class="btn" id="find">Find fixes</button></div></div><div id="fixes"></div>`;
  const fill = () => {
    const slot = $("#slot", m).value;
    const list = $("#kind", m).value === "room" ? d.slots.find(s => s.slot_id === slot).rooms.filter(r => r !== "SICK").map(r => [r, r])
      : d.duties.filter(x => x.slot_id === slot).map(x => [x.person_id, `${x.person_id} · ${x.role} · ${x.room_id}`]);
    $("#who", m).innerHTML = list.map(x => `<option value="${esc(x[0])}">${esc(x[1])}</option>`).join("");
  };
  $("#slot", m).onchange = $("#kind", m).onchange = fill; fill();
  const search = button => act(button, async () => {
    const r = await api("/pulse/propose", {kind: $("#kind", m).value, id: $("#who", m).value, slot: $("#slot", m).value});
    $("#fixes", m).innerHTML = r.options.map((o, i) => `<div class="card slot" style="animation-delay:${i * 90}ms"><h2>${esc(o.title)} <span class="tag ok">passes all checks</span></h2>${o.changes.map(c => `<p>• ${esc(c)}</p>`).join("")}<p style="margin-top:12px"><button class="btn" data-token="${o.token}">Approve change</button></p></div>`).join("") || `<div class="card"><span class="tag warn">No safe fix</span> ${esc(r.message)}</div>`;
    $$("[data-token]", m).forEach(b => b.onclick = () => act(b, async () => { await api("/pulse/approve", {token: b.dataset.token}); toast("Change applied and revalidated"); go("PULSE"); }));
  });
  $("#find", m).onclick = e => search(e.target);
  $$("[data-fix]", m).forEach(b => b.onclick = () => {
    const [person, slot] = b.dataset.fix.split("|");
    $("#kind", m).value = "person"; $("#slot", m).value = slot; fill(); $("#who", m).value = person;
    $("#who", m).value ? search(b) : toast("That person has no duty in this slot.", true);
  });
}

let tableName = "subjects", tablePage = 0, tableQuery = "";
async function dataView(m) {
  const tables = await api("/tables"), meta = tables.find(t => t.name === tableName);
  m.innerHTML = head("Dataset editor", "Edit any entry. Then regenerate so the schedule reflects your changes.",
      `<label class="btn ghost" style="margin:0;color:#fff;font-size:14px">⬆ Import ZIP / CSV<input id="up" type="file" accept=".zip,.csv" hidden></label><button class="btn ghost" id="win">Change exam window</button><button class="btn ghost" id="reset">Restore judges' data</button>`)
    + `<div class="card"><div class="bar"><select id="pick" aria-label="Table">${tables.map(t => `<option value="${t.name}" ${t.name === tableName ? "selected" : ""}>${t.name} (${t.count})</option>`).join("")}</select>
       <input id="q" placeholder="Search…" value="${esc(tableQuery)}"><button class="btn" id="add">+ Add row</button><a class="btn ghost" href="/api/export/${tableName}">Export CSV</a></div></div><div class="card" id="list"></div>`;
  const load = async () => {
    const r = await api(`/tables/${tableName}?page=${tablePage}&q=${encodeURIComponent(tableQuery)}`);
    const names = meta.columns.map(c => c[0]);
    $("#list", m).innerHTML = table([...names, ""], r.rows.map((row, i) => [...names.map(n => esc(String(row[n] ?? "").slice(0, 80))),
        `<span class="bar" style="flex-wrap:nowrap"><button class="btn small" data-edit="${i}">Edit</button><button class="btn ghost small" data-del="${row._id}">Delete</button></span>`]))
      + `<div class="bar" style="margin-top:12px"><button class="btn ghost small" id="prev" ${tablePage ? "" : "disabled"}>← Prev</button><span class="muted">${r.total} rows · page ${tablePage + 1}</span><button class="btn ghost small" id="next" ${(tablePage + 1) * 25 < r.total ? "" : "disabled"}>Next →</button></div>`;
    $$("[data-edit]", m).forEach(b => b.onclick = () => editRow(meta, r.rows[b.dataset.edit]));
    $$("[data-del]", m).forEach(b => b.onclick = () => confirm("Delete this row?") && act(b, async () => { await api(`/tables/${tableName}/${b.dataset.del}`, null, "DELETE"); toast("Deleted"); load(); }));
    $("#prev", m).onclick = () => { tablePage--; load(); };
    $("#next", m).onclick = () => { tablePage++; load(); };
  };
  $("#pick", m).onchange = e => { tableName = e.target.value; tablePage = 0; tableQuery = ""; go("Data"); };
  $("#q", m).oninput = e => { tableQuery = e.target.value; tablePage = 0; act(null, load); };
  $("#add", m).onclick = () => editRow(meta, null);
  $("#up", m).onchange = e => act(null, async () => {
    if (!confirm("Importing replaces the tables contained in the file. Continue?")) return;
    const f = new FormData(); f.append("file", e.target.files[0]);
    const r = await api("/import", f); toast("Imported: " + Object.keys(r.imported).join(", ")); go("Data");
  });
  $("#reset", m).onclick = e => confirm("Discard your edits and schedules?") && act(e.target, async () => { await api("/reset", {}); toast("Original data restored"); go("Data"); });
  $("#win", m).onclick = () => {
    modal(`<h2>Change exam window</h2><p class="muted">Rebuilds exam days, slots and availability. Rooms start as available. Feasibility is not guaranteed.</p><form id="wf">${field("start", "Start date", "", "date")}${field("days", "Calendar days", 14, "number")}<p style="margin-top:14px"><button class="btn">Rebuild</button></p></form>`);
    $("#wf").onsubmit = e => { e.preventDefault(); act(e.submitter, async () => { await api("/window", fields(e.target)); modal.close(); toast("Window rebuilt"); go("Data"); }); };
  };
  await load();
}

function editRow(meta, row) {
  modal(`<h2>${row ? "Edit" : "Add"} · ${meta.name}</h2><form id="ef">${meta.columns.map(([n, t]) => n === "content" || n === "body" ? `<label>${n}</label><textarea name="${n}" rows="5">${esc(row?.[n])}</textarea>` : field(n, n + (t === "n" ? " (optional)" : ""), row?.[n] ?? "")).join("")}<p style="margin-top:14px"><button class="btn">Save</button></p></form>`);
  $("#ef").onsubmit = e => {
    e.preventDefault();
    act(e.submitter, async () => { await api(`/tables/${meta.name}${row ? "/" + row._id : ""}`, fields(e.target), row ? "PUT" : "POST"); modal.close(); toast("Saved"); go("Data"); });
  };
}

async function mine(m) {
  const d = await api("/portal"), student = me.role === "student";
  const next = d.items.find(x => x.date >= d.today);
  const days = next ? Math.round((new Date(next.date) - new Date(d.today)) / 864e5) : 0;
  m.innerHTML = head(student ? "My exams" : "My duties", d.profile ? esc(`${d.profile.department}${d.profile.semester ? " · Semester " + d.profile.semester : " · " + d.profile.designation}${d.profile.requires_ground_floor ? " · Ground-floor accommodation recorded" : ""}`) : "")
    + (student && d.items.length ? `<p><button class="btn" id="ticket">🖨 Print hall ticket</button></p>` : "")
    + `<div class="grid"><div class="card stat"><b data-n="${d.items.length}">0</b><span class="muted">${student ? "exams" : "duties"}</span></div><div class="card stat"><b data-n="${days}">0</b><span class="muted">days to the next one</span></div></div>`
    + (d.items.length ? `<div class="time">${d.items.map((x, i) => `${x.gap != null ? `<p class="gap">${x.gap} free day${x.gap === 1 ? "" : "s"}${student ? ` · preferred ${x.target}` : ""} ${student && x.gap < x.target ? '<span class="tag warn">tight</span>' : ""}</p>` : ""}
      <div class="card event" style="animation-delay:${i * 90}ms"><h2>${student ? esc(x.exam_id + " · " + x.subject) : esc(x.role + " duty")}</h2><p>${x.date} · ${x.start_time}–${x.end_time}</p>
      <p><span class="tag">Room ${esc(x.room)}</span> ${student ? `<span class="tag ok">Seat ${esc(x.seat)}</span> <span class="tag">${x.credits} credits</span>` : `<button class="btn ghost small" data-cant="${x.slot_id}">I can't attend</button>`}</p></div>`).join("")}</div>`
      : '<div class="card muted">The exam schedule has not been published yet.</div>')
    + (d.requests.length ? `<div class="card"><h2>My reports</h2>${d.requests.map(r => `<p>${esc(r.slot_id)} <span class="tag">${esc(r.status)}</span></p>`).join("")}</div>` : "");
  if ($("#ticket", m)) $("#ticket", m).onclick = () => printTicket(me.reg_id, d.profile, d.items);
  $$("[data-cant]", m).forEach(b => b.onclick = () => { const note = prompt("Short reason (no medical details needed):"); if (note !== null) act(b, async () => { await api("/unavailable", {slot: b.dataset.cant, note}); toast("Sent to the exam office"); go("My duties"); }); });
}

async function notices(m) {
  const d = await api("/portal"), admin = me.role === "admin";
  m.innerHTML = head("Notice board", "Examination news, events and syllabus announcements.")
    + (admin ? `<form class="card" id="nf"><h2>New notice</h2><div class="bar"><input name="title" placeholder="Title" required><select name="category"><option>Exam</option><option>Event</option><option>Syllabus</option><option>General</option></select><input name="audience" value="all" aria-label="Audience: all, students, faculty or department code"><input name="publish_date" type="date" aria-label="Publish date"></div><label>Message (audience: all, students, faculty or a department code)</label><textarea name="body" required></textarea><p style="margin-top:12px"><button class="btn">Post</button></p></form>` : "")
    + d.notices.map((n, i) => `<div class="card slot" style="animation-delay:${i * 60}ms"><span class="tag">${esc(n.category)}</span> ${n.publish_date > d.today ? '<span class="tag warn">scheduled</span>' : ""} <span class="muted">${esc(n.publish_date)} · ${esc(n.audience)}</span><h2 style="margin-top:8px">${esc(n.title)}</h2><p>${esc(n.body)}</p></div>`).join("");
  if (admin) $("#nf", m).onsubmit = e => { e.preventDefault(); act(e.submitter, async () => { await api("/notices", fields(e.target)); toast("Notice saved"); go("Notices"); }); };
}

async function openDoc(id) {
  const d = await api("/document/" + encodeURIComponent(id));
  modal(`<h2>${esc(d.title)}</h2><p class="muted">${esc(d.course)}</p><p class="answer">${esc(d.text)}</p>`);
}
const docButtons = list => list.map(s => s.id === "schedule" ? `<span class="tag">${esc(s.title)}</span>` : `<button class="btn ghost small" data-doc="${esc(s.id)}">📄 ${esc(s.title)}</button>`).join("");
const wireDocs = el => $$("[data-doc]", el).forEach(b => b.onclick = () => act(b, () => openDoc(b.dataset.doc)));

async function resources(m) {
  const d = await api("/portal"), names = Object.fromEntries(d.subjects.map(s => [s.exam_id, s]));
  m.innerHTML = head("Study resources", "Organised by semester and subject.", '<input id="find" placeholder="Search resources">')
    + (me.role !== "student" ? `<form class="card" id="rf"><h2>Upload</h2><div class="bar"><input name="title" placeholder="Title" required><input name="exam_id" placeholder="Course ID (blank = general)"><input name="unit" placeholder="Unit"><input name="file" type="file" accept=".txt,.md,.pdf"></div><label>…or paste text</label><textarea name="content"></textarea><p style="margin-top:12px"><button class="btn">Add resource</button></p></form>` : "")
    + `<div class="two">${d.resources.map(r => { const s = names[r.exam_id]; return `<div class="card slot" data-text="${esc((r.title + r.exam_id + r.unit).toLowerCase())}"><span class="tag">${s ? esc(`Sem ${s.semester} · ${r.exam_id}`) : "General"}</span> <span class="muted">${esc(r.unit)}</span><h2 style="margin-top:8px">${esc(r.title)}</h2><p class="muted">${esc(r.content.slice(0, 120))}…</p><p style="margin-top:10px">${docButtons([{id: r.resource_id, title: "Open"}])}</p></div>`; }).join("")}</div>`;
  $("#find", m).oninput = e => $$("[data-text]", m).forEach(c => c.hidden = !c.dataset.text.includes(e.target.value.toLowerCase()));
  wireDocs(m);
  if ($("#rf", m)) $("#rf", m).onsubmit = e => { e.preventDefault(); act(e.submitter, async () => { await api("/resources", new FormData(e.target)); toast("Resource added"); go("Resources"); }); };
}

function drawGraph(box, g) {
  const W = 900, H = 460, pos = {inst: [W / 2, H / 2]};
  const kids = id => g.edges.filter(e => e[1] === id).map(e => e[0]);
  const place = (id, from, to, depth) => {
    const list = kids(id);
    list.forEach((k, i) => {
      const a = from + (to - from) * (i + .5) / list.length;
      pos[k] = [W / 2 + Math.cos(a) * depth * 125, H / 2 + Math.sin(a) * depth * 68];
      place(k, a - (to - from) / list.length / 2, a + (to - from) / list.length / 2, depth + 1);
    });
  };
  place("inst", 0, Math.PI * 2, 1);
  const colour = {root: "#7c6cff", department: "#22d3ee", course: "#fbbf24", document: "#34d399"};
  box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%">${g.edges.map(([a, b]) => pos[a] && pos[b] ? `<line x1="${pos[a][0]}" y1="${pos[a][1]}" x2="${pos[b][0]}" y2="${pos[b][1]}"/>` : "").join("")}
    ${g.nodes.filter(n => pos[n.id]).map((n, i) => `<g style="animation-delay:${i * 50}ms" ${n.type === "document" ? `data-doc="${esc(n.id)}"` : ""}><circle cx="${pos[n.id][0]}" cy="${pos[n.id][1]}" r="10" fill="${colour[n.type]}"/><text x="${pos[n.id][0]}" y="${pos[n.id][1] + 23}" text-anchor="middle">${esc(n.label.slice(0, 26))}</text></g>`).join("")}</svg>`;
  wireDocs(box);
}

async function assistantView(m) {
  m.innerHTML = head("Ask ExamSync", "Answers come from documents you are allowed to see. Nothing you type is saved.")
    + `<form class="card" id="af"><div class="bar"><input name="question" placeholder="e.g. When are my exams?  What is in CSE101 unit 3?" required><button class="btn">Ask</button></div></form><div id="out"></div><div class="card"><h2>Knowledge map</h2><p class="muted">Click a green node to open the source.</p><div id="graph"></div></div>`;
  $("#af", m).onsubmit = e => {
    e.preventDefault();
    act(e.submitter, async () => {
      $("#out", m).innerHTML = '<div class="loader"></div>';
      const r = await api("/ask", fields(e.target));
      $("#out", m).innerHTML = `<div class="card"><p class="answer">${esc(r.answer)}</p><p class="muted" style="margin:12px 0 6px">Sources · mode: ${esc(r.mode)}</p><div class="bar">${docButtons(r.sources) || "none"}</div>${r.related.length ? `<p class="muted" style="margin:12px 0 6px">Related</p><div class="bar">${docButtons(r.related)}</div>` : ""}</div>`;
      wireDocs($("#out", m));
    });
  };
  drawGraph($("#graph", m), await api("/graph"));
}

const VIEWS = {"Overview": overview, "Schedule": scheduleView, "PULSE": pulse, "Data": dataView, "My exams": mine, "My duties": mine, "Notices": notices, "Resources": resources, "Assistant": assistantView};
