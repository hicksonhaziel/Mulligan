"""Cross-check the host, VMM, JUnit and module on the installed trial."""

import re
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1] / "logs" / "installed"


def lines(name):
    return (ROOT / name).read_text().splitlines()


def check():
    commands = lines("commands.log")
    witness = "neighbour same boot and marker"
    assert commands[-2:] == ["100 exact replies, unmark acknowledged", witness]
    assert lines("prepare.log")[-2:] == ["profile commands running", witness]
    assert lines("capture.log") == [
        "guest kernel checked",
        "capture ready after unmark",
        witness,
    ]
    assert lines("finish.log") == [witness, "guest kernel checked"]
    cases = ET.parse(ROOT / "results.xml").findall("testcase")
    rewinds = lines("jobs.raw")
    assert len(commands) - 2 == len(cases) == len(rewinds) == 100
    for i, (host, item, actual) in enumerate(
        zip(commands[:-2], cases, rewinds, strict=True), 1
    ):
        output = f"done-{i}\n"
        prefix = (
            f'job={i} test="{i}" result=pass kept={len(output)} omitted=0 elapsed_us='
        )
        assert host.startswith(prefix)
        # Rust displays floor(microseconds) in the log but rounds the
        # decimal seconds in XML. Require an actual shared duration.
        ns = int(host[len(prefix) :]) * 1000
        assert ns > 0
        assert item.attrib["time"] in {f"{n / 1e9:.6f}" for n in range(ns, ns + 1000)}
        assert item.attrib["name"] == str(i)
        assert item.findtext("system-out") == output
        assert item.find("failure") is None and item.find("error") is None
        plain = re.sub(r"\x1b\[[0-9;]*m", "", actual)
        assert re.fullmatch(
            rf"\S+ +INFO virtax_vmm::orders::run: job rewound job={i} full=false kept=\d+ released=\d+",
            plain,
        )
    elapsed = [int(line.split("elapsed_us=")[1]) for line in commands[:-2]]
    warm = sorted(elapsed[5:])
    print("jobs 1-4 us", *elapsed[:4], "job 5 us", elapsed[4])
    print("jobs 6-100 us p50", warm[len(warm) // 2], "max", warm[-1])
    inventory = lines("inventory.log")
    for label, pair in [
        ("before-install", (0, 0)),
        ("after-install", (0, 0)),
        ("prepared", (2, 2)),
        ("unmarked", (2, 3)),
        ("after-capture-and-delete", (1, 1)),
        ("neighbour-only", (1, 1)),
        ("empty", (0, 0)),
    ]:
        start = inventory.index(label)
        assert inventory[start + 1] == "New host warnings 0"
        assert inventory[start + 3].endswith(" room=0 put_away=0")
        assert inventory[start + 4] == f"regions={pair[0]} layers={pair[1]}"
    print(
        "100 jobs, replies and rewinds, capture, neighbour and empty inventory checked"
    )


if __name__ == "__main__":
    check()
