"""Reject missing, repeated, mislabeled and misordered evidence."""

import unittest

from check import check_root, read, same_file, sequence


class Replay(unittest.TestCase):
    def test_extra_filesystem_diagnostic(self):
        control = read("root-recheck")
        check_root(control)
        for token in ["replay_exit=0", "fsck_exit=0", "totals_exit=1", "final_exit=0"]:
            with self.subTest(token=token), self.assertRaises(ValueError):
                check_root(control.replace(token, "bad group bitmap\n" + token))

    def test_conflicting_digests(self):
        live = read("notebook")
        same_file("vmlinuz", read("drained"), live)
        for other in ["", live + "f" * 64 + "  vmlinuz\n"]:
            with self.assertRaises(ValueError):
                same_file("vmlinuz", live, other)

    def test_bad_evidence(self):
        smoke = read("notebook-smoke")
        for original, substitute in [
            ("seq=2 epoch=2", "seq=1 epoch=2"),
            ("seq=2 epoch=2", "seq=2 epoch=1"),
            ("RESULT seq=3", "missing"),
            ("BOUNDARY job=1", "BOUNDARY job=2"),
            ("event=F state=2 verdict=Crashed", "event=B state=3 verdict=Passed"),
            ("signal=Some(9)", "signal=Some(1)"),
            ("event=T state=4", "event=T state=3"),
            ("outside=true", "outside=false"),
            ("next_ms=3000", "next_ms=100"),
            ("Clock source after=tsc", "HOST WARNING: failure\nClock source after=tsc"),
        ]:
            with self.subTest(original=original):
                self.assertIn(original, smoke)
                with self.assertRaises(ValueError):
                    sequence(smoke.replace(original, substitute, 1), 3, False)


if __name__ == "__main__":
    unittest.main()
