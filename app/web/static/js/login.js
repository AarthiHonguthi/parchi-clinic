"use strict";
/* Sign-in page. The server checks the staff ID (or phone), role and password, and sets a signed,
   HttpOnly session cookie. Five wrong passwords lock the account for 15 minutes. */

const ROLE_UI = {
  compounder: { label: "Compounder", icon: "userPlus", tint: "t-blue" },
  doctor: { label: "Doctor", icon: "steth", tint: "t-brand" },
  pharmacist: { label: "Pharmacist", icon: "pill", tint: "t-violet" },
};
let role = new URLSearchParams(location.search).get("role");
const staffIds = {};

function pick(r) {
  role = r;
  // Picking a role fills in that role's demo staff ID, unless the person typed their own.
  if (staffIds[r] && (!$("#sid").value || Object.values(staffIds).includes($("#sid").value))) $("#sid").value = staffIds[r];
  $("#to-signup").href = `/signup?role=${r}`;
  $$(".role-opt").forEach((b) => b.classList.toggle("on", b.dataset.role === r));
  $("#err").hidden = true;
  ($("#sid").value ? $("#pw") : $("#sid")).focus();
}

function fail(msg) {
  const e = $("#err");
  e.textContent = msg;
  e.hidden = false;
}

(async function init() {
  // The sign-in step always shows here, even with an old session; signing in replaces it.
  $("#roles").innerHTML = Object.entries(ROLE_UI).map(([r, u]) => `<button type="button" class="role-opt" data-role="${r}">
    <span class="ic ${u.tint}">${icon(u.icon)}</span><span>${u.label}</span></button>`).join("");
  $$(".role-opt").forEach((b) => (b.onclick = () => pick(b.dataset.role)));

  try {
    const h = await loadHealth();
    if (h.clinic) $("#clinic").textContent = h.clinic.name;
    const st = await api("GET", "/api/auth/staff");
    for (const s of st.demo) staffIds[s.role] = staffIds[s.role] || s.staff_id;
    if (st.demo.length) {
      const n = $("#demo-note");
      n.textContent = `Demo accounts: ${st.demo.map((s) => s.staff_id).join(", ")} · password ${st.demo_password}`;
      n.hidden = false;
    }
  } catch { /* the form still works; the staff ID is typed */ }
  if (ROLE_UI[role]) pick(role);

  // Standard eye: crossed while the password is hidden, open while the letters are visible.
  const eye = () => {
    const shown = $("#pw").type === "text";
    const b = $("#show");
    b.innerHTML = icon(shown ? "eye" : "eyeOff");
    b.title = shown ? "Hide password" : "Show password";
    b.setAttribute("aria-label", b.title);
    b.setAttribute("aria-pressed", String(shown));
  };
  $("#show").onclick = () => { const p = $("#pw"); p.type = p.type === "password" ? "text" : "password"; eye(); };
  eye();
  $("#form").onsubmit = async (e) => {
    e.preventDefault();
    if (!role) return fail("Choose your role first.");
    const go = $("#go");
    go.disabled = true;
    go.textContent = "Signing in...";
    try {
      const me = await api("POST", "/api/auth/login", { role, staff_id: $("#sid").value, password: $("#pw").value });
      location.replace(`/clinic#${me.role}/dashboard`);
    } catch (err) {
      fail(err.message);
      go.disabled = false;
      go.textContent = "Sign in";
    }
  };
})();
