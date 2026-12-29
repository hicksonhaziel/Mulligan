# Commands and returns

## What can be checked offline?

Mulligan `c1e2880`, [VMM and storage](https://github.com/hicksonhaziel/virtax/tree/9bd508889)
on x86-64 Fedora, kernel 7.3.11-300.fc45.x86_64. One local run per
transcript. The first [QEMU control](logs/qemu.log) uses Fedora
7.3.11-300.fc45.x86_64 in the guest. The [second](logs/qemu-installed.log)
uses the installed guest kernel 6.18.66 and also checks the prerequisites
for starting the agent and observing the neighbour. Reading the guest
kernel log in the second control gives the same transcript. Both use TCG, a
single processor, 1 GiB, a fresh disk snapshot per action and BusyBox
from Alpine 3.24. They exercise the command path without KVM or a rewind.

| Deliberate fault or check | Observed result and scope |
|---|---|
| Missing return, test 12 reported as 13 | [Forked pytest](logs/pytest.log) sees the leftover file and SQLite row, stops with `-x`, rejects the wrong packet. Clean run has 100 JUnit items |
| Shared notebook, old command under a new epoch | [Process memory](logs/notebook.log) refuses a second claimant and rejects the stale payload |
| Missing executable, signal, misleading output, malformed XML bytes | [Real host processes](logs/commands.log) preserve status, retain the exact 256 KiB tail and produce parseable XML. [Built-in controls](logs/builtin.log) also exercise missing and duplicate bells |
| Controller killed, pause attempted while reserved | [Real Unix socket](logs/socket.log), real controller killed. Fake machine parks. The pause guard refuses during the batch. The clean path has 100 fake rewinds |
| One layer left behind | [Synthetic inventories](logs/inventory.log) reject a one-layer surplus with and without a neighbour |
| Missing complement, intermittent victim | [Fake trials](logs/pytest.log) find one in 49 calls and a pair in 81. Omitting complements leaves 500 suspects. A mixed outcome alone names none |
| Changed hot byte | [Test memory](logs/socket.log) starts with 1 clock page in 16 MiB, learns from simulated releases, rejects the changed byte |

No planted fault here ran in a rewinding guest. The [installed trial](#installed-trial)
checks normal deletion and capture after unmark. The first [worker restart](#worker-restart-with-a-live-mark) stopped before
its first return. The [repeat](#restart-and-capture) completed both. Killing the controller in a live guest is one of the [recovery trials](#four-recovery-trials).

The [socket replay](logs/boot-option.log) on [the installed build source](https://github.com/hicksonhaziel/virtax/tree/98a3a8698)
also verifies that the notebook setting precedes the kernel's `--`
separator. Otherwise it becomes an extra argument to the OCI init program.

The [staged vsock test](logs/vsock-before.log) fails when the activation
selector simply returns its input, as in the earlier device. The
[second replay](logs/vsock-after.log) on [24d5ddcf1](https://github.com/hicksonhaziel/virtax/tree/24d5ddcf1)
requires one reset per restored state, including two consecutive
restores, and none on ordinary resume. These are device logic tests.
The failure log starts at test execution to exclude local build paths.

## Repeat

From the Mulligan root with the musl target installed, Rust 1.91.1
for the static binaries and 1.100 for tests,

```bash
cargo +1.100 test --locked --workspace
cargo build --release --locked --target x86_64-unknown-linux-musl
bin=$PWD/target/x86_64-unknown-linux-musl/release
export MULLIGAN_HOST=$bin/mulligan-host
MULLIGAN_ROUNDS=20 "$MULLIGAN_HOST" offline "$bin/mulligan-agent"
python3 evidence/phase-6/scripts/commands.py
skopeo copy --override-arch amd64 docker://docker.io/library/alpine:3.24 dir:alpine
python3 evidence/phase-6/scripts/dry.py vmlinuz alpine
(cd pytest-mulligan && PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -v -s --tb=short --no-header)
cd virtax
cargo +1.100 test --locked -p virtax-storage --lib
cargo +1.100 test --locked -p virtax-vmm --lib --test rewind_lab
cargo +1.100 test --locked -p virtax-vmm --lib -- --nocapture --test-threads=1 --include-ignored a_staged_vsock_resets_once_on_thaw orders::run::tests sparse_marks_sample_only_released_pages
cargo +1.100 test --locked -p virtax-vmm --example rewind -- --nocapture
```

Use the [lab kernel](../../docs/lab.md) and the Alpine layer identified
in the QEMU log. The VMM build needs its pinned Zig and erofs-utils.
Only the named socket and memory tests above run with ignored tests
enabled. [Runner protocol](../../docs/notebook.md), [pytest mode](../../docs/pytest.md)
and [failure search](../../docs/why.md) describe the limits.

## PostgreSQL suite screen

One shuffled order each, directly on the same workstation with Python
3.13.14, pytest 9.2.0, pytest-randomly 5.1.0 and a private PostgreSQL
18.3 cluster listening on a Unix socket. These are candidates. No genuine
order-dependent failure surfaced in this screen. Times include other
builds on the workstation. They are unsuitable for speed comparisons.

| Checkout | Selection | Passed / skipped | Seconds |
|---|---|---:|---:|
| [Tortoise ORM](https://github.com/tortoise/tortoise-orm/tree/a09273419a66e92aff1a98156e465b13536c4cb1) | Fields, queries and transactions | [742 / 34](logs/tortoise.log) | 93.88 |
| [Psycopg](https://github.com/psycopg/psycopg/tree/5028dffab2f8f84b0934106d74fda852f3df7bb1) | Cursor and SQL modules, Python implementation with libpq 16.2 | [1,288 / 22](logs/psycopg.log) | 335.26 |
| [Alembic](https://github.com/sqlalchemy/alembic/tree/4b654a2d2ac91bc4e9ac11e9341dc752b3e18dfa) | Full tests directory with SQLAlchemy 2.1.10, including tests independent of the database | [2,263 / 23](logs/alembic.log) | 116.09 |

Use clean checkouts and separate test environments. Set PGHOST to the
private socket directory, PGPORT to its port and PGUSER to the local
test role `suite`. Prepare databases `psy` and `al`. Alembic needs contrib
extensions and schemas `test_schema` and `test_schema_2`. The Alembic
transcript replaces only the local checkout path with `<checkout>`.
Run each line in the corresponding checkout with its test dependencies.

```bash
opts="-q --randomly-seed=37 --tb=short --maxfail=10 --randomly-dont-reset-seed"
TORTOISE_TEST_MODULES=tests.testmodels TORTOISE_TEST_DB="asyncpg://suite@:$PGPORT/test_{}?host=$PGHOST" python -m pytest $opts tests/fields tests/test_queryset.py tests/test_transactions.py
PSYCOPG_TEST_DSN="host=$PGHOST user=suite port=$PGPORT dbname=psy" PYTHONPATH="$PWD/psycopg:$PWD/psycopg_pool" python -m pytest $opts -o cache_dir=.local_trial tests/test_cursor*.py tests/test_sql.py
python -m pytest $opts -o cache_dir=.local_trial --dburi postgresql+psycopg2://suite@/al tests
```

The first Alembic setup lacked citext, then the schemas. A scratch
directory left from failed setup also blocked collection. The first
Psycopg screen included COPY and ran past a 360-second limit. A second
invocation sharing the running suite's cache saw its in-progress flag.
The recorded runs use independent caches and the selections above.

## Installed trial

One run of [100 commands](logs/installed/commands.log) on one machine,
[100 VMM rewind records](logs/installed/jobs.raw) and all [100 JUnit
replies](logs/installed/results.xml) agree, including the last job.
The [ordinary neighbour](logs/installed/prepare.log) keeps its boot ID
and marker across the batch and [capture and removal](logs/installed/capture.log).
The [module inventory](logs/installed/inventory.log) goes from two
regions and three layers after unmark to one of each with just the
neighbour, then zero of each [after removing it](logs/installed/finish.log).
No new host kernel warnings. Capture reached ready. There is no test
of restoring that point here. The scratch attachment is temporary.

The initial four jobs took 295.823, 160.406, 161.438 and 162.962 ms.
Job 5 took 28.159 ms. In jobs 6 through 100 the median was 13.873 ms
and the maximum was 28.200 ms. These [host durations](logs/installed/commands.log)
include returning the machine. They use notebook replies, a different
path from SDK file checks.

Replay the three records and the inventory with
`python3 scripts/check_installed.py` from this directory. The program
requires the integer microseconds and the six-place JUnit seconds
to describe a common duration. One truncates and the other rounds.
[Example](logs/installed/round.log) from the two expressions in
[the runner](../../runner/src/commands.rs). The VMM record contains
the `job rewound` lines from its own log, selected before deleting the
machine. The SDK logs are stdout. A boot ID and machine IDs stay local.

### Reproduce on an isolated install

Use a disposable overlay of the [one-node install](../phase-0/README.md).
The SDK and release builds run on the 8 vCPU, 32 GiB outer machine
(6.18.0-boxd6). The worker runs inside Ubuntu (7.0.0-56-generic, TSC,
installed virtax_host, put-away off). A test machine inside that worker
uses the [6.18.66 guest kernel](logs/qemu-installed.log), one fixed CPU,
1 GiB, Alpine 3.24 and no network. The controller and API stay at
release 0.1.25. Use [the worker and storage at 9bd508889](https://github.com/hicksonhaziel/virtax/tree/9bd508889)
with [the VMM at 24d5ddcf1](https://github.com/hicksonhaziel/virtax/tree/24d5ddcf1)
and the static runner and agent from `c1e2880`.

Build from the fork root with the [lab tools](../../docs/lab.md),
bpf-linker 0.13.0 and Go 1.27.5.

```bash
cargo build --locked --release -p virtax-worker
# Build the VMM from the second checkout.
cargo build --locked --release -p virtax-vmm --features rewind --bin virtax-vmm --example rewind
```

Use a fresh boot with no running guests. Stop the worker, its idle VMMs
and the storage service. Install both binaries side by side. Set
[`VIRTAX_REWIND_DIR`](../../docs/notebook.md#installed-command-mode) to
`/run/virtax/rewind` on both services and create it with mode 0700.
Keep the installed API connection private. Use `phase0-lab` as the SSH
alias for this disposable server with noninteractive sudo.

Place [ops](scripts/ops), [audit.sh](scripts/audit.sh), the release
example `rewind` and `mulligan-host` in `~/p6` on the worker.
On a fresh lab or recording overlay, run
`sudo bash quiet.sh` with [this script](scripts/quiet.sh) before the
installation. It disables both apt timers, stops their jobs and excludes
virtax from automatic restarts by needrestart. After starting storage
and the worker, run `bash audit.sh begin` once in a fresh directory.
It records kernel output and both main process start times in monotonic
microseconds. [Offline checks](logs/guards/audit.log) substitute systemd
responses, the clock and the inventory. Run `bash scripts/audit-test.sh`.
Run `bash audit.sh check` before and after each case. Check the guest
console and host log at each boundary. Start commands within 180 seconds
of preparing the machine. Stop at any discrepancy.

On the SDK side put `mulligan-agent` and [job.sh](scripts/job.sh) in a
fresh private directory named by `LAB_DIR`. Copy [installed.ts](scripts/installed.ts)
and the helpers [pool.ts](scripts/pool.ts) and [ready.ts](scripts/ready.ts) to `sdk/typescript/try/`. Run Bun from `sdk/typescript` with the same
authenticated tunnel as the [replacement measurement](../phase-0/scripts/measure.sh).
Keep that directory for the lifetime of the run. It holds machine IDs
and the witness boot ID.

```bash
bun try/installed.ts prepare
bun try/installed.ts commands
bun try/installed.ts capture
bun try/installed.ts finish
```

The ordinary neighbour must retain its boot ID and marker. Each job
requires an absent file, writes its own identifier, syncs, reads it back
and returns an exact string. The host checks all 100 JUnit cases after
the last rewind. Capture must succeed after unmark. Removing the point
and machine should leave just the neighbour in the module. Check
`sudo ./rewind inventory 1 1` then `sudo ./rewind inventory 0 0`
after removing the neighbour.

## Replacement interruption

One attempt in the same installation and boot as the command batch.
The [SDK transcript](logs/installed/replacement.log) contains 22
successful replacements. On the write, sync and read before replacement
23, [the SDK reported 128](logs/installed/replacement.err). This can
also mean [no ordinary exit code](https://github.com/hicksonhaziel/virtax/blob/24d5ddcf1/sdk/typescript/src/internal/machines.ts#L825).
The run stops here. Zero measured manual rewinds. No timing comparison.

The [worker and storage diagnostics](logs/installed/pool.log) show
eight earlier frozen-copy sync failures with missing paths. For a
different layer the worker then reports 64 segments free and 64
reserved. The storage service logs writes waiting over 40 seconds.
The SDK call has a 20-second timeout. These observations show storage
pressure. They cannot show that an earlier copy error caused it or
that the guest read the wrong bytes. The [kernel check](logs/installed/post.log)
shows zero new host kernel warnings. Its last inventory includes the
still-present replacement case.

The diagnostics include every worker and storage warning and error
in the collected interval from 03:56:10 to 03:57:20 UTC, ordered by
timestamp. Layer IDs have consistent aliases. File paths and the home
directory in the SDK stack trace are withheld.

Run `python3 scripts/compare.py` from this directory to verify the
interruption. To recreate the workload, prepare the SDK commands
[above](#reproduce-on-an-isolated-install). Use Bun 1.5.0 and set
`trial` to the absolute path of [the replacement scripts](../phase-0/scripts/rollback.ts)
directory. The sole change to the forced variant is the name prefix,
to avoid the existing machines.

```bash
patch -o try/session.ts "$trial/rollback.ts" < "$trial/forced.patch"
sed -i 's/phase0-/session-/g' try/session.ts
bun try/session.ts forced >replacement.log
```

The other arm is `bun try/installed.ts rewind >rewind.log` after a
complete replacement run. Its timer starts after confirming the
dirty file. It includes the order on a persistent connection and
the same SDK read as the replacement run. The [reader](scripts/compare.py)
requires 30 checked rows from each file before printing percentiles
with `python3 scripts/compare.py replacement.log rewind.log`.
See the [completed repeat](#same-boot-comparison) for the full pair.

## Runner boundary checks

One offline replay each on the Fedora host above. Mulligan `bbb40da`
and [virtax](https://github.com/hicksonhaziel/virtax/tree/ad4d441c9).
Each regression first ran with its production change absent.

| Before | Observed after |
|---|---|
| [Late bell closes the socket](logs/runner/late-before.log) on `24d5ddcf1` | [Timeout, next job, unmark](logs/runner/socket.log) |
| [Inherited pipe causes timeout](logs/runner/inherited-before.log) on `794463d` | [Foreground output survives](logs/runner/boundaries.log) |
| [Lost timeout output](logs/runner/interrupted-before.log) before `36e05f4` | [Exact incomplete tail and 17,861 omitted bytes](logs/runner/boundaries.log) |
| [Unread stdout stalls after job one](logs/runner/blocked-before.log) before `a153976` | [Three jobs finish before the first read](logs/runner/boundaries.log) |
| [Full scratch disk goes unreported](logs/runner/scratch-before.log) on `17cdf232b` | [Reset confirmed, no verdict, unmark and host exit 2](logs/runner/socket.log) |

The volume test uses a one-page limit and a real storage socket. A separate
test connects the real host to a simulated machine. Its first version
rang a bell on the coordinator thread. The guard refused it with
`processor cannot rewind itself`. The simulator now uses a different thread.
The negative logs omit local build paths and Python traceback frames.
The [command tests](logs/runner/commands.log) use actual child processes.
The [pytest controls](logs/runner/plugin.log) include failed trials.
Only the [four plain QEMU actions](logs/runner/dry.log) boot a guest
here, with the installed guest kernel and TCG as above.

From the repository root after the static build, run

```bash
python3 evidence/phase-6/scripts/boundaries.py
python3 evidence/phase-6/scripts/commands.py
python3 evidence/phase-6/scripts/dry.py "$kernel" "$alpine"
(cd pytest-mulligan && PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q -s)
export MULLIGAN_HOST=$PWD/target/x86_64-unknown-linux-musl/release/mulligan-host
cd virtax
cargo test --locked -p virtax-vmm --lib -- orders::run::tests vm::rewind::disk::storage_confirms --include-ignored --nocapture --test-threads=1
```

## Three real orders

[Local replay](logs/runner/victims.log), same host, Python 3.13.14,
PostgreSQL 18.3 on a private Unix socket, Mulligan `bbb40da` and
[Tortoise ORM](https://github.com/tortoise/tortoise-orm/tree/a09273419).
The [check](scripts/victims.py) supplies the three reduced prefixes.
Each trial starts a fresh interpreter. There is no VM or rewind here.

The CLI case requires one predecessor. The explain and rows-affected
cases each require two in this order. Both single omissions pass for
each pair. These are sufficient causes. Other orders can fail too.
The search calls the trial 31, 35 and 35 times respectively. The
script also checks each pair with each member omitted once more.

The first [setup error](logs/runner/setup.log) occurred without the
role's default database. A later check incorrectly required all prefix
items to pass. In the [query case](logs/runner/query.log) PostgreSQL
skips the SQLite test, yet leaving it out changes the outcome. The
victim errors during setup with a missing default connection. The
replay requires that specific error and the expected statuses in order.
These two logs contain only pytest summary lines to exclude local paths.

Set `SUITE` to the absolute pinned checkout. Use its test environment,
with asyncpg, and an isolated server with a test role `suite` allowed
to create databases and a default database of the same name.

```bash
export TORTOISE_TEST_DB="asyncpg://suite@:$PGPORT/test_{}?host=$PGHOST"
PYTHONPATH="$PWD/pytest-mulligan" "$SUITE/.venv/bin/python" evidence/phase-6/scripts/victims.py
```

## Repeat with disk retirement

Use only on a fresh disposable overlay of the stopped three-machine
installation. Keep the backing file read-only. The [inventory](scripts/inventory.ts)
requires all three original machines stopped. The SDK's unused filter
[checks only machine attachments](https://github.com/hicksonhaziel/virtax/blob/ad4d441c9/control/bin/src/disk.rs#L274-L279).
The [selection](scripts/pool.ts) also excludes point disks, frozen
disks, pins and unhealthy disks. It saves the actual IDs privately
under `LAB_DIR` and prints ordinals. Review the list before cleanup.
A change in that inventory prevents cleanup. Each disk is rechecked
before removal. Occupancy must fall within 60 seconds of deletion.

Use the same authenticated SDK setup as above. Set `scripts` to this
directory's absolute `scripts` path. In `sdk/typescript` run

```bash
cp "$scripts"/{installed,inventory,pool,pool.test,ready,ready.test}.ts try/
python3 "$scripts/prepare.py" try/session.ts
bun test try/pool.test.ts
bun try/inventory.ts list > "$LAB_DIR/list.log"
bun try/inventory.ts clean > "$LAB_DIR/clean.log"
bun try/session.ts forced > replacement.log
bun try/installed.ts rewind > rewind.log
bun try/inventory.ts verify > "$LAB_DIR/verify.log"
python3 "$scripts/compare.py" replacement.log rewind.log
python3 "$scripts/check_pool.py" "$LAB_DIR"
```

Stop on any error. The [generator](scripts/prepare.py) verifies the
original timed region byte for byte. It saves the old boot disk ID
before starting the clock and deletes that disk after logging the
checked time. Each arm requires 72 free segments above the 64-segment
reserve, enough for 30 replacements at two segments each plus 12 for
setup. The measurements in `usage.log` are allocated segments of 64 MiB.
They exclude worker cache and Ubuntu filesystem free space.

### Reclamation result

One fresh overlay of the installation above, before replacing the
stock worker. Ubuntu 24.04.5 kernel 7.0.0-56-generic in QEMU/KVM
on 6.18.0-boxd6. There were no running test VMs. SDK scripts at
`91a44c2`, installed virtax 0.1.25. The [inventory](logs/compare/list.log)
found 61 eligible disks. [Removing them](logs/compare/clean.log)
left all three machines and six protected disks in place. The first
[pool reading](logs/compare/usage.log) after removal fell from 143 to
23 allocated segments, freeing 7.5 GiB. This backs the disk retention
explanation for the earlier interruption. The SDK did not report the
origin of each disk. The total does not establish an exact allocation
per replacement.

Run `python3 scripts/check_pool.py logs/compare --cleanup-only` here
to check the list, the protected counts and the drop in occupancy.

### Same-boot comparison

Mulligan `91a44c2` and [worker, storage and VMM](https://github.com/hicksonhaziel/virtax/tree/ad4d441c9)
on the overlay above. Same [nested setup and kernels](#reproduce-on-an-isolated-install),
new binaries installed after reclamation. In order, 30 forced replacements
and 30 manual rewinds, each on one processor and 1 GiB with no network.
The [host checks](logs/compare/checks.log) compare the Ubuntu boot ID
before and after, with zero new kernel warnings and empty module inventory
between arms and after deletion.

The checked file is `/tmp/mulligan`. Virtax [mounts `/tmp` in RAM](https://github.com/hicksonhaziel/virtax/blob/a7f950580/guest/init/src/disks.rs#L498-L499),
so both arms bring back a file in memory. This comparison does not
exercise the disk. The [pytest loop](#live-pytest-loop) and the
[disk trials](../phase-3/README.md) do.

| Through the checked SDK read | Nearest-rank p50 | p99 (maximum) | Pool segments before / 10 / 20 / 30 / after |
|---|---:|---:|---|
| [Replacement](logs/compare/replacement.log) | 649.009 ms | 815.308 ms | 23 / 28 / 28 / 28 / 23 |
| [Rewind](logs/compare/rewind.log) | 22.823 ms | 237.885 ms | 23 / 26 / 26 / 26 / 23 |

Both [pool series](logs/compare/usage.log) return to baseline. The
[closing inventory](logs/compare/verify.log) matches the protected set.
Both series include the first cold measurements. The marked
machine uses fixed resources. Replacement uses the original example's
defaults for maximum size. The rewind timer includes the persistent
order channel and the SDK read. It excludes initial setup and marking.
The first three checked rewinds took 206.873, 208.031 and 237.885 ms.

There were [13 storage sync errors](logs/compare/sync.log) across
both arms. Each names a layer already complete in the pool and given
up locally. The storage service reports that it reads that layer from
the pool. There was no logged wait for pool space. The excerpt contains
the worker and storage warning and error lines from service startup
through the two arms, plus the preceding completion and local release
for each affected layer. Colour codes are removed and layer IDs have
consistent aliases. No guest check failed.

Replay from this directory with

```bash
python3 scripts/compare.py logs/compare/replacement.log logs/compare/rewind.log
python3 scripts/check_pool.py logs/compare
```

## Worker restart with a live mark

### Initial attempt

One interrupted attempt on the same installation, build and boot as
the [comparison](#same-boot-comparison). Use [this SDK script](scripts/installed.ts)
and its [worker helper](scripts/ops) together. Run only in the disposable
single-worker setup above with no other workloads. The command
`bun try/installed.ts continuity` restarts the worker service.

The [session](logs/restart/session.log) reached a mark and verified the
dirty file. A separate pause order was refused as expected. This
exercises the guard used by capture, without submitting a capture
through the control plane. The worker PID changed. The SDK then
reported [unreachable](logs/restart/session.err) during the boot ID
and dirty file checks. The controller closed with the mark still held.
No rewind was requested in this case. No post-restart guest verdict,
unmark, capture, point restore or deletion was verified.

The [journal](logs/restart/worker.log) shows that the VMM survived.
The module reported a different top memory layer from the worker's
record. The worker's [recovery path](https://github.com/hicksonhaziel/virtax/blob/ad4d441c9/worker/bin/src/work.rs#L643-L704)
adopts the new top and retains the old one underneath. A request for
the old layer initially found no segment. Two grants followed.
A new worker process alone does not establish [readiness](https://github.com/hicksonhaziel/virtax/blob/ad4d441c9/worker/bin/src/work/runs.rs#L290-L301).
The [startup timeline](logs/restart/timeline.log) shows that the
[service](https://github.com/hicksonhaziel/virtax/blob/ad4d441c9/installer/node/systemd/virtax-worker.service)
can return from restart before the worker listens. The last line of
the original stdout file, “worker PID changed”, had a file modification
time of 13:50:16 UTC. The next operation was an immediate guest exec.
The worker started logging at 13:50:16.861, listened at 13:50:18.798
and found the running VM at 13:50:18.808. At 13:50:18.825 it had
an answer from guest init on its first try. This confirms init was
reachable by then. It does not verify the dirty file.

Startup took 1.94 s to reach the listener, compared with 1.81 s
without a mark in the same boot. An early exec explains the failure
best. The original SDK error has no timestamp of its own. The
different top layer is the VMM's unreported mark. The worker saved
the prior layer to the pool, 126,939,136 bytes. The timeline excerpt
uses the same redactions as the journal and aliases the socket name.

The [host audit](logs/restart/audit.log) shows no new kernel warnings,
one region and two layers with the machine still present. This is not a
post-deletion inventory. The service and layer excerpts omit unrelated
journal lines and colour codes. Machine, node, prior layer and home
directory names are replaced with aliases. The SDK transcript contains
no guest output from the failed call.

### Readiness check

[The probe](scripts/ready.ts) runs a guest command to compare the
boot ID. Only the SDK's `unreachable` error permits a repeat. All
calls share one 30-second deadline. Once a call succeeds, a separate
check must still find the dirty file. A changed boot ID or any other
error stops the trial immediately. The script records UTC events on
stderr, leaving the existing machine-readable stdout format intact.
Keep both streams. In the SDK checkout use
`bun test try/ready.test.ts` for the wrong-answer, refusal, delay and
stalled-call controls. The [offline transcript](logs/restart/ready.log) uses
a short deadline for the timeout cases.

### Second mark

In [virtax](https://github.com/hicksonhaziel/virtax/commit/beb62c294),
run the following from the fork on Linux.

```sh
cargo +1.100 test --locked --offline -p virtax-vmm --lib vm::rewind::disk:: -- --nocapture --test-threads=1
```

The test exercises the real storage socket with a counter in place of
the memory freeze. It starts at one layer, marks, rewinds, unmarks and
tries another mark on the same attachment. With the initial probe
removed from `disk::freeze`, the [negative control](logs/restart/second-before.log)
counts three layers. With the probe [in place](logs/restart/second-after.log)
the second mark fails before another disk order and the count stays
at two. These are test excerpts without build output or trailing spaces.
The [rule](../../docs/state.md#writable-storage) protects worker recovery.

### A lost connection after a mark

The storage process keeps one scratch map per disk session. A new
session starts with an empty one. A guest that rejoined after its mark
would read the disk from before the mark, and its writes would reach
the real volume. From [a7f950580](https://github.com/hicksonhaziel/virtax/commit/a7f950580)
a marked block refuses every new session. Run this from the fork.

```sh
cargo +1.100 test --locked --offline -p virtax-vmm --lib attachment -- --nocapture --test-threads=1
```

The [test](https://github.com/hicksonhaziel/virtax/blob/a7f950580/worker/vmm/src/vm/virtio/vhost_user/attachment.rs)
drives a real ring over the storage server's own socket. The server
hangs up and is back at once. The attach replies and the backing volume
are stand-ins, the volume counts its writes. No KVM guest runs.

| Link lost | [Guard removed](logs/guards/attachment-before.log) | [Guard in place](logs/guards/attachment-after.log) |
|---|---|---|
| While a job runs | Rejoins, 1 write to the volume | Refused, 0 writes |
| While parked | Rejoins, 1 write | Refused, 0 writes |
| After unmark, with a driver reset | Rejoins, 1 write | Refused, 0 writes |
| A link opened before the mark, taken later | Rejoins, 1 write | Refused, 0 writes |
| Block never marked | Rejoins, 1 write | Rejoins, 1 write |

Give a build with the guard removed its own target directory. Cargo
can otherwise reuse that binary for the real source.

### Restart and capture

One run each on a fresh overlay of the [installed lab](#installed-trial).
Use [VMM beb62c294](https://github.com/hicksonhaziel/virtax/tree/beb62c294),
worker ad4d441c9 and the same one-CPU, 1 GiB Alpine image. From the
[isolated setup](#reproduce-on-an-isolated-install), copy `ready.ts`
alongside `installed.ts`. List and clean the unused disks on the
disposable copy first. Use a new private LAB_DIR and keep both streams.

```sh
bun try/inventory.ts list
bun try/inventory.ts clean
bun try/inventory.ts verify
bun try/installed.ts continuity
bun try/inventory.ts verify
bun try/installed.ts refusal
bun try/inventory.ts verify
```

This intentional worker restart predates the service guard. To replay
that historical case use the audit script from c2d44fb. The current
guard rejects even a deliberate change in either start time.

The [restart](logs/continuity/continuity.log) uses Mulligan c2d44fb.
In the [UTC trace](logs/continuity/continuity.err) attempt 19 is
unreachable at 15:08:30.311. The [worker](logs/continuity/worker.log)
listens at 30.315, adopts the mark and hears from init. Attempt 20
returns the original boot ID at 30.464, 2,026 ms after polling began.
The dirty value survives. Both rewinds return the marked value. After
unmark, a machine from the new point has the same boot ID and the
pre-mark file. That file is in `/tmp`, which is RAM. Writes to the
disposable layer do not become durable on unmark.

The [second case](logs/continuity/refusal.log) uses the accompanying
[SDK check](scripts/installed.ts) and [worker helper](scripts/ops).
The API accepts a **pending** point. The worker tries to take it three
times and the VMM refuses each pause. The check matches the refusal by
point ID, verifies the point is still pending and cancels it before
unmark. Waiting for the API to reject the initial call would test the
wrong contract. The [trace](logs/continuity/refusal.err) shows the same
boot, the dirty file and two verified returns after the refusal.

The [pool](logs/continuity/usage.log) returns to 23 segments after
each case, including release of the two grants for the prior layer.
The [module](logs/continuity/checks.log) has no remaining region or
layer. The [original inventory](logs/continuity/preserved.log) matches.
The worker excerpt omits journal prefixes, colour and unrelated
lines. Aliases replace the address, socket and generated identifiers.

### Adaptive controller

On the same offline Fedora host, after the static build, run the
[process check](scripts/stream.py) once with Python 3.13. It checks
[output boundaries](logs/stream.log) and the session client against a
local Unix listener. This uses processes and test memory.

```sh
PYTHONPATH=pytest-mulligan python evidence/phase-6/scripts/stream.py "$PWD/target/x86_64-unknown-linux-musl/release"
```

### Prepared pytest session

The [guest payload](scripts/live/bundle.py) needs a local standalone
CPython 3.13.14 environment with pytest 9.2.0 and the static agent.
On x86-64 Fedora, plain QEMU with KVM, one processor, 1 GiB, guest
kernel 6.18.66, Alpine 3.24, no network or rewind. Run once from the
repository root with the same kernel and unpacked image as `dry.py`.

```sh
python evidence/phase-6/scripts/live/bundle.py "$tmp/jobs.tgz"
PYTHONPATH=pytest-mulligan python evidence/phase-6/scripts/live/dry.py "$kernel" "$alpine" "$tmp/jobs.tgz"
(cd pytest-mulligan && PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q)
```

The [plain guest](logs/session/qemu.log) runs 13 alone, 12 then 13,
all 100 with the writer last, and a teardown control. The first payload
missed pytest's `py.py`. An early checker also read position 42 after
moving 12 to the end. It now finds item 42 by index. The [socket
tests](logs/session/process.log) independently check the actual packets.
[Item 7](scripts/live/cases.py) expects success from a failing command.
Item 99 fails by design. Item 42 prints 270,000 bytes. Even items
otherwise print nothing. The controller checks both the expected
failures and all retained output bytes, including the omitted count.

On the isolated install put `jobs.tgz` in a fresh LAB_DIR and copy
`loop.py`, the `mulligan` package and `mulligan-host` next to `ops`.
Run `bun try/installed.ts loop` after the inventory checks above.

### Live pytest loop

Mulligan 431b08b, [VMM beb62c294](https://github.com/hicksonhaziel/virtax/tree/beb62c294),
the same [nested install](#restart-and-capture) rebooted, one CPU and
1 GiB per guest, one prepared session. The [controller](logs/session/loop.log)
reports sequence, item numbers, outcomes, omitted bytes and microseconds.
Seeds 17, 29 and 83 each match all 100 expected results, including the
two intentional failures. The fourth order runs 12 and 13 in one job.
Only then does 13 also fail, seeing both the file and row 12. This is a
deliberately missing boundary. No VMM operation was skipped by the engine.

The [399 rewind records](logs/session/jobs.raw) are the matching lines
from the VMM log, with colour intact. These are ordinary marks without
full memory hashing. The [SDK trace](logs/session/loop.err) checks
teardown, both guest kernels, a bystander's marker and boot ID and the
pool. The [module](logs/session/checks.log) returns to zero and the
[protected inventory](logs/session/postloop.log) is unchanged.
To check both streams from this directory run
`python3 scripts/live/replay.py logs/session`.

### Database trials in plain QEMU

The [second payload](scripts/live/bundle.py) uses the same Fedora
build host and [plain guest](#prepared-pytest-session), PostgreSQL 18.3
from Fedora, the test environment at [Tortoise ORM a09273419](https://github.com/tortoise/tortoise-orm/tree/a09273419)
and a Unix socket inside the guest. It has no network device.
Use the pinned checkout's CPython environment with pytest-asyncio
1.5.0 and asyncpg 0.32.0. PG is the extracted PostgreSQL `usr` directory
with server, client and private libraries. From the project root run

```sh
scripts=evidence/phase-6/scripts/live
"$SUITE/.venv/bin/python" "$scripts/bundle.py" "$tmp/orm.tgz" "$SUITE" "$PG"
PYTHONPATH=pytest-mulligan "$SUITE/.venv/bin/python" "$scripts/dry_orm.py" "$kernel" "$alpine" "$tmp/orm.tgz"
```

One [control](logs/session/postgres.log) exercises the entire 500-item
planted prefix, the [planted failures](scripts/live/planted.py) and the
[three reduced orders](scripts/live/orm.sh). Item 501 checks a separate
disposable database, 502 depends on two earlier items, and 503 forces
both schedules of a reader and writer. Items 504 and 505 write 4 MiB and
wait respectively. The eight real tests occupy positions 506 to 513.
Item 504 first wrote to `/tmp`, which is RAM on virtax and could never
fill the scratch disk. It now writes beside the tests and refuses to run
unless that is a different file system. The dry run mounts `/tmp` as the
installed guest does. Items 514 to 577 each [wait one second](scripts/live/waits.py).
The [repeated control](logs/session/planted-disk.log) passes with both changes.
The controller [checks outcomes](scripts/live/hunt.py) and matches
failure messages, including the skipped precursor of 513. The control
starts a fresh Python session for each order. It does not rewind a VM
or run the entire Tortoise suite.

### Restore a prepared database session

Use the [installed lab](#reproduce-on-an-isolated-install), the
[database payload](#database-trials-in-plain-qemu) and the
[point settings](../../docs/notebook.md#restoring-a-prepared-session).
Build storage, the worker and the VMM at [9fbc0ca5f](https://github.com/hicksonhaziel/virtax/tree/9fbc0ca5f).
For the stop-before-connect control use the [later VMM](https://github.com/hicksonhaziel/virtax/tree/f17049d87).
Keep the stock host module. Use the same Alpine image, one fixed CPU
and 1 GiB per guest, empty device list and one writable boot disk per
fork. Stop other local runs before collecting the per-VMM records.

Use a private LAB_DIR with the vetted inventory and `orm.tgz`. Copy
[ops](scripts/ops), [loop.py](scripts/live/loop.py), [hunt.py](scripts/live/hunt.py),
[compare.py](scripts/live/compare.py), [disconnect.py](scripts/live/disconnect.py),
the Python package and the static host binary to the installed worker's
`~/p6`. Also copy the musl runner test executable as `test-pair` for the
[two-controller check](../../docs/notebook.md#adaptive-orders). Build
it from the project root with the following command.

```sh
cargo test --locked --release --target x86_64-unknown-linux-musl -p mulligan-host --no-run
```

Copy the TypeScript scripts to the SDK as above. Run each command
separately, with `bash audit.sh check` on the worker before and after.
Keep stdout, stderr and the corresponding `~/p6/CASE.raw` from the
worker when present. Check every result before continuing.

```sh
bun test try/pool.test.ts try/ready.test.ts
bun try/inventory.ts verify
bun try/installed.ts seed
bun try/installed.ts hunt
bun try/installed.ts one
bun try/installed.ts eight
```

On a healthy installation, use `bun try/installed.ts retire` to remove
the point, source and witness. Follow it with `bun try/inventory.ts verify`.
This installation [stopped during an additional run](#storage-stopped-during-a-rewind)
of `bun try/installed.ts longone` before retirement. The live controls
`disconnect`, `shared`, `space` and `orphan` have not run. The source
and neighbour IDs, point, collection, inventory and boot IDs stay private.

### What broke the later test?

One [prepared point](logs/forks/seed.err), two [restored guests](logs/forks/hunt.err),
[272 trials](logs/forks/hunt.log) and [272 VMM returns](logs/forks/hunt.raw).
Use the [restore commands](#restore-a-prepared-database-session) through
`hunt`. The active worker and VMM are 9fbc0ca5f. The agent and host
are from e90f8ec. The live driver is in 286836f. The search ran before
the later changes to the width cases and their final teardown wait.
The [source](logs/forks/seed.log) contains PostgreSQL 18.3, the 505
planted items and eight tests from Tortoise ORM a09273419. The test
code, Python state and database all live inside the guest.

| Victim | Earlier items sufficient to reproduce it, in order | Trials |
|---|---|---:|
| 501, missing database | 404 drops the disposable database | 49 |
| 502, Python state | 14 then 404 | 81 |
| 503, reader and writer | Race or timing, 10 passes and 10 failures alone | 20 |
| 507, `init_creates_migrations_package` | `migrate_accepts_dotted_target` | 31 |
| 510, `explain_costs` | `explain_format_yaml` then `schema` | 35 |
| 513, `rows_affected_update` | `rows_affected_select_sqlite` then `execute_pypika_empty_result` | 35 |
| 502 with 404 omitted | Failure does not reproduce | 21 |

Trial lines give the search step, fork slot, job sequence, one-based
items, schedule, victim failure and elapsed microseconds. Item 404 is
parameter 403. Both planted searches start with 500 earlier items.
The [driver](scripts/live/hunt.py) checks item names and failure messages
before returning a verdict. The [search](../../pytest-mulligan/mulligan/why.py)
gets only the verdict. For each reproduced failure it checks the
reduced order and the victim alone five more times each. The first split in each planted
search runs its halves on separate machines. The host checks 137 and 135 jobs,
both unmarks, teardown, the witness and the pool. The [module](logs/forks/hunt.after)
holds just the neighbour afterwards.

The schedules are forced, so the split is no estimate of a natural
race rate. The [three Tortoise orders](#three-real-orders) start with
known short prefixes. This verifies those causes in restored machines.
It does not rediscover them from entire shuffled suites or establish
uniqueness. The third order includes a skipped precursor and fails in
setup. The real examples involve Python state. The database drop is
deliberately planted.

### Two setup failures before the first job

The [first restore attempt](logs/forks/interrupted/first.err) passed the
boot, collection and kernel checks on the first copy. The second create
returned `devices-do-not-line-up` for boot. Reusing one `image.point`
result asks for the same writable disk twice. No controller ran.
The [offline reproduction](logs/forks/interrupted/disk-before.log)
lifts the copy out of the loop in [copies](scripts/pool.ts).
[Inside the loop](logs/forks/interrupted/disk-after.log) the test
requires eight different disks and refuses a duplicate. Run
`bun test try/pool.test.ts` from the SDK checkout.

Removing that unused fork exposed another problem. The [worker](logs/forks/interrupted/worker.log)
ended the VMM and gave up its region before [cleanup](logs/forks/interrupted/retire-first.err)
found a socket path still present. The watcher can still be waiting
for a controller when the process ends. This leaves a name with no
listener. The stopped fork's name was moved aside only after checking
the VMM exit and the absence of a bound socket. The [witness and pool](logs/forks/interrupted/retire-check.err)
matched before the next run.

[Before](logs/forks/interrupted/socket-before.log) and
[after](logs/forks/interrupted/socket-after.log), a controller holds
a handshake open while the run ends. The name must already be free
for the next run. Apply the new test to 9fbc0ca5f using the old
`socket.path` field, then repeat on f17049d87. On the Fedora build
host with the static controller in MULLIGAN_HOST, use
`cargo +1.100 test --offline --locked -p virtax-vmm --lib orders::run:: -- --include-ignored --nocapture --test-threads=1`.
These are test excerpts. The SDK failure traces end before the local
stack paths. The worker excerpt strips colour and aliases the generated
machine ID and socket name.

### One fork against eight

**One finished sooner.** One run per arm from the [same point](logs/forks/seed.err)
on the [nested installation](#restore-a-prepared-database-session),
Mulligan 286836f and virtax 9fbc0ca5f. Each run starts fresh forks,
one CPU and 1 GiB apiece, on a seven-vCPU worker inside an eight-vCPU
host. The [controller](scripts/live/compare.py) gives the next free
fork the next item in order, one per job. These are the same 500
[planted prefix items](scripts/live/planted.py) in each arm. Most do
little work. Item 404 drops the guest database.

| From a prepared point | [One](logs/forks/one.log) | [Eight](logs/forks/eight.log) |
|---|---:|---:|
| Set up forks and check boot and collection | 1.291 s | 6.812 s |
| Controller start through unmark, including cold jobs | 28.868 s | 53.979 s |
| From setup through controller exit | 30.515 s | 61.396 s |
| Item 404, controller elapsed | 3.100 s | 18.218 s |
| Checked jobs and VMM returns | [500](logs/forks/one.raw) | [500](logs/forks/eight.raw) |

The outer interval also includes the neighbour check, guest start
signals and remote driver launch. Both timers exclude session teardown
and deletion. The database drop was the last job to report on eight.
An [automatic package upgrade](logs/forks/stop/system.log) started as
the single controller finished and overlapped the eight-fork run.
The earlier attempt also favoured one. These observations do not
isolate the cost of contention, cold pages or background work.

The [one-fork trace](logs/forks/one.err) and [eight-fork trace](logs/forks/eight.err)
include teardown, deletion and the same witness and pool checks.
The [host after one](logs/forks/one.after) and [after eight](logs/forks/eight.after)
holds only the witness. The pool is back at 42 segments with the
prepared point and witness retained. Each arm has one unmark per
controller. The raw files concatenate the selected VMM lines by file
without IDs. The [replay](scripts/live/check_forks.py) checks each
sequence, the multiset of lengths across forks, the unique job numbers
and the trial verdicts. It cannot bind a particular VMM log to a slot.
From this directory run `python3 scripts/live/check_forks.py logs/forks`.

#### Earlier teardown timeout

[One](logs/forks/interrupted/one.log) and [eight](logs/forks/interrupted/eight.log)
returned all 500 jobs each. The [first teardown check](logs/forks/interrupted/eight.err)
ended with exit 143 at 16:15:52.597 UTC. The [file on the first guest](logs/forks/interrupted/teardown.log)
has a modification time of 16:15:52.871 by its own clock. The guest
and host clocks can differ. All eight guests subsequently had the exact
marker and [passed inspection](logs/forks/interrupted/retire-width.log).
Their original boot IDs and collections matched. The terminal's
`no tests ran` comes from the final stop request at the restored
listener. It has no prior reports in its timeline. The output also
includes a pytest fixture deprecation warning. The controller keeps
the actual trial results outside the guest.

With the [plain QEMU payload](#prepared-pytest-session), substitute
`teardown.py` for `dry.py`. A marker delayed by 18 seconds
[reproduces 143](logs/forks/interrupted/teardown-control.log).
The longer check still refuses a wrong value. The repeat starts both
arms from zero with up to 60 seconds for the teardown marker only.
The first wait on eight took 19.322 seconds. Job deadlines and the
timed intervals stay the same. The failed SDK trace omits the local
stack after close.

### Storage stopped during a rewind

**Stopped after 73 checked replies and 72 completed rewinds.** An
additional run tried four passes over the same 500 items to spread
the cold returns over more jobs. The only attempt at `longone` used the
[same nested setup and builds](#one-fork-against-eight). It ended
before the 2,000-job timer finished. The eight-fork extension did not run.

| UTC, 29 December 2026 | Observation |
|---|---|
| 16:18:03.378 | [Automatic package upgrade starts](logs/forks/stop/system.log). The [upgrade log](logs/forks/stop/upgrade.log) lists both storage and worker for restart. |
| 16:19:50.412 | After checking boot, collection, kernel and the neighbour, the [driver](logs/forks/stop/longone.err) starts the controller. |
| 16:19:57.755 | Last [completed rewind](logs/forks/stop/longone.raw), number 72. The [controller trace](logs/forks/stop/longone.log) ends with item 73. |
| 16:19:57.807 | [Storage stops](logs/forks/stop/storage.log). The [VMMs](logs/forks/stop/vmm.log) lose the marked disk link at .807711 and the neighbour's at .811507. |
| 16:19:57.831 | The VMM ends the run with `lost devices: ["boot"]`. The driver reports a short read and exits with an error by .916. |
| 16:20:00.962 | The [worker](logs/forks/stop/worker.log) adopts the memory layer. At 16:20:01.006 it reports both boot devices unavailable. |
| 16:20:01.017 | The [ordinary neighbour rejoins](logs/forks/stop/recovery.log) on try six after 3,205 ms. At 16:20:41.624 only the marked machine still has a lost boot device. The neighbour's init answers four milliseconds later. |

A reply establishes the result of one job. The [runner](../../runner/src/commands.rs)
can send it while the VMM is [waiting for the next order](https://github.com/hicksonhaziel/virtax/blob/9fbc0ca5f/worker/vmm/src/orders/run.rs#L260-L278).
The VMM [publishes the result before restarting devices](https://github.com/hicksonhaziel/virtax/blob/9fbc0ca5f/worker/vmm/src/vm/rewind.rs#L638-L648).
It [counts a rewind](https://github.com/hicksonhaziel/virtax/blob/9fbc0ca5f/worker/vmm/src/orders/run.rs#L161-L174)
only after that call succeeds. Here the boot device failed during
thaw, before the VMM could resume execution. There is no evidence
that item 74 ran. The [worker-only restart](#restart-and-capture)
kept storage running.

No wrong item value was observed. The neighbour resumed, but its
witness file was not read again. The [host audit](logs/forks/stop/longone.after)
also stopped. The [new lines](logs/forks/stop/host.log) include
systemd detecting KVM after reexecution and a warning about suppressed
audit callbacks. The [initial module inventory](logs/forks/stop/longone.before)
had one region and one layer. The [last reading](logs/forks/stop/module.log)
had two regions and four layers. The [pool](logs/forks/stop/pool.log)
held 42 segments before the run. There is no closing reading, unmark
or verified deletion. No retry was made.

Run `python3 scripts/live/check_forks.py logs/forks` to check where
the trace ends. The failure coincided with host maintenance. The
commands above do not schedule that event. The public excerpts omit
host names, terminal colours in service logs, framework stack frames
and local paths. Machine and disk identifiers use marked and neighbour
aliases, and the recorded layer uses `previous`. The VMM excerpt groups
lines by file. Compare their timestamps in UTC.

### When do more forks pay?

**Forks help tests that wait. They barely help tests that touch new
memory, and neither does plain virtax on this lab.** The setup is that
of [one fork against eight](#one-fork-against-eight) with
[virtax a7f950580](https://github.com/hicksonhaziel/virtax/tree/a7f950580),
package timers stopped, the needrestart exclusion and the stricter
[host audit](scripts/audit.sh). Each case ran alone.

[The page program](scripts/live/pages.c) stores one byte on each of
20,000 new 4 KiB pages. The stock machines have no mark and no rewind
setting. The marked ones run it as a job, six rounds with a return
between them. Eight machines store 160,000 pages per round.

| Thousand pages per second, all machines | One | Eight | Eight / one |
|---|---:|---:|---:|
| Stock virtax, two runs each | 4.93, 4.89 | 7.69, 8.47 | 1.65 |
| Marked, rounds 1 to 4 | 4.61, 4.93, 4.97, 4.63 | 8.37, 7.18, 7.06, 7.12 | 1.55 |
| Marked, rounds 5 and 6 | 21.30, 21.08 | 29.78, 28.59 | 1.38 |

The rate divides all pages by the slowest guest's own duration. In the
first four rounds a marked fork runs at the speed of a stock machine,
one or eight. The eight marked forks are up to 17 percent below the
faster stock run in rounds 2 to 4 and within 2 percent in round 1. With two
stock runs this cannot separate a small cost of the mark from noise.
From round 5 the VMM [keeps the hot pages](logs/forks/controls/pageone.raw)
in place, so most stores no longer fault. The limit at eight is
therefore not specific to a mark. This lab nests KVM inside a cloud VM.
Its fault cost does not predict a bare-metal host.

[64 items that wait one second](scripts/live/waits.py) took
[70.540 s on one fork](logs/forks/controls/waitone.log) and
[27.111 s on eight](logs/forks/controls/waiteight.log), 2.60 times less.
Both times include unmark. Eight ideal forks would need eight seconds
of waiting. On eight, the first four jobs of each fork took 3.7 to 7.2
seconds. Then the VMM keeps the hot pages and every later job took 1.0
to 1.3 seconds. Longer runs share that start over more tests.

A return also takes the guest's clock back to the mark. The first
version of the page job waited for a time given by the host, so each
wait doubled until [round 5 passed its deadline](logs/forks/controls/clock/pageone.err).
The program now starts at once and the host releases all jobs together.
Both cases were repeated from zero. A test that compares guest time
with an outside clock sees the same shift.

### Four recovery trials

Each ran once on fresh forks of the same prepared point. Afterwards the
neighbour had its boot ID and marker, the pool its earlier count and
the module one region and one layer.

| Deliberate trouble | Result |
|---|---|
| Fill the scratch disk with 128 pages of room during a search | [The run ends with the page limit named and no finding](logs/forks/controls/space.log) |
| Kill the controller while item 505 runs | [The VMM abandons the run and refuses a later order](logs/forks/controls/disconnect.log) |
| Two forks share one notebook | [The second controller is refused, then each fork answers with its own](logs/forks/controls/shared.log) |
| Delete a fork but keep its boot disk | [The pool count shows the retained disk](logs/forks/controls/orphan.err), 42 to 44 segments, and 42 after deletion |

An earlier version of the planted disk test wrote below `/tmp`, which
virtax mounts in RAM. It could not have reached the scratch limit.
After [removing the point and the neighbour](logs/forks/controls/retire.log)
the pool was back at its first 23 segments and the module at zero
regions and layers. [Three machines and six disks](logs/forks/controls/verify.log)
from before the trials were still there.

From this directory `python3 scripts/live/check_controls.py logs/forks/controls`
recomputes the table from the logs and checks the audits, pool counts
and number of returns.

### The whole Tortoise ORM suite

All 2,579 tests of [Tortoise ORM](https://github.com/tortoise/tortoise-orm/tree/a09273419)
outside its benchmarks, from one prepared point without a network,
virtax a7f950580 on the [same nested setup](#when-do-more-forks-pay).
The [session](scripts/live/suite.sh) keeps PostgreSQL on the boot disk.
The [orders](scripts/live/suite.py) shuffle modules, then classes, then
tests, as pytest-randomly does. The reference is file order in one
process.

| Arm | Passed | Skipped | Failed | Errors | Differ from the reference | Time |
|---|---:|---:|---:|---:|---:|---:|
| [File order](logs/suite/plain-file.json), one process | 2,487 | 82 | 1 | 9 | | 84.6 s beside another guest |
| [Seed 17](logs/suite/plain-17.json), one process | 2,469 | 81 | 16 | 13 | 19 | 72.3 s alone |
| [Seed 29](logs/suite/plain-29.json), one process | 2,470 | 80 | 16 | 13 | 19 | 85.2 s beside another guest |
| [Seed 17](logs/suite/spread-17.log), a return before each test | 2,474 | 82 | 14 | 9 | 13 | 3,301.4 s on six forks |
| [Seed 29](logs/suite/spread-29.log), a return before each test | 2,474 | 82 | 14 | 9 | 13 | 2,899.4 s on six forks |

The time covers the tests of one order. For the last two it runs from
controller start through unmark. All five arms end with the same pool
and module counts, and [everything created for them is gone](logs/suite/retire.err).
The ten tests that fail in every arm are not findings. Nine need
`orjson`, which this bundle does not contain, and one expects a TCP
connection where the guest only has a Unix socket. The same three
orders in plain QEMU give the same outcome for every test except the
stopwatch below.

**Shuffled without a return, 19 tests change in either order.** With
seed 17, thirteen fail or stop in setup because an earlier test left
Tortoise without its connection, nine `explain` and four
`rows_affected` tests. Four `describe_model` tests ran before any test
that registers the models. One CLI test misses a package directory
after [another CLI test](#three-real-orders). The last is a stopwatch,
`test_state_building_performance_200_models`, which wants 200 models
within two seconds and took 6.5. Seed 29 has eighteen of the first
kind and the CLI test.

**With a return before each test, both orders give the same verdict for
all 2,579 tests.** The connection failures and the CLI failure are gone.
Thirteen tests still differ from the reference, the same in both
orders. Twelve of them [fail alone in plain QEMU](logs/suite/alone-qemu.log)
as well, ten `describe_model` tests and `test_rev_fk` and `test_rev_m2m`
in `test_model_methods.py`. They need some earlier test that registers
the models, and in file order one always ran. Their verdict is right.
A return shows a hidden dependency as a steady failure where a shuffle
shows it only sometimes. The thirteenth is the stopwatch. Alone in
QEMU it passes. After a return on this lab it took 35.6 and 27.6
seconds, so its failure says nothing about the suite.

**This is far slower than a plain run.** 72 seconds become 48 to 55
minutes on six forks. A [later build](#a-higher-limit-for-hot-pages)
brings seed 17 down to 15 minutes. The rest of this section describes
the earlier one. About 60 percent of the tests create a database
again after the return, and they take 95 percent of the time. On a
single fork such a test took 3.3 seconds in the
[first 100 tests of seed 17](logs/suite/rewound-17-100.log), a quick
one 0.2. That makes about 1.5 hours for an order on one fork, so six
were 1.6 to 1.8 times faster. An earlier version of this page scaled
those 100 tests by their number, though 92 of them are slow ones, and
said 2.5 times.

Two costs add up. The mark precedes the module fixtures, so nearly
every database test creates its database again. And each test touches
several thousand pages which the [nested host](#when-do-more-forks-pay)
supplies at some 5,000 a second. The plan was to run two orders if one
took longer than 15 minutes. The orders were shared between forks to
fit the budget. Each fork takes the next test of the order, so a test
follows a return and not its predecessor in the order.

Use a return per test to check verdicts or to hunt a leak, not to save
time on a suite like this. What a mark after the fixtures, or a host
without nesting, would change is not measured.

#### One failure, from its full history

Seed 17 runs 2,099 tests before `test_explain_format_text`, which then
fails. [The search](logs/suite/explain-17-169.log) passes it twenty
times alone, fails it once after all 2,099 and halves from there. Four
suspects do not split, so the search removes one part at a time. It
names `test_explain_option_false` and then `test_schema`, five times
with and five times without. 55 trials took 469 seconds on one fork,
and the VMM counted [55 returns](logs/suite/explain-17-169.raw).

[Plain QEMU](logs/suite/alone-qemu.log) without a mark agrees. The victim
passes alone, after either one and after both in the other order. It
fails only after this pair. The first test opens the database context
that its whole module shares. `test_schema` initialises Tortoise again
below it, so the next user finds no default connection. This is the
leak behind a [known victim](#three-real-orders), found here from the
other end and without a hint.

From this directory
`PYTHONPATH=../../pytest-mulligan python3 scripts/live/check_suite.py logs/suite plain-17 plain-29 rewound-17-100 explain-17-169 spread-17 spread-29`
lists every test that differs, with its error, and checks the order,
the job numbers and the number of returns.

### Plain once, then only the failures

A small [Python client](../../docs/python.md) marks, rewinds and runs
jobs. On an installed machine it [marked, rewound twice and unmarked](logs/client/mark.log).
Another machine [answered 20 jobs through it](logs/client/run.log).

`Suite` then ran seed 17 in one prepared guest. The
[plain order](logs/client/triage-17-198.log) took 67 seconds and 29
tests failed. Each ran once more from the mark. 15 failed again. 13
passed and one was skipped, as it is in file order. One retry cannot
tell an earlier test from timing. `why` can, with its 20 runs alone. All of it took 193.6
seconds. The same tests failed in an earlier plain run on another
machine, and the answers from the mark match the run that returned
before every test. [The check](scripts/live/check_client.py) compares
them and counts [every return](logs/client/triage-17-198.raw).

`why` then searched the 285 tests before `test_init_creates_migrations_package`
and named `test_makemigrations_writes_file`, in 49 trials and 149 seconds.

This finds tests that an earlier one breaks. It cannot see tests that
pass only because of an earlier one. The return before every test
[found those](#the-whole-tortoise-orm-suite).

### A higher limit for hot pages

The VMM keeps pages that most tests write and copies their marked bytes
back, so the next test does not fault them again. It kept at most
16,384. A test that creates a database here writes about 22,700, so
some 7,000 were given back and faulted in again after every return.
[Virtax f029a63f7](https://github.com/hicksonhaziel/virtax/commit/f029a63f7)
raises the limit to 32,768 pages or one eighth of RAM. Both builds ran
the same work on one server in one boot.

| | [16,384 pages](logs/limit/old) | [32,768 pages](logs/limit/new) |
|---|---:|---:|
| First 100 tests of seed 17, one fork | 330.0 s | 121.4 s |
| Median test with its return | 3,303 ms | 767 ms |
| Median pages given back, from test 11 on | 7,811 | 797 |
| Most pages kept | 15,970 | 26,750 |
| 500 small jobs, median | 14.7 ms | 12.1 ms |

All 100 verdicts are the same. The small jobs never come near either
limit, so their difference is noise between two runs. The price is up
to 64 MiB more memory on the host for each marked machine.

**A full comparison after each of 1,000 returns found no difference.**
Four machines did [250 each](logs/limit/new/limit-prove.log) with a job
that writes 20,000 pages. The mark kept more than 16,384 pages in
[987 of them](logs/limit/new/limit-prove.raw), so the new range was in use.
One machine would have needed 37 minutes.

[One command](logs/limit/new/command-17-198.log) now runs seed 17 plain
and sorts its 29 failures in 121.9 seconds, with the same 14 and 15 as
[before](#plain-once-then-only-the-failures).

**The whole of seed 17 with a return before every test took
[884.8 seconds](logs/limit/new/spread-17.log) on six forks, where the
lower limit took 3,301.4.** All 2,579 verdicts are the same as
[in that run](logs/suite/spread-17.log). A plain run takes 72. Seed 29
was not repeated. After this run the host audit stopped on
[one new kernel warning](logs/limit/new/spread-17.host.log), a timer
interrupt that took 21 ms. It names neither KVM nor the memory module.
The server is itself a virtual machine and may have been off its
processor, which was not checked. The audit began anew after it.

From this directory, `check_limit.py` recomputes the table.

```bash
PYTHONPATH=../../pytest-mulligan python3 scripts/live/check_limit.py \
  logs/limit logs/suite/names.json
```

### The final build on a clean install

A new overlay of the untouched virtax 0.1.25 install, set up only by
[the install page](../../docs/install.md). The programs were built
before, from [virtax f029a63f7](https://github.com/hicksonhaziel/virtax/tree/f029a63f7).
Same [nested setup and kernels](#reproduce-on-an-isolated-install) as
before. [The script](../../install/worker.sh) installed them, brought
the originals back and [installed them again](logs/final/worker.log).

**The comparison again.** 30 forced replacements, then 30 rewinds, in
one boot, timed as in the [first comparison](#same-boot-comparison).

| Through the checked SDK read | p50 | p99 (maximum) | Pool segments before / 10 / 20 / 30 / after |
|---|---:|---:|---|
| [Replacement](logs/final/replacement.log) | 640.657 ms | 866.641 ms | 23 / 28 / 28 / 28 / 23 |
| [Rewind](logs/final/rewind.log) | 23.067 ms | 215.586 ms | 23 / 26 / 26 / 26 / 23 |

The first three rewinds took 205, 187 and 215 ms, while the VMM learned
which pages to keep. The checked file is in memory, as before. The host
audits [before and after each arm](logs/final/checks.log) found no new
kernel warning.

**The first rewind by hand.** [The commands of the page](scripts/first.sh)
ran as written, with the control tool on a pipe. The guest deleted
`/etc` and `/usr` and changed a file on its disk. After the rewind
[all of it was back](logs/final/first.log). Machine and disk names are
replaced in that log.

```bash
python3 scripts/compare.py logs/final/replacement.log logs/final/rewind.log
python3 scripts/check_pool.py logs/final
```
