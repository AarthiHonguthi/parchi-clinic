"use strict";
/* Sign-in page. The server checks the staff ID against the chosen role and sets a signed,
   HttpOnly session cookie. Demo clinic: any non-empty password is accepted. */

const ROLE_UI = {
  compounder: { label: "Compounder", icon: "userPlus", tint: "t-blue" },
  doctor: { label: "Doctor", icon: "steth", tint: "t-brand" },
  pharmacist: { label: "Pharmacist", icon: "pill", tint: "t-violet" },
};
let role = new URLSearchParams(location.search).get("role");

function pick(r) {
  role = r;
  $$(".role-opt").forEach((b) => b.classList.toggle("on", b.dataset.role === r));
  $("#err").hidden = true;
  $("#sid").focus();
}

function fail(msg) {
  const e = $("#err");
  e.textContent = msg;
  e.hidden = false;
}

(async function init() {
  // Already signed in: go straight to the dashboard.
  try {
    const me = await api("GET", "/api/auth/me");
    location.replace(`/clinic#${me.role}/dashboard`);
    return;
  } catch { /* not signed in */ }

  $("#roles").innerHTML = Object.entries(ROLE_UI).map(([r, u]) => `<button type="button" class="role-opt" data-role="${r}">
    <span class="ic ${u.tint}">${icon(u.icon)}</span><span>${u.label}</span></button>`).join("");
  $$(".role-opt").forEach((b) => (b.onclick = () => pick(b.dataset.role)));
  if (ROLE_UI[role]) pick(role);

  try {
    const h = await loadHealth();
    if (h.clinic) $("#clinic").textContent = h.clinic.name;
    const staff = await api("GET", "/api/auth/staff");
    $("#ids").innerHTML = staff.map((s) => `<button type="button" class="demo-id" data-role="${s.role}" data-id="${esc(s.staff_id)}">
      <span>${esc(ROLE_UI[s.role]?.label || s.role)}</span><code>${esc(s.staff_id)}</code><span class="muted">${esc(s.name)}</span></button>`).join("");
    $$(".demo-id").forEach((b) => (b.onclick = () => { pick(b.dataset.role); $("#sid").value = b.dataset.id; $("#pw").focus(); }));
  } catch { /* the form still works */ }

  $("#show").onclick = () => { const p = $("#pw"); p.type = p.type === "password" ? "text" : "password"; };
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
