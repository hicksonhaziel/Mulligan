"""Common launcher and trial orders for the offline project sample."""

import random
import shlex

ENV = """export PATH=/opt/python/bin:/bin:/usr/bin:/sbin:/usr/sbin
export PYTHONPATH=/opt/mulligan/tests/src:/opt/mulligan/tests/vendor:/opt/mulligan/site
export HOME=/opt/mulligan/tests/home TZ=UTC PYTHONHASHSEED=0
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
mkdir -p "$HOME"
cd /opt/mulligan/tests"""


def launcher(entry):
    from mulligan.pack import START

    selection = entry["pair"] if "pair" in entry else [entry["module"]]
    plugins = ["-p", "pytest_mock.plugin"] if entry["name"] == "platformdirs" else []
    command = [
        "python3.13",
        "-m",
        "pytest",
        "-c",
        "/dev/null",
        "--rootdir=.",
        *plugins,
        *selection,
    ]
    env = ENV
    if entry["name"] == "wcwidth":
        # Upstream's source-tree job enables its Python implementation
        # and asserts that the C extension is absent.
        env += "\nexport WCWIDTH_PYTHON=1"
    return START.replace("cd /opt/mulligan/tests", env).replace(
        "python3 -m pytest ", shlex.join(command) + " "
    )


def orders(entry, names):
    names = tuple(names)
    if "pair" in entry:
        if sorted(entry["pair"]) != sorted(names):
            raise ValueError("published IDs and collection disagree")
        a, b = entry["pair"]
        return {"alone": (b,), "pair": (a, b), "reverse": (b, a)}
    if not names or any(n.split("::")[0] != entry["module"] for n in names):
        raise ValueError("unexpected collection")
    shuffled = list(names)
    random.Random(17).shuffle(shuffled)
    return {"forward": names, "reverse": names[::-1], "seed17": tuple(shuffled)}
