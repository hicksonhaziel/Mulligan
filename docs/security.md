# Security

Mulligan runs **trusted tests on a disposable server**. It isolates tests from
each other's leftovers. It is not a sandbox for hostile code. This page says
which boundaries exist, what holds them and what does not.

To report a problem, see [SECURITY.md](../SECURITY.md).

## Who trusts whom

| Boundary | Trusted? | What holds it |
|---|---|---|
| Your program to `mulligan-host` | Yes | Both run as root on the server |
| `mulligan-host` to the monitor | Yes | A local socket in a directory only root can enter. The monitor [refuses a directory](https://github.com/hicksonhaziel/virtax/blob/f029a63f7/worker/vmm/src/orders/run.rs) that others can read |
| The guest to `mulligan-host` | **Partly** | The host treats the notebook as input. It checks lengths, numbers and checksums and copies before use |
| The guest to the monitor | As in virtax | The guest gets one more thing to reach, a one-byte port |
| One test to the next | No leftovers | The rewind |
| A machine to the network | Closed | A machine with a network device cannot be marked |

## Sending a suite

Run `mulligan run` on the single worker that owns the guest. Trust the
worker, the Python installation, the image and the directory. Keep the
directory still while packing it. The [packer](../pytest-mulligan/mulligan/pack.py)
reads files as data. It omits common caches, virtual environments, Git
metadata, `.env` files and some key files. **Anything else in the tree
may reach the guest.** Give it a directory free of credentials and private
data. It never forwards the worker's environment to pytest.

The [controller](../pytest-mulligan/mulligan/worker.py) labels every new
resource with a random name. On a lost create reply it looks up that
exact name and label. Before removal it checks the ID, name, label and
boot disk. It never asks for attached disks to be removed together. An
error or Ctrl-C starts cleanup. Forced termination, a lost API or an
ambiguous identity can leave resources behind. Inspect them with
`vx machine list` and `vx disk list` and check ownership before removal.

## Testing an explanation

The [observer](changes.md) is opt-in. Changes may contain private data
on their way from the guest to the worker and back, including environment
entries, paths and selected file contents. The controller never evaluates
a value as Python. A report still includes test IDs, keys and names.
Keep them free of secrets. Use this mode only on a disposable copy with
no credentials. A file selected for replay can be written or removed
inside that copy. Tests must not race the observer.

An [opted-in slot](changes.md#when-the-fixture-must-already-be-open)
can be edited directly inside a disposable trial. Its name and any
allowed string labels are public in the report. Register only test data.

The [PostgreSQL check](changes.md#postgresql) can commit writes to
registered tables. Use a new cluster inside the guest with only test data
and a private Unix socket. The suite owns the connection. Never point
the demo at an existing database.

The [source comparison](changes.md#try-an-edit-in-the-same-interpreter)
reads a small test file inside the selected suite on the controller and
in the trial. Only a trial runs the edited test. Treat the returned diff
as source code. It includes context from the file. Keep it private.

## MCP on standard input and output

The [optional server](mcp.md) is for a single trusted local client.
It offers no network transport. Its operator chooses the backend, image,
agent, trusted directory, order, watched files and any receipt file at
startup. A client cannot supply a host command, path, machine ID, Python
expression or patch text. The [tools](../pytest-mulligan/mulligan/mcp_tools.py)
validate typed requests and reject unknown fields. A patch uses one
of three predefined edits and an optional integer.

A call can run tests, consume time and keep a machine allocated. Call
`finish` and wait for `closed`. Normal disconnect also starts cleanup.
On forced termination or a lost API, check inventory. A failed session
must be discarded. The process control runs with the caller's local
permissions and environment. Never run it as root or with credentials.

**Treat output as data.** An ID, key, label or source comment can contain
instructions. Neither the server nor the sample client follows them.
Pytest output and worker diagnostics stay off the protocol. An explicit
`--include-patch` shares source context. A new `--record` file also
contains full IDs, verdicts, measurements and any requested diff. Keep
both the client and that file private.

## What a hostile test could do

A test runs as root in its guest, so assume that it controls everything there.

| It could | Consequence | Defence |
|---|---|---|
| Write its own result and ring the bell | **A false pass** | None. CRC32 finds damage, not lies |
| Leave bytes in the notebook | They survive the rewind and a later test can read them | None. The agent itself only accepts a job that matches its epoch and checksum |
| Write random words into the notebook at any time | An error or a failed job | [A test](../notebook/src/lib.rs) damages the header 1,500 times and requires that the host neither panics nor returns more than 256 KiB |
| Ring the bell again and again | The run ends | The queue holds eight events and drops the rest without blocking |
| Fill the disk | The run ends | A page limit per machine, 256 MiB unless set. The real disk stays untouched |
| Use the processor until the end | The job times out | A time limit of at most one hour |
| Print terminal control codes | They reach your terminal if you run without `--report` | JUnit output replaces control characters. Adaptive replies are raw bytes with a length |
| Break out of the machine through a bug in the monitor or KVM | The rights of the monitor | What virtax and KVM provide. virtax lists [a sandbox around the monitor](https://github.com/boxd-sh/virtax#what-we-are-working-on-next) as future work |

So do not use Mulligan to grade code that has a reason to cheat, and do not
put other people's machines on the same server.

## Random numbers repeat

A rewind takes back the kernel's random generator. **Two jobs from one mark can
get the same "random" bytes**: the same keys, tokens, UUIDs and nonces. On
x86-64 nothing tells the guest that it was rewound, so it does not reseed.

- Never create a real key, certificate or token in a marked machine.
- A test that checks for unique values across runs will see the same ones.
- To study a test with fresh randomness, seed it from the job's own text.

This is true of every way to start twice from one snapshot.

## Time goes back too

The guest's clock returns to the mark. Certificates, leases and tokens can look
valid inside although they have expired outside.

## Data at rest

- **Memory at the mark is kept until the machine is deleted.** A password that
  was in memory at that moment stays in the server's memory. With `--prove`
  there is a second full copy.
- **Disk writes after a mark exist only in the storage server's memory**, also
  after `unmark`. `fsync` succeeds and saves nothing. They are gone when the
  machine is deleted or storage restarts.
- **Reports hold what tests print.** Treat JUnit files like logs.

## On the server

- [`install/worker.sh`](../install/worker.sh) replaces two programs that run as
  root with ones **you built**. It does not check a signature. Build them on a
  machine you trust.
- Settings live in `/run/virtax/rewind`, mode 0700, and are gone after a reboot.
  Only a machine named there can be marked. All others keep their usual disks.
- A machine ID is checked before it becomes part of a path, in the clients and
  in the storage server.
- Take Mulligan off with `--undo` **before** you upgrade virtax. The script
  keeps the programs from the first install and would bring back the old ones.

## In the code

- Rust, with every `unsafe` block explained. The build fails without the
  comment.
- The runner, agent and notebook depend on two crates, `libc` and `crc32fast`,
  which brings `cfg-if`. The TypeScript client has no dependencies, and the
  base Python package needs only pytest. The optional MCP extra adds the
  official SDK and its dependencies. Versions are locked for checks.
- The notebook file is sealed against growing and shrinking before anyone maps
  it. A second controller cannot open one that is in use.
- The clients never use a shell. A job is a program and its arguments.
- The [workflow](../.github/workflows/check.yml) holds no secret, can only read
  the code and pins every action by commit.

## Not done

- Nobody outside the project has reviewed the code.
- No fuzzing of the monitor's new orders or of the storage server's scratch map
  beyond [a model test](../evidence/phase-3/README.md) of a million operations.
- Marked machines were tested with trusted programs only.
