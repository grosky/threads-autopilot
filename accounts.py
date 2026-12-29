"""One trusted operator. Tokens live only in this process."""

import secrets
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import urlencode

from scheduler import Invalid, ProviderError, Queue, Threads, graph


def rotated(data):
    seconds = data.get("expires_in")
    if type(seconds) is not int or seconds <= 0:
        raise ProviderError("Could not verify the token lifetime.")
    return Threads(data.get("access_token")), int(time.time()) + seconds


@dataclass
class Profile:
    uid: str
    handle: str
    queue: Queue
    client: Threads | None = field(repr=False)
    expires: int = 0
    retry_at: int = 0
    warning: str = ""
    healthy: bool = True
    key: str = field(default_factory=lambda: secrets.token_urlsafe(16))
    stop: threading.Event = field(default_factory=threading.Event)

    def update_token(self, now):
        if not self.expires or now < max(self.retry_at, self.expires - 7 * 86400):
            return
        if now >= self.expires:
            self.warning = "Connection expired. Reconnect to resume delivery."
            return
        self.retry_at = now + 86400
        try:
            client, expires = rotated(self.client.refresh())
            if client.identity() != (self.uid, self.handle):
                raise ProviderError("Reconnect this account.")
            self.client, self.expires, self.warning = client, expires, ""
        except ProviderError:
            self.warning = "Token renewal failed. Reconnect before expiry."


class Connections:
    def __init__(self, base, default, start, oauth=None):
        self.keys = {}
        self.agents = {}
        self.base, self.default, self.start, self.oauth = base, default, start, oauth
        self.lock = threading.Lock()
        self.profiles = {default.key: default}
        self.pending = {}
        self.states = {}

    def begin(self, binding):
        if not self.oauth:
            raise Invalid("OAuth is not configured.")
        state = secrets.token_urlsafe(32)
        with self.lock:
            self.states = {state: (binding, time.monotonic() + 600)}
        app_id, _, redirect = self.oauth
        return "https://www.threads.com/oauth/authorize?" + urlencode(
            dict(
                client_id=app_id,
                redirect_uri=redirect,
                response_type="code",
                scope="threads_basic,threads_content_publish",
                state=state,
            )
        )

    def callback(self, state, binding, code):
        with self.lock:
            flow = self.states.pop(state, None)
        if not flow or not binding or flow[0] != binding or flow[1] < time.monotonic() or not code:
            raise Invalid("Sign-in expired or cancelled.")
        app_id, secret, redirect = self.oauth
        data = graph(
            "POST",
            "/oauth/access_token",
            client_id=app_id,
            client_secret=secret,
            redirect_uri=redirect,
            code=code,
            grant_type="authorization_code",
        )
        token = data.get("access_token")
        short = Threads(token)
        uid, _ = short.identity()
        if str(data.get("user_id")) != uid:
            raise ProviderError("Account check failed.")
        path = "/access_token?" + urlencode(
            dict(grant_type="th_exchange_token", client_secret=secret)
        )
        client, expires = rotated(graph("GET", path, token))
        return self.inspect(client, expires, uid)

    def cleanup(self):
        for ticket, (until, _) in list(self.pending.items()):
            if time.monotonic() >= until:
                del self.pending[ticket]

    def inspect(self, client, expires=0, expected=None):
        uid, handle = client.identity()
        if expected and uid != expected:
            raise ProviderError("Account check failed.")
        profile = Profile(uid, handle, Queue(self.base / f"live-{uid}.sqlite3"), client, expires)
        with self.lock:
            self.cleanup()
            self.pending = {profile.key: (time.monotonic() + 300, profile)}
        return profile.key

    def pending_info(self, ticket):
        with self.lock:
            self.cleanup()
            if ticket not in self.pending:
                raise Invalid("Connection expired. Start again.")
            p = self.pending[ticket][1]
            return dict(
                handle=p.handle,
                ticket=ticket,
                scheduled=sum(r["state"] == "scheduled" for r in p.queue.items()),
            )

    def activate(self, ticket, handle):
        with self.lock:
            self.cleanup()
            if ticket not in self.pending or self.pending[ticket][1].handle != handle:
                raise Invalid("Confirm the verified account first.")
            p = self.pending.pop(ticket)[1]
            if any(
                other.uid == p.uid or other.handle.casefold() == handle.casefold()
                for other in self.profiles.values()
                if other.client
            ):
                raise Invalid("Already connected. Disconnect before reconnecting.")
            self.profiles[p.key] = p
            self.start(p)
            return p

    def choose(self, data):
        with self.lock:
            self.cleanup()
            slot = data.get("profile")
            if slot is None and data.get("action") == "list":
                return self.default
            if not isinstance(slot, str) or slot not in self.profiles:
                raise Invalid("Select an active profile first.")
            p = self.profiles[slot]
            if data.get("action") == "disconnect":
                if p is self.default or data.get("confirm") != p.handle:
                    raise Invalid("Confirm the connected account.")
                self.keys.pop(p.key, None)
                self.agents.pop(p.key, None)
                p.stop.set()
                del self.profiles[slot]
                return self.default
            return p

    def public(self):
        with self.lock:
            return [
                dict(key=p.key, account=p.handle, live=p.client is not None)
                for p in self.profiles.values()
            ]

    def draft_key(self, profile, create):
        with self.lock:
            self.keys.pop(profile.key, None)
            if create and profile.key in self.profiles:
                key = "draft_" + secrets.token_urlsafe(32)
                self.keys[profile.key] = [key, time.monotonic() + 3600, 100]
                return key
            return ""

    def import_only(self, auth, payload):
        if (
            not isinstance(payload, dict)
            or set(payload) != {"texts"}
            or not isinstance(payload["texts"], list)
        ):
            raise Invalid("Send only a texts array.")
        with self.lock:
            for slot, access in self.keys.items():
                key, until, remaining = access
                if not secrets.compare_digest(auth.encode(), ("Bearer " + key).encode()):
                    continue
                count = len(payload["texts"])
                if time.monotonic() >= until or count > remaining:
                    break
                self.profiles[slot].queue.change(
                    {"action": "import", "texts": payload["texts"]}, int(time.time())
                )
                access[2] -= count
                return count
            return None
