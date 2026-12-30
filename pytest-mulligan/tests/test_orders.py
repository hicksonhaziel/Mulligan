"""Large orders, including the subsequences used during a diagnosis."""

import json
import random

import pytest

from mulligan.__main__ import main
from mulligan.engine import Reply
from mulligan.suite import Suite

NAMES = tuple(f"large.py::test_order[{i}]" for i in range(51000))


class Record:
    def request(self, text):
        self.text = text
        return Reply("pass", 0, b"{}", 1)


def test_forward_order_fits():
    recorder = Record()
    suite = Suite(recorder, NAMES)
    suite._ask(NAMES)
    assert len(recorder.text) < 256


def test_seeded_order_and_complements():
    from mulligan.orders import expand

    recorder = Record()
    suite = Suite(recorder, NAMES)
    expected = list(NAMES)
    random.Random(171).shuffle(expected)
    state = random.getstate()
    order = suite.shuffled(171)
    assert order == tuple(expected)
    for selected in [
        order,
        order[:32000] + order[-1:],
        order[12000:-1],
        order[:17000] + order[24000:],
        NAMES[::-1],
        NAMES[:32000] + NAMES[-1:],
    ]:
        suite._ask(selected, last=True)
        wire = json.loads(recorder.text)
        assert wire["last"] and len(recorder.text) < 256
        indexes = expand(wire["tests"], len(NAMES))
        assert tuple(NAMES[n - 1] for n in indexes) == selected
    assert state == random.getstate()


def test_only_large_orders_change():
    recorder = Record()
    suite = Suite(recorder, NAMES)
    suite._ask(NAMES[-1:])
    assert recorder.text == '{"tests":[51000]}'
    with pytest.raises(ValueError, match="notebook"):
        suite._ask(NAMES[::2])
    with pytest.raises(ValueError, match="notebook"):
        suite._ask(NAMES, payload="x" * 60001)


def test_no_guess_on_oversize_or_corruption():
    from mulligan.orders import compact, expand

    indices = [25, 26, 27, 90, 51, 50]
    frame = compact(indices, 100, None)
    assert expand(frame, 100) == indices
    for change in (
        {"size": 99},
        {"seed": True},
        {"seed": -1},
        {"seed": 5},
        {"seed": 1 << 64},
        {"slices": []},
        {"slices": [[0, 3]]},
        {"slices": [[1, 101]]},
        {"slices": [[50, True]]},
        {"slices": [["9", 8]]},
        {"slices": [[1, 100], [100, 1]]},
        {"slices": [[1, 1]] * 10000},
        {"slices": [[26, 26], [27], [90, 90]]},
        {"slices": [[25, 27], [89, 89], [51, 50]]},
        {"sha256": "a" * 64},
        {"more": None},
    ):
        with pytest.raises(ValueError):
            expand(frame | change, 100)
    with pytest.raises(ValueError):
        expand({}, 100)


def test_session_decodes_before_running(monkeypatch):
    from types import SimpleNamespace

    from mulligan import session
    from mulligan.orders import compact

    def called(session, indices, **kwargs):
        assert indices == [3, 2, 1]
        return b"decoded"

    monkeypatch.setattr(session, "run", called)
    dummy = SimpleNamespace(items=[1, 2, 3])
    data = json.dumps({"tests": compact([3, 2, 1], 3, None)}).encode()
    assert session.answer(dummy, data) == b"decoded"
    assert (
        session.answer(dummy, data[:-1] + b',"inspect":{"at":-1,"files":[],"edit":[]}}')
        == b"decoded"
    )


def test_shuffle_on_a_real_session(tmp_path, capsys):
    (tmp_path / "test_two.py").write_text("""
state = []
def test_leaves(): state.append(1)
def test_victim(): assert not state
""")

    def run(seed):
        code = main(["local", str(tmp_path), "--json", "--seed", str(seed)])
        reply = json.loads(capsys.readouterr().out)
        assert reply["seed"] == seed
        return code, reply["leaks"]

    assert run(1) == (0, [])
    assert run(0) == (1, ["test_two.py::test_victim"])
    with pytest.raises(SystemExit):
        main(["local", str(tmp_path), "--order", "x", "--seed", "1"])


@pytest.mark.parametrize("seed", [False, -1, 2**64, 1.0])
def test_seed_bound(seed):
    with pytest.raises(ValueError):
        Suite(Record(), NAMES).shuffled(seed)
