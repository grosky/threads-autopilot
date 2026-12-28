import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

import app


class LiveStartup(unittest.TestCase):
    def start(self, handle, answer):
        with tempfile.TemporaryDirectory() as work:
            args = ["app.py", "--data", work, "--live", handle, "--no-browser"]
            fake = Mock()
            fake.identity.return_value = ("123", "studio")
            with (patch("sys.argv", args), patch("sys.stdin.isatty", return_value=True),
                  patch.dict(os.environ, {"THREADS_ACCESS_TOKEN": "fixture-only"}),
                  patch("builtins.input", return_value=answer), patch("builtins.print"),
                  patch.object(app, "Threads", return_value=fake),
                  patch.object(app, "serve") as server,
                  patch.object(app.threading, "Thread"), patch("sys.stderr")):
                app.main()
                self.assertEqual(server.call_args.args[0].path, Path(work) / "live-123.sqlite3")
                self.assertEqual(server.call_args.args[1:], ("studio", True))
                self.assertNotIn("THREADS_ACCESS_TOKEN", os.environ)

    def test_confirm_account(self):
        self.start("@studio", "studio")

    def test_wrong_account(self):
        with self.assertRaises(SystemExit):
            self.start("someone_else", "studio")

    def test_cancelled(self):
        with self.assertRaises(SystemExit):
            self.start("studio", "no")
