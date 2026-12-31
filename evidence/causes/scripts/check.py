"""Check unedited reports and VMM log lines. Standard library only."""

import hashlib
import json
import re
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
REFERENCE = HERE.parent / "phase-6/logs/suite/names.json"
SHOP = ["test_shop.py::test_" + key for key in ("price", "sale", "receipt")]
BINDING = 'sys.modules["cli_app"]'
SLOT = "tests.testmodels.Tournament._meta.default_connection"
TARGETS = {
    "shop": ['test_shop.prices["tea"]'],
    "class": ['test_counter.Till.rows[0]["tea"]'],
    "env": ['os.environ["MULLIGAN_TEST_SPECIAL"]'],
    "cwd": ["os.getcwd()"],
    "path": ["sys.path"],
    "module": ['sys.modules["mulligan_test_discount"]'],
    "context": ["test_counter.rate.get()"],
    "file": ['files["note.txt"]'],
    "joint": ['test_counter.flags["bread"]', 'test_counter.flags["tea"]'],
    "repair": ["test_counter.discount"],
}
ROW = "public.mulligan_prices[1].value"
SETTING = 'pg_settings["enable_seqscan"]'
KNOWN = {
    "row": [ROW],
    "setting": [SETTING],
    "joint": [ROW, SETTING, 'files["price.txt"]', 'test_prices.prices["tea"]'],
}


def digest(x):
    data = json.dumps(x, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(data.encode()).hexdigest()


def checks(path, code):
    audit = (path / "audit.log").read_text().splitlines()
    for line in (
        "Apt inactive, storage and worker start times unchanged",
        "New host warnings 0",
        "Guest kernel checked",
        "Machine, disk and setting IDs unchanged",
        f"exit {code}",
    ):
        assert audit.count(line) == 1, line
    assert audit.count("in_memory=0 room=0 put_away=0") == 2
    assert audit.count("regions=0 layers=0") == 2
    assert audit.count("6.18.66") == 1
    # Only the hosted demo compares KVM's register warnings with a boot of
    # the same guest on the released virtax. It adds one line.
    same = "Same register warnings as the unchanged virtax "
    compared = sum(line.startswith(same) for line in audit)
    assert compared <= 1 and len(audit) == 12 + compared
    return next((line for line in audit if line.startswith(same)), None)


def returns(path, count, period, code=0):
    known = checks(path, code)
    if known:
        # One register for each return and one for each of the two boots.
        # More would mean that a line the kernel left out was another one.
        shown, held = map(int, re.findall(r"\d+", known))
        assert shown + held <= count + 2, (path, known)
    raw = (path / "returns.raw").read_text().splitlines()
    assert count == len(raw) and count > 0
    for i, line in enumerate(raw, 1):
        # The installed build keeps ANSI colour codes in its log files.
        # Interpret those here. The stored lines keep their original bytes.
        line = re.sub(r"\x1b\[[0-9;]+m", "", line)
        assert re.fullmatch(
            rf"\S+Z +INFO virtax_vmm::orders::run: job rewound job={i} "
            rf"full={str(i % period == 0).lower()} kept=\d+ released=\d+",
            line,
        ), (path, i, line)
    print(f"{path.name}    returns {count}, full RAM checks {count // period}")


def trace(label, names, order, victim, answer, expected, repair="passed"):
    history = answer["trials"]
    given = answer["given"]
    prefix = given + answer["before"]
    position = order.index(victim)
    assert len(order) == len(set(order)) and order[: len(given)] == given
    assert prefix == [x for x in order[:position] if x in prefix]
    assert answer["before"]
    indexes = {n: i for i, n in enumerate(names, 1)}
    assert len(indexes) == len(names)
    groups = {
        "order": order,
        "repair": order,
        **dict.fromkeys(("alone", "noise", "replay", "try replay"), (*given, victim)),
        **dict.fromkeys(
            ("short", "observe", "after", "undo", "try undo"), (*prefix, victim)
        ),
    }
    identifiers = {
        key: digest([(indexes[t], t) for t in seq]) for key, seq in groups.items()
    }
    for trial in history:
        stage = trial["stage"]
        assert trial["order"] == identifiers[stage], (label, stage)
        if trial["refused"]:
            assert not trial["results"] and stage.startswith("try ")
        else:
            assert len(trial["results"]) == len(groups[stage])
            assert all(
                re.fullmatch(r"[psu]|[efx][0-9a-f]{64}", s) for s in trial["results"]
            )
            assert trial["results"][: len(given)] == ["p"] * len(given)
    actual = [c["target"] for c in answer["changes"]]
    assert sorted(actual) == sorted(expected), (label, actual, expected)
    if not expected:
        assert answer["verdict"] == "unknown" and answer["repair"] is None
        assert answer["checks"] == dict.fromkeys(
            ("alone", "after", "undo", "replay"), 0
        )
        assert label in ("query", "postgres", "wrong", "opaque")
        failure = history[0]["results"][-1]
        if label == "query":
            assert [r["stage"] for r in history] == ["order", "short"]
            assert failure.startswith("e")
            assert all(r["results"] == ["s", "p", failure] for r in history)
        else:
            start = ["p"] * len(prefix) + [failure]
            assert failure.startswith("f")
            assert [r["results"] for r in history[:6]] == [
                start,
                start,
                ["p"],
                ["p"],
                start,
                start,
            ]
        if label == "postgres":
            a, b = 'os.environ["TIMEZONE"]', 'os.environ["USE_TZ"]'
            assert [r["edits"] for r in history[6:]] == [[a], [b], [a, b]]
            assert all(
                r["stage"] == "try undo" and r["results"] == start for r in history[6:]
            )
        if label == "wrong":
            assert len(history) == 8 and history[-2]["results"] == ["p", "p"]
            assert history[-1]["stage"] == "try replay"
            original, different = history[0]["results"][-1], history[-1]["results"][-1]
            assert original[0] == different[0] == "f" and original != different
        if label == "opaque":
            assert (
                len(history) == 6
                and not answer["observed"]
                and answer["unreadable"] > 0
            )
        print(f"  {label}    unknown, {answer['reason']}")
        return
    assert answer["verdict"] == "proved"
    assert all(change in answer["observed"] for change in answer["changes"])
    alone, short = ["p"] * len(given), ["p"] * len(prefix)
    first = history[0]["results"]
    failure = first[position]
    assert failure[0] in "ef"
    assert [h["stage"] for h in history[:6]] == [
        "order",
        "short",
        "noise",
        "noise",
        "observe",
        "observe",
    ]
    stages = {
        "alone": [*alone, "p"],
        "after": [*short, failure],
        "undo": [*short, "p"],
        "replay": [*alone, failure],
    }
    assert [h["results"] for h in history[1:6]] == [
        stages[k] for k in ("after", "alone", "alone", "after", "after")
    ]
    assert not any(h["edits"] for h in history[:6])
    # The search must account for all smaller candidates, including any
    # refused ones. An undo alone does not establish a sufficient change.
    candidates = [c["target"] for c in answer["observed"]]
    assert len(set(candidates)) == len(candidates)
    groups = answer.get("aliases", [])
    shared = {name: group for group in groups for name in group}
    assert all(len(group) > 1 for group in groups)
    assert len(shared) == sum(map(len, groups)) and shared.keys() <= set(candidates)
    assert all(
        group == [name for name in candidates if name in group] for group in groups
    )
    choices = [
        shared.get(name, [name])
        for name in candidates
        if name not in shared or shared[name][0] == name
    ]
    tried = iter(history[6:-21])
    for size in range(1, len(choices) + 1):
        for selection in combinations(choices, size):
            subset = [name for group in selection for name in group]
            test = next(tried)
            assert test["stage"] == "try undo" and test["edits"] == subset
            if test["results"] == stages["undo"]:
                repeat = next(tried)
                assert repeat["stage"] == "try replay" and repeat["edits"] == subset
                if repeat["results"] == stages["replay"]:
                    assert actual == subset
                    break
        else:
            continue
        break
    else:
        raise AssertionError(f"{label} missing successful candidate")
    assert next(tried, None) is None
    assert answer["checks"] == dict.fromkeys(stages, 5)
    for entry, stage in zip(history[-21:-1], list(stages) * 5, strict=True):
        assert entry["stage"] == stage and entry["results"] == stages[stage]
        assert entry["edits"] == (actual if stage in ("undo", "replay") else [])
    last, suggestion = history[-1], answer["repair"]
    assert last["stage"] == "repair" and last["edits"] == actual
    assert suggestion["after"] == prefix[-1] and suggestion["verdict"] == repair
    regressions = [
        n
        for n, old, new in zip(order, first, last["results"], strict=True)
        if n != victim and old != new
    ]
    assert suggestion["regressions"] == regressions
    if repair == "passed":
        assert "u" not in first and not regressions and last["results"][position] == "p"
    else:
        assert repair == "rejected" and (
            regressions or last["results"][position] != "p"
        )
    if label == "repair":
        assert regressions == ["test_counter.py::test_repair_depends"]
    print(f"  {label}    {len(history)} orders, {', '.join(actual)}, repair {repair}")


def shop(path):
    run = json.loads((path / "result.jsonl").read_text())
    assert run["backend"] == "virtax" and not run["steady"]
    if path.name == "control":
        assert run["ran"] == 2 and not any(run[k] for k in ("leaks", "why", "proof"))
        assert run["jobs"] == 1
        returns(path, 1, 1)
    else:
        assert run["ran"] == 3 and run["leaks"] == SHOP[2:]
        assert run["why"] == {SHOP[2]: {"reason": "reproduced", "before": SHOP[1:2]}}
        answer = run["proof"][SHOP[2]]
        assert answer["before"] == SHOP[1:2] and not answer["given"]
        assert [(c["before"], c["after"]) for c in answer["changes"]] == [("3", "2")]
        assert run["jobs"] == 2 + 33 + len(answer["trials"])
        if path.name == "missed-log":
            checks(path, 1)
            assert "AssertionError" in (path / "failure.log").read_text()
            assert not (path / "returns.raw").exists()
            print("missed-log    collector failed after stop, no VMM count")
        else:
            returns(path, run["jobs"], 10, 1)
        trace("shop", SHOP, SHOP, SHOP[2], answer, TARGETS["shop"])


def batch(path):
    head, *items, done = map(
        json.loads, (path / "result.jsonl").read_text().splitlines()
    )
    assert (
        done == {"retired": True}
        and head["case"] == path.name
        and head["verify_every"] == 20
    )
    if path.name in ("postgres", "leftovers"):
        names = head["collection"]
        module = "test_prices" if path.name == "postgres" else "test_counter"
        assert names == [
            f"{module}.py::test_{r['label']}_{part}"
            for r in items
            for part in (
                ("change", "depends", "read")
                if r["label"] == "repair"
                else ("change", "read")
            )
        ]
    else:
        assert head["collection"] is None
        names = json.loads(REFERENCE.read_text())
        assert (
            len(names) == 2579
            and digest(names)
            == "36e9ed699d564f365c7f14ab2dbc06553bfb32192beaa3aa959a64b1753d88a3"
        )
    assert head["size"] == len(names) and head["digest"] == digest(names)
    jobs = 0
    for record in items:
        assert record["start"] == jobs
        jobs = record["end"]
        search = jobs - record["start"] - len(record["proof"]["trials"])
        if path.name == "seed":
            assert search == 49
        elif path.name == "tortoise":
            assert search == {"file": 33, "postgres": 35, "query": 35}.get(
                record["label"], 31
            )
        else:
            assert search == (33 if record["label"] == "repair" else 31)
    returns(path, jobs, 20)
    labels = [record["label"] for record in items]
    expected = {
        "postgres": list(KNOWN),
        "leftovers": [
            "class",
            "env",
            "cwd",
            "path",
            "module",
            "context",
            "file",
            "joint",
            "opaque",
            "wrong",
            "repair",
        ],
        "given": ["postgres", "asyncpg"],
        "tortoise": [
            "migrate_accepts_dotted_target",
            "makemigrations_writes_file",
            "file",
            "postgres",
            "query",
        ],
        "seed": ["17"],
    }
    assert labels == expected[path.name], labels
    for record in items:
        key, victim, answer = record["label"], record["victim"], record["proof"]
        indices = record["order"]
        assert all(1 <= i <= len(names) for i in indices)
        order = [names[i - 1] for i in indices]
        if path.name in ("leftovers", "postgres"):
            assert order == [x for x in names if "::test_" + key + "_" in x]
            assert victim == order[-1] and answer["before"] == order[:1]
        elif path.name == "seed":
            assert (
                digest(indices)
                == "8242d76d3ec07e421c9b189ab8eb6dd5224570e6a26e752e31ebd6276ac82604"
            )
            assert victim == names[197] and answer["before"] == [names[208]]
            first = answer["trials"][0]["results"]
            last = answer["trials"][-1]["results"]
            assert Counter(v[0] for v in first) == {
                "p": 2469,
                "s": 80,
                "x": 1,
                "e": 13,
                "f": 16,
            }
            assert (
                indices[285] == 198 and first[285].startswith("f") and last[285] == "p"
            )
            assert indices[23] == 1303 and order[23].endswith(
                "::test_state_building_performance_200_models"
            )
            assert indices[284] == 209
            assert first[23][0] == last[23][0] == "f"
            assert [
                i for i, (a, b) in enumerate(zip(first, last, strict=True)) if a != b
            ] == [23, 285]
            assert answer["repair"]["regressions"] == [order[23]]
            print(
                "  seed 17    position 286 now passes, different failure at 24 before cleanup"
            )
        elif path.name == "given":
            assert indices == (
                [182, 164, 169] if key == "postgres" else [2074, 2071, 2076]
            )
            assert victim == order[-1]
        else:
            assert (
                indices
                == {
                    "migrate_accepts_dotted_target": [201, 198],
                    "makemigrations_writes_file": [209, 198],
                    "file": [
                        209,
                        201,
                        198,
                        199,
                        200,
                        *range(202, 209),
                        *range(210, 214),
                    ],
                    "postgres": [182, 164, 169],
                    "query": [2073, 2071, 2076],
                }[key]
            )
            at = 2 if len(indices) > 2 else 1
            assert (
                victim == order[at]
                and answer["before"] == order[: (1 if key == "file" else at)]
            )
        repair = "rejected" if path.name == "seed" else "passed"
        if path.name == "leftovers":
            changes = TARGETS.get(key, [])
            if key == "repair":
                repair = "rejected"
        elif path.name == "postgres":
            changes = KNOWN[key]
            if key == "joint":
                undo = [
                    r["results"] for r in answer["trials"] if r["stage"] == "try undo"
                ]
                replay = [
                    r["results"] for r in answer["trials"] if r["stage"] == "try replay"
                ]
                assert len(replay) == 15
                assert undo == [["p", "p"]] * 15
                assert replay[:-1] == [["p"]] * 14
        elif path.name == "given":
            changes = [SLOT]
            assert answer["given"] == order[:1] and answer["before"] == order[1:2]
            assert answer["changes"][0]["before"] == '"models"'
            assert answer["changes"][0]["after"] == (
                "null" if key == "postgres" else '"default"'
            )
        else:
            changes = [] if key in ("postgres", "query") else [BINDING]
            if changes:
                assert answer["changes"] == [
                    {
                        "kind": "module",
                        "target": BINDING,
                        "before": "absent",
                        "after": "package search path",
                    }
                ]
            if key == "file":
                assert (
                    len(order) == 16 and answer["trials"][-1]["results"] == ["p"] * 16
                )
        if path.name != "given":
            assert not answer["given"]
        trace(key, names, order, victim, answer, changes, repair)


def plain():
    # Compare the two machines separately. Preserve the different timing
    # outcome in every comparison. Verify the complete edit request.
    def record(label):
        return json.loads((HERE / "plain" / (label + ".json")).read_text())

    pair = record("pair")
    [(slot, trail, before, after)] = [
        c for c in pair["changes"] if c[0] == ["module", "sys.modules", "cli_app"]
    ]
    assert before == "" and not trail and after
    undo = [[slot, trail, after, before]]
    records = {}
    for group in ("tortoise", "seed"):
        _, *items, _done = map(
            json.loads,
            (HERE / "logs" / group / "result.jsonl").read_text().splitlines(),
        )
        records.update((r["label"], r) for r in items)

    def same(row, receipt, x, at, edit):
        assert x["order"] == receipt["order"]
        got, want = x["results"], receipt["results"]
        if row["label"] == "17":
            assert got[23] == "p" and want[23].startswith("f")
            assert [
                i for i, (a, b) in enumerate(zip(got, want, strict=True)) if a != b
            ] == [23]
        else:
            assert got == want
        assert x["ticket"] == digest({"at": at, "edit": edit, "files": []})
        assert x["applied"] == digest(edit)
        if edit:
            assert [slot, trail, before, after] in x["changes"]

    origin = records["makemigrations_writes_file"]
    same(origin, origin["proof"]["trials"][0], pair, 1, [])
    for label in ("file", "17"):
        row = records[label]
        history = row["proof"]["trials"]
        at = row["order"].index(209) + 1
        same(row, history[0], record(label), -1, [])
        same(row, history[-1], record(label + "-cleanup"), at, undo)
        print(
            "plain QEMU    "
            + label
            + "    "
            + (
                "timing test passes in both boots, the other 2578 match the worker"
                if label == "17"
                else "all 16 match the worker before and after cleanup"
            )
        )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Checks require Python assertions")
    paths = list(map(Path, sys.argv[1:]))
    if not paths:
        paths = sorted((HERE / "logs").iterdir())
        assert [p.name for p in paths] == [
            "control",
            "given",
            "leftovers",
            "postgres",
            "seed",
            "shop",
            "tortoise",
        ]
        paths.append(HERE / "missed-log")
    for directory in paths:
        if directory.name in ("shop", "control", "missed-log"):
            shop(directory)
        else:
            batch(directory)
    if len(sys.argv) == 1:
        plain()
        raw = [
            line
            for path in (HERE / "logs").glob("*/returns.raw")
            for line in path.read_bytes().splitlines()
        ]
        full = sum(b"true" in line for line in raw)
        print(f"recorded totals    returns {len(raw)}, full RAM checks {full}")
