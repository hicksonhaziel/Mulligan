"""Drive one installed machine through the Python client.

`mark ID` relays orders from the SDK script, which changes and reads a
file in the guest between them. `run ID` sends jobs that each fail if a
file of the previous job is still there.
"""

import sys
from pathlib import Path

from mulligan.client import Machine

mode, id = sys.argv[1:]
machine = Machine(id, control=Path.cwd() / "rewind", host=Path.cwd() / "mulligan-host")
if mode == "mark":
    print("ready client", flush=True)
    assert input() == "mark"
    with machine.mark() as mark:
        print("mark ok client", flush=True)
        while (order := input()) != "unmark":
            assert order == "rewind"
            print(f"rewind ok released={mark.rewind()}", flush=True)
    print("unmark ok client", flush=True)
else:
    assert mode == "run"
    with machine.run(["/bin/sh", "-c", "cd /tmp && exec /bin/sh /job {test}"]) as jobs:
        for n in range(1, 21):
            reply = jobs.request(str(n))
            assert (reply.outcome, reply.omitted) == ("pass", 0), reply
            assert reply.output == f"done-{n}\n".encode(), reply
    print("20 exact replies, unmark acknowledged")
