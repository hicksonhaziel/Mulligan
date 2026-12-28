"""Reject damaged and incomplete reports, even when the command returned zero."""

import unittest
from pathlib import Path

from root_check import JOURNAL, replay, report

LOGS = Path(__file__).resolve().parent.parent / "logs"


def captured(name):
    data = (LOGS / (name + ".log")).read_text()
    return ("Pass 1:" + data.split("\nPass 1:")[1].split("volume.")[0]).replace(
        "fsck_exit=0\n", ""
    )


class Reports(unittest.TestCase):
    def test_exact_replay(self):
        replay(JOURNAL + "\n", 0)
        for text, rc in [
            (JOURNAL, 1),
            ("", 0),
            (JOURNAL + "\n" + JOURNAL, 0),
            (JOURNAL + "\nfixed", 0),
        ]:
            with self.subTest(text=text, rc=rc), self.assertRaises(ValueError):
                replay(text, rc)

    def test_stale_totals_only_on_live_copy(self):
        live = captured("disk-unfrozen")
        self.assertEqual(report(live, 0, True), {"blocks": 59, "inodes": 5})
        with self.assertRaises(ValueError):
            report(live, 0, False)
        for old, new in [
            ("count wrong", "count wrong for group #0"),
            ("Fix? no", "Fix? yes"),
            ("Pass 3:", ""),
            ("Free inodes", "Free blocks"),
            ("Pass 1:", "Unexpected\nPass 1:"),
        ]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                report(live.replace(old, new, 1), 0, True)

    def test_clean_scan_required(self):
        clean = captured("disk")
        self.assertEqual(report(clean, 0, False), {})
        for text, rc in [
            (clean, 1),
            (clean + "Fix? no\n", 0),
            ("", 0),
            (clean + "Block bitmap differences: -1234", 0),
        ]:
            with self.subTest(rc=rc), self.assertRaises(ValueError):
                report(text, rc, False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
