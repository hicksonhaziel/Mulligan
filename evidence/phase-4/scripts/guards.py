"""Demonstrate which host tests fail when each protocol guard is lost.

Work on temporary copies. Fault 8 belongs to Virtax's port handler and
has its own thread identity test in the VMM. No VM is needed here.
"""

import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HOST = "runner/src/main.rs"
BOOK = "notebook/src/lib.rs"
EARLY = 'assert!(self.parked, "publication after resume");'
CASES = [
    (1, "old_sequence", BOOK, "|| self.get(RECORD) != seq", ""),
    (
        2,
        "bad_checksum",
        BOOK,
        "checksum(epoch, seq, status, &output) != self.get(RECORD + 16)",
        "false",
    ),
    (
        3,
        "epoch_not_raised",
        HOST,
        "book.job() != Some((self.epoch, self.epoch, task))",
        "book.job().is_none()",
    ),
    (4, "late_publication", HOST, EARLY, ""),
    (5, "notebook_rolled_back", HOST, "|| book.epoch() != seq", ""),
    (6, "lost_bell", HOST, "b'T' => Verdict::Timeout", "b'T' => Verdict::Passed"),
    (7, "duplicate_bell", HOST, "_ => Verdict::Invalid", "_ => Verdict::Passed"),
    (
        9,
        "fall_overrides_valid_record",
        HOST,
        "b'F' => Verdict::Crashed",
        "b'F' => Verdict::Passed",
    ),
    (10, "timeout_without_rewind", HOST, EARLY, ""),
]


def test(work, case=None):
    args = ["cargo", "test", "--quiet", "--locked", "--offline", "-p", "mulligan-host"]
    if case:
        args += ["--", "--exact", "tests::" + case]
    proc = subprocess.run(
        args, check=False, cwd=work, capture_output=True, text=True, timeout=120
    )
    if case:
        ok = (
            proc.returncode == 101
            and f"tests::{case} --- FAILED" in proc.stdout
            and "0 passed; 1 failed" in proc.stdout
        )
    else:
        ok = proc.returncode == 0 and "9 passed; 0 failed" in proc.stdout
    if not ok:
        raise RuntimeError(proc.stderr + proc.stdout)
    print(
        proc.returncode,
        next(s for s in proc.stdout.splitlines() if s.startswith("test result:")),
    )


def main():
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        for name in ["Cargo.lock", "Cargo.toml"]:
            shutil.copyfile(ROOT / name, work / name)
        for name in ["agent", "notebook", "runner"]:
            shutil.copytree(
                ROOT / name, work / name, ignore=shutil.ignore_patterns("target")
            )
        test(work)
        for n, case, path, guard, changed in CASES:
            original = (ROOT / path).read_text()
            if original.count(guard) != 1:
                raise ValueError(guard)
            print(f"fault={n} test={case}", flush=True)
            (work / path).write_text(original.replace(guard, changed))
            test(work, case)
            (work / path).write_text(original)
        test(work)


if __name__ == "__main__":
    main()
