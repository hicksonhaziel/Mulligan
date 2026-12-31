# Repeating the project sample

[Results and limitations](README.md) · [All inputs](sources.json) ·
[Original code manifest](logs/d1.manifest) · [Worker record](logs/host.txt)

Run `python3 evidence/projects/scripts/sample.py` to check the recorded
experiment without a network, virtual machine or third-party package.
[sample.py](scripts/sample.py) rebuilds each order independently of
the [launcher](scripts/project.py). [verify.py](scripts/verify.py)
matches the controller requests, state checks and VMM records. It
requires the [inventory and kernel audit](../causes/scripts/check.py)
for failed collections too.

## Which run?

One run per project on Mulligan
[b545c16](https://github.com/hicksonhaziel/Mulligan/tree/b545c1617fb0edfb5adad3048d280e3f5b7241fc)
plus the project driver. The [manifest](logs/d1.manifest) records the
files supplied to the worker. The checker matches the five original
project scripts, catalog and base commit line against it. The
[virtax worker](https://github.com/hicksonhaziel/virtax/tree/86aaf6015c126653d98b6a36d05c5e0c23f10d75)
uses 0.1.25 with rewind. The [Boxd host](../causes/outer.txt) ran
QEMU with nested KVM. The installed [Ubuntu worker](logs/host.txt)
had seven AMD EPYC vCPUs, 24 GiB and kernel 7.0.0-56-generic.
It ran one project at a time. Each received a separate guest and
disk, Alpine 3.24, one CPU, 1 GiB, Linux 6.18.66 and no network device.
The controller used Python 3.12.3 and pytest 9.2.0. The guest used
CPython 3.13.14. Every third return compared all guest RAM.

The [plain controls](plain/projects) used one fresh QEMU/KVM boot per
project with [this host, kernel and image](../causes/plain/host.txt).
One CPU, 1 GiB, no network, no virtax and no mark. They ran the
forward order only. A matching verdict letter does not establish
that the failure message or site was identical.

## Prepare the inputs

Start at the repository root. Work on a disposable Linux system.
The [source preparer](scripts/sources.py) reads data without executing
any project code. It checks the CSV rows against the pinned commit,
IDs and classification and verifies the archive and wheel hashes.
Keep the prepared trees out of the host's Python import path. Only run
them in isolated guests. See [the trust model](../../docs/security.md).

```sh
work=$(mktemp -d)
python3 evidence/projects/scripts/sources.py "$work/cache" "$work/trees" > "$work/list"
wc -l "$work/list"
```

The first preparation needs the network. Keep the cache for offline
repeats with a new output directory. The TOML releases lack the
selected test data in the source distributions. Their tests come
from their own release tags. The preparer skips symbolic links, copies
the Configparse source alias, and unpacks the pinned wheel contents
without installation hooks. The [launcher](scripts/project.py)
selects only the two named tests or one named module, disables plugin
autoloading and uses a fixed home directory, time zone and hash seed.

## Plain guest

Use the [guest payload instructions](../phase-6/README.md#prepared-pytest-session)
and the [database-enabled payload](../causes/README.md#repeat).
The measured archive had the `orm.tgz` digest in [host.txt](logs/host.txt).
We used its CPython, libraries and boot script. No database is required
inside the project guests. Set `kernel` to the guest kernel file, `alpine`
to the directory containing the Alpine layer and `orm` to the payload.
Use the built static agent and an environment with the Python package
and pytest. The following commands keep the historical client separate
from the current checkout.

```sh
agent=$PWD/target/x86_64-unknown-linux-musl/release/mulligan-agent
mkdir "$work/base" "$work/frozen"
tar xzf "$orm" -C "$work/base" opt/python lib64 opt/work/boot.sh
git archive b545c1617fb0edfb5adad3048d280e3f5b7241fc pytest-mulligan/mulligan |
    tar x -C "$work/frozen"
PYTHONPATH="$work/frozen/pytest-mulligan" python3 evidence/projects/scripts/plain.py \
    "$kernel" "$alpine" "$work/base" "$agent" "$work/trees" "$work/plain" dotdot
```

Omit `dotdot` to run the whole selection in a new destination. Look
after `MULLIGAN-RESULT` in a raw log for the JSON line kept in
[plain/projects](plain/projects). The copy omits the rest of the boot
and terminal output. Collection failures retain the error lines only.
A separate [name list](plain/projects/tomli-w-names.json) captures
the differing discovery order. The current client also includes
`aliases` in its replies. Repeating DotDot with the frozen client
reproduced the stored receipt byte for byte.

Two preparation errors matter. The first long request hit the
[argument size limit](plain/packaging-limit.log) before a verdict.
[Compact orders](../../pytest-mulligan/mulligan/orders.py) sent the
same selection as a range. The first wcwidth source run had
[324 setup errors](plain/wcwidth-first.log). Its source tests expect
the Python implementation, so the launcher sets `WCWIDTH_PYTHON=1`.
[Both subsequent controls](plain/compact.log) completed. The installed
sample used those settings throughout.

## Installed worker

Use a private [installed worker](../../docs/install.md) with its local
CLI, trusted tests, the controller package and a static guest agent.
From the prepared files above, make an interpreter archive and move
the archive and the trees to the worker. Use the worker's own paths
for `work`, `agent` and the Python virtual environment.

```sh
tar czf "$work/python.tgz" -C "$work/base" opt/python lib64
```

On the worker, use a **new** destination per project. The recorded
command used the matching historical controller and the
[project driver](scripts/cases.py). This command exercises the current
checkout, so later explanations can differ from the original table.

```sh
project=dotdot
out=$(mktemp -d)
bash evidence/causes/scripts/run.sh project "$out/$project" \
    "$agent" .venv/bin/python "$work/python.tgz" "$project" "$work/trees"
python3 evidence/projects/scripts/verify.py "$out/$project"
```

The [audit](../causes/scripts/run.sh) checks the machine, disk and
settings inventories before accepting the result. The [collector](../causes/scripts/capture.py)
also rejects disappearing old records and returns from several logs.
Only a project with the matching revision, explicit collection failure
and confirmed retirement can produce an empty return log. That result
counts as a failed collection. The other demos still require a return.

The current audit performs the guest inspection after teardown or at a
known collection failure. The [older audit could wait on a parked
guest](../try/first-attempts.md#why-the-second-run-left-a-machine-and-disk).
The recorded inventories and terminal statuses are in each run's
`audit.log`. Host housekeeping, keys and private paths are excluded.
