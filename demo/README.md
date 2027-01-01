# Break this computer

[Open Mulligan](https://mulligan.boxd.sh/). Delete the files in a disposable
Linux guest or choose a crash from the arrow menu. Press the yellow key.
The guest answers from the same boot. Click the receipt for the two times.

**Find a bug** takes you to a café. Ten things changed before the till
charged 6,000 for an order that costs 8.00. Ask Mulligan to find the
cause. You can inspect each trial, pick different changes and add your own.

The guest and the café can run live. If a machine is unavailable, the page
can play a [dated recording](record.py) for the built-in examples.
It never substitutes a recording for a command or a custom search.
The proof and measurements further down come from the linked lab runs.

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
2. Choosing an action asks for a machine. Visitors get the next free one
   or a place in the queue. The amber display and terminal show the place
   reported by the server. A queued café search prints it on the paper.
   The estimate assumes everyone uses all their time. It can change as
   people leave. A visitor can give up their place to play a recording,
   except for an interactive shell or a custom search.
   Each live visit lasts at most five minutes, with a 75 second idle limit.
3. The yellow key sends a rewind to the monitor. The [client](page/visit.js)
   waits for the program inside to answer before it says the guest is back.
   The server measures both times from the same start. The guest reply
   includes the rewind. Neither includes the trip to the browser.
4. If the connection or machine is lost, that ends the visit. The page
   never resends a command on its own. A fresh visit starts separately.
5. The server rewinds a guest before the next visitor can use it. A failed
   guest is taken out of the pool.

The search is [the one from the Python package](../docs/why.md). Each trial
starts with a rewind and really runs its changes and the check. The page draws
one column for each trial. Once the search finds the two changes, flip the
switches beside the printer. Each position points to a real trial. The
[comparison](page/trials.js) needs four receipts that agree with the
outcomes for the clean mark, each change alone and the pair. It never
runs an extra command or makes up a total.

`./check page` tests the [visit](page/visit.js) with a simulated socket and
replays the four dated recordings. It checks that a delayed message cannot
answer a later request. The [café tests](tests/trials.mjs) distinguish the
five clean checks from the one trial with the remaining changes. The
[printer tests](tests/search.mjs) check that changing the selection and
cancelling a queued search leave the previous trial labels intact.

Before a visit, the [rewind symbol](page/files.js) has one dot per
[recorded path](page/recorded/files.json). The live path list downloads
only when a visitor starts. The guest supplies the count and the changes
for both the dots and the [file map](page/map.js). A report can arrive
before the list, so the map keeps changes by index until the names arrive.
[File tests](tests/files.mjs) check every cell against its path and replay
the [recorded deletion](page/recorded/delete.json) through both views.

## The page

The [startup script](page/early.js) remembers one early press while the
controls load. Hiding the tab, leaving the page or waiting 12 seconds
cancels it. [Startup tests](tests/start.mjs) cover these cases and direct
links into the page. The [recorded views](page/lab.js) load separately.
Retrying an illustration or its data never sends a command to a machine.

The café preloads the [ten changes](shop/changes.json). A missing or
incomplete list offers **Retry loading** on the main key. This fetches
only the list. Press **Find the cause** to start a search.

The [machine](page/machine.js) uses two stills and three sheets of
intermediate poses. Small prints from the same camera sit under the face
and the price wheel while the photographs load. If a photograph fails,
its print stays. With data saving enabled or a reported 2G connection,
the computer breaks into a print of its parts. Animation downloads wait
until the computer is in view or someone reaches for a control.
One sheet covers the whole motion. Phones
get a smaller version of that sheet and the broken pose. The other two
sheets add frames on larger devices when the visitor reaches for a control.
With reduced motion, it switches between stills. **Enable sound** loads the
mechanical effects. **Mute sound** turns them off again.
The [server](server/app.py) labels WebP images and WOFF2 fonts explicitly,
even on a minimal host and when serving a precompressed copy.

Opening the [inspector](page/inspector.js) lets you use the shell, watch the
files or read the last receipt. The terminal loads only when requested.
The [PNG](page/slip.js) is drawn in the browser. It names the action and
shows the measured times, released pages and boot comparison. A recording
also carries its date. **Share PNG** opens the device’s share sheet where
file sharing is supported. Elsewhere **Copy result** gives you the caption
and demo link. Both the image and the text omit commands, paths and boot IDs.

**Who left the sale on?** lets you undo or replay just the price in
[a recorded session](page/shop.js). Inspect the jobs and the failure
fingerprint. **Same test. Same failure?** compares that pair with a
[discount flag](../examples/leftovers/test_counter.py#L111-L124) that
led to a different assertion on replay. Each vertical column on the
yellow card represents one hex digit of the failure ID. A dot marks
a one, high bit first. The [test](tests/failures.mjs) reads the pattern
back. **Would you merge this?** compares three repairs by the same
agent. It shows the verdict for each test in the order and the
number of fresh orders that pass on GitHub.

**2,099 suspects** plays the [search](page/scale.js) by trial, in the
recorded order. Move across the field with a pointer or the arrow keys
to read a name. Drag the slider to a particular run or jump to the pair.
The page fetches the names as the field approaches the viewport.

**What the key puts back** is a [3D illustration](page/cutaway.js).
Drag to turn the layers. Step through a mark, a failed run, rewind and
verification. The yellow notebook stays outside the state that rolls
back. Without the drawing the four steps stay visible as text.

## Read the lab results offline

[The page data](page/recorded/lab.json) keeps four experiments separate.
[Shop](../evidence/repairs/README.md) pairs the MCP trials on virtax with
the fresh orders on GitHub. [Flag](../evidence/causes/logs/leftovers/result.jsonl#L11)
has one successful undo and a replay with a different failure ID.
The IDs come from the logs. The line numbers come from the assertions
in the two examples. Compare IDs within one run. Even a different file
path can change [the result](../docs/changes.md).
[Search](../evidence/phase-6/README.md#one-failure-from-its-full-history)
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
- One address gets two visits at once and 40 an hour. The queue holds up
  to 200. Only the page’s own origin can open the socket.

A visitor who writes too much in one go uses up the room beside the mark. The
rewind then fails, the page says so, and the server builds a new machine.

The virtax monitor runs as root, without a sandbox of its own. Anyone
who escapes a guest controls the server, including its API key. Run the
server in its own virtual machine, with no other account or key in it.
The [limits of Mulligan](../docs/security.md) hold here too.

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
recordings again. For a local, recordings-only copy, run the following from
the repository root, then open [the page](http://127.0.0.1:8000).

```sh
demo/static.sh target/demo
python3 -m http.server --bind 127.0.0.1 --directory target/demo 8000
```

The [static script](static.sh) includes the recordings and the list of
changes. Without a server address it labels the recording in the HTML
before the controls load. It disables the live shell, custom changes and
WebSocket connection. The copy and its controls share the `data-recorded`
labels in [the page](page/index.html).

With scripting disabled, [the reading view](page/reading.css) removes
buttons that need a script. A native disclosure under the café bill links
to the [recorded trials](page/recorded/why.json) and [price parser](shop/receipt.py).
The local commands, source links and proof remain readable. A
[static print](page/studio/files.svg) puts each dot in the same place as
the [live file map’s cover](page/files.js).

## Third-party assets

[xterm.js](page/vendor/LICENSE) is under the MIT licence.
[Familjen Grotesk and Commit Mono](page/fonts/OFL.txt) are under the SIL Open Font License.

These marks identify the projects used here. Each belongs to its owner.
None implies sponsorship or endorsement.

- [boxd](https://boxd.sh/favicon.svg) and [virtax](https://virtax.dev/shared/logo-sprite.svg) provide the machine and virtualisation platform.
- The [Invertocat](https://brand.github.com/foundations/logo) links to the repository and the run results on GitHub.
- Python and the [Python logo](https://www.python.org/community/logos/) are trademarks of the Python Software Foundation.
- The [pytest logo](https://github.com/pytest-dev/pytest/blob/main/doc/en/img/pytest_logo_curves.svg) appears unchanged. © 2016–2017 Vasily Kuznetsov and [other members of the pytest design team](https://github.com/pytest-dev/design/blob/43bbb9b7c2fd484a60c6922b903ca76796b3f45b/AUTHORS), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
- The [Model Context Protocol](https://modelcontextprotocol.io/) logo links to the project, under the [LF Projects trademark policy](https://lfprojects.org/policies/trademark-policy/).
- PostgreSQL and the elephant logo (Slonik) are registered trademarks of the PostgreSQL Community Association of Canada. The logo identifies the database used in the Tortoise experiment under the [project’s trademark policy](https://www.postgresql.org/about/policies/trademarks/).
