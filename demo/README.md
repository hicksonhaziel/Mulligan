# Break this computer

The page of Mulligan. A visitor gets a real virtax machine and may destroy it.
One button takes the same machine back, without a restart. Below that, ten
small changes break a receipt, and the page finds the two that did it.

Everything a visitor sees comes from the machine or from the server that takes
it back. When no machine can be had, the page plays a [recording](record.py)
of a real visit and says that it is one.

| Part | What it does |
|---|---|
| [page](page/index.html) | Plain HTML, CSS and JavaScript. No build step |
| [server/app.py](server/app.py) | One socket for each visitor. Checks what they send |
| [server/desk.py](server/desk.py) | The queue and the limits |
| [server/slot.py](server/slot.py) | One machine and its mark |
| [lookout](lookout/src/main.rs) | Runs inside the machine and reports which files are gone, ten times a second |
| [shop](shop/changes.json) | The receipt, and the ten changes |
| [install](install/setup.sh) | Puts it on a server |

## How a visit goes

1. The server starts a machine from a fresh copy of one disk, reads what a first
   command would read, and marks it. It rewinds a few times before the first
   visitor, because the monitor [learns which pages to keep](../docs/design.md).
2. A visitor gets the next free machine, or a place in the queue. They have five
   minutes, and 75 seconds without a key or a click.
3. "Mulligan" sends a rewind to the monitor. The page says "back" only after
   a program inside has answered. It shows both times, as the server measured them.
4. After each visitor the machine is rewound before anybody else gets it.

The search is [the one from the Python package](../docs/why.md). Each trial
starts with a rewind and really runs its changes and the check. The page draws
one column for each trial.

`./check page` tests the [visit](page/visit.js) with a simulated socket and
replays the four dated recordings. It checks that a delayed message cannot
answer a later request. The [café tests](tests/trials.mjs) distinguish the
five clean checks from the one trial with the remaining changes.

The [file map](page/map.js) and [rewind symbol](page/files.js) use the
same list of watched paths. A report can arrive before that list has
downloaded. Keep the changes by index so the names can arrive later.
[File tests](tests/files.mjs) check every cell against its path and replay
the [recorded deletion](page/recorded/delete.json) through both views.

## Read the lab results offline

[The page data](page/recorded/lab.json) comes from three separate experiments.
[Shop](../evidence/repairs/README.md) pairs the MCP trials on virtax with
the fresh orders on GitHub. [Search](../evidence/phase-6/README.md#one-failure-from-its-full-history)
contains every Tortoise trial in run order. [The 2,099 names](page/recorded/order.json)
come from the plain shuffled run. Positions distinguish repeated names.
The page leaves out test parameters. The search log gives the first four IDs
and the size of each selection. In this run every split kept a contiguous
half. The extractor reconstructs those ranges and checks the lengths, the
recorded IDs and both halves of each split. [Timing](../evidence/phase-6/README.md#the-final-build-on-a-clean-install)
runs from the order until the guest file reads back, in microseconds.
None of these numbers comes from the current visitor.

Run `python3 demo/evidence.py` from the repository root to rebuild the file.
`./check docs` compares it to the logs without writing.

## Strangers run commands here

The page gives everybody root in a machine, so the machine has to be the limit.

- A machine has one processor, 512 MB and no network. Its disk is a copy.
- The server that holds the machines should hold nothing else, and should have
  no way out to the internet.
- The page's server runs without root. A [small helper](install/mulligan-demo-root)
  may mark and rewind the machines it is given, and nothing else.
- Messages from inside a machine count as written by a stranger. The server
  passes on only fields it knows, and the page never puts them in as HTML.
- Terminal output above 256 KB a second is left out, and the page says how much.
- One address gets two visits at once and 40 an hour.

A visitor who writes too much in one go uses up the room beside the mark. The
rewind then fails, the page says so, and the server builds a new machine.

What stays open: virtax runs its monitor as root and without a sandbox of its
own. Whoever finds a way out of a machine has the whole server, with the key of
its control API. So that server should itself be a virtual machine, with no
other account or key in it. The [limits of Mulligan](../docs/security.md) hold here too.

## Run it

You need a server with virtax and our [rewind build](../docs/install.md), and
a disk made from `docker.io/library/python:3.12-alpine`.

```sh
cargo build --release --target x86_64-unknown-linux-musl -p mulligan-lookout
printf 'VIRTAX_API=%s\nVIRTAX_API_KEY=%s\n' "$address" "$key" | sudo tee /etc/mulligan-demo.env >/dev/null
sudo bash demo/install/setup.sh "$disk" 3 target/x86_64-unknown-linux-musl/release/lookout
curl localhost:8080/state.json
```

The first start takes some seconds for each machine. The page is on port 8080.

`python demo/record.py http://localhost:8080 demo/page/recorded` makes the
recordings again. [static.sh](static.sh) makes a copy of the page for any web
server, so that it opens even when the machines are off.

## Not ours

[xterm.js](page/vendor/LICENSE) is under the MIT licence.
[Familjen Grotesk and Commit Mono](page/fonts/OFL.txt) are under the SIL Open Font License.
