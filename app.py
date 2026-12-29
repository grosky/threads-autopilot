"""Loopback-only desktop companion. Never expose this port to the network."""

import argparse
import getpass
import json
import os
import re
import secrets
import sqlite3
import ssl
import sys
import threading
import time
import webbrowser
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import agents
from accounts import Connections, Profile
from scheduler import Invalid, ProviderError, Queue, Threads

WEB = Path(__file__).resolve().parent / "web"
ASSETS = {
    "/": ("index.html", "text/html"),
    "/ui.js": ("ui.js", "text/javascript"),
    "/fonts/inter.woff2": ("fonts/inter.woff2", "font/woff2"),
    "/fonts/manrope.woff2": ("fonts/manrope.woff2", "font/woff2"),
    "/style.css": ("style.css", "text/css"),
}


class LocalServer(ThreadingHTTPServer):
    daemon_threads = False


class Handler(BaseHTTPRequestHandler):
    server_version = "Local"
    sys_version = ""

    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(8)

    def send(self, code, payload, mime="application/json", cookie=None):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload).encode()
        self.send_response(code)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; "
            "object-src 'none'; base-uri 'none'; form-action 'none'",
        )
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def oauth_redirect(self):
        params = parse_qs(urlsplit(self.path).query, max_num_fields=16)
        cookies = SimpleCookie(self.headers.get("Cookie", ""))
        bound = cookies.get("__Host-flow")
        ticket = self.server.hub.callback(
            params.get("state", [""])[0], bound.value if bound else "", params.get("code", [""])[0]
        )
        return "/#pending=" + ticket

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.send(403, {})
        if self.server.hub and self.server.hub.oauth and self.path.startswith("/callback?"):
            try:
                location = self.oauth_redirect()
            except (Invalid, ProviderError, ValueError, sqlite3.Error):
                location = "/#cancelled"
            self.send_response(303)
            self.send_header("Location", location)
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Set-Cookie", "__Host-flow=; Secure; HttpOnly; SameSite=Lax; Path=/; Max-Age=0"
            )
            self.end_headers()
            return
        if self.path == "/favicon.ico":
            return self.send(204, b"")
        if self.path not in ASSETS:
            return self.send(404, {})
        filename, mime = ASSETS[self.path]
        self.send(200, (WEB / filename).read_bytes(), mime)

    def automation(self):
        if (
            self.headers.get("Host") != self.server.host
            or "Origin" in self.headers
            or self.headers.get("Content-Type") != "application/json"
            or "Transfer-Encoding" in self.headers
        ):
            return self.send(403, {})
        try:
            size = int(self.headers.get("Content-Length", "-1"))
            if not 1 <= size <= 131072:
                return self.send(413, {})
            if self.path == "/v1/agent":
                result = agents.run(
                    self.server.hub,
                    self.headers.get("Authorization", ""),
                    json.loads(self.rfile.read(size)),
                )
                return (
                    self.send(200, result)
                    if result is not None
                    else self.send(403, {"error": "Reconnect your agent."})
                )
            count = self.server.hub.import_only(
                self.headers.get("Authorization", ""), json.loads(self.rfile.read(size))
            )
        except (Invalid, ProviderError) as exc:
            return self.send(400, {"error": str(exc)})
        except (ValueError, TypeError, RecursionError):
            return self.send(400, {})
        except sqlite3.Error:
            return self.send(503, {})
        if count is None:
            return self.send(403, {})
        return self.send(201, {"created": count})

    def do_POST(self):
        server = self.server
        if server.hub and self.path in ("/v1/drafts", "/v1/agent"):
            return self.automation()
        if (
            self.path != "/queue"
            or self.headers.get("Host") != server.host
            or self.headers.get("Origin") != server.origin
            or not secrets.compare_digest(
                self.headers.get("X-Session", "").encode(), server.key.encode()
            )
        ):
            return self.send(403, {"error": "Reopen the link printed by the scheduler."})
        if (
            self.headers.get("Content-Type") != "application/json"
            or "Transfer-Encoding" in self.headers
        ):
            return self.send(415, {})
        try:
            size = int(self.headers.get("Content-Length", "-1"))
            if not 0 < size <= 131072:
                return self.send(413, {})
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise Invalid("Expected an object.")
            action, hub = data.get("action"), server.hub
            if hub and action == "authorize":
                binding = secrets.token_urlsafe(32)
                url = hub.begin(binding)
                return self.send(
                    200,
                    {"url": url},
                    cookie="__Host-flow="
                    + binding
                    + "; Secure; HttpOnly; SameSite=Lax; Path=/; Max-Age=600",
                )
            if hub and action in ("verify", "pending"):
                ticket = (
                    hub.inspect(Threads(data.get("token")))
                    if action == "verify"
                    else data.get("ticket")
                )
                return self.send(200, hub.pending_info(ticket))
            extra = {}
            if hub:
                if action == "activate":
                    p = hub.activate(data.get("ticket"), data.get("confirm"))
                else:
                    p = hub.choose(data)
                if action in ("issue-agent", "revoke-agent"):
                    return self.send(200, agents.issue(hub, p, data))
                if action in ("issue-key", "revoke-key"):
                    return self.send(200, {"key": hub.draft_key(p, action == "issue-key")})
                queue, account, live, healthy = p.queue, p.handle, p.client is not None, p.healthy
                extra = dict(
                    profile=p.key,
                    agent=agents.describe(hub, p),
                    profiles=hub.public(),
                    oauth=bool(hub.oauth),
                    expires=p.expires,
                    warning=p.warning,
                )
            else:
                queue, account, live, healthy = (
                    server.queue,
                    server.account,
                    server.live,
                    server.healthy,
                )
            if action not in ("list", "activate", "disconnect"):
                if (
                    live
                    and action == "save"
                    and data.get("due") is not None
                    and data.get("confirm") != account
                ):
                    raise Invalid("Confirm the live account first.")
                if action == "approve":
                    if live and data.get("confirm") != account:
                        raise Invalid("Confirm the live account first.")
                    with queue.db() as db:
                        agents.approve(db, data.get("refs"), int(time.time()))
                else:
                    queue.change(data, int(time.time()))
            self.send(
                200, dict(items=queue.items(), live=live, account=account, healthy=healthy, **extra)
            )
        except ProviderError as exc:
            self.send(400, {"error": str(exc)})
        except Invalid as exc:
            self.send(400, {"error": str(exc)})
        except (ValueError, TypeError, RecursionError):
            self.send(400, {"error": "Invalid JSON."})
        except sqlite3.Error:
            self.send(503, {"error": "Queue unavailable. Check storage and reload."})


def serve(queue, account, live, port=0, container=False):
    server = LocalServer(("0.0.0.0" if container else "127.0.0.1", port), Handler)
    server.host = "127.0.0.1:" + str(server.server_port)
    server.origin = "http://" + server.host
    server.hub = None
    server.key = secrets.token_urlsafe(32)
    server.account = account
    server.live = live
    server.queue = queue
    server.healthy = True
    return server


def worker(server, client, stop):
    while not stop.is_set():
        try:
            now = int(time.time())
            if getattr(server, "hub", None):
                with server.hub.lock:
                    server.hub.cleanup()
            if isinstance(server, Profile):
                server.update_token(now)
                client = server.client
                if server.stop.is_set() or (server.expires and server.expires <= now):
                    stop.wait(3)
                    continue
            server.queue.tick(client, now, stop)
            server.healthy = True
        except sqlite3.Error:
            server.healthy = False
        stop.wait(3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", metavar="USERNAME", help="Enable publishing for this Threads handle"
    )
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--data", type=Path, default=Path.home() / ".local/share/itreds-scheduler")
    parser.add_argument(
        "--connect",
        action="store_true",
        help="Allow connecting live Threads profiles in the local UI",
    )
    parser.add_argument("--oauth-host", help="Local HTTPS domain for your Meta callback")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--container", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.connect and args.live is not None:
        parser.error("Choose --connect or --live.")
    if args.container and (not Path("/.dockerenv").exists() or not args.port):
        parser.error("Container mode needs Docker and a fixed port.")
    tls = oauth = None
    if args.oauth_host:
        if (
            not args.connect
            or not 1 <= args.port <= 65535
            or not re.fullmatch(r"[a-z0-9-]+(?:[.][a-z0-9-]+)+", args.oauth_host)
        ):
            parser.error("Use --connect, a local DNS name and a fixed --port for OAuth.")
        app_id = os.environ.get("THREADS_APP_ID", "")
        secret = os.environ.pop("THREADS_APP_SECRET", "")
        if not app_id.isdigit() or not secret:
            parser.error("Set THREADS_APP_ID and THREADS_APP_SECRET.")
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(os.environ["THREADS_TLS_CERT"], os.environ["THREADS_TLS_KEY"])
        address = args.oauth_host + (":" + str(args.port) if args.port != 443 else "")
        oauth = (app_id, secret, "https://" + address + "/callback")
    os.umask(0o077)
    client, account, scope = None, "studio.notes", "demo"
    if args.live is not None:
        if not sys.stdin.isatty():
            parser.error("Live mode requires an interactive terminal.")
        token = os.environ.pop("THREADS_ACCESS_TOKEN", "") or getpass.getpass(
            "Threads user token: "
        )
        client = Threads(token.strip())
        try:
            uid, account = client.identity()
        except ProviderError as error:
            parser.error(str(error))
        if args.live.lstrip("@").lower() != account.lower():
            parser.error("Token belongs to a different handle. Nothing scheduled.")
        scope = "live-" + uid
        print("LIVE. Due posts for @" + account + " will resume immediately.")
        if input("Type the handle without @ to continue: ").strip() != account:
            parser.error("Cancelled.")
    else:
        print(
            "Simulation until a profile is activated."
            if args.connect
            else "Local simulation. No posts will be published."
        )
    args.data.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = args.data / (scope + ".sqlite3")
    new = not db.exists()
    queue = Queue(db)
    if new and client is None:
        samples = json.loads((WEB.parent / "examples/drafts.json").read_text())
        now = int(time.time())
        for text, delay in zip(samples, [3600, 90000, None]):
            queue.change(
                {"action": "save", "text": text, "due": now + delay if delay else None}, now
            )
    server = serve(queue, account, client is not None, port=args.port, container=args.container)
    if tls:
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        server.host, server.origin = address, "https://" + address
    if args.connect:

        def start(profile):
            threading.Thread(
                target=worker, args=(profile, None, profile.stop), daemon=False
            ).start()

        server.hub = Connections(args.data, Profile("", account, queue, None), start, oauth)
    url = server.origin + "/#" + server.key
    print("Private local link (do not share):", url, flush=True)
    stop = threading.Event()
    job = threading.Thread(target=worker, args=(server, client, stop))
    job.start()
    try:
        if not args.no_browser:
            webbrowser.open(url)
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopping. Waiting for any active delivery.")
    finally:
        stop.set()
        server.server_close()
        if server.hub:
            with server.hub.lock:
                for profile in server.hub.profiles.values():
                    profile.stop.set()
        job.join()


if __name__ == "__main__":
    try:
        main()
    except ProviderError as error:
        raise SystemExit(str(error)) from None
