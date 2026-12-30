"""Run a few jobs. Each starts from the same marked instant.

    sudo python3 jobs.py MACHINE

The machine is selected as `commands` and runs `mulligan-agent serve`.
docs/notebook.md describes both.
"""

import sys

from mulligan import Machine

SCRIPT = 'test ! -e /root/seen && touch /root/seen && echo "job $1 sees a clean disk"'

with Machine(sys.argv[1]).run(["/bin/sh", "-c", SCRIPT, "job", "{test}"]) as jobs:
    for number in range(1, 6):
        reply = jobs.request(str(number))
        print(reply.outcome, reply.output.decode().strip(), f"{reply.elapsed_us} us")
