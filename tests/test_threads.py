import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from accounts import Connections, Profile
from scheduler import Invalid, Queue, Threads


class Publishing(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.q = Queue(self.base / "demo.sqlite3")
        self.media = {
            "kind": "IMAGE",
            "url": "https://static.example.org/desk.jpg",
            "alt": "Folding desk",
        }
        self.data = {
            "action": "save",
            "text": "Root",
            "media": self.media,
            "replies": ["First", "Last"],
            "due": 100,
        }
        self.demo = Profile("", "studio", self.q, None)
        self.start = Mock()
        self.hub = Connections(
            self.base, self.demo, self.start, ("321", "fixture", "https://desk.test:8000/callback")
        )

    def test_validate_parts(self):
        for url in [
            "http://static.example.org/a",
            "https://127.0.0.1/a",
            "https://x:y@example.org/",
            "data:file",
            "https://x.local/a",
            "https://example.org/path#data",
        ]:
            with self.assertRaises(Invalid):
                self.q.change(dict(self.data, media={**self.media, "url": url}), 1)
        for replies in [[""], ["a"] * 10, ["a" * 501], "a", [None]]:
            with self.assertRaises(Invalid):
                self.q.change(dict(self.data, replies=replies), 1)
        self.assertFalse(self.q.items())

    def test_order_and_storage(self):
        self.q.change(self.data, 1)
        self.q = Queue(self.q.path)
        client = Mock()
        client.publish.side_effect = ["80", "81", "82"]
        self.q.tick(client, 101)
        row = self.q.items()[0]
        self.assertEqual(row["delivered"], ["80", "81", "82"])
        self.assertEqual(row["remote"], "80")
        self.assertEqual(row["state"], "published")
        self.assertEqual(
            [x.kwargs for x in client.publish.call_args_list],
            [{"media": self.media}, {"reply_to": "80"}, {"reply_to": "81"}],
        )

    def test_partial_never_replayed(self):
        self.q.change(self.data, 1)
        client = Mock()
        client.publish.side_effect = ["80", TimeoutError("secret")]
        for n in (100, 110, 1500):
            self.q.tick(client, n)
        row = self.q.items()[0]
        self.assertEqual(row["delivered"], ["80"])
        self.assertEqual(row["state"], "review")
        self.assertEqual(client.publish.call_count, 2)
        with self.assertRaises(Invalid):
            self.q.change(dict(action="recover", id=1, revision=row["revision"]), 1500)

    @patch("scheduler.time.sleep")
    def test_media_and_reply_payload(self, sleep):
        for kind in ("VIDEO", "IMAGE"):
            client = Threads("fixture")
            client.request = Mock(side_effect=[{"id": "11"}, {"status": "FINISHED"}, {"id": "12"}])
            client.publish("caption", media={**self.media, "kind": kind})
            payload = client.request.call_args_list[0].kwargs
            self.assertEqual(
                payload,
                dict(
                    media_type=kind,
                    text="caption",
                    alt_text=self.media["alt"],
                    **{kind.lower() + "_url": self.media["url"]},
                ),
            )
        client.request = Mock(side_effect=[{"id": "13"}, {"status": "FINISHED"}, {"id": "14"}])
        client.publish("next", reply_to="12")
        self.assertEqual(client.request.call_args_list[0].kwargs["reply_to_id"], "12")

    def test_connect_never_starts_before_confirmation(self):
        client = Mock()
        client.identity.return_value = ("99", "alex")
        ticket = self.hub.inspect(client)
        self.start.assert_not_called()
        with self.assertRaises(Invalid):
            self.hub.activate(ticket, "another")
        p = self.hub.activate(ticket, "alex")
        self.start.assert_called_once_with(p)
        with self.assertRaises(Invalid):
            self.hub.activate(ticket, "alex")
        self.assertEqual(self.hub.choose({"action": "list"}), self.demo)
        self.assertEqual(self.hub.choose({"profile": p.key}), p)
        self.hub.choose({"action": "disconnect", "confirm": "alex", "profile": p.key})
        self.assertTrue(p.stop.is_set())
        with self.assertRaises(Invalid):
            self.hub.choose({"profile": p.key})

    def test_two_accounts_isolated(self):
        a, b = Mock(), Mock()
        a.identity.return_value = ("1", "alex")
        b.identity.return_value = ("2", "max")
        p = self.hub.activate(self.hub.inspect(a), "alex")
        p.queue.change(self.data, 1)
        other = self.hub.activate(self.hub.inspect(b), "max")
        self.assertFalse(other.queue.items())
        self.assertFalse(self.q.items())
        self.assertEqual(len(self.hub.public()), 3)
        with self.assertRaises(Invalid):
            self.hub.activate(self.hub.inspect(b), "max")

    @patch("accounts.graph")
    @patch("accounts.Threads.identity", return_value=("123", "studio"))
    def test_callback_once(self, identity, graph):
        graph.side_effect = [
            {"access_token": "sample", "user_id": 123},
            {"access_token": "extended", "expires_in": 5100000},
        ]
        auth = self.hub.begin("cookie")
        params = parse_qs(urlsplit(auth).query)
        self.assertNotIn("fixture", auth)
        state = params["state"][0]
        ticket = self.hub.callback(state, "cookie", "approved")
        with self.assertRaises(Invalid):
            self.hub.callback(state, "cookie", "approved")
        self.assertNotIn("extended", json.dumps(self.hub.pending_info(ticket)))
        self.start.assert_not_called()
        self.assertGreater(self.hub.activate(ticket, "studio").expires, time.time())

    @patch("accounts.graph")
    def test_unbound_callback(self, graph):
        state = parse_qs(urlsplit(self.hub.begin("cookie")).query)["state"][0]
        with self.assertRaises(Invalid):
            self.hub.callback(state, "other", "approved")
        graph.assert_not_called()

    @patch("accounts.Threads.identity", return_value=("999", "wrong"))
    def test_refresh_never_switches_account(self, identity):
        client = Mock()
        client.refresh.return_value = {"access_token": "new", "expires_in": 5000000}
        profile = Profile("123", "studio", self.q, client, expires=3000)
        profile.update_token(100)
        self.assertIs(profile.client, client)
        self.assertTrue(profile.warning)

    @patch("accounts.Threads.identity", return_value=("123", "studio"))
    def test_refresh(self, identity):
        client = Mock()
        client.refresh.return_value = {"access_token": "new", "expires_in": 5000000}
        profile = Profile("123", "studio", self.q, client, expires=3000)
        profile.update_token(100)
        self.assertIsNot(profile.client, client)
        self.assertGreater(profile.expires, time.time())
