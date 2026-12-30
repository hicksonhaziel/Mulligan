"""100 tiny jobs between two lines on stdin, so a watcher can bracket them."""
import sys, time
from mulligan import Machine
with Machine(sys.argv[1]).run(["/bin/echo", "{test}"]) as jobs:
    for n in range(10): jobs.request(f"warm{n}")
    print("ready", flush=True); sys.stdin.readline()
    t = time.time()
    good = sum(jobs.request(str(n)).output.decode().strip() == str(n) for n in range(100))
    print(f"done {good} of 100 right in {time.time()-t:.3f} s", flush=True); sys.stdin.readline()
