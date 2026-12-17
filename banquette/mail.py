"""Guest emails. Messages are written to the database in the same transaction as the booking,
then sent by a background worker. Without SMTP settings they are kept as 'not_sent'."""
import smtplib
import ssl
import threading
import traceback
from datetime import datetime, timezone
from email.message import EmailMessage
from urllib.parse import urlencode

smtp_ready = False  # set by Worker


def when(row):
    d = datetime.fromisoformat("%sT%s" % (row["date"], row["time"]))
    return d.strftime("%A, %B ") + "%d at %s" % (d.day, clock12(row["time"]))


def clock12(hhmm):
    h, m = int(hhmm[:2]), hhmm[3:]
    return "%d:%s %s" % (h % 12 or 12, m, "PM" if h >= 12 else "AM")


def _queue(c, engine, to, subject, body):
    if to:
        c.execute("INSERT INTO emails (recipient,subject,body,status,created_at) VALUES (?,?,?,?,?)",
                  (to, subject, body, "queued" if smtp_ready else "not_sent", engine.now()))


def _details(engine, r, row):
    return ("%s\nParty of %d, %s\n%s\n%s\nConfirmation %s\n\nChange or cancel:\n%s/manage#%s\n" %
            (when(row), row["party"], row["area"], r["address"], r["phone"], row["code"],
             engine.public_url, row["token"]))


def confirmed(c, e, r, row):
    _queue(c, e, row["email"], "You’re booked at %s" % r["name"],
           "Hi %s,\n\nYour table at %s is reserved.\n\n%s\n%s\n" % (row["name"], r["name"], _details(e, r, row), r["policy"]))


def changed(c, e, r, row):
    _queue(c, e, row["email"], "Your %s reservation has changed" % r["name"],
           "Hi %s,\n\nHere are the new details.\n\n%s" % (row["name"], _details(e, r, row)))


def reminder(c, e, r, row):
    _queue(c, e, row["email"], "Your table at %s is coming up" % r["name"],
           "Hi %s,\n\nA reminder of your reservation.\n\n%s" % (row["name"], _details(e, r, row)))


def cancelled(c, e, r, row):
    _queue(c, e, row["email"], "Your %s reservation is cancelled" % r["name"],
           "Hi %s,\n\nYour reservation for %s is cancelled.\n\nBook another time:\n%s/book\n" %
           (row["name"], when(row), e.public_url))


def table_open(c, e, r, alert, times):
    link = "%s/book?%s" % (e.public_url, urlencode({"restaurant": r["id"], "date": alert["date"], "party": alert["party"]}))
    day = when(dict(date=alert["date"], time=times[0])).split(" at ")[0]
    _queue(c, e, alert["email"], "A table opened at %s" % r["name"],
           "Hi %s,\n\nThere’s now a table for %d at %s on %s: %s.\n\nIt goes to whoever books first:\n%s\n" %
           (alert["name"], alert["party"], r["name"], day, ", ".join(clock12(t) for t in times[:6]), link))


def ics(engine, r, row):
    def stamp(epoch):
        return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    def esc(s):
        return s.replace("\\", "\\\\").replace(";", "\;").replace(",", "\\,").replace("\n", "\\n")
    return "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Banquette//Reservations//EN", "BEGIN:VEVENT",
        "UID:%s@banquette" % row["code"], "DTSTAMP:" + stamp(engine.now()),
        "DTSTART:" + stamp(row["start_at"]), "DTEND:" + stamp(row["end_at"]),
        "SUMMARY:" + esc("%s, party of %d" % (r["name"], row["party"])),
        "LOCATION:" + esc(r["address"]), "DESCRIPTION:" + esc("Confirmation %s" % row["code"]),
        "END:VEVENT", "END:VCALENDAR", ""])


class Worker(threading.Thread):
    """Sends queued email and creates day-before reminders."""

    def __init__(self, engine, env):
        super().__init__(daemon=True)
        global smtp_ready
        self.engine, self.env = engine, env
        self.ready = smtp_ready = bool(env.get("SMTP_HOST") and env.get("MAIL_FROM"))
        self.stop = threading.Event()

    def run(self):
        ticks = 0
        while not self.stop.wait(3):
            try:
                if ticks % 20 == 0:
                    self.engine.send_reminders()
                if self.ready:
                    self.send_queued()
            except Exception:
                traceback.print_exc()
            ticks += 1

    def send_queued(self):
        now = self.engine.now()
        with self.engine.db.read() as c:
            rows = c.execute("SELECT * FROM emails WHERE status='queued' AND next_try_at<=? ORDER BY id LIMIT 20",
                             (now,)).fetchall()
        for row in rows:
            status, error, tries = "sent", "", row["attempts"] + 1
            try:
                self._send(row)
            except Exception as ex:  # any SMTP or network failure: retry with a growing delay, then give up
                status, error = ("failed" if tries >= 6 else "queued"), str(ex)[:300]
            with self.engine.db.write() as c:
                c.execute("UPDATE emails SET status=?, error=?, attempts=?, next_try_at=? WHERE id=?",
                          (status, error, tries, now + 60 * 2 ** tries, row["id"]))

    def _send(self, row):
        m = EmailMessage()
        m["From"], m["To"], m["Subject"] = self.env["MAIL_FROM"], row["recipient"], row["subject"]
        m.set_content(row["body"])
        port, tls = int(self.env.get("SMTP_PORT") or 587), ssl.create_default_context()
        cls = smtplib.SMTP_SSL if port == 465 else smtplib.SMTP
        kw = {"context": tls} if port == 465 else {}
        with cls(self.env["SMTP_HOST"], port, timeout=20, **kw) as s:
            if port != 465:
                s.starttls(context=tls)
            if self.env.get("SMTP_USER"):
                s.login(self.env["SMTP_USER"], self.env.get("SMTP_PASSWORD", ""))
            s.send_message(m)
