"""Loads and checks config/restaurants.json, and settings from .env."""
import json
import os
import re
import secrets
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def to_min(hhmm):
    if not isinstance(hhmm, str) or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", hhmm):
        raise ValueError("time must look like 18:30, got %r" % (hhmm,))
    return int(hhmm[:2]) * 60 + int(hhmm[3:])


def to_hhmm(minutes):
    return "%02d:%02d" % (minutes // 60 % 24, minutes % 60)


def load(path=None):
    with open(path or ROOT / "config" / "restaurants.json", encoding="utf-8") as f:
        cfg = json.load(f)
    seen = set()
    for r in cfg["restaurants"]:
        _check(r)
        if r["id"] in seen:
            raise ValueError("two restaurants share the id %r" % r["id"])
        seen.add(r["id"])
    cfg["by_id"] = {r["id"]: r for r in cfg["restaurants"]}
    return cfg


def _check(r):
    def need(ok, msg):
        if not ok:
            raise ValueError("%s: %s" % (r.get("id", "restaurant"), msg))

    need(re.fullmatch(r"[a-z0-9-]+", r["id"]), "id may only use a-z, 0-9 and -")
    need(re.fullmatch(r"#[0-9A-Fa-f]{6}", r["color"]), "color must look like #17567A")
    need(r["slot_minutes"] > 0, "slot_minutes must be positive")
    r["tz"] = ZoneInfo(r["timezone"])
    r["turns"] = sorted((int(k), v) for k, v in r["turn_minutes"].items())
    need(r["max_covers_per_slot"] >= r["max_party_online"],
         "max_covers_per_slot must be at least max_party_online")
    r["services"] = {}
    for day in DAYS:
        blocks = []
        for s in r["hours"][day]:
            first, last = to_min(s["first"]), to_min(s["last"])
            need(first <= last, "%s %s: last seating is before the first" % (day, s["name"]))
            need(not blocks or first > blocks[-1]["last"], "%s: services overlap" % day)
            blocks.append({"name": s["name"], "first": first, "last": last})
        r["services"][day] = blocks
    ids = [t["id"] for t in r["tables"]]
    need(len(ids) == len(set(ids)), "two tables share an id")
    r["table_by_id"] = {t["id"]: t for t in r["tables"]}
    # Every seatable option, best (least wasteful) first: single tables, then joined ones.
    singles = [{"ids": [t["id"]], "area": t["area"], "min": t["min"], "max": t["max"]}
               for t in r["tables"]]
    joined = []
    for combo in r.get("combinations", []):
        need(all(i in ids for i in combo), "combination %s uses an unknown table" % combo)
        ts = [r["table_by_id"][i] for i in combo]
        need(len({t["area"] for t in ts}) == 1, "combination %s spans two areas" % combo)
        joined.append({"ids": combo, "area": ts[0]["area"],
                       "min": max(t["max"] for t in ts) + 1, "max": sum(t["max"] for t in ts)})
    r["seatings"] = (sorted(singles, key=lambda s: s["max"]) + sorted(joined, key=lambda s: s["max"]))
    need(r["max_party_online"] <= max(s["max"] for s in r["seatings"]),
         "max_party_online is larger than any table or combination")


def load_env(path=None, create=True):
    """Reads .env (real environment variables win). Creates a staff password on first run."""
    path = Path(path or ROOT / ".env")
    values = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                values[k.strip()] = v.strip().strip('"')
    if create and not (os.environ.get("STAFF_PASSWORD") or values.get("STAFF_PASSWORD")):
        values["STAFF_PASSWORD"] = secrets.token_urlsafe(12)
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write("\n# Created on first run. Change it to anything you like.\nSTAFF_PASSWORD=%s\n"
                    % values["STAFF_PASSWORD"])
    for k in ("STAFF_PASSWORD", "PUBLIC_URL", "PORT", "HOST", "TRUST_PROXY", "SMTP_HOST", "SMTP_PORT",
              "SMTP_USER", "SMTP_PASSWORD", "MAIL_FROM", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET",
              "APPLE_CLIENT_ID", "APPLE_TEAM_ID", "APPLE_KEY_ID", "APPLE_KEY_FILE"):
        if os.environ.get(k):
            values[k] = os.environ[k]
    return values
