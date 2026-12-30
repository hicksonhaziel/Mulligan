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
* `vx` signed in to it, or `VIRTAX_API` and `VIRTAX_API_KEY` set. The
  address has no port and no `http://`, for example `127.0.0.1`.
* A second x86-64 Linux machine to build on, or the server itself.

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

On the server. The first script turns off Ubuntu's automatic package
upgrades. One of those [restarted virtax during a run](../evidence/phase-6/README.md#one-fork-against-eight).

```bash
cd ~/mulligan
sudo bash quiet.sh
sudo bash worker.sh .
```

It prints `active` twice and `ready`. If a machine still runs it stops
before changing anything. A reboot clears the settings, so run
`worker.sh` again after one.

`sudo bash worker.sh --undo` brings the two original programs back and
nothing else. The server keeps the TSC clock until the next reboot.
Automatic upgrades stay off until you turn them on again. Undo **before**
you upgrade virtax. The script keeps the programs it found the first time.

```bash
sudo rm /etc/needrestart/conf.d/mulligan.conf
sudo systemctl enable --now apt-daily.timer apt-daily-upgrade.timer
```

## 3. The first rewind

Make a small machine without a network, from wherever `vx` runs.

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

Clean up. Remove the setting after the machine has stopped.

```bash
vx machine stop MACHINE
vx machine wait MACHINE stopped
sudo rm /run/virtax/rewind/MACHINE     # on the server
vx machine remove MACHINE --disks boot
```

If any order fails or gets no answer, throw the machine away. Do not
mark it again.

## Next

[Run numbered jobs](notebook.md#installed-command-mode), [prepare a
pytest session](pytest.md#inside-a-disposable-vm) or drive it from
[Python](python.md) or [TypeScript](typescript.md).
