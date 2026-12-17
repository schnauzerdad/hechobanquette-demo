"""Guest sign-in with Google or Apple, used only to fill in a name and a confirmed email on the booking form.
OpenID Connect authorization-code flow in a pop-up. No password, token or account is kept.
ID tokens are read straight from the provider's token endpoint over TLS, so their signature needn't be checked
again (OpenID Connect Core 3.1.3.7, point 6); issuer, audience, expiry and nonce still are."""
import base64
import hashlib
import hmac
import json
import secrets
import subprocess
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlencode

from .config import ROOT
from .engine import Problem

WAIT_SECONDS = 600
PROVIDERS = {
    "google": {"label": "Google", "authorize": "https://accounts.google.com/o/oauth2/v2/auth",
               "token": "https://oauth2.googleapis.com/token", "scope": "openid email profile",
               "issuers": ("https://accounts.google.com", "accounts.google.com")},
    "apple": {"label": "Apple", "authorize": "https://appleid.apple.com/auth/authorize",
              "token": "https://appleid.apple.com/auth/token", "scope": "name email",
              "issuers": ("https://appleid.apple.com",)},
}


def b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def claims_of(id_token):
    part = id_token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


def raw_signature(der):
    """Turns openssl's DER signature into the 64 bytes a JWT uses."""
    at, out = 2, b""  # a P-256 signature is always short enough for a one-byte outer length
    for _ in range(2):
        size = der[at + 1]
        out += der[at + 2:at + 2 + size].lstrip(b"\0").rjust(32, b"\0")
        at += 2 + size
    return out


def post_form(url, fields):
    req = urllib.request.Request(url, urlencode(fields).encode(), {"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as res:
        return json.loads(res.read(65536))


class SignIn:
    def __init__(self, env, public_url, post=post_form):
        self.env, self.base, self.post = env, public_url, post
        self.waiting, self.lock = {}, threading.Lock()
        self.providers = []
        if env.get("GOOGLE_CLIENT_ID") and env.get("GOOGLE_CLIENT_SECRET"):
            self.providers.append("google")
        apple = [env.get(k) for k in ("APPLE_CLIENT_ID", "APPLE_TEAM_ID", "APPLE_KEY_ID", "APPLE_KEY_FILE")]
        if any(apple):
            if not all(apple):
                raise ValueError("Sign in with Apple needs APPLE_CLIENT_ID, APPLE_TEAM_ID, APPLE_KEY_ID and APPLE_KEY_FILE")
            if not (ROOT / env["APPLE_KEY_FILE"]).is_file():
                raise ValueError("APPLE_KEY_FILE doesn't exist: %s" % env["APPLE_KEY_FILE"])
            if public_url.startswith("https://"):  # Apple refuses plain http and localhost
                self.providers.append("apple")

    def callback(self, provider):
        return "%s/auth/%s/callback" % (self.base, provider)

    def start(self, provider, origin):
        """Returns the provider's address to visit, and the state that ties the answer to this browser."""
        if provider not in self.providers:
            raise Problem(404, "not_found", "This sign-in isn’t available.")
        p, state, now = PROVIDERS[provider], secrets.token_urlsafe(32), time.time()
        wait = {"provider": provider, "origin": origin, "nonce": secrets.token_urlsafe(24),
                "verifier": secrets.token_urlsafe(48), "until": now + WAIT_SECONDS}
        with self.lock:
            self.waiting = {k: v for k, v in self.waiting.items() if v["until"] > now}
            if len(self.waiting) >= 5000:
                raise Problem(503, "busy", "Sign-in is busy. Please type your details instead.")
            self.waiting[state] = wait
        q = {"client_id": self.env[provider.upper() + "_CLIENT_ID"], "redirect_uri": self.callback(provider),
             "response_type": "code", "scope": p["scope"], "state": state, "nonce": wait["nonce"]}
        if provider == "google":
            q.update(prompt="select_account", code_challenge_method="S256",
                     code_challenge=b64(hashlib.sha256(wait["verifier"].encode()).digest()))
        else:
            q["response_mode"] = "form_post"  # Apple insists on this when asking for a name
        return p["authorize"] + "?" + urlencode(q), state

    def take(self, provider, state, cookie):
        """Uses up a state. It must come back once, in time, to the browser that started."""
        with self.lock:
            wait = self.waiting.get(state or "")
            if not wait or wait["provider"] != provider or not hmac.compare_digest(state.encode(), (cookie or "").encode()):
                return None
            del self.waiting[state]
        return wait if wait["until"] > time.time() else None

    def finish(self, wait, code, user=None):
        """Swaps the one-time code for the guest's name and confirmed email."""
        provider = wait["provider"]
        p, client = PROVIDERS[provider], self.env[provider.upper() + "_CLIENT_ID"]
        fields = {"grant_type": "authorization_code", "code": code, "client_id": client, "redirect_uri": self.callback(provider)}
        if provider == "google":
            fields.update(client_secret=self.env["GOOGLE_CLIENT_SECRET"], code_verifier=wait["verifier"])
        else:
            fields["client_secret"] = self.apple_secret()
        failed = Problem(502, "sign_in", "%s sign-in didn’t work. Please type your details instead." % p["label"])
        try:
            c = claims_of(self.post(p["token"], fields)["id_token"])
            good = (c["iss"] in p["issuers"] and c["aud"] == client and c["exp"] > time.time() - 60
                    and hmac.compare_digest(str(c["nonce"]), wait["nonce"]))
        except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError, TypeError) as e:
            print("%s sign-in failed: %s" % (p["label"], type(e).__name__ + (" %s" % e.code if hasattr(e, "code") else "")), flush=True)
            raise failed
        if not good:
            raise failed
        if not c.get("email") or str(c.get("email_verified")).lower() != "true":
            raise Problem(403, "sign_in", "%s hasn’t confirmed an email for that account. Please type your details instead." % p["label"])
        name = c.get("name") or ""
        if provider == "apple":  # sent beside the token, and only the first time a guest signs in
            try:
                n = json.loads(user or "{}")["name"]
                name = "%s %s" % (n.get("firstName") or "", n.get("lastName") or "")
            except (ValueError, KeyError, TypeError, AttributeError):
                name = ""
        return {"name": " ".join(str(name).split())[:80], "email": str(c["email"])[:200]}

    def apple_secret(self):
        now = int(time.time())
        head = {"alg": "ES256", "kid": self.env["APPLE_KEY_ID"]}
        body = {"iss": self.env["APPLE_TEAM_ID"], "iat": now, "exp": now + 300, "aud": "https://appleid.apple.com",
                "sub": self.env["APPLE_CLIENT_ID"]}
        text = ".".join(b64(json.dumps(x).encode()) for x in (head, body))
        der = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(ROOT / self.env["APPLE_KEY_FILE"])],
                             input=text.encode(), stdout=subprocess.PIPE, check=True, timeout=10).stdout
        return text + "." + b64(raw_signature(der))
