/* Banquette booking widget.
   <script src="https://YOUR-SERVER/widget.js" defer></script>
   <table-booking></table-booking>
   Attributes: restaurant="id"  mode="button"  label="Reserve a table"  accent="#17567A"
               radius="6"  theme="dark"  date="2027-02-14"  party="2"  preview  */
(() => {
  if (customElements.get("table-booking")) return;
  const HOST = new URL(document.currentScript ? document.currentScript.src : location.href).origin;

  const CSS = `
:host{display:block;font:inherit;color:inherit;--accent:#25246B;--on:#fff;--r:6px;--line:color-mix(in srgb,currentColor 22%,transparent);--soft:color-mix(in srgb,currentColor 7%,transparent);--field:#fff;--ink:#1b1c22;--bad:#A3122A}
:host([mode=button]){display:inline-block}
:host([theme=dark]){color-scheme:dark;--field:#161616;--ink:#fff;--bad:#FFB3BE}
:host([hidden]){display:none}
*{box-sizing:border-box}
.box{font-size:16px;line-height:1.45;text-align:left;container-type:inline-size}
button,input,select,textarea{font:inherit;color:inherit;letter-spacing:inherit}
button{cursor:pointer}
button:disabled{cursor:default;opacity:.45}
:focus-visible{outline:3px solid color-mix(in srgb,var(--accent) 55%,#fff);outline-offset:2px}
h2{font:inherit;font-size:1.4em;line-height:1.2;font-weight:600;margin:0}
h2:focus{outline:none}
h3{font:inherit;font-weight:600;margin:0}
h2,h3{font-family:var(--booking-heading-font,inherit);font-weight:var(--booking-heading-weight,600);letter-spacing:var(--booking-heading-spacing,inherit);text-transform:var(--booking-heading-case,none)}
p{margin:0}
.dim{opacity:.72}
.bar{display:flex;flex-wrap:wrap;gap:12px;align-items:end;margin-bottom:20px}
.bar label,.form label{display:grid;gap:5px;font-size:.88em}
input,select,textarea{font-size:16px;width:100%;min-height:46px;padding:9px 12px;border:1px solid color-mix(in srgb,var(--ink) 48%,transparent);border-radius:var(--r);background:var(--field);color:var(--ink);margin:0}
input[aria-invalid=true]{border-color:var(--bad);border-width:2px}
.party{flex:1 1 120px}.when{flex:2 1 230px}.around{flex:1 1 130px}
.when{display:grid;gap:5px}.daypick{display:flex}
.daypick input{border-radius:0;min-width:0;border-inline:0}
.step{flex:none;width:44px;border:1px solid color-mix(in srgb,var(--ink) 48%,transparent);background:var(--field);color:var(--ink);font-size:1.2em;padding:0}
.step:first-child{border-radius:var(--r) 0 0 var(--r)}.step:last-child{border-radius:0 var(--r) var(--r) 0}
.row{display:grid;grid-template-columns:minmax(150px,1.5fr) repeat(var(--n),minmax(0,1fr));gap:6px;align-items:center;padding:14px 0;border-top:1px solid var(--line)}
.row:last-of-type{border-bottom:1px solid var(--line)}
.who{padding-right:12px}
.who h3{font-size:1.12em}.who p{font-size:.88em}
.msg{grid-column:2/-1;display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center}
.slot{min-height:46px;padding:4px 10px;border:0;border-radius:var(--r);background:var(--c);color:var(--on);font-weight:600;font-size:.95em;font-variant-numeric:tabular-nums;white-space:nowrap}
.row>.slot{padding:4px 2px}
.slot small{font-weight:400;font-size:.78em;margin-left:2px}
.slot:hover:enabled{filter:brightness(1.18)}
.gone{min-height:46px;display:grid;place-items:center;border-radius:var(--r);background:var(--soft);font-size:.9em;font-variant-numeric:tabular-nums;white-space:nowrap}
.gone s{opacity:.6}
.all{display:grid;grid-template-columns:repeat(auto-fill,minmax(92px,1fr));gap:8px;margin:8px 0 18px}
.shift{display:flex;justify-content:space-between;gap:12px;margin-top:10px}
.link{background:none;border:0;padding:10px 0;min-height:44px;text-decoration:underline;text-underline-offset:3px;text-align:left}
.go{min-height:50px;padding:10px 22px;border:0;border-radius:var(--r);background:var(--accent);color:var(--on);font-weight:600}
.go:hover:enabled{filter:brightness(1.18)}
.summary{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:4px 20px;padding:14px 18px;margin:14px 0 20px;background:var(--c);color:var(--on);border-radius:var(--r)}
.summary strong{display:block;font-size:1.12em}
.form{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:16px}
.form .wide{grid-column:1/-1}
.signin{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px}
.signin button{display:flex;align-items:center;justify-content:center;gap:10px;min-height:48px;padding:8px 16px;border:1px solid #747775;border-radius:var(--r);background:#fff;color:#1f1f1f;font-weight:500}
.signin button:hover{background:#ececec}
.signin svg{width:20px;height:20px;flex:none}
.or{display:flex;align-items:center;gap:14px;margin-top:16px;font-size:.88em}
.or::before,.or::after{content:"";flex:1;border-top:1px solid var(--line)}
.filled{padding:12px 16px;border-radius:var(--r);background:var(--soft)}
.err{color:var(--bad);font-weight:600}
.err:empty{display:none}
.trap{position:absolute;left:-9999px}
.code{font-size:1.5em;font-weight:600;letter-spacing:.08em;font-variant-numeric:tabular-nums}
.links{display:flex;flex-wrap:wrap;gap:0 24px;margin-top:8px}
.links a{color:inherit;padding:10px 0;text-underline-offset:3px}
.stack{display:grid;gap:12px;justify-items:start}
dialog{width:min(820px,calc(100vw - 24px));max-height:calc(100dvh - 24px);overflow:auto;border:0;border-radius:calc(var(--r)*1.5);padding:24px;background:#fff;color:#1b1c22}
:host([theme=dark]) dialog{background:#000;color:#fff}
dialog::backdrop{background:rgba(20,20,35,.6)}
.top{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:16px}
.x{border:0;background:var(--soft);border-radius:var(--r);min-height:44px;padding:0 16px}
@container (max-width:620px){
  .row{grid-template-columns:repeat(var(--n),minmax(0,1fr))}
  .who,.msg{grid-column:1/-1}.who{padding:0 0 4px}
  .form{grid-template-columns:1fr}
  .go{width:100%}
  .party,.around{flex:1 1 40%}.when{order:1;flex-basis:100%}
}
`;

  const h = (tag, props, ...kids) => {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (v == null || v === false) continue;
      if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else if (k === "value") el.value = v;
      else el.setAttribute(k, v === true ? "" : v);
    }
    el.append(...kids.flat(Infinity).filter((k) => k != null && k !== false));
    return el;
  };
  const mins = (t) => +t.slice(0, 2) * 60 + +t.slice(3);
  const hhmm = (m) => String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0");
  const clock = (t) => ((mins(t) / 60 | 0) % 12 || 12) + t.slice(2);
  const half = (t) => (mins(t) >= 720 ? "PM" : "AM");
  const time = (t) => clock(t) + " " + half(t);
  const addDays = (d, n) => { const x = new Date(d + "T12:00:00Z"); x.setUTCDate(x.getUTCDate() + n); return x.toISOString().slice(0, 10); };
  const longDate = (d) => new Date(d + "T12:00:00Z").toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric", timeZone: "UTC" });
  const validColor = (c) => /^#[0-9a-f]{6}$/i.test(c || "");
  const textOn = (hex) => {
    const [r, g, b] = [1, 3, 5].map((i) => { const v = parseInt(hex.slice(i, i + 2), 16) / 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
    return .2126 * r + .7152 * g + .0722 * b > .179 ? "#000" : "#fff";
  };

  // ---- optional sign-in, which only fills in a name and email
  const svg = (box, ...paths) => {
    const make = (tag, at) => { const el = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const k in at) el.setAttribute(k, at[k]); return el; };
    const el = make("svg", { viewBox: box, "aria-hidden": "true" }); el.append(...paths.map(([d, fill]) => make("path", { d, fill }))); return el;
  };
  const SIGN_IN = {
    google: ["Google", () => svg("0 0 48 48",
      ["M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z", "#EA4335"],
      ["M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z", "#4285F4"],
      ["M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z", "#FBBC05"],
      ["M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z", "#34A853"])],
    apple: ["Apple", () => svg("0 0 24 24",
      ["M12.152 6.896c-.948 0-2.415-1.078-3.96-1.04-2.04.027-3.91 1.183-4.961 3.014-2.117 3.675-.546 9.103 1.519 12.09 1.013 1.454 2.208 3.09 3.792 3.039 1.52-.065 2.09-.987 3.935-.987 1.831 0 2.35.987 3.96.948 1.637-.026 2.676-1.48 3.676-2.948 1.156-1.688 1.636-3.325 1.662-3.415-.039-.013-3.182-1.221-3.22-4.857-.026-3.04 2.48-4.494 2.597-4.559-1.429-2.09-3.623-2.324-4.39-2.376-2-.156-3.675 1.09-4.61 1.09zM15.53 3.83c.843-1.012 1.4-2.427 1.245-3.83-1.207.052-2.662.805-3.532 1.818-.78.896-1.454 2.338-1.273 3.714 1.338.104 2.715-.688 3.559-1.701", "#000"])],
  };
  let stopWaiting = () => {};
  function signInWindow(provider) {
    stopWaiting();
    const x = Math.max(0, screenX + (outerWidth - 500) / 2), y = Math.max(0, screenY + (outerHeight - 650) / 2);
    const win = open(`${HOST}/auth/${provider}/start?origin=${encodeURIComponent(location.origin)}`, "banquette-sign-in", `popup,width=500,height=650,left=${x},top=${y}`);
    if (!win) return Promise.reject(new Error("Your browser blocked the sign-in window. Allow pop-ups and try again, or type your details."));
    return new Promise((resolve, reject) => {
      const hear = (e) => {
        if (e.origin !== HOST || e.source !== win || e.data?.type !== "banquette-sign-in") return;
        stopWaiting(); if (e.data.error) reject(new Error(e.data.error)); else resolve(e.data);
      };
      addEventListener("message", hear); stopWaiting = () => removeEventListener("message", hear);
    });
  }

  async function api(path, body) {
    let res, data;
    try {
      res = await fetch(HOST + path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
      data = await res.json();
    } catch {
      throw Object.assign(new Error("We can’t reach the reservation system. Check your connection and try again."), { code: "offline" });
    }
    if (!res.ok) throw Object.assign(new Error(data.message), { code: data.error });
    return data;
  }

  class TableBooking extends HTMLElement {
    static observedAttributes = ["accent", "radius", "restaurant", "mode", "label", "theme"];

    connectedCallback() {
      if (this.root) return;
      this.root = this.attachShadow({ mode: "open" });
      if ("adoptedStyleSheets" in this.root && "replaceSync" in CSSStyleSheet.prototype) {
        const sheet = new CSSStyleSheet(); sheet.replaceSync(CSS); this.root.adoptedStyleSheets = [sheet];
      } else this.root.append(h("style", null, CSS));
      this.build();
    }

    disconnectedCallback() { this.sizer?.disconnect(); }

    attributeChangedCallback(name, before, after) {
      if (!this.root || before === after) return;
      if (name === "accent" || name === "radius") { this.paint(); if (this.cfg && this.step === "find") this.drawResults(); }
      else this.build();
    }

    paint() {
      const accent = this.getAttribute("accent"), radius = parseInt(this.getAttribute("radius"), 10);
      const only = this.list?.length === 1 ? this.list[0].color : null;
      const color = validColor(accent) ? accent : only || this.hue || "#25246B"; // hue: the restaurant being booked
      const s = this.wrap.style;
      s.setProperty("--accent", color); s.setProperty("--on", textOn(color));
      s.setProperty("--r", (radius >= 0 && radius <= 40 ? radius : 6) + "px");
    }

    tint(r) {
      const c = validColor(this.getAttribute("accent")) ? this.getAttribute("accent") : r.color;
      return (el) => { el.style.setProperty("--c", c); el.style.setProperty("--on", textOn(c)); return el; };
    }

    build() {
      this.sizer?.disconnect();
      this.cfg = null; this.started = false;
      this.live = h("p", { class: "trap", role: "status" });
      this.body = h("div", null, h("p", { class: "dim" }, "Loading reservations…"));
      const box = h("div", { class: "box" }, this.live, this.body);
      if (this.getAttribute("mode") === "button") {
        this.dialog = h("dialog", { "aria-label": "Reserve a table", onclick: (e) => { if (e.target === this.dialog) this.dialog.close(); } },
          h("div", { class: "top" }, h("h2", null, "Reserve a table"), h("button", { class: "x", type: "button", onclick: () => this.dialog.close() }, "Close")), box);
        this.wrap = h("div", null, h("button", { class: "go", type: "button", onclick: () => this.open() }, this.getAttribute("label") || "Reserve a table"), this.dialog);
      } else { this.dialog = null; this.wrap = box; }
      this.root.replaceChildren(...[...this.root.children].filter((n) => n.tagName === "STYLE"), this.wrap);
      this.paint();
      this.sizer = new ResizeObserver(() => { const n = this.columns(); if (this.step === "find" && this.data && n !== this.n) this.drawResults(); });
      this.sizer.observe(box); this.boxEl = box;
      if (!this.dialog) this.start();
    }

    /** Opens the booking dialog from your own button: document.querySelector("table-booking").open() */
    open() {
      if (!this.dialog) return this.scrollIntoView({ behavior: "smooth" });
      if (!this.dialog.open) this.dialog.showModal();
      if (!this.started || this.step === "done") this.start();
    }

    async start() {
      this.started = true;
      try {
        const cfg = await api("/api/config"), want = this.getAttribute("restaurant");
        this.list = want ? cfg.restaurants.filter((r) => r.id === want) : cfg.restaurants;
        if (!this.list.length) throw new Error(`No restaurant has the id “${want}”. Use one of: ${cfg.restaurants.map((r) => r.id).join(", ")}.`);
        this.cfg = cfg;
      } catch (e) {
        this.started = false;
        this.body.replaceChildren(h("div", { class: "stack", role: "alert" }, h("p", null, e.message), h("button", { class: "go", type: "button", onclick: () => this.start() }, "Try again")));
        return;
      }
      this.paint();
      this.today = this.list.map((r) => r.today).sort()[0];
      this.end = addDays(this.today, Math.max(...this.list.map((r) => r.window_days)));
      const asked = this.getAttribute("date"), party = +this.getAttribute("party");
      this.maxParty = Math.max(...this.list.map((r) => r.max_party));
      this.q = {
        date: asked >= this.today && asked <= this.end ? asked : this.today,
        party: party >= 1 && party <= this.maxParty ? party : 2, time: "19:00",
      };
      this.hop = asked ? 0 : 3; // with no date given, skip ahead to the first day that has a table
      this.find();
    }

    columns() { return (this.boxEl.clientWidth || 700) > 620 ? 7 : 4; }

    show(step, ...nodes) {
      this.step = step;
      if (step === "find") this.hue = null;
      this.paint();
      this.body.replaceChildren(...nodes.filter(Boolean));
    }
    focusTitle() { const t = this.body.querySelector("h2"); if (t) { t.tabIndex = -1; t.focus({ preventScroll: true }); t.scrollIntoView({ block: "nearest" }); } }

    // ---- step 1: party, date, time

    find(notice) {
      const q = this.q, go = () => { this.hop = 0; this.load(); };
      const first = Math.min(...this.list.map((r) => mins(r.first))), last = Math.max(...this.list.map((r) => mins(r.last)));
      const times = []; for (let m = Math.ceil(first / 30) * 30; m <= last; m += 30) times.push(hhmm(m));
      if (!times.includes(q.time)) q.time = times[times.length >> 1];
      this.dateInput = h("input", { type: "date", min: this.today, max: this.end, value: q.date, required: true, "aria-label": "Date",
        onchange: (e) => { const v = e.target.value; if (v >= this.today && v <= this.end) { q.date = v; go(); } else e.target.value = q.date; } });
      const step = (n) => () => { const d = addDays(q.date, n); if (d >= this.today && d <= this.end) { q.date = d; this.dateInput.value = d; go(); } };
      this.prev = h("button", { class: "step", type: "button", "aria-label": "Previous day", onclick: step(-1) }, "‹");
      this.next = h("button", { class: "step", type: "button", "aria-label": "Next day", onclick: step(1) }, "›");
      this.timeSelect = h("select", { onchange: (e) => { q.time = e.target.value; this.center = null; this.drawResults(); } },
        times.map((t) => h("option", { value: t }, time(t))));
      this.timeSelect.value = q.time;
      const partySelect = h("select", { onchange: (e) => { q.party = +e.target.value; go(); } },
        Array.from({ length: this.maxParty + 1 }, (_, i) => h("option", { value: i + 1 }, i === this.maxParty ? `${i + 1} or more` : i ? `${i + 1} people` : "1 person")));
      partySelect.value = q.party;
      this.results = h("div");
      this.show("find",
        notice ? h("p", { class: "err", role: "alert" }, notice) : null,
        h("div", { class: "bar" },
          h("label", { class: "party" }, "Party", partySelect),
          h("div", { class: "when" }, h("label", null, "Date"), h("div", { class: "daypick" }, this.prev, this.dateInput, this.next)),
          this.list.length > 1 ? h("label", { class: "around" }, "Around", this.timeSelect) : null),
        this.results);
      this.load();
    }

    async load() {
      const ticket = (this.ticket = (this.ticket || 0) + 1), q = this.q;
      this.prev.disabled = q.date <= this.today; this.next.disabled = q.date >= this.end;
      this.results.setAttribute("aria-busy", "true"); this.results.style.opacity = ".5";
      const only = this.list.length === 1 ? "&restaurant=" + this.list[0].id : "";
      let data;
      try { data = await api(`/api/availability?date=${q.date}&party=${q.party}${only}`); }
      catch (e) {
        if (ticket !== this.ticket) return;
        this.results.style.opacity = "";
        return this.results.replaceChildren(h("div", { class: "stack", role: "alert" }, h("p", null, e.message), h("button", { class: "go", type: "button", onclick: () => this.load() }, "Try again")));
      }
      if (ticket !== this.ticket) return; // a newer search has replaced this one
      if (this.hop > 0 && !data.restaurants.some((r) => r.status === "open") && q.party <= this.maxParty && q.date < this.end) {
        this.hop--; q.date = addDays(q.date, 1); this.dateInput.value = q.date; return this.load();
      }
      this.hop = 0; this.data = data; this.center = null;
      this.drawResults();
      const n = data.restaurants.filter((r) => r.status === "open").length;
      this.live.textContent = this.list.length > 1 ? `${longDate(q.date)}: ${n} of ${this.list.length} restaurants have tables.` : `${longDate(q.date)}: ${n ? "tables available" : data.restaurants[0].message}.`;
    }

    slot(r, s) {
      return this.tint(r)(h("button", { class: "slot", type: "button", "aria-label": `${r.name}, ${time(s.time)}`, onclick: () => { this.pick = { r, s }; this.details(); } },
        clock(s.time), h("small", null, half(s.time))));
    }

    drawResults() {
      if (!this.data || !this.results) return;
      this.results.removeAttribute("aria-busy"); this.results.style.opacity = "";
      this.n = this.columns();
      this.results.replaceChildren(...(this.list.length > 1 ? this.grid() : this.single()));
    }

    alertButton(r) { return h("button", { class: "link", type: "button", onclick: () => this.alertForm(r) }, "Email me if a table opens"); }

    single() {
      const r = this.list[0], d = this.data.restaurants[0];
      if (d.status !== "open") return [h("div", { class: "stack" }, h("p", null, d.message), d.status === "full" ? this.alertButton(r) : null)];
      const out = [], services = [...new Set(d.slots.map((s) => s.service))];
      for (const name of services) {
        const open = d.slots.filter((s) => s.service === name && s.available);
        out.push(h("h3", null, name), open.length ? h("div", { class: "all" }, open.map((s) => this.slot(r, s))) : h("p", { class: "dim" }, "Fully booked"));
      }
      out.push(this.alertButton(r));
      return out;
    }

    /** All restaurants on one clock: each column is the same time everywhere. */
    grid() {
      const step = Math.min(...this.list.map((r) => r.slot_minutes)), n = this.n;
      const every = this.data.restaurants.flatMap((d) => d.slots.map((s) => mins(s.time)));
      if (this.center == null) this.center = mins(this.q.time);
      const left = this.center - Math.floor(n / 2) * step, cols = Array.from({ length: n }, (_, i) => hhmm(Math.max(0, left + i * step)));
      const rows = this.list.map((r) => {
        const d = this.data.restaurants.find((x) => x.id === r.id);
        const row = h("div", { class: "row", role: "group", "aria-label": r.name }, h("div", { class: "who" }, h("h3", null, r.name), h("p", { class: "dim" }, r.description)));
        row.style.setProperty("--n", n);
        const by = new Map(d.slots.map((s) => [s.time, s])), open = d.slots.filter((s) => s.available);
        if (d.status !== "open") row.append(h("div", { class: "msg" }, h("span", null, d.message), d.status === "full" ? this.alertButton(r) : null));
        else if (!cols.some((t) => by.get(t)?.available)) {
          const mid = this.center, near = [...open].sort((a, b) => Math.abs(mins(a.time) - mid) - Math.abs(mins(b.time) - mid)).slice(0, 3).sort((a, b) => (a.time < b.time ? -1 : 1));
          row.append(h("div", { class: "msg" }, h("span", null, "Closest times"), near.map((s) => this.slot(r, s)), this.alertButton(r)));
        } else for (const t of cols) {
          const s = by.get(t);
          row.append(s?.available ? this.slot(r, s) : s ? h("div", { class: "gone", "aria-hidden": "true" }, h("s", null, clock(t))) : h("div", { "aria-hidden": "true" }));
        }
        return row;
      });
      if (!every.length) return rows;
      const lo = Math.min(...every), hi = Math.max(...every), move = (by) => () => { this.center += by * n * step; this.drawResults(); this.results.querySelector(by < 0 ? "[data-e]" : "[data-l]")?.focus(); };
      return [...rows, h("div", { class: "shift" },
        h("button", { class: "link", type: "button", "data-e": true, disabled: left <= lo, onclick: move(-1) }, "Earlier times"),
        h("button", { class: "link", type: "button", "data-l": true, disabled: left + (n - 1) * step >= hi, onclick: move(1) }, "Later times"))];
    }

    // ---- step 2: guest details

    field(name, label, attrs, cls) {
      return h("label", { class: cls }, label, h("input", { name, value: this.guest?.[name] || "", ...attrs, oninput: (e) => e.target.removeAttribute("aria-invalid") }));
    }
    fail(form, e) {
      const el = form.elements[e.code]; form.querySelector(".err").textContent = e.message;
      if (el?.setAttribute) { el.setAttribute("aria-invalid", "true"); el.focus(); }
    }
    remember(form) { this.guest = Object.fromEntries(["name", "email", "phone", "notes"].filter((k) => form.elements[k]).map((k) => [k, form.elements[k].value])); }

    signIn(form) {
      const ways = (this.cfg.sign_in || []).filter((p) => SIGN_IN[p]); if (!ways.length) return null;
      const box = h("div", { class: "wide" });
      const buttons = () => box.replaceChildren(
        h("div", { class: "signin" }, ways.map((p) => h("button", { type: "button", onclick: () => go(p) }, SIGN_IN[p][1](), `Continue with ${SIGN_IN[p][0]}`))),
        h("p", { class: "or" }, "or type your details"));
      const filled = () => box.replaceChildren(h("p", { class: "filled", role: "status" }, this.signed));
      const go = async (p) => {
        const err = form().querySelector(".err"), el = form().elements; err.textContent = "";
        if (this.hasAttribute("preview")) { err.textContent = "This is a preview, so sign-in is off."; return; }
        try {
          const who = await (window.BANQUETTE_SIGN_IN || signInWindow)(p);
          if (!who.email || !box.isConnected) return; // cancelled, or the guest moved on
          if (who.name) el.name.value = who.name;
          el.email.value = who.email; [el.name, el.email].forEach((x) => x.removeAttribute("aria-invalid"));
          this.signed = who.note || `Your details are filled in from ${SIGN_IN[p][0]}. Check them${el.phone.value ? "" : " and add your phone number"} to finish.`;
          filled(); (el.name.value ? el.phone : el.name).focus();
        } catch (e) { err.textContent = e.message; }
      };
      if (this.signed && this.guest?.email) filled(); else buttons();
      return box;
    }

    details() {
      const { r, s } = this.pick, q = this.q;
      this.hue = r.color;
      const back = () => { this.remember(form); this.find(); };
      const button = h("button", { class: "go", type: "submit" }, "Reserve table");
      const form = h("form", { class: "form", novalidate: true, onsubmit: async (ev) => {
        ev.preventDefault(); if (button.disabled) return;
        this.remember(form); form.querySelector(".err").textContent = "";
        if (this.hasAttribute("preview")) return this.fail(form, { message: "This is a preview, so nothing was booked." });
        button.disabled = true; button.textContent = "Reserving…";
        try {
          const made = await api("/api/reservations", { restaurant: r.id, date: q.date, time: s.time, party: q.party, area: form.elements.area?.value || "", website: form.elements.website.value, ...this.guest });
          this.dispatchEvent(new CustomEvent("tablebooked", { bubbles: true, composed: true, detail: { restaurant: r.id, date: q.date, time: s.time, party: q.party } }));
          this.done(made);
        } catch (e) {
          if (["slot_taken", "closed", "past", "full"].includes(e.code)) { this.find(e.message); return; }
          button.disabled = false; button.textContent = "Reserve table"; this.fail(form, e);
        }
      } },
        this.signIn(() => form),
        this.field("name", "Full name", { autocomplete: "name", maxlength: 80 }, "wide"),
        this.field("email", "Email", { type: "email", autocomplete: "email", maxlength: 200 }),
        this.field("phone", "Phone", { type: "tel", autocomplete: "tel", maxlength: 30 }),
        s.areas.length > 1 ? h("label", { class: "wide" }, "Seating", h("select", { name: "area" }, h("option", { value: "" }, "No preference"), s.areas.map((a) => h("option", { value: a }, a)))) : null,
        h("label", { class: "wide" }, "Allergies, celebrations or requests (optional)", h("textarea", { name: "notes", rows: 2, maxlength: 500, value: this.guest?.notes || "" })),
        h("label", { class: "trap", "aria-hidden": "true" }, "Website", h("input", { name: "website", tabindex: -1, autocomplete: "off" })),
        h("p", { class: "wide dim" }, r.policy),
        h("p", { class: "wide err", role: "alert" }),
        h("div", { class: "wide" }, button));
      this.show("details", h("h2", null, "Your details"),
        this.tint(r)(h("div", { class: "summary" },
          h("div", null, h("strong", null, r.name), `${longDate(q.date)} at ${time(s.time)}, ${q.party === 1 ? "1 person" : q.party + " people"}`),
          h("button", { class: "link", type: "button", onclick: back }, "Change"))), form);
      this.focusTitle();
    }

    // ---- step 3: confirmation

    done(b) {
      this.guest = { ...this.guest, notes: "" };
      this.show("done", h("div", { class: "stack" }, h("h2", null, `Your table at ${b.restaurant.name} is reserved`),
        h("p", null, `${longDate(b.date)} at ${time(b.time)}`, h("br"), `${b.party === 1 ? "1 person" : b.party + " people"}, ${b.area}`, h("br"), b.restaurant.address),
        h("div", null, h("p", { class: "dim" }, "Confirmation code"), h("p", { class: "code" }, b.code)),
        h("div", { class: "links" },
          h("a", { href: `${HOST}/api/reservations/${b.token}/calendar.ics` }, "Add to calendar"),
          h("a", { href: b.manage_url, target: "_blank", rel: "noopener" }, "Change or cancel"),
          h("button", { class: "link", type: "button", onclick: () => this.start() }, "Book another table"))));
      this.focusTitle();
    }

    // ---- table alerts

    alertForm(r) {
      this.hue = r.color;
      const q = this.q, d = this.data.restaurants.find((x) => x.id === r.id), ts = d.slots.map((s) => s.time);
      const opts = () => ts.map((t) => h("option", { value: t }, time(t)));
      const near = (m) => ts.reduce((a, b) => (Math.abs(mins(b) - m) < Math.abs(mins(a) - m) ? b : a));
      const from = h("select", { name: "earliest" }, opts()), to = h("select", { name: "latest" }, opts());
      from.value = near(mins(q.time) - 60); to.value = near(mins(q.time) + 60);
      const form = h("form", { class: "form", novalidate: true, onsubmit: async (ev) => {
        ev.preventDefault(); this.remember(form); form.querySelector(".err").textContent = "";
        if (this.hasAttribute("preview")) return this.fail(form, { message: "This is a preview, so nothing was saved." });
        try {
          await api("/api/alerts", { restaurant: r.id, date: q.date, party: q.party, earliest: from.value, latest: to.value, name: this.guest.name, email: this.guest.email });
          this.show("alerted", h("div", { class: "stack" }, h("h2", null, "You’re on the list"),
            h("p", null, `We’ll email ${this.guest.email} if a table for ${q.party} opens at ${r.name} between ${time(from.value)} and ${time(to.value)} on ${longDate(q.date)}. It goes to whoever books first.`),
            h("button", { class: "go", type: "button", onclick: () => this.find() }, "See other times")));
          this.focusTitle();
        } catch (e) { this.fail(form, e); }
      } },
        h("label", null, "Earliest time", from), h("label", null, "Latest time", to),
        this.field("name", "Full name", { autocomplete: "name", maxlength: 80 }), this.field("email", "Email", { type: "email", autocomplete: "email", maxlength: 200 }),
        h("p", { class: "wide err", role: "alert" }),
        h("div", { class: "wide links" }, h("button", { class: "go", type: "submit" }, "Email me"), h("button", { class: "link", type: "button", onclick: () => { this.remember(form); this.find(); } }, "Back to times")));
      this.show("alert", h("h2", null, `Email me if ${r.name} has a table`), h("p", { class: "dim" }, `${longDate(q.date)}, party of ${q.party}`), form);
      this.focusTitle();
    }
  }
  customElements.define("table-booking", TableBooking);
})();
