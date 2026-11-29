const screen = document.getElementById("screen");
const keysBar = document.getElementById("keys");
const screens = {
  doctor: "Start visit",
  compounder: "Packing list",
  patient: "WhatsApp",
};

function show(name) {
  document.querySelectorAll("nav button").forEach((b) =>
    b.classList.toggle("active", b.dataset.screen === name));
  screen.textContent = screens[name];
}

document.querySelectorAll("nav button").forEach((b) =>
  b.addEventListener("click", () => show(b.dataset.screen)));

fetch("/api/health")
  .then((r) => r.json())
  .then((h) => {
    const missing = Object.keys(h.keys).filter((k) => !h.keys[k]);
    if (missing.length) {
      keysBar.textContent = "Key not set: " + missing.join(", ") + ". Using fallbacks.";
    }
  })
  .catch(() => {
    keysBar.textContent = "Internet nahi hai, baad mein sync hoga";
  });

show("doctor");
