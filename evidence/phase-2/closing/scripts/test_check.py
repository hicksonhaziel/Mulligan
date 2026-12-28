"""Exercise the checker on copies of the original ten-round transcript."""

import unittest

import check


class Transcript(unittest.TestCase):
    def setUp(self):
        self.text = check.read("sample") + "\nCONSOLE kernel=0 cuts=0\n"
        check.load(self.text, 10)
        check.console(self.text, 10)

    def test_one_digit(self):
        with self.assertRaises(ValueError):
            check.load(self.text.replace("nonce=1418431533", "nonce=1418431534"), 10)

    def test_missing_round(self):
        data = (
            self.text.split("BOTH 1418431533")[0]
            + "BOTH 2227825642"
            + self.text.split("BOTH 2227825642")[1]
        )
        with self.assertRaises(ValueError):
            check.load(data, 10)

    def test_extra_kernel_line(self):
        with self.assertRaises(ValueError):
            check.console(self.text + "KERNEL run=10 changed\n", 10)

    def test_bad_progress(self):
        with self.assertRaises(ValueError):
            check.load(self.text.replace("loops=15 forks=0", "loops=15 forks=1"), 10)

    def test_cuts_and_warnings(self):
        text = self.text.replace("kernel=0 cuts=0", "kernel=1 cuts=1")
        check.console(text + 'CUT run=1 "init"\nKERNEL run=2 info\n', 10)
        with self.assertRaises(ValueError):
            check.console(text + 'CUT run=1 "init"\nKERNEL run=2 BUG: oops\n', 10)

    def test_host(self):
        text = "Clock source after=tsc\nHost warning/error lines before=8 after=9\nHOST [  0.23] "
        check.host(text + "kauditd_printk_skb: 5 callbacks suppressed")
        for name in ("kvm", "virtax_host", "BUG", "WARNING", "unrecognised"):
            with self.assertRaises(ValueError):
                check.host(
                    text
                    + (
                        f"workqueue: {name} hogged CPU for a while"
                        if name != "unrecognised"
                        else name
                    )
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
