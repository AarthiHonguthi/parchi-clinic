"use strict";
/* The clinic's dashboard. One workspace per role: compounder, doctor, pharmacist.
   The patient's phone is a separate demo page (/phone), never part of this dashboard. */

const DOSES = ["1-0-1", "1-0-0", "0-1-0", "0-0-1", "1-1-0", "0-1-1", "1-1-1", "SOS"];
const TIMINGS = ["after food", "before food", "empty stomach", "at bedtime"];
const LAST_RX = /pichli baar|pichhli baar|pichli bar|last time|pehle kya diya/i;
const REFER_RX = /\brefer\b/i;

const ROLES = {
  compounder: {
    title: "Compounder", tint: "t-blue", icon: "userPlus", blurb: "Front desk: registers patients and asks for consent.",
    nav: [["dashboard", "Dashboard", "home"], ["schedule", "Schedule", "calendar"], ["register", "Register patient", "userPlus"],
      ["followups", "Follow-ups", "calendar"], ["reminders", "Reminders", "bell"], ["referrals", "Referrals", "send"], ["patients", "Patients", "users"]],
  },
  doctor: {
    title: "Doctor", tint: "t-brand", icon: "steth", blurb: "Talks to the patient, checks the draft, approves.",
    nav: [["dashboard", "Dashboard", "home"], ["schedule", "Schedule", "calendar"], ["consult", "Consultation", "steth"], ["patients", "Patients", "users"], ["reminders", "Reminders", "bell"], ["shelf", "Clinic shelf", "shelf"]],
  },
  pharmacist: {
    title: "Pharmacist", tint: "t-violet", icon: "pill", blurb: "Packs approved prescriptions and keeps stock right.",
    nav: [["dashboard", "Dashboard", "home"], ["packing", "Packing", "package"], ["shelf", "Shelf and stock", "shelf"], ["ledger", "Stock log", "list"]],
  },
};

const S = { role: null, page: "dashboard", visitId: null, speaker: "Doctor", shelf: [], rec: null, health: null };

const staffName = (role) => (S.me && S.me.role === role ? S.me.name : S.health?.staff?.find((s) => s.role === role)?.name) || ROLES[role].title;
const firstName = (role) => staffName(role).replace(/^Dr\.?\s*/, "");
const greeting = () => { const h = new Date().getHours(); return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening"; };
const today = () => new Date().toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" });
const view = () => $("#view");

// ---------- shell ----------
function go(page, extra = {}) {
  if (S.rec) { S.rec(); S.rec = null; }
  Object.assign(S, extra, { page });
  location.hash = `${S.role}/${page}`;
  draw();
}

function shell() {
  const r = ROLES[S.role];
  $("#nav").innerHTML = r.nav.map(([id, label, ic]) => `<a data-page="${id}" class="${S.page === id ? "on" : ""}">${icon(ic)}<span>${label}</span><span class="count" data-count="${id}" hidden></span></a>`).join("");
  $$("#nav a").forEach((a) => (a.onclick = () => { document.body.classList.remove("nav-open"); go(a.dataset.page); }));
  counts(S.counts || {});
  $("#menu").onclick = () => document.body.classList.toggle("nav-open");
  $("#backdrop").onclick = () => document.body.classList.remove("nav-open");
  $("#who").innerHTML = `${avatar(staffName(S.role))}<div style="min-width:0"><b>${esc(staffName(S.role))}</b><span class="muted">${r.title} · ${esc(S.me?.staff_id || "")}</span></div>
    <button class="icon-btn" id="switch" title="Sign out" style="margin-left:auto">${icon("logout")}</button>`;
  $("#switch").onclick = async () => {
    if (S.rec) { S.rec(); S.rec = null; }
    await api("POST", "/api/auth/logout");
    location.replace("/login");
  };
  $("#page-title").textContent = r.nav.find(([id]) => id === S.page)?.[1] || "Dashboard";
  // WhatsApp and real reminder calls are optional (the in-app patient phone is the channel), so
  // they are not flagged here.
  const missing = Object.entries(S.health.keys).filter(([k, ok]) => !ok && !["whatsapp", "reminder_calls"].includes(k)).map(([k]) => k.replace(/_/g, " "));
  $("#status").innerHTML = !navigator.onLine
    ? `<span class="pill-status bad">Offline. Changes will sync when the internet is back.</span>`
    : missing.length
      ? `<span class="pill-status warn" title="Using fallbacks: browser speech, rule parser, browser voice">Key not set: ${esc(missing.join(", "))}</span>`
      : "";
}

function counts(map) {
  S.counts = { ...(S.counts || {}), ...map };
  Object.entries(map).forEach(([page, n]) => {
    const el = $(`[data-count="${page}"]`);
    if (el) { el.hidden = !n; el.textContent = n; }
  });
}

// The sidebar badges for this role, fetched fresh on every page so they never go missing.
async function refreshCounts() {
  try {
    if (S.role === "doctor") counts({ consult: (await api("GET", "/api/queue")).length });
    else if (S.role === "pharmacist") counts({ packing: (await api("GET", "/api/pharmacy/packing")).length });
    else if (S.role === "compounder") {
      const [fu, refs] = await Promise.all([api("GET", "/api/followups"), api("GET", "/api/referrals")]);
      counts({ followups: fu.needs_booking.length, referrals: refs.filter((r) => r.status === "needs_consent").length });
    }
  } catch { /* badges are a hint; the page itself still loads */ }
}

async function draw() {
  shell();
  refreshCounts();
  view().classList.toggle("wide", S.page === "schedule");
  const pages = {
    compounder: { dashboard: compounderHome, schedule: schedulePage, register: registerPage, followups: followupsPage, reminders: remindersPage, referrals: referralsPage, patients: patientsPage },
    doctor: { dashboard: doctorHome, schedule: schedulePage, consult: consultPage, patients: patientsPage, reminders: remindersPage, shelf: shelfPage, patient: patientPage },
    pharmacist: { dashboard: pharmacistHome, packing: packingPage, shelf: shelfPage, ledger: ledgerPage, patient: patientPage },
  }[S.role];
  try { await (pages[S.page] || pages.dashboard)(); } catch (e) { view().innerHTML = `<div class="card empty">${icon("alert")}${esc(e.message)}</div>`; }
}

// ---------- shared widgets ----------
const statCard = (n, label, ic, tint, sub = "") => `<div class="card stat"><span class="ic ${tint}">${icon(ic)}</span>
  <div><div class="num">${n}</div><div class="lbl">${label}</div>${sub ? `<div class="muted">${sub}</div>` : ""}</div></div>`;

const hero = (title, text, buttons, badge) => `<div class="card hero"><span class="hero-art"></span><span class="hero-badge">${icon(badge)}</span>
  <h2>${title}</h2><p>${text}</p>
  <div class="meta"><span>${icon("calendar")}${today()}</span><span>${icon("home")}${esc(S.health.clinic?.name || "")}</span></div>
  <div class="row">${buttons}</div></div>`;

const empty = (ic, text) => `<div class="empty">${icon(ic)}${text}</div>`;

// Staff see two states only: still with the doctor, or done (approved or given).
const stateBadge = (s) => (["approved", "given"].includes(s) ? '<span class="badge green">Done</span>' : '<span class="badge blue">In queue</span>');

/* Patients with a shared real recording (doctor only; nobody else gets the list). */
let REAL = null;
async function loadReal() {
  if (!REAL) REAL = api("GET", "/api/samples").then((l) => l).catch(() => []);
  return REAL;
}
let REAL_NAMES = new Set();
const isReal = (name) => REAL_NAMES.has((name || "").toLowerCase());
const realTag = (name) => (isReal(name) ? `<span class="badge real" title="Real doctor-patient recording">${icon("play")}<span>Real recording</span></span>` : "");
async function markReal() {
  REAL_NAMES = new Set((await loadReal()).map((x) => x.patient.toLowerCase()));
}

// plain: just the waiting patients, no doctor or state pills (the doctor's own consult screen).
function queueList(q, onClick, plain = false) {
  if (!q.length) return empty("clock", "Nobody is waiting.");
  return q.map((v, n) => `<div class="item ${onClick ? "click" : ""} ${v.id === S.visitId ? "sel" : ""} ${isReal(v.name) ? "real" : ""}" data-visit="${v.id}" data-find="${findKey(v.name, v.phone)}">
    <span class="packet" style="background:#e8efff;color:#2563eb">${n + 1}</span>${avatar(v.name || v.phone, "sm")}
    <div class="t"><b>${esc(v.name || v.phone)}</b><span class="muted">${esc([v.age, v.sex].filter(Boolean).join(" · "))} · ${esc(v.phone)}</span>${v.reason ? `<span class="muted reason" title="${esc(v.reason)}">${esc(v.reason)}</span>` : ""}</div>
    <span class="spacer"></span>${plain ? "" : `${realTag(v.name)}${v.doctor ? `<span class="badge">${esc(v.doctor)}</span>` : ""}${v.followup ? '<span class="badge green">Free follow-up</span>' : ""}${stateBadge(v.state)}`}</div>`).join("");
}

// ---------- compounder ----------
async function compounderHome() {
  const [st, q, people, fu, refs] = await Promise.all([api("GET", "/api/stats"), api("GET", "/api/queue"), api("GET", "/api/patients"),
    api("GET", "/api/followups"), api("GET", "/api/referrals")]);
  counts({ register: 0, followups: fu.needs_booking.length, referrals: refs.filter((r) => r.status === "needs_consent").length });
  view().innerHTML = `<div class="grid" style="gap:18px">
    <div class="grid g-hero">
      ${hero(`${greeting()}, <span>${esc(firstName("compounder"))}</span>`, "Phone and name together are the patient: one family phone can hold several patients. Ask for consent once, and nothing is recorded until they say yes.",
        `<button class="btn lg" id="h-reg">${icon("userPlus")} Register patient</button>`, "userPlus")}
      <div class="card"><div class="card-h"><h2>Waiting for the doctor</h2><span class="badge blue">${q.length}</span></div>${queueList(q.slice(0, 4))}
        ${q.length > 4 ? `<a class="link" id="h-more" style="display:block;margin-top:10px">+ ${q.length - 4} more waiting · see all patients</a>` : ""}</div>
    </div>
    <div class="grid g-stats">
      ${statCard(st.registered_today, "New patients today", "userPlus", "t-blue")}
      ${statCard(st.waiting + st.in_consultation, "In queue", "clock", "t-yellow")}
      ${statCard(st.approved_today, "Done today", "checkCircle", "t-green")}
      ${statCard(st.patients, "Patients on record", "users", "t-violet")}
    </div>
    <div class="card"><div class="card-h"><h2>Recent patients</h2><a id="all">View all</a></div>${patientRows(people.slice(0, 5))}</div>
    <div class="card" id="hosp-info"></div>
  </div>`;
  api("GET", "/api/auth/hospital").then((h) => {
    $("#hosp-info").innerHTML = `<div class="card-h"><h2>${esc(h.name)}</h2><span class="badge blue">${esc(h.id)}</span></div>
      <p class="muted" style="margin:0">New staff join with Hospital ID <b>${esc(h.id)}</b> and join code <b>${esc(h.join_code)}</b>.
      Other hospitals refer patients to you with the Hospital ID.</p>`;
  }).catch(() => {});
  $("#h-reg").onclick = () => go("register");
  const allPatients = () => { if (S.plog) S.plog.tab = "all"; go("patients"); };
  $("#all").onclick = allPatients;
  if ($("#h-more")) $("#h-more").onclick = allPatients;
}

async function registerPage() {
  const q = await api("GET", "/api/queue");
  view().innerHTML = `<div class="grid g-main">
    <div>
      <div class="card"><div class="card-h"><h2>Register patient</h2></div>
        <label>Phone number</label><input id="c-phone" inputmode="numeric" maxlength="14" placeholder="Type the patient's 10-digit mobile number" autofocus>
        <div class="grid" style="grid-template-columns:2fr 1fr 1fr;gap:12px">
          <div><label>Name</label><input id="c-name"></div>
          <div><label>Age</label><input id="c-age" inputmode="numeric"></div>
          <div><label>Sex</label><select id="c-sex"><option></option><option>F</option><option>M</option><option>Other</option></select></div>
        </div>
        <label style="margin-top:12px">Patient's language <span class="muted">(voice note and messages)</span></label>
        <select id="c-lang"><option value="hi">Hindi</option><option value="te">Telugu</option><option value="en">English</option></select>
        <label style="margin-top:12px">Medicine reminders <span class="muted">(ask: "How should we remind you to take your medicine?")</span></label>
        <select id="c-remind">${REMIND_OPTIONS.map(([v, l]) => `<option value="${v}">${l}</option>`).join("")}</select>
        <div id="c-times" hidden style="margin-top:10px">
          <div class="muted" style="margin-bottom:6px">At what time? Ask: "Subah, dopahar aur raat ki dawai kab lete hain?"</div>
          ${timeInputs("c-t", DEFAULT_TIMES)}
        </div>
        <div style="margin-top:18px"><button class="btn lg" id="c-go">${icon("userPlus")} Register</button></div>
      </div>
      <div id="c-result" style="margin-top:18px"></div>
    </div>
    <div class="card"><div class="card-h"><h2>Doctor's queue</h2><span class="badge blue">${q.length}</span></div>${queueList(q)}</div>
  </div>`;
  $("#c-go").onclick = async () => {
    try {
      const r = await api("POST", "/api/patients/register", {
        phone: $("#c-phone").value.replace(/\s/g, ""), name: $("#c-name").value || null,
        age: $("#c-age").value ? Number($("#c-age").value) : null, sex: $("#c-sex").value || null,
        language: $("#c-lang").value || "hi",
      });
      const mode = $("#c-remind").value;
      if (mode !== "none" || r.patient.reminder_mode !== "none") {
        r.patient = await api("PUT", `/api/patients/${r.patient.id}/reminders`, { mode, times: readTimes("c-t") });
      }
      registered(r);
    } catch (e) { toast(e.message); }
  };
  // A block body: an on* handler that returns false cancels the key, so no digit could be typed.
  $("#c-phone").onkeydown = (e) => { if (e.key === "Enter") $("#c-go").click(); };
  $("#c-remind").onchange = (e) => { $("#c-times").hidden = e.target.value === "none"; };
}

// The consent question in the patient's own language, with a reading aid for the front desk.
const CONSENT_ASK = {
  hi: { q: "Kya hum aapki parchi record kar sakte hain?", yes: "Haan, yes", no: "Nahi, no" },
  te: { q: "మీ పర్చీ కోసం రికార్డ్ చేయవచ్చా?", say: "Mee parchi kosam record cheyavachchaa?", yes: "అవును, yes", no: "వద్దు, no" },
  kn: { q: "ನಿಮ್ಮ ಪರ್ಚಿಗಾಗಿ ರೆಕಾರ್ಡ್ ಮಾಡಬಹುದೇ?", say: "Nimma parchigaagi record maadabahude?", yes: "ಹೌದು, yes", no: "ಬೇಡ, no" },
  en: { q: "May we record this visit for your parchi?", yes: "Yes", no: "No" },
};

function registered(r) {
  const p = r.patient;
  const ask = CONSENT_ASK[p.language] || CONSENT_ASK.hi;
  $("#c-result").innerHTML = `<div class="card">
    <div class="row">${avatar(p.name || p.phone)}<div><b style="font-size:16px">${esc(p.name || p.phone)}</b><div class="muted">${r.new ? "New patient" : "Returning patient"} · ${esc(p.phone)}</div></div></div>
    ${r.last ? `<p class="muted" style="margin:12px 0 0">Last visit: ${esc(r.last.complaints || "")} · ${r.last.items.map((i) => esc(i.brand)).join(", ")}</p>` : ""}
    ${r.needs_consent
      ? `<div style="margin-top:16px"><div class="muted">Ask the patient:</div><div class="consent">"${esc(ask.q)}"</div>
         ${ask.say ? `<div class="muted" style="margin:-4px 0 10px">Say: ${esc(ask.say)}</div>` : ""}
         <div class="row"><button class="btn lg" id="c-yes">${icon("check")} ${esc(ask.yes)}</button><button class="btn lg ghost" id="c-no">${esc(ask.no)}</button></div>
         <p class="muted">Without a yes, nothing is recorded.</p></div>`
      : `<div style="margin-top:16px"><button class="btn lg" id="c-queue">${icon("arrow")} Send to the doctor's queue</button></div>`}
  </div>`;
  if (r.needs_consent) {
    $("#c-yes").onclick = async () => { await api("POST", `/api/patients/${p.id}/consent`, { yes: true }); chooseDoctor(p); };
    $("#c-no").onclick = () => toast("Okay. This visit will not be recorded.");
  } else $("#c-queue").onclick = () => chooseDoctor(p);
}

// The compounder writes the problem; Parchi suggests the specialization (AI, else keywords) and
// shows only the doctors who have it. The compounder picks one; the patient joins that queue.
function chooseDoctor(p) {
  let chosen = null;
  const card = $("#c-result .card");
  // The consent question (or the queue button) is done; the doctor step replaces it.
  const step = card.querySelector("#c-yes, #c-queue");
  if (step) step.closest('div[style*="margin-top:16px"]').outerHTML = "";
  card.insertAdjacentHTML("beforeend", `<div id="c-doc" style="margin-top:18px;border-top:1px solid var(--line);padding-top:16px">
    <div class="muted" style="margin-bottom:6px">${icon("check")} Consent recorded</div>
    <label for="c-problem">What is the problem? <span class="muted">(in the patient's words is fine)</span></label>
    <textarea id="c-problem" rows="2" placeholder="e.g. skin rash and itching for a week"></textarea>
    <div style="margin-top:10px"><button class="btn" id="c-find">${icon("steth")} Find the right doctor</button></div>
    <div id="c-docs"></div></div>`);
  $("#c-problem").focus();
  const opt = (d) => `<button type="button" class="doc-opt" data-doc="${d.id}">${avatar(d.name, "sm")}
    <span class="t"><b>${esc(d.name)}</b><span class="muted">${d.login ? `${esc(d.login)} · ` : ""}${esc(d.specialization || "Doctor")}</span></span></button>`;
  const send = async () => {
    try {
      const v = await api("POST", `/api/patients/${p.id}/queue`, { doctor_id: chosen.id, reason: $("#c-problem").value || null });
      toast(`Token ${v.token} with ${chosen.name}. Appointment slip sent to ${v.slip === "whatsapp" ? "WhatsApp" : "the patient's phone"}.`, 4000);
      go("register");
    } catch (e) { toast(e.message); }
  };
  const bind = (all) => {
    $$("#c-docs .doc-opt").forEach((b) => (b.onclick = () => {
      chosen = all.find((d) => d.id === Number(b.dataset.doc));
      $$("#c-docs .doc-opt").forEach((x) => x.classList.toggle("on", x === b));
      const s = $("#c-send");
      s.disabled = false;
      s.innerHTML = `${icon("arrow")} Send to ${esc(chosen.name)}'s queue`;
    }));
  };
  $("#c-find").onclick = async () => {
    const problem = $("#c-problem").value.trim();
    if (!problem) return toast("Write the patient's problem first");
    const b = $("#c-find");
    b.disabled = true;
    b.textContent = "Finding...";
    try {
      const r = await api("POST", "/api/doctors/suggest", { problem });
      const all = [...r.doctors, ...r.others];
      // A suggested specialty with no doctor here is shown as missing, so the front desk can
      // send the patient to a General Physician or refer them to another hospital.
      const has = (s) => r.doctors.some((d) => d.specialization === s);
      const missing = r.specialties.filter((s) => !has(s));
      $("#c-docs").innerHTML = `<p class="muted" style="margin:14px 0 4px">Suggested ${r.source === "ai" ? "by AI" : "by keywords"}:
          ${r.specialties.map((x) => `<span class="spec-chip${has(x) ? "" : " off"}">${esc(x)}</span>`).join("")}</p>
        ${missing.length ? `<p class="muted" style="margin:0 0 8px">No ${esc(missing.join(" or "))} at this hospital. Showing who can see the patient here; you can also refer them from Referrals.</p>` : ""}
        ${r.doctors.length ? `<div class="doc-pick">${r.doctors.map(opt).join("")}</div>` : `<p class="muted">No doctor here has that specialization.</p>`}
        ${r.others.length ? `<details style="margin-top:10px"><summary class="muted" style="cursor:pointer">Other doctors (${r.others.length})</summary>
          <div class="doc-pick">${r.others.map(opt).join("")}</div></details>` : ""}
        <div style="margin-top:16px"><button class="btn lg" id="c-send" disabled>${icon("arrow")} Pick a doctor</button></div>`;
      bind(all);
      $("#c-send").onclick = send;
    } catch (e) { toast(e.message); }
    b.disabled = false;
    b.innerHTML = `${icon("steth")} Find the right doctor`;
  };
  $("#c-problem").onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#c-find").click(); } };
}

// Search by patient name or phone. One box per page. Each row carries data-find (its name and phone);
// the query lives in S.q, so a re-render (tab switch, the 3 s reminders refresh) keeps it.
const findKey = (...parts) => esc(parts.filter(Boolean).join(" ").toLowerCase());
const searchBox = (key) => `<div class="search-box">${icon("search")}<input type="search" data-search="${key}" value="${esc((S.q || {})[key] || "")}"
    placeholder="Search patient name or phone" aria-label="Search patient name or phone"><span class="muted" data-search-none hidden>No patient matches.</span></div>`;
function applySearch(key) {
  const q = ((S.q || {})[key] || "").trim().toLowerCase();
  let shown = 0;
  $$("[data-find]").forEach((el) => {
    el.hidden = Boolean(q) && !el.dataset.find.includes(q);
    if (!el.hidden) shown += 1;
  });
  $$("[data-find-group]").forEach((g) => { g.hidden = Boolean(q) && !$$("[data-find]", g).some((el) => !el.hidden); });
  $$("[data-search-none]").forEach((n) => { n.hidden = !q || shown > 0; });
}
function bindSearch() {
  $$("[data-search]").forEach((inp) => {
    const key = inp.dataset.search;
    inp.oninput = () => {
      S.q = S.q || {};
      S.q[key] = inp.value;
      applySearch(key);
    };
    applySearch(key);
  });
}

function patientRows(people) {
  if (!people.length) return empty("users", "No patients yet.");
  const sum = S.summ || {};
  const showSum = S.role === "doctor";
  return `<table><tr><th>Patient</th><th>Phone</th><th>Visits</th><th>Last visit</th><th>Last complaint</th>${showSum ? "<th>Medicine summary</th>" : ""}</tr>
    ${people.map((p) => `<tr class="${canOpen() ? "click-row" : ""} ${isReal(p.name) ? "real" : ""}" data-patient="${p.id}" data-find="${findKey(p.name, p.phone)}"><td><div class="row" style="flex-wrap:nowrap">${avatar(p.name || p.phone, "sm")}<b>${esc(p.name || "Unnamed")}</b>${realTag(p.name)}
      <span class="muted">${esc([p.age, p.sex].filter(Boolean).join(" · "))}</span></div></td><td>${esc(p.phone)}</td><td>${p.visits}</td>
      <td class="muted">${p.last_visit ? when(p.last_visit) : "–"}</td><td class="muted">${esc(p.last_complaint || "")}</td>${showSum ? `<td>${sum[p.id] ? `<a href="${esc(sum[p.id])}" target="_blank" rel="noopener" data-sum>Open</a>` : '<span class="muted">–</span>'}</td>` : ""}</tr>`).join("")}</table>`;
}

const canOpen = () => ["doctor", "pharmacist"].includes(S.role);
const istDay = (ts) => (ts ? ymd(new Date(ts.replace(" ", "T") + "Z")) : "");

// Patients page: everyone on record, or the done visits day by day for a chosen date range.
const fromYmd = (s) => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
const LOG_PRESETS = {
  today: ["Today", () => [day0(new Date()), day0(new Date())]],
  yesterday: ["Yesterday", () => [addDays(day0(new Date()), -1), addDays(day0(new Date()), -1)]],
  week: ["Last 7 days", () => [addDays(day0(new Date()), -6), day0(new Date())]],
  month: ["This month", () => { const t = day0(new Date()); return [new Date(t.getFullYear(), t.getMonth(), 1), t]; }],
};

async function patientsPage() {
  const L = S.plog || (S.plog = { tab: "all", preset: "today", range: LOG_PRESETS.today[1]() });
  const tabs = `<div class="seg"><button data-tab="all" class="${L.tab === "all" ? "on" : ""}">All patients</button>
    <button data-tab="days" class="${L.tab === "days" ? "on" : ""}">Visits by day</button></div>`;
  if (L.tab === "days") return visitLog(tabs);
  const [people] = await Promise.all([api("GET", "/api/patients"), S.role === "doctor" ? markReal() : null]);
  S.summ = S.role === "doctor" ? await api("GET", "/api/patient-summaries").catch(() => ({})) : {};
  view().innerHTML = `<div class="grid" style="gap:14px"><div class="row">${tabs}<span class="spacer"></span>${searchBox("patients")}</div>
    <div class="card"><div class="card-h"><h2>All patients</h2><span class="badge">${people.length}</span>
    ${canOpen() ? '<span class="muted" style="margin-left:auto">Click a patient to see their history</span>' : ""}</div>${patientRows(people)}</div></div>`;
  bindPatientTabs();
  bindSearch();
  $$("[data-sum]").forEach((a) => (a.onclick = (e) => e.stopPropagation()));
  if (canOpen()) $$("[data-patient]").forEach((tr) => (tr.onclick = () => go("patient", { patientId: Number(tr.dataset.patient) })));
}

function bindPatientTabs() {
  $$("[data-tab]").forEach((b) => (b.onclick = () => { S.plog.tab = b.dataset.tab; patientsPage(); }));
}

async function visitLog(tabs) {
  const L = S.plog;
  const [from, to] = L.range;
  let rows = [];
  let err = "";
  try {
    rows = await api("GET", `/api/visit-log?start=${encodeURIComponent(from.toISOString())}&end=${encodeURIComponent(addDays(to, 1).toISOString())}`);
  } catch (e) { err = e.message; }
  // Group by the local (IST) day the visit was approved, newest day first.
  const byDay = new Map();
  for (const v of rows) {
    const d = new Date(v.approved_at.replace(" ", "T") + "Z");
    const k = ymd(d);
    if (!byDay.has(k)) byDay.set(k, []);
    byDay.get(k).push({ ...v, at: d });
  }
  const fees = (list) => list.reduce((t, v) => t + (v.fee_paise || 0), 0);
  const dayCard = ([k, list]) => `<div class="card" data-find-group><div class="card-h">${icon("calendar")}
      <h2>${fromYmd(k).toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "short", year: "numeric" })}</h2>
      <span class="badge blue">${list.length} visit${list.length > 1 ? "s" : ""}</span>
      ${fees(list) ? `<span class="muted" style="margin-left:auto">Fees ${rupees(fees(list))}</span>` : ""}</div>
    <table><tr><th>Time</th><th>Patient</th><th>Doctor</th><th>Complaint</th><th>Medicines</th><th></th></tr>
    ${list.map((v) => `<tr class="${canOpen() ? "click-row" : ""}" data-patient="${v.patient_id}" data-find="${findKey(v.name, v.phone)}">
      <td class="muted">${v.at.toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" })}${v.token ? `<div>Token ${v.token}</div>` : ""}</td>
      <td><div class="row" style="flex-wrap:nowrap">${avatar(v.name || v.phone, "sm")}<div><b>${esc(v.name || "Unnamed")}</b>
        <div class="muted">${esc([v.age, v.sex, v.phone].filter(Boolean).join(" · "))}</div></div></div></td>
      <td>${esc(v.doctor || "–")}</td>
      <td class="muted">${esc(v.complaints || v.reason || "")}${v.parent_visit_id ? ' <span class="badge green">Free follow-up</span>' : ""}</td>
      <td class="muted">${esc(v.medicines || "–")}</td>
      <td><span class="badge green">Done</span></td></tr>`).join("")}</table></div>`;
  const total = rows.length;
  view().innerHTML = `<div class="grid" style="gap:14px">
    <div class="row">${tabs}<span class="spacer"></span>${searchBox("patients")}</div>
    <div class="card"><div class="row" style="gap:10px;align-items:flex-end">
      <div class="seg">${Object.entries(LOG_PRESETS).map(([k, [label]]) => `<button data-preset="${k}" class="${L.preset === k ? "on" : ""}">${label}</button>`).join("")}</div>
      <div><label for="l-from">From</label><input type="date" id="l-from" value="${ymd(from)}" max="${ymd(new Date())}"></div>
      <div><label for="l-to">To</label><input type="date" id="l-to" value="${ymd(to)}" max="${ymd(new Date())}"></div>
      <span class="spacer"></span>
      <span class="muted">${total} visit${total === 1 ? "" : "s"} · ${byDay.size} day${byDay.size === 1 ? "" : "s"} with visits</span>
    </div></div>
    ${err ? `<div class="card">${empty("calendar", esc(err))}</div>`
      : byDay.size ? [...byDay].map(dayCard).join("") : `<div class="card">${empty("calendar", "No visits done in these days.")}</div>`}
  </div>`;
  bindPatientTabs();
  bindSearch();
  $$("[data-preset]").forEach((b) => (b.onclick = () => { L.preset = b.dataset.preset; L.range = LOG_PRESETS[b.dataset.preset][1](); visitLog(tabs); }));
  const custom = () => {
    const f = $("#l-from").value;
    const t = $("#l-to").value;
    if (!f || !t) return;
    let a = fromYmd(f);
    let b = fromYmd(t);
    if (b < a) [a, b] = [b, a];
    L.preset = null;
    L.range = [a, b];
    visitLog(tabs);
  };
  $("#l-from").onchange = () => { custom(); };
  $("#l-to").onchange = () => { custom(); };
  if (canOpen()) $$("[data-patient]").forEach((tr) => (tr.onclick = () => go("patient", { patientId: Number(tr.dataset.patient) })));
}

async function patientPage() {
  if (!S.patientId) return go("patients");
  const [h, people] = await Promise.all([api("GET", `/api/patients/${S.patientId}/history`), api("GET", "/api/patients")]);
  // Same order as the Patients list, so Previous / Next walks through it.
  const at = people.findIndex((x) => x.id === S.patientId);
  const prev = people[at - 1];
  const next = people[at + 1];
  const p = h.patient;
  $("#page-title").textContent = "Patient record";
  const meds = h.visits.reduce((a, v) => a + v.items.length, 0);
  view().innerHTML = `<div class="grid" style="gap:18px">
    <div class="row"><button class="btn sm ghost" id="back">← All patients</button>
      <button class="btn sm ghost" id="h-link" title="The always-current history page the patient gets on WhatsApp">${icon("send")} Patient's history link</button><span class="spacer"></span>
      <span class="muted">${at + 1} of ${people.length}</span>
      <button class="btn sm ghost" id="prev" ${prev ? "" : "disabled"} title="${esc(prev?.name || "")}">‹ Previous</button>
      <button class="btn sm" id="next" ${next ? "" : "disabled"} title="${esc(next?.name || "")}">Next patient ›</button></div>
    <div class="card"><div class="row" style="flex-wrap:nowrap">${avatar(p.name || p.phone)}
      <div><h2 style="font-size:20px">${esc(p.name || "Unnamed")}</h2>
      <div class="muted">${esc([p.age, p.sex].filter(Boolean).join(" · "))} · ${esc(p.phone)} · consent ${p.consent_at ? "given " + esc(istDay(p.consent_at)) : "not given"}</div></div></div></div>
    <div class="grid g-stats">
      ${statCard(h.visits.length, "Visits", "calendar", "t-blue")}
      ${statCard(meds, "Medicines prescribed", "pill", "t-brand")}
      ${statCard(h.visits[0] ? when(h.visits[0].approved_at || h.visits[0].created_at) : "–", "Last visit", "clock", "t-violet")}
      ${statCard(h.replies.length, "Replies from patient", "message", "t-yellow")}
    </div>
    <div id="p-remind"></div>
    <div class="grid g-main">
      <div>${h.visits.length ? h.visits.map(visitCard).join("") : `<div class="card">${empty("history", "No approved visits yet.")}</div>`}</div>
      <div class="card"><div class="card-h">${icon("message")}<h2>Patient replies</h2></div>
        ${h.replies.length ? h.replies.slice().reverse().map((m) => `<div class="item"><div class="t"><b>${esc(m.text)}</b><span class="muted">${when(m.created_at)}</span></div></div>`).join("") : empty("message", "No replies.")}</div>
    </div></div>`;
  if (S.role === "doctor") reminderCard($("#p-remind"), p.id);
  $("#back").onclick = () => go("patients");
  $("#h-link").onclick = async () => {
    try {
      const r = await api("GET", `/api/patients/${p.id}/history-link`);
      window.open(r.url, "_blank", "noopener");
    } catch (e) { toast(e.message); }
  };
  if (prev) $("#prev").onclick = () => go("patient", { patientId: prev.id });
  if (next) $("#next").onclick = () => go("patient", { patientId: next.id });
  $$("[data-copy]").forEach((b) => (b.onclick = async () => {
    const url = location.origin + b.dataset.copy;
    try { await navigator.clipboard.writeText(url); toast("Patient link copied. It works for 7 days."); } catch { window.prompt("Copy this link:", url); }
  }));
}

// ---------- dose reminders (plan 0015) ----------
const REMIND_OPTIONS = [["none", "No reminders"], ["call", "Phone call from Saathi"], ["whatsapp", "WhatsApp message"], ["both", "Call, then WhatsApp if missed"]];
const REMIND_SHORT = { none: "No reminders", call: "Call", whatsapp: "WhatsApp", both: "Call + WhatsApp" };
const OUTCOME = {
  taken: ["green", "Taken"], not_taken: ["red", "Not taken"], not_yet: ["yellow", "Not yet"],
  not_answered: ["", "Not answered"], unclear: ["", "Not clear"],
};
const SLOT_NAME = { morning: "Morning", afternoon: "Afternoon", night: "Night" };
const DEFAULT_TIMES = { morning: "09:00", afternoon: "13:00", night: "21:00" };
const timesOf = (p) => ({ morning: p.remind_morning || DEFAULT_TIMES.morning, afternoon: p.remind_afternoon || DEFAULT_TIMES.afternoon, night: p.remind_night || DEFAULT_TIMES.night });
const ampm = (t) => { const [h, m] = t.split(":").map(Number); return `${h % 12 || 12}:${String(m).padStart(2, "0")} ${h < 12 ? "am" : "pm"}`; };
function timeInputs(prefix, times) {
  return `<div class="grid" style="grid-template-columns:repeat(3,1fr);gap:10px">${Object.keys(SLOT_NAME).map((s) =>
    `<label style="margin:0">${SLOT_NAME[s]}<input type="time" id="${prefix}-${s}" value="${esc(times[s])}"></label>`).join("")}</div>`;
}
const readTimes = (prefix) => Object.fromEntries(Object.keys(SLOT_NAME).map((s) => [s, $(`#${prefix}-${s}`).value]));
const outcomeBadge = (o) => `<span class="badge ${OUTCOME[o]?.[0] || ""}">${OUTCOME[o]?.[1] || esc(o)}</span>`;
const ist = (ts) => new Date(ts.replace(" ", "T") + "Z").toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

function callStatus(c) {
  const what = { ringing: "ringing…", answered: "on the call", no_answer: "not answered", ended: "answered" }[c.status] || c.status;
  return `Call ${c.attempt}: ${what}`;
}

async function sendReminderNow(pid) {
  try {
    const r = await api("POST", `/api/reminders/patient/${pid}/send-now`);
    toast(r.status === "calling" ? "Saathi is calling the patient now" : r.status === "sent" ? "WhatsApp reminder sent" : `Reminder: ${r.status}`);
  } catch (e) { toast(e.message); }
}

async function reminderCard(box, pid) {
  let h;
  try { h = await api("GET", `/api/reminders/patient/${pid}`); } catch { return; }
  // One row per dose time, one badge per medicine.
  const rows = [];
  h.events.forEach((e) => {
    let row = rows.find((r) => r.id === e.reminder_id);
    if (!row) rows.push((row = { id: e.reminder_id, due: e.due_at, slot: e.slot, items: [] }));
    row.items.push(e);
  });
  const c = h.counts;
  box.innerHTML = `<div class="card"><div class="card-h">${icon("bell")}<h2>Medicine reminders</h2>
      <span class="muted" style="margin-left:auto">${h.mode !== "none" ? `At ${Object.keys(SLOT_NAME).map((s) => `${SLOT_NAME[s].toLowerCase()} ${ampm(h.times[s])}`).join(" · ")} · ` : ""}${h.mode_at ? `chosen ${esc(ist(h.mode_at))}` : "not chosen yet"}</span></div>
    <div class="row" style="gap:8px">${REMIND_OPTIONS.map(([v, l]) => `<button class="btn sm ${h.mode === v ? "" : "ghost"}" data-mode="${v}">${l}</button>`).join("")}
      <span class="spacer"></span><button class="btn sm" id="r-now" ${h.mode === "none" ? "disabled" : ""}>${icon("bell")} Send reminder now</button></div>
    <div class="row" style="gap:8px;margin-top:12px">${["taken", "not_taken", "not_yet", "not_answered", "unclear"].filter((k) => c[k]).map((k) => `${outcomeBadge(k)} <b>${c[k]}</b>`).join(" &nbsp; ") || '<span class="muted">No answers yet.</span>'}</div>
    ${rows.length ? `<table style="margin-top:12px"><tr><th>When</th><th>Medicines</th><th>Heard</th></tr>${rows.map((r) => `<tr><td>${esc(SLOT_NAME[r.slot] || r.slot)} · ${esc(ist(r.due))}</td>
      <td>${r.items.map((e) => `<div>${esc(e.medicine)} ${outcomeBadge(e.outcome)}</div>`).join("")}</td>
      <td class="muted">${esc(r.items.map((e) => e.said_text).filter(Boolean)[0] || ({ call: "Call", whatsapp_button: "WhatsApp button", whatsapp_text: "WhatsApp", system: "No answer" })[r.items[0].source] || "")}</td></tr>`).join("")}</table>` : ""}
    ${h.upcoming.length ? `<p class="muted" style="margin:12px 0 0">Next: ${h.upcoming.map((u) => `${esc(SLOT_NAME[u.slot])} ${esc(ist(u.due_at))}`).join(" · ")}</p>` : ""}
    <p class="muted" style="margin:8px 0 0">Patient-reported. Saathi only asks; it never changes the prescription.</p></div>`;
  $$("[data-mode]", box).forEach((b) => (b.onclick = async () => {
    try { await api("PUT", `/api/patients/${pid}/reminders`, { mode: b.dataset.mode }); reminderCard(box, pid); } catch (e) { toast(e.message); }
  }));
  $("#r-now", box).onclick = async () => { await sendReminderNow(pid); reminderCard(box, pid); };
}

async function remindersPage() {
  const [live, people] = await Promise.all([api("GET", "/api/reminders/live"), api("GET", "/api/patients")]);
  const withRx = people.filter((p) => p.visits > 0);
  view().innerHTML = `<div class="grid" style="gap:18px">
    <div class="row"><span class="spacer"></span>${searchBox("reminders")}</div>
    <div class="card"><div class="card-h">${icon("bell")}<h2>Reminders going on</h2><span class="muted" style="margin-left:auto">Latest 20 · updates by itself</span></div>
      <div id="r-live">${liveRows(live)}</div></div>
    <div class="card"><div class="card-h">${icon("users")}<h2>How each patient wants reminders</h2></div>
      ${withRx.length ? `<table><tr><th>Patient</th><th>How</th><th>Morning · Afternoon · Night</th><th></th></tr>${withRx.map((p) => `<tr data-find="${findKey(p.name, p.phone)}"><td><b>${esc(p.name || "Unnamed")}</b><div class="muted">${esc(p.phone)}</div></td>
        <td><select id="pm-${p.id}" style="width:auto">${REMIND_OPTIONS.map(([v, l]) => `<option value="${v}" ${p.reminder_mode === v ? "selected" : ""}>${l}</option>`).join("")}</select></td>
        <td style="min-width:330px">${timeInputs(`pt-${p.id}`, timesOf(p))}</td>
        <td style="white-space:nowrap"><button class="btn sm" data-save="${p.id}">Save</button>
          <button class="btn sm ghost" data-now="${p.id}" ${p.reminder_mode === "none" ? "disabled" : ""} title="For testing: remind right now">Test now</button></td></tr>`).join("")}</table>`
        : empty("users", "Patients appear here after their first approved prescription.")}
      <p class="muted" style="margin:10px 0 0">Reminders go by themselves at each patient's times, only for the dose times on their prescription (1-0-1 = morning and night). A missed call is tried once more; after that it is marked not answered. Changing a time moves the reminders already planned.</p></div>
  </div>`;
  $$("[data-save]").forEach((b) => (b.onclick = async () => {
    const id = b.dataset.save;
    try { await api("PUT", `/api/patients/${id}/reminders`, { mode: $(`#pm-${id}`).value, times: readTimes(`pt-${id}`) }); toast("Saved. Reminders will go at the new times."); remindersPage(); } catch (e) { toast(e.message); }
  }));
  $$("[data-now]").forEach((b) => (b.onclick = async () => { await sendReminderNow(Number(b.dataset.now)); refreshLive(); }));
  bindSearch();
  clearInterval(S.liveTimer);
  S.liveTimer = setInterval(() => (S.page === "reminders" ? refreshLive() : clearInterval(S.liveTimer)), 3000);
}

async function refreshLive() {
  try { const box = $("#r-live"); if (box) { box.innerHTML = liveRows(await api("GET", "/api/reminders/live")); applySearch("reminders"); } } catch { /* next tick */ }
}

function liveRows(live) {
  if (!live.length) return empty("bell", "No reminders yet. Press \"Test now\" for a patient below.");
  const status = { calling: '<span class="badge blue">Calling</span>', sent: '<span class="badge yellow">Waiting for reply</span>', done: '<span class="badge green">Done</span>' };
  return `<table><tr><th>Patient</th><th>Dose time</th><th>How</th><th>Progress</th><th>Answers</th></tr>${live.map((r) => `<tr data-find="${findKey(r.name, r.phone)}">
    <td><b>${esc(r.name || "")}</b></td><td>${esc(SLOT_NAME[r.slot] || r.slot)} · ${esc(ist(r.due_at))}</td><td>${esc(REMIND_SHORT[r.mode] || r.mode)}</td>
    <td>${status[r.status] || `<span class="badge">${esc(r.status)}</span>`}<div class="muted" style="font-size:12px">${r.calls.map(callStatus).join(" · ")}</div></td>
    <td>${r.answers.map((a) => outcomeBadge(a.outcome)).join(" ") || '<span class="muted">–</span>'}</td></tr>`).join("")}</table>`;
}

function visitCard(v) {
  return `<div class="card" style="margin-bottom:14px">
    <div class="card-h">${icon("calendar")}<h2>${esc(istDay(v.approved_at || v.created_at))}</h2>${stateBadge(v.state)}
      <span class="muted" style="margin-left:auto">Parchi #${v.id}</span></div>
    <div class="grid g-2" style="gap:10px;margin-bottom:10px">
      <div><div class="muted">Complaints</div><b>${esc(v.complaints || "–")}</b></div>
      <div><div class="muted">Findings</div><b>${esc(v.findings || "–")}</b>${v.diagnosis ? `<div class="muted">Diagnosis: ${esc(v.diagnosis)}</div>` : ""}</div></div>
    ${v.items.map((i) => `<div class="item">${pill(i)}<div class="t"><b>${esc(i.brand || i.heard || "")}</b>
      <span class="muted">${esc(i.dose || "")} · ${esc(i.timing || "")} · ${i.days ?? "?"} days · qty ${i.qty_given ?? i.qty ?? "?"}</span></div></div>`).join("")}
    ${v.patient_mentioned?.length ? `<div class="muted" style="margin-top:8px">Patient mentioned: ${v.patient_mentioned.map(esc).join(", ")}</div>` : ""}
    <div class="row" style="margin-top:12px">
      <a class="btn sm" href="${v.parchi}" target="_blank" rel="noopener">${icon("clipboard")} Open parchi (PDF)</a>
      <button class="btn sm ghost" data-copy="${esc(v.patient_link)}">${icon("send")} Copy patient link</button></div></div>`;
}

// Follow-ups (compounder)
const isoDay = (offset) => { const d = new Date(); d.setDate(d.getDate() + offset); return d.toLocaleDateString("en-CA"); };
// when() only counts backwards; this shows a future UTC timestamp as a local date and time.
const onDate = (ts) => new Date(ts.replace(" ", "T") + "Z").toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
const parchiLine = (f) => f.items.map((i) => `${esc(i.brand)} ${i.days ?? "?"}d`).join(" · ");

async function followupsPage() {
  const fu = await api("GET", "/api/followups");
  counts({ followups: fu.needs_booking.length });
  const person = (f, right) => `<div class="row" style="flex-wrap:nowrap" data-find="${findKey(f.name, f.phone)}">${avatar(f.name || f.phone, "sm")}<div class="t" style="min-width:0"><b>${esc(f.name || f.phone)}</b>
    <div class="muted">${esc(f.phone)} · parchi ${f.parchi_date ? when(f.parchi_date) : ""}</div><div class="muted">${parchiLine(f)}</div></div><span class="spacer"></span>${right}</div>`;
  view().innerHTML = `<div class="row" style="margin-bottom:14px"><span class="spacer"></span>${searchBox("followups")}</div><div class="grid g-main">
    <div class="card"><div class="card-h"><h2>Book a free follow-up</h2><span class="badge yellow">${fu.needs_booking.length}</span></div>
      ${fu.needs_booking.map((f) => `<div class="fu-row" data-find-group>${person(f, '<span class="badge red">Not better yet</span>')}
        <div class="row" style="margin-top:10px">
          <input type="date" data-date="${f.visit_id}" value="${isoDay(1)}" min="${isoDay(0)}" max="${esc(f.valid_until)}" style="width:auto">
          <select data-session="${f.visit_id}" style="width:auto"><option value="subah">Subah</option><option value="shaam">Shaam</option></select>
          <button class="btn sm" data-book="${f.visit_id}">${icon("calendar")} Book, no fee</button>
          <span class="muted">Valid till ${esc(f.valid_until)}</span></div></div>`).join("")
        || empty("checkCircle", "Nobody needs a follow-up right now. Patients who answer \"Abhi theek nahi\" show up here.")}
    </div>
    <div class="grid" style="gap:18px">
      <div class="card"><div class="card-h"><h2>Booked</h2><span class="badge green">${fu.booked.length}</span></div>
        ${fu.booked.map((f) => person(f, `<div class="right"><b>${esc(f.appointment.slot_date)}</b><div class="muted">${esc(f.appointment.session)} · token ${f.appointment.token_no}</div></div>`)).join("")
          || empty("calendar", "No bookings yet.")}
        <p class="muted" style="margin:10px 0 0">When they come, send them to the doctor's queue as usual. The doctor sees "Free follow-up".</p></div>
      <div class="card"><div class="card-h"><h2>Check-ins coming up</h2><span class="badge">${fu.upcoming_checkins.length}</span></div>
        ${fu.upcoming_checkins.map((f) => person(f, `<div class="right"><div class="muted">Due ${onDate(f.due_at)}</div><button class="btn sm ghost" data-now="${f.reminder_id}">Send now (demo)</button></div>`)).join("")
          || empty("clock", "None. A check-in is set when the doctor approves a parchi with days.")}
        <p class="muted" style="margin:10px 0 0">The patient gets "Ab kaisa lag raha hai?" the morning after the last dose day.</p></div>
    </div>
  </div>`;
  bindSearch();
  $$("[data-book]").forEach((b) => (b.onclick = async () => {
    const id = b.dataset.book;
    try {
      const a = await api("POST", `/api/followups/${id}/book`, { slot_date: $(`[data-date="${id}"]`).value, session: $(`[data-session="${id}"]`).value });
      toast(`Booked: ${a.slot_date}, ${a.session}, token ${a.token_no}. The patient got a confirmation.`);
      followupsPage();
    } catch (e) { toast(e.message); }
  }));
  $$("[data-now]").forEach((b) => (b.onclick = async () => {
    try { await api("POST", `/api/checkins/${b.dataset.now}/send-now`); toast("Check-in sent to the patient's phone"); followupsPage(); } catch (e) { toast(e.message); }
  }));
}

// Referrals (compounder)
const expired = (r) => Boolean(r.expires_at) && new Date(r.expires_at.replace(" ", "T") + "Z") < new Date();
async function referralsPage() {
  const [refs, incoming] = await Promise.all([api("GET", "/api/referrals"), api("GET", "/api/referrals/incoming")]);
  const waiting = refs.filter((r) => r.status === "needs_consent");
  counts({ referrals: waiting.length });
  const head = (r) => `<div class="row" style="flex-wrap:nowrap">${avatar(r.name || r.phone, "sm")}<div class="t" style="min-width:0"><b>${esc(r.name || r.phone)}</b>
    <div class="muted">To ${esc(r.to_place)} · ${esc(r.reason)}</div></div><span class="spacer"></span>`;
  view().innerHTML = `<div class="row" style="margin-bottom:14px"><span class="spacer"></span>${searchBox("referrals")}</div><div class="grid g-main">
    <div class="card"><div class="card-h"><h2>Ask the patient</h2><span class="badge yellow">${waiting.length}</span></div>
      ${waiting.map((r) => `<div data-find="${findKey(r.name, r.phone)}"><div class="fu-row">${head(r)}</div>
        <div class="consent">"Kya ye record doosre doctor ke saath share karein?"</div>
        <div class="row"><button class="btn" data-yes="${r.id}">${icon("check")} Haan, share</button><button class="btn ghost" data-no="${r.id}">Nahi</button>
          <a class="link" data-peek="${r.id}">See what will be shared</a></div><div data-preview="${r.id}"></div></div></div>`).join("")
        || empty("send", "No referrals waiting. The doctor adds one from the consultation.")}
    </div>
    <div class="card"><div class="card-h"><h2>Handed over</h2></div>
      ${refs.filter((r) => r.status !== "needs_consent").map((r) => `<div class="fu-row" data-find="${findKey(r.name, r.phone)}">${head(r)}${r.status !== "shared" ? '<span class="badge">Declined</span>'
        : expired(r) ? '<span class="badge">Link expired</span>' : `<a class="btn sm ghost" href="${esc(r.url)}" target="_blank" rel="noopener">Open</a>`}</div>
        ${r.status === "shared" ? `<div class="muted" style="margin-top:6px">Link sent on WhatsApp · ${expired(r) ? "expired" : "expires"} ${onDate(r.expires_at)}</div>` : ""}</div>`).join("")
        || empty("send", "Nothing handed over yet.")}
    </div>
    <div class="card"><div class="card-h"><h2>Referred to us</h2><span class="badge blue">${incoming.length}</span></div>
      ${incoming.map((r) => `<div class="fu-row" data-find="${findKey(r.name, r.phone)}"><div class="row" style="flex-wrap:nowrap">${avatar(r.name || r.phone, "sm")}<div class="t" style="min-width:0"><b>${esc(r.name || r.phone)}</b>
        <div class="muted">From ${esc(r.from_name)} (${esc(r.from_code)}) · ${esc(r.reason)}</div><div class="muted">${esc(r.phone)}</div></div><span class="spacer"></span>
        ${expired(r) ? '<span class="badge">Link expired</span>' : `<a class="btn sm ghost" href="${esc(r.url)}" target="_blank" rel="noopener">Open summary</a>`}</div></div>`).join("")
        || empty("send", "No patients referred here yet. Other hospitals use your Hospital ID.")}
    </div>
  </div>`;
  const answer = (id, yes) => async () => {
    try {
      const r = await api("POST", `/api/referrals/${id}/consent`, { yes });
      toast(yes ? `Shared. ${r.name || "The patient"} got the link on WhatsApp.` : "Okay. Nothing was shared.");
      referralsPage();
    } catch (e) { toast(e.message); }
  };
  bindSearch();
  $$("[data-yes]").forEach((b) => (b.onclick = answer(b.dataset.yes, true)));
  $$("[data-no]").forEach((b) => (b.onclick = answer(b.dataset.no, false)));
  $$("[data-peek]").forEach((a) => (a.onclick = async () => {
    const s = (await api("GET", `/api/referrals/${a.dataset.peek}`)).summary;
    $(`[data-preview="${a.dataset.peek}"]`).innerHTML = `<div class="muted" style="margin-top:8px">${s.visits.length} visits ·
      ${s.visits.reduce((n, v) => n + v.medicines.length, 0)} medicines · ${s.replies.length} replies${s.patient_mentioned.length ? ` · patient mentioned: ${s.patient_mentioned.map(esc).join(", ")}` : ""}</div>`;
  }));
}

// ---------- doctor ----------
async function doctorHome() {
  const [st, q] = await Promise.all([api("GET", "/api/stats"), api("GET", "/api/queue"), markReal()]);
  // The shared real recording is always on offer: open visit if there is one, else a new one.
  const sample = (await loadReal())[0];
  const real = sample ? { name: sample.patient, open: q.find((x) => isReal(x.name)) } : null;
  counts({ consult: q.length });
  const next = q[0];
  const rate = st.drug_name_error_rate;
  view().innerHTML = `<div class="grid" style="gap:18px">
    <div class="grid g-hero">
      ${hero(`${greeting()}, <span>${esc(staffName("doctor"))}</span>`,
        !next ? "No one is waiting right now."
          : next.state === "draft" ? `${esc(next.name || next.phone)}'s parchi is drafted and waiting for your check. Nothing goes out until you approve.`
            : `${esc(next.name || next.phone)} is next. Talk normally; the parchi drafts itself from your own shelf, and nothing goes out until you approve.`,
        next ? `<button class="btn lg" id="h-next">${icon(next.state === "draft" ? "clipboard" : "mic")} ${next.state === "draft" ? "Review the draft" : "Start consultation"}</button>` : "", "steth")}
      <div class="card" style="text-align:center"><div class="card-h"><h2>Drug-name accuracy</h2></div>
        <div class="ring" style="--p:${rate == null ? 0 : 100 - rate}"><div><span><b>${rate == null ? "–" : (100 - rate).toFixed(0) + "%"}</b><span class="muted">correct</span></span></div></div>
        <div class="muted">${st.drafted_items ? `${st.drug_name_corrections} of ${st.drafted_items} AI-drafted medicines changed by you` : "Shows after your first approved AI draft"}</div></div>
    </div>
    ${real ? `<div class="card real-call"><div class="real-ic">${icon("play")}</div>
      <div><b>Try a real visit: ${esc(real.name)}</b><div class="muted">A real doctor-patient recording in Telugu + English. Open it, tap "Use this recording", and watch the parchi draft itself.</div></div>
      <span class="spacer"></span><button class="btn" id="h-real">${real.open ? "Open" : "Start"} ${esc(real.name)}'s visit</button></div>` : ""}
    <div class="grid g-stats">
      ${statCard(st.waiting + st.in_consultation, "In queue", "clock", "t-blue")}
      ${statCard(st.approved_today, "Done today", "checkCircle", "t-green")}
      ${statCard(st.registered_today, "New patients today", "userPlus", "t-yellow")}
      ${statCard(st.patients, "Patients on record", "users", "t-violet")}
    </div>
    <div class="card"><div class="card-h"><h2>Queue</h2><span class="badge blue">${q.length}</span>${searchBox("queue")}<a id="h-open">Open consultation</a></div>${queueList(q, true)}</div>
  </div>`;
  if (next) $("#h-next").onclick = () => go("consult", { visitId: next.id, autoListen: next.state === "queued" });
  if (real) $("#h-real").onclick = async () => {
    try {
      const v = await api("POST", `/api/samples/${encodeURIComponent(real.name)}/visit`);
      go("consult", { visitId: v.id });
    } catch (e) { toast(e.message); }
  };
  $("#h-open").onclick = () => go("consult");
  bindSearch();
  $$("[data-visit]").forEach((el) => (el.onclick = () => go("consult", { visitId: Number(el.dataset.visit) })));
}

async function consultPage() {
  const [q] = await Promise.all([api("GET", "/api/queue"), markReal()]);
  // Everyone not yet approved: waiting, or started and left as a draft. Same list the "In queue" count uses.
  const waiting = q;
  counts({ consult: waiting.length });
  if (!S.visitId && waiting.length) S.visitId = waiting[0].id;
  if (!S.visitId) { view().innerHTML = `<div class="card">${empty("steth", "No one is waiting. New patients appear here once the compounder registers them.")}</div>`; return; }
  let v;
  try { v = await api("GET", `/api/visits/${S.visitId}`); } catch { S.visitId = null; return consultPage(); }
  const replies = (await api("GET", `/api/messages/${v.patient_id}`)).messages.filter((m) => m.direction === "in").slice(-3);
  const p = v.patient;
  view().innerHTML = `<div class="grid g-consult">
    <div class="grid" style="gap:18px">
      <div class="card"><div class="row" style="flex-wrap:nowrap">${avatar(p.name || p.phone)}<div><b style="font-size:16px">${esc(p.name || p.phone)}</b> ${realTag(p.name)}
        <div class="muted">${esc([p.age, p.sex].filter(Boolean).join(" · "))} · ${esc(p.phone)}</div></div><span class="spacer"></span>${stateBadge(v.state)}</div>
        <div class="muted" style="margin-top:10px">Consent: ${p.consent_at ? "given" : "not given"}</div></div>
      <div class="card"><div class="card-h">${icon("history")}<h2>Last prescription</h2></div>
        ${v.last ? `<div class="muted" style="margin-bottom:6px">${when(v.last.approved_at || v.last.created_at)} · ${esc(v.last.complaints || "")}</div>
          ${v.last.items.map((i) => `<div class="item">${pill(i)}<div class="t"><b>${esc(i.brand)}</b><span class="muted">${esc(i.dose || "")} · ${esc(i.timing || "")} · ${i.days ?? "?"} days</span></div></div>`).join("")}`
          : empty("history", "First visit.")}</div>
      ${v.followup ? followupCard(v.followup) : ""}
      ${replies.length ? `<div class="card"><div class="card-h">${icon("message")}<h2>Patient replies</h2></div>${replies.map((m) => `<div class="item"><div class="t"><b>${esc(m.text)}</b><span class="muted">${when(m.created_at)}</span></div></div>`).join("")}</div>` : ""}
      ${referCard(v)}
      <div class="card"><div class="card-h"><h2>Queue</h2><span class="badge blue">${waiting.length}</span></div>${queueList(waiting, true, true)}</div>
    </div>
    <div id="c-main"></div>
  </div>`;
  $$("[data-visit]").forEach((el) => (el.onclick = () => go("consult", { visitId: Number(el.dataset.visit) })));
  wireRefer(v);
  const box = $("#c-main");
  // A patient in the queue opens on the mic. So does a draft with no medicine yet: it cannot be
  // approved, so the consultation is still going on. Done conversation leads back to the draft.
  const nothingYet = v.state === "draft" && !v.items.length && S.draftOpen !== v.id;
  S.autoListen = false;
  if ((v.state === "queued" || nothingYet) && !p.consent_at) {
    box.innerHTML = `<div class="card">${empty("mic", "No consent to record yet. The compounder asks the patient first.")}</div>`;
  } else if (v.state === "queued" || nothingYet || v.state === "recording") recording(v, box);
  else if (v.state === "draft") draft(v, box);
  else box.innerHTML = `<div class="card">${empty("checkCircle", "Approved and sent to the pharmacist.")}</div>`;
}

// Free follow-up
function followupCard(f) {
  return `<div class="card fu"><div class="card-h">${icon("calendar")}<h2>Free follow-up</h2><span class="badge green">Token ${f.token_no}</span></div>
    <div class="muted">Parchi of ${f.parchi_date ? when(f.parchi_date) : "earlier"} · ${esc(f.complaints || "")}</div>
    ${f.items.map((i) => `<div class="muted">${esc(i.brand)} · ${esc(i.dose || "")} · ${i.days ?? "?"} days</div>`).join("")}
    ${f.replies.length ? `<div style="margin-top:8px"><span class="muted">Patient said:</span> ${f.replies.map((t) => `<span class="chip">${esc(t)}</span>`).join("")}</div>` : ""}
    <div class="muted" style="margin-top:8px">No consultation fee. New medicines are billed as usual.</div></div>`;
}

// Referral
function referCard(v) {
  const done = (v.referrals || []).filter((r) => r.status !== "declined");
  return `<div class="card"><div class="card-h">${icon("send")}<h2>Refer</h2></div>
    ${done.map((r) => `<div class="item"><div class="t"><b>${esc(r.to_place)}</b><span class="muted">${esc(r.reason)}</span></div><span class="spacer"></span>
      ${r.status === "shared" ? '<span class="badge green">Shared</span>' : '<span class="badge yellow">Needs consent</span>'}</div>`).join("")}
    <div class="grid" style="gap:8px;margin-top:6px">
      <input id="ref-hosp" placeholder="Hospital ID on Parchi (optional), e.g. HSP-1002" autocapitalize="characters">
      <div class="muted" id="ref-hosp-name" style="font-size:12.5px;margin-top:-4px"></div>
      <input id="ref-place" placeholder="Or type where to, for example District Hospital">
      <input id="ref-reason" placeholder="Reason">
      <button class="btn sm ghost" id="ref-go">${icon("send")} Save referral</button>
    </div>
    <p class="muted" style="margin:8px 0 0">Or say "isko district hospital refer kar do, reason". The compounder asks the patient before anything is shared.</p></div>`;
}

function wireRefer(v) {
  $("#ref-hosp").onchange = async () => {
    const code = $("#ref-hosp").value.trim();
    const out = $("#ref-hosp-name");
    if (!code) { out.textContent = ""; $("#ref-place").disabled = false; return; }
    try {
      const h = await api("GET", `/api/auth/hospitals/lookup?code=${encodeURIComponent(code)}`);
      out.innerHTML = `${icon("check")} ${esc(h.name)}${h.address ? " · " + esc(h.address) : ""}`;
      $("#ref-place").value = h.name;
      $("#ref-place").disabled = true;
    } catch (e) { out.textContent = e.message; $("#ref-place").disabled = false; }
  };
  $("#ref-go").onclick = async () => {
    try {
      const r = await api("POST", "/api/referrals", { visit_id: v.id, to_place: $("#ref-place").value, reason: $("#ref-reason").value,
        to_hospital: $("#ref-hosp").value || null });
      toast(`Referral to ${r.to_place} saved. The compounder asks the patient for consent.`);
      consultPage();
    } catch (e) { toast(e.message); }
  };
}

/* Listening quality from what the AI actually understood in the last few clips, plus the mic level.
   green: hearing clearly. yellow: some words unclear or too quiet. red: too noisy, AI can't hear. */
function quality(results, quietFor) {
  const recent = results.slice(-4);
  const bad = recent.filter((r) => r).length;
  if (recent.length && bad / recent.length >= 0.5) return ["red", "Too noisy, AI can't hear clearly. Please repeat that."];
  if (bad) return ["yellow", "Some words were unclear. Speak a little closer."];
  if (quietFor > 8) return ["yellow", "Very quiet. Speak a little louder."];
  return ["green", "Hearing clearly"];
}

/* The visit's own audio, kept only in this browser tab (never stored on the server). */
const TAB_AUDIO = {};
function keepAudio(visitId, blob, name) {
  if (TAB_AUDIO[visitId]) URL.revokeObjectURL(TAB_AUDIO[visitId].url);
  TAB_AUDIO[visitId] = { url: URL.createObjectURL(blob), name };
}
function dropAudio(visitId) {
  if (TAB_AUDIO[visitId]) URL.revokeObjectURL(TAB_AUDIO[visitId].url);
  delete TAB_AUDIO[visitId];
}
function audioPlayer(visitId) {
  const a = TAB_AUDIO[visitId];
  return a ? `<div class="my-audio"><span class="my-audio-ic">${icon("volume")}</span>
    <div class="my-audio-t"><b>Listen to the recording</b><span>${esc(a.name)} · kept only in this browser tab, not saved</span></div>
    <audio controls preload="metadata" src="${a.url}"></audio></div>` : "";
}

function recording(v, box) {
  const L = S.listen || (S.listen = { visit: v.id, results: [], lines: v.transcript.length, started: null, quietSince: Date.now(), pcm: [], samples: 0 });
  if (L.visit !== v.id) Object.assign(L, { visit: v.id, results: [], lines: v.transcript.length, started: null, pcm: [], samples: 0 });
  if (L.langFor !== v.id) { L.langFor = v.id; setSpeechLang(v.patient?.language || "hi"); }
  box.innerHTML = `<div class="card listen idle" id="r-card">
    <button class="orb" id="r-orb" aria-label="Start or pause listening">
      <span class="ring r1"></span><span class="ring r2"></span><span class="ring r3"></span>
      <span class="core">${icon("mic")}</span></button>
    <div class="bars" id="r-bars">${"<i></i>".repeat(28)}</div>
    <div class="q-label"><span class="dot"></span><b id="r-q">Tap the mic to start</b></div>
    <div class="muted" id="r-sub">Talk to the patient as you normally would.</div>
    <div class="row" style="justify-content:center;margin-top:22px">
      <button class="btn lg" id="r-end" ${L.lines ? "" : "hidden"}>${icon("check")} Done conversation</button></div>
    <div class="listen-foot">
      <select id="r-lang" title="Language of this visit" aria-label="Language of this visit">${Object.entries(LANGS).map(([k, label]) => `<option value="${k}" ${k === speechLang() ? "selected" : ""}>${label}</option>`).join("")}</select>
      <label class="btn sm ghost" title="Use an audio file instead of the mic">${icon("upload")} Upload audio
        <input type="file" id="r-file" accept="audio/*,.mp3,.m4a,.wav,.webm,.ogg,.aac" hidden></label></div>
    <div id="r-mine">${audioPlayer(v.id)}</div>
    <div id="r-sample"></div>
  </div>`;
  const card = $("#r-card");
  const bars = $$("#r-bars i");
  // A queued (or empty draft) visit opens here too; it becomes "recording" on the server the
  // first time the doctor taps the mic or adds a recording. The server checks consent.
  let starting = null;
  const begin = () => {
    if (v.state === "recording") return Promise.resolve();
    starting = starting || api("POST", `/api/visits/${v.id}/start`).then(() => { v.state = "recording"; }, (e) => { starting = null; throw e; });
    return starting;
  };
  let meter = null;
  let timer = null;

  const paint = () => {
    if (L.busy) {
      card.className = "card listen busy";
      $("#r-q").textContent = L.busy[0];
      $("#r-sub").textContent = L.busy[1] || "";
      $("#r-end").disabled = true;
      return;
    }
    // One message at a time: what to do now, then how far along. "Paused" only after this
    // session's mic was on; a visit reopened with earlier lines just says "continue".
    const quiet = (Date.now() - L.quietSince) / 1000;
    const idle = L.started ? "Paused. Tap the mic to continue." : L.lines ? "Tap the mic to continue" : "Tap the mic to start";
    const [q, msg] = S.rec ? quality(L.results, quiet) : ["idle", idle];
    card.className = `card listen q-${q} ${S.rec ? "on" : "idle"}`;
    $("#r-q").textContent = msg;
    const secs = L.started ? Math.floor((Date.now() - L.started) / 1000) : 0;
    const clock = `${String(Math.floor(secs / 60)).padStart(2, "0")}:${String(secs % 60).padStart(2, "0")}`;
    const said = `${L.lines} sentence${L.lines === 1 ? "" : "s"} heard`;
    $("#r-sub").textContent = L.started ? `${clock} · ${said}` : L.lines ? `${said} so far` : "Talk to the patient as you normally would.";
    $("#r-end").hidden = !L.lines;
    $("#r-end").disabled = !L.lines;
  };

  const heard = async (text, unclear = false, voiceprint = null, t0 = null, t1 = null) => {
    L.results.push(Boolean(unclear));
    if (text || unclear) {
      await begin();
      await postLine(v.id, { speaker: "auto", text, unclear, voiceprint, t0, t1 });
      L.lines += 1;
    }
    if (LAST_RX.test(text || "") && v.last) { toast("Reading the last prescription"); speak(v.last.items.map((i) => i.voice_line).join(" "), 1, { te: "te-IN", en: "en-IN", kn: "en-IN" }[v.patient?.language] || "hi-IN"); }
    if (text && REFER_RX.test(text)) {
      try { const r = await api("POST", "/api/referrals", { visit_id: v.id, text }); toast(`Referral to ${r.to_place} saved. The compounder asks the patient for consent.`); } catch { /* not a referral */ }
    }
    paint();
  };

  const stop = () => {
    if (S.rec) { S.rec(); S.rec = null; }
    if (meter) { meter(); meter = null; }
    clearInterval(timer);
    bars.forEach((b) => (b.style.height = "4px"));
    $(".core", card).style.transform = "";
    paint();
  };

  $("#r-orb").onclick = async () => {
    if (L.busy) return;
    if (S.rec) return stop();
    try { await begin(); } catch (e) { return toast(e.message); }
    L.started = L.started || Date.now();
    L.quietSince = Date.now();
    const listen = startListening((text, unclear, vp, t0, t1) => heard(text, unclear, vp, t0, t1), {
      offset: L.samples,
      onPcm: (buf) => { L.pcm.push(buf); L.samples += buf.length; },
    });
    meter = micMeter((level, freqs) => {
      $(".core", card).style.transform = `scale(${1 + Math.min(level * 7, 0.45)})`;
      bars.forEach((b, i) => (b.style.height = `${4 + (freqs[i * 2] || 0) / 6}px`));
      if (level > 0.02) L.quietSince = Date.now();
    });
    S.rec = () => { listen(); if (meter) { meter(); meter = null; } clearInterval(timer); };
    timer = setInterval(paint, 1000);
    paint();
  };

  $("#r-lang").onchange = (e) => { setSpeechLang(e.target.value); toast(`Language: ${LANGS[e.target.value]}`); };
  $("#r-file").onchange = (e) => {
    const file = e.target.files[0];
    e.target.value = "";
    if (file) upload(file);
  };
  // While something is processing, the mic shows it (see .listen.busy). Text is step by step.
  const busy = (title, sub) => { L.busy = title ? [title, sub] : null; paint(); };
  const upload = async (file) => {
    if (file.size > 24 * 1024 * 1024) return toast("File is too big. Keep it under 24 MB.");
    try { await begin(); } catch (e) { return toast(e.message); }
    if (S.rec) stop();
    keepAudio(v.id, file, file.name);
    $("#r-mine").innerHTML = audioPlayer(v.id);
    busy("Transcribing the recording…", `${LANGS[speechLang()]} · usually 10 to 30 seconds`);
    try {
      const fd = new FormData();
      fd.append("audio", file, file.name);
      fd.append("lang", speechLang());
      const r = await api("POST", "/api/speech/whole", fd);
      let k = 0;
      for (const seg of r.segments) {
        k += 1;
        busy(`Adding what was said… ${k} of ${r.segments.length}`, "Each sentence is checked against your shelf");
        await heard(seg.text, seg.unclear);
      }
      busy(null);
      if (!r.segments.length) toast("Could not hear anything clear in that file.");
      else $("#r-sub").textContent = `${r.segments.length} sentences heard. Tap Done conversation.`;
    } catch (err) {
      busy(null);
      toast(err.status === 503 ? "Speech-to-text key not set. Use the mic in Chrome instead." : err.message);
    }
  };

  api("GET", "/api/samples").then((list) => {
    const sm = list.find((x) => x.patient.toLowerCase() === (v.patient?.name || "").toLowerCase());
    if (!sm || !$("#r-sample")) return;
    $("#r-sample").innerHTML = `<div class="sample">
      <div><b>Real recording: ${esc(sm.patient)} with ${esc(sm.doctor)}</b><div class="muted">${esc(sm.title)}</div></div>
      <audio controls preload="none" src="${esc(sm.url)}"></audio>
      <div class="row"><a class="btn sm ghost" href="${esc(sm.url)}" download>${icon("download")} Download</a>
        <button class="btn sm" id="r-use">${icon("send")} Use this recording</button></div></div>`;
    $("#r-use").onclick = async () => {
      setSpeechLang(sm.lang);
      const sel = $("#r-lang");
      if (sel) { sel.value = sm.lang; sel.dispatchEvent(new Event("change")); }
      const blob = await (await fetch(sm.url)).blob();
      upload(new File([blob], sm.file, { type: blob.type || "audio/mpeg" }));
    };
  }).catch(() => { /* no samples: nothing to show */ });

  $("#r-end").onclick = async () => {
    stop();
    try { await begin(); } catch (e) { return toast(e.message); }
    S.draftOpen = v.id; // after Done the doctor sees the draft, even when no medicine was heard
    const b = $("#r-end");
    b.disabled = true;
    let wav = null;
    if (L.pcm.length) {
      const n = L.pcm.reduce((a, c) => a + c.length, 0);
      const all = new Float32Array(n);
      let o = 0;
      for (const c of L.pcm) { all.set(c, o); o += c.length; }
      wav = wavBlob(all, 16000);
      keepAudio(v.id, wav, `Live recording, ${Math.round(n / 16000)} s`);
    }
    if (wav && KEYS.speech_to_text) {
      busy("Listening to the full recording again…", "A second, more careful pass over the whole visit");
      if (wav.size < 24 * 1024 * 1024) {
        const fd = new FormData();
        fd.append("audio", wav, "visit.wav");
        fd.append("lang", speechLang());
        try { await api("POST", `/api/speech/final/${v.id}`, fd); } catch { /* keep the live clips */ }
      }
      L.pcm = [];
    }
    busy("Writing the parchi…", "Matching every medicine to your shelf");
    try {
      const d = await api("POST", `/api/visits/${v.id}/end`);
      toast(d.provider === "groq" ? "Draft ready. Checked against your shelf." : "Draft ready (rule parser, no AI key). Checked against your shelf.");
    } catch (e) { toast(e.message); }
    L.busy = null;
    S.listen = null;
    consultPage();
  };
  paint();
}

// Voice correction: show what will change, apply only on the doctor's yes
function wireCorrection(v, box) {
  const input = $("#d-fix", box);
  const plan = $("#d-plan", box);
  const check = async (text) => {
    text = text.trim();
    if (!text) return;
    input.value = text;
    try {
      const p = await api("POST", `/api/visits/${v.id}/correct`, { text });
      if (!p.ops.length) { plan.innerHTML = `<div class="fix-msg">${esc(p.message)}</div>`; return; }
      plan.innerHTML = `<div class="fix-plan"><div class="muted">Ye badlega:</div>${p.ops.map((o) => `<div class="fix-op">${esc(o.label)}</div>`).join("")}
        <div class="row" style="margin-top:8px"><button class="btn sm" id="d-apply">${icon("check")} Haan, badlo</button><button class="btn sm ghost" id="d-cancel">Rehne do</button></div></div>`;
      $("#d-cancel", box).onclick = () => { plan.innerHTML = ""; input.value = ""; };
      $("#d-apply", box).onclick = async () => {
        try {
          const r = await api("POST", `/api/visits/${v.id}/correct`, { text, apply: true });
          toast(r.ops.map((o) => o.label).join(" · "));
          draft(r.visit, box);
        } catch (e) { toast(e.message); }
      };
    } catch (e) { toast(e.message); }
  };
  $("#d-check", box).onclick = () => check(input.value);
  input.onkeydown = (e) => { if (e.key === "Enter") check(input.value); };
  $("#d-mic", box).onclick = async (e) => {
    const b = e.currentTarget;
    b.classList.add("on");
    const said = await listenOnce();
    b.classList.remove("on");
    said ? check(said) : toast("Didn't catch that. Say it again.");
  };
}

async function draft(v, box) {
  if (!S.shelf.length) S.shelf = await api("GET", "/api/shelf");
  const tally = ["green", "yellow", "red"].map((s) => [s, v.items.filter((i) => i.status === s).length]).filter(([, n]) => n);
  const blocked = v.items.filter((i) => i.status !== "green");
  box.innerHTML = `<div class="card">
    <div class="card-h"><h2>Draft prescription</h2><button class="btn sm ghost" id="d-more" style="margin-left:auto">${icon("mic")} Record more</button>${v.voices ? `<span class="badge blue">${v.voices} voice${v.voices > 1 ? "s" : ""} heard</span>` : ""}${tally.map(([s, n]) => `<span class="badge ${s}">${n} ${s}</span>`).join("")}</div>
    ${audioPlayer(v.id)}
    <div class="grid g-2" style="gap:10px;margin-bottom:14px">
      <div><div class="muted">Complaints</div><b>${esc(v.complaints || "–")}</b></div>
      <div><div class="muted">Findings</div><b>${esc(v.findings || "–")}</b>${v.diagnosis ? `<div class="muted">Diagnosis: ${esc(v.diagnosis)}</div>` : ""}</div></div>
    ${v.patient_mentioned.length ? `<div style="margin-bottom:12px"><span class="muted">Patient mentioned (not prescribed):</span> ${v.patient_mentioned.map((x) => `<span class="chip">${esc(x)}</span>`).join("")}</div>` : ""}
    ${v.items.map(rxRow).join("") || empty("pill", "No medicines heard.")}
    <div class="fix">
      <div class="row" style="flex-wrap:nowrap"><button class="mic" id="d-mic" title="Speak a correction">${icon("mic")}</button>
        <input id="d-fix" placeholder='Fix the draft by voice or text, e.g. "Dolo nahi, Crocin", "Azithral teen din", "Cetzine hata do"'>
        <button class="btn ghost" id="d-check">Check</button></div>
      <div id="d-plan"></div>
    </div>
    <div class="row" style="margin-top:6px;flex-wrap:nowrap"><div class="combo add-combo">
      <span class="combo-ic">${icon("pill")}</span><input id="d-add" placeholder="+ Add a medicine: type a name" autocomplete="off">
      <div class="combo-menu" hidden></div></div>
      <span class="spacer"></span><button class="btn lg" id="d-ok" ${blocked.length || !v.items.length ? "disabled" : ""}>${icon("check")} Approve and send</button></div>
    ${blocked.length ? `<p class="muted" style="text-align:right;margin:8px 0 0">Fix the yellow and red rows first (${blocked.map((i) => esc(i.brand || i.heard || "?")).join(", ")}): pick the right medicine, fill dose and days, or remove the row.</p>` : ""}
  </div>`;
  const patch = async (id, change) => { try { draft(await api("PATCH", `/api/visits/${v.id}/items/${id}`, change), box); } catch (e) { toast(e.message); } };
  $$("[data-opt]", box).forEach((b) => (b.onclick = () => patch(b.dataset.item, { medicine_id: Number(b.dataset.opt) })));
  const numeric = new Set(["days", "amount"]);
  $$("[data-field]", box).forEach((el) => (el.onchange = () => {
    const f = el.dataset.field;
    const change = { [f]: numeric.has(f) ? (el.value ? Number(el.value) : null) : el.value || null };
    // The number and the unit always travel together.
    if (f === "amount" || f === "unit") {
      const id = el.dataset.item;
      const n = $(`[data-field="amount"][data-item="${id}"]`, box).value;
      const u = $(`select[data-field="unit"][data-item="${id}"]`, box).value;
      return patch(id, { amount: n ? Number(n) : null, unit: u });
    }
    patch(el.dataset.item, change);
  }));
  $$("[data-del]", box).forEach((b) => (b.onclick = async () => draft(await api("DELETE", `/api/visits/${v.id}/items/${b.dataset.del}`), box)));
  $$("[data-rename]", box).forEach((b) => (b.onclick = () => renameRow(b, v, box, patch)));
  medicineSearch($("#d-add"), $(".add-combo .combo-menu", box), async (opt) => {
    const id = await shelfMedicineId(opt);
    if (id) draft(await api("POST", `/api/visits/${v.id}/items`, { medicine_id: id }), box);
  }, { openOnFocus: true });
  $("#d-more").onclick = async () => {
    try { await api("POST", `/api/visits/${v.id}/start`); S.listen = null; consultPage(); } catch (e) { toast(e.message); }
  };
  wireCorrection(v, box);
  $("#d-ok").onclick = () => sendModal(v);
}

/* Closing notes the doctor can pick, or write their own. Written by people, never by the AI. */
const CLOSING_NOTES = [
  (clinic) => `Thank you for visiting ${clinic}. Take care, we are here for you whenever you need us.`,
  () => "Get well soon. Take your medicines on time, drink plenty of water and rest well.",
  () => "Aapka dhyan rakhiye. Dawai samay par lijiye. Koi bhi takleef ho to clinic ko call kijiye.",
  () => "ఆరోగ్యం జాగ్రత్త. మందులు సమయానికి వేసుకోండి. ఏ ఇబ్బంది ఉన్నా క్లినిక్‌కు కాల్ చేయండి.",
];

function sendModal(v) {
  const p = v.patient || {};
  const clinic = $("#clinic-name")?.textContent || "our clinic";
  const notes = CLOSING_NOTES.map((f) => f(clinic));
  const first = { te: 3, hi: 2 }[p.language] ?? 0;
  const meds = v.items.filter((i) => i.brand || i.heard);
  const o = modal(`<div class="send">
    <div class="card-h" style="margin-bottom:4px"><h2>Approve and send</h2><span class="spacer"></span><button class="icon-btn" data-x>${icon("x")}</button></div>
    <p class="muted" style="margin:0 0 14px">${esc(meds.length)} medicine${meds.length === 1 ? "" : "s"} for <b>${esc(p.name || p.phone || "the patient")}</b>.</p>
    <div class="send-to">
      <label class="send-opt on locked"><span class="send-ic">${icon("package")}</span>
        <div><b>Pharmacist</b><span>Packing list, oldest batch first</span></div><span class="tick">${icon("check")}</span></label>
      <label class="send-opt"><input type="checkbox" id="s-wa" checked><span class="send-ic wa">${icon("message")}</span>
        <div><b>Patient's WhatsApp</b><span>Parchi PDF, Hindi voice note and your note, once packed · ${esc(p.phone || "")}</span></div><span class="switch"></span></label>
      <label class="send-opt"><input type="checkbox" id="s-ci" checked><span class="send-ic">${icon("calendar")}</span>
        <div><b>Check-in after the course</b><span>"Ab kaisa lag raha hai?" once, the day after the last dose</span></div><span class="switch"></span></label>
      <label class="send-opt ${p.reminder_mode && p.reminder_mode !== "none" ? "on locked" : "off"}"><span class="send-ic">${icon("bell")}</span>
        <div><b>Medicine reminders: ${esc(REMIND_SHORT[p.reminder_mode] || "No reminders")}</b><span>${p.reminder_mode && p.reminder_mode !== "none"
          ? "Saathi reminds at each dose time and asks: taken, not yet or no" : "The patient has not chosen reminders. Set it on the Reminders page."}</span></div></label>
    </div>
    <div class="send-note">
      <div class="row" style="justify-content:space-between"><b>Closing message</b><span class="muted" id="s-count"></span></div>
      <div class="note-chips">${notes.map((n, k) => `<button type="button" class="note-chip ${k === first ? "on" : ""}" data-note="${k}">${esc(n.split(".")[0])}…</button>`).join("")}
        <button type="button" class="note-chip" data-note="none">No message</button></div>
      <textarea id="s-note" rows="3" maxlength="300">${esc(notes[first])}</textarea>
    </div>
    <div class="row" style="justify-content:flex-end;margin-top:16px;gap:10px">
      <button class="btn ghost" data-x>Back to draft</button>
      <button class="btn lg" id="s-go">${icon("send")} Approve and send</button></div>
  </div>`);
  const note = $("#s-note", o);
  const count = () => ($("#s-count", o).textContent = `${note.value.length}/300`);
  count();
  note.oninput = () => { $$(".note-chip", o).forEach((c) => c.classList.remove("on")); count(); };
  $$(".note-chip", o).forEach((c) => (c.onclick = () => {
    $$(".note-chip", o).forEach((x) => x.classList.toggle("on", x === c));
    note.value = c.dataset.note === "none" ? "" : notes[Number(c.dataset.note)];
    count();
  }));
  const wa = $("#s-wa", o);
  const syncWa = () => { note.disabled = !wa.checked; $(".send-note", o).classList.toggle("muted-box", !wa.checked); };
  wa.onchange = syncWa;
  $$("[data-x]", o).forEach((b) => (b.onclick = () => o.remove()));
  $("#s-go", o).onclick = async () => {
    const b = $("#s-go", o);
    b.disabled = true;
    try {
      await api("POST", `/api/visits/${v.id}/approve`, {
        send_patient: wa.checked,
        checkin: $("#s-ci", o).checked,
        closing_note: wa.checked && note.value.trim() ? note.value.trim() : null,
      });
      o.remove();
      dropAudio(v.id);
      toast(wa.checked ? "Approved. The pharmacist packs it; then WhatsApp goes to the patient." : "Approved and sent to the pharmacist.");
      S.visitId = null;
      go("consult");
    } catch (e) { b.disabled = false; toast(e.message); }
  };
}

/* Spelling-tolerant shelf search: "asprin" still finds Aspirin 325. Letter-pair overlap (Dice). */
function similarity(a, b) {
  a = a.toLowerCase().replace(/[^a-z0-9]/g, "");
  b = b.toLowerCase().replace(/[^a-z0-9]/g, "");
  if (!a || !b) return 0;
  if (b.startsWith(a)) return 1;
  if (b.includes(a)) return 0.92;
  const pairs = (t) => { const out = []; for (let k = 0; k < t.length - 1; k++) out.push(t.slice(k, k + 2)); return out; };
  const pa = pairs(a), pb = pairs(b);
  if (!pa.length || !pb.length) return 0;
  let hit = 0;
  const left = [...pb];
  for (const p of pa) { const at = left.indexOf(p); if (at >= 0) { hit++; left.splice(at, 1); } }
  return (2 * hit) / (pa.length + pb.length);
}

function shelfSuggest(q) {
  if (!q.trim()) return [...S.shelf].sort((x, y) => x.brand.localeCompare(y.brand)).slice(0, 8);
  return S.shelf
    .map((m) => ({ m, score: Math.max(...[m.brand, m.salt || "", ...(m.aliases || [])].map((n) => similarity(q, n))) }))
    .filter((x) => x.score >= 0.35)
    .sort((x, y) => y.score - x.score)
    .slice(0, 6)
    .map((x) => x.m);
}

/* A shelf medicine id for a picked option, adding a new zero-stock medicine when needed. */
async function shelfMedicineId(opt) {
  if (!opt) return null;
  if (opt.id) return opt.id;
  try {
    const form = /syrup|syp/i.test(opt.name) ? "syrup" : /cap/i.test(opt.name) ? "capsule" : "tablet";
    const m = await api("POST", "/api/shelf/medicines", { brand: opt.name, form });
    S.shelf = await api("GET", "/api/shelf");
    toast(`${m.brand} added to the shelf with 0 stock. The pharmacist will see it as "to order".`);
    return m.id;
  } catch (e) { toast(e.message); return null; }
}

/* Type-to-search over the shelf: spelling-tolerant, arrow keys, Enter, Esc. The last option adds a
   medicine the shelf does not have yet. */
function medicineSearch(input, menu, onPick, { openOnFocus = false, onCancel = null, showPrice = false, onlyShelf = false } = {}) {
  let options = [];
  let at = 0;
  const close = () => { menu.hidden = true; };
  const render = () => {
    const q = input.value.trim();
    const found = shelfSuggest(q);
    const exact = found.some((m) => m.brand.toLowerCase() === q.toLowerCase());
    options = found.map((m) => ({ id: m.id, name: m.brand, note: `${m.stock} in stock${showPrice ? ` · ${rupees(m.price_paise)}` : ""}` }));
    if (q.length >= 2 && !exact && !onlyShelf) options.push({ id: null, name: q, note: "not on the shelf: add it with 0 stock, to be ordered" });
    at = Math.min(at, Math.max(options.length - 1, 0));
    menu.innerHTML = options.map((o, k) => `<button type="button" class="combo-opt ${k === at ? "on" : ""} ${o.id ? "" : "add"}" data-k="${k}">
      <b>${o.id ? "" : "+ Add "}${esc(o.name)}</b><span>${esc(o.note)}</span></button>`).join("")
      || '<div class="combo-empty">Type a name</div>';
    $$(".combo-opt", menu).forEach((b) => (b.onmousedown = (e) => { e.preventDefault(); pick(options[Number(b.dataset.k)]); }));
    menu.hidden = false;
  };
  const pick = (opt) => { if (opt) { close(); onPick(opt); } };
  input.oninput = () => { at = 0; render(); };
  input.onkeydown = (e) => {
    if (e.key === "ArrowDown") { if (menu.hidden) render(); at = Math.min(at + 1, options.length - 1); render(); e.preventDefault(); }
    else if (e.key === "ArrowUp") { at = Math.max(at - 1, 0); render(); e.preventDefault(); }
    else if (e.key === "Enter") { e.preventDefault(); pick(options[at]); }
    else if (e.key === "Escape") { close(); if (onCancel) onCancel(); }
  };
  if (openOnFocus) input.onfocus = render;
  input.onblur = () => setTimeout(() => { close(); if (onCancel) onCancel(); }, 150);
  return render;
}

function renameRow(btn, v, box, patch) {
  const itemId = btn.dataset.rename;
  const wrap = document.createElement("div");
  wrap.className = "combo";
  wrap.innerHTML = `<input class="combo-in" value="${esc(btn.dataset.heard)}" placeholder="Type a medicine name" autocomplete="off">
    <div class="combo-menu" role="listbox"></div>`;
  btn.replaceWith(wrap);
  const input = $("input", wrap);
  let done = false;
  const render = medicineSearch(input, $(".combo-menu", wrap), async (opt) => {
    done = true;
    const id = await shelfMedicineId(opt);
    if (id) patch(itemId, { medicine_id: id });
    else draft(v, box);
  }, { onCancel: () => { if (!done && document.body.contains(wrap)) draft(v, box); } });
  input.focus();
  input.select();
  render();
}

function rxRow(i) {
  const name = i.brand || i.heard || "?";
  const sel = (field, opts, val) => `<select data-item="${i.id}" data-field="${field}" class="${val ? "" : "missing"}"><option value="">${field}?</option>${opts.map((o) => `<option ${o === val ? "selected" : ""}>${o}</option>`).join("")}</select>`;
  return `<div class="rx ${i.status}">
    <div class="row" style="flex-wrap:nowrap">${medPhoto(i)}<div style="min-width:0"><button type="button" class="name name-edit" data-rename="${i.id}" data-heard="${esc(i.brand || i.heard || "")}" title="Change medicine">${esc(name)}<span class="pen">${icon("edit")}</span></button>
      ${i.evidence ? `<div class="heard">Heard: "${esc(i.evidence)}"</div>` : i.heard && i.heard.toLowerCase() !== name.toLowerCase() ? `<div class="heard">Heard: "${esc(i.heard)}"</div>` : ""}
      ${i.flag_reason ? `<div class="flag">${esc(i.flag_reason)}</div>` : ""}</div>
      <span class="spacer"></span><span class="badge ${i.status}">${i.status}</span><button class="icon-btn" data-del="${i.id}" title="Remove">${icon("x")}</button></div>
    ${i.status === "yellow" && !i.medicine_id && i.options.length ? `<div class="row" style="margin-top:10px"><span class="muted">Which one?</span>${i.options.map((o) => `<button class="opt" data-item="${i.id}" data-opt="${o.medicine_id}">${esc(o.brand)}</button>`).join("")}</div>` : ""}
    <div class="fields">${sel("dose", DOSES, i.dose)}${sel("timing", TIMINGS, i.timing)}
      ${amountField(i)}
      <label class="days ${i.days ? "" : "missing"}"><input type="number" min="1" max="365" data-item="${i.id}" data-field="days" value="${i.days ?? ""}" placeholder="?"><span>days</span></label></div></div>`;
}

/* Per dose: a number you type, and a tab / ml dropdown. Tablets start at 1 tab; a syrup starts on ml
   with no number, marked missing, because an amount is never guessed. */
function amountField(i) {
  const unit = i.unit || (i.form === "syrup" ? "ml" : "tab");
  const val = i.amount ?? (unit === "tab" ? 1 : "");
  return `<div class="amt ${val === "" ? "missing" : ""}" title="How much each time">
    <input type="number" min="0.5" max="100" step="0.5" data-item="${i.id}" data-field="amount" value="${val}" placeholder="?">
    <select data-item="${i.id}" data-field="unit" class="unit"><option value="tab" ${unit === "tab" ? "selected" : ""}>tab</option><option value="ml" ${unit === "ml" ? "selected" : ""}>ml</option></select></div>`;
}

// ---------- pharmacist ----------
async function pharmacistHome() {
  const [sum, packing] = await Promise.all([api("GET", "/api/pharmacy/summary"), api("GET", "/api/pharmacy/packing")]);
  counts({ packing: sum.to_pack });
  view().innerHTML = `<div class="grid" style="gap:18px">
    <div class="grid g-hero">
      ${hero(`${greeting()}, <span>${esc(firstName("pharmacist"))}</span>`,
        sum.to_pack ? `${sum.to_pack} prescription${sum.to_pack > 1 ? "s" : ""} approved and waiting. Stock is taken from the batch that expires first; expired batches are never picked.` : "Nothing to pack right now.",
        sum.to_pack ? `<button class="btn lg" id="h-pack">${icon("package")} Start packing</button>` : "", "pill")}
      <div class="card"><div class="card-h">${icon("alert")}<h2>Low stock</h2><span class="badge red">${sum.low_stock.length}</span></div>
        ${sum.low_stock.length ? sum.low_stock.map((m) => `<div class="item">${pill(m)}<div class="t"><b>${esc(m.brand)}</b><span class="muted">Reorder at ${m.reorder_level}</span></div><span class="spacer"></span><b style="color:var(--red-strong)">${m.stock} left</b></div>`).join("") : empty("checkCircle", "All stocked.")}</div>
    </div>
    <div class="grid g-stats">
      ${statCard(sum.to_pack, "To pack", "package", "t-violet")}
      ${statCard(sum.packed_today.length, "Packed today", "checkCircle", "t-green")}
      ${statCard(rupees(sum.revenue_today_paise), "Billed today", "rupee", "t-brand")}
      ${statCard(sum.expired_units, "Expired units blocked", "alert", "t-red", "Never handed over")}
    </div>
    <div class="grid g-2">
      <div class="card"><div class="card-h"><h2>Waiting to pack</h2>${searchBox("topack")}<a id="h-all">Open packing</a></div>
        ${packing.length ? packing.map((v) => `<div class="item click" data-pack="${v.id}" data-find="${findKey(v.patient.name, v.patient.phone)}">${avatar(v.patient.name)}<div class="t"><b>${esc(v.patient.name || v.patient.phone)}</b>
          <span class="muted">${v.items.length} medicines · approved ${when(v.approved_at)}</span></div><span class="spacer"></span><span class="badge green">Approved</span></div>`).join("") : empty("package", "Nothing waiting.")}</div>
      <div class="card"><div class="card-h"><h2>Packed today</h2></div>
        ${sum.packed_today.length ? sum.packed_today.map((b) => `<div class="item">${avatar(b.patient, "sm")}<div class="t"><b>${esc(b.patient)}</b><span class="muted">${b.items} medicines${b.pending ? ` · ${b.pending} pending` : ""} · ${when(b.at)}</span></div>
          <span class="spacer"></span><b>${rupees(b.total_paise)}</b></div>`).join("") : empty("checkCircle", "Nothing packed yet today.")}</div>
    </div>
  </div>`;
  const toPack = () => go("packing");
  if ($("#h-pack")) $("#h-pack").onclick = toPack;
  $("#h-all").onclick = toPack;
  $$("[data-pack]").forEach((el) => (el.onclick = toPack));
  bindSearch();
}

async function packingPage(result) {
  if (!S.shelf.length) S.shelf = await api("GET", "/api/shelf");
  const packing = await api("GET", "/api/pharmacy/packing");
  counts({ packing: packing.length });
  view().innerHTML = `${result || ""}<div class="row" style="margin-bottom:14px"><span class="spacer"></span>${searchBox("packing")}</div><div class="grid" style="gap:18px">${packing.length ? packing.map(packCard).join("") : `<div class="card">${empty("package", "No approved prescriptions waiting.")}</div>`}</div>`;
  bindSearch();
  $$("[data-ready]").forEach((b) => (b.onclick = () => give(Number(b.dataset.ready))));
  const extra = async (fn) => { try { await fn(); packingPage(); } catch (e) { toast(e.message); } };
  $$("[data-xtoggle]").forEach((b) => (b.onclick = () => {
    const box = $(`[data-xbox="${b.dataset.xtoggle}"]`);
    box.hidden = !box.hidden;
    if (!box.hidden) $("input", box).focus();
  }));
  $$("[data-xbox]").forEach((box) => {
    const vid = Number(box.dataset.xbox);
    medicineSearch($("input", box), $(".combo-menu", box), (opt) => {
      if (opt.id) extra(() => api("POST", `/api/pharmacy/${vid}/extras`, { medicine_id: opt.id, qty: 1 }));
    }, { openOnFocus: true, showPrice: true, onlyShelf: true });
  });
  $$("[data-xqty]").forEach((b) => (b.onclick = () => {
    const q = Number(b.dataset.q) + Number(b.dataset.xqty);
    if (q < 1) return extra(() => api("DELETE", `/api/pharmacy/extras/${b.dataset.x}`));
    extra(() => api("POST", `/api/pharmacy/${b.dataset.v}/extras`, { medicine_id: Number(b.dataset.m), qty: q }));
  }));
  $$("[data-xdel]").forEach((b) => (b.onclick = () => extra(() => api("DELETE", `/api/pharmacy/extras/${b.dataset.xdel}`))));
}

function packCard(v) {
  const given = (qty, stock) => Math.min(qty || 0, stock ?? qty ?? 0);
  const total = v.items.reduce((t, i) => t + given(i.qty, i.in_stock) * (i.price_paise || 0), 0)
    + v.extras.reduce((t, x) => t + given(x.qty, x.in_stock) * x.price_paise, 0);
  const price = (unit, qty, stock) => (unit ? `<span class="muted">${rupees(unit)} × ${given(qty, stock)} = </span><b>${rupees(unit * given(qty, stock))}</b>` : "");
  const low = (x) => (x.in_stock < x.qty ? `<div style="color:var(--red-strong);font-weight:600;font-size:13px">Only ${x.in_stock} in stock: give these, the rest stays pending</div>` : "");
  return `<div class="card" data-find="${findKey(v.patient.name, v.patient.phone)}"><div class="card-h">${avatar(v.patient.name)}<div><h2>${esc(v.patient.name || v.patient.phone)}</h2><span class="muted">${esc(v.patient.phone)} · approved ${when(v.approved_at)}</span></div>
      <span class="badge green" style="margin-left:auto">Approved by doctor</span></div>
    ${v.items.map((i) => `<div class="item"><span class="packet">${i.packet_no}</span>${medPhoto(i)}
      <div class="t"><b>${esc(i.brand || i.heard || "Unnamed")} ${i.brand ? "" : '<span class="badge red">Not on shelf</span>'} <span class="muted">× ${i.qty}</span></b><span class="muted">${esc(i.dose)} · ${esc(i.timing || "")} · ${i.days} days · batch ${esc(i.from_batch || "–")}</span>
      ${low(i)}</div><span class="spacer"></span><div style="text-align:right">${price(i.price_paise, i.qty, i.in_stock)}</div></div>`).join("")}
    ${v.extras.map((x) => `<div class="item"><span class="packet" style="background:#e8efff;color:#2563eb">+</span>
      <div class="t"><b>${esc(x.brand)} <span class="badge">extra</span></b><span class="muted">batch ${esc(x.from_batch || "–")} · ${x.in_stock} in stock</span>${low(x)}</div>
      <span class="spacer"></span>
      <div class="row" style="flex-wrap:nowrap;gap:6px"><button class="btn sm ghost" data-xqty="-1" data-q="${x.qty}" data-x="${x.id}" title="Less">−</button><b>${x.qty}</b>
        <button class="btn sm ghost" data-xqty="1" data-q="${x.qty}" data-v="${v.id}" data-m="${x.medicine_id}" title="More">+</button></div>
      <div style="text-align:right;min-width:130px">${price(x.price_paise, x.qty, x.in_stock)}</div>
      <button class="btn sm ghost" data-xdel="${x.id}" title="Remove">×</button></div>`).join("")}
    <div class="row" style="margin-top:12px;flex-wrap:nowrap">
      <button class="btn sm ghost" data-xtoggle="${v.id}" title="Customer wants something more">${icon("plus")} Add medicine</button>
      <div class="combo add-combo" data-xbox="${v.id}" hidden><span class="combo-ic">${icon("pill")}</span><input placeholder="Type a medicine or syrup name" autocomplete="off"><div class="combo-menu" hidden></div></div></div>
    <div class="row" style="margin-top:14px"><b>Total ${rupees(total)}</b><span class="spacer"></span><button class="btn lg" data-ready="${v.id}">${icon("check")} Ready</button></div></div>`;
}

async function give(visitId) {
  const key = "give-" + visitId;
  let rid = sessionStorage.getItem(key);
  if (!rid) { rid = crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`; sessionStorage.setItem(key, rid); }
  try {
    const r = await api("POST", `/api/pharmacy/${visitId}/give`, { request_id: rid });
    const bill = `<div class="card" style="margin-bottom:18px"><div class="card-h"><span class="ic t-green" style="width:36px;height:36px;border-radius:10px;display:grid;place-items:center">${icon("check")}</span><h2>Stock updated · bill ready</h2></div>
      <table><tr><th>#</th><th>Medicine</th><th class="num">Qty</th><th>Batch</th><th class="num">Amount</th></tr>
      ${r.bill.lines.map((l) => `<tr class="billrow"><td>${l.packet_no ?? "+"}</td><td>${esc(l.brand)} ${l.pending ? `<span class="badge yellow">${l.pending} pending</span>` : ""}</td><td class="num">${l.qty}</td>
        <td class="muted">${l.batches.map((b) => esc(b.batch_no)).join(", ")}</td><td class="num">${rupees(l.amount_paise)}</td></tr>`).join("")}
      <tr class="tot"><td colspan="4">Total</td><td class="num">${rupees(r.bill.total_paise)}</td></tr></table>
      ${r.low_stock.length ? `<p style="color:var(--red-strong);font-weight:600;margin:12px 0 0">${icon("alert")} Low stock: ${r.low_stock.map((m) => `${esc(m.brand)} (${m.stock} left)`).join(", ")}</p>` : ""}
      <p class="muted" style="margin:8px 0 0">The patient's voice note and medicine photos are on their phone.</p></div>`;
    packingPage(bill);
  } catch (e) { toast(e.message); }
}

async function shelfPage() {
  const shelf = await api("GET", "/api/shelf");
  // The pharmacist puts a new delivery on the shelf: one batch, one +qty row in the stock log.
  const receive = S.role !== "pharmacist" ? "" : `<div class="card" style="margin-bottom:18px"><div class="card-h">${icon("package")}<h2>Receive stock</h2>
      <span class="muted" style="margin-left:auto">A delivery arrived? Add it here. It goes into the stock log.</span></div>
    <div class="row" style="gap:10px;align-items:flex-end">
      <div style="min-width:200px;flex:2"><label for="rv-med">Medicine</label><select id="rv-med">${[...shelf].sort((x, y) => (x.low === y.low ? x.brand.localeCompare(y.brand) : x.low ? -1 : 1))
        .map((m) => `<option value="${m.id}">${esc(m.brand)}${m.low ? ` (low: ${m.stock} left)` : ""}</option>`).join("")}</select></div>
      <div style="flex:1"><label for="rv-batch">Batch no.</label><input id="rv-batch" placeholder="e.g. B-2711" maxlength="30"></div>
      <div style="flex:1"><label for="rv-exp">Expiry</label><input type="date" id="rv-exp" min="${ymd(new Date())}"></div>
      <div style="flex:1"><label for="rv-qty">Units</label><input type="number" id="rv-qty" min="1" max="10000" placeholder="e.g. 100"></div>
      <button class="btn" id="rv-go">${icon("plus")} Add to shelf</button></div></div>`;
  view().innerHTML = `${receive}<div class="card"><div class="card-h"><h2>Clinic shelf</h2><span class="badge">${shelf.length} medicines</span></div>
    <table><tr><th>Medicine</th><th>Salt</th><th>Batches (oldest expiry first)</th><th>Stock</th><th class="num">Price</th></tr>
    ${shelf.map((m) => `<tr><td><div class="row" style="flex-wrap:nowrap">${medPhoto(m)}<div><b>${esc(m.brand)}</b><div class="muted">${esc(m.strength || "")} · ${esc(m.form)}</div></div></div></td>
      <td class="muted">${esc(m.salt)}</td>
      <td>${m.batches.map((b) => `<span class="badge ${b.expired ? "red" : "brand"}" title="${b.qty} units">${esc(b.batch_no)} · ${b.expired ? "EXPIRED" : esc(b.expiry.slice(0, 7))}</span>`).join(" ")}</td>
      <td><div class="row" style="flex-wrap:nowrap"><div class="bar ${m.low ? "low" : ""}"><i style="width:${Math.min(100, (100 * m.stock) / Math.max(1, m.reorder_level * 4))}%"></i></div>
        <b class="${m.low ? "" : ""}" style="${m.low ? "color:var(--red-strong)" : ""}">${m.stock}</b></div></td><td class="num">${rupees(m.price_paise)}</td></tr>`).join("")}</table></div>`;
  if (!$("#rv-go")) return;
  $("#rv-go").onclick = async () => {
    const med = shelf.find((m) => m.id === Number($("#rv-med").value));
    const body = { batch_no: $("#rv-batch").value.trim(), expiry: $("#rv-exp").value, qty: Number($("#rv-qty").value) };
    if (!body.batch_no || !body.expiry || !body.qty) { toast("Fill batch number, expiry and units"); return; }
    try {
      const m = await api("POST", `/api/shelf/medicines/${med.id}/batches`, body);
      toast(`${m.brand}: +${body.qty} added. ${m.stock} on the shelf now.`);
      shelfPage();
    } catch (e) { toast(e.message); }
  };
}

async function ledgerPage() {
  const rows = await api("GET", "/api/shelf/ledger");
  view().innerHTML = `<div class="card"><div class="card-h"><h2>Stock log</h2><span class="badge">Latest ${rows.length}</span><span class="muted" style="margin-left:auto">Append-only. Nothing here is ever edited or deleted.</span></div>
    <table><tr><th>When</th><th>Medicine</th><th>Batch</th><th>Reason</th><th class="num">Change</th></tr>
    ${rows.map((r) => `<tr><td class="muted">${when(r.created_at)}</td><td><b>${esc(r.brand)}</b></td><td class="muted">${esc(r.batch_no)}</td>
      <td><span class="badge ${r.reason === "given" ? "blue" : "brand"}">${esc(r.reason)}${r.visit_id ? ` · visit ${r.visit_id}` : ""}</span></td>
      <td class="num" style="font-weight:700;color:${r.delta < 0 ? "var(--red-strong)" : "var(--green)"}">${r.delta > 0 ? "+" : ""}${r.delta}</td></tr>`).join("")}</table></div>`;
}

// ---------- schedule (doctor and compounder) ----------
/* Google-Calendar-style week view in the clinic's colours. */
const HOUR_FROM = 7;
const HOUR_TO = 22; // last row is 9 PM
let ROW = 48; // px per hour; recalculated to fit the window, like Google Calendar
const KIND = { new: ["New", "k-new"], follow_up: ["Follow-up", "k-follow"], review: ["Review", "k-review"] };
const day0 = (d) => { const x = new Date(d); x.setHours(0, 0, 0, 0); return x; };
const addDays = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };
const sunday = (d) => addDays(day0(d), -day0(d).getDay());
const sameDay = (a, b) => day0(a).getTime() === day0(b).getTime();
const hm = (d) => d.toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
const ymd = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
/* "9:30am", "10am", like Google */
const gtime = (d) => {
  const h = d.getHours() % 12 || 12;
  const m = d.getMinutes();
  return `${h}${m ? ":" + String(m).padStart(2, "0") : ""}${d.getHours() < 12 ? "am" : "pm"}`;
};
const hourLabel = (h) => `${h % 12 || 12} ${h < 12 ? "AM" : "PM"}`;

async function schedulePage() {
  const C = S.cal || (S.cal = { day: day0(new Date()), view: matchMedia("(max-width: 700px)").matches ? "day" : "week", month: day0(new Date()) });
  const first = C.view === "week" ? sunday(C.day) : day0(C.day);
  const days = Array.from({ length: C.view === "week" ? 7 : 1 }, (_, i) => addDays(first, i));
  const [items, dayList] = await Promise.all([
    api("GET", `/api/schedule?start=${encodeURIComponent(first.toISOString())}&end=${encodeURIComponent(addDays(first, days.length).toISOString())}`),
    api("GET", `/api/schedule?start=${encodeURIComponent(day0(C.day).toISOString())}&end=${encodeURIComponent(addDays(day0(C.day), 1).toISOString())}`),
  ]);
  const canBook = S.role === "compounder";
  const now = new Date();
  const title = days.length > 1 && days[0].getMonth() !== days[6].getMonth()
    ? `${days[0].toLocaleDateString("en-IN", { month: "short" })} – ${days[6].toLocaleDateString("en-IN", { month: "short", year: "numeric" })}`
    : C.day.toLocaleDateString("en-IN", { month: "long", year: "numeric" });
  const cols = `56px repeat(${days.length}, minmax(0, 1fr))`;
  // Hour height fills the window: the whole clinic day fits on a big screen, phones scroll.
  ROW = innerWidth <= 700 ? 56 : Math.max(36, Math.min(96, Math.floor((innerHeight - 270) / (HOUR_TO - HOUR_FROM))));
  view().innerHTML = `<div class="sched">
    <div class="card gcal">
      <div class="gcal-bar">
        <button class="btn sm ghost" id="s-today">Today</button>
        <button class="icon-btn" id="s-prev" aria-label="Previous">‹</button><button class="icon-btn" id="s-next" aria-label="Next">›</button>
        <h2>${title}</h2>
        <span class="spacer"></span>
        <span class="legend">${Object.values(KIND).map(([l, c]) => `<span class="lg ${c}">${l}</span>`).join("")}</span>
        <div class="seg"><button data-v="day" class="${C.view === "day" ? "on" : ""}">Day</button><button data-v="week" class="${C.view === "week" ? "on" : ""}">Week</button></div>
        ${canBook ? `<button class="btn sm" id="s-new">+ New</button>` : ""}
      </div>
      <div class="gcal-head" style="grid-template-columns:${cols}">
        <div class="gcal-tz">GMT+5:30</div>
        ${days.map((d) => `<div class="gcal-dh ${sameDay(d, now) ? "today" : ""}">
          <span>${d.toLocaleDateString("en-IN", { weekday: "short" }).toUpperCase()}</span><b>${d.getDate()}</b></div>`).join("")}
      </div>
      <div class="gcal-scroll" id="s-scroll">
        <div class="gcal-grid" style="grid-template-columns:${cols};height:${(HOUR_TO - HOUR_FROM) * ROW}px;--row:${ROW}px">
          <div class="gcal-hours">${Array.from({ length: HOUR_TO - HOUR_FROM }, (_, i) => `<div style="height:${ROW}px"><span>${i ? hourLabel(HOUR_FROM + i) : ""}</span></div>`).join("")}</div>
          ${days.map((d, di) => `<div class="gcal-col ${sameDay(d, now) ? "today" : ""}" data-day="${di}">
            ${layoutDay(items.filter((b) => sameDay(new Date(b.starts_at), d))).map(([b, lane, lanes]) => eventCard(b, lane, lanes)).join("")}
            ${sameDay(d, now) && now.getHours() >= HOUR_FROM && now.getHours() < HOUR_TO ? `<div class="gcal-now" style="top:${((now.getHours() - HOUR_FROM) + now.getMinutes() / 60) * ROW}px"></div>` : ""}
          </div>`).join("")}
        </div>
      </div>
    </div>
    <div class="sched-side">
      <div class="card">${miniMonth(C)}</div>
      <div class="card"><div class="card-h"><h2>${sameDay(C.day, now) ? "Today" : C.day.toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "short" })}</h2>
        <span class="badge">${dayList.length}</span></div>
        ${dayList.length ? dayList.map((b) => `<div class="item click" data-book="${b.id}">${avatar(b.name || b.phone, "sm")}
          <div class="t"><b>${esc(b.name || b.phone)}</b><span class="muted">${esc(b.reason || KIND[b.kind][0])}</span></div><span class="spacer"></span>
          <div style="text-align:right"><b style="font-size:13px">${gtime(new Date(b.starts_at))}</b><div>${statusBadge(b.status)}</div></div></div>`).join("") : empty("calendar", "No appointments.")}
        ${canBook ? `<button class="btn" id="s-new2" style="width:100%;margin-top:12px">${icon("userPlus")} New appointment</button>` : ""}</div>
    </div></div>`;

  const shift = (n) => { C.day = addDays(C.day, n * (C.view === "week" ? 7 : 1)); C.month = C.day; schedulePage(); };
  $("#s-prev").onclick = () => shift(-1);
  $("#s-next").onclick = () => shift(1);
  $("#s-today").onclick = () => { C.day = day0(new Date()); C.month = C.day; schedulePage(); };
  $$(".gcal-bar [data-v]").forEach((b) => (b.onclick = () => { C.view = b.dataset.v; schedulePage(); }));
  $$("[data-mday]").forEach((b) => (b.onclick = () => { C.day = new Date(Number(b.dataset.mday)); schedulePage(); }));
  $$("[data-mmon]").forEach((b) => (b.onclick = () => { C.month = new Date(C.month.getFullYear(), C.month.getMonth() + Number(b.dataset.mmon), 1); schedulePage(); }));
  $$(".gcal-dh").forEach((el, i) => (el.onclick = () => { C.day = days[i]; C.view = "day"; schedulePage(); }));
  const all = [...items, ...dayList];
  $$("[data-book]").forEach((el) => (el.onclick = (e) => { e.stopPropagation(); bookingModal(all.find((b) => b.id === Number(el.dataset.book))); }));
  if (canBook) {
    [$("#s-new"), $("#s-new2")].forEach((b) => b && (b.onclick = () => newBookingModal(new Date(Math.max(Date.now(), day0(C.day).getTime() + 10 * 3600e3)))));
    $$(".gcal-col").forEach((col) => (col.onclick = (e) => {
      if (e.target !== col) return;
      const mins = Math.floor(((e.offsetY / ROW) * 60) / 15) * 15;
      const when = addDays(first, Number(col.dataset.day));
      when.setHours(HOUR_FROM, mins, 0, 0);
      newBookingModal(when);
    }));
  }
  // Open scrolled to the first upcoming appointment (or 8 AM), like Google opens near "now".
  const starts = items.filter((b) => b.status !== "cancelled").map((b) => new Date(b.starts_at));
  const firstAt = starts.filter((d) => d >= now).sort((a, b) => a - b)[0] || starts.sort((a, b) => a - b)[0];
  const hour = firstAt ? firstAt.getHours() + firstAt.getMinutes() / 60 : 8;
  $("#s-scroll").scrollTop = Math.max(0, (hour - HOUR_FROM - 1) * ROW);
}

function miniMonth(C) {
  const m = new Date(C.month.getFullYear(), C.month.getMonth(), 1);
  const start = sunday(m);
  const weekStart = sunday(C.day);
  const cells = Array.from({ length: 42 }, (_, i) => addDays(start, i));
  return `<div class="mm-h"><b>${m.toLocaleDateString("en-IN", { month: "long", year: "numeric" })}</b><span class="spacer"></span>
    <button class="icon-btn" data-mmon="-1">‹</button><button class="icon-btn" data-mmon="1">›</button></div>
    <div class="mm">${["S", "M", "T", "W", "T", "F", "S"].map((d) => `<span class="mm-d">${d}</span>`).join("")}
    ${cells.map((d) => {
      const inWeek = C.view === "week" && d >= weekStart && d < addDays(weekStart, 7);
      return `<button class="mm-c ${d.getMonth() !== m.getMonth() ? "out" : ""} ${inWeek ? "wk" : ""} ${sameDay(d, C.day) ? "sel" : ""} ${sameDay(d, new Date()) ? "mm-today" : ""}" data-mday="${d.getTime()}">${d.getDate()}</button>`;
    }).join("")}</div>`;
}

const statusBadge = (s) => ({ booked: '<span class="badge blue">Booked</span>', arrived: '<span class="badge yellow">Arrived</span>',
  done: '<span class="badge green">Done</span>', no_show: '<span class="badge red">No-show</span>', cancelled: '<span class="badge">Cancelled</span>' })[s] || "";

/* Overlapping events sit side by side, like Google Calendar. Returns [booking, lane, lanes]. */
function layoutDay(list) {
  const minVisual = (18 / ROW) * 60; // a short card is drawn at least this many minutes tall
  const ev = list
    .map((b) => { const s = new Date(b.starts_at).getTime(); return { b, s, e: s + Math.max(b.minutes, minVisual) * 60000 }; })
    .sort((x, y) => x.s - y.s);
  const out = [];
  let group = [];
  let groupEnd = 0;
  const flush = () => {
    const laneEnds = [];
    const placed = group.map((g) => {
      let lane = laneEnds.findIndex((end) => end <= g.s);
      if (lane < 0) { lane = laneEnds.length; laneEnds.push(0); }
      laneEnds[lane] = g.e;
      return [g.b, lane];
    });
    placed.forEach(([b, lane]) => out.push([b, lane, laneEnds.length]));
    group = [];
  };
  for (const g of ev) {
    if (group.length && g.s >= groupEnd) flush();
    group.push(g);
    groupEnd = Math.max(groupEnd, g.e);
  }
  if (group.length) flush();
  return out;
}

function eventCard(b, lane = 0, lanes = 1) {
  const s = new Date(b.starts_at);
  const e = new Date(s.getTime() + b.minutes * 60000);
  const top = ((s.getHours() - HOUR_FROM) + s.getMinutes() / 60) * ROW;
  const h = Math.max((b.minutes / 60) * ROW, 18);
  const name = esc(b.name || b.phone);
  const tip = esc(`${b.name || b.phone} · ${gtime(s)} – ${gtime(e)}${b.reason ? " · " + b.reason : ""}`);
  // Google style: short events on one line ("Shanti Devi, 9:30am"), longer ones on two.
  const body = h < 38
    ? `<div class="gev-1"><b>${name}</b>, ${gtime(s)}</div>`
    : `<b>${name}</b><span>${gtime(s)} – ${gtime(e)}</span>${h > 60 && b.reason ? `<span>${esc(b.reason)}</span>` : ""}`;
  return `<div class="gev ${KIND[b.kind]?.[1] || "k-new"} st-${b.status}" data-book="${b.id}" style="top:${top + 1}px;height:${h - 2}px;left:calc(${(lane / lanes) * 100}% + 2px);width:calc(${100 / lanes}% - 6px);right:auto" title="${tip}">${body}</div>`;
}

function modal(html) {
  const o = document.createElement("div");
  o.className = "overlay";
  o.innerHTML = `<div class="modal card">${html}</div>`;
  o.onclick = (e) => { if (e.target === o) o.remove(); };
  document.body.append(o);
  return o;
}

function bookingModal(b) {
  if (!b) return;
  const s = new Date(b.starts_at);
  const e = new Date(s.getTime() + b.minutes * 60000);
  const comp = S.role === "compounder";
  const o = modal(`<div class="card-h">${avatar(b.name || b.phone)}<div><h2>${esc(b.name || b.phone)}</h2>
      <span class="muted">${esc([b.age, b.sex].filter(Boolean).join(" · "))} · ${esc(b.phone)}</span></div><span style="margin-left:auto">${statusBadge(b.status)}</span></div>
    <div class="item">${icon("clock")}<div class="t"><b>${s.toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" })}</b>
      <span class="muted">${gtime(s)} – ${gtime(e)} · ${b.minutes} min</span></div></div>
    <div class="item">${icon("clipboard")}<div class="t"><b>${esc(b.reason || "No reason given")}</b><span class="muted">${KIND[b.kind]?.[0] || ""}</span></div></div>
    <div class="row" style="margin-top:16px;justify-content:flex-end">
      ${comp && b.status === "booked" ? `<button class="btn sm ghost" data-st="no_show">No-show</button><button class="btn sm ghost" data-st="cancelled">Cancel</button><button class="btn sm" data-st="arrived">${icon("check")} Arrived</button>` : ""}
      ${!comp ? `<button class="btn sm ghost" id="m-rec">Open record</button>` : ""}
      ${!comp && b.visit_id && ["arrived"].includes(b.status) ? `<button class="btn sm" id="m-consult">${icon("steth")} Open consultation</button>` : ""}
      <button class="btn sm ghost" id="m-close">Close</button></div>`);
  $("#m-close", o).onclick = () => o.remove();
  $$("[data-st]", o).forEach((btn) => (btn.onclick = async () => {
    try {
      await api("POST", `/api/schedule/${b.id}/status`, { status: btn.dataset.st });
      toast(btn.dataset.st === "arrived" ? "Marked arrived and sent to the doctor's queue" : "Updated");
      o.remove();
      schedulePage();
    } catch (err) { toast(err.message); }
  }));
  if ($("#m-rec", o)) $("#m-rec", o).onclick = () => { o.remove(); go("patient", { patientId: b.patient_id }); };
  if ($("#m-consult", o)) $("#m-consult", o).onclick = () => { o.remove(); go("consult", { visitId: b.visit_id }); };
}

async function newBookingModal(when) {
  const people = await api("GET", "/api/patients");
  const t = new Date(when);
  t.setMinutes(Math.round(t.getMinutes() / 15) * 15, 0, 0);
  const o = modal(`<div class="card-h"><h2>New appointment</h2></div>
    <label>Patient</label><select id="b-p">${people.map((p) => `<option value="${p.id}">${esc(p.name || "Unnamed")} · ${esc(p.phone)}</option>`).join("")}</select>
    <p class="muted" style="margin:6px 0 0">New patient? Register them first under Register patient.</p>
    <div class="grid" style="grid-template-columns:1fr 1fr;gap:12px">
      <div><label>Date</label><input type="date" id="b-d" value="${ymd(t)}"></div>
      <div><label>Time</label><input type="time" id="b-t" step="900" value="${String(t.getHours()).padStart(2, "0")}:${String(t.getMinutes()).padStart(2, "0")}"></div>
      <div><label>Duration</label><select id="b-m">${[10, 15, 20, 30, 45, 60].map((m) => `<option value="${m}" ${m === 15 ? "selected" : ""}>${m} min</option>`).join("")}</select></div>
      <div><label>Type</label><select id="b-k">${Object.entries(KIND).map(([k, [l]]) => `<option value="${k}">${l}</option>`).join("")}</select></div>
    </div>
    <label>Reason</label><input id="b-r" placeholder="e.g. BP review, fever follow-up">
    <div class="auth-error" id="b-err" hidden></div>
    <div class="row" style="margin-top:16px;justify-content:flex-end"><button class="btn ghost" id="b-cancel">Cancel</button><button class="btn" id="b-save">Book</button></div>`);
  $("#b-cancel", o).onclick = () => o.remove();
  $("#b-save", o).onclick = async () => {
    const start = new Date(`${$("#b-d", o).value}T${$("#b-t", o).value}`);
    try {
      await api("POST", "/api/schedule", {
        patient_id: Number($("#b-p", o).value), starts_at: start.toISOString(), minutes: Number($("#b-m", o).value),
        kind: $("#b-k", o).value, reason: $("#b-r", o).value || null,
      });
      o.remove();
      toast("Appointment booked");
      S.cal.day = day0(start);
      schedulePage();
    } catch (err) { const e = $("#b-err", o); e.textContent = err.message; e.hidden = false; }
  };
}

// ---------- start ----------
let resizeTimer;
addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => { if (S.page === "schedule" && !document.querySelector(".overlay")) schedulePage(); }, 200);
});

addEventListener("hashchange", () => {
  const [, page] = location.hash.slice(1).split("/");
  if (S.role && page && page !== S.page && ROLES[S.role].nav.concat([["patient"]]).some(([id]) => id === page)) {
    if (S.rec) { S.rec(); S.rec = null; }
    S.page = page;
    draw();
  }
});

(async function init() {
  addEventListener("online", () => { flushQueue(draw); draw(); });
  addEventListener("offline", () => shell());
  try { S.health = await loadHealth(); } catch { return showConnectionError(view()); }
  $("#clinic-name").textContent = S.health.clinic?.name || "";
  try {
    S.me = await api("GET", "/api/auth/me");
  } catch {
    location.replace("/login");
    return;
  }
  // Every page shows the signed-in person's own hospital.
  if (S.me.hospital) {
    S.health.clinic = { ...(S.health.clinic || {}), name: S.me.hospital.name };
    $("#clinic-name").innerHTML = `${esc(S.me.hospital.name)}<span class="hosp-id">${esc(S.me.hospital.id)}</span>`;
  }
  // The role is the signed-in person's role, never the one in the address bar.
  const [, page] = location.hash.slice(1).split("/");
  S.role = S.me.role;
  S.page = ROLES[S.role].nav.some(([id]) => id === page) ? page : "dashboard";
  location.hash = `${S.role}/${S.page}`;
  draw();
})();
