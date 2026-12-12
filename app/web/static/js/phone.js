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
  if (atEnd || changed) chat.scrollTop = chat.scrollHeight;
}

async function send(text) {
  if (!text.trim()) return;
  await api("POST", `/api/messages/${patientId}/reply`, { text });
  drawThread();
}

(async function init() {
  try { await loadHealth(); } catch { return showConnectionError($("#chat")); }
  const people = await api("GET", "/api/messages");
  const fromUrl = Number(new URLSearchParams(location.search).get("patient"));
  patientId = people.some((p) => p.id === fromUrl) ? fromUrl : people[0]?.id;
  $("#who").innerHTML = people.map((p) => `<option value="${p.id}" ${p.id === patientId ? "selected" : ""}>${esc(p.name || p.phone)} · ${esc(p.phone)}</option>`).join("");
  $("#who").onchange = (e) => { patientId = Number(e.target.value); messages = []; drawThread(); };
  $("#mic").innerHTML = icon("mic");
  $("#mic").onclick = async (e) => {
    const b = e.currentTarget;
    b.classList.add("on");
    const said = await listenOnce();
    b.classList.remove("on");
    said ? send(said) : toast("Saaf nahi suna");
  };
  $("#text").onkeydown = (e) => { if (e.key === "Enter") { send(e.target.value); e.target.value = ""; } };
  drawThread();
  setInterval(drawThread, 4000);
})();
