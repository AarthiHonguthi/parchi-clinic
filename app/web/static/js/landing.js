"use strict";
/* Landing page motion: reveal on scroll, the sticky three-step story, the history line that draws
   as you scroll, the voice note demo, and small pointer effects. Plain JS, no libraries.
   People who ask for reduced motion get the final state straight away. */

(function () {
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const finePointer = matchMedia("(pointer: fine)").matches;
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));

  // Headline: split into words that rise in one after another.
  $$(".split").forEach((h) => {
    let i = 0;
    $$(".line", h).forEach((line) => {
      line.innerHTML = line.textContent.split(" ").map((w) => `<span class="w"><span style="--wd:${0.08 * i++}s">${esc(w)}</span></span>`).join(" ");
    });
    requestAnimationFrame(() => setTimeout(() => h.classList.add("in"), 80));
  });

  // Reveal anything marked data-reveal when it comes into view.
  const seen = new IntersectionObserver((entries) => entries.forEach((e) => {
    if (e.isIntersecting) { e.target.classList.add("in"); seen.unobserve(e.target); }
  }), { threshold: 0.15, rootMargin: "0px 0px -6% 0px" });
  $$("[data-reveal]").forEach((el) => seen.observe(el));

  // Chapter 1: the step in the middle of the screen picks the picture on the sticky stage.
  const steps = $$(".step");
  const shots = $$(".shot");
  const dots = $$(".dots i");
  const show = (n) => {
    steps.forEach((s) => s.classList.toggle("on", s.dataset.step === n));
    shots.forEach((s) => s.classList.toggle("on", s.dataset.shot === n));
    dots.forEach((d, i) => d.classList.toggle("on", String(i + 1) === n));
  };
  const middle = new IntersectionObserver((entries) => entries.forEach((e) => {
    if (e.isIntersecting) show(e.target.dataset.step);
  }), { rootMargin: "-48% 0px -48% 0px" });
  steps.forEach((s) => middle.observe(s));

  // Chapter 3: the phone plays the voice note once it is on screen.
  const phone = $("#phone");
  const wave = $("#wave");
  const caption = $("#caption");
  const BARS = 30;
  wave.innerHTML = Array.from({ length: BARS }, (_, i) => `<i style="--h:${6 + Math.round(18 * Math.abs(Math.sin(i * 1.7) * Math.cos(i * 0.6)))}px"></i>`).join("");
  const play = () => {
    phone.classList.add("live");
    if (still) { caption.textContent = caption.dataset.text; caption.classList.add("done"); return; }
    setTimeout(() => {
      phone.classList.add("playing");
      const bars = $$("i", wave);
      const text = caption.dataset.text;
      const t0 = performance.now();
      const run = (t) => {
        const p = clamp((t - t0) / 3000);
        bars.forEach((b, i) => b.classList.toggle("p", i / BARS < p));
        caption.textContent = text.slice(0, Math.round(text.length * p));
        if (p < 1) requestAnimationFrame(run);
        else { caption.classList.add("done"); phone.classList.remove("playing"); }
      };
      requestAnimationFrame(run);
    }, 900);
  };
  const phoneSeen = new IntersectionObserver((entries) => {
    if (entries[0].isIntersecting) { play(); phoneSeen.disconnect(); }
  }, { threshold: 0.45 });
  phoneSeen.observe(phone);

  // Scroll-linked bits: page progress, nav shadow, the story rail and the history line.
  const bar = $("#progress");
  const nav = $("#nav");
  const rail = $("#rail");
  const stepsBox = $("#steps");
  const tl = $("#tl");
  const tlFill = $("#tl-fill");
  const items = $$(".tl-item");
  let ticking = false;
  const onScroll = () => {
    ticking = false;
    const vh = innerHeight;
    const doc = document.documentElement;
    bar.style.transform = `scaleX(${clamp(scrollY / (doc.scrollHeight - vh || 1))})`;
    nav.classList.toggle("scrolled", scrollY > 20);

    const s = stepsBox.getBoundingClientRect();
    rail.style.transform = `scaleY(${clamp((vh * 0.5 - s.top) / s.height)})`;

    const r = tl.getBoundingClientRect();
    const p = clamp((vh * 0.62 - r.top) / r.height);
    tlFill.style.transform = `scaleY(${p})`;
    items.forEach((it) => {
      const mid = it.offsetTop + it.offsetHeight / 2;
      if (p * tl.offsetHeight >= mid - 10) it.classList.add("in");
    });
  };
  addEventListener("scroll", () => { if (!ticking) { ticking = true; requestAnimationFrame(onScroll); } }, { passive: true });
  addEventListener("resize", onScroll);
  onScroll();
  if (still) items.forEach((it) => it.classList.add("in"));

  // Hero recording clock.
  const clock = $("#clock");
  let secs = 42;
  if (!still) setInterval(() => { secs += 1; clock.textContent = `${String(Math.floor(secs / 60)).padStart(2, "0")}:${String(secs % 60).padStart(2, "0")}`; }, 1000);

  if (finePointer && !still) {
    // Hero picture leans gently towards the pointer.
    const art = $("#tilt");
    const hero = $(".l-hero");
    hero.addEventListener("pointermove", (e) => {
      const r = hero.getBoundingClientRect();
      const x = (e.clientX - r.left) / r.width - 0.5;
      const y = (e.clientY - r.top) / r.height - 0.5;
      art.style.transform = `perspective(1200px) rotateY(${x * 6}deg) rotateX(${-y * 5}deg)`;
    });
    hero.addEventListener("pointerleave", () => (art.style.transform = ""));

    // Buttons drift a little towards the cursor.
    $$(".magnet").forEach((el) => {
      el.addEventListener("pointermove", (e) => {
        const r = el.getBoundingClientRect();
        el.style.transform = `translate(${(e.clientX - r.left - r.width / 2) * 0.18}px, ${(e.clientY - r.top - r.height / 2) * 0.28}px)`;
      });
      el.addEventListener("pointerleave", () => (el.style.transform = ""));
    });
  }

  // Tell the visitor if the server has no speech keys (the demo still works).
  loadHealth().then((h) => {
    const missing = Object.entries(h.keys).filter(([k, ok]) => !ok && !["whatsapp", "reminder_calls"].includes(k)).map(([k]) => k.replace(/_/g, " "));
    if (missing.length) $("#status").innerHTML = `<span class="pill-status warn">Key not set: ${esc(missing.join(", "))}</span>`;
  }).catch(() => ($("#status").innerHTML = '<span class="pill-status bad">Server not reachable</span>'));
})();
