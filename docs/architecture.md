# Architecture

This page follows one job through every part of Mulligan and says what each
part promises. [Rewind, step by step](design.md) goes deeper into the monitor,
and [State at a mark](state.md) lists every piece of state.

## The problem

A machine's state lives in four places with four owners: memory in a kernel
module, registers in KVM, device queues in the monitor and disk blocks in the
storage server. A rewind is right only if all four go back to the same instant,
while nothing writes to any of them. The result of the job must not go back.

## The parts

```mermaid
flowchart TB
  C["Your program<br/>Python, TypeScript or a shell"]
  subgraph server ["The server, as root"]
    H["mulligan-host<br/>queue, deadlines, report"]
    V["virtax-vmm<br/>one per machine: mark and rewind"]
    S["virtax-worker, storage server<br/>scratch map per marked disk"]
    M["virtax_host<br/>kernel module: memory layers"]
    N[("Notebook<br/>4 MiB, sealed")]
  end
  subgraph guest ["The machine"]
    A["mulligan-agent"]
    J["One job"]
  end
  D[("The real disk")]
  C -->|"one line per job"| H
  H -->|"local socket"| V
  V -->|"release pages"| M
  V -->|"mark, rewind, unmark"| S
  S -.->|"reads only, once marked"| D
  H <--> N
  N <--> A
  A --> J
  A -->|"rings a port"| V
```

| Part | Owns | Never does |
|---|---|---|
| `mulligan-host` | The order of the jobs, their numbers, the time limit, the verdict | Touch guest memory other than the notebook |
| `virtax-vmm` | The mark, the processors, the devices, the moment of a rewind | Decide whether a job passed |
| Storage server | Every disk write after a mark, in a map in memory | Write a marked block to the real disk |
| Kernel module | Which memory page belongs to which layer | Know about marks. It is virtax's own, unchanged |
| `mulligan-agent` | Starting one job and recording what it did | Outlive the job. It goes back with the rest |

## One job

```mermaid
sequenceDiagram
  participant H as mulligan-host
  participant V as virtax-vmm
  participant S as storage server
  participant A as agent, in the guest
  A->>V: port write: ready
  Note over V: park processors, stop devices, save state
  V->>S: mark
  Note over V: freeze memory
  V->>H: M
  H->>H: write job 1, publish its epoch last
  H->>V: time limit
  Note over V: start devices and processors
  A->>A: run job 1, write the result, checksum last
  A->>V: port write: done
  Note over V: park processors, stop devices
  V->>S: rewind, check the new generation
  Note over V: put memory, devices and processors back, and check them
  V->>H: B
  H->>H: read result 1, write job 2
  H->>V: time limit
  Note over V: clocks last, then run from the mark
```

**The host only touches the notebook while the machine stands still.** The
monitor asks for the next job after the restore and its checks, and before the
processors run. So no job can start on a machine that failed a check, and no
result can change while the host reads it.

The agent does not know that it was rewound. In its memory it is always waiting
for the first job. It sees that the epoch in the notebook differs from the one
it remembers, and takes whatever job is there.

The letter tells the host how the job ended.

| Letter | Meaning | Outcome |
|---|---|---|
| `M` | The machine is marked and waits for the first job | |
| `B` | The agent rang once and nothing else happened | `pass`, `exit-N`, `signal-N` or `io-N`, from the record |
| `T` | The time ran out | `timeout` |
| `F` | The guest panicked, reset or powered off | `crash`, even if a good record is there |
| `S` | The scratch disk was full | The run ends, and this job has no result |
| `U` | The mark is gone, the run is over | |

## Life of a machine

```mermaid
stateDiagram-v2
  [*] --> Ordinary
  Ordinary --> Marked: mark
  Ordinary --> Ordinary: mark refused before anything changed
  Marked --> Marked: rewind
  Marked --> Fallen: panic, reset or poweroff
  Fallen --> Marked: rewind
  Marked --> Spent: unmark
  Marked --> Lost: a rewind fails after parking
  Fallen --> Lost: a rewind fails after parking
  Spent --> [*]: delete
  Lost --> [*]: delete
```

- **Fallen** is a crash that a rewind undoes. The processors are caught at a
  barrier before virtax would end the machine.
- **Spent** machines run on and keep what they did since the last rewind. Their
  disk writes are still only in memory, so they cannot be marked again and
  should not hold anything of value.
- **Lost** machines stay parked. Nothing tries to repair them.

## Rules that always hold

Each rule has a test or a deliberate fault that breaks without it.

| Rule | Why | Shown by |
|---|---|---|
| A rewind that fails after parking never lets the machine run | A half-restored machine gives wrong answers quietly | [A release that stops halfway](../evidence/phase-2/logs/half.log) |
| Ownership is checked, not only bytes | A leftover page can hold the right bytes today and wrong ones later | [A skipped page](../evidence/phase-1/logs/page.log) and [the decision](decisions/0002-check-page-ownership.md) |
| Devices stay quiet until every check has passed | A device can write to memory as soon as it starts | [Queue positions](decisions/0003-restore-queues-while-parked.md) |
| No write reaches the real disk between mark and the end of the attachment | The marked state must survive the test | [227 returns, unchanged digest](../evidence/phase-3/README.md) |
| A marked disk never opens a second session | A new session would have an empty map and write to the real disk | [Broken links in three phases](../evidence/phase-6/README.md#a-lost-connection-after-a-mark) |
| A crash wins over a complete result | A guest can die after writing a good record | [`fall_overrides_valid_record`](../runner/src/main.rs) |
| A result counts only for the job and epoch that asked for it | An old record must never pass for a new one | [`old_sequence`](../runner/src/main.rs) |
| A broken trial is an error, never a failed test | Otherwise `why` would blame a test for our own fault | [`test_a_wrong_answer_is_no_verdict`](../pytest-mulligan/tests/test_suite.py) |

## Why a rewind is quick

Freezing memory costs little, because later writes go to new private pages and
the frozen ones stay where they are. Going back means dropping the private
pages. The slow part comes after that: the next job touches the same pages
again, and each one is a fault.

So the monitor remembers which pages were private at the last eight returns.
A page seen three times stays, and gets its marked bytes copied back instead.
[This took the median from 22.5 to 3.2 ms](../evidence/phase-5/README.md) in a
lab guest with two processors, timed inside the monitor. A mark keeps at most
32,768 such pages or one eighth of memory, whichever is less.

It is also the riskiest part, because a kept page that was not copied back is
wrong memory. Every rewind therefore lists the private pages again and compares
each kept one with its marked bytes, with and without `--prove`.

## Failures

| What happens | What you get |
|---|---|
| The job fails, hangs or crashes the guest | A result, a rewind and the next job |
| The scratch disk fills up | The run ends with an error. The map is bounded, 256 MiB unless set |
| `mulligan-host` dies | The machine is parked and kept for deletion |
| `virtax-worker` restarts | [The mark survives](../evidence/phase-6/README.md#restart-and-capture) |
| The storage server restarts | [A marked machine is lost](../evidence/phase-6/README.md#storage-stopped-during-a-rewind), others reconnect |
| A check finds a difference | The machine stays parked, and the error names the first difference |

## Why it is built this way

- **In the monitor, not in the guest.** A guest kernel that panicked cannot
  restore itself.
- **Scratch writes in the storage server.** Disk requests never pass the
  monitor in virtax. The storage server is the one place that sees them all.
- **A notebook in shared memory.** The machine has no network, and a socket's
  state would go back with it. Memory outside the mark needs no driver.
- **A separate program for the queue.** The monitor only knows about marks. The
  runner can change without touching the part that must never be wrong.
- **One mark per disk.** virtax repairs one unrecorded memory layer after a
  worker restart, not two. A second mark
  [is refused](../evidence/phase-6/README.md#second-mark) before anything changes.

The [decisions](decisions) record three of these with what they cost.
