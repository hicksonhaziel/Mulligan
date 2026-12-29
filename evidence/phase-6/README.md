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

Worker restart, capture through an installed worker, deletion and actual
guest isolation require the installed system. No offline fault here ran
in a rewinding guest.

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
