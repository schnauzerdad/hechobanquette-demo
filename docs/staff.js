const app = document.getElementById("app"), toastEl = document.getElementById("toast");
const h = (tag, props, ...kids) => {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v); else if (k === "value" || k === "checked") el[k] = v; else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...kids.flat(Infinity).filter((k) => k != null && k !== false)); return el;
};
const SERVER = window.BANQUETTE_SERVER || location.origin; // the demo shows a placeholder address
const S = { view: "floor", rid: null, date: null, day: null };
const LABEL = { booked: "Booked", arrived: "Arrived", seated: "Seated", completed: "Finished", no_show: "No-show", cancelled: "Cancelled", late: "Late" };
const ACTION = { booked: "Undo", arrived: "Mark arrived", seated: "Seat now", completed: "Finish and free table", no_show: "Mark no-show", cancelled: "Cancel reservation" };
const pad = (n) => String(n).padStart(2, "0");
const time = (m) => { m = ((m % 1440) + 1440) % 1440; return `${(m / 60 | 0) % 12 || 12}:${pad(m % 60)} ${m >= 720 ? "PM" : "AM"}`; };
const addDays = (d, n) => { const x = new Date(d + "T12:00:00Z"); x.setUTCDate(x.getUTCDate() + n); return x.toISOString().slice(0, 10); };
const longDate = (d) => new Date(d + "T12:00:00Z").toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric", timeZone: "UTC" });
const rest = (id = S.rid) => S.cfg.restaurants.find((r) => r.id === id);
const tone = (r) => (r.status === "booked" && S.day.now > r.start + 10 ? "late" : r.status);
let toastTimer;
const toast = (t) => { toastEl.textContent = t; clearTimeout(toastTimer); toastTimer = setTimeout(() => (toastEl.textContent = ""), 3500); };

async function api(path, body) {
  let res, data;
  try { res = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {}); data = await res.json(); }
  catch { throw new Error("Can’t reach the server. Check the connection."); }
  if (res.status === 401) { login(); throw Object.assign(new Error(data.message), { signedOut: true }); }
  if (!res.ok) throw Object.assign(new Error(data.message), { code: data.error });
  return data;
}

function login() {
  document.querySelectorAll("dialog[open]").forEach((d) => d.remove());
  S.day = null;
  const err = h("p", { class: "error", role: "alert" }), pw = h("input", { type: "password", autocomplete: "current-password", required: true });
  app.replaceChildren(h("form", { class: "login", onsubmit: async (e) => { e.preventDefault(); err.textContent = ""; try { await api("/staff/api/login", { password: pw.value }); boot(); } catch (x) { err.textContent = x.message; pw.select(); } } },
    h("h1", null, "Staff sign in"), h("label", null, "Password", pw), err, h("button", { class: "primary" }, "Sign in")));
  pw.focus();
}

async function boot() {
  try {
    S.cfg = await api("/api/config"); S.rid = S.rid || S.cfg.restaurants[0].id; S.date = S.date || rest().today;
    S.day = await api(`/staff/api/day?restaurant=${S.rid}&date=${S.date}`);
  } catch (e) { if (!e.signedOut) app.replaceChildren(h("div", { class: "login" }, h("p", { class: "error" }, e.message), h("button", { onclick: boot }, "Try again"))); return; }
  shell(); draw();
}

function shell() {
  const tab = (on, label, go) => h("button", { "aria-current": on ? "true" : null, onclick: go }, label);
  S.screen = h("main", { class: "screen" });
  document.body.style.setProperty("--c", rest().color);
  app.replaceChildren(h("header", { class: "staffbar" },
    h("nav", { "aria-label": "Restaurants" }, S.cfg.restaurants.map((r) => tab(S.view === "floor" && r.id === S.rid, r.name, () => { S.rid = r.id; S.view = "floor"; shell(); refresh(); }))),
    h("nav", { class: "views", "aria-label": "Tools" }, [["closures", "Closures"], ["messages", "Messages"], ["website", "Add to website"]].map(([v, l]) => tab(S.view === v, l, () => { S.view = v; shell(); draw(); })),
      h("button", { onclick: async () => { try { await api("/staff/api/logout", {}); } catch {} login(); } }, "Sign out"))), S.screen);
  document.querySelectorAll(".staffbar [aria-current]").forEach((b) => { b.parentNode.scrollLeft = b.offsetLeft - 40; }); // phones: keep the current tab in view
}

let ticket = 0;
async function refresh() {
  const mine = ++ticket;
  try { const d = await api(`/staff/api/day?restaurant=${S.rid}&date=${S.date}`); if (mine !== ticket || S.view !== "floor") return; S.day = d; floor(); }
  catch (e) { if (!e.signedOut && mine === ticket) toast(e.message); }
}
setInterval(() => { if (S.day && S.view === "floor" && !document.hidden && !document.querySelector("dialog[open]") && document.activeElement?.type !== "date") refresh(); }, 20000);

const draw = () => ({ floor, closures, messages, website })[S.view]();

function floor() {
  const d = S.day, live = d.reservations.filter((r) => !["cancelled", "no_show"].includes(r.status));
  const keep = [".list", ".grid"].map((q) => { const e = S.screen.querySelector(q); return e && [e.scrollLeft, e.scrollTop]; }), same = S.drawn === d.restaurant + d.date;
  const go = (date) => { S.date = date; refresh(); };
  const covers = live.reduce((n, r) => n + r.party, 0);
  S.screen.replaceChildren(
    h("div", { class: "dayhead" }, h("div", null, h("h1", null, longDate(d.date)), h("p", { class: "counts" }, `${live.length} reservations, ${covers} guests${d.waiting ? `, ${d.waiting} waiting for a table alert` : ""}`)),
      h("div", { class: "daynav" }, h("button", { "aria-label": "Previous day", onclick: () => go(addDays(S.date, -1)) }, "‹"), h("input", { type: "date", "aria-label": "Date", value: d.date, onchange: (e) => e.target.value && go(e.target.value) }), h("button", { "aria-label": "Next day", onclick: () => go(addDays(S.date, 1)) }, "›"),
        d.date !== d.today ? h("button", { onclick: () => go(d.today) }, "Today") : null),
      h("div", { class: "spacer" }),
      h("a", { class: "button", href: `/staff/api/export.csv?restaurant=${S.rid}`, download: true }, "Export guests"),
      d.date === d.today ? h("button", { onclick: () => bookForm(true) }, "Seat walk-in") : null, h("button", { class: "primary", onclick: () => bookForm(false) }, "New reservation")),
    ...(d.closed ? [h("p", { class: "banner" }, `Closed to online booking${d.closure ? ": " + d.closure : ""}. ${live.length ? "Existing reservations are still listed, so contact those guests." : ""}`)] : []),
    h("div", { class: "floor" }, list(d), h("div", { class: "col" }, timeline(d),
      h("div", { class: "key" }, ["booked", "late", "arrived", "seated", "completed"].map((s) => h("span", { "data-s": s }, h("i"), LABEL[s]))))));
  const g = S.screen.querySelector(".grid");
  if (same) [".list", ".grid"].forEach((q, i) => { if (keep[i]) { const e = S.screen.querySelector(q); [e.scrollLeft, e.scrollTop] = keep[i]; } });
  else if (d.date === d.today && g.dataset.now) g.scrollLeft = g.dataset.now - 260;
  S.drawn = d.restaurant + d.date;
}

function list(d) {
  const groups = [["Coming up", ["booked", "arrived"]], ["Seated", ["seated"]], ["Done", ["completed", "no_show", "cancelled"]]];
  return h("section", { class: "list", "aria-label": "Reservations" }, d.reservations.length ? groups.map(([title, states]) => {
    const rows = d.reservations.filter((r) => states.includes(r.status)); if (!rows.length) return null;
    return [h("h2", null, title), rows.map((r) => {
      const seen = Object.values(r.visits).reduce((a, b) => a + b, 0), t = tone(r);
      return h("button", { class: "res", "data-s": t, onclick: () => detail(r) }, h("b", null, time(r.start).replace(/ .M/, "")), h("span", { class: "nm" }, r.name), h("span", null, r.party),
        h("span", { class: "sub" }, [`Table ${r.tables.join(" + ")}`, t !== "booked" ? LABEL[t] : "", seen ? `${seen} past ${seen === 1 ? "visit" : "visits"}` : "", r.notes].filter(Boolean).join(", ")));
    })];
  }) : h("p", { class: "empty" }, d.services.length ? "No reservations yet. Add one from a phone call with New reservation." : "The restaurant is closed this day."));
}

function timeline(d) {
  const starts = [...d.services.map((s) => s.first), ...d.reservations.map((r) => r.start)], ends = [...d.services.map((s) => s.last + 90), ...d.reservations.map((r) => r.end)];
  if (!starts.length) return h("div", { class: "grid" }, h("p", { class: "empty" }, "No service this day."));
  const from = Math.floor(Math.min(...starts) / 60) * 60, to = Math.ceil(Math.max(...ends) / 60) * 60, px = 2.1, left = 118, x = (m) => left + (m - from) * px;
  const c = h("div", { class: "canvas" }); let y = 34;
  for (let m = from; m < to; m += 60) { const e = h("div", { class: "hour" }, time(m).replace(":00", "")); e.style.left = x(m) + "px"; c.append(e); }
  for (const area of new Set(d.tables.map((t) => t.area))) {
    const a = h("div", { class: "lane area" }, h("span", { class: "areaname" }, area)); a.style.top = y + "px"; a.style.height = "36px"; c.append(a); y += 36;
    for (const t of d.tables.filter((t) => t.area === area)) {
      const lane = h("div", { class: "lane" }, h("div", { class: "tname" }, t.id, h("span", null, `${t.min === t.max ? t.max : t.min + "–" + t.max} seats`)));
      lane.style.top = y + "px"; lane.style.height = "44px"; y += 44;
      for (const r of d.reservations.filter((r) => r.tables.includes(t.id) && !["cancelled", "no_show"].includes(r.status))) {
        const b = h("button", { class: "block", "data-s": tone(r), title: `${r.name}, party of ${r.party}, ${time(r.start)}`, onclick: () => detail(r) }, `${r.party}  ${r.name}`);
        b.style.left = x(r.start) + "px"; b.style.width = Math.max(26, (r.end - r.start) * px - 3) + "px"; lane.append(b);
      }
      c.append(lane);
    }
  }
  c.style.width = x(to) + "px"; c.style.height = y + "px";
  const g = h("section", { class: "grid", "aria-label": "Tables by time" }, c);
  if (d.now >= from && d.now <= to) { const n = h("div", { class: "nowline" }); n.style.left = x(d.now) + "px"; c.append(n); g.dataset.now = x(d.now); }
  return g;
}

function modal(title, ...kids) {
  const d = h("dialog", { "aria-label": title, onclose: () => d.remove() }, h("h2", null, title), ...kids.filter(Boolean)); document.body.append(d); d.showModal(); return d;
}

function detail(r) {
  const err = h("p", { class: "error", role: "alert" });
  const past = Object.entries(r.visits).map(([id, n]) => `${n} at ${rest(id)?.name || id}`).join(", ");
  const set = (s) => async () => {
    if (s === "cancelled" && !d.dataset.sure) { d.dataset.sure = 1; err.textContent = `Cancelling frees the table${r.email ? " and emails " + r.name : ""}. Press Cancel reservation again to confirm.`; return; }
    try { await api(`/staff/api/reservations/${r.id}/status`, { status: s }); d.close(); toast(s === "booked" ? `${r.name} is back to booked` : `${r.name}: ${LABEL[s].toLowerCase()}`); refresh(); } catch (e) { err.textContent = e.message; }
  };
  const active = ["booked", "arrived", "seated"].includes(r.status);
  const d = modal(`${r.name}, party of ${r.party}`, r.notes ? h("p", { class: "note" }, r.notes) : null,
    h("dl", null, [["Time", `${time(r.start)} to ${time(r.end)}`], ["Table", `${r.tables.join(" + ")}, ${r.area}`], ["Status", LABEL[tone(r)]], ["Phone", r.phone || "None given"], ["Email", r.email || "None given"], ["Past visits", past || "First visit on record"], ["Booked by", { web: "Guest, online", staff: "Staff", "walk-in": "Walk-in" }[r.source]], ["Code", r.code]].map(([a, b]) => [h("dt", null, a), h("dd", null, b)])),
    err, h("div", { class: "actions" }, r.next.map((s, i) => h("button", { class: i === 0 && s !== "booked" ? "primary" : null, onclick: set(s) }, r.status === "completed" && s === "seated" ? "Undo, still seated" : r.status === "seated" && s === "arrived" ? "Undo, not seated" : ACTION[s])),
      active ? h("button", { onclick: () => { d.close(); editForm(r); } }, "Change time or table") : null, h("button", { onclick: () => d.close() }, "Close")));
}

const tableOptions = () => [h("option", { value: "" }, "Best available"), ...S.day.tables.map((t) => h("option", { value: t.id }, `Table ${t.id}, up to ${t.max}`)), ...S.day.combinations.map((c) => h("option", { value: c.join("+") }, `Tables ${c.join(" + ")} joined`))];

function editForm(r) {
  const err = h("p", { class: "error", role: "alert" });
  const f = h("form", { class: "col", onsubmit: async (e) => {
    e.preventDefault(); const v = f.elements, body = { date: v.date.value, time: v.time.value, party: +v.party.value };
    if (v.table.value === "keep") body.tables = r.tables; else if (v.table.value) body.tables = v.table.value.split("+");
    try { await api(`/staff/api/reservations/${r.id}/change`, body); d.close(); toast("Reservation changed"); refresh(); } catch (x) { err.textContent = x.message; }
  } }, h("div", { class: "fields" }, h("label", null, "Date", h("input", { type: "date", name: "date", value: r.date, required: true })), h("label", null, "Time", h("input", { type: "time", name: "time", value: r.time, required: true })),
    h("label", null, "Party", h("input", { type: "number", name: "party", min: 1, max: 50, value: r.party, required: true })),
    h("label", null, "Table", h("select", { name: "table" }, h("option", { value: "keep" }, `Keep ${r.tables.join(" + ")}`), tableOptions()))),
    r.email ? h("p", null, `${r.name} is emailed if the date, time or party size changes.`) : null, err, h("div", { class: "actions" }, h("button", { class: "primary" }, "Save changes"), h("button", { type: "button", onclick: () => d.close() }, "Close")));
  const d = modal(`Change ${r.name}’s reservation`, f);
}

function bookForm(walkIn) {
  const err = h("p", { class: "error", role: "alert" }), now = Math.floor(S.day.now / 5) * 5;
  const f = h("form", { class: "col", onsubmit: async (e) => {
    e.preventDefault(); const v = f.elements;
    const body = { restaurant: S.rid, date: walkIn ? S.day.today : v.date.value, time: v.time.value, party: +v.party.value, name: v.name.value || (walkIn ? "Walk-in" : ""), phone: v.phone.value, email: v.email?.value || "", notes: v.notes.value, walk_in: walkIn };
    if (v.table.value) body.tables = v.table.value.split("+");
    try { const r = await api("/staff/api/reservations", body); d.close(); toast(walkIn ? "Walk-in seated" : `Reserved, code ${r.code}`); if (!walkIn) S.date = body.date; refresh(); } catch (x) { err.textContent = x.message; }
  } }, h("div", { class: "fields" },
    walkIn ? null : h("label", null, "Date", h("input", { type: "date", name: "date", value: S.date, min: S.day.today, required: true })),
    h("label", null, "Time", h("input", { type: "time", name: "time", value: walkIn ? `${pad(now / 60 | 0)}:${pad(now % 60)}` : "19:00", required: true })),
    h("label", null, "Party", h("input", { type: "number", name: "party", min: 1, max: 50, value: 2, required: true })), h("label", null, "Table", h("select", { name: "table" }, tableOptions()))),
    h("label", null, walkIn ? "Name (optional)" : "Name", h("input", { name: "name", required: !walkIn, maxlength: 80 })), h("label", null, "Phone (optional)", h("input", { name: "phone", type: "tel" })),
    walkIn ? null : h("label", null, "Email for confirmation (optional)", h("input", { name: "email", type: "email" })), h("label", null, "Notes (optional)", h("textarea", { name: "notes", rows: 2, maxlength: 500 })),
    walkIn ? null : h("p", null, "Staff can book outside online hours and limits. Only a free table is required."), err, h("div", { class: "actions" }, h("button", { class: "primary" }, walkIn ? "Seat walk-in" : "Reserve table"), h("button", { type: "button", onclick: () => d.close() }, "Close")));
  const d = modal(walkIn ? "Seat a walk-in" : `New reservation at ${rest().name}`, f);
}

const loading = async (fn) => { const v = S.view; S.screen.replaceChildren(h("p", null, "Loading…")); try { const x = await fn(); if (S.view === v) return x; } catch (e) { if (!e.signedOut && S.view === v) S.screen.replaceChildren(h("p", { class: "error" }, e.message)); } };

async function closures(rows) {
  rows = rows || await loading(() => api("/staff/api/closures")); if (!rows) return;
  const err = h("p", { class: "error", role: "alert" });
  const f = h("form", { class: "col", onsubmit: async (e) => { e.preventDefault(); const v = f.elements; try { const x = await api("/staff/api/closures", { restaurant: v.r.value, date: v.date.value, reason: v.reason.value }); toast("Day closed"); closures(x); } catch (x) { err.textContent = x.message; } } },
    h("div", { class: "fields" }, h("label", null, "Restaurant", h("select", { name: "r", value: S.rid }, S.cfg.restaurants.map((r) => h("option", { value: r.id }, r.name)))), h("label", null, "Date", h("input", { type: "date", name: "date", min: rest().today, required: true })), h("label", null, "Reason guests see (optional)", h("input", { name: "reason", maxlength: 80, placeholder: "Private event" }))), err, h("div", null, h("button", { class: "primary" }, "Close this day")));
  f.elements.r.value = S.rid;
  S.screen.replaceChildren(h("h1", null, "Closures"), h("p", null, "Stop online booking for a holiday, private event or repair. Reservations already made stay in place until you cancel them."), f,
    rows.length ? h("div", { class: "scroll" }, h("table", null, h("tr", null, ["Date", "Restaurant", "Reason", "Already booked", ""].map((t) => h("th", null, t))), rows.map((c) => h("tr", null, h("td", null, longDate(c.date)), h("td", null, rest(c.restaurant_id)?.name || c.restaurant_id), h("td", null, c.reason || "None given"),
      h("td", null, c.booked ? h("button", { onclick: () => { S.rid = c.restaurant_id; S.date = c.date; S.view = "floor"; shell(); refresh(); } }, `See ${c.booked}`) : "None"), h("td", null, h("button", { onclick: async () => { try { const x = await api("/staff/api/closures/remove", { restaurant: c.restaurant_id, date: c.date }); toast("Day reopened"); closures(x); } catch (e) { toast(e.message); } } }, "Reopen")))))) : h("p", null, "No closures coming up."));
}

async function messages() {
  const m = await loading(() => api("/staff/api/messages")); if (!m) return;
  const st = { sent: "Sent", queued: "Sending", failed: "Failed", not_sent: "Not sent" };
  S.screen.replaceChildren(h("h1", null, "Messages to guests"), ...(m.sending ? [] : [h("p", { class: "banner" }, "Email isn’t connected, so guests don’t receive these. Add your email provider’s details to the .env file on the server.")]),
    m.messages.length ? h("div", { class: "msgs" }, m.messages.map((x) => h("details", null, h("summary", null, `${x.subject}, to ${x.recipient} (${st[x.status]})`), x.error ? h("p", { class: "error" }, x.error) : null, h("pre", null, x.body)))) : h("p", null, "Confirmations, changes and reminders will be listed here."));
}

function website() {
  const o = { r: "", mode: "inline", accent: "", radius: 6, theme: "light" }, code = h("pre", { class: "code" }), frame = h("pre", { class: "code" }), stage = h("div", { class: "stage" });
  const copy = (el) => h("button", { type: "button", onclick: async () => { try { await navigator.clipboard.writeText(el.textContent); toast("Code copied"); } catch { const s = getSelection(); s.selectAllChildren(el); toast("Press Cmd or Ctrl + C to copy"); } } }, "Copy code");
  const update = () => {
    const at = [["restaurant", o.r], ["mode", o.mode === "button" ? "button" : ""], ["accent", o.accent], ["radius", o.radius === 6 ? "" : String(o.radius)], ["theme", o.theme === "dark" ? "dark" : ""]].filter(([, v]) => v !== "");
    code.textContent = `<script src="${SERVER}/widget.js" defer><\/script>\n<table-booking${at.map(([k, v]) => ` ${k}="${v}"`).join("")}></table-booking>`;
    const q = new URLSearchParams({ embed: 1, ...Object.fromEntries(at.filter(([k]) => ["restaurant", "accent"].includes(k))) });
    frame.textContent = `<iframe src="${SERVER}/book?${q}" title="Reserve a table" style="width:100%;height:720px;border:0"></iframe>`;
    stage.className = "stage" + (o.theme === "dark" ? " dark" : ""); const w = h("table-booking", { preview: true, ...Object.fromEntries(at) }); stage.replaceChildren(w);
  };
  const pick = (label, key, opts) => h("label", null, label, h("select", { onchange: (e) => { o[key] = e.target.value; update(); } }, opts.map(([v, l]) => h("option", { value: v }, l))));
  const color = h("input", { type: "color", value: "#25246b", disabled: true, "aria-label": "Button color", onchange: (e) => { o.accent = e.target.value; update(); } });
  S.screen.replaceChildren(h("h1", null, "Add booking to your website"), h("div", { class: "builder" }, h("form", { onsubmit: (e) => e.preventDefault() },
    pick("Restaurants", "r", [["", "All restaurants, side by side"], ...S.cfg.restaurants.map((r) => [r.id, r.name + " only"])]), pick("Show as", "mode", [["inline", "Booking form on the page"], ["button", "Button that opens the form"]]), pick("Page background", "theme", [["light", "Light"], ["dark", "Dark"]]),
    h("label", { class: "check" }, h("input", { type: "checkbox", onchange: (e) => { color.disabled = !e.target.checked; o.accent = e.target.checked ? color.value : ""; update(); } }), "Use my own color"), color,
    h("label", null, "Corner roundness", h("input", { type: "range", min: 0, max: 24, value: 6, onchange: (e) => { o.radius = +e.target.value; update(); } }))),
    h("div", { class: "col" }, stage, h("h2", null, "Paste this where the booking form should appear"), code, h("div", null, copy(code)), h("p", null, "The form picks up your website’s font. Your website’s address must be listed under allowed_origins in config/restaurants.json."),
      h("h2", null, "If your site builder blocks scripts"), frame, h("div", null, copy(frame)))));
  update();
}
boot();
