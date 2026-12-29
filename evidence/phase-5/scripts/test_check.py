"""Verify that replay refuses altered records without rewriting any log."""

import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

import check


class Archive(unittest.TestCase):
    def test_baseline(self):
        with redirect_stdout(StringIO()):
            check.book("baseline", "all", 1000)
        mutations = [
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
        ]
        self.reject("baseline", mutations, check.book, "baseline", "all", 1000)

    def test_storage(self):
        self.reject(
            "disk-hot",
            [
                ("DISK inserted 2 checkpoint", "DISK inserted 1 checkpoint"),
                ("empty amcheck=ok", "empty amcheck=failed"),
                ("generation=4 ", "generation=5 "),
                ("limit=4096", "limit=8192"),
                ("BACKING writes=0", "BACKING writes=1"),
                ("fsck_exit=0", "fsck_exit=4"),
            ],
            check.disk,
            "disk-hot",
        )

    def test_pressure(self):
        self.reject(
            "pressure",
            [
                ("away=1024", "away=1008"),
                ("caught 7", "missed 7"),
                ("bytes=ok ownership=ok", "bytes=ok ownership=wrong"),
            ],
            check.pressure,
        )

    def test_stop_output(self):
        name = "curve-hot-before"
        text = check.read(name)
        self.assertIn("KERNEL run=95 TOUCHED seq=96 pages=0", text)
        with (
            redirect_stdout(StringIO()),
            self.assertRaisesRegex(ValueError, "curve width"),
        ):
            check.curve("hot", name)
        with redirect_stdout(StringIO()):
            self.reject(
                name,
                [
                    ("hrtimer: interrupt took", "kvm: interrupt took"),
                    ("hrtimer: interrupt took", "hrtimer: interrupt took WARNING"),
                    ("hrtimer: interrupt took", "virtax_host: interrupt took"),
                    ("before=9 after=10", "before=9 after=9"),
                ],
                check.host,
                name,
                "curve hot 85",
                2,
            )

    def test_paired_release(self):
        self.reject(
            "speed-pair",
            [
                ("PAIR run=2 policy=Runs", "PAIR run=2 policy=All"),
                ("run=2 delay_us=7533", "run=2 delay_us=7534"),
                ("nonce=2227825642", "nonce=1418431533"),
                ("run=2 kept=0 calls=106", "run=2 kept=0 calls=1"),
            ],
            check.load_case,
            "speed-pair",
            240,
        )

    def reject(self, log, mutations, verify, *args):
        original = check.read
        text = original(log)
        for key, value in mutations:
            self.assertIn(key, text)
            changed = text.replace(key, value, 1)

            def load(name, changed=changed):
                return changed if name == log else original(name)

            with (
                self.subTest(key=key),
                patch.object(check, "read", load),
                self.assertRaises(ValueError),
            ):
                verify(*args)


if __name__ == "__main__":
    unittest.main()
