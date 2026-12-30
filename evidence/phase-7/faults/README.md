# Deliberate mistakes

These patches make our own code wrong on purpose. Never install them on
a server you want to keep.

| Patch | Applies to | Mistake |
|---|---|---|
| [virtax.patch](virtax.patch) | [virtax `f029a63f7`](https://github.com/hicksonhaziel/virtax/tree/f029a63f7) | A file beside the run socket names one mistake and the return that makes it |
| [agent.patch](agent.patch) | this repository | The job `repeat` rings the bell and leaves the previous record in place |
| [host.patch](host.patch) | this repository, after `agent.patch` | The host no longer compares the number of a record |

Apply each to a copy of the tree with its own `CARGO_TARGET_DIR`, then
build as on the [install page](../../../docs/install.md#1-build).

`virtax.patch` reaches eight mistakes that the monitor already had for
its tests, and adds two. One hot page that differs from the mark is
counted as copied but left alone. One disk block that differs from the
marked disk stays in the scratch map. The page that is not given back
now takes the hot page path. Each writes `PLANTED` to the log.
