/* Browser-only stand-in for the Banquette server, used by the GitHub Pages demo.
   It answers the same addresses as banquette/web.py and follows the rules in banquette/engine.py,
   but keeps everything in this browser's storage. Nothing is sent anywhere.
   All times are minutes on the restaurants' own clock, counted from 1970. */
(() => {
  const CFG = window.DEMO_CONFIG, KEY = "banquette-demo", BASE = new URL(".", document.currentScript.src).href;
  window.BANQUETTE_SERVER = "https://YOUR-SERVER";
  const R = Object.fromEntries(CFG.restaurants.map((r) => [r.id, r]));
  const DAYS = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"], ACTIVE = ["booked", "arrived", "seated"];
  const NEXT = { booked: ["arrived", "seated", "no_show", "cancelled"], arrived: ["seated", "booked", "no_show", "cancelled"], seated: ["completed", "arrived"], completed: ["seated"], no_show: ["booked"], cancelled: [] };
  const pad = (n) => String(n).padStart(2, "0"), hhmm = (m) => pad(Math.floor(m / 60) % 24) + ":" + pad(m % 60), mins = (t) => +t.slice(0, 2) * 60 + +t.slice(3);
  const dayNo = (d) => Date.parse(d + "T00:00:00Z") / 86400000, iso = (n) => new Date(n * 86400000).toISOString().slice(0, 10);
  const at = (d, m) => dayNo(d) * 1440 + m;
  const now = (r = CFG.restaurants[0]) => {
    const p = Object.fromEntries(new Intl.DateTimeFormat("en-CA", { timeZone: r.timezone, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }).formatToParts(new Date()).map((x) => [x.type, x.value]));
    return at(`${p.year}-${p.month}-${p.day}`, +p.hour * 60 + +p.minute);
  };
  const today = (r) => iso(Math.floor(now(r) / 1440));
  const weekday = (d) => new Date(d + "T00:00:00Z").getUTCDay();
  const dayName = (d, o) => new Date(d + "T00:00:00Z").toLocaleDateString("en-US", { timeZone: "UTC", ...o });
  const clock = (t) => `${(+t.slice(0, 2) % 12) || 12}${t.slice(2)} ${+t.slice(0, 2) >= 12 ? "PM" : "AM"}`;
  const when = (x) => `${dayName(x.date, { weekday: "long", month: "long", day: "numeric" })} at ${clock(x.time)}`;
  const random = (n, letters) => Array.from(crypto.getRandomValues(new Uint32Array(n)), (v) => letters[v % letters.length]).join("");
  class Problem extends Error { constructor(status, code, message) { super(message); this.status = status; this.code = code; } }
  const stop = (status, code, message) => { throw new Problem(status, code, message); };

  // ---- storage
  let memory = null, db;
  const load = () => { let s = memory; try { s = localStorage.getItem(KEY) || s; } catch {} db = s ? JSON.parse(s) : null; if (!db || db.seeded !== today()) { seed(); save(); } };
  const save = () => { memory = JSON.stringify(db); try { localStorage.setItem(KEY, memory); } catch {} };

  // ---- input
  const clean = (v, n) => (typeof v === "string" ? v.replace(/[\x00-\x09\x0b-\x1f\x7f]/g, " ").trim().slice(0, n) : "");
  const getR = (id) => R[id] || stop(404, "unknown_restaurant", "That restaurant isn’t listed here.");
  const getDate = (d) => (/^\d{4}-\d\d-\d\d$/.test(d || "") && !isNaN(dayNo(d)) && iso(dayNo(d)) === d ? d : stop(400, "invalid_date", "Choose a valid date."));
  const getTime = (t) => (/^([01]\d|2[0-3]):[0-5]\d$/.test(t || "") ? mins(t) : stop(400, "invalid_time", "Choose a valid time."));
  const getParty = (p) => (Number.isInteger(+p) && +p >= 1 && +p <= 50 ? +p : stop(400, "invalid_party", "Choose a party size."));
  const getGuest = (b, staff) => {
    const g = { name: clean(b.name, 80), email: clean(b.email, 200).toLowerCase(), phone: clean(b.phone, 30), notes: clean(b.notes, 500) };
    if (!g.name) stop(400, "name", "Enter a name for the reservation.");
    if ((g.email || !staff) && !/^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$/.test(g.email)) stop(400, "email", "Enter an email address like name@example.com.");
    const digits = g.phone.replace(/\D/g, "").length;
    if ((g.phone || !staff) && (digits < 7 || digits > 15)) stop(400, "phone", "Enter a phone number, including the area code.");
    return g;
  };

  // ---- rules
  const turn = (r, party) => (r.turns.find(([size]) => party <= size) || r.turns[r.turns.length - 1])[1];
  const bookings = (r, date, skip) => {
    const t = now(r), lo = at(date, -720), hi = at(date, 2160);
    return db.reservations.filter((x) => x.restaurant_id === r.id && x.id !== skip && ACTIVE.includes(x.status) && x.start >= lo && x.start <= hi)
      .map((x) => ({ ...x, end: x.status === "seated" && x.end < t + 15 ? t + 15 : x.end }));
  };
  const seatings = (r, list, start, end, party, area) => {
    const taken = new Set(list.filter((x) => x.start < end && start < x.end).flatMap((x) => x.tables));
    return r.seatings.filter((s) => s.min <= party && party <= s.max && !s.ids.some((i) => taken.has(i)) && (!area || s.area === area));
  };
  const day = (r, date, party, skip) => {
    const out = { id: r.id, status: "open", message: "", slots: [] }, shut = (status, message) => ({ ...out, status, message });
    if (party > r.max_party_online) return shut("call", `For parties over ${r.max_party_online}, call ${r.phone}.`);
    const t = dayNo(today(r));
    if (dayNo(date) < t) return shut("past", "That date has passed.");
    if (dayNo(date) > t + r.booking_window_days) return shut("too_far", `Reservations open ${r.booking_window_days} days ahead.`);
    const c = db.closures.find((x) => x.restaurant_id === r.id && x.date === date);
    if (c) return shut("closed", c.reason ? "Closed: " + c.reason : "Closed that day");
    const services = r.services[DAYS[weekday(date)]];
    if (!services.length) return shut("closed", `Closed on ${dayName(date, { weekday: "long" })}s`);
    const list = bookings(r, date, skip), earliest = now(r) + r.min_notice_minutes, length = turn(r, party);
    for (const s of services) for (let m = s.first; m <= s.last; m += r.slot_minutes) {
      const start = at(date, m), covers = list.filter((x) => x.start >= start && x.start < start + r.slot_minutes).reduce((n, x) => n + x.party, 0);
      const areas = start >= earliest && covers + party <= r.max_covers_per_slot ? [...new Set(seatings(r, list, start, start + length, party).map((x) => x.area))] : [];
      out.slots.push({ time: hhmm(m), service: s.name, available: areas.length > 0, areas });
    }
    if (!out.slots.some((s) => s.available)) return at(date, services[services.length - 1].last) < earliest ? shut("past", `Online reservations have finished for today. Call ${r.phone}.`) : { ...out, status: "full", message: "Fully booked" };
    return out;
  };
  const place = (r, date, m, party, { area, staff, skip, tables }) => {
    const start = at(date, m), end = start + turn(r, party);
    if (!staff) {
      const d = day(r, date, party, skip);
      if (!["open", "full"].includes(d.status)) stop(409, d.status, d.message);
      if (!d.slots.find((s) => s.time === hhmm(m))?.available) stop(409, "slot_taken", "That time was just taken. Choose another one.");
    }
    const list = bookings(r, date, skip);
    if (staff && tables) {
      const known = tables.map((id) => r.tables.find((t) => t.id === id) || stop(400, "invalid_table", "Choose a table from the list."));
      const busy = list.filter((x) => x.start < end && start < x.end).flatMap((x) => x.tables).find((t) => tables.includes(t));
      if (busy) stop(409, "table_taken", `Table ${busy} is taken at that time.`);
      const seats = known.reduce((n, t) => n + t.max, 0);
      if (seats < party) stop(409, "too_small", `That table seats ${seats}. Choose a larger one.`);
      return { start, end, ids: [...tables].sort(), area: known[0].area };
    }
    const s = seatings(r, list, start, end, party, area)[0];
    if (!s) staff ? stop(409, "no_table", `No free table fits a party of ${party} at that time.`) : stop(409, "area_taken", `${area} is full at that time. Choose another seating area.`);
    return { start, end, ids: s.ids, area: s.area };
  };

  // ---- emails, kept for the Messages page only
  const mail = (to, subject, body) => { if (to) { db.emails.unshift({ id: ++db.last, recipient: to, subject, body, status: "not_sent", error: "" }); db.emails.length = Math.min(db.emails.length, 100); } };
  const about = (r, x) => `${when(x)}\nParty of ${x.party}, ${x.area}\n${r.address}\n${r.phone}\nConfirmation ${x.code}\n\nChange or cancel:\n${BASE}manage.html#(private link)`;

  const book = (b, staff, source, sample) => {
    const r = getR(b.restaurant), date = getDate(b.date), m = getTime(b.time), party = getParty(b.party), g = getGuest(b, staff);
    const s = place(r, date, m, party, { area: clean(b.area, 60), staff, tables: b.tables });
    if (!staff && db.reservations.some((x) => x.email === g.email && ACTIVE.includes(x.status) && x.start < s.end && x.end > s.start)) stop(409, "duplicate", "There’s already a reservation under this email around that time. Use the link in your confirmation email to change it.");
    const x = { id: ++db.last, token: random(32, "abcdefghijklmnopqrstuvwxyz0123456789"), code: random(7, "ABCDEFGHJKMNPQRSTUVWXYZ23456789"), restaurant_id: r.id, date, time: hhmm(m), start: s.start, end: s.end, party, area: s.area, tables: s.ids, status: staff && b.walk_in ? "seated" : "booked", source, ...g };
    if (sample) x.sample = 1;
    db.reservations.push(x);
    if (!sample && !(staff && b.walk_in)) mail(x.email, `You’re booked at ${r.name}`, `Hi ${x.name},\n\nYour table at ${r.name} is reserved.\n\n${about(r, x)}\n\n${r.policy}`);
    return x;
  };
  const alerts = (r, date) => {
    for (const a of db.alerts.filter((a) => a.restaurant_id === r.id && a.date === date && !a.done)) {
      const times = day(r, date, a.party).slots.filter((s) => s.available && s.time >= a.earliest && s.time <= a.latest).map((s) => clock(s.time));
      if (times.length) { a.done = 1; mail(a.email, `A table opened at ${r.name}`, `Hi ${a.name},\n\nThere’s now a table for ${a.party} at ${r.name} on ${dayName(date, { weekday: "long", month: "long", day: "numeric" })}: ${times.slice(0, 6).join(", ")}.\n\nIt goes to whoever books first.`); }
    }
  };
  const find = (k, v) => db.reservations.find((x) => x[k] === v) || stop(404, "not_found", "We couldn’t find that reservation. Check the link in your email.");
  const guestCanEdit = (x) => {
    if (x.status !== "booked") stop(409, "not_editable", "This reservation can no longer be changed online.");
    if (x.start <= now(R[x.restaurant_id])) stop(409, "not_editable", "This reservation has already started. Call the restaurant instead.");
  };
  const change = (x, b, staff) => {
    const r = R[x.restaurant_id], old = x.date;
    if (!staff) guestCanEdit(x); else if (!ACTIVE.includes(x.status)) stop(409, "not_editable", "Only an active reservation can be changed.");
    const date = getDate(b.date ?? x.date), m = getTime(b.time ?? x.time), party = getParty(b.party ?? x.party), tables = staff ? b.tables : undefined;
    const area = tables || date !== x.date ? "" : x.area; let s;
    try { s = place(r, date, m, party, { area, staff, skip: x.id, tables }); }
    catch (e) { if (!area || !["area_taken", "no_table"].includes(e.code)) throw e; s = place(r, date, m, party, { staff, skip: x.id }); }
    const moved = date !== x.date || hhmm(m) !== x.time || party !== x.party;
    Object.assign(x, { date, time: hhmm(m), party, start: s.start, end: s.end, area: s.area, tables: s.ids });
    if (moved) { mail(x.email, `Your ${r.name} reservation has changed`, `Hi ${x.name},\n\nHere are the new details.\n\n${about(r, x)}`); alerts(r, old); }
    return x;
  };
  const cancel = (x) => { const r = R[x.restaurant_id]; x.status = "cancelled"; mail(x.email, `Your ${r.name} reservation is cancelled`, `Hi ${x.name},\n\nYour reservation for ${when(x)} is cancelled.`); alerts(r, x.date); return x; };
  const setStatus = (x, status) => {
    const r = R[x.restaurant_id], t = now(r);
    if (!NEXT[x.status].includes(status)) stop(409, "bad_status", `This reservation is already marked ${x.status.replace("_", "-")}. Refresh to see the latest.`);
    if (status === "cancelled") return cancel(x);
    if (status !== "booked" && x.start - t > 360) stop(409, "too_early", `This reservation isn’t until ${when(x)}.`);
    if (status === "completed") x.end = Math.min(x.end, Math.max(t, x.start + 1));
    else if (["completed", "no_show"].includes(x.status)) {
      const end = x.start + turn(r, x.party);
      if (bookings(r, x.date, x.id).some((y) => y.start < end && x.start < y.end && y.tables.some((i) => x.tables.includes(i)))) stop(409, "table_taken", "That table has since been given to someone else. Make a new reservation instead.");
      x.end = end;
    }
    x.status = status;
    if (["completed", "no_show"].includes(status)) alerts(r, x.date);
  };

  // ---- sample guests, refreshed each day. Every person here is invented.
  function seed() {
    const mine = db ? db.reservations.filter((x) => !x.sample) : [];
    db = { seeded: today(), last: db?.last || 0, reservations: mine, closures: db?.closures || [], alerts: db?.alerts || [], emails: db?.emails || [] };
    let n = 7; const rnd = () => { n = (n * 1103515245 + 12345) % 2147483648; return n / 2147483648; }, one = (a) => a[Math.floor(rnd() * a.length)];
    const first = "Amara Beatriz Callum Dao Elif Farid Greta Hugo Imani Jonas Keiko Lucia Mateus Nadia Owen Priya Quentin Rosa Samir Tess".split(" "), last = "Abbott Bianchi Castellanos Dlamini Eriksen Fontaine Grady Haddad Ito Jansen Kaur Lindqvist Moreau Novak Okafor Pereira".split(" ");
    const people = Array.from({ length: 60 }, (_, i) => first[i % 20] + " " + one(last)), notes = ["", "", "", "", "Anniversary", "One guest is allergic to shellfish", "High chair, please", "Birthday, bringing a cake", "Would love a quiet table"];
    for (const r of CFG.restaurants) for (let o = -3; o < 8; o++) {
      const date = iso(dayNo(today(r)) + o);
      for (const s of r.services[DAYS[weekday(date)]]) for (let i = 0; i < 15; i++) {
        const peak = s.last > 1080 ? 1155 : s.first + 60, span = rnd() < .5 ? peak - s.first : s.last - peak;
        const spread = rnd() * rnd() * span * (span === s.last - peak ? 1 : -1);
        const m = Math.min(s.last, Math.max(s.first, s.first + Math.round((peak + spread - s.first) / r.slot_minutes) * r.slot_minutes)), name = one(people);
        try { book({ restaurant: r.id, date, time: hhmm(m), party: one([2, 2, 2, 2, 3, 4, 4, 5, 6]), name, email: name.toLowerCase().replace(" ", ".") + "@example.com", phone: "(555) 010-" + (1000 + Math.floor(rnd() * 8999)), notes: one(notes) }, true, "web", true); } catch (e) { if (!(e instanceof Problem)) throw e; }
      }
    }
    for (const x of db.reservations) {
      const t = now(R[x.restaurant_id]); if (!ACTIVE.includes(x.status)) continue;
      if (x.end < t) x.status = x.sample && x.id % 17 === 0 ? "no_show" : "completed"; else if (x.sample && x.start < t - 10) x.status = "seated"; else if (x.sample && x.start < t + 5) x.status = "arrived";
    }
  }

  // ---- answers, in the same shape as the real server
  const pub = (r) => { const all = Object.values(r.services).flat(); return { id: r.id, name: r.name, description: r.description, address: r.address, phone: r.phone, color: r.color, policy: r.policy, max_party: r.max_party_online, slot_minutes: r.slot_minutes, today: today(r), window_days: r.booking_window_days, first: hhmm(Math.min(...all.map((s) => s.first))), last: hhmm(Math.max(...all.map((s) => s.last))) }; };
  const view = (x) => { const { token, code, date, time, party, area, status, name, notes } = x; return { token, code, date, time, party, area, status, name, notes, restaurant: pub(R[x.restaurant_id]), editable: status === "booked" && x.start > now(R[x.restaurant_id]), manage_url: `${BASE}manage.html#${token}` }; };
  const closures = () => db.closures.filter((c) => dayNo(c.date) >= dayNo(today()) - 1).sort((a, b) => (a.date < b.date ? -1 : 1)).map((c) => ({ ...c, booked: db.reservations.filter((x) => x.restaurant_id === c.restaurant_id && x.date === c.date && x.status === "booked").length }));
  const staffDay = (id, date) => {
    const r = getR(id), zero = at(getDate(date), 0), c = db.closures.find((x) => x.restaurant_id === id && x.date === date);
    const rows = db.reservations.filter((x) => x.restaurant_id === id && x.date === date).sort((a, b) => a.start - b.start || a.id - b.id).map(({ token, ...x }) => {
      const visits = {}; if (x.email) for (const y of db.reservations) if (y.email === x.email && y.status === "completed" && y.id !== x.id) visits[y.restaurant_id] = (visits[y.restaurant_id] || 0) + 1;
      return { ...x, start: x.start - zero, end: x.end - zero, next: NEXT[x.status], visits };
    });
    return { restaurant: id, date, today: today(r), now: now(r) - zero, reservations: rows, waiting: db.alerts.filter((a) => a.restaurant_id === id && a.date === date && !a.done).length, tables: r.tables, combinations: r.combinations || [], services: r.services[DAYS[weekday(date)]], closure: c ? c.reason : null, closed: !!c };
  };
  function answer(method, path, q, b) {
    let m; const is = (verb, re) => method === verb && (m = path.match(re));
    if (is("GET", /^\/api\/config$/)) return { group: CFG.group.name, restaurants: CFG.restaurants.map(pub), sign_in: ["google", "apple"] };
    if (is("GET", /^\/api\/availability$/)) { const d = getDate(q.get("date")), p = getParty(q.get("party")); return { date: d, party: p, restaurants: (q.get("restaurant") ? [getR(q.get("restaurant"))] : CFG.restaurants).map((r) => day(r, d, p)) }; }
    if (is("POST", /^\/api\/reservations$/)) return view(book(b, false, "web"));
    if (is("GET", /^\/api\/reservations\/(\w{20,})$/)) return view(find("token", m[1]));
    if (is("GET", /^\/api\/reservations\/(\w{20,})\/options$/)) { const x = find("token", m[1]); return day(R[x.restaurant_id], getDate(q.get("date")), getParty(q.get("party")), x.id); }
    if (is("POST", /^\/api\/reservations\/(\w{20,})\/change$/)) return view(change(find("token", m[1]), b, false));
    if (is("POST", /^\/api\/reservations\/(\w{20,})\/cancel$/)) { const x = find("token", m[1]); guestCanEdit(x); return view(cancel(x)); }
    if (is("POST", /^\/api\/alerts$/)) {
      const r = getR(b.restaurant), date = getDate(b.date), party = getParty(b.party), g = getGuest({ ...b, phone: "" }, true); if (!g.email) stop(400, "email", "Enter an email address like name@example.com.");
      if (getTime(b.earliest) > getTime(b.latest)) stop(400, "invalid_time", "The latest time must be after the earliest.");
      db.alerts = db.alerts.filter((a) => !(a.restaurant_id === r.id && a.date === date && a.email === g.email)); db.alerts.push({ restaurant_id: r.id, date, party, earliest: b.earliest, latest: b.latest, name: g.name, email: g.email }); return { ok: true };
    }
    if (/^\/staff\/api\/log(in|out)$/.test(path)) return { ok: true };
    if (is("GET", /^\/staff\/api\/day$/)) return staffDay(q.get("restaurant"), q.get("date"));
    if (is("POST", /^\/staff\/api\/reservations$/)) { const x = book(b, true, b.walk_in ? "walk-in" : "staff"); return { id: x.id, code: x.code }; }
    if (is("POST", /^\/staff\/api\/reservations\/(\d+)\/change$/)) { change(find("id", +m[1]), b, true); return { ok: true }; }
    if (is("POST", /^\/staff\/api\/reservations\/(\d+)\/status$/)) { setStatus(find("id", +m[1]), b.status); return { ok: true }; }
    if (is("GET", /^\/staff\/api\/closures$/)) return closures();
    if (is("POST", /^\/staff\/api\/closures(\/remove)?$/)) { const r = getR(b.restaurant), d = getDate(b.date); db.closures = db.closures.filter((c) => !(c.restaurant_id === r.id && c.date === d)); if (m[1]) alerts(r, d); else db.closures.push({ restaurant_id: r.id, date: d, reason: clean(b.reason, 80) }); return closures(); }
    if (is("GET", /^\/staff\/api\/messages$/)) return { sending: false, messages: db.emails };
    stop(404, "not_found", "There’s nothing at this address.");
  }

  const realFetch = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = new URL(typeof input === "string" ? input : input.url, location.href);
    if (!/^\/(staff\/)?api\//.test(url.pathname)) return realFetch(input, init);
    let status = 200, out;
    try { load(); out = answer(init.method || "GET", url.pathname, url.searchParams, init.body ? JSON.parse(init.body) : {}); save(); }
    catch (e) { if (!(e instanceof Problem)) throw e; status = e.status; out = { error: e.code, message: e.message }; }
    return new Response(JSON.stringify(out), { status, headers: { "Content-Type": "application/json" } });
  };

  // Google and Apple are never contacted here: the buttons fill in an invented guest and say so.
  window.BANQUETTE_SIGN_IN = async (provider) => ({ name: "Sample Guest", email: `${provider}.guest@example.com`,
    note: `Demo: this didn’t sign you in to ${provider === "google" ? "Google" : "Apple"}. It filled in a made-up guest to show how it works.` });

  // ---- links that the real server would answer
  const download = (name, type, text) => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([text], { type })); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); };
  document.addEventListener("click", (e) => {
    const a = e.composedPath().find((n) => n.tagName === "A" && n.href); if (!a || a.protocol === "blob:") return;
    const url = new URL(a.href), ics = url.pathname.match(/^\/api\/reservations\/(\w+)\/calendar\.ics$/);
    if (url.origin !== location.origin) return;
    if (url.pathname === "/book") a.href = BASE + "book.html" + url.search;
    else if (ics) {
      e.preventDefault(); load(); const x = find("token", ics[1]), r = R[x.restaurant_id], stamp = (m) => iso(Math.floor(m / 1440)).replace(/-/g, "") + "T" + hhmm(m % 1440).replace(":", "") + "00", esc = (s) => s.replace(/[\;,]/g, "\\$&");
      download("demo-reservation.ics", "text/calendar", ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Banquette//Demo//EN", "BEGIN:VEVENT", `UID:${x.code}@banquette-demo`, `DTSTAMP:${stamp(now(r))}`, `DTSTART:${stamp(x.start)}`, `DTEND:${stamp(x.end)}`, "SUMMARY:" + esc(`DEMO, not a real reservation: ${r.name}`), "END:VEVENT", "END:VCALENDAR", ""].join("\r\n"));
    } else if (url.pathname === "/staff/api/export.csv") {
      e.preventDefault(); load(); const cols = ["code", "date", "time", "party", "area", "status", "source", "name", "email", "phone", "notes"], cell = (v) => `"${String(v).replace(/^[=+\-@]/, "'$&").replace(/"/g, '""')}"`;
      download("demo-reservations.csv", "text/csv", "﻿" + [cols.join(","), ...db.reservations.filter((x) => x.restaurant_id === url.searchParams.get("restaurant")).map((x) => cols.map((c) => cell(x[c])).join(","))].join("\r\n"));
    }
  }, true);
  document.getElementById("demo-reset").addEventListener("click", () => { memory = null; try { localStorage.removeItem(KEY); } catch {} location.href = BASE; });
})();
