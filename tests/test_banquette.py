import base64, html, http.client, json, re, subprocess, sys, tempfile, threading, time, unittest
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from banquette import config
from banquette.db import Database
from banquette.engine import Engine, Problem
from banquette.signin import SignIn, claims_of
from banquette.web import Server

TZ = ZoneInfo("America/New_York")
WED, SITE = "2027-03-10", "http://localhost:4311"


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.clock = int(datetime(2027, 3, 9, 12, 0, tzinfo=TZ).timestamp())
        self.e = Engine(config.load(Path(__file__).with_name("restaurants.json")), Database(Path(self.dir.name) / "t.db"), "http://localhost:4310", lambda: self.clock)
        self.n = 0

    def at(self, *a):
        self.clock = int(datetime(*a, tzinfo=TZ).timestamp())

    def data(self, **kw):
        self.n += 1
        return dict({"restaurant": "ostra", "date": WED, "time": "19:00", "party": 2, "name": "Test Guest",
                     "email": "g%d@example.com" % self.n, "phone": "555 010 0000"}, **kw)

    def book(self, staff=False, **kw):
        return self.e.book(self.data(**kw), staff=staff)

    def fails(self, code, fn, *a, **kw):
        with self.assertRaises(Problem) as p:
            fn(*a, **kw)
        self.assertEqual(p.exception.code, code)

    def slots(self, rid="ostra", date=WED, party=2):
        return self.e.availability(date, party, rid)["restaurants"][0]

    def open_at(self, t, **kw):
        return any(s["time"] == t and s["available"] for s in self.slots(**kw)["slots"])

    def tables(self, rid):
        with self.e.db.read() as c:
            return sorted(r[0] for r in c.execute("SELECT table_id FROM reservation_tables WHERE reservation_id=?", (rid,)))

    def mails(self):
        with self.e.db.read() as c:
            return [(r["recipient"], r["subject"]) for r in c.execute("SELECT * FROM emails ORDER BY id")]


class Rules(Base):
    def test_smallest_table_first_and_joined_tables(self):
        self.assertEqual(self.tables(self.book(party=1)["id"]), ["1"])
        self.assertEqual(self.tables(self.book(party=3)["id"]), ["4"])
        self.assertEqual(self.tables(self.book(party=8)["id"]), ["5", "6"])

    def test_pacing(self):
        for _ in range(2):
            self.book(party=6, time="18:00") if _ == 0 else self.book(party=8, time="18:00")
        self.assertFalse(self.open_at("18:00"))
        self.assertTrue(self.open_at("18:15"))

    def test_table_freed_exactly_at_end(self):
        for t in ("7",):
            self.book(staff=True, party=6, time="17:00", tables=[t])
        self.fails("table_taken", self.book, staff=True, party=6, time="19:15", tables=["7"])
        self.book(staff=True, party=6, time="19:30", tables=["7"])

    def test_closed_days_window_notice_and_party(self):
        self.assertEqual(self.slots(date="2027-03-15")["message"], "Closed on Mondays")
        self.assertEqual(self.slots(date="2027-06-15")["status"], "too_far")
        self.assertEqual(self.slots(date="2027-03-08")["status"], "past")
        self.assertEqual(self.slots(party=9)["status"], "call")
        self.at(2027, 3, 10, 18, 10)
        self.assertFalse(self.open_at("19:00"))
        self.assertTrue(self.open_at("19:15"))
        self.fails("slot_taken", self.book, time="19:00")
        self.fails("slot_taken", self.book, time="19:20")
        self.at(2027, 3, 10, 21, 0)
        self.assertEqual(self.slots()["status"], "past")

    def test_closure(self):
        self.e.set_closure({"restaurant": "ostra", "date": WED, "reason": "Private event"}, True)
        self.assertEqual(self.slots()["message"], "Closed: Private event")
        self.fails("closed", self.book)
        self.e.set_closure({"restaurant": "ostra", "date": WED}, False)
        self.book()

    def test_daylight_saving(self):
        b = self.book(date="2027-03-14")
        self.assertEqual(datetime.fromtimestamp(b["start_at"], TZ).strftime("%H:%M"), "19:00")

    def test_same_guest_cannot_overlap_across_group(self):
        self.book(email="a@example.com")
        self.fails("duplicate", self.book, email="A@example.com", restaurant="fennimores", time="19:30")
        self.book(email="a@example.com", time="21:30")

    def test_no_double_booking_under_load(self):
        wins, lock = [], threading.Lock()

        def go(i):
            try:
                b = self.e.book(self.data(email="r%d@example.com" % i, party=6))
                with lock:
                    wins.append(b["id"])
            except Problem:
                pass
        ts = [threading.Thread(target=go, args=(i,)) for i in range(25)]
        [t.start() for t in ts]; [t.join() for t in ts]
        used = [t for i in wins for t in self.tables(i)]
        self.assertTrue(wins)
        self.assertEqual(len(used), len(set(used)))
        self.assertLessEqual(len(wins) * 6, 14)

    def test_change_keeps_own_table_and_failed_change_keeps_booking(self):
        b = self.book(party=6)
        self.book(staff=True, party=4, tables=["4"]); self.book(staff=True, party=4, tables=["5"]); self.book(staff=True, party=4, tables=["6"])
        self.assertTrue(any(s["time"] == "19:15" and s["available"] for s in self.e.options(b["token"], WED, 6)["slots"]))
        self.assertEqual(self.e.change("token", b["token"], {"time": "19:15"})["time"], "19:15")
        self.fails("slot_taken", self.e.change, "token", b["token"], {"party": 8})
        self.assertEqual(self.e.find(b["token"])["party"], 6)

    def test_guest_cannot_use_staff_powers(self):
        b = self.book(tables=["7"], walk_in=True)
        self.assertEqual((self.tables(b["id"]), b["status"]), (["1"], "booked"))
        self.at(2027, 3, 10, 19, 5)
        self.fails("not_editable", self.e.cancel, b["token"])

    def test_alert_sent_once_when_table_opens(self):
        b = self.book(staff=True, party=6, tables=["7"])
        for t in (["4", "5"], ["6"]):
            self.book(staff=True, party=4, tables=t)
        self.assertFalse(self.open_at("19:00", party=6))
        self.e.add_alert({"restaurant": "ostra", "date": WED, "party": 6, "earliest": "19:00", "latest": "19:00", "name": "W", "email": "w@example.com"})
        self.e.cancel(b["token"])
        self.e.send_alerts(self.e.restaurant("ostra"), datetime(2027, 3, 10).date())
        self.assertEqual([m for m in self.mails() if m[0] == "w@example.com"], [("w@example.com", "A table opened at Ostra")])

    def test_service_flow_and_undo(self):
        b = self.book()
        self.fails("too_early", self.e.set_status, b["id"], "seated")
        self.at(2027, 3, 10, 19, 0)
        self.e.set_status(b["id"], "seated")
        self.fails("bad_status", self.e.set_status, b["id"], "cancelled")
        self.at(2027, 3, 10, 19, 40)
        self.e.set_status(b["id"], "completed")
        self.book(staff=True, time="19:40", tables=["1"])
        self.fails("table_taken", self.e.set_status, b["id"], "seated")

    def test_overstaying_party_still_holds_table(self):
        self.at(2027, 3, 10, 17, 0)
        self.book(staff=True, time="17:00", walk_in=True, tables=["1"])
        self.at(2027, 3, 10, 18, 50)
        self.fails("table_taken", self.book, staff=True, time="18:50", tables=["1"])

    def test_reminder_once(self):
        self.book(date="2027-03-12")
        self.at(2027, 3, 11, 20, 0)
        self.e.send_reminders(); self.e.send_reminders()
        self.assertEqual(sum("coming up" in m[1] for m in self.mails()), 1)

    def test_bad_input(self):
        self.fails("email", self.book, email="nope")
        self.fails("phone", self.book, phone="12")
        self.fails("name", self.book, name=" \n ")
        for p in (0, -1, "x", None, 2.5, True):
            self.fails("invalid_party", self.book, party=p)
        self.fails("invalid_date", self.book, date="2027-02-30")
        self.fails("invalid_time", self.book, time="25:00")
        self.assertNotIn("\n", self.book(name="A\nBcc: x")["name"])


class Site(Base):
    def setUp(self):
        super().setUp()
        self.s = Server(("127.0.0.1", 0), self.e, {"STAFF_PASSWORD": "test-only"})
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.addCleanup(self.s.server_close); self.addCleanup(self.s.shutdown)

    def call(self, method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_port, timeout=10)
        h = {k.replace("_", "-"): v for k, v in headers.items()}
        if body is not None:
            h.setdefault("Content-Type", "application/json")
        c.request(method, path, json.dumps(body) if body is not None else None, h)
        r = c.getresponse(); raw = r.read(); c.close()
        return r.status, (json.loads(raw) if "json" in r.getheader("Content-Type", "") else raw.decode("utf-8")), r

    def sign_in(self):
        status, _, r = self.call("POST", "/staff/api/login", {"password": "test-only"})
        self.assertEqual(status, 200)
        return r.getheader("Set-Cookie").split(";")[0]


class Web(Site):
    def test_guest_journey(self):
        s, b, r = self.call("POST", "/api/reservations", self.data(), Origin=SITE)
        self.assertEqual((s, r.getheader("Access-Control-Allow-Origin")), (201, SITE))
        path = "/api/reservations/" + b["token"]
        self.assertIn("BEGIN:VEVENT", self.call("GET", path + "/calendar.ics")[1])
        self.assertEqual(self.call("POST", path + "/change", {"time": "20:00"})[1]["time"], "20:00")
        self.assertEqual(self.call("POST", path + "/cancel", {})[1]["status"], "cancelled")

    def test_other_websites_are_refused(self):
        evil = "https://evil.example"
        self.assertEqual(self.call("POST", "/api/reservations", self.data(), Origin=evil)[0], 403)
        self.assertIsNone(self.call("GET", "/api/config", Origin=evil)[2].getheader("Access-Control-Allow-Origin"))
        self.assertEqual(self.call("OPTIONS", "/api/reservations", Origin=evil)[0], 403)
        self.assertEqual(self.call("OPTIONS", "/api/reservations", Origin=SITE)[0], 200)

    def test_staff_needs_sign_in(self):
        for m, p in (("GET", "/staff/api/day?restaurant=ostra&date=" + WED), ("GET", "/staff/api/export.csv?restaurant=ostra"),
                     ("GET", "/staff/api/messages"), ("POST", "/staff/api/closures")):
            self.assertEqual(self.call(m, p, {} if m == "POST" else None)[0], 401, p)
        self.assertEqual(self.call("POST", "/staff/api/login", {"password": "x"})[0], 403)
        cookie = self.sign_in()
        self.book(name="=HYPERLINK(1)")
        s, day, _ = self.call("GET", "/staff/api/day?restaurant=ostra&date=" + WED, Cookie=cookie)
        self.assertEqual((s, len(day["reservations"])), (200, 1))
        self.assertNotIn("token", day["reservations"][0])
        self.assertIn("'=HYPERLINK", self.call("GET", "/staff/api/export.csv?restaurant=ostra", Cookie=cookie)[1])
        self.assertIn("(private link)", self.call("GET", "/staff/api/messages", Cookie=cookie)[1]["messages"][0]["body"])
        self.assertEqual(self.call("POST", "/staff/api/logout", {}, Cookie=cookie, Origin=SITE)[0], 403)
        self.call("POST", "/staff/api/logout", {}, Cookie=cookie)
        self.assertEqual(self.call("GET", "/staff/api/messages", Cookie=cookie)[0], 401)

    def test_limits(self):
        codes = [self.call("POST", "/staff/api/login", {"password": "x"})[0] for _ in range(9)]
        self.assertEqual(codes[-1], 429)
        self.assertEqual(self.call("POST", "/api/reservations", {"name": "x" * 20000})[0], 413)
        self.assertEqual(self.call("POST", "/api/reservations", self.data(website="spam"))[0], 400)
        self.assertEqual(self.call("GET", "/../config/restaurants.json")[0], 404)


class GuestSignIn(Site):
    """Google and Apple are played by answer(); nothing leaves this computer."""

    def setUp(self):
        super().setUp()
        key = Path(self.dir.name) / "key.p8"
        subprocess.run(["openssl", "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", str(key)], check=True)
        self.env = {"GOOGLE_CLIENT_ID": "g-id", "GOOGLE_CLIENT_SECRET": "g-secret", "APPLE_CLIENT_ID": "a-id",
                    "APPLE_TEAM_ID": "TEAM", "APPLE_KEY_ID": "KEY", "APPLE_KEY_FILE": str(key)}
        self.key, self.claims, self.sent = key, {}, None
        self.s.sign_in = SignIn(self.env, "https://reserve.example.com", self.answer)

    def answer(self, url, fields):
        self.sent = fields
        google = "google" in url
        c = dict({"iss": "https://accounts.google.com" if google else "https://appleid.apple.com", "aud": "g-id" if google else "a-id",
                  "exp": time.time() + 600, "nonce": self.nonce, "email": "Ana@example.com", "email_verified": True}, **self.claims)
        return {"id_token": "x.%s.x" % base64.urlsafe_b64encode(json.dumps(c).encode()).decode().rstrip("=")}

    def begin(self, provider="google"):
        s, _, r = self.call("GET", "/auth/%s/start?%s" % (provider, urlencode({"origin": SITE})))
        self.assertEqual(s, 302)
        q = {k: v[0] for k, v in parse_qs(urlsplit(r.getheader("Location")).query).items()}
        self.nonce = q["nonce"]
        return q, r.getheader("Set-Cookie")

    def result(self, page):
        origin, data = re.search(r'data-origin="(.*?)" data-result="(.*?)"', page).groups()
        return origin, json.loads(html.unescape(data))

    def back(self, state, cookie, **more):
        return self.result(self.call("GET", "/auth/google/callback?" + urlencode(dict({"state": state, "code": "c"}, **more)), Cookie=cookie.split(";")[0])[1])

    def test_google(self):
        self.claims = {"name": 'Ana "<b>" Ruiz'}
        q, cookie = self.begin()
        self.assertEqual((q["redirect_uri"], q["code_challenge_method"]), ("https://reserve.example.com/auth/google/callback", "S256"))
        self.assertEqual(self.back(q["state"], cookie), (SITE, {"name": 'Ana "<b>" Ruiz', "email": "Ana@example.com"}))
        self.assertEqual(self.sent["client_secret"], "g-secret")
        self.assertIn("error", self.back(q["state"], cookie)[1])  # a state works once

    def test_only_listed_websites_and_the_same_browser(self):
        self.assertEqual(self.call("GET", "/auth/google/start?origin=https://evil.example")[0], 403)
        q, cookie = self.begin()
        origin, r = self.back(q["state"], "banquette_signin=someone-else")
        self.assertEqual((origin, list(r)), ("", ["error"]))
        self.assertIsNone(self.sent)

    def test_bad_tokens_are_refused(self):
        for bad in ({"aud": "other"}, {"iss": "https://evil.example"}, {"exp": 1}, {"nonce": "x"}, {"email_verified": False}, {"email": ""}):
            self.s.limiter.hits.clear()
            self.claims = bad
            q, cookie = self.begin()
            self.assertEqual(list(self.back(q["state"], cookie)[1]), ["error"], bad)

    def test_cancelling_is_quiet(self):
        q, cookie = self.begin()
        self.assertEqual(self.back(q["state"], cookie, code="", error="access_denied"), (SITE, {}))

    def apple(self, **more):
        q, cookie = self.begin("apple")
        self.assertIn("SameSite=None; Secure", cookie)
        self.assertEqual(q["response_mode"], "form_post")
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_port, timeout=10)
        c.request("POST", "/auth/apple/callback", urlencode(dict({"state": q["state"], "code": "c"}, **more)),
                  {"Content-Type": "application/x-www-form-urlencoded", "Origin": "https://appleid.apple.com", "Cookie": cookie.split(";")[0]})
        page = c.getresponse().read().decode(); c.close()
        return self.result(page)[1]

    def test_apple_gives_the_name_once(self):
        self.claims = {"email_verified": "true"}
        self.assertEqual(self.apple(user='{"name":{"firstName":"Ana","lastName":"Ruiz"}}'), {"name": "Ana Ruiz", "email": "Ana@example.com"})
        self.assertEqual(self.apple()["name"], "")
        self.book(name="Ana R", email="ana@example.com")
        self.assertEqual(self.apple()["name"], "Ana R")

    def test_apple_secret_is_signed(self):
        for _ in range(20):  # short numbers inside a signature are rare, so try several
            text, sig = self.s.sign_in.apple_secret().rsplit(".", 1)
            raw = base64.urlsafe_b64decode(sig + "==")
            self.assertEqual(len(raw), 64)
            part = lambda b: (lambda n: b"\x02" + bytes([len(n)]) + n)((b"\0" if b.lstrip(b"\0")[0] > 127 else b"") + b.lstrip(b"\0"))
            body = part(raw[:32]) + part(raw[32:])
            f = Path(self.dir.name) / "sig"; f.write_bytes(b"\x30" + bytes([len(body)]) + body)
            pub = Path(self.dir.name) / "pub"; subprocess.run(["openssl", "ec", "-in", str(self.key), "-pubout", "-out", str(pub)], check=True, stderr=subprocess.DEVNULL)
            subprocess.run(["openssl", "dgst", "-sha256", "-verify", str(pub), "-signature", str(f)], input=text.encode(), check=True, stdout=subprocess.DEVNULL)
        self.assertEqual((claims_of(text + ".")["iss"], claims_of(text + ".")["sub"]), ("TEAM", "a-id"))

    def test_off_until_set_up(self):
        self.assertEqual(SignIn({}, "https://x.example").providers, [])
        self.assertEqual(SignIn(self.env, "http://localhost:4310").providers, ["google"])  # Apple needs https
        with self.assertRaises(ValueError):
            SignIn({"APPLE_CLIENT_ID": "x"}, "https://x.example")


if __name__ == "__main__":
    unittest.main()
