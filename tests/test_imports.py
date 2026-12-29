import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import app
from accounts import Connections, Profile
from drafts import submit
from scheduler import Queue


class Session(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.demo = Profile("", "studio", Queue(base / "demo.sqlite3"), None)
        self.s = app.serve(self.demo.queue, "studio", False)
        self.h = self.s.hub = Connections(base, self.demo, lambda p: None)
        threading.Thread(target=self.s.serve_forever).start()
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)

    def call(self, action, **kw):
        conn = http.client.HTTPConnection(self.s.host, timeout=4)
        try:
            conn.request(
                "POST",
                "/queue",
                json.dumps(dict(action=action, **kw)),
                {
                    "Content-Type": "application/json",
                    "Origin": self.s.origin,
                    "X-Session": self.s.key,
                },
            )
            response = conn.getresponse()
            body = response.read()
            self.assertNotIn(b"fake-credential", body)
            return response.status, json.loads(body)
        finally:
            conn.close()

    def test_api_drafts_only(self):
        _, data = self.call("issue-key", profile=self.demo.key)
        key = data["key"]
        self.assertEqual(submit(self.s.origin, key, ["a", "b"]), 2)
        self.assertTrue(
            all(r["state"] == "draft" and r["due"] is None for r in self.demo.queue.items())
        )
        with self.assertRaises(ValueError):
            submit(self.s.origin, key, ["a"] * 51)
        self.call("revoke-key", profile=self.demo.key)
        with self.assertRaises(ValueError):
            submit(self.s.origin, key, ["c"])
        self.assertEqual(len(self.demo.queue.items()), 2)

    def test_quota_and_expiry(self):
        with patch("accounts.time.monotonic", return_value=1):
            key = self.h.draft_key(self.demo, True)
            for _ in range(2):
                self.assertEqual(submit(self.s.origin, key, ["a"] * 50), 50)
            with self.assertRaises(ValueError):
                submit(self.s.origin, key, ["extra"])
            replacement = self.h.draft_key(self.demo, True)
        with patch("accounts.time.monotonic", return_value=4000):
            with self.assertRaises(ValueError):
                submit(self.s.origin, replacement, ["late"])

    @patch("accounts.Threads.identity", return_value=("123", "writer"))
    def test_activation_and_disconnection(self, identity):
        _, data = self.call("verify", token="fake-credential")
        self.assertEqual(len(self.h.public()), 1)
        _, session = self.call("activate", ticket=data["ticket"], confirm="writer")
        self.assertTrue(session["live"])
        key = session["profile"]
        self.assertEqual(
            self.call("save", profile=key, text="Hi", due=int(app.time.time()) + 600)[0], 400
        )
        self.assertEqual(self.call("save", profile=key, text="Hi")[0], 200)
        self.assertEqual(self.demo.queue.items(), [])
        _, data = self.call("issue-key", profile=key)
        self.assertFalse(self.call("disconnect", profile=key, confirm="writer")[1]["live"])
        with self.assertRaises(ValueError):
            submit(self.s.origin, data["key"], ["x"])
        self.assertEqual(self.call("save", profile=key, text="Hi")[0], 400)
