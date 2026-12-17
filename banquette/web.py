"""HTTP layer: public booking API (cross-origin), staff API (same-origin, signed in), and pages."""
import csv
import hashlib
import hmac
import html
import io
import json
import re
import secrets
import threading
import time
import traceback
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from . import mail
from .config import ROOT, to_hhmm
from .engine import Problem
from .signin import SignIn

PAGES = {
    "/": ("book.html", "text/html"), "/book": ("book.html", "text/html"),
    "/manage": ("manage.html", "text/html"), "/staff": ("staff.html", "text/html"),
    "/widget.js": ("widget.js", "text/javascript"), "/manage.js": ("manage.js", "text/javascript"),
    "/book.js": ("book.js", "text/javascript"),
    "/signin.js": ("signin.js", "text/javascript"),
    "/staff.js": ("staff.js", "text/javascript"), "/app.css": ("app.css", "text/css"),
    "/mural.svg": ("../examples/mural.svg", "image/svg+xml"),
}
SESSION_SECONDS = 14 * 3600


class Limiter:
    def __init__(self):
        self.hits, self.lock = {}, threading.Lock()

    def check(self, key, limit, seconds):
        now = time.monotonic()
        with self.lock:
            if len(self.hits) > 20000:
                self.hits = {k: v for k, v in self.hits.items() if v and v[-1] > now - 600}
            recent = [t for t in self.hits.get(key, []) if t > now - seconds]
            if len(recent) >= limit:
                raise Problem(429, "slow_down", "Too many attempts. Wait a few minutes and try again.")
            recent.append(now)
            self.hits[key] = recent


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128

    def __init__(self, address, engine, env):
        self.engine, self.env, self.limiter = engine, env, Limiter()
        self.origins = set(engine.cfg["group"]["allowed_origins"]) | {engine.public_url}
        self.sign_in = SignIn(env, engine.public_url)
        self.staff_password = env["STAFF_PASSWORD"]
        super().__init__(address, Handler)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "Banquette", ""
    timeout = 20

    # ---- plumbing ----

    def log_message(self, fmt, *args):
        line = re.sub(r"(/api/reservations/)[\w-]{20,}", r"\1[link]", fmt % args)
        line = re.sub(r"(/auth/\w+/\w+)\?\S*", r"\1", line)  # one-time sign-in codes stay out of the log
        print("%s %s" % (self.log_date_time_string(), line), flush=True)

    def ip(self):
        if self.server.env.get("TRUST_PROXY") == "1" and self.headers.get("X-Forwarded-For"):
            return self.headers["X-Forwarded-For"].split(",")[-1].strip()
        return self.client_address[0]

    def reply(self, status, body, kind="application/json", headers=()):
        if not isinstance(body, bytes):
            body = (body if isinstance(body, str) else json.dumps(body)).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        for k, v in headers:
            self.send_header(k, v)
        if kind == "application/json":
            self.send_header("Cache-Control", "no-store")
        origin = self.headers.get("Origin")
        if self.path.startswith("/api/"):
            self.send_header("Vary", "Origin")
            if origin in self.server.origins:
                self.send_header("Access-Control-Allow-Origin", origin)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def handle_any(self):
        url = urlsplit(self.path)
        self.query = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            self.body = self.read_body() if self.command == "POST" else None
            if self.command != "POST" and url.path in PAGES:
                return self.page(url.path)
            for method, pattern, fn in ROUTES:
                m = re.fullmatch(pattern, url.path)
                if m and (method == self.command or (method == "GET" and self.command == "HEAD")):
                    if url.path.startswith("/staff/") and fn is not Handler.login:
                        self.require_staff()
                    return fn(self, *m.groups())
            raise Problem(404, "not_found", "There’s nothing at this address.")
        except Problem as p:
            self.reply(p.status, {"error": p.code, "message": p.message})
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception:
            traceback.print_exc()
            self.reply(500, {"error": "server", "message": "Something broke on our side. Try again, or call the restaurant."})

    do_GET = do_HEAD = do_POST = handle_any

    def do_OPTIONS(self):
        ok = self.path.startswith("/api/") and self.headers.get("Origin") in self.server.origins
        self.reply(200 if ok else 403, "", "text/plain", [
            ("Access-Control-Allow-Methods", "GET, POST"), ("Access-Control-Allow-Headers", "Content-Type"),
            ("Access-Control-Max-Age", "600")] if ok else [])

    def read_body(self):
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            size = -1
        if not 0 <= size <= 16384 or self.headers.get("Transfer-Encoding"):
            self.close_connection = True
            raise Problem(413, "too_large", "That request is too large.")
        raw = self.rfile.read(size)
        if self.path == "/auth/apple/callback":  # posted by the guest's browser from Apple; checked by its state instead
            return {k: v[0] for k, v in parse_qs(raw.decode("utf-8", "replace")).items()}
        origin = self.headers.get("Origin")
        own = {self.server.engine.public_url, "http://" + self.headers.get("Host", "")}
        allowed = self.server.origins | own if self.path.startswith("/api/") else own
        if origin and origin not in allowed:
            raise Problem(403, "origin", "This website isn’t allowed to take reservations yet. "
                          "Add it to allowed_origins in config/restaurants.json.")
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            raise Problem(415, "invalid", "Send JSON.")
        try:
            data = json.loads(raw or b"{}")
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise Problem(400, "invalid", "That request wasn’t understood.")
        return data

    def page(self, path):
        name, kind = PAGES[path]
        framing = "'none'"
        if name == "book.html":
            framing = " ".join(["'self'"] + sorted(self.server.origins))
        self.reply(200, (ROOT / "public" / name).read_bytes(), kind, [
            ("Cache-Control", "public, max-age=300" if path == "/widget.js" else "no-cache"),
            ("Content-Security-Policy", ("default-src 'self'; style-src 'self' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src 'self' data:; object-src 'none'; "
             "base-uri 'none'; frame-ancestors ") + framing)])

    # ---- public API ----

    def public(self, r):
        e, days = self.server.engine, [s for d in r["services"].values() for s in d]
        return {"id": r["id"], "name": r["name"], "description": r["description"], "address": r["address"],
                "phone": r["phone"], "color": r["color"], "policy": r["policy"], "max_party": r["max_party_online"],
                "slot_minutes": r["slot_minutes"], "today": e.today(r).isoformat(),
                "window_days": r["booking_window_days"],
                "first": to_hhmm(min(s["first"] for s in days)), "last": to_hhmm(max(s["last"] for s in days))}

    def config(self):
        cfg = self.server.engine.cfg
        self.reply(200, {"group": cfg["group"]["name"], "restaurants": [self.public(r) for r in cfg["restaurants"]],
                         "sign_in": self.server.sign_in.providers})

    def availability(self):
        self.server.limiter.check(("read", self.ip()), 240, 60)
        q = self.query
        self.reply(200, self.server.engine.availability(q.get("date"), q.get("party"), q.get("restaurant")))

    def guest_view(self, row):
        r = self.server.engine.restaurant(row["restaurant_id"])
        out = {k: row[k] for k in ("token", "code", "date", "time", "party", "area", "status", "name", "notes")}
        out["restaurant"] = self.public(r)
        out["editable"] = row["status"] == "booked" and row["start_at"] > self.server.engine.now()
        out["manage_url"] = "%s/manage#%s" % (self.server.engine.public_url, row["token"])
        return out

    def create(self):
        self.server.limiter.check(("write", self.ip()), 12, 600)
        if self.body.get("website"):  # hidden field people never see; only bots fill it in
            raise Problem(400, "invalid", "That request wasn’t understood.")
        self.reply(201, self.guest_view(self.server.engine.book(self.body)))

    def show(self, token):
        self.server.limiter.check(("read", self.ip()), 240, 60)
        self.reply(200, self.guest_view(self.server.engine.find(token)))

    def options(self, token):
        self.server.limiter.check(("read", self.ip()), 240, 60)
        self.reply(200, self.server.engine.options(token, self.query.get("date"), self.query.get("party")))

    def change(self, token):
        self.server.limiter.check(("write", self.ip()), 12, 600)
        self.reply(200, self.guest_view(self.server.engine.change("token", token, self.body)))

    def cancel(self, token):
        self.reply(200, self.guest_view(self.server.engine.cancel(token)))

    def calendar(self, token):
        e = self.server.engine
        row = e.find(token)
        self.reply(200, mail.ics(e, e.restaurant(row["restaurant_id"]), row), "text/calendar",
                   [("Content-Disposition", 'attachment; filename="reservation.ics"'), ("Cache-Control", "no-store")])

    def alert(self):
        self.server.limiter.check(("write", self.ip()), 12, 600)
        self.server.engine.add_alert(self.body)
        self.reply(201, {"ok": True})

    # ---- guest sign-in, in a pop-up ----

    def sign_in_start(self, provider):
        self.server.limiter.check(("sign-in", self.ip()), 20, 600)
        origin = self.query.get("origin")
        if origin not in self.server.origins:
            raise Problem(403, "origin", "This website isn’t allowed to take reservations yet.")
        where, state = self.server.sign_in.start(provider, origin)
        self.reply(302, "", "text/plain", [("Location", where), ("Cache-Control", "no-store"), self.state_cookie(provider, state, 600)])

    def state_cookie(self, provider, value, age):
        # Apple answers with a cross-site POST, which browsers only send SameSite=None cookies with.
        kind = "None; Secure" if provider == "apple" else "Lax" + ("; Secure" if self.server.engine.public_url.startswith("https") else "")
        return ("Set-Cookie", "banquette_signin=%s; Path=/auth; HttpOnly; Max-Age=%d; SameSite=%s" % (value, age, kind))

    def sign_in_done(self, provider):
        self.server.limiter.check(("sign-in", self.ip()), 20, 600)
        q = self.body if self.command == "POST" else self.query
        wait = self.server.sign_in.take(provider, q.get("state"), self.cookie("banquette_signin"))
        if not wait:
            result = {"error": "That sign-in expired. Try again, or type your details instead."}
        elif not q.get("code"):  # the guest pressed Cancel
            result = {}
        else:
            try:
                result = self.server.sign_in.finish(wait, q["code"], q.get("user"))
                result["name"] = result["name"] or self.server.engine.last_name_used(result["email"])
            except Problem as p:
                result = {"error": p.message}
        page = ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                '<title>Sign in</title><link rel="stylesheet" href="/app.css"><script src="/signin.js" defer></script>'
                '<body class="guest" data-origin="%s" data-result="%s"><main><p>%s</p></main></body></html>') % tuple(
            html.escape(x, quote=True) for x in (wait["origin"] if wait else "", json.dumps(result),
                                                 result.get("error") or "You can close this window and go back to your reservation."))
        self.reply(200, page, "text/html", [("Cache-Control", "no-store"), self.state_cookie(provider, "", 0),
                                            ("Content-Security-Policy", "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")])

    # ---- staff API ----

    def cookie(self, name):
        try:
            found = SimpleCookie(self.headers.get("Cookie", "")).get(name)
        except CookieError:
            found = None
        return found.value if found else ""

    def session_hash(self):
        value = self.cookie("banquette_staff")
        return hashlib.sha256(value.encode()).hexdigest() if value else ""

    def require_staff(self):
        with self.server.engine.db.read() as c:
            if not c.execute("SELECT 1 FROM sessions WHERE token_hash=? AND expires_at>?",
                             (self.session_hash(), int(time.time()))).fetchone():
                raise Problem(401, "sign_in", "Sign in to continue.")

    def set_cookie(self, value, age):
        secure = "; Secure" if self.server.engine.public_url.startswith("https") else ""
        return ("Set-Cookie", "banquette_staff=%s; Path=/staff; HttpOnly; SameSite=Strict; Max-Age=%d%s" % (value, age, secure))

    def login(self):
        self.server.limiter.check(("login", self.ip()), 8, 300)
        given = self.body.get("password")
        if not isinstance(given, str) or not hmac.compare_digest(given.encode(), self.server.staff_password.encode()):
            raise Problem(403, "password", "That password isn’t right.")
        token, now = secrets.token_urlsafe(32), int(time.time())
        with self.server.engine.db.write() as c:
            c.execute("DELETE FROM sessions WHERE expires_at<?", (now,))
            c.execute("INSERT INTO sessions VALUES (?,?)",
                      (hashlib.sha256(token.encode()).hexdigest(), now + SESSION_SECONDS))
        self.reply(200, {"ok": True}, headers=[self.set_cookie(token, SESSION_SECONDS)])

    def logout(self):
        with self.server.engine.db.write() as c:
            c.execute("DELETE FROM sessions WHERE token_hash=?", (self.session_hash(),))
        self.reply(200, {"ok": True}, headers=[self.set_cookie("", 0)])

    def staff_day(self):
        self.reply(200, self.server.engine.staff_day(self.query.get("restaurant"), self.query.get("date")))

    def staff_book(self):
        row = self.server.engine.book(self.body, staff=True, source="walk-in" if self.body.get("walk_in") else "staff")
        self.reply(201, {"id": row["id"], "code": row["code"]})

    def staff_change(self, rid):
        self.server.engine.change("id", int(rid), self.body, staff=True)
        self.reply(200, {"ok": True})

    def staff_status(self, rid):
        self.server.engine.set_status(int(rid), self.body.get("status"))
        self.reply(200, {"ok": True})

    def closures(self):
        self.reply(200, self.server.engine.closures())

    def close_day(self):
        self.server.engine.set_closure(self.body, True)
        self.closures()

    def open_day(self):
        self.server.engine.set_closure(self.body, False)
        self.closures()

    def messages(self):
        with self.server.engine.db.read() as c:
            rows = [dict(x) for x in c.execute(
                "SELECT id, recipient, subject, body, status, error, created_at FROM emails ORDER BY id DESC LIMIT 100")]
        for x in rows:  # staff can read messages without gaining the guest's private link
            x["body"] = re.sub(r"(/manage#)[\w-]+", r"\1(private link)", x["body"])
        self.reply(200, {"sending": mail.smtp_ready, "messages": rows})

    def export(self):
        r = self.server.engine.restaurant(self.query.get("restaurant"))
        cols = ["code", "date", "time", "party", "area", "status", "source", "name", "email", "phone", "notes"]
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(cols)
        with self.server.engine.db.read() as c:
            for row in c.execute("SELECT * FROM reservations WHERE restaurant_id=? ORDER BY start_at", (r["id"],)):
                # A leading ' stops spreadsheets running guest-typed text as a formula.
                w.writerow([("'" + v if isinstance(v, str) and v[:1] in "=+-@" and v else v) for v in (row[k] for k in cols)])
        self.reply(200, "\ufeff" + out.getvalue(), "text/csv", [
            ("Content-Disposition", 'attachment; filename="%s-reservations.csv"' % r["id"]), ("Cache-Control", "no-store")])


T = r"([\w-]{20,64})"
ROUTES = [
    ("GET", "/api/config", Handler.config),
    ("GET", "/api/availability", Handler.availability),
    ("POST", "/api/reservations", Handler.create),
    ("GET", "/api/reservations/" + T, Handler.show),
    ("GET", "/api/reservations/" + T + "/options", Handler.options),
    ("GET", "/api/reservations/" + T + "/calendar.ics", Handler.calendar),
    ("POST", "/api/reservations/" + T + "/change", Handler.change),
    ("POST", "/api/reservations/" + T + "/cancel", Handler.cancel),
    ("POST", "/api/alerts", Handler.alert),
    ("GET", "/auth/(google|apple)/start", Handler.sign_in_start),
    ("GET", "/auth/(google)/callback", Handler.sign_in_done),
    ("POST", "/auth/(apple)/callback", Handler.sign_in_done),
    ("POST", "/staff/api/login", Handler.login),
    ("POST", "/staff/api/logout", Handler.logout),
    ("GET", "/staff/api/day", Handler.staff_day),
    ("POST", "/staff/api/reservations", Handler.staff_book),
    ("POST", r"/staff/api/reservations/(\d{1,12})/change", Handler.staff_change),
    ("POST", r"/staff/api/reservations/(\d{1,12})/status", Handler.staff_status),
    ("GET", "/staff/api/closures", Handler.closures),
    ("POST", "/staff/api/closures", Handler.close_day),
    ("POST", "/staff/api/closures/remove", Handler.open_day),
    ("GET", "/staff/api/messages", Handler.messages),
    ("GET", "/staff/api/export.csv", Handler.export),
]
