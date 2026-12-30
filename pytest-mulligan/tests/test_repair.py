"""Exercise source changes both at the prepared session and on a new checkout."""

import hashlib
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from mulligan.edit import plan
from mulligan.local import local
from mulligan.repair import compare
from mulligan.value import Unavailable

ROOT = Path(__file__).resolve().parents[2] / "examples/leaky-suite"
FILE = ROOT / "test_shop.py"
SALE = "test_shop.py::test_sale"
PRICE = 'test_shop.prices["tea"]'


def test_full_order_rejects_a_tradeoff_and_keeps_the_original(tmp_path):
    original = FILE.read_bytes()
    with local(ROOT) as (suite, names):
        victim = names[-1]
        proof = suite.explain(victim, names)
        before = suite.jobs
        options = (
            ("replace", 3, "rejected", 5, (SALE,)),
            ("append", 4, "rejected", 0, ()),
            ("restore", None, "passed", 5, ()),
        )
        for mode, value, verdict, fixed, changed in options:
            result = compare(suite, ROOT, names, victim, proof, mode, value)
            assert result.verdict == verdict, result.reason
            assert (result.fixed, result.regressions) == (fixed, changed)
            assert result.original == hashlib.sha256(original).hexdigest()
            assert result.original != result.candidate
            assert [r.stage for r in result.trials] == ["original", "candidate"] * 5
            assert all(r.results == proof.trials[0].results for r in result.trials[::2])
            edited = result.trials[1::2]
            assert len({r.results for r in edited}) == 1
            assert all(r.order == proof.trials[0].order for r in result.trials)
            if verdict == "passed":
                assert edited[0].results == ("p", "p", "p")
            # Independent control. Apply the returned diff to a fresh file
            # and let pytest collect it normally, with no Mulligan plugin.
            tree = tmp_path / mode
            tree.mkdir()
            path = tree / FILE.name
            path.write_bytes(original)
            subprocess.run(
                ["git", "apply", "-"], input=result.diff.encode(), cwd=tree, check=True
            )
            assert hashlib.sha256(path.read_bytes()).hexdigest() == result.candidate
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
                cwd=tree,
                env=dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"),
                text=True,
                capture_output=True,
            )
            assert proc.returncode == int(verdict != "passed"), proc.stdout
            if proc.returncode:
                assert "1 failed, 2 passed" in proc.stdout
                assert f"FAILED {changed[0] if changed else victim}" in proc.stdout
            else:
                assert "3 passed" in proc.stdout
        assert suite.jobs == before + 30
        assert suite.failures(names) == (victim,)
        with pytest.raises(Unavailable):
            compare(suite, ROOT, names[::-1], victim, proof, "restore")
        with pytest.raises(Unavailable):
            compare(
                suite, ROOT, names, victim, replace(proof, verdict="unknown"), "restore"
            )
        with pytest.raises(Unavailable):
            compare(suite, ROOT, names, names[0], proof, "restore")
        with pytest.raises(Unavailable):
            compare(suite, ROOT, names, victim, replace(proof, trials=()), "restore")
        change = replace(proof.changes[0], before="absent")
        with pytest.raises(Unavailable):
            compare(
                suite, ROOT, names, victim, replace(proof, changes=(change,)), "restore"
            )
    assert FILE.read_bytes() == original


def test_receipt_bound_to_prepared_bytes(tmp_path):
    source = tmp_path / "test_cart.py"
    source.write_text("""items = {"plum": -3}

def test_add():
    items["plum"] += 3
    assert items["plum"] == 0

def test_quantity():
    assert items["plum"] == -3
""")
    with local(tmp_path) as (suite, names):
        proof = suite.explain(names[1], names)
        result = compare(suite, tmp_path, names, names[1], proof, "restore")
        assert result.verdict == "passed"
        source.write_text(source.read_text() + "# changed on the controller\n")
        stale = compare(suite, tmp_path, names, names[1], proof, "restore")
        assert stale.verdict == "unknown" and len(stale.trials) == 1
        assert (
            stale.trials[0].refused
            == "the prepared test does not match the proposed edit"
        )


def test_other_tests_can_reject_a_candidate(tmp_path):
    (tmp_path / "test_other.py").write_text("""items = {"fish": 8}

def test_eat():
    items["fish"] -= 1

def test_full():
    assert items["fish"] == 8

def test_expect_leftovers():
    assert items["fish"] == 7
""")
    with local(tmp_path) as (suite, names):
        proof = suite.explain(names[1], names)
        result = compare(suite, tmp_path, names, names[1], proof, "restore")
        assert result.verdict == "rejected" and result.fixed == 5
        assert result.regressions == (names[2],)


@pytest.mark.parametrize(
    "subject,target,mode,value",
    [
        ("../" + SALE, PRICE, "restore", None),
        (SALE, PRICE, "restore", 1),
        (SALE, PRICE, "replace", True),
        (SALE, PRICE, "append", 10**10),
        (SALE, PRICE, "append", "3"),
        (SALE, PRICE, "other", 3),
        (SALE, PRICE + ".x", "restore", None),
        (SALE, 'test_shop.prices["lemon"]', "restore", None),
        (SALE, "test_shop.prices[0]", "restore", None),
        ("test_shop.py::test_receipt", PRICE, "restore", None),
    ],
)
def test_closed_edit_language(subject, target, mode, value):
    with pytest.raises(Unavailable):
        plan(ROOT, subject, target, mode, value)


@pytest.mark.parametrize(
    "text",
    [
        '@decorate\ndef test_sale():\n    prices["tea"] -= 1\n',
        'def test_sale(a):\n    prices["tea"] -= 1\n',
        'def test_sale():\n    prices["tea"] -= 1\n    prices["tea"] = 5\n',
        'def test_sale():\n    prices["tea"] -= 1\n    assert previous_value\n',
        'def test_sale():\n    prices["tea"] -= change()\n',
        'def test_sale():\n    prices["tea"] -= 1\n    return True\n',
    ],
)
def test_refuse_ambiguous_shape(tmp_path, text):
    (tmp_path / FILE.name).write_text(text)
    with pytest.raises(Unavailable):
        plan(tmp_path, SALE, PRICE, "restore", None)


def test_no_following_links(tmp_path):
    (tmp_path / FILE.name).symlink_to(FILE)
    with pytest.raises(Unavailable):
        plan(tmp_path, SALE, PRICE, "restore", None)
