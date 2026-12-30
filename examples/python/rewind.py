"""Change a file in a running machine, then take the machine back.

    sudo python3 rewind.py MACHINE

Runs on the server that holds the machine. docs/install.md sets one up,
selected as `manual`. `vx` must be signed in for the user who runs this.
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
