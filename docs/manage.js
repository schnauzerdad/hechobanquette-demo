// The private token sits after the # so it never reaches server logs or other sites.
const main = document.getElementById("main"), token = location.hash.slice(1);
const h = (tag, props, ...kids) => {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v); else if (k === "value") el.value = v; else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...kids.flat(Infinity).filter((k) => k != null && k !== false)); return el;
};
const time = (t) => ((+t.slice(0, 2) % 12) || 12) + t.slice(2) + (+t.slice(0, 2) >= 12 ? " PM" : " AM");
const longDate = (d) => new Date(d + "T12:00:00Z").toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric", timeZone: "UTC" });
const people = (n) => (n === 1 ? "1 person" : n + " people");
async function api(path, body) {
  let res, data;
  try { res = await fetch("/api/reservations/" + token + path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {}); data = await res.json(); }
  catch { throw new Error("We can’t reach the reservation system. Check your connection and try again."); }
  if (!res.ok) throw new Error(data.message);
  return data;
}
function view(b, notice) {
  const r = b.restaurant, err = h("p", { class: "error", role: "alert" });
  const titles = { booked: `Your table at ${r.name}`, cancelled: "This reservation is cancelled" };
  const confirm = h("dialog", { "aria-label": "Cancel reservation" }, h("h2", null, "Cancel this reservation?"), h("p", null, `${r.name}, ${longDate(b.date)} at ${time(b.time)}. Your table will be offered to other guests.`),
    h("div", { class: "actions" }, h("button", { class: "danger", onclick: async () => { confirm.close(); try { view(await api("/cancel", {})); } catch (e) { err.textContent = e.message; } } }, "Cancel reservation"), h("button", { onclick: () => confirm.close() }, "Keep it")));
  main.replaceChildren(h("h1", null, titles[b.status] || `Your visit to ${r.name}`),
    h("p", { class: "ok", role: "status" }, notice || ""),
    h("p", { class: "big" }, `${longDate(b.date)} at ${time(b.time)}`, h("br"), `${people(b.party)}, ${b.area}`),
    h("p", null, r.address, h("br"), h("a", { href: "tel:" + r.phone.replace(/[^\d+]/g, "") }, r.phone), h("br"), `Confirmation ${b.code}`),
    b.editable ? h("div", { class: "actions" }, h("button", { class: "primary", onclick: () => edit(b) }, "Change reservation"), h("a", { class: "button", href: `/api/reservations/${token}/calendar.ics` }, "Add to calendar"), h("button", { onclick: () => confirm.showModal() }, "Cancel reservation"))
      : h("div", { class: "actions" }, h("a", { class: "button", href: "/book?restaurant=" + r.id }, "Book another table")), err, confirm);
}
function edit(b) {
  const r = b.restaurant, out = h("div", { "aria-live": "polite" }), q = { date: b.date, party: b.party };
  let n = 0;
  const load = async () => {
    const mine = ++n; out.replaceChildren(h("p", null, "Checking tables…"));
    try {
      const d = await api(`/options?date=${q.date}&party=${q.party}`); if (mine !== n) return;
      const open = d.slots.filter((s) => s.available);
      out.replaceChildren(open.length ? h("div", { class: "times" }, open.map((s) => {
        const same = s.time === b.time && q.date === b.date && q.party === b.party;
        return h("button", { disabled: same, class: "primary", onclick: async (e) => {
          e.target.disabled = true;
          try { view(await api("/change", { date: q.date, time: s.time, party: q.party }), "Your reservation is changed."); }
          catch (x) { await load(); out.prepend(h("p", { class: "error", role: "alert" }, x.message)); }
        } }, time(s.time));
      })) : h("p", null, d.message));
    } catch (e) { if (mine === n) out.replaceChildren(h("p", { class: "error" }, e.message)); }
  };
  const end = new Date(r.today + "T12:00:00Z"); end.setUTCDate(end.getUTCDate() + r.window_days);
  const party = h("select", { onchange: (e) => { q.party = +e.target.value; load(); } }, Array.from({ length: Math.max(r.max_party, b.party) }, (_, i) => h("option", { value: i + 1 }, people(i + 1))));
  party.value = b.party;
  main.replaceChildren(h("h1", null, "Change your reservation"), h("p", null, `You have ${longDate(b.date)} at ${time(b.time)} for ${people(b.party)}. It stays yours until you choose a new time.`),
    h("div", { class: "fields" }, h("label", null, "Party", party), h("label", null, "Date", h("input", { type: "date", min: r.today, max: end.toISOString().slice(0, 10), value: b.date, onchange: (e) => { if (e.target.value) { q.date = e.target.value; load(); } } }))),
    out, h("div", { class: "actions" }, h("button", { onclick: () => view(b) }, "Keep my current time")));
  load();
}
(async () => {
  try { view(await api("")); } catch (e) {
    main.replaceChildren(h("h1", null, "We can’t show this reservation"), h("p", null, token ? e.message : "Open the link in your confirmation email to see your reservation."), h("div", { class: "actions" }, h("a", { class: "button", href: "/book" }, "Book a table")));
  }
})();
