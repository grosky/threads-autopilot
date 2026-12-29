import unittest

from build_demo import build


class Offline(unittest.TestCase):
    def test_isolated_demo(self):
        html = build()
        for forbidden in (
            "fetch(",
            "userToken",
            "copy-agent",
            "issue-agent",
            "accessChange(",
            "sessionStorage",
            "/queue",
            "location.assign",
            "<dialog",
            "Meta fetches this file",
        ):
            self.assertNotIn(forbidden, html)
        for required in (
            "connect-src 'none'",
            "Nothing is saved or published",
            "function addReply",
            "async function request(data){return local(data)}",
            "Try hosted itreds",
            "const preview = true",
            "function sync",
        ):
            self.assertIn(required, html)
