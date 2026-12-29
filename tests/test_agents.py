import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock
from unittest.mock import call as called

import agent
import agents
import app
from accounts import Connections, Profile
from scheduler import Invalid, ProviderError, Queue


class AgentTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.q = Queue(base / "sim.db")
        self.p = Profile("", "test", self.q, None)
        self.h = Connections(base, self.p, lambda _: None)
        self.now = int(time.time())
        self.batch = dict(
            plan="launch",
            posts=[
                dict(text="First", at=agents.iso(self.now + 600)),
                dict(text="Last", at=agents.iso(self.now + 1200)),
            ],
        )
        self.auth()

    def auth(self, mode="review", **options):
        self.key = agents.issue(self.h, self.p, dict(confirm="test", mode=mode, **options))["key"]

    def send(self, op, **data):
        return agents.run(self.h, "Bearer " + self.key, dict(action=op, **data))

    def test_api(self):
        s = app.serve(self.q, "test", False)
        s.hub = self.h
        threading.Thread(target=s.serve_forever).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        profile = agent.call(s.origin, self.key, "profile")
        self.assertFalse(profile["live"])
        self.assertEqual(
            agent.call(s.origin, self.key, "plan", **self.batch)["posts"][0]["state"], "draft"
        )
        agents.issue(self.h, self.p, dict(action="revoke-agent"))
        with self.assertRaises(ValueError):
            agent.call(s.origin, self.key, "list")

    def test_saved_key(self):
        path = Path(self.q.path).parent / "private" / "session.json"
        with unittest.mock.patch("agent.call", return_value={"handle": "test"}):
            agent.link(path, "http://127.0.0.1:8765", self.key)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertIn(self.key, path.read_text())

    def test_profile_isolation(self):
        other = Profile("234", "other", Queue(Path(self.q.path).parent / "other.db"), None)
        self.h.profiles[other.key] = other
        token = agents.issue(self.h, other, dict(mode="auto", confirm="other"))["key"]
        self.send("plan", **self.batch)
        self.assertEqual(agents.run(self.h, "Bearer " + token, dict(action="list"))["posts"], [])
        with self.assertRaises(Invalid):
            agents.run(self.h, "Bearer " + token, dict(action="cancel", id=1, revision=1))
        self.assertEqual(len(self.send("list")["posts"]), 2)

    def test_batch_rollback_and_retry(self):
        self.auth("auto")
        for bad in [
            {"text": ""},
            {"text": "ok", "at": "2030-01-01"},
            {"text": "again", "at": agents.iso(self.now + 602)},
        ]:
            with self.assertRaises(Invalid):
                self.send("plan", plan="launch", posts=[self.batch["posts"][0], bad])
            self.assertFalse(self.q.items())
        self.send("plan", **self.batch)
        self.assertTrue(self.send("plan", **self.batch)["reused"])
        with self.assertRaises(Invalid):
            self.send("plan", plan="launch", posts=[dict(text="different")])
        self.assertEqual(len(self.q.items()), 2)

    def test_review_approval_atomic_and_locks(self):
        with self.assertRaises(Invalid):
            self.send("plan", plan="now", posts=[dict(text="no", at="now")])
        rows = self.send("plan", **self.batch)["posts"]
        self.q.tick(None, self.now + 1250)
        self.assertTrue(all(not r["due"] for r in self.q.items()))
        refs = [dict(id=r["id"], revision=r["revision"]) for r in rows]
        with self.assertRaises(Invalid), self.q.db() as db:
            agents.approve(db, [refs[0], dict(refs[1], revision=22)], self.now)
        self.assertTrue(all(not r["due"] for r in self.q.items()))
        with self.q.db() as db:
            agents.approve(db, refs, self.now)
        self.auth("auto")
        with self.assertRaises(Invalid):
            self.send("cancel", id=rows[0]["id"], revision=2)
        self.q.tick(None, self.now + 601)
        self.assertEqual(self.send("list")["posts"][0]["state"], "simulated")

    def test_human_edits_private(self):
        self.q.change(dict(action="save", text="private"), self.now)
        self.assertFalse(self.send("list")["posts"])
        with self.assertRaises(Invalid):
            self.send("cancel", id=1, revision=1)
        self.send("plan", **self.batch)
        self.q.change(dict(action="save", text="operator", id=2, revision=1), self.now)
        self.assertEqual(len(self.send("plan", **self.batch)["posts"]), 1)
        self.assertNotIn("operator", str(self.send("list")))

    def test_update_cancel_and_rotate(self):
        self.auth("auto")
        self.send("plan", **self.batch)
        self.send("update", id=1, revision=1, post=dict(text="Changed", at="now"))
        with self.assertRaises(Invalid):
            self.send("cancel", id=1, revision=1)
        self.assertEqual(self.send("cancel", id=1, revision=2)["state"], "cancelled")
        old = self.key
        self.auth()
        self.assertIsNone(agents.run(self.h, "Bearer " + old, {"action": "profile"}))
        self.assertFalse(self.send("list")["posts"][1]["editable"])
        self.h.agents[self.p.key].expires = self.now
        self.assertIsNone(self.send("list"))

    def test_auto_delivery_and_receipts(self):
        client = self.p.client = Mock()
        with self.assertRaises(Invalid):
            self.auth("auto")
        self.auth("auto", allow_publish=True)
        client.publish.side_effect = ["222", "223"]
        self.send("plan", plan="product", posts=[dict(text="Root", at="now", replies=["Reply"])])
        self.q.tick(client, self.now + 20)
        self.assertEqual(
            client.publish.call_args_list, [called("Root"), called("Reply", reply_to="222")]
        )
        self.assertEqual(self.send("list")["posts"][0]["published_ids"], ["222", "223"])
        with self.assertRaises(Invalid):
            self.send("insights", id=1)
        self.auth(insights=True)
        client.request.return_value = {"data": [dict(name="views", values=[{"value": 43}])]}
        self.assertEqual(self.send("insights", id=1)["metrics"], {"views": 43})

    def test_no_replay_after_failure(self):
        client = self.p.client = Mock()
        self.auth("auto", allow_publish=True)
        client.publish.side_effect = ProviderError("uncertain")
        self.send("plan", **self.batch)
        for t in (601, 630):
            self.q.tick(client, self.now + t)
        client.publish.assert_called_once()
        self.assertEqual(self.send("list")["posts"][0]["state"], "review")
