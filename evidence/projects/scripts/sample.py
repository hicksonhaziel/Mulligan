"""Score the frozen sample and compare each forward order to plain QEMU."""

import hashlib
import json
import random
import re
from collections import Counter

from verify import PROJECTS, ROOT, digest, report

PLAIN = ROOT / "plain/projects"
LOGS = ROOT / "logs"
# These excerpts are from boots that failed to collect before taking a mark.
NOT_COLLECTED = {
    "engfmt": "global flags not at the start",
    "freezegun": "module 'uuid' has no attribute",
    "uberdict": "cannot import name 'Mapping'",
    "yamicache": "has no attribute 'MutableMapping'",
    "yunomi": "has no attribute 'MutableMapping'",
}
PROOFS = {
    "dotdot": ("sys", "sys.path[0]", "present", "present"),
    "accessify": ("env", 'os.environ["DISABLE_ACCESSIFY"]', "absent", "present"),
    "poly_decomp.py": ("global", "tests.test_poly_decomp.poly", "<list>", "<list>"),
}


def compare(name, names, statuses, reply, plain_names):
    """Match each tested name to one result even if file discovery changed."""
    assert sorted(names) == sorted(plain_names) and len(set(names)) == len(names)
    assert (names != plain_names) == (name == "tomli-w")
    codes = reply["results"]
    assert reply == {
        "ticket": digest({"at": -1, "files": [], "edit": []}),
        "order": digest(list(enumerate(plain_names, 1))),
        "results": codes,
        "changes": [],
        "applied": digest([]),
        "unreadable": 0,
        "limits": [],
    }
    plain = dict(zip(plain_names, codes, strict=True))
    different = 0
    for test, status in zip(names, statuses, strict=True):
        control = plain[test]
        assert re.fullmatch("[psu]|[efx][0-9a-f]{64}", control)
        assert control[0] == status[0], (name, test)
        if status != control:
            assert status[0] == "f"
            different += 1
    return different


def ordered(entry, names, controls):
    """Check the three prescribed orders independently of the launcher."""
    if "pair" in entry:
        assert names == entry["pair"]
        permutations = {"alone": [2], "pair": [1, 2], "reverse": [2, 1]}
    else:
        ids = list(range(1, len(names) + 1))
        shuffled = ids.copy()
        random.Random(17).shuffle(shuffled)
        permutations = {"forward": ids, "reverse": ids[::-1], "seed17": shuffled}
    for row, (label, indexes) in zip(controls[:3], permutations.items(), strict=True):
        assert row["stage"] == label
        assert row["order"] == digest([(i, names[i - 1]) for i in indexes])
    return controls[1 if "pair" in entry else 0]["results"]


def project_report(directory):
    rows = list(map(json.loads, (directory / "result.jsonl").read_bytes().splitlines()))
    # JSON numbers compare equal to booleans in Python. Require the two
    # explicit acknowledgements even when replaying an archived report.
    assert rows[-1]["retired"] is True
    if "collection_failed" in rows[1]:
        assert rows[1]["collection_failed"] is True
    return rows


def manifest(path):
    recorded = {}
    for line in path.read_text().splitlines():
        key, name = line.split("  ")
        assert name not in recorded and re.fullmatch("[0-9a-f]{64}", key)
        recorded[name] = key
    return recorded


def project_code(path, revision):
    recorded = manifest(path)
    for filename in (
        "sources.json",
        "scripts/project.py",
        "scripts/cases.py",
        "scripts/plain.py",
        "scripts/sources.py",
        "scripts/verify.py",
    ):
        assert (
            recorded["./evidence/projects/" + filename]
            == hashlib.sha256((ROOT / filename).read_bytes()).hexdigest()
        )
    assert (
        recorded["./source.txt"]
        == hashlib.sha256((revision + "\n").encode()).hexdigest()
    )


def baseline():
    project_code(LOGS / "d1.manifest", "b545c1617fb0edfb5adad3048d280e3f5b7241fc")
    assert len(PROJECTS) == 32 and sum("pair" in p for p in PROJECTS.values()) == 20
    report([LOGS / name for name in PROJECTS])
    assert {f.stem for f in PLAIN.glob("*.jsonl")} == set(
        PROJECTS
    ) - NOT_COLLECTED.keys()
    total = 0
    mismatches = {}
    scores = Counter()
    for name, entry in PROJECTS.items():
        directory = LOGS / name
        rows = project_report(directory)
        if name in NOT_COLLECTED:
            assert rows[1] == {"collection_failed": True}
            errors = (directory / "collection.log").read_text().splitlines()
            assert errors and all(
                line.startswith("E  ") and NOT_COLLECTED[name] in line
                for line in errors
            )
            continue
        names = rows[1]["collection"]
        controls = rows[2]["controls"]
        statuses = ordered(entry, names, controls)
        if "pair" not in entry:
            scores.update(v[0] for row in controls[:3] for v in row["results"])
            assert len(rows) == 4  # no new case for investigation
            if name == "platformdirs":
                alone = controls[3:]
                assert len(alone) == 4 and all(
                    row["results"][0].startswith("f") for row in alone
                )
                assert all(
                    sum(v[0] == "f" for v in row["results"]) == 4
                    for row in controls[:3]
                )
        if name in PROOFS:
            proof = rows[3]["proof"]
            category, target, old, new = PROOFS[name]
            assert (
                proof["verdict"] == "proved" and proof["repair"]["verdict"] == "passed"
            )
            assert proof["changes"] == [
                {"kind": category, "target": target, "before": old, "after": new}
            ]
        reply = json.loads((PLAIN / f"{name}.jsonl").read_bytes())
        plain_names = names
        if name == "tomli-w":
            plain_names = json.loads((PLAIN / "tomli-w-names.json").read_bytes())
        difference = compare(name, names, statuses, reply, plain_names)
        if difference:
            mismatches[name] = difference
        total += len(names)
    print(
        "12 modules, 3 orders each    " + " ".join(f"{k}={scores[k]}" for k in "pfesxu")
    )
    print(f"Plain QEMU    {total} verdicts matched by ID, 5 did not collect")
    print(
        f"Different failure digests    {sum(mismatches.values())}   "
        + " ".join(f"{key}={mismatches[key]}" for key in sorted(mismatches))
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run without -O to keep assertions")
    baseline()
