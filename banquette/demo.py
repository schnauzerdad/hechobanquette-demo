"""Sample guests and reservations so the demo looks like a working week. All people are invented."""
import random
from datetime import timedelta

from .config import DAYS, to_hhmm
from .engine import Problem

FIRST = "Amara Beatriz Callum Dao Elif Farid Greta Hugo Imani Jonas Keiko Lucia Mateus Nadia Owen Priya Quentin Rosa Samir Tess".split()
LAST = "Abbott Bianchi Castellanos Dlamini Eriksen Fontaine Grady Haddad Ito Jansen Kaur Lindqvist Moreau Novak Okafor Pereira".split()
NOTES = ["", "", "", "", "Anniversary", "One guest is allergic to shellfish", "High chair, please", "Birthday, bringing a cake", "Would love a quiet table"]


def seed(engine):
    with engine.db.read() as c:
        if c.execute("SELECT 1 FROM reservations LIMIT 1").fetchone():
            return
    rnd, now = random.Random(7), engine.now()
    people = [("%s %s" % (a, rnd.choice(LAST)), a.lower()) for a in FIRST for _ in range(3)]
    for r in engine.cfg["restaurants"]:
        for offset in range(-3, 8):
            day = engine.today(r) + timedelta(days=offset)
            for service in r["services"][DAYS[day.weekday()]]:
                times = list(range(service["first"], service["last"] + 1, r["slot_minutes"]))
                for _ in range(17 if r is engine.cfg["restaurants"][0] else 13):
                    peak = rnd.triangular(times[0], times[-1], 19 * 60 + 15 if times[0] > 900 else times[0] + 60)
                    name, slug = rnd.choice(people)
                    try:
                        engine.book({"restaurant": r["id"], "date": day.isoformat(),
                                     "time": to_hhmm(min(times, key=lambda t: abs(t - peak))),
                                     "party": rnd.choice([2, 2, 2, 2, 3, 4, 4, 5, 6]), "name": name,
                                     "email": "%s.%s@example.com" % (slug, name.split()[1].lower()),
                                     "phone": "(555) 010-%04d" % rnd.randrange(1000, 9999), "notes": rnd.choice(NOTES)},
                                    staff=True, source="web", quiet=True)
                    except Problem:
                        pass  # no table left at that time
    with engine.db.write() as c:
        c.execute("UPDATE reservations SET status=CASE WHEN id%17=0 THEN 'no_show' ELSE 'completed' END WHERE end_at<?", (now,))
        c.execute("UPDATE reservations SET status='seated' WHERE status='booked' AND start_at<?", (now - 600,))
        c.execute("UPDATE reservations SET status='arrived' WHERE status='booked' AND start_at<?", (now + 300,))
