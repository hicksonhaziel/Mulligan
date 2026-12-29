"""Build the replacement arm from the original forced-stop measurement."""

import subprocess
import sys
from pathlib import Path


def prepare(target):
    here = Path(__file__).resolve().parent
    source = here.parents[1] / "phase-0" / "scripts"
    forced = subprocess.check_output(
        ["patch", "--silent", "-o", "-", source / "rollback.ts"],
        input=(source / "forced.patch").read_bytes(),
    ).decode()
    edits = {
        "import { rollback }": 'import { boot, removeUnused, usage } from "./pool.js";\nimport { rollback }',
        'mode !== "live" && mode !== "forced"': 'mode !== "forced"',
        "Expected live or forced": "Expected forced",
        "phase0-": "session-",
        "  const from =": '  await usage(client, "replace-before", 72);\n  const from =',
        "    const before = current.id;": """    const old = boot(current);
    const before = current.id;""",
        '  }\n  step = "final stop";': """    step = "retire boot disk";
    if (old === boot(current)) throw new Error("boot disk reused");
    await removeUnused(client, old);
    if (run % 10 === 0) await usage(client, "replace-" + run);
  }
  step = "final stop";""",
        "} catch (error) {": """  step = "retire session";
  await machine.remove(current, { disks: "boot" });
  await client.point.remove(point);
  await usage(client, "replace-after");
} catch (error) {""",
    }
    result = forced
    for old, new in edits.items():
        assert result.count(old) == 1, old
        result = result.replace(old, new)
    timed = forced[
        forced.index("    const start = now();") : forced.index(
            "    console.log(JSON.stringify({ run, stopped_us"
        )
    ]
    assert timed in result
    target.write_text(result)


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
