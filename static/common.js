// Shared helpers for every page: socket, clock sync, theming, media elements.
(function () {
  const W = (window.W = {});
  W.$ = (s, r = document) => r.querySelector(s);
  W.$$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  W.esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  W.rich = (s) => W.esc(s).replace(/\*\*(.+?)\*\*/g, "<mark>$1</mark>").replace(/\n/g, "<br>");
  W.h = (html) => {
    const t = document.createElement("template");
    t.innerHTML = html.trim();
    return t.content.firstElementChild;
  };

  // ---------- clock: server time = Date.now()/1000 + offset
  W.offset = 0;
  let bestRtt = Infinity;
  W.now = () => Date.now() / 1000 + W.offset;

  // ---------- socket
  W.connect = function (role, onState, opts = {}) {
    let ws, pingTimer, retry = 0;
    const api = { send: (o) => ws && ws.readyState === 1 && ws.send(JSON.stringify(o)), connected: false };
    function open() {
      const url = (location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws";
      ws = new WebSocket(url);
      ws.onopen = () => {
        retry = 0;
        api.connected = true;
        bestRtt = Infinity;
        api.send({ t: "hello", role, ...(opts.hello ? opts.hello() : {}) });
        ping();
        clearInterval(pingTimer);
        pingTimer = setInterval(ping, 4000);
        opts.onStatus && opts.onStatus(true);
      };
      ws.onmessage = (ev) => {
        let m;
        try { m = JSON.parse(ev.data); } catch { return; }
        if (m.t === "pong") {
          const c2 = Date.now() / 1000, rtt = c2 - m.c;
          if (rtt <= bestRtt * 1.5 || rtt < 0.3) {
            bestRtt = Math.min(bestRtt, rtt);
            W.offset = m.s - (m.c + rtt / 2) - 0; // local→server
          }
          return;
        }
        if (m.t === "state") return onState(m);
        opts.onMessage && opts.onMessage(m);
      };
      ws.onclose = () => {
        api.connected = false;
        clearInterval(pingTimer);
        opts.onStatus && opts.onStatus(false);
        setTimeout(open, Math.min(4000, 400 * ++retry));
      };
    }
    function ping() { api.send({ t: "ping", c: Date.now() / 1000 }); }
    open();
    return api;
  };

  // ---------- toast
  W.toast = function (msg, kind = "") {
    let box = W.$("#toasts");
    if (!box) {
      box = W.h('<div id="toasts"></div>');
      document.body.appendChild(box);
    }
    const el = W.h(`<div class="toast ${kind}">${W.esc(msg)}</div>`);
    box.appendChild(el);
    setTimeout(() => el.classList.add("out"), 2800);
    setTimeout(() => el.remove(), 3300);
  };

  // ---------- theme
  const loadedFonts = new Set();
  W.loadFont = function (name) {
    if (!name || loadedFonts.has(name)) return;
    loadedFonts.add(name);
    const l = document.createElement("link");
    l.rel = "stylesheet";
    l.href = "https://fonts.googleapis.com/css2?family=" + encodeURIComponent(name).replace(/%20/g, "+") + ":wght@400;600;700&display=swap";
    document.head.appendChild(l);
  };
  let lastTheme = "";
  W.applyTheme = function (t) {
    if (!t) return;
    const key = JSON.stringify(t);
    if (key === lastTheme) return;
    lastTheme = key;
    const r = document.documentElement.style;
    const set = (k, v) => v !== undefined && v !== null && v !== "" && r.setProperty(k, v);
    set("--bg", t.bg); set("--surface", t.surface); set("--text", t.text); set("--muted", t.muted);
    set("--accent", t.accent); set("--accent2", t.accent2);
    set("--radius", (t.radius ?? 18) + "px");
    set("--hfont", `"${t.headingFont}", Georgia, serif`);
    set("--bfont", `"${t.bodyFont}", system-ui, sans-serif`);
    set("--sfont", `"${t.scriptFont}", "${t.headingFont}", cursive`);
    set("--scale", t.screenScale || 1);
    set("--bgdim", t.backgroundDim ?? 0.5);
    r.setProperty("--bgimg", t.backgroundImage ? `url("${t.backgroundImage}")` : "none");
    [t.headingFont, t.bodyFont, t.scriptFont].forEach(W.loadFont);
    document.body.dataset.decor = t.decor || "none";
    document.body.classList.toggle("has-bgimg", !!t.backgroundImage);
  };

  W.decor = function (container, kind) {
    container.innerHTML = "";
    if (!kind || kind === "none") return;
    const glyph = { hearts: "❤", petals: "❀", sparkles: "✦" }[kind] || "❤";
    for (let i = 0; i < 18; i++) {
      const s = document.createElement("span");
      s.textContent = glyph;
      s.style.left = Math.random() * 100 + "%";
      s.style.animationDelay = -Math.random() * 30 + "s";
      s.style.animationDuration = 18 + Math.random() * 20 + "s";
      s.style.fontSize = 0.8 + Math.random() * 1.6 + "rem";
      s.style.opacity = 0.15 + Math.random() * 0.25;
      container.appendChild(s);
    }
  };

  W.fmtSecs = (s) => {
    s = Math.max(0, Math.ceil(s));
    return s >= 60 ? `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}` : String(s);
  };

  // ---------- media
  W.isPlayable = (m) => m && (m.kind === "video" || m.kind === "audio");

  // Creates a DOM element for a media item. Playable elements get ._ctl = {start, play, pause, replay}
  W.mediaEl = function (m, opts = {}) {
    const fit = m.fit === "cover" ? "cover" : "contain";
    let wrap;
    if (m.kind === "image") {
      wrap = W.h(`<figure class="media media-image fit-${fit}"><img alt="" src="${W.esc(m.src)}"></figure>`);
    } else if (m.kind === "text") {
      wrap = W.h(`<figure class="media media-text"><div class="mtext">${W.rich(m.text)}</div></figure>`);
    } else if (m.kind === "video") {
      wrap = W.h(`<figure class="media media-video fit-${fit}"><video playsinline preload="auto" src="${W.esc(m.src)}"></video></figure>`);
    } else if (m.kind === "audio") {
      wrap = W.h(`<figure class="media media-audio"><div class="audio-card"><div class="eq"><i></i><i></i><i></i><i></i><i></i></div>
        <div class="audio-name">${W.esc(m.caption || "Listen…")}</div></div><audio preload="auto" src="${W.esc(m.src)}"></audio></figure>`);
    } else {
      wrap = W.h('<figure class="media"></figure>');
    }
    if (m.caption && m.kind !== "audio" && !opts.noCaption) wrap.appendChild(W.h(`<figcaption>${W.rich(m.caption)}</figcaption>`));
    const el = wrap.querySelector("video,audio");
    if (el) {
      const start = parseFloat(m.start) || 0;
      const end = parseFloat(m.end) || 0;
      el.volume = Math.max(0, Math.min(1, m.volume ?? 1));
      if (opts.muted) el.muted = true;
      let endedFired = false;
      const fireEnd = () => {
        if (endedFired) return;
        endedFired = true;
        wrap.classList.remove("playing");
        opts.onState && opts.onState("ended");
      };
      el.addEventListener("loadedmetadata", () => { if (start && el.currentTime < start) el.currentTime = start; });
      el.addEventListener("timeupdate", () => {
        if (end && el.currentTime >= end) {
          if (m.loop || opts.loop) { el.currentTime = start; }
          else { el.pause(); fireEnd(); }
        }
      });
      el.addEventListener("ended", () => {
        if (m.loop || opts.loop) { el.currentTime = start; el.play().catch(() => {}); }
        else fireEnd();
      });
      el.addEventListener("play", () => { wrap.classList.add("playing"); opts.onState && opts.onState("playing"); });
      el.addEventListener("pause", () => { wrap.classList.remove("playing"); if (!endedFired) opts.onState && opts.onState("paused"); });
      const play = () => {
        endedFired = false;
        const p = el.play();
        if (p) p.catch((e) => opts.onState && opts.onState("blocked", String(e && e.name)));
      };
      el._ctl = {
        start: () => { if (m.autoplay !== false || opts.forcePlay) { try { el.currentTime = start; } catch {} play(); } },
        play,
        pause: () => el.pause(),
        replay: () => { try { el.currentTime = start; } catch {} play(); },
      };
      wrap._media = el;
    }
    return wrap;
  };

  // ---------- simple sounds (Web Audio, no files)
  let actx;
  W.audioCtx = () => {
    if (!actx) { try { actx = new (window.AudioContext || window.webkitAudioContext)(); } catch {} }
    if (actx && actx.state === "suspended") actx.resume();
    return actx;
  };
  W.beep = function (freq = 880, dur = 0.08, vol = 0.15, type = "sine", when = 0) {
    const c = W.audioCtx();
    if (!c) return;
    const o = c.createOscillator(), g = c.createGain();
    o.type = type;
    o.frequency.value = freq;
    const t0 = c.currentTime + when;
    g.gain.setValueAtTime(0.0001, t0);
    g.gain.exponentialRampToValueAtTime(vol, t0 + 0.01);
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    o.connect(g).connect(c.destination);
    o.start(t0);
    o.stop(t0 + dur + 0.05);
  };
  W.chime = () => [523, 659, 784, 1047].forEach((f, i) => W.beep(f, 0.5, 0.12, "sine", i * 0.12));
  W.buzz = () => { W.beep(330, 0.35, 0.12, "triangle"); W.beep(262, 0.5, 0.12, "triangle", 0.18); };
})();
