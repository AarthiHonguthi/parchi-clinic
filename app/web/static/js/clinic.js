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
    nav: [["dashboard", "Dashboard", "home"], ["register", "Register patient", "userPlus"], ["followups", "Follow-ups", "calendar"],
      ["referrals", "Referrals", "send"], ["patients", "Patients", "users"]],
    voice: null, // the compounder types; voice is for the doctor and pharmacist
  },
  doctor: {
    title: "Doctor", tint: "t-brand", icon: "steth", blurb: "Talks to the patient, checks the draft, approves.",
    nav: [["dashboard", "Dashboard", "home"], ["consult", "Consultation", "steth"], ["patients", "Patients", "users"], ["shelf", "Clinic shelf", "shelf"]],
    voice: ["Start the next consultation", "consult"],
  },
  pharmacist: {
    title: "Pharmacist", tint: "t-violet", icon: "pill", blurb: "Packs approved prescriptions and keeps stock right.",
    nav: [["dashboard", "Dashboard", "home"], ["packing", "Packing", "package"], ["shelf", "Shelf and stock", "shelf"], ["ledger", "Stock log", "list"]],
    voice: ['Say "ready" when packed', "packing"],
  },
};

const S = { role: null, page: "dashboard", visitId: null, speaker: "Doctor", shelf: [], rec: null, health: null };

const staffName = (role) => S.health?.staff?.find((s) => s.role === role)?.name || ROLES[role].title;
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
  $$("#nav a").forEach((a) => (a.onclick = () => go(a.dataset.page)));
  $("#who").innerHTML = `${avatar(staffName(S.role))}<div style="min-width:0"><b>${esc(staffName(S.role))}</b><span class="muted">${r.title}</span></div>
    <button class="icon-btn" id="switch" title="Switch role" style="margin-left:auto">${icon("swap")}</button>`;
  $("#switch").onclick = pickRole;
  $("#page-title").textContent = r.nav.find(([id]) => id === S.page)?.[1] || "Dashboard";
  $("#voicebar").hidden = !r.voice;
  if (r.voice) {
    $("#voicebar").innerHTML = `${icon("mic")}<span>${r.voice[0]}</span><span class="go">${icon("mic")}</span>`;
    $("#voicebar").onclick = () => go(r.voice[1], { autoListen: true });
  }
  const missing = Object.entries(S.health.keys).filter(([, ok]) => !ok).map(([k]) => k.replace(/_/g, " "));
  $("#status").innerHTML = !navigator.onLine
    ? `<span class="pill-status bad">Internet nahi hai, baad mein sync hoga</span>`
    : missing.length
      ? `<span class="pill-status warn" title="Using fallbacks: browser speech, rule parser, browser voice">Key not set: ${esc(missing.join(", "))}</span>`
      : `<span class="pill-status ok">Voice and AI live</span>`;
}

function counts(map) {
  Object.entries(map).forEach(([page, n]) => {
    const el = $(`[data-count="${page}"]`);
    if (el) { el.hidden = !n; el.textContent = n; }
  });
}

function pickRole() {
  const o = document.createElement("div");
  o.className = "overlay";
  o.innerHTML = `<div class="picker"><h2>Who is using this screen?</h2><p class="muted">Each person in the clinic gets their own workspace.</p>
    <div class="roles">${Object.entries(ROLES).map(([id, r]) => `<button class="role" data-role="${id}"><span class="ic ${r.tint}">${icon(r.icon)}</span>
      <b>${esc(staffName(id))}</b><span class="muted">${r.title} · ${r.blurb}</span></button>`).join("")}</div></div>`;
  document.body.append(o);
  $$(".role", o).forEach((b) => (b.onclick = () => {
    o.remove();
    S.role = b.dataset.role;
    try { localStorage.setItem("parchi-role", S.role); } catch { /* private mode */ }
    go("dashboard");
  }));
}

async function draw() {
  shell();
  const pages = {
    compounder: { dashboard: compounderHome, register: registerPage, followups: followupsPage, referrals: referralsPage, patients: patientsPage },
    doctor: { dashboard: doctorHome, consult: consultPage, patients: patientsPage, shelf: shelfPage },
    pharmacist: { dashboard: pharmacistHome, packing: packingPage, shelf: shelfPage, ledger: ledgerPage },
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

const stateBadge = (s) => ({ queued: '<span class="badge blue">Waiting</span>', recording: '<span class="badge red">Recording</span>',
  draft: '<span class="badge yellow">Draft</span>', approved: '<span class="badge green">Approved</span>', given: '<span class="badge brand">Given</span>' })[s] || `<span class="badge">${esc(s)}</span>`;

function queueList(q, onClick) {
  if (!q.length) return empty("clock", "Nobody is waiting.");
  return q.map((v, n) => `<div class="item ${onClick ? "click" : ""} ${v.id === S.visitId ? "sel" : ""}" data-visit="${v.id}">
    <span class="packet" style="background:#e8efff;color:#2563eb">${n + 1}</span>${avatar(v.name || v.phone, "sm")}
    <div class="t"><b>${esc(v.name || v.phone)}</b><span class="muted">${esc([v.age, v.sex].filter(Boolean).join(" · "))} · ${esc(v.phone)}</span></div>
    <span class="spacer"></span>${v.followup ? '<span class="badge green">Free follow-up</span>' : ""}${stateBadge(v.state)}</div>`).join("");
}

// ---------- compounder ----------
async function compounderHome() {
  const [st, q, people, fu, refs] = await Promise.all([api("GET", "/api/stats"), api("GET", "/api/queue"), api("GET", "/api/patients"),
    api("GET", "/api/followups"), api("GET", "/api/referrals")]);
  counts({ register: 0, followups: fu.needs_booking.length, referrals: refs.filter((r) => r.status === "needs_consent").length });
  view().innerHTML = `<div class="grid" style="gap:18px">
    <div class="grid g-hero">
      ${hero(`${greeting()}, <span>${esc(firstName("compounder"))}</span>`, "Their phone number is their ID. Ask for consent once, and nothing is recorded until they say yes.",
        `<button class="btn lg" id="h-reg">${icon("userPlus")} Register patient</button>`, "userPlus")}
      <div class="card"><div class="card-h"><h2>Waiting for the doctor</h2><span class="badge blue">${q.length}</span></div>${queueList(q.slice(0, 4))}</div>
    </div>
    <div class="grid g-stats">
      ${statCard(st.registered_today, "New patients today", "userPlus", "t-blue")}
      ${statCard(st.waiting, "Waiting", "clock", "t-yellow")}
      ${statCard(st.in_consultation, "With the doctor", "steth", "t-brand")}
      ${statCard(st.given_today, "Done today", "checkCircle", "t-green")}
    </div>
    <div class="card"><div class="card-h"><h2>Recent patients</h2><a id="all">View all</a></div>${patientRows(people.slice(0, 5))}</div>
  </div>`;
  $("#h-reg").onclick = () => go("register");
  $("#all").onclick = () => go("patients");
}

async function registerPage() {
  const q = await api("GET", "/api/queue");
  view().innerHTML = `<div class="grid g-main">
    <div>
      <div class="card"><div class="card-h"><h2>Register patient</h2></div>
        <label>Phone number (patient ID)</label><input id="c-phone" inputmode="numeric" maxlength="14" placeholder="98765 00001" autofocus>
        <div class="grid" style="grid-template-columns:2fr 1fr 1fr;gap:12px">
          <div><label>Name</label><input id="c-name"></div>
          <div><label>Age</label><input id="c-age" inputmode="numeric"></div>
          <div><label>Sex</label><select id="c-sex"><option></option><option>F</option><option>M</option><option>Other</option></select></div>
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
      });
      registered(r);
    } catch (e) { toast(e.message); }
  };
  $("#c-phone").onkeydown = (e) => e.key === "Enter" && $("#c-go").click();
}

function registered(r) {
  const p = r.patient;
  $("#c-result").innerHTML = `<div class="card">
    <div class="row">${avatar(p.name || p.phone)}<div><b style="font-size:16px">${esc(p.name || p.phone)}</b><div class="muted">${r.new ? "New patient" : "Returning patient"} · ${esc(p.phone)}</div></div></div>
    ${r.last ? `<p class="muted" style="margin:12px 0 0">Last visit: ${esc(r.last.complaints || "")} · ${r.last.items.map((i) => esc(i.brand)).join(", ")}</p>` : ""}
    ${r.needs_consent
      ? `<div style="margin-top:16px"><div class="muted">Ask the patient:</div><div class="consent">"Kya hum aapki parchi record kar sakte hain?"</div>
         <div class="row"><button class="btn lg" id="c-yes">${icon("check")} Haan, yes</button><button class="btn lg ghost" id="c-no">Nahi, no</button></div>
         <p class="muted">Without a yes, nothing is recorded.</p></div>`
      : `<div style="margin-top:16px"><button class="btn lg" id="c-queue">${icon("arrow")} Send to the doctor's queue</button></div>`}
  </div>`;
  const enqueue = async () => {
    try { await api("POST", `/api/patients/${p.id}/queue`); toast("Added to the doctor's queue"); go("register"); } catch (e) { toast(e.message); }
  };
  if (r.needs_consent) {
    $("#c-yes").onclick = async () => { await api("POST", `/api/patients/${p.id}/consent`, { yes: true }); enqueue(); };
    $("#c-no").onclick = () => toast("Okay. This visit will not be recorded.");
  } else $("#c-queue").onclick = enqueue;
}

function patientRows(people) {
  if (!people.length) return empty("users", "No patients yet.");
  return `<table><tr><th>Patient</th><th>Phone</th><th>Visits</th><th>Last visit</th><th>Last complaint</th></tr>
    ${people.map((p) => `<tr><td><div class="row" style="flex-wrap:nowrap">${avatar(p.name || p.phone, "sm")}<b>${esc(p.name || "Unnamed")}</b>
      <span class="muted">${esc([p.age, p.sex].filter(Boolean).join(" · "))}</span></div></td><td>${esc(p.phone)}</td><td>${p.visits}</td>
      <td class="muted">${p.last_visit ? when(p.last_visit) : "–"}</td><td class="muted">${esc(p.last_complaint || "")}</td></tr>`).join("")}</table>`;
}

async function patientsPage() {
  const people = await api("GET", "/api/patients");
  view().innerHTML = `<div class="card"><div class="card-h"><h2>All patients</h2><span class="badge">${people.length}</span></div>${patientRows(people)}</div>`;
}

// Follow-ups (compounder)
const isoDay = (offset) => { const d = new Date(); d.setDate(d.getDate() + offset); return d.toLocaleDateString("en-CA"); };
// when() only counts backwards; this shows a future UTC timestamp as a local date and time.
const onDate = (ts) => new Date(ts.replace(" ", "T") + "Z").toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
const parchiLine = (f) => f.items.map((i) => `${esc(i.brand)} ${i.days ?? "?"}d`).join(" · ");

async function followupsPage() {
  const fu = await api("GET", "/api/followups");
  counts({ followups: fu.needs_booking.length });
  const person = (f, right) => `<div class="row" style="flex-wrap:nowrap">${avatar(f.name || f.phone, "sm")}<div class="t" style="min-width:0"><b>${esc(f.name || f.phone)}</b>
    <div class="muted">${esc(f.phone)} · parchi ${f.parchi_date ? when(f.parchi_date) : ""}</div><div class="muted">${parchiLine(f)}</div></div><span class="spacer"></span>${right}</div>`;
  view().innerHTML = `<div class="grid g-main">
    <div class="card"><div class="card-h"><h2>Book a free follow-up</h2><span class="badge yellow">${fu.needs_booking.length}</span></div>
      ${fu.needs_booking.map((f) => `<div class="fu-row">${person(f, '<span class="badge red">Abhi theek nahi</span>')}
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
async function referralsPage() {
  const refs = await api("GET", "/api/referrals");
  const waiting = refs.filter((r) => r.status === "needs_consent");
  counts({ referrals: waiting.length });
  const head = (r) => `<div class="row" style="flex-wrap:nowrap">${avatar(r.name || r.phone, "sm")}<div class="t" style="min-width:0"><b>${esc(r.name || r.phone)}</b>
    <div class="muted">To ${esc(r.to_place)} · ${esc(r.reason)}</div></div><span class="spacer"></span>`;
  view().innerHTML = `<div class="grid g-main">
    <div class="card"><div class="card-h"><h2>Ask the patient</h2><span class="badge yellow">${waiting.length}</span></div>
      ${waiting.map((r) => `<div class="fu-row">${head(r)}</div>
        <div class="consent">"Kya ye record doosre doctor ke saath share karein?"</div>
        <div class="row"><button class="btn" data-yes="${r.id}">${icon("check")} Haan, share</button><button class="btn ghost" data-no="${r.id}">Nahi</button>
          <a class="link" data-peek="${r.id}">See what will be shared</a></div><div data-preview="${r.id}"></div></div>`).join("")
        || empty("send", "No referrals waiting. The doctor adds one from the consultation.")}
    </div>
    <div class="card"><div class="card-h"><h2>Handed over</h2></div>
      ${refs.filter((r) => r.status !== "needs_consent").map((r) => `<div class="fu-row">${head(r)}${r.status === "shared"
        ? `<a class="btn sm ghost" href="${esc(r.url)}" target="_blank" rel="noopener">Open</a>` : '<span class="badge">Declined</span>'}</div>
        ${r.status === "shared" ? `<div class="muted" style="margin-top:6px">Link sent on WhatsApp · expires ${onDate(r.expires_at)}</div>` : ""}</div>`).join("")
        || empty("send", "Nothing handed over yet.")}
    </div>
  </div>`;
  const answer = (id, yes) => async () => {
    try {
      const r = await api("POST", `/api/referrals/${id}/consent`, { yes });
      toast(yes ? `Shared. ${r.name || "The patient"} got the link on WhatsApp.` : "Okay. Nothing was shared.");
      referralsPage();
    } catch (e) { toast(e.message); }
  };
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
  const [st, q] = await Promise.all([api("GET", "/api/stats"), api("GET", "/api/queue")]);
  counts({ consult: q.length });
  const next = q[0];
  const rate = st.drug_name_error_rate;
  view().innerHTML = `<div class="grid" style="gap:18px">
    <div class="grid g-hero">
      ${hero(`${greeting()}, <span>${esc(staffName("doctor"))}</span>`,
        next ? `${esc(next.name || next.phone)} is next. Talk normally; the parchi drafts itself from your own shelf, and nothing goes out until you approve.` : "No one is waiting right now.",
        next ? `<button class="btn lg" id="h-next">${icon("mic")} Start consultation</button>` : "", "steth")}
      <div class="card" style="text-align:center"><div class="card-h"><h2>Drug-name accuracy</h2></div>
        <div class="ring" style="--p:${rate == null ? 0 : 100 - rate}"><div><span><b>${rate == null ? "–" : (100 - rate).toFixed(0) + "%"}</b><span class="muted">correct</span></span></div></div>
        <div class="muted">${st.drug_name_corrections} of ${st.drafted_items + st.drug_name_corrections} drafted medicines changed by you</div></div>
    </div>
    <div class="grid g-stats">
      ${statCard(st.waiting, "Waiting", "clock", "t-blue")}
      ${statCard(st.in_consultation, "Drafts open", "clipboard", "t-yellow")}
      ${statCard(st.approved_today, "Approved today", "checkCircle", "t-green")}
      ${statCard(st.patients, "Patients on record", "users", "t-violet")}
    </div>
    <div class="card"><div class="card-h"><h2>Today's queue</h2><a id="h-open">Open consultation</a></div>${queueList(q, true)}</div>
  </div>`;
  if (next) $("#h-next").onclick = () => go("consult", { visitId: next.id, autoListen: true });
  $("#h-open").onclick = () => go("consult");
  $$("[data-visit]").forEach((el) => (el.onclick = () => go("consult", { visitId: Number(el.dataset.visit) })));
}

async function consultPage() {
  const q = await api("GET", "/api/queue");
  counts({ consult: q.length });
  if (!S.visitId && q.length) S.visitId = q[0].id;
  if (!S.visitId) { view().innerHTML = `<div class="card">${empty("steth", "No one is waiting. New patients appear here once the compounder registers them.")}</div>`; return; }
  let v;
  try { v = await api("GET", `/api/visits/${S.visitId}`); } catch { S.visitId = null; return consultPage(); }
  const replies = (await api("GET", `/api/messages/${v.patient_id}`)).messages.filter((m) => m.direction === "in").slice(-3);
  const p = v.patient;
  view().innerHTML = `<div class="grid g-consult">
    <div class="grid" style="gap:18px">
      <div class="card"><div class="row" style="flex-wrap:nowrap">${avatar(p.name || p.phone)}<div><b style="font-size:16px">${esc(p.name || p.phone)}</b>
        <div class="muted">${esc([p.age, p.sex].filter(Boolean).join(" · "))} · ${esc(p.phone)}</div></div><span class="spacer"></span>${stateBadge(v.state)}</div>
        <div class="muted" style="margin-top:10px">Consent: ${p.consent_at ? "given" : "not given"}</div></div>
      <div class="card"><div class="card-h">${icon("history")}<h2>Last prescription</h2></div>
        ${v.last ? `<div class="muted" style="margin-bottom:6px">${when(v.last.approved_at || v.last.created_at)} · ${esc(v.last.complaints || "")}</div>
          ${v.last.items.map((i) => `<div class="item">${pill(i)}<div class="t"><b>${esc(i.brand)}</b><span class="muted">${esc(i.dose || "")} · ${esc(i.timing || "")} · ${i.days ?? "?"} days</span></div></div>`).join("")}
          <div class="row" style="margin-top:10px"><button class="btn sm ghost" id="c-read">${icon("volume")} Read aloud</button>
          ${["queued", "recording", "draft"].includes(v.state) ? `<button class="btn sm ghost" id="c-same">${icon("copy")} Same as last time</button>` : ""}</div>`
          : empty("history", "First visit.")}</div>
      ${v.followup ? followupCard(v.followup) : ""}
      ${replies.length ? `<div class="card"><div class="card-h">${icon("message")}<h2>Patient replies</h2></div>${replies.map((m) => `<div class="item"><div class="t"><b>${esc(m.text)}</b><span class="muted">${when(m.created_at)}</span></div></div>`).join("")}</div>` : ""}
      ${referCard(v)}
      <div class="card"><div class="card-h"><h2>Queue</h2></div>${queueList(q, true)}</div>
    </div>
    <div id="c-main"></div>
  </div>`;
  $$("[data-visit]").forEach((el) => (el.onclick = () => go("consult", { visitId: Number(el.dataset.visit) })));
  wireRefer(v);
  if (v.last) {
    $("#c-read").onclick = () => speak(v.last.items.map((i) => i.voice_line).join(" "));
    const same = $("#c-same");
    if (same) same.onclick = async () => { try { await api("POST", `/api/visits/${v.id}/same-as-last`); consultPage(); } catch (e) { toast(e.message); } };
  }
  const box = $("#c-main");
  if (v.state === "queued") {
    box.innerHTML = `<div class="card hero" style="text-align:center;padding:40px 28px"><h2>Ready when you are</h2>
      <p style="margin:8px auto 20px">Tap start and talk to ${esc(p.name || "the patient")} as you normally would. Only the transcript is kept; audio is deleted.</p>
      <button class="btn lg" id="c-start">${icon("mic")} Start visit</button></div>`;
    $("#c-start").onclick = async () => { try { await api("POST", `/api/visits/${v.id}/start`); S.autoListen = true; consultPage(); } catch (e) { toast(e.message); } };
    if (S.autoListen) { S.autoListen = false; $("#c-start").click(); }
  } else if (v.state === "recording") recording(v, box);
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
      <input id="ref-place" placeholder="Where to, for example District Hospital">
      <input id="ref-reason" placeholder="Reason">
      <button class="btn sm ghost" id="ref-go">${icon("send")} Save referral</button>
    </div>
    <p class="muted" style="margin:8px 0 0">Or say "isko district hospital refer kar do, reason". The compounder asks the patient before anything is shared.</p></div>`;
}

function wireRefer(v) {
  $("#ref-go").onclick = async () => {
    try {
      const r = await api("POST", "/api/referrals", { visit_id: v.id, to_place: $("#ref-place").value, reason: $("#ref-reason").value });
      toast(`Referral to ${r.to_place} saved. The compounder asks the patient for consent.`);
      consultPage();
    } catch (e) { toast(e.message); }
  };
}

function line(l, i) {
  if (l.unclear) return `<div class="msg unclear" data-line="${i}">saaf nahi suna · tap to repeat${l.text ? ` (${esc(l.text)})` : ""}</div>`;
  return `<div class="msg ${esc(l.speaker)}" data-line="${i}" data-flip="${esc(l.speaker)}" title="Tap if this was the other person" style="cursor:pointer"><small>${esc(l.speaker)}</small>${esc(l.text)}</div>`;
}

function recording(v, box) {
  const on = Boolean(S.rec);
  box.innerHTML = `<div class="card">
    <div class="row"><button class="mic lg ${on ? "on" : ""}" id="r-mic">${icon("mic")}</button>
      <div><b>${on ? "Listening" : "Tap the mic to listen"}</b> ${on ? '<span class="wave"><i></i><i></i><i></i><i></i><i></i></span>' : ""}
      <div class="muted">${KEYS.speech_to_text ? "Groq Whisper, Hindi-English" : "Browser speech recognition (no key set)"}</div></div>
      </div>
    <div class="card-h" style="margin:18px 0 8px"><h2>Live transcript</h2><span class="muted" style="margin-left:auto">${v.transcript.length} lines</span></div>
    <div class="transcript" id="r-lines">${v.transcript.map(line).join("") || empty("mic", "Nothing heard yet.")}</div>
    <div class="row" style="margin-top:12px;flex-wrap:nowrap"><input id="r-type" placeholder="Or type a line and press Enter"><button class="btn ghost" id="r-add">Add</button></div>
    <div class="row" style="margin-top:16px"><button class="btn sm ghost" id="r-demo">${icon("play")} Play demo conversation</button><span class="spacer"></span>
      <button class="btn lg" id="r-end">${icon("clipboard")} End visit</button></div></div>`;
  const add = async (text, unclear = false, voiceprint = null) => {
    if (!text && !unclear) return;
    await postLine(v.id, { speaker: "auto", text, unclear, voiceprint });
    if (LAST_RX.test(text) && v.last) { toast("Reading the last prescription"); speak(v.last.items.map((i) => i.voice_line).join(" ")); }
    // "isko district hospital refer kar do, <reason>": the server's rule picks out where and why.
    if (S.speaker === "Doctor" && REFER_RX.test(text)) {
      try { const r = await api("POST", "/api/referrals", { visit_id: v.id, text }); toast(`Referral to ${r.to_place} saved. The compounder asks the patient for consent.`); } catch (e) { toast(e.message); }
    }
    recording(Object.assign(await api("GET", `/api/visits/${v.id}`), { last: v.last }), box);
  };
  $("#r-mic").onclick = () => {
    if (S.rec) { S.rec(); S.rec = null; } else S.rec = startListening((text, unclear, vp) => add(text, unclear, vp));
    recording(v, box);
  };
  $$(".msg[data-flip]", box).forEach((el) => (el.onclick = async () => {
    const to = el.dataset.flip === "Doctor" ? "Patient" : "Doctor";
    await api("PATCH", `/api/visits/${v.id}/lines/${el.dataset.line}`, { speaker: to });
    recording(Object.assign(await api("GET", `/api/visits/${v.id}`), { last: v.last }), box);
  }));
  $("#r-add").onclick = () => { const t = $("#r-type").value.trim(); $("#r-type").value = ""; add(t); };
  $("#r-type").onkeydown = (e) => e.key === "Enter" && $("#r-add").click();
  $$(".msg.unclear", box).forEach((el) => (el.onclick = async () => {
    const fix = window.prompt("Say or type that part again:");
    if (fix === null) return;
    await api("PATCH", `/api/visits/${v.id}/lines/${el.dataset.line}`, fix.trim() ? { text: fix } : { delete: true });
    consultPage();
  }));
  $("#r-demo").onclick = async () => {
    // Sent without labels, so the demo shows automatic speaker detection.
    for (const [, text] of await api("GET", "/api/demo-script")) await api("POST", `/api/visits/${v.id}/lines`, { speaker: "auto", text });
    consultPage();
  };
  $("#r-end").onclick = async () => {
    if (S.rec) { S.rec(); S.rec = null; }
    const b = $("#r-end");
    b.disabled = true;
    b.textContent = "Drafting the parchi...";
    try {
      const d = await api("POST", `/api/visits/${v.id}/end`);
      toast(d.provider === "groq" ? "Drafted by Groq, checked against your shelf" : "Drafted by the rule parser (no AI key), checked against your shelf");
    } catch (e) { toast(e.message); }
    consultPage();
  };
  const t = $("#r-lines");
  t.scrollTop = t.scrollHeight;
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
    said ? check(said) : toast("Saaf nahi suna, dobara boliye");
  };
}

async function draft(v, box) {
  if (!S.shelf.length) S.shelf = await api("GET", "/api/shelf");
  const blocked = v.items.some((i) => i.status !== "green");
  const tally = ["green", "yellow", "red"].map((s) => [s, v.items.filter((i) => i.status === s).length]).filter(([, n]) => n);
  box.innerHTML = `<div class="card">
    <div class="card-h"><h2>Draft prescription</h2>${v.voices ? `<span class="badge blue">${v.voices} voice${v.voices > 1 ? "s" : ""} heard</span>` : ""}${tally.map(([s, n]) => `<span class="badge ${s}">${n} ${s}</span>`).join("")}</div>
    <div class="grid g-2" style="gap:10px;margin-bottom:14px">
      <div><div class="muted">Complaints</div><b>${esc(v.complaints || "–")}</b></div>
      <div><div class="muted">Findings</div><b>${esc(v.findings || "–")}</b>${v.diagnosis ? `<div class="muted">Diagnosis: ${esc(v.diagnosis)}</div>` : ""}</div></div>
    ${v.patient_mentioned.length ? `<div style="margin-bottom:12px"><span class="muted">Patient mentioned (not prescribed):</span> ${v.patient_mentioned.map((x) => `<span class="chip">${esc(x)}</span>`).join("")}</div>` : ""}
    ${v.items.map(rxRow).join("") || empty("pill", "No medicines heard.")}
    <div class="fix">
      <div class="row" style="flex-wrap:nowrap"><button class="mic" id="d-mic" title="Bolkar theek karein">${icon("mic")}</button>
        <input id="d-fix" placeholder='Bolkar ya likhkar theek karein: "Dolo nahi, Crocin", "Azithral teen din", "Cetzine hata do"'>
        <button class="btn ghost" id="d-check">Check</button></div>
      <div id="d-plan"></div>
    </div>
    <div class="row" style="margin-top:6px;flex-wrap:nowrap"><select id="d-add" style="max-width:320px"><option value="">+ Add a medicine from the shelf</option>
      ${S.shelf.map((m) => `<option value="${m.id}">${esc(m.brand)} (${m.stock} in stock)</option>`).join("")}</select>
      <span class="spacer"></span><button class="btn lg" id="d-ok" ${blocked || !v.items.length ? "disabled" : ""}>${icon("check")} Approve and send</button></div>
    ${blocked ? '<p class="muted" style="text-align:right;margin:8px 0 0">Fix the yellow and red rows first. The server will not accept approval before that.</p>' : ""}
  </div>`;
  const patch = async (id, change) => { try { draft(await api("PATCH", `/api/visits/${v.id}/items/${id}`, change), box); } catch (e) { toast(e.message); } };
  $$("[data-opt]", box).forEach((b) => (b.onclick = () => patch(b.dataset.item, { medicine_id: Number(b.dataset.opt) })));
  $$("[data-field]", box).forEach((el) => (el.onchange = () => patch(el.dataset.item, { [el.dataset.field]: el.dataset.field === "days" ? (el.value ? Number(el.value) : null) : el.value || null })));
  $$("[data-del]", box).forEach((b) => (b.onclick = async () => draft(await api("DELETE", `/api/visits/${v.id}/items/${b.dataset.del}`), box)));
  $("#d-add").onchange = async (e) => { if (e.target.value) draft(await api("POST", `/api/visits/${v.id}/items`, { medicine_id: Number(e.target.value) }), box); };
  wireCorrection(v, box);
  $("#d-ok").onclick = async () => {
    try { await api("POST", `/api/visits/${v.id}/approve`); toast("Approved and sent to the pharmacist"); S.visitId = null; go("consult"); } catch (e) { toast(e.message); }
  };
}

function rxRow(i) {
  const name = i.brand || i.heard || "?";
  const sel = (field, opts, val) => `<select data-item="${i.id}" data-field="${field}" class="${val ? "" : "missing"}"><option value="">${field}?</option>${opts.map((o) => `<option ${o === val ? "selected" : ""}>${o}</option>`).join("")}</select>`;
  return `<div class="rx ${i.status}">
    <div class="row" style="flex-wrap:nowrap">${medPhoto(i)}<div style="min-width:0"><div class="name">${esc(name)}</div>
      ${i.heard && i.heard.toLowerCase() !== name.toLowerCase() ? `<div class="heard">Heard: "${esc(i.heard)}"</div>` : ""}
      ${i.flag_reason ? `<div class="flag">${esc(i.flag_reason)}</div>` : ""}</div>
      <span class="spacer"></span><span class="badge ${i.status}">${i.status}</span><button class="icon-btn" data-del="${i.id}" title="Remove">${icon("x")}</button></div>
    ${i.status === "yellow" && !i.medicine_id && i.options.length ? `<div class="row" style="margin-top:10px"><span class="muted">Which one?</span>${i.options.map((o) => `<button class="opt" data-item="${i.id}" data-opt="${o.medicine_id}">${esc(o.brand)}</button>`).join("")}</div>` : ""}
    <div class="fields">${sel("dose", DOSES, i.dose)}${sel("timing", TIMINGS, i.timing)}
      <input type="number" min="1" max="365" data-item="${i.id}" data-field="days" value="${i.days ?? ""}" placeholder="days?" class="${i.days ? "" : "missing"}">
      <span class="muted">Qty ${i.qty ?? "?"}</span></div></div>`;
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
      <div class="card"><div class="card-h"><h2>Waiting to pack</h2><a id="h-all">Open packing</a></div>
        ${packing.length ? packing.map((v) => `<div class="item click" data-pack="${v.id}">${avatar(v.patient.name)}<div class="t"><b>${esc(v.patient.name || v.patient.phone)}</b>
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
}

async function packingPage(result) {
  const packing = await api("GET", "/api/pharmacy/packing");
  counts({ packing: packing.length });
  view().innerHTML = `${result || ""}<div class="grid" style="gap:18px">${packing.length ? packing.map(packCard).join("") : `<div class="card">${empty("package", "No approved prescriptions waiting.")}</div>`}</div>`;
  $$("[data-ready]").forEach((b) => (b.onclick = () => give(Number(b.dataset.ready))));
  $$("[data-say]").forEach((b) => (b.onclick = async () => {
    b.classList.add("on");
    const said = await listenOnce();
    b.classList.remove("on");
    const c = await api("POST", "/api/pharmacy/command", { text: said });
    if (c.action === "ready") give(Number(b.dataset.say));
    else toast(`${c.message}${said ? ` (heard "${said}")` : ""}`);
  }));
  if (S.autoListen && packing.length) { S.autoListen = false; $("[data-say]").click(); }
}

function packCard(v) {
  return `<div class="card"><div class="card-h">${avatar(v.patient.name)}<div><h2>${esc(v.patient.name || v.patient.phone)}</h2><span class="muted">${esc(v.patient.phone)} · approved ${when(v.approved_at)}</span></div>
      <span class="badge green" style="margin-left:auto">Approved by doctor</span></div>
    ${v.items.map((i) => `<div class="item"><span class="packet">${i.packet_no}</span>${medPhoto(i)}
      <div class="t"><b>${esc(i.brand)} <span class="muted">× ${i.qty}</span></b><span class="muted">${esc(i.dose)} · ${esc(i.timing || "")} · ${i.days} days · batch ${esc(i.from_batch || "–")}</span>
      ${i.in_stock < i.qty ? `<div style="color:var(--red-strong);font-weight:600;font-size:13px">Only ${i.in_stock} in stock: give these, the rest stays pending</div>` : ""}</div></div>`).join("")}
    <div class="row" style="margin-top:14px"><button class="mic" data-say="${v.id}" title='Say "ready" or "ho gaya"'>${icon("mic")}</button>
      <span class="muted">Say "ready" or "ho gaya"</span><span class="spacer"></span><button class="btn lg" data-ready="${v.id}">${icon("check")} Ready</button></div></div>`;
}

async function give(visitId) {
  const key = "give-" + visitId;
  let rid = sessionStorage.getItem(key);
  if (!rid) { rid = crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`; sessionStorage.setItem(key, rid); }
  try {
    const r = await api("POST", `/api/pharmacy/${visitId}/give`, { request_id: rid });
    const bill = `<div class="card" style="margin-bottom:18px"><div class="card-h"><span class="ic t-green" style="width:36px;height:36px;border-radius:10px;display:grid;place-items:center">${icon("check")}</span><h2>Stock updated · bill ready</h2></div>
      <table><tr><th>#</th><th>Medicine</th><th class="num">Qty</th><th>Batch</th><th class="num">Amount</th></tr>
      ${r.bill.lines.map((l) => `<tr class="billrow"><td>${l.packet_no}</td><td>${esc(l.brand)} ${l.pending ? `<span class="badge yellow">${l.pending} pending</span>` : ""}</td><td class="num">${l.qty}</td>
        <td class="muted">${l.batches.map((b) => esc(b.batch_no)).join(", ")}</td><td class="num">${rupees(l.amount_paise)}</td></tr>`).join("")}
      <tr class="tot"><td colspan="4">Total</td><td class="num">${rupees(r.bill.total_paise)}</td></tr></table>
      ${r.low_stock.length ? `<p style="color:var(--red-strong);font-weight:600;margin:12px 0 0">${icon("alert")} Low stock: ${r.low_stock.map((m) => `${esc(m.brand)} (${m.stock} left)`).join(", ")}</p>` : ""}
      <p class="muted" style="margin:8px 0 0">The patient's voice note and medicine photos are on their phone.</p></div>`;
    packingPage(bill);
  } catch (e) { toast(e.message); }
}

async function shelfPage() {
  const shelf = await api("GET", "/api/shelf");
  view().innerHTML = `<div class="card"><div class="card-h"><h2>Clinic shelf</h2><span class="badge">${shelf.length} medicines</span></div>
    <table><tr><th>Medicine</th><th>Salt</th><th>Batches (oldest expiry first)</th><th>Stock</th><th class="num">Price</th></tr>
    ${shelf.map((m) => `<tr><td><div class="row" style="flex-wrap:nowrap">${medPhoto(m)}<div><b>${esc(m.brand)}</b><div class="muted">${esc(m.strength || "")} · ${esc(m.form)}</div></div></div></td>
      <td class="muted">${esc(m.salt)}</td>
      <td>${m.batches.map((b) => `<span class="badge ${b.expired ? "red" : "brand"}" title="${b.qty} units">${esc(b.batch_no)} · ${b.expired ? "EXPIRED" : esc(b.expiry.slice(0, 7))}</span>`).join(" ")}</td>
      <td><div class="row" style="flex-wrap:nowrap"><div class="bar ${m.low ? "low" : ""}"><i style="width:${Math.min(100, (100 * m.stock) / Math.max(1, m.reorder_level * 4))}%"></i></div>
        <b class="${m.low ? "" : ""}" style="${m.low ? "color:var(--red-strong)" : ""}">${m.stock}</b></div></td><td class="num">${rupees(m.price_paise)}</td></tr>`).join("")}</table></div>`;
}

async function ledgerPage() {
  const rows = await api("GET", "/api/shelf/ledger");
  view().innerHTML = `<div class="card"><div class="card-h"><h2>Stock log</h2><span class="muted" style="margin-left:auto">Append-only. Nothing here is ever edited or deleted.</span></div>
    <table><tr><th>When</th><th>Medicine</th><th>Batch</th><th>Reason</th><th class="num">Change</th></tr>
    ${rows.map((r) => `<tr><td class="muted">${when(r.created_at)}</td><td><b>${esc(r.brand)}</b></td><td class="muted">${esc(r.batch_no)}</td>
      <td><span class="badge ${r.reason === "given" ? "blue" : "brand"}">${esc(r.reason)}${r.visit_id ? ` · visit ${r.visit_id}` : ""}</span></td>
      <td class="num" style="font-weight:700;color:${r.delta < 0 ? "var(--red-strong)" : "var(--green)"}">${r.delta > 0 ? "+" : ""}${r.delta}</td></tr>`).join("")}</table></div>`;
}

// ---------- start ----------
(async function init() {
  addEventListener("online", () => { flushQueue(draw); draw(); });
  addEventListener("offline", () => shell());
  try { S.health = await loadHealth(); } catch { return showConnectionError(view()); }
  $("#clinic-name").textContent = S.health.clinic?.name || "";
  const [role, page] = location.hash.slice(1).split("/");
  let saved = null;
  try { saved = localStorage.getItem("parchi-role"); } catch { /* private mode */ }
  S.role = ROLES[role] ? role : ROLES[saved] ? saved : null;
  S.page = page || "dashboard";
  if (!S.role) { S.role = "doctor"; shell(); pickRole(); } else draw();
})();
