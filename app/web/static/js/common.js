"use strict";
/* Shared helpers for the clinic dashboard and the patient-phone demo. */

const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const rupees = (paise) => "₹" + (paise / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 });
const initials = (name) => String(name || "?").split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase();
const AVATAR_COLOURS = ["#216fb3", "#3287b3", "#183847", "#2bb7c8", "#7c3aed", "#db2777", "#ea580c"];
const avatar = (name, cls = "") => `<span class="avatar ${cls}" style="background:${AVATAR_COLOURS[[...String(name || "")].reduce((a, c) => a + c.charCodeAt(0), 0) % AVATAR_COLOURS.length]}">${esc(initials(name))}</span>`;
const when = (ts) => {
  if (!ts) return "";
  const d = new Date(ts.replace(" ", "T") + "Z");
  const midnight = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const days = Math.round((midnight(new Date()) - midnight(d)) / 86400000);
  const time = d.toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
  return days <= 0 ? `Today, ${time}` : days === 1 ? "Yesterday" : `${days} days ago`;
};

const ICONS = {
  search: '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>',
  eye: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
  eyeOff: '<path d="M2 12s3.6-7 10-7c2 0 3.8.7 5.3 1.7M22 12s-3.6 7-10 7c-2 0-3.8-.7-5.3-1.7"/><circle cx="12" cy="12" r="3"/><path d="M3 3l18 18"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>',
  bell: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
  home: '<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
  userPlus: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M19 8v6M22 11h-6"/>',
  steth: '<path d="M5 3H4a2 2 0 0 0-2 2v4a6 6 0 0 0 12 0V5a2 2 0 0 0-2-2h-1"/><path d="M8 15v1a6 6 0 0 0 12 0v-4"/><circle cx="20" cy="10" r="2"/>',
  pill: '<path d="m10.5 20.5 10-10a4.95 4.95 0 1 0-7-7l-10 10a4.95 4.95 0 1 0 7 7Z"/><path d="m8.5 8.5 7 7"/>',
  package: '<path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5M12 22V12M7.5 4.3l9 5.1"/>',
  mic: '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M19 10v2a7 7 0 0 1-14 0v-2M12 19v3"/>',
  clipboard: '<rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2M9 12h6M9 16h6"/>',
  clock: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  checkCircle: '<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>',
  alert: '<path d="m21.7 18-8-14a2 2 0 0 0-3.4 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.7-3Z"/><path d="M12 9v4M12 17h.01"/>',
  target: '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
  rupee: '<path d="M6 3h12M6 8h12M6 13l8.5 8M6 13h3a5 5 0 0 0 0-10"/>',
  swap: '<path d="M16 3h5v5M4 20 21 3M21 16v5h-5M15 15l6 6M4 4l5 5"/>',
  play: '<path d="M7 4v16l13-8z" fill="currentColor"/>',
  phone: '<rect x="5" y="2" width="14" height="20" rx="2"/><path d="M12 18h.01"/>',
  history: '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5M12 7v5l4 2"/>',
  upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m17 8-5-5-5 5M12 3v12"/>',
  copy: '<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
  volume: '<path d="M11 5 6 9H2v6h4l5 4V5zM15.5 8.5a5 5 0 0 1 0 7M19 5a10 10 0 0 1 0 14"/>',
  shelf: '<path d="M3 3h18v5H3zM5 8v13h14V8M10 13h4"/>',
  calendar: '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  send: '<path d="m22 2-7 20-4-9-9-4z"/><path d="M22 2 11 13"/>',
  message: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  sparkle: '<path d="M12 3l1.9 5.8L20 10l-6.1 1.2L12 17l-1.9-5.8L4 10l6.1-1.2z"/>',
  wifiOff: '<path d="M2 2l20 20M8.5 16.5a5 5 0 0 1 7 0M2 8.8a15 15 0 0 1 4.2-2.6M10.7 5.1A15 15 0 0 1 22 8.8M5 12.9a10 10 0 0 1 5.2-2.6M16.9 12.4a10 10 0 0 1 2.1 1.4M12 20h.01"/>',
};
const icon = (name) => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ""}</svg>`;

function pill(m) {
  if (!m || !m.brand) return '<span class="pill round" style="background:#e2e8ee"></span>';
  return `<span class="pill ${esc(m.shape || "round")}" style="background:${esc(m.hex || "#eee")}" title="${esc(m.colour || "")}"></span>`;
}
const medPhoto = (m) => `<span class="med-photo">${pill(m)}</span>`;

function toast(msg, ms = 2800) {
  let t = $("#toast");
  if (!t) { t = document.createElement("div"); t.id = "toast"; document.body.append(t); }
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => (t.hidden = true), ms);
}

async function api(method, path, body) {
  const opts = { method, headers: {} };
  if (body instanceof FormData) opts.body = body;
  else if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(path, opts);
  const data = res.headers.get("content-type")?.includes("json") ? await res.json() : null;
  if (res.status === 401 && location.pathname === "/clinic") {
    location.replace(`/login?role=${encodeURIComponent((location.hash.slice(1).split("/")[0]) || "")}`);
  }
  if (!res.ok) {
    const err = new Error(typeof data?.detail === "string" ? data.detail : data?.error || res.statusText);
    err.status = res.status;
    throw err;
  }
  return data;
}

let KEYS = {};

// A failed request means no internet only when the browser says it is offline; otherwise the server is down.
const connectionMessage = () => (navigator.onLine ? "Can't reach the server. Retrying shortly." : "Offline. Changes will sync when the internet is back.");

// Shown when the page cannot even load /api/health. Tries again every 5 seconds.
function showConnectionError(where) {
  where.innerHTML = `<div class="card empty">${icon("wifiOff")}${esc(connectionMessage())}</div>`;
  setTimeout(() => location.reload(), 5000);
}

async function loadHealth() {
  const h = await api("GET", "/api/health");
  KEYS = h.keys || {};
  return h;
}

// ---------- voice in ----------
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;

/* The visit's spoken language. Telugu and Kannada are translated to English on the server. */
const LANGS = { hi: "Hindi + English", te: "Telugu + English", en: "English" };
const BROWSER_LANG = { hi: "hi-IN", te: "te-IN", kn: "kn-IN", en: "en-IN" };
function speechLang() {
  try { const l = localStorage.getItem("parchi.lang"); return LANGS[l] ? l : "hi"; } catch { return "hi"; }
}
function setSpeechLang(l) { try { localStorage.setItem("parchi.lang", l); } catch { /* private window */ } }
const recorderType = () => ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"].find((t) => window.MediaRecorder?.isTypeSupported?.(t)) || "";

async function transcribeBlob(blob, hint = "") {
  const fd = new FormData();
  fd.append("audio", blob, blob.name || (blob.type === "audio/wav" ? "chunk.wav" : blob.type.includes("mp4") ? "chunk.mp4" : "chunk.webm"));
  fd.append("hint", hint);
  fd.append("lang", speechLang());
  return api("POST", "/api/speech/transcribe", fd);
}

/* 16-bit mono WAV from float samples. */
function wavBlob(samples, rate) {
  const buf = new ArrayBuffer(44 + samples.length * 2);
  const v = new DataView(buf);
  const str = (o, s) => [...s].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)));
  str(0, "RIFF"); v.setUint32(4, 36 + samples.length * 2, true); str(8, "WAVE"); str(12, "fmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, rate, true);
  v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); str(36, "data");
  v.setUint32(40, samples.length * 2, true);
  samples.forEach((s, i) => v.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s)) * 0x7fff, true));
  return new Blob([buf], { type: "audio/wav" });
}

/* Continuous listening for a consultation. Groq when the key is set (short self-contained clips,
   so each one is a valid file), else the browser's own recogniser. Returns a stop function. */
function startListening(onLine, opts = {}) {
  const stops = [];
  let running = true;
  if (KEYS.speech_to_text && navigator.mediaDevices && (window.AudioContext || window.webkitAudioContext)) {
    // Plain 16 kHz WAV clips: Groq reads them, and the server can make a voiceprint from them
    // to tell the doctor and the patient apart by voice. Nothing is saved on the device.
    navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } }).then((stream) => {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      const ctx = new Ctx({ sampleRate: 16000 });
      const src = ctx.createMediaStreamSource(stream);
      const node = ctx.createScriptProcessor(4096, 1, 1);
      // Cut clips at natural pauses (4 to 12 s) so Whisper hears whole phrases, not half words.
      const rate = ctx.sampleRate;
      let chunks = [];
      let clipLen = 0;
      let quiet = 0;
      let loud = false;
      let base = opts.offset || 0; // samples already recorded earlier in this visit
      const flush = async () => {
        const parts = chunks;
        const n = clipLen;
        const start = base;
        chunks = [];
        clipLen = 0;
        quiet = 0;
        base += n;
        const hadVoice = loud;
        loud = false;
        if (n < rate * 0.8 || !hadVoice) return; // silence only: nothing to send
        const pcm = new Float32Array(n);
        let o = 0;
        for (const c of parts) { pcm.set(c, o); o += c.length; }
        try {
          const t = await transcribeBlob(wavBlob(pcm, rate));
          if (t.text || t.unclear) onLine(t.text || "", t.unclear, t.voiceprint || null, start / rate, (start + n) / rate);
        } catch (e) {
          if (e.status === 503) { KEYS.speech_to_text = false; toast("Speech-to-text unavailable. Use Paste text instead."); }
        }
      };
      node.onaudioprocess = (e) => {
        const buf = new Float32Array(e.inputBuffer.getChannelData(0));
        chunks.push(buf);
        clipLen += buf.length;
        opts.onPcm?.(buf);
        let sum = 0;
        for (const s of buf) sum += s * s;
        const rms = Math.sqrt(sum / buf.length);
        if (rms > 0.015) { loud = true; quiet = 0; } else quiet += buf.length;
        const secs = clipLen / rate;
        if ((secs >= 4 && quiet >= rate * 0.4) || secs >= 12) flush();
      };
      src.connect(node);
      node.connect(ctx.destination);
      const timer = setInterval(() => {}, 60000);
      stops.push(() => { clearInterval(timer); flush(); node.disconnect(); src.disconnect(); ctx.close(); stream.getTracks().forEach((tr) => tr.stop()); });
    }).catch(() => toast("Microphone permission is needed"));
  } else if (SR) {
    const r = new SR();
    r.lang = BROWSER_LANG[speechLang()];
    r.continuous = true;
    r.interimResults = false;
    r.onresult = (e) => {
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i];
        if (res.isFinal) onLine(res[0].transcript, res[0].confidence > 0 && res[0].confidence < 0.45);
      }
    };
    r.onend = () => running && r.start();
    r.start();
    stops.push(() => r.stop());
  } else {
    toast("This browser has no speech recognition. Type the lines instead.");
  }
  return () => { running = false; stops.forEach((f) => f()); };
}

/* Live mic level and frequency bars for the listening animation. Returns a stop function. */
function micMeter(onFrame) {
  let stopped = false;
  let cleanup = () => {};
  if (!navigator.mediaDevices) return () => {};
  navigator.mediaDevices.getUserMedia({ audio: true }).then((stream) => {
    if (stopped) { stream.getTracks().forEach((t) => t.stop()); return; }
    const Ctx = window.AudioContext || window.webkitAudioContext;
    const ctx = new Ctx();
    const an = ctx.createAnalyser();
    an.fftSize = 128;
    ctx.createMediaStreamSource(stream).connect(an);
    const wave = new Uint8Array(an.fftSize);
    const freqs = new Uint8Array(an.frequencyBinCount);
    let raf = 0;
    const tick = () => {
      an.getByteTimeDomainData(wave);
      an.getByteFrequencyData(freqs);
      let sum = 0;
      for (const v of wave) sum += ((v - 128) / 128) ** 2;
      onFrame(Math.sqrt(sum / wave.length), freqs);
      raf = requestAnimationFrame(tick);
    };
    tick();
    cleanup = () => { cancelAnimationFrame(raf); ctx.close(); stream.getTracks().forEach((t) => t.stop()); };
  }).catch(() => {});
  return () => { stopped = true; cleanup(); };
}

/* One short utterance: a phone number, "ready". */
function listenOnce(seconds = 4.5) {
  return new Promise((resolve) => {
    if (KEYS.speech_to_text && navigator.mediaDevices && window.MediaRecorder) {
      navigator.mediaDevices.getUserMedia({ audio: true }).then((stream) => {
        const rec = new MediaRecorder(stream);
        const parts = [];
        rec.ondataavailable = (e) => parts.push(e.data);
        rec.onstop = async () => {
          stream.getTracks().forEach((t) => t.stop());
          try { resolve((await transcribeBlob(new Blob(parts, { type: rec.mimeType }))).text || ""); } catch { resolve(""); }
        };
        rec.start();
        setTimeout(() => rec.stop(), seconds * 1000);
      }).catch(() => resolve(""));
    } else if (SR) {
      const r = new SR();
      r.lang = BROWSER_LANG[speechLang()];
      let done = false;
      r.onresult = (e) => { done = true; resolve(e.results[0][0].transcript); };
      r.onerror = () => !done && resolve("");
      r.onend = () => !done && resolve("");
      r.start();
    } else resolve(window.prompt("No microphone here. Type instead:") || "");
  });
}

// ---------- voice out ----------
/* The browser's own voice: free, works offline, no paid text-to-speech service.
   Picks the most natural voice for the language: Microsoft "Natural"/"Online" (Edge) or Google
   voices first. If the browser has no voice for that language, it says so instead of reading
   Telugu with a Hindi voice. */
const VOICE_NAMES = { "hi-IN": "Hindi", "te-IN": "Telugu", "en-IN": "English" };
function bestVoice(lang) {
  const all = speechSynthesis.getVoices();
  const base = lang.slice(0, 2);
  const same = all.filter((v) => v.lang.replace("_", "-").toLowerCase().startsWith(base));
  const score = (v) => (/natural|neural/i.test(v.name) ? 4 : 0) + (/online|google/i.test(v.name) ? 2 : 0)
    + (v.lang.replace("_", "-") === lang ? 1 : 0);
  return same.sort((a, b) => score(b) - score(a))[0] || null;
}
async function speak(text, rate = 1, lang = "hi-IN") {
  if (!text) return;
  if (!window.speechSynthesis) return toast("This browser cannot speak");
  if (!speechSynthesis.getVoices().length) await new Promise((r) => { speechSynthesis.onvoiceschanged = r; setTimeout(r, 800); });
  const voice = bestVoice(lang);
  if (!voice && lang !== "en-IN") {
    return toast(`No ${VOICE_NAMES[lang] || lang} voice in this browser. Microsoft Edge has natural Indian voices.`, 5000);
  }
  speechSynthesis.cancel();
  // Short pauses between medicines sound less robotic than one long sentence.
  const parts = text.split(/(?<=[.।])\s+/).filter(Boolean);
  parts.forEach((part) => {
    const u = new SpeechSynthesisUtterance(part);
    u.lang = lang;
    if (voice) u.voice = voice;
    u.rate = 0.88 * rate;
    u.pitch = 1.02;
    speechSynthesis.speak(u);
  });
}

// ---------- offline ----------
const OUTBOX = "parchi-outbox";
const readQueue = () => { try { return JSON.parse(localStorage.getItem(OUTBOX) || "[]"); } catch { return []; } };
const writeQueue = (q) => { try { localStorage.setItem(OUTBOX, JSON.stringify(q)); } catch { /* storage blocked */ } };
async function postLine(visitId, line) {
  if (!navigator.onLine) { writeQueue([...readQueue(), { visitId, line }]); return null; }
  return api("POST", `/api/visits/${visitId}/lines`, line);
}
async function flushQueue(after) {
  const q = readQueue();
  if (!q.length) return;
  writeQueue([]);
  for (const item of q) {
    try { await api("POST", `/api/visits/${item.visitId}/lines`, item.line); } catch { writeQueue([...readQueue(), item]); }
  }
  toast(`Synced ${q.length} offline line(s)`);
  after?.();
}

// ---------- themed dropdowns ----------
/* Every <select> becomes a themed dropdown. The real <select> stays in the page (hidden) and
   receives the value and a "change" event, so existing screens work unchanged. */
function enhanceSelect(sel) {
  if (sel.dataset.dd || sel.multiple) return;
  sel.dataset.dd = "1";
  const wrap = document.createElement("div");
  wrap.className = "dd";
  wrap.style.cssText = sel.style.cssText;
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "dd-btn";
  btn.setAttribute("aria-haspopup", "listbox");
  const menu = document.createElement("div");
  menu.className = "dd-menu";
  menu.setAttribute("role", "listbox");
  menu.hidden = true;
  sel.after(wrap);
  wrap.append(sel, btn, menu);
  sel.hidden = true;
  if (sel.id) btn.id = sel.id + "-dd";

  const label = () => {
    const o = sel.options[sel.selectedIndex];
    const text = o && o.text.trim() ? o.text : "Select";
    btn.innerHTML = `<span class="${o && o.value ? "" : "dd-ph"}">${esc(text)}</span><svg class="i dd-chev" viewBox="0 0 24 24"><path d="m6 9 6 6 6-6"/></svg>`;
    btn.classList.toggle("missing", sel.classList.contains("missing") && !sel.value);
  };
  const close = () => { menu.hidden = true; wrap.classList.remove("open"); };
  const choose = (i) => {
    sel.selectedIndex = i;
    sel.dispatchEvent(new Event("change", { bubbles: true }));
    label();
    close();
    btn.focus();
  };
  const open = () => {
    document.querySelectorAll(".dd.open").forEach((d) => d !== wrap && d.querySelector(".dd-menu") && (d.querySelector(".dd-menu").hidden = true, d.classList.remove("open")));
    menu.innerHTML = [...sel.options].map((o, i) => `<div class="dd-opt ${i === sel.selectedIndex ? "on" : ""} ${o.value ? "" : "dd-ph"}" role="option" data-i="${i}" tabindex="-1">
      <span>${esc(o.text.trim() || "Select")}</span>${i === sel.selectedIndex && o.value ? '<svg class="i" viewBox="0 0 24 24"><path d="M20 6 9 17l-5-5"/></svg>' : ""}</div>`).join("");
    menu.hidden = false;
    wrap.classList.add("open");
    menu.querySelectorAll(".dd-opt").forEach((el) => (el.onclick = () => choose(Number(el.dataset.i))));
    (menu.querySelector(".dd-opt.on") || menu.querySelector(".dd-opt"))?.focus();
  };
  btn.onclick = () => (menu.hidden ? open() : close());
  wrap.addEventListener("keydown", (e) => {
    const opts = [...menu.querySelectorAll(".dd-opt")];
    const at = opts.indexOf(document.activeElement);
    if (e.key === "Escape") { close(); btn.focus(); }
    else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (menu.hidden) return open();
      const next = Math.max(0, Math.min(opts.length - 1, at + (e.key === "ArrowDown" ? 1 : -1)));
      opts[next]?.focus();
    } else if ((e.key === "Enter" || e.key === " ") && at >= 0) { e.preventDefault(); choose(at); }
  });
  document.addEventListener("click", (e) => { if (!wrap.contains(e.target)) close(); });
  sel.addEventListener("change", label);
  // Options filled in later (e.g. the patient list on /phone) must refresh the label too.
  new MutationObserver(label).observe(sel, { childList: true });
  label();
}

new MutationObserver(() => document.querySelectorAll("select:not([data-dd])").forEach(enhanceSelect))
  .observe(document.documentElement, { childList: true, subtree: true });
document.addEventListener("DOMContentLoaded", () => document.querySelectorAll("select").forEach(enhanceSelect));
