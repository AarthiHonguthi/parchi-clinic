"use strict";
/* Sign-up page (plan 0012). The server checks every field, hashes the password, gives the next
   staff ID and signs the person in. A doctor also picks a specialization from a fixed list. */

const ROLE_UI = {
  compounder: { label: "Compounder", icon: "userPlus", tint: "t-blue" },
  doctor: { label: "Doctor", icon: "steth", tint: "t-brand" },
  pharmacist: { label: "Pharmacist", icon: "pill", tint: "t-violet" },
};
let role = new URLSearchParams(location.search).get("role");

function pick(r) {
  role = r;
  $$(".role-opt").forEach((b) => b.classList.toggle("on", b.dataset.role === r));
  $("#spec-wrap").hidden = r !== "doctor";
  $("#err").hidden = true;
  $("#name").focus();
}

function fail(msg) {
  const e = $("#err");
  e.textContent = msg;
  e.hidden = false;
}

(async function init() {
  $("#roles").innerHTML = Object.entries(ROLE_UI).map(([r, u]) => `<button type="button" class="role-opt" data-role="${r}">
    <span class="ic ${u.tint}">${icon(u.icon)}</span><span>${u.label}</span></button>`).join("");
  $$(".role-opt").forEach((b) => (b.onclick = () => pick(b.dataset.role)));

  try {
    const [h, specs] = await Promise.all([loadHealth(), api("GET", "/api/auth/specializations")]);
    if (h.clinic) $("#clinic").textContent = h.clinic.name;
    $("#spec").innerHTML += specs.map((s) => `<option>${esc(s)}</option>`).join("");
  } catch { /* the server reports what is missing on submit */ }
  if (ROLE_UI[role]) pick(role);

  const eye = () => {
    const shown = $("#pw").type === "text";
    const b = $("#show");
    b.innerHTML = icon(shown ? "eye" : "eyeOff");
    b.title = shown ? "Hide password" : "Show password";
    b.setAttribute("aria-label", b.title);
    b.setAttribute("aria-pressed", String(shown));
  };
  $("#show").onclick = () => {
    const t = $("#pw").type === "password" ? "text" : "password";
    $("#pw").type = t;
    $("#pw2").type = t;
    eye();
  };
  eye();

  $("#form").onsubmit = async (e) => {
    e.preventDefault();
    if (!role) return fail("Choose your role first.");
    if (role === "doctor" && !$("#spec").value) return fail("Choose your specialization.");
    if ($("#pw").value !== $("#pw2").value) return fail("The two passwords are not the same.");
    const go = $("#go");
    go.disabled = true;
    go.textContent = "Creating account...";
    try {
      const me = await api("POST", "/api/auth/signup", {
        name: $("#name").value, role, phone: $("#phone").value, password: $("#pw").value,
        specialization: role === "doctor" ? $("#spec").value : null,
      });
      $("#form").innerHTML = `<h2>Welcome, ${esc(me.name)}</h2>
        <div class="auth-ok">Your staff ID is <b>${esc(me.staff_id)}</b>. Sign in with it or your phone number next time.</div>
        ${me.specialization ? `<p class="muted">Specialization: <span class="spec-chip">${esc(me.specialization)}</span></p>` : ""}
        <a class="btn lg" style="width:100%;margin-top:18px" href="/clinic#${me.role}/dashboard">Open my dashboard</a>`;
    } catch (err) {
      fail(err.message);
      go.disabled = false;
      go.textContent = "Create account";
    }
  };
})();
