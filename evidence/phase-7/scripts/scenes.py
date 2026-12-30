"""Ruin one marked guest 100 times: `scenes.py SOCKET`. Every return is
compared in full, and a check job follows each scene."""

import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path

from mulligan.engine import Engine

SCENES = {
    "rm": ("pass", b"files are gone\n"),
    "drop": ("pass", b"database is gone\n"),
    "kill": ("pass", b"server is gone\n"),
    "panic": ("crash", None),
    "reboot": ("crash", None),
}


def md5(text):
    return hashlib.md5(text.encode()).hexdigest()


# Worked out here, not read from the guest.
rows = md5("".join(md5(str(n)) for n in range(1, 5001)))
known = "".join(f"{n}\n" for n in range(1, 100001))
good = (
    f"5000|{sum(range(1, 5001))}|{rows}\n{hashlib.sha256(known.encode()).hexdigest()}\n"
)

seen, bad = Counter(), 0
transport = ["--socket", sys.argv[1], "--prove", "1"]
command = ["/bin/sh", "/scene", "{test}"]
with Engine(Path.cwd() / "mulligan-host", transport, command, timeout=60) as engine:
    for turn in range(1, 21):
        for scene, (outcome, says) in SCENES.items():
            start = time.monotonic()
            hit = engine.request(scene)
            after = engine.request(f"check{turn}")
            ruined = hit.outcome == outcome and says in (None, hit.output)
            back = (after.outcome, after.output) == ("pass", good.encode())
            seen[scene] += ruined and back
            row = {"turn": turn, "scene": scene, "outcome": hit.outcome}
            row |= {"ruined": ruined, "back": back}
            row["seconds"] = round(time.monotonic() - start, 2)
            print(json.dumps(row), flush=True)
            if not (ruined and back):
                bad += 1
                print("WRONG", hit, after, flush=True)
print("ruined and back", dict(seen), "wrong", bad, "unmarked")
sys.exit(bad != 0)
