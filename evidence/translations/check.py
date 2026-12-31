"""Recount the runs on GitHub's machines: `python3 check.py`, `python3 check.py fixed`."""

import re
import sys
from pathlib import Path

shown = 0
folder = Path(__file__).parent / (sys.argv[1] if len(sys.argv) > 1 else "logs")
logs = sorted(folder.glob("*.log"))
assert len(logs) == 4
for log in logs:
    text = log.read_text()
    assert "test result: ok. 1 passed; 0 failed" in text, log.name
    rounds = re.findall(r"(\w+) tables_back=(\w+) rounds=1000 wrong=(\d+)", text)
    control, ours, without, again = (int(wrong) for *_, wrong in rounds)
    kinds = [(fault, back) for fault, back, _ in rounds]
    assert kinds == [("None", "false"), ("None", "true"), ("Translations", "true"), ("None", "true")]
    assert control == 1000 and ours == again == 0, log.name
    shown += without > 0
    processor = re.search(r"model name\s*: (.*)", text)[1]
    print(f"{processor}: ours 0 of 2,000 wrong, without the flush {without:,} of 1,000")
print(f"{shown} of {len(logs)} machines show the missing flush")
