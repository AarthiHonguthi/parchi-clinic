"use strict";
/* Demo of the patient's WhatsApp. Separate from the clinic dashboard on purpose. */

let patientId = null;
let messages = [];

const time = (ts) => new Date(ts.replace(" ", "T") + "Z").toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
const bars = () => Array.from({ length: 28 }, (_, i) => `<i style="height:${6 + ((i * 7919) % 19)}px"></i>`).join("");

function bubble(m, n) {
  if (m.direction === "in") return `<div class="b in">${esc(m.text)}<time>${time(m.created_at)} ✓✓</time></div>`;
  if (m.kind === "voice") {
    return `<div class="b"><div class="vn"><button class="play" data-play="${n}">${icon("play")}</button><span class="bars">${bars()}</span>
      <button class="speed" data-play="${n}" data-rate="0.8" title="Slower">0.8×</button></div>
      <div class="vn-text">${esc(m.text)}</div><time>${time(m.created_at)}</time></div>`;
  }
  if (m.kind === "pdf" || m.kind === "appointment") {
    return `<div class="b"><a class="doc" href="${esc(m.payload.url)}" target="_blank" rel="noopener">
      <span class="doc-ic">PDF</span><span><b>${esc(m.payload.name || "Parchi.pdf")}</b><span class="muted" style="display:block;font-size:12px">Tap to open · valid 7 days</span></span></a>
      <div style="font-size:13px;margin-top:6px">${esc(m.text)}</div><time>${time(m.created_at)}</time></div>`;
  }
  if (m.kind === "history") {
    return `<div class="b"><div style="font-size:13px">${esc(m.text)}</div>
      <a class="doc" href="${esc(m.payload.url)}" target="_blank" rel="noopener" style="margin-top:6px">
      <span class="doc-ic">LINK</span><span><b>${esc(m.payload.name || "Medical history")}</b><span class="muted" style="display:block;font-size:12px">Tap to open · always up to date</span></span></a>
      <time>${time(m.created_at)}</time></div>`;
  }
  if (m.kind === "photos") {
    return `<div class="b"><b>${esc(m.text)}</b>${m.payload.items.map((i) => `<div class="med"><span class="packet">${i.packet_no}</span>${medPhoto(i)}
      <div><b>${esc(i.brand)}</b> <span class="muted">× ${i.qty ?? ""}</span><div class="muted" style="font-size:12px">${esc(i.line)}</div></div></div>`).join("")}<time>${time(m.created_at)}</time></div>`;
  }
  // Check-in: two buttons until the patient taps one
  if (m.kind === "checkin") {
    const done = messages.some((x) => x.direction === "in" && x.payload?.checkin === m.payload.reminder_id);
    return `<div class="b">${esc(m.text)}${done ? "" : `<div class="wa-btns">${m.payload.options.map((o, i) =>
      `<button data-checkin="${m.payload.reminder_id}" data-ok="${i === 0}">${esc(o)}</button>`).join("")}</div>`}<time>${time(m.created_at)}</time></div>`;
  }
  // Dose reminder (plan 0015): Le li / Baad mein / Nahi li until the patient answers
  if (m.kind === "dose_reminder") {
    const done = messages.some((x) => x.direction === "in" && x.payload?.reminder_id === m.payload.reminder_id);
    return `<div class="b">${esc(m.text)}${done ? "" : `<div class="wa-btns">${m.payload.options.map((o, i) =>
      `<button data-dose="${m.payload.reminder_id}" data-answer="${["yes", "later", "no"][i]}">${esc(o)}</button>`).join("")}</div>`}<time>${time(m.created_at)}</time></div>`;
  }
  // Referral: read-only link that opens in a new tab
  if (m.kind === "referral") {
    return `<div class="b">${esc(m.text.replace(m.payload.url, ""))}<a class="wa-link" href="${esc(m.payload.url)}" target="_blank" rel="noopener">
      Referral summary · ${esc(m.payload.place)}<span>Read-only · PDF inside</span></a><time>${time(m.created_at)}</time></div>`;
  }
  return `<div class="b">${esc(m.text)}<time>${time(m.created_at)}</time></div>`;
}

async function drawThread() {
  if (!patientId) return;
  const t = await api("GET", `/api/messages/${patientId}`);
  const chat = $("#chat");
  const atEnd = chat.scrollTop + chat.clientHeight >= chat.scrollHeight - 40;
  const changed = t.messages.length !== messages.length;
  messages = t.messages;
  $("#clinic").textContent = t.clinic;
  $("#clinic-av").textContent = initials(t.clinic);
  chat.innerHTML = messages.map(bubble).join("") || '<div class="empty">No messages yet. They arrive after the pharmacist packs the medicines.</div>';
  $$("[data-play]", chat).forEach((b) => (b.onclick = () => {
    const m = messages[b.dataset.play];
    speak(m.text, Number(b.dataset.rate || 1), (m.payload && m.payload.language) || "hi-IN");
  }));
  $$("[data-checkin]", chat).forEach((b) => (b.onclick = async () => {
    try { await api("POST", `/api/checkins/${b.dataset.checkin}/answer`, { ok: b.dataset.ok === "true" }); drawThread(); } catch (e) { toast(e.message); }
  }));
  $$("[data-dose]", chat).forEach((b) => (b.onclick = async () => {
    try { await api("POST", `/api/doses/${b.dataset.dose}/answer`, { patient_id: patientId, answer: b.dataset.answer }); drawThread(); } catch (e) { toast(e.message); }
  }));
  if (atEnd || changed) chat.scrollTop = chat.scrollHeight;
}

// The latest dose reminder still waiting for an answer, so a typed "avunu" answers it.
function openDose() {
  const asked = messages.filter((m) => m.kind === "dose_reminder").pop();
  if (!asked) return null;
  const rid = asked.payload.reminder_id;
  return messages.some((x) => x.direction === "in" && x.payload?.reminder_id === rid) ? null : rid;
}

async function send(text) {
  if (!text.trim()) return;
  const rid = openDose();
  if (rid) {
    try {
      const r = await api("POST", `/api/doses/${rid}/answer`, { patient_id: patientId, text });
      if (r.heard) return drawThread();
    } catch { /* already answered: keep it as a plain reply */ }
  }
  await api("POST", `/api/messages/${patientId}/reply`, { text });
  drawThread();
}

// ---------- Saathi's call (plan 0015) ----------
/* A reminder call rings here when no real phone line is set up (or Twilio refused). The page
   must be open with the screen on: a web page cannot ring a locked phone. One tap on "Enable
   calls" unlocks sound (browsers block audio until you touch the page), asks for the mic once
   and keeps the screen awake. */
const call = { id: null, info: null, ctx: null, ringing: null, live: false, buttonsOnly: false };
const SR_CLASS = window.SpeechRecognition || window.webkitSpeechRecognition;

function ringStart() {
  if (!call.ctx) return;
  const beep = () => {
    [440, 480].forEach((f) => {
      const o = call.ctx.createOscillator(), g = call.ctx.createGain();
      o.frequency.value = f; g.gain.value = 0.08;
      o.connect(g).connect(call.ctx.destination);
      o.start(); o.stop(call.ctx.currentTime + 1.2);
    });
    navigator.vibrate?.([800, 400, 800]);
  };
  beep();
  call.ringing = setInterval(beep, 3000);
}
function ringStop() { clearInterval(call.ringing); call.ringing = null; navigator.vibrate?.(0); }

async function enableCalls() {
  try {
    call.ctx = call.ctx || new (window.AudioContext || window.webkitAudioContext)();
    await call.ctx.resume();
  } catch { /* no Web Audio: the call still shows, just silently */ }
  try { await navigator.wakeLock?.request("screen"); } catch { /* not supported */ }
  try {
    const s = await navigator.mediaDevices.getUserMedia({ audio: true });
    s.getTracks().forEach((t) => t.stop());
  } catch { call.buttonsOnly = true; }
  speechSynthesis?.getVoices();
  $("#enable-calls").hidden = true;
  toast(call.buttonsOnly ? "Calls on. No mic here, use the buttons." : "Calls on. Keep this page open.");
}

function sayOne(line, lang) {
  return new Promise((resolve) => {
    $("#call-caption").textContent = line.text;
    const browserVoice = () => {
      if (!window.speechSynthesis) return resolve();
      const u = new SpeechSynthesisUtterance(line.text);
      u.lang = lang; u.rate = 0.9;
      const v = bestVoice(lang); if (v) u.voice = v;
      u.onend = u.onerror = () => resolve();
      speechSynthesis.cancel(); speechSynthesis.speak(u);
    };
    if (!line.audio) return browserVoice();
    const a = new Audio(line.audio);
    a.onended = () => resolve();
    a.onerror = browserVoice;
    a.play().catch(browserVoice);
  });
}

async function sayAll(lines) {
  for (const line of lines) {
    if (!call.live) return;
    await sayOne(line, call.info.speech_lang);
  }
}

function hearOnce() {
  // Browser speech recognition first (free, instant, knows te-IN / hi-IN / en-IN in Chrome).
  return new Promise((resolve) => {
    if (call.buttonsOnly || !SR_CLASS) return resolve(null);
    const r = new SR_CLASS();
    r.lang = call.info.speech_lang;
    r.maxAlternatives = 1;
    let done = false;
    r.onresult = (e) => { done = true; resolve(e.results[0][0].transcript); };
    r.onerror = (e) => { if (e.error === "not-allowed") call.buttonsOnly = true; if (!done) resolve(e.error === "no-speech" ? "" : null); };
    r.onend = () => !done && resolve("");
    call.recog = r;
    r.start();
  });
}

function showCall(state) {
  const box = $("#call");
  box.hidden = !state;
  box.dataset.state = state || "";
  if (!state) return;
  $("#call-name").textContent = call.info.caller;
  $("#call-sub").textContent = state === "ringing" ? (call.info.attempt === 2 ? "Calling again…" : "Incoming call…") : "On call";
}

const HEARD = { taken: "✓", not_yet: "later", not_taken: "✕", unclear: "?" };

function showMed(t) {
  // Each medicine with what Saathi has understood so far.
  $("#call-med").innerHTML = (t.medicines || []).map((m) =>
    `<div><span class="dot" style="background:${esc(m.hex || "#ccc")}"></span>${esc(m.brand)} <span class="muted">${esc(HEARD[m.outcome] || "")}</span></div>`).join("");
}

async function turn(t) {
  showMed(t);
  $("#call-heard").textContent = "";
  await sayAll(t.lines);
  if (t.done || !call.live) return endCall("Call ended. Thank you.");
  listenLoop();
}

async function listenLoop() {
  if (!call.live) return;
  $("#call-heard").textContent = call.buttonsOnly || !SR_CLASS ? "Tap an answer" : "Listening…";
  const said = await hearOnce();
  if (!call.live || said === null) return; // buttons only: wait for a tap
  $("#call-heard").textContent = said ? `“${said}”` : "";
  answer({ text: said });
}

async function answer(body) {
  if (!call.live) return;
  try { call.recog?.abort(); } catch { /* not listening */ }
  speechSynthesis?.cancel();
  try { turn(await api("POST", `/api/calls/${call.id}/reply`, body)); } catch (e) { endCall(e.message); }
}

async function pickUp() {
  ringStop();
  try {
    const t = await api("POST", `/api/calls/${call.id}/pickup`);
    call.live = true;
    showCall("live");
    turn(t);
  } catch (e) { endCall(e.message); }
}

function endCall(msg) {
  const wasLive = call.live;
  call.live = false;
  ringStop();
  try { call.recog?.abort(); } catch { /* not listening */ }
  showCall(null);
  if (msg) toast(msg);
  call.id = null;
  if (wasLive) drawThread();
}

async function pollCall() {
  if (!patientId || call.live) return;
  let c = null;
  try { c = (await api("GET", `/api/calls/incoming/${patientId}`)).call; } catch { return; }
  if (c && c.call_id !== call.id) {
    call.id = c.call_id; call.info = c;
    showCall("ringing"); ringStart();
  } else if (!c && call.id && !call.live) {
    endCall("Missed call from Saathi");
  }
}

function setupCall() {
  $("#enable-calls").onclick = enableCalls;
  $("#call-accept").onclick = pickUp;
  $("#call-decline").onclick = async () => { const id = call.id; endCall(); if (id) api("POST", `/api/calls/${id}/decline`).catch(() => {}); };
  $("#call-hangup").onclick = async () => { const id = call.id; endCall("You hung up."); if (id) api("POST", `/api/calls/${id}/hangup`).catch(() => {}); };
  $$("[data-call-answer]").forEach((b) => (b.onclick = () => answer({ answer: b.dataset.callAnswer })));
  setInterval(pollCall, 2000);
}

(async function init() {
  try { await loadHealth(); } catch { return showConnectionError($("#chat")); }
  const people = await api("GET", "/api/messages");
  const fromUrl = Number(new URLSearchParams(location.search).get("patient"));
  patientId = people.some((p) => p.id === fromUrl) ? fromUrl : people[0]?.id;
  $("#who").innerHTML = people.map((p) => `<option value="${p.id}" ${p.id === patientId ? "selected" : ""}>${esc(p.name || p.phone)} · ${esc(p.phone)}</option>`).join("");
  $("#who").onchange = (e) => { patientId = Number(e.target.value); messages = []; endCall(); drawThread(); };
  $("#mic").innerHTML = icon("mic");
  $("#mic").onclick = async (e) => {
    const b = e.currentTarget;
    b.classList.add("on");
    const said = await listenOnce();
    b.classList.remove("on");
    said ? send(said) : toast("Saaf nahi suna");
  };
  $("#text").onkeydown = (e) => { if (e.key === "Enter") { send(e.target.value); e.target.value = ""; } };
  setupCall();
  drawThread();
  setInterval(drawThread, 4000);
})();
