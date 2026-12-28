import io
import unittest

from examples.import_csv import convert


class Drafts(unittest.TestCase):
    def test_text_only(self):
        src = io.StringIO('text,scheduled\n"Hello, world",yes\n,yes\n"🌿",no\n')
        self.assertEqual(convert(src), ["Hello, world", "🌿"])

    def test_limits(self):
        for raw in ("unknown\nhello", "text\n", "text\n"+"x"*501, "text\n"+"x\n"*51):
            with self.assertRaises(ValueError):
                convert(io.StringIO(raw))
