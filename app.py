"""Loopback-only desktop companion. Never expose this port to the network."""
import argparse
import getpass
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from scheduler import Invalid, ProviderError, Queue, Threads

WEB = Path(__file__).resolve().parent / "web"
ASSETS = {"/": ("index.html", "text/html"), "/ui.js": ("ui.js", "text/javascript"),
          "/fonts/inter.woff2": ("fonts/inter.woff2", "font/woff2"),
          "/fonts/manrope.woff2": ("fonts/manrope.woff2", "font/woff2"),
          "/style.css": ("style.css", "text/css")}


class Handler(BaseHTTPRequestHandler):
    server_version = "Local"
    sys_version = ""

    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(8)

    def send(self, code, payload, mime="application/json"):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; "
                         "object-src 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.send(403, {})
        if self.path == "/favicon.ico":
            return self.send(204, b"")
        if self.path not in ASSETS:
            return self.send(404, {})
        filename, mime = ASSETS[self.path]
        self.send(200, (WEB / filename).read_bytes(), mime)

    def do_POST(self):
        server = self.server
        if (self.path != "/queue" or self.headers.get("Host") != server.host or
                self.headers.get("Origin") != "http://" + server.host or
                not secrets.compare_digest(self.headers.get("X-Session", "").encode(), server.key.encode())):
            return self.send(403, {"error": "Reopen the link printed by the scheduler."})
        if self.headers.get("Content-Type") != "application/json" or "Transfer-Encoding" in self.headers:
            return self.send(415, {})
        try:
            size = int(self.headers.get("Content-Length", "-1"))
            if not 0 < size <= 131072:
                return self.send(413, {})
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise Invalid("Expected an object.")
            if data.get("action") != "list":
                if server.live and data.get("action") == "save" and data.get("due") is not None:
                    if data.get("confirm") != server.account:
                        raise Invalid("Confirm the live account first.")
                server.queue.change(data, int(time.time()))
            self.send(200, {"items": server.queue.items(), "live": server.live,
                            "account": server.account, "healthy": server.healthy})
        except Invalid as exc:
            self.send(400, {"error": str(exc)})
        except (ValueError, RecursionError):
            self.send(400, {"error": "Invalid JSON."})
        except sqlite3.Error:
            self.send(503, {"error": "Queue unavailable. Check storage and reload."})


def serve(queue, account, live):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.host = "127.0.0.1:" + str(server.server_port)
    server.key = secrets.token_urlsafe(32)
    server.account = account
    server.live = live
    server.queue = queue
    server.healthy = True
    return server


def worker(server, client, stop):
    while not stop.is_set():
        try:
            server.queue.tick(client, int(time.time()))
            server.healthy = True
        except sqlite3.Error:
            server.healthy = False
        stop.wait(3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", metavar="USERNAME", help="Enable publishing for this Threads handle")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--data", type=Path, default=Path.home() / ".local/share/itreds-scheduler")
    args = parser.parse_args()
    os.umask(0o077)
    client, account, scope = None, "studio.notes", "demo"
    if args.live is not None:
        if not sys.stdin.isatty():
            parser.error("Live mode requires an interactive terminal.")
        token = os.environ.pop("THREADS_ACCESS_TOKEN", "") or getpass.getpass("Threads user token: ")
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
        print("Local simulation. No posts will be published.")
    args.data.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = args.data / (scope + ".sqlite3")
    new = not db.exists()
    queue = Queue(db)
    if new and client is None:
        samples = json.loads((WEB.parent / "examples/drafts.json").read_text())
        now = int(time.time())
        for text, delay in zip(samples, [3600, 90000, None]):
            queue.change({"action": "save", "text": text, "due": now + delay if delay else None}, now)
    server = serve(queue, account, client is not None)
    url = "http://" + server.host + "/#" + server.key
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
        job.join()


if __name__ == "__main__":
    try:
        main()
    except ProviderError as error:
        raise SystemExit(str(error)) from None
