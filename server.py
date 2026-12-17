#!/usr/bin/env python3
"""Starts the reservation server.  python3 server.py [--demo]"""
import argparse
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from banquette import config, demo, mail
from banquette.db import Database
from banquette.engine import Engine
from banquette.web import Server


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--demo", action="store_true",
                   help="use sample data, never send email, and serve an example website on port 4311")
    args = p.parse_args()
    env = config.load_env()
    if args.demo:
        env.pop("SMTP_HOST", None)
        env.pop("PUBLIC_URL", None)
    port, host = int(env.get("PORT") or 4310), env.get("HOST") or "127.0.0.1"
    (config.ROOT / "data").mkdir(exist_ok=True)
    db = Database(config.ROOT / "data" / ("demo.db" if args.demo else "banquette.db"))
    engine = Engine(config.load(), db, env.get("PUBLIC_URL") or "http://localhost:%d" % port)
    worker = mail.Worker(engine, env)
    if args.demo:
        demo.seed(engine)
        site = ThreadingHTTPServer(("127.0.0.1", 4311), partial(Quiet, directory=str(config.ROOT / "examples")))
        threading.Thread(target=site.serve_forever, daemon=True).start()
        print("Example website    http://localhost:4311")
    server = Server((host, port), engine, env)
    worker.start()
    print("Booking page       %s/book" % engine.public_url)
    print("Staff dashboard    %s/staff  (password is STAFF_PASSWORD in .env)" % engine.public_url)
    print("Guest sign-in      %s" % (", ".join(server.sign_in.providers) or "off: see Sign in with Google or Apple in README.md"))
    if not worker.ready:
        print("Guest email        off" + ("" if args.demo else ": set SMTP_HOST and MAIL_FROM in .env to send it"), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
