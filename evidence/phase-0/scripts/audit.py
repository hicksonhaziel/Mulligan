"""Compare the actual memory test names with the frozen gate on disk."""
from pathlib import Path
import re

here = Path(__file__).resolve().parents[1] / "logs"
source = here.parents[2] / "virtax/worker/kernel/tests/memory"
all_tests = {line.removesuffix(": test") for line in
             (here / "memory-list.log").read_text().splitlines() if line.endswith(": test")}
hooks = {line for line in (source / "hooked").read_text().splitlines()
         if line and not line.startswith("#")}
if len(all_tests) != 123 or not hooks < all_tests or len(hooks) != 21:
    raise ValueError("Check base revision and hook list")


def names(log):
    # A helper is also run in a child process.
    return set(re.findall(r"^test (\w+::\w+) \.\.\.", log, re.MULTILINE))


def compare(label, actual, wanted):
    if actual != wanted:
        raise ValueError(f"{label}: missing {wanted - actual}, unexpected {actual - wanted}")
    print(f"{label}: {len(actual)} distinct test names, exact match")


initial = (here / "memory-hooks.log").read_text()
tail = (here / "memory-hooks-tail.log").read_text()
said = set(re.findall(r"this test needs the module's test hooks: (\w+::\w+)", initial + tail))
compare("Tests requiring hooks", said, hooks)
compare("Hooks, both sections combined", names(initial) | names(tail), all_tests)
print("First section, seven threads. Outer timeout after 600s, interrupted during locking.")
for test in re.findall(r"thread '(\w+::\w+)' .*panicked at", initial):
    print(f"FAIL {test}")
print("Remaining sections from locking onward, then independent eight-worker diagnostic")
for line in tail.splitlines():
    if line.startswith("test result:"):
        print(line)

stock = (here / "memory-stock.log").read_text()
compare("Stock", names(stock), all_tests - hooks)
summary = [line for line in stock.splitlines() if line.startswith("test result:")]
if not summary or "102 passed; 0 failed" not in summary[-1]:
    raise ValueError("Stock test run did not pass")
print(summary[-1])
