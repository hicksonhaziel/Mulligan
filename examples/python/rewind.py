"""Change a file in a running machine, then take the machine back.

    sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY \\
        .venv/bin/python examples/python/rewind.py MACHINE

Runs on the server that holds the machine. docs/install.md sets one up,
selected as `manual`, and shows how to run this. A machine can be marked once
each time it starts.
"""

import subprocess
import sys

from mulligan import Machine

machine = Machine(
    sys.argv[1], control="/usr/local/bin/virtax-rewind"
)  # where install/worker.sh puts the control tool


def guest(script: str) -> str:
    command = ["vx", "machine", "exec", machine.id, "--", "sh", "-c", script]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


guest("echo before > /root/note; sync")
with machine.mark() as mark:
    guest("echo after > /root/note; rm -rf /etc /usr; sync")
    pages = mark.rewind()
    print(f"back at the mark, {pages} pages thrown away")
    assert guest("cat /root/note") == "before\n"
