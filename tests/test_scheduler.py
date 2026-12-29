import concurrent.futures
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs

import app
from scheduler import Invalid, ProviderError, Queue, Threads, validate


class Desk(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "queue.sqlite"
        self.q = Queue(self.path)
        self.save = dict(action="save", due=101, text="Here goes")

    def test_validate(self):
        for text, due in [("", 105), ("a"*501, 105), ("\x00", 105), ("a", 100), ("a", True),
                          ("a", "102"), ("a", 40_000_000), ("\ud800", None)]:
            with self.assertRaises(Invalid):
                validate(text, due, 100)
        self.assertEqual(validate("🍋"*500, 101, 100), "🍋"*500)

    def test_import_only_drafts(self):
        with self.assertRaises(Invalid):
            self.q.change(dict(action="import", texts=["fine", ""]), 100)
        self.assertFalse(self.q.items())
        self.q.change(dict(action="import", texts=["One", "Two"], due=101), 100)
        self.assertTrue(all(p["due"] is None and p["state"] == "draft" for p in self.q.items()))

    def test_stale_edit_and_delete(self):
        self.q.change(self.save, 100)
        old = dict(self.save, id=1, revision=1)
        self.q.change(dict(old, text="Updated"), 100)
        for action in ("save", "delete"):
            with self.assertRaises(Invalid):
                self.q.change(dict(old, action=action), 100)
        self.q.change(dict(old, action="delete", revision=2), 100)
        self.assertFalse(self.q.items())

    def test_suspend_resume_demo(self):
        self.q.change(self.save, 100)
        self.q.tick(None, 100)
        self.assertEqual(self.q.items()[0]["state"], "scheduled")
        Queue(self.path).tick(None, 101)
        self.assertEqual(self.q.items()[0]["state"], "simulated")

    def test_concurrent_claim(self):
        client = Mock()
        client.publish.return_value = "123"
        self.q.change(self.save, 100)
        with concurrent.futures.ThreadPoolExecutor(5) as pool:
            list(pool.map(lambda _: self.q.tick(client, 101), range(10)))
        client.publish.assert_called_once_with("Here goes")
        self.assertEqual(self.q.items()[0]["remote"], "123")

    def test_missed_deadline(self):
        self.q.change(self.save, 100)
        client = Mock()
        self.q.tick(client, 702)
        client.publish.assert_not_called()
        self.assertEqual(self.q.items()[0]["state"], "review")

    def test_uncertain_delivery_no_replay(self):
        client = Mock()
        client.publish.side_effect = TimeoutError("sensitive exception")
        self.q.change(self.save, 100)
        for ts in (101, 102, 1500):
            self.q.tick(client, ts)
        client.publish.assert_called_once()
        p = self.q.items()[0]
        self.assertEqual(p["state"], "review")
        self.assertNotIn("sensitive", p["note"])
        self.q.change(dict(action="recover", id=p["id"], revision=p["revision"]), 1500)
        self.assertEqual(self.q.items()[0]["state"], "draft")

    def test_interrupted_send(self):
        self.q.change(self.save, 100)
        with self.q.db() as db:
            db.execute("UPDATE posts SET state='sending',started=101")
        client = Mock()
        self.q.tick(client, 1100)
        client.publish.assert_not_called()
        self.assertEqual(self.q.items()[0]["state"], "review")


class Provider(unittest.TestCase):
    @patch("scheduler.time.sleep")
    @patch("scheduler.http.client.HTTPSConnection")
    def test_publish(self, connection, sleep):
        client = Threads("fixture-only")
        conn = connection.return_value
        response = conn.getresponse.return_value
        response.status = 200
        response.read.side_effect = [b'{"id":"7","username":"studio"}', b'{"id":"8"}',
                                     b'{"status":"IN_PROGRESS"}', b'{"status":"FINISHED"}', b'{"id":"9"}']
        self.assertEqual(client.identity(), ("7", "studio"))
        self.assertEqual(client.publish("A&B + 🍋"), "9")
        calls = conn.request.call_args_list
        self.assertEqual(parse_qs(calls[1].kwargs["body"].decode())["text"], ["A&B + 🍋"])
        self.assertEqual(calls[-1].args, ("POST", "/v1.0/me/threads_publish"))
        self.assertEqual(calls[-1].kwargs["body"], b"creation_id=8")
        for call in calls:
            self.assertNotIn("fixture-only", str(call.args))
            self.assertNotIn("fixture-only", str(call.kwargs["body"]))
        for call in connection.call_args_list:
            self.assertEqual(call.args[0], "graph.threads.com")

    @patch("scheduler.http.client.HTTPSConnection")
    def test_bad_reply(self, connection):
        conn = connection.return_value
        response = conn.getresponse.return_value
        for status in (200, 302, 401, 403, 429, 500):
            response.status = status
            response.read.return_value = b'{"id":"../private","error":"should stay private"}'
            with self.assertRaises(ProviderError) as err:
                Threads("fixture-only").publish("Hello")
            self.assertNotIn("private", str(err.exception))

    @patch("scheduler.time.sleep")
    def test_unready_never_publishes(self, sleep):
        for state in ("ERROR", "PUBLISHED", "IN_PROGRESS", "EXPIRED"):
            client = Threads("fixture-only")
            client.request = Mock(side_effect=[{"id": "42"}]+[{"status": state}]*6)
            with self.assertRaises(ProviderError):
                client.publish("Hello")
            self.assertFalse(any("threads_publish" in c.args[1] for c in client.request.call_args_list))


class LocalAPI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.server = app.serve(Queue(Path(tmp.name)/"test.db"), "studio", True)
        thread = threading.Thread(target=self.server.serve_forever)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def post(self, payload, **headers):
        values = {"Origin": "http://"+self.server.host, "X-Session": self.server.key,
                  "Content-Type": "application/json"}
        values.update(headers)
        conn = http.client.HTTPConnection(self.server.host, timeout=5)
        try:
            conn.request("POST", "/queue", json.dumps(payload), values)
            r = conn.getresponse()
            self.assertNotIn(self.server.key.encode(), r.read())
            return r.status
        finally:
            conn.close()

    def test_browser_boundary(self):
        for headers in [{"Host":"other.example"}, {"Origin":"https://other.example"},
                        {"X-Session":""}, {"X-Session":"other"}]:
            self.assertEqual(self.post({"action":"list"}, **headers), 403)
        self.assertEqual(self.post({}, **{"Content-Type":"text/plain"}), 415)
        self.assertEqual(self.post({"action":"list"}), 200)
        self.assertEqual(self.post({"action":"import","texts":["x"*132000]}), 413)

    def test_requires_confirmation(self):
        payload = dict(action="save", due=int(app.time.time())+60, text="test")
        self.assertEqual(self.post(payload), 400)
        self.assertEqual(self.post(dict(payload, confirm="studio")), 200)


if __name__ == "__main__":
    unittest.main()
