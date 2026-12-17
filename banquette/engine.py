"""Reservation rules: what is free, and who gets which table."""
import re
import secrets
import time as clock
from datetime import date as Date, datetime, timedelta

from . import mail
from .config import DAYS, to_hhmm, to_min

ACTIVE = ("booked", "arrived", "seated")
NEXT = {
    "booked": ("arrived", "seated", "no_show", "cancelled"),
    "arrived": ("seated", "booked", "no_show", "cancelled"),
    "seated": ("completed", "arrived"),
    "completed": ("seated",),
    "no_show": ("booked",),
    "cancelled": (),
}
CODE_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


class Problem(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def clean(value, limit, multiline=False):
    if value is None:
        return ""
    if not isinstance(value, str):
        raise Problem(400, "invalid", "That request wasn’t understood.")
    value = re.sub(r"[\x00-\x09\x0b-\x1f\x7f]" if multiline else r"[\x00-\x1f\x7f]", " ", value)
    return value.strip()[:limit]


def parse_date(value):
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value or ""):
            raise ValueError
        return Date.fromisoformat(value)
    except (ValueError, TypeError):
        raise Problem(400, "invalid_date", "Choose a valid date.")


def parse_time(value):
    try:
        return to_min(value)
    except ValueError:
        raise Problem(400, "invalid_time", "Choose a valid time.")


def parse_party(value):
    try:
        if isinstance(value, (bool, float)):
            raise ValueError
        n = int(value)
    except (ValueError, TypeError):
        raise Problem(400, "invalid_party", "Choose a party size.")
    if not 1 <= n <= 50:
        raise Problem(400, "invalid_party", "Choose a party size.")
    return n


def parse_guest(data, staff=False):
    name = clean(data.get("name"), 80)
    email = clean(data.get("email"), 200).lower()
    phone = clean(data.get("phone"), 30)
    if not name:
        raise Problem(400, "name", "Enter a name for the reservation.")
    if (email or not staff) and not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", email):
        raise Problem(400, "email", "Enter an email address like name@example.com.")
    digits = re.sub(r"\D", "", phone)
    if (phone or not staff) and not 7 <= len(digits) <= 15:
        raise Problem(400, "phone", "Enter a phone number, including the area code.")
    return {"name": name, "email": email, "phone": phone,
            "notes": clean(data.get("notes"), 500, multiline=True)}


class Engine:
    def __init__(self, cfg, db, public_url, now=None):
        self.cfg, self.db, self.public_url = cfg, db, public_url.rstrip("/")
        self.now = now or (lambda: int(clock.time()))

    # ---- lookups -------------------------------------------------------------

    def restaurant(self, rid):
        r = self.cfg["by_id"].get(rid) if isinstance(rid, str) else None
        if not r:
            raise Problem(404, "unknown_restaurant", "That restaurant isn’t listed here.")
        return r

    def today(self, r):
        return datetime.fromtimestamp(self.now(), r["tz"]).date()

    @staticmethod
    def epoch(r, day, minutes):
        wall = datetime(day.year, day.month, day.day) + timedelta(minutes=minutes)
        return int(wall.replace(tzinfo=r["tz"]).timestamp())

    @staticmethod
    def turn(r, party):
        for size, minutes in r["turns"]:
            if party <= size:
                return minutes
        return r["turns"][-1][1]

    def _bookings(self, c, r, day, exclude=None):
        """Active reservations around this day as (start, end, party, tables)."""
        lo, hi = self.epoch(r, day, -720), self.epoch(r, day, 2160)
        now, found = self.now(), {}
        rows = c.execute(
            "SELECT r.id, r.start_at, r.end_at, r.party, r.status, t.table_id FROM reservations r "
            "JOIN reservation_tables t ON t.reservation_id = r.id "
            "WHERE r.restaurant_id=? AND r.start_at BETWEEN ? AND ? "
            "AND r.status IN ('booked','arrived','seated')", (r["id"], lo, hi))
        for row in rows:
            if row["id"] == exclude:
                continue
            end = row["end_at"]
            if row["status"] == "seated" and end < now + 900:
                end = now + 900  # still sitting there, so the table isn't free yet
            found.setdefault(row["id"], (row["start_at"], end, row["party"], set()))[3].add(row["table_id"])
        return list(found.values())

    @staticmethod
    def _seatings(r, bookings, start, end, party, area=None):
        taken = set()
        for s, e, _, tables in bookings:
            if s < end and start < e:
                taken |= tables
        return [x for x in r["seatings"] if x["min"] <= party <= x["max"]
                and not taken.intersection(x["ids"]) and (not area or x["area"] == area)]

    def _paced_out(self, r, bookings, start, party):
        step = r["slot_minutes"] * 60
        covers = sum(p for s, _, p, _ in bookings if start <= s < start + step)
        return covers + party > r["max_covers_per_slot"]

    # ---- availability ----------------------------------------------------------

    def day(self, c, r, day, party, exclude=None):
        """Every slot on one day for one party size, and why there are none if there are none."""
        out = {"id": r["id"], "status": "open", "message": "", "slots": []}

        def shut(status, message):
            out.update(status=status, message=message)
            return out

        if party > r["max_party_online"]:
            return shut("call", "For parties over %d, call %s." % (r["max_party_online"], r["phone"]))
        today = self.today(r)
        if day < today:
            return shut("past", "That date has passed.")
        if day > today + timedelta(days=r["booking_window_days"]):
            return shut("too_far", "Reservations open %d days ahead." % r["booking_window_days"])
        closure = c.execute("SELECT reason FROM closures WHERE restaurant_id=? AND date=?",
                            (r["id"], day.isoformat())).fetchone()
        if closure:
            return shut("closed", "Closed: %s" % closure["reason"] if closure["reason"] else "Closed that day")
        services = r["services"][DAYS[day.weekday()]]
        if not services:
            return shut("closed", "Closed on %ss" % day.strftime("%A"))

        bookings = self._bookings(c, r, day, exclude)
        earliest = self.now() + r["min_notice_minutes"] * 60
        length = self.turn(r, party) * 60
        for service in services:
            for m in range(service["first"], service["last"] + 1, r["slot_minutes"]):
                start, areas = self.epoch(r, day, m), []
                if start >= earliest and not self._paced_out(r, bookings, start, party):
                    for s in self._seatings(r, bookings, start, start + length, party):
                        if s["area"] not in areas:
                            areas.append(s["area"])
                out["slots"].append({"time": to_hhmm(m), "service": service["name"],
                                     "available": bool(areas), "areas": areas})
        if not any(s["available"] for s in out["slots"]):
            if self.epoch(r, day, services[-1]["last"]) < earliest:
                return shut("past", "Online reservations have finished for today. Call %s." % r["phone"])
            return shut("full", "Fully booked")
        return out

    def availability(self, date, party, rid=None):
        day, party = parse_date(date), parse_party(party)
        chosen = [self.restaurant(rid)] if rid else self.cfg["restaurants"]
        with self.db.read() as c:
            return {"date": date, "party": party,
                    "restaurants": [self.day(c, r, day, party) for r in chosen]}

    # ---- booking -----------------------------------------------------------------

    def _place(self, c, r, day, minutes, party, area=None, staff=False, exclude=None, tables=None):
        """Picks a table inside an open write transaction. Returns (start, end, seating)."""
        time, start = to_hhmm(minutes), self.epoch(r, day, minutes)
        if staff:
            end = start + self.turn(r, party) * 60
            options = self._seatings_for_staff(c, r, day, start, end, party, area, exclude, tables)
        else:
            info = self.day(c, r, day, party, exclude)
            if info["status"] not in ("open", "full"):
                raise Problem(409, info["status"], info["message"])
            slot = next((s for s in info["slots"] if s["time"] == time), None)
            if not slot or not slot["available"]:
                raise Problem(409, "slot_taken", "That time was just taken. Choose another one.")
            end = start + self.turn(r, party) * 60
            options = self._seatings(r, self._bookings(c, r, day, exclude), start, end, party, area)
            if not options:
                raise Problem(409, "area_taken", "%s is full at that time. Choose another seating area." % area)
        return start, end, options[0]

    def _seatings_for_staff(self, c, r, day, start, end, party, area, exclude, tables):
        bookings = self._bookings(c, r, day, exclude)
        if tables:
            if not isinstance(tables, list) or not all(isinstance(t, str) and t in r["table_by_id"] for t in tables):
                raise Problem(400, "invalid_table", "Choose a table from the list.")
            busy = [t for s, e, _, ts in bookings if s < end and start < e for t in ts if t in tables]
            if busy:
                raise Problem(409, "table_taken", "Table %s is taken at that time." % busy[0])
            seats = sum(r["table_by_id"][t]["max"] for t in tables)
            if seats < party:
                raise Problem(409, "too_small", "That table seats %d. Choose a larger one." % seats)
            return [{"ids": sorted(set(tables)), "area": r["table_by_id"][tables[0]]["area"]}]
        options = self._seatings(r, bookings, start, end, party, area)
        if not options:
            raise Problem(409, "no_table", "No free table fits a party of %d at that time." % party)
        return options

    def book(self, data, staff=False, source=None, quiet=False):
        r = self.restaurant(data.get("restaurant"))
        day, minutes, party = parse_date(data.get("date")), parse_time(data.get("time")), parse_party(data.get("party"))
        guest = parse_guest(data, staff)
        area = clean(data.get("area"), 60) or None
        now = self.now()
        with self.db.write() as c:
            start, end, seat = self._place(c, r, day, minutes, party, area, staff, tables=data.get("tables"))
            if not staff and c.execute(
                    "SELECT 1 FROM reservations WHERE email=? AND status IN ('booked','arrived','seated') "
                    "AND start_at<? AND end_at>?", (guest["email"], end, start)).fetchone():
                raise Problem(409, "duplicate", "There’s already a reservation under this email around that time. "
                              "Use the link in your confirmation email to change it.")
            token, code = secrets.token_urlsafe(24), "".join(secrets.choice(CODE_LETTERS) for _ in range(7))
            rid = c.execute(
                "INSERT INTO reservations (token,code,restaurant_id,date,time,start_at,end_at,party,area,source,"
                "name,email,phone,notes,created_at,status) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (token, code, r["id"], day.isoformat(), to_hhmm(minutes), start, end, party, seat["area"],
                 source or ("staff" if staff else "web"), guest["name"], guest["email"], guest["phone"],
                 guest["notes"], now, "seated" if staff and data.get("walk_in") else "booked")).lastrowid
            self._set_tables(c, rid, seat["ids"])
            row = self._row(c, "id", rid)
            if not quiet and not (staff and data.get("walk_in")):
                mail.confirmed(c, self, r, row)
        return row

    @staticmethod
    def _set_tables(c, rid, ids):
        c.execute("DELETE FROM reservation_tables WHERE reservation_id=?", (rid,))
        c.executemany("INSERT INTO reservation_tables VALUES (?,?)", [(rid, t) for t in ids])

    @staticmethod
    def _row(c, column, value):
        row = c.execute("SELECT * FROM reservations WHERE %s=?" % column, (value,)).fetchone()
        if not row:
            raise Problem(404, "not_found", "We couldn’t find that reservation. Check the link in your email.")
        return dict(row)

    def find(self, token):
        with self.db.read() as c:
            return self._row(c, "token", token)

    def last_name_used(self, email):
        """The name a guest booked under before. Only for someone who has proved the email is theirs."""
        with self.db.read() as c:
            row = c.execute("SELECT name FROM reservations WHERE email=? ORDER BY id DESC LIMIT 1", (email.lower(),)).fetchone()
        return row["name"] if row else ""

    def options(self, token, date, party):
        """Availability for changing a reservation, ignoring the table it already holds."""
        day, party = parse_date(date), parse_party(party)
        with self.db.read() as c:
            row = self._row(c, "token", token)
            return self.day(c, self.restaurant(row["restaurant_id"]), day, party, row["id"])

    def _guest_can_edit(self, row):
        if row["status"] != "booked":
            raise Problem(409, "not_editable", "This reservation can no longer be changed online.")
        if row["start_at"] <= self.now():
            raise Problem(409, "not_editable", "This reservation has already started. Call the restaurant instead.")

    def change(self, column, value, data, staff=False):
        with self.db.write() as c:
            row = self._row(c, column, value)
            r = self.restaurant(row["restaurant_id"])
            if not staff:
                self._guest_can_edit(row)
            elif row["status"] not in ACTIVE:
                raise Problem(409, "not_editable", "Only an active reservation can be changed.")
            day = parse_date(data.get("date", row["date"]))
            minutes = parse_time(data.get("time", row["time"]))
            party = parse_party(data.get("party", row["party"]))
            tables = data.get("tables") if staff else None
            same_place = None if day.isoformat() != row["date"] else row["area"]
            try:
                start, end, seat = self._place(c, r, day, minutes, party, None if tables else same_place,
                                               staff, row["id"], tables)
            except Problem as p:
                if p.code not in ("area_taken", "no_table") or not same_place:
                    raise
                start, end, seat = self._place(c, r, day, minutes, party, None, staff, row["id"])
            moved = (day.isoformat(), to_hhmm(minutes), party) != (row["date"], row["time"], row["party"])
            c.execute("UPDATE reservations SET date=?, time=?, start_at=?, end_at=?, party=?, area=?, "
                      "reminded_at=CASE WHEN ? THEN NULL ELSE reminded_at END WHERE id=?",
                      (day.isoformat(), to_hhmm(minutes), start, end, party, seat["area"], moved, row["id"]))
            self._set_tables(c, row["id"], seat["ids"])
            new = self._row(c, "id", row["id"])
            if moved:
                mail.changed(c, self, r, new)
        if moved:
            self.send_alerts(r, parse_date(row["date"]))
        return new

    def cancel(self, token):
        with self.db.write() as c:
            row = self._row(c, "token", token)
            self._guest_can_edit(row)
            row = self._cancel(c, row)
        self.send_alerts(self.restaurant(row["restaurant_id"]), parse_date(row["date"]))
        return row

    def _cancel(self, c, row):
        c.execute("UPDATE reservations SET status='cancelled' WHERE id=?", (row["id"],))
        mail.cancelled(c, self, self.restaurant(row["restaurant_id"]), row)
        return dict(row, status="cancelled")

    def set_status(self, rid, status):
        now = self.now()
        with self.db.write() as c:
            row = self._row(c, "id", rid)
            r = self.restaurant(row["restaurant_id"])
            if status not in NEXT[row["status"]]:
                raise Problem(409, "bad_status", "This reservation is already marked %s. Refresh to see the latest."
                              % row["status"].replace("_", "-"))
            if status == "cancelled":
                self._cancel(c, row)
            else:
                if status != "booked" and row["start_at"] - now > 6 * 3600:
                    raise Problem(409, "too_early", "This reservation isn’t until %s." % mail.when(row))
                end = row["end_at"]
                if status == "completed":
                    end = min(end, max(now, row["start_at"] + 60))
                elif row["status"] in ("completed", "no_show"):  # undoing: the table must still be free
                    day = parse_date(row["date"])
                    end = row["start_at"] + self.turn(r, row["party"]) * 60
                    held = {t["table_id"] for t in c.execute(
                        "SELECT table_id FROM reservation_tables WHERE reservation_id=?", (rid,))}
                    for s, e, _, tables in self._bookings(c, r, day, rid):
                        if s < end and row["start_at"] < e and tables & held:
                            raise Problem(409, "table_taken", "That table has since been given to someone else. "
                                          "Make a new reservation instead.")
                c.execute("UPDATE reservations SET status=?, end_at=? WHERE id=?", (status, end, rid))
        if status in ("cancelled", "completed", "no_show"):
            self.send_alerts(r, parse_date(row["date"]))

    # ---- table alerts -----------------------------------------------------------

    def add_alert(self, data):
        r = self.restaurant(data.get("restaurant"))
        day, party = parse_date(data.get("date")), parse_party(data.get("party"))
        guest = parse_guest(dict(data, phone=""), staff=True)
        if not guest["email"]:
            raise Problem(400, "email", "Enter an email address like name@example.com.")
        lo, hi = parse_time(data.get("earliest")), parse_time(data.get("latest"))
        if lo > hi:
            raise Problem(400, "invalid_time", "The latest time must be after the earliest.")
        with self.db.write() as c:
            info = self.day(c, r, day, party)
            if info["status"] not in ("open", "full"):
                raise Problem(409, info["status"], info["message"])
            c.execute("INSERT INTO alerts (restaurant_id,date,party,earliest,latest,name,email,created_at) "
                      "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT (restaurant_id,date,email) DO UPDATE SET "
                      "party=excluded.party, earliest=excluded.earliest, latest=excluded.latest, notified_at=NULL",
                      (r["id"], day.isoformat(), party, to_hhmm(lo), to_hhmm(hi), guest["name"], guest["email"],
                       self.now()))

    def send_alerts(self, r, day):
        """Emails everyone waiting for this day whose party now fits in their time range."""
        with self.db.write() as c:
            waiting = c.execute("SELECT * FROM alerts WHERE restaurant_id=? AND date=? AND notified_at IS NULL "
                                "ORDER BY created_at", (r["id"], day.isoformat())).fetchall()
            by_party = {}
            for a in waiting:
                if a["party"] not in by_party:
                    by_party[a["party"]] = [s["time"] for s in self.day(c, r, day, a["party"])["slots"] if s["available"]]
                times = [t for t in by_party[a["party"]] if a["earliest"] <= t <= a["latest"]]
                if times:
                    mail.table_open(c, self, r, a, times)
                    c.execute("UPDATE alerts SET notified_at=? WHERE id=?", (self.now(), a["id"]))

    def send_reminders(self):
        now = self.now()
        with self.db.write() as c:
            rows = c.execute("SELECT * FROM reservations WHERE status='booked' AND reminded_at IS NULL AND email<>'' "
                             "AND start_at BETWEEN ? AND ? AND created_at < start_at - 86400",
                             (now + 3600, now + 86400)).fetchall()
            for row in rows:
                if row["restaurant_id"] in self.cfg["by_id"]:
                    mail.reminder(c, self, self.restaurant(row["restaurant_id"]), dict(row))
                c.execute("UPDATE reservations SET reminded_at=? WHERE id=?", (now, row["id"]))

    # ---- staff --------------------------------------------------------------------

    def staff_day(self, rid, date):
        r, day = self.restaurant(rid), parse_date(date)
        midnight = self.epoch(r, day, 0)
        with self.db.read() as c:
            rows = [dict(x) for x in c.execute(
                "SELECT * FROM reservations WHERE restaurant_id=? AND date=? ORDER BY start_at, id", (rid, date))]
            closure = c.execute("SELECT reason FROM closures WHERE restaurant_id=? AND date=?", (rid, date)).fetchone()
            waiting = c.execute("SELECT COUNT(*) FROM alerts WHERE restaurant_id=? AND date=? AND notified_at IS NULL",
                                (rid, date)).fetchone()[0]
            for x in rows:
                x.pop("token")
                x["tables"] = [t[0] for t in c.execute(
                    "SELECT table_id FROM reservation_tables WHERE reservation_id=? ORDER BY table_id", (x["id"],))]
                x["start"] = (x["start_at"] - midnight) // 60
                x["end"] = (x["end_at"] - midnight) // 60
                x["next"] = NEXT[x["status"]]
                x["visits"] = {}
                if x["email"]:
                    x["visits"] = {v[0]: v[1] for v in c.execute(
                        "SELECT restaurant_id, COUNT(*) FROM reservations WHERE email=? AND status='completed' "
                        "AND id<>? GROUP BY restaurant_id", (x["email"], x["id"]))}
        now = datetime.fromtimestamp(self.now(), r["tz"])
        return {"restaurant": rid, "date": date, "today": now.date().isoformat(),
                "now": (self.now() - midnight) // 60, "reservations": rows, "waiting": waiting,
                "tables": r["tables"], "combinations": r.get("combinations", []), "services": r["services"][DAYS[day.weekday()]],
                "closure": closure["reason"] if closure else None, "closed": closure is not None}

    def closures(self):
        with self.db.read() as c:
            return [dict(x) for x in c.execute(
                "SELECT c.*, (SELECT COUNT(*) FROM reservations r WHERE r.restaurant_id=c.restaurant_id "
                "AND r.date=c.date AND r.status='booked') AS booked FROM closures c WHERE date>=? ORDER BY date",
                ((Date.today() - timedelta(days=1)).isoformat(),))]

    def set_closure(self, data, closed):
        r, day = self.restaurant(data.get("restaurant")), parse_date(data.get("date"))
        with self.db.write() as c:
            if closed:
                c.execute("INSERT OR REPLACE INTO closures VALUES (?,?,?)",
                          (r["id"], day.isoformat(), clean(data.get("reason"), 80)))
            else:
                c.execute("DELETE FROM closures WHERE restaurant_id=? AND date=?", (r["id"], day.isoformat()))
        if not closed:
            self.send_alerts(r, day)
