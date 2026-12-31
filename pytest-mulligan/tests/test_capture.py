"""Exercise the worker log collector on ordinary runs and missing collections."""

import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CAPTURE = runpy.run_path(str(ROOT / "evidence/causes/scripts/capture.py"))["capture"]
OLD = b"before/log\tjob rewound job=1\n"
NEW = b"new/log\tjob rewound job=1\n"
FAILED = [
    {"project": "engfmt", "revision": "b908ef69aa7941e561019e24f969703f3234753b"},
    {"collection_failed": True},
    {"retired": True},
]


def prepare(directory, report, before=OLD, after=OLD):
    (directory / "begin-returns").write_bytes(before)
    (directory / "live-returns").write_bytes(after)
    (directory / "result.jsonl").write_text("\n".join(map(json.dumps, report)))
    return directory / "returns.raw"


def test_pre_mark_failure_needs_the_identified_project(tmp_path):
    out = prepare(tmp_path, FAILED)
    with pytest.raises(ValueError, match="one VMM"):
        CAPTURE(tmp_path)
    with pytest.raises(ValueError, match="unexpected project"):
        CAPTURE(tmp_path, "six")
    assert not out.exists()
    CAPTURE(tmp_path, "engfmt")
    assert out.read_bytes() == b""


@pytest.mark.parametrize(
    ("report", "after"),
    [
        (FAILED[:-1], OLD),
        ([FAILED[0], {"collection_failed": 1}, FAILED[-1]], OLD),
        ([FAILED[0], {"jobs": 2}], OLD + NEW),
        (FAILED, OLD + NEW),
        (FAILED, b""),
        ([FAILED[0], {"jobs": 2}, FAILED[-1]], OLD),
        ([FAILED[0], {"collection_failed": False}, FAILED[-1]], OLD),
        ([{"project": "engfmt", "revision": "other"}, *FAILED[1:]], OLD),
    ],
)
def test_incomplete_or_contradictory_reports_never_publish(tmp_path, report, after):
    out = prepare(tmp_path, report, after=after)
    with pytest.raises(ValueError):
        CAPTURE(tmp_path, "engfmt")
    assert not out.exists()


@pytest.mark.parametrize(
    "after", [b"", OLD, NEW, OLD + NEW + b"other/log\tanswer\n", OLD + b"\t\n"]
)
def test_ordinary_run_still_requires_one_new_log(tmp_path, after):
    out = prepare(tmp_path, [], after=after)
    with pytest.raises(ValueError):
        CAPTURE(tmp_path)
    assert not out.exists()


def test_retains_the_original_bytes_once_and_never_replaces_a_capture(tmp_path):
    out = prepare(tmp_path, [], before=OLD * 2, after=OLD + NEW + OLD + NEW)
    CAPTURE(tmp_path)
    assert out.read_bytes() == b"job rewound job=1\n" * 2
    with pytest.raises(FileExistsError):
        CAPTURE(tmp_path)
