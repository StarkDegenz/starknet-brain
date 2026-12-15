(() => {
  "use strict";

  const $ = (selector) => document.querySelector(selector);
  const html = document.documentElement;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  document.addEventListener("keydown", () => html.classList.add("keyboard"), true);
  document.addEventListener("pointerdown", () => html.classList.remove("keyboard"), true);

  // The navigation remains a list of ordinary anchors without JavaScript.
  const header = $(".nav");
  const button = $(".menu-button");
  const links = [...document.querySelectorAll('#sections a[href^="#"]')];
  const sections = links.map(link => $(link.hash));
  const compact = matchMedia("(max-width: 819px)");
  function menu(open) {
    if (open) header.classList.add("interacted");
    button.setAttribute("aria-expanded", String(open));
    $("#sections").inert = compact.matches && !open;
    header.classList.toggle("open", open);
  }
  button.hidden = false;
  menu(false);
  button.addEventListener("click", () => menu(!header.classList.contains("open")));
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && header.classList.contains("open")) {
      menu(false);
      button.focus({preventScroll:true});
    }
  });
  const closeOutside = event => {
    if (header.classList.contains("open") && !header.contains(event.target)) menu(false);
  };
  document.addEventListener("pointerdown", closeOutside);
  document.addEventListener("focusin", closeOutside);
  header.addEventListener("click", event => {
    if (!header.classList.contains("open")) return;
    const link = event.target.closest("a");
    if (!link) return;
    menu(false);
    if (link.hash) $(link.hash)?.focus({preventScroll:true});
    else button.focus({preventScroll:true});
  });
  compact.addEventListener("change", () => {
    header.classList.remove("interacted");
    menu(false);
  });

  // Measure only when layout changes. Scrolling compares the cached offsets.
  let offsets = [], current, queued = false;
  function showLocation() {
    queued = false;
    const y = window.scrollY + Math.min(innerHeight * 0.32, 235);
    let next = -1;
    offsets.forEach((start, i) => { if (y >= start) next = i; });
    if (next === current) return;
    if (links[current]) links[current].removeAttribute("aria-current");
    if (links[next]) links[next].setAttribute("aria-current", "location");
    current = next;
  }
  function measure() {
    offsets = sections.map(el => el.getBoundingClientRect().top + scrollY);
    showLocation();
  }
  window.addEventListener("scroll", () => {
    if (!queued) {
      queued = true;
      requestAnimationFrame(showLocation);
    }
  }, {passive:true});
  if ("ResizeObserver" in window) {
    const observer = new ResizeObserver(measure);
    observer.observe($("main"));
    sections.forEach(section => observer.observe(section));
  } else window.addEventListener("resize", measure);
  measure();

  // Always copy the full hexadecimal commitment. Keep its label selectable.
  const copy = $("#root-copy");
  const releaseRoot = $("#root-value").dataset.root;
  const copyStatus = $("#copy-status");
  const errorNote = $(".copy-error");
  let copyTimeout, attempt = 0;
  copy.hidden = false;

  async function copyRoot() {
    try {
      await navigator.clipboard.writeText(releaseRoot);
      return true;
    } catch {
      const field = document.createElement("textarea");
      const focus = document.activeElement;
      field.value = releaseRoot;
      field.className = "sr-only";
      field.readOnly = true;
      document.body.appendChild(field);
      try {
        field.focus({preventScroll:true});
        field.select();
        return document.execCommand("copy");
      } catch {
        return false;
      } finally {
        field.remove();
        if (focus?.isConnected) focus.focus({preventScroll:true});
      }
    }
  }

  copy.addEventListener("click", async () => {
    const id = ++attempt;
    clearTimeout(copyTimeout);
    const ok = await copyRoot();
    if (id !== attempt) return;
    errorNote.hidden = ok;
    copy.classList.toggle("copied", ok);
    $("#root-copy-text").textContent = ok ? "copied" : "retry";
    copyStatus.textContent = ok ? "Full release root copied" : "Copy failed. Open the release file for the full release root.";
    copyTimeout = setTimeout(() => {
      copy.classList.remove("copied");
      $("#root-copy-text").textContent = "copy";
      copyStatus.textContent = "";
    }, 1800);
  });

  // This is a timed illustration of one recorded prediction, not a verifier.
  // Leave the result readable during the ambient loop. Replay also walks the captions.
  const proof = $("#proof");
  const transport = $(".transport");
  const playback = $("#playback");
  const steps = [...proof.querySelectorAll(".step")];
  const details = [...proof.querySelectorAll(".step-detail")];
  const caption = $(".proof-caption");
  const canAnimate = typeof Element.prototype.animate === "function";
  const cycle = 12200;
  const starts = [0, 2130, 5060, 7510];
  const stills = [1420, 3690, 6110, 9540];
  const effects = [], logoEffects = [];
  let index = 3, paused = false, guided = false, timer;
  let heroVisible = true, diagramVisible = true;

  // Animate only the light overlays, not the underlying text or connections.
  // Each keyframe uses the same time origin, including on pause and seek.
  function track(target, property, points, group = effects, duration = cycle) {
    const frames = points.map(([at, value, easing = "linear"]) =>
      ({offset: at / duration, [property]: value, easing}));
    const effect = target.animate(frames, {duration, iterations: Infinity, fill: "both"});
    effect.pause();
    effect.currentTime = 0;
    group.push(effect);
  }
  function glow(target, start, peak, end, amount = 1) {
    track(target, "opacity", [[0, 0], [start, 0], [peak, amount], [end, 0], [cycle, 0]]);
  }

  function buildMotion() {
    const smooth = "cubic-bezier(.45,0,.55,1)";
    const easeOut = getComputedStyle(html).getPropertyValue("--ease-out").trim();
    document.querySelectorAll(".mark .bn").forEach((dot, i) => {
      const t = [20, 200, 400, 610, 770, 930][i];
      track(dot, "transform", [
        [0, "scale(1)"], [t, "scale(1)", easeOut], [t + 360, "scale(1.44)", smooth],
        [t + 1220, "scale(1)"], [cycle, "scale(1)"]
      ], logoEffects);
    });

    const [t, h] = proof.querySelectorAll(".input-glint");
    glow(t, 40, 510, 2790);
    glow(h, 510, 1050, 3070);

    // Packets follow the SVG's actual cubic curves. pathLength normalizes each
    // route to 100 units. Only the four small strokes need repainting in transit.
    proof.querySelectorAll(".ray").forEach((line, i) => {
      const start = [1680, 1990, 2440, 2700][i];
      const end = [4440, 4700, 4980, 5260][i];
      track(line, "strokeDashoffset", [
        [0, "-102"], [start, "-102"], [end, "11"], [cycle, "11"]
      ]);
      track(line, "opacity", [
        [0, 0], [start, 0], [start + 240, 1], [end - 350, .9], [end, 0], [cycle, 0]
      ]);
    });
    proof.querySelectorAll(".column-flash").forEach((column, i) => {
      const peak = [2550, 3460, 4260][i];
      glow(column, peak - 420, peak, peak + 960, .92);
    });

    // The three sheets fan apart slightly, then settle as the seal lights up.
    for (const [layer, direction] of [["high", -1], ["low", 1]]) {
      track($(".plane-" + layer), "transform", [
        [0, "translateY(0px)"], [4740, "translateY(0px)", smooth],
        [5720, "translateY(" + (direction * 8) + "px)", smooth],
        [6560, "translateY(0px)"], [cycle, "translateY(0px)"]
      ]);
    }
    glow($(".seal"), 5110, 6380, 7410);
    const signal = $(".out-signal");
    track(signal, "transform", [
      [0, "translateX(0px)"], [6790, "translateX(0px)"],
      [7630, "translateX(32px)"], [cycle, "translateX(32px)"]
    ]);
    glow(signal, 6780, 7220, 7760);
    glow($(".output-glint"), 7400, 8160, 10940);
    track($(".arrival"), "transform", [
      [0, "scale(1)"], [7650, "scale(1)", easeOut],
      [8830, "scale(1.82)"], [cycle, "scale(1.82)"]
    ]);
    glow($(".arrival"), 7650, 7820, 8750, .8);
  }

  function select(i) {
    index = i;
    proof.dataset.step = i;
    steps.forEach((step, k) => {
      step.setAttribute("aria-pressed", String(k === i));
      details[k].setAttribute("aria-hidden", String(k !== i));
    });
  }

  // Read the browser's playback clock only when a caption is due. There is no
  // polling when the illustration loops with the final caption selected.
  function advance() {
    clearTimeout(timer);
    if (!guided || !effects.length || paused || reduced.matches || document.hidden || !diagramVisible) return;
    const time = effects[0].currentTime || 0;
    const next = starts.findIndex(start => start > time);
    if (next === -1) {
      select(3);
      guided = false;
      caption.setAttribute("aria-live", "polite");
      return;
    }
    if (index !== next - 1) select(next - 1);
    timer = setTimeout(advance, Math.max(50, starts[next] - time + 20));
  }

  function sync() {
    const active = !paused && !document.hidden && !reduced.matches;
    const mode = paused ? "resume" : "pause";
    if (playback.dataset.mode !== mode) {
      playback.dataset.mode = mode;
      playback.setAttribute("aria-label", paused ? "Resume animation" : "Pause animation");
      playback.querySelector("span").textContent = mode;
    }
    for (const [group, visible] of [[logoEffects, heroVisible], [effects, diagramVisible]]) {
      for (const a of group) {
        if (active && visible) {
          if (a.playState !== "running") a.play();
        } else if (a.playState !== "paused") a.pause();
      }
    }
    advance();
  }

  function choose(i) {
    guided = false;
    paused = true;
    caption.setAttribute("aria-live", "polite");
    sync();
    for (const a of effects) a.currentTime = stills[i];
    select(i);
  }
  steps.forEach((step, i) => {
    step.addEventListener("click", () => choose(i));
    step.addEventListener("keydown", event => {
      const n = steps.length;
      const next = {ArrowRight:(i + 1) % n, ArrowLeft:(i + n - 1) % n, Home:0, End:n - 1}[event.key];
      if (!Number.isInteger(next)) return;
      event.preventDefault();
      steps[next].focus({preventScroll:true});
      choose(next);
    });
  });
  $("#restart").addEventListener("click", () => {
    guided = true;
    paused = false;
    caption.setAttribute("aria-live", "off");
    for (const a of effects) a.currentTime = 0;
    select(0);
    sync();
  });
  playback.addEventListener("click", () => {
    paused = !paused;
    if (!paused && index < 3) guided = true;
    caption.setAttribute("aria-live", guided && !paused ? "off" : "polite");
    sync();
  });

  function configureMotion() {
    if (reduced.matches || !canAnimate) {
      clearTimeout(timer);
      if (transport.contains(document.activeElement)) steps[index].focus({preventScroll:true});
      transport.hidden = true;
      if (guided && !paused) select(3);
      for (const group of [effects, logoEffects]) group.splice(0).forEach(a => a.cancel());
      guided = false;
      caption.setAttribute("aria-live", "polite");
      return;
    }
    if (!effects.length) buildMotion();
    if (paused) for (const a of effects) a.currentTime = stills[index];
    transport.hidden = false;
    sync();
  }
  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver(entries => {
      for (const entry of entries) {
        if (entry.target === proof) diagramVisible = entry.isIntersecting;
        else heroVisible = entry.isIntersecting;
      }
      sync();
    });
    observer.observe(proof);
    observer.observe($(".hero"));
  }
  document.addEventListener("visibilitychange", sync);
  reduced.addEventListener("change", configureMotion);
  configureMotion();


  // The PDF request occurs only after an explicit click. Keep a direct link available.
  const openViewer = $("#viewer-load");
  const body = $("#viewer-body");
  $("#viewer").hidden = false;
  openViewer.addEventListener("click", () => {
    const open = body.hidden;
    if (open && !body.querySelector("iframe")) {
      const frame = document.createElement("iframe");
      frame.title = $(".paper-title").textContent;
      frame.referrerPolicy = "no-referrer";
      frame.src = body.querySelector("a").href;
      body.appendChild(frame);
    }
    body.hidden = !open;
    openViewer.setAttribute("aria-expanded", String(open));
    openViewer.querySelector("span").textContent = open ? "hide PDF" : "show PDF";
  });
})();

function showMethod(){
 const section = document.querySelector('#method');
 if (location.hash === '#method') section.open = true;
}
window.addEventListener('hashchange',showMethod);
document.querySelector('a[href="#method"]').addEventListener('click',()=>{document.querySelector('#method').open=true});
showMethod();

// Mainnet model registry
(() => {
  const v = document.getElementById("ca-value"), b = document.getElementById("ca-copy");
  if (!v || !b) return;
  const ca = (v.dataset.ca || "").trim();
  if (!ca) return;
  v.textContent = ca.slice(0, 6) + "…" + ca.slice(-4); v.title = ca; b.disabled = false;
  let timer;
  b.addEventListener("click", async () => {
    const status = document.getElementById("registry-status");
    clearTimeout(timer);
    try {
      await navigator.clipboard.writeText(ca);
      b.textContent = "copied";
      status.textContent = "Registry address copied.";
    } catch {
      status.textContent = "Copy the registry address manually: " + ca;
      b.textContent = "retry";
    }
    timer = setTimeout(() => { b.textContent = "copy"; },1800);
  });
})();
