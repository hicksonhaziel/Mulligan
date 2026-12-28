"""Verify that replay refuses altered records without rewriting any log."""

import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

import check


class Archive(unittest.TestCase):
    def test_baseline(self):
        text = check.read("baseline")
        with redirect_stdout(StringIO()):
            check.book("baseline", "all", 1000)
        original = check.read
        for key, value in [
            ("seq=2 epoch=2", "seq=1 epoch=2"),
            ("seq=2 epoch=2", "seq=2 epoch=1"),
            ("job=100 event=B full=true", "job=100 event=B full=false"),
            ("job=99 event=B", "job=99 event=I"),
            ("busy=1", "busy=0"),
            ("outside=true", "outside=false"),
            ("limit=0 calls=1", "limit=2 calls=1"),
            ("verdict=Failed", "verdict=Passed"),
            ("verdict=Crashed", "verdict=Passed"),
            ("kept=4096 omitted=6", "kept=4096 omitted=0"),
            ("BadBell event=I", "BadBell event=F"),
            ("Clock source after=tsc", "HOST WARNING: fault\nClock source after=tsc"),
        ]:
            self.assertIn(key, text)
            changed = text.replace(key, value, 1)

            def load(name, changed=changed):
                return changed if name == "baseline" else original(name)

            with (
                self.subTest(key=key),
                patch.object(check, "read", load),
                self.assertRaises(ValueError),
            ):
                check.book("baseline", "all", 1000)


if __name__ == "__main__":
    unittest.main()
