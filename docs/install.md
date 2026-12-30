# Install on a disposable server

This replaces two virtax programs on one server with builds that can
mark and rewind. It ends with a first rewind by hand. Use a server that
holds nothing you need. [The script](../install/worker.sh) keeps the
original programs and can put them back.

## What you need

* An x86-64 server with `/dev/kvm`, a TSC clock and Ubuntu 24.04. The
  tested one runs kernel 7.0.0-56-generic from `linux-generic-hwe-24.04`,
  with 7 processors and 24 GiB.
* virtax **0.1.25** on it, as one node. [virtax's own guide](https://docs.virtax.dev/setup/install)
  describes its current release, so take the 0.1.25 installer, fill in
  [the single-node file of 0.1.25](https://github.com/boxd-sh/virtax/blob/v0.1.25/installer/single-node.example.toml)
  and set `version = "0.1.25"` in it. [The lab](lab.md#measure-the-release)
  lists the other values and the two commands.
* `vx` on the server, from `vx-linux-x86_64.tar.gz` in
  [the 0.1.25 release](https://github.com/boxd-sh/virtax/releases/tag/v0.1.25),
  with `VIRTAX_API` and `VIRTAX_API_KEY` set. The address is the server's own,
  the `at` in `cluster.toml`, without a port and without `http://`. The API does
  not listen on `127.0.0.1`. The key is in `.virtax-state/api-key`, beside
  `cluster.toml` where the installer ran.
* Ubuntu 24.04 on x86-64 to build on, with `git`, `curl` and `sudo`. This can be
  the server itself. [An empty one](../evidence/clean-install/README.md) with 8
  processors took 14 minutes. One compiler process alone used 3.7 GB of memory.

No machine may run on the server while you install.

## 1. Build

Get both repositories next to each other.

```bash
git clone https://github.com/hicksonhaziel/Mulligan mulligan
git clone --branch mulligan https://github.com/hicksonhaziel/virtax mulligan/virtax
cd mulligan
```

Build the two virtax programs and the small control tool. `./setup`
is virtax's own script and installs its compilers and kernel headers.
The worker also needs a set of Go modules, and its build does not fetch
them.

```bash
cd virtax
./setup --without-go-modules        # then open a new shell here
(cd worker/images && go mod download)
cargo build --locked --release -p virtax-worker
cargo build --locked --release -p virtax-vmm --features rewind \
  --bin virtax-vmm --example rewind
cd ..
```

Build the runner and the agent as static programs.

```bash
rustup target add x86_64-unknown-linux-musl
cargo build --locked --release --target x86_64-unknown-linux-musl
```

Collect them in one directory and copy it to the server.

```bash
mkdir -p out
cp virtax/target/release/{virtax-vmm,virtax-worker,examples/rewind} out/
cp target/x86_64-unknown-linux-musl/release/mulligan-{host,agent} out/
cp install/worker.sh evidence/phase-6/scripts/quiet.sh out/
scp -r out SERVER:mulligan
```

## 2. Install

**Fetch every image you will need first**, while virtax still runs its own
programs, and keep these disks. With our build it
[refuses an image it has not fetched before](../evidence/clean-install/README.md#images-must-be-fetched-first).
Afterwards the same commands work for these images. The second one is for
[the pytest example](pytest.md#a-first-session-in-a-guest).

```bash
vx disk from-image docker.io/library/alpine:3.24 --name keep-alpine
vx disk from-image docker.io/library/python:3.12-slim --name keep-python
vx disk list          # go on when both are ready
```

Then on the server. The first script turns off Ubuntu's automatic package
upgrades. One of those [restarted virtax during a run](../evidence/phase-6/README.md#one-fork-against-eight).

```bash
cd ~/mulligan
sudo bash quiet.sh
sudo bash worker.sh .
```

Then put the runner where [Python](python.md) and [TypeScript](typescript.md)
look for it.

```bash
sudo install -m755 mulligan-host /usr/local/bin/
```

`worker.sh` prints `active` twice and `ready`. If a machine still runs it stops
before changing anything. A reboot clears the settings, so run
`worker.sh` again after one.

`sudo bash worker.sh --undo` brings the two original programs back and
nothing else. To fetch another image later, undo, fetch it and install
again. The server keeps the TSC clock until the next reboot.
Automatic upgrades stay off until you turn them on again. Undo **before**
you upgrade virtax. The script keeps the programs it found the first time.

```bash
sudo rm /usr/local/bin/mulligan-host /etc/needrestart/conf.d/mulligan.conf
sudo systemctl enable --now apt-daily.timer apt-daily-upgrade.timer
```

## 3. The first rewind

Make a small machine without a network, from wherever `vx` runs. `DISK` and
`MACHINE` stand for the IDs that the first and third command print.

```bash
vx disk from-image docker.io/library/alpine:3.24 --name first-boot
vx disk wait DISK
vx machine create DISK --name first --cpus 1 --memory 1G -- sleep 3600
vx machine wait MACHINE running
vx machine stop MACHINE
vx machine wait MACHINE stopped
```

Choose rewinding for this one machine, on the server. The file is read
when the machine starts.

```bash
echo manual | sudo tee /run/virtax/rewind/MACHINE
```

Start it and leave something on its disk.

```bash
vx machine start MACHINE
vx machine wait MACHINE running
vx machine exec MACHINE -- sh -c 'echo before > /root/note; sync'
```

On the server, open the control tool. It answers `ready`. Type `mark`,
wait for `mark ok` and leave the tool open.

```bash
sudo virtax-rewind /run/virtax/vmm MACHINE
```

Now do damage from the other side.

```bash
vx machine exec MACHINE -- sh -c 'echo after > /root/note; rm -rf /etc /usr; sync'
```

Type `rewind` in the control tool and wait for `rewind ok`. Then look.

```bash
vx machine exec MACHINE -- sh -c 'cat /root/note; ls /etc | wc -l'
```

It prints `before`, and [the files are back](../evidence/phase-6/logs/final/first.log). Type `unmark`, then close
the tool with Ctrl-D.

**A machine can be marked once each time it starts.** After `unmark` a new
mark is refused with `scratch volume is in the wrong state`. Stop the machine
and start it again first.

Keep the machine for [section 4](#4-the-same-from-code), or clean up. Remove
the setting after the machine has stopped.

```bash
vx machine stop MACHINE
vx machine wait MACHINE stopped
sudo rm /run/virtax/rewind/MACHINE     # on the server
vx machine remove MACHINE --disks boot
```

If any order fails or gets no answer, throw the machine away. Do not
mark it again.

## 4. The same from code

The clients run on the server. Get this repository there too, and use a
virtual environment. On Ubuntu, `sudo apt install python3-venv` first.

```bash
git clone https://github.com/hicksonhaziel/Mulligan ~/mulligan-src
cd ~/mulligan-src
python3 -m venv .venv
.venv/bin/python -m pip install ./pytest-mulligan
```

Both tools need root. The examples also call `vx`, so pass its address and key
through `sudo`. Start the machine of section 3 again, because it was marked
once.

```bash
vx machine stop MACHINE
vx machine wait MACHINE stopped
vx machine start MACHINE
vx machine wait MACHINE running
sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY \
  .venv/bin/python examples/python/rewind.py MACHINE
```

It prints `back at the mark` and how many pages it threw away. Stop and start
the machine, then do the same with Node 22.18 or later.

```bash
sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY \
  node examples/typescript/rewind.mts MACHINE
```

Then clean up as in section 3.

## Next

[Prepare a machine for jobs](notebook.md#prepare-a-machine-for-jobs) or [a
pytest session](pytest.md#a-first-session-in-a-guest), and read more about
[Python](python.md) or [TypeScript](typescript.md).
