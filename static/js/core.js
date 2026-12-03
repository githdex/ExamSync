/* Shared helpers: safe HTML, API calls, toasts, modal and navigation. */
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const hue = s => [...String(s)].reduce((a, c) => a * 31 + c.charCodeAt(0), 7) % 360;
let me = null, page = "";

async function api(path, body, method) {
  const form = body instanceof FormData;
  const res = await fetch("/api" + path, {
    method: method || (body ? "POST" : "GET"),
    headers: {"X-ExamSync": "1", ...(body && !form ? {"Content-Type": "application/json"} : {})},
    body: form ? body : body ? JSON.stringify(body) : undefined
  });
  const data = await res.json().catch(() => ({error: "Server error"}));
  if (!res.ok) { if (res.status === 401 && me) { me = null; showLogin(); } throw new Error(data.error); }
  return data;
}

function toast(text, bad) {
  const t = document.createElement("div");
  t.className = "note" + (bad ? " bad" : "");
  t.textContent = text;
  $("#toasts").append(t);
  setTimeout(() => t.remove(), bad ? 7000 : 3500);
}

/* run an action with a busy button and readable errors */
async function act(button, work) {
  if (button) button.disabled = true;
  try { await work(); } catch (e) { toast(e.message, true); }
  if (button) button.disabled = false;
}

function modal(html) {
  const m = $("#modal");
  m.innerHTML = html + '<p style="margin-top:14px"><button class="btn ghost" onclick="modal.close()">Close</button></p>';
  if (!m.open) m.showModal();
}
modal.close = () => $("#modal").close();

function countUp(root) {
  $$("[data-n]", root).forEach(el => {
    const end = +el.dataset.n, t0 = performance.now();
    const step = t => {
      const k = Math.min(1, (t - t0) / 900);
      el.textContent = Math.round(end * (1 - (1 - k) ** 3)).toLocaleString();
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  });
}

const MENU = {
  admin: ["Overview", "Schedule", "Analytics", "PULSE", "Hall tickets", "Data", "Calendar", "Notices", "Resources", "Assistant"],
  faculty: ["My duties", "Calendar", "Notices", "Resources", "Assistant"],
  student: ["My exams", "Calendar", "Notices", "Resources", "Assistant"]
};

async function go(name) {
  page = name;
  $$("nav button[data-page]").forEach(b => b.classList.toggle("on", b.dataset.page === name));
  const main = document.createElement("main");
  main.innerHTML = '<div class="loader"></div>';
  $("main").replaceWith(main);
  try { await VIEWS[name](main); countUp(main); }
  catch (e) { main.innerHTML = `<div class="card">${esc(e.message)}</div>`; }
}

const ICONS = {
  "Overview": "M3 3h7v7H3zM14 3h7v7h-7zM14 14h7v7h-7zM3 14h7v7H3z",
  "Schedule": "M4 5h16v16H4zM4 10h16M8 3v4M16 3v4",
  "Analytics": "M4 20V10M10 20V4M16 20v-7M22 20H2",
  "PULSE": "M2 12h4l3-8 5 16 3-8h5",
  "Hall tickets": "M3 7h18v4a2 2 0 000 4v3H3v-3a2 2 0 000-4zM14 7v11",
  "Data": "M4 6c0-4 16-4 16 0s-16 4-16 0v12c0 4 16 4 16 0V6M4 12c0 4 16 4 16 0",
  "Calendar": "M4 5h16v16H4zM4 10h16M8 14h2M14 14h2",
  "Notices": "M6 9a6 6 0 0112 0c0 7 3 7 3 8H3c0-1 3-1 3-8M10 21h4",
  "Resources": "M4 4h6l2 3 2-3h6v15h-6l-2 2-2-2H4zM12 7v14",
  "Assistant": "M4 4h16v12H9l-5 5zM8 9h8M8 12h5"
};
ICONS["My exams"] = ICONS["My duties"] = ICONS["Hall tickets"];
const icon = n => `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICONS[n]}"/></svg>`;

function setTheme(theme) {
  document.documentElement.dataset.bsTheme = theme;
  try { localStorage.setItem("theme", theme); } catch {}
}
const toggleTheme = () => setTheme(document.documentElement.dataset.bsTheme === "dark" ? "light" : "dark");
try { setTheme(localStorage.getItem("theme") || "light"); } catch { setTheme("light"); }

function showApp() {
  $("#app").innerHTML = `<div class="shell"><nav><div class="logo"><span class="mark">E</span>ExamSync</div>
    ${MENU[me.role].map(p => `<button data-page="${p}">${icon(p)}<span>${p}</span></button>`).join("")}</nav>
    <div class="content"><header><div><b>${esc(me.institution)}</b><span class="muted"> · Examination Intelligence</span></div>
    <div class="bar"><button class="btn ghost small" onclick="toggleTheme()">◐ Theme</button><span class="avatar">${esc(me.reg_id.slice(0, 2).toUpperCase())}</span>
    <span class="who"><b>${esc(me.reg_id)}</b><br><span class="muted">${esc(me.role)}</span></span><button class="btn ghost small" id="out">Sign out</button></div></header><main></main></div></div>`;
  $$("nav button[data-page]").forEach(b => b.onclick = () => go(b.dataset.page));
  $("#out").onclick = async () => { await api("/logout", {}); me = null; showLogin(); };
  go(MENU[me.role][0]);
}

async function start() {
  try { me = await api("/me"); showApp(); } catch { showLogin(); }
}
