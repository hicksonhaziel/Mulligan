# Reproduce the nested lab

Use a disposable x86-64 VM with nested KVM. Keep experimental module loads off
the workstation. The [outer host](../evidence/phase-0/logs/host-check.log)
lacks headers for its kernel and [setup stops](../evidence/phase-0/logs/setup.log)
at its package policy. The [Ubuntu VM](../evidence/phase-0/logs/ubuntu-check.log)
has a matching kernel build tree. This adds one level between Boxd and the guest.

## Build

Check out [the measured revision](../evidence/phase-0/logs/source.log) in
`virtax/`. The inner VM uses Ubuntu 24.04.5, QEMU with KVM, host CPU, 7 vCPUs,
24 GiB RAM and a 76 GiB sparse disk. Use a private network with SSH access.
Install linux-generic-hwe-24.04, reboot and check the release with `uname -r`.
The archived scripts require 7.0.0-56-generic. Check /dev/kvm, /dev/vhost-net,
/dev/net/tun and /lib/modules/$(uname -r)/build/Module.symvers.

Run `./setup --without-go-modules` inside Ubuntu and start a new shell.
Compile against its running headers. For the recorded build, the compiler
ran on the outer host with both prepared header directories copied from
Ubuntu and VIRTAX_KERNEL_HEADERS pointing to the generic tree.

```bash
cd ~/virtax
export VIRTAX_KERNEL_HEADERS=/lib/modules/$(uname -r)/build
export CARGO_PROFILE_TEST_DEBUG=0 CARGO_BUILD_JOBS=6
cargo test --locked -p virtax-host-module --test memory --no-run --message-format=json-render-diagnostics > stock.json
CARGO_TARGET_DIR="$PWD/target/module-hooks" VIRTAX_MODULE_TEST_HOOKS=1 \
  cargo test --locked -p virtax-host-module --test memory --no-run --message-format=json-render-diagnostics > hooks.json
cargo test --locked -p virtax-vmm --release --lib --test save_cost --test carry --no-run
worker/vmm/try/guest target/mulligan-phase-0/guest
```

In each Cargo JSON file, take the memory test's executable and the host
module build script's out_dir/module/virtax_host.ko. Put them in
`~/phase0/{stock,hooks}/` as memory and virtax_host.ko. Copy the three VMM
executables to ~/phase0 as kvm-tests, save_cost and carry, and the generated
guest directory alongside them. [Reference hashes](../evidence/phase-0/logs/ubuntu-setup.log).

## Run

Use the [scripts](../evidence/phase-0/scripts) inside Ubuntu. Power off the
inner VM and checkpoint the outer VM before loading each new module build.
Boot Ubuntu and load kvm_amd and vhost_net.

1. The supplemental `bash memory.sh hooks` exercises fault injection. The
   recorded timeout left the module loaded. After the test exits, unload it
   with `sudo rmmod virtax_host` before `bash memory.sh hooks-tail`.
2. With a fresh boot and stock checkpoint, run `bash memory.sh stock`, then
   `bash vmm.sh`. Unload virtax_host before running `bash clock.sh`. This
   temporarily switches Ubuntu to TSC and restores its previous setting.
3. On a separate clean disk or checkpoint, run the single-node installer.
   Keep the release worker separate from the manual tests.

## Measure the release

On the outer host, point a private SSH alias named phase0-lab at Ubuntu.
In ~/lab/single use the Virtax 0.1.25 installer and
[the single-node template](https://github.com/boxd-sh/virtax/blob/v0.1.25/installer/single-node.example.toml).
Set version 0.1.25, the SSH alias, the actual private address in all ranges,
the outside interface and a 16 GiB file pool. Run `./virtax-install up cluster.toml --dry-run`,
then `./virtax-install up cluster.toml`. Keep .virtax-state private.

Copy rollback.ts from the scripts directory to ~/virtax/sdk/typescript/try/phase0.ts.
Copy forced.patch and measure.sh to ~/lab. Use fresh benchmark names in a
disposable cluster. The example leaves disks behind.

```bash
cd ~/virtax/sdk/typescript
bun install --frozen-lockfile
patch -o try/phase0-forced.ts try/phase0.ts < ~/lab/forced.patch
bun run check
bash ~/lab/measure.sh live > rollback-live.jsonl
bash ~/lab/measure.sh settled > rollback-settled.jsonl
bash ~/lab/measure.sh forced > rollback-forced.jsonl
```

Treat the three calls independently. See the [recorded failure and cleanup](../evidence/phase-0/README.md).

## Build the counter guest

Use a disposable overlay on a **powered-off** Ubuntu lab disk. Keep the
base disk offline while its overlay runs. Disable the release services
inside the overlay, reboot, and check for an automatically loaded DKMS
module. Remove that module only after all workers stop. The test uses
the [stock module from the pinned build](../evidence/phase-0/logs/ubuntu-setup.log).
Keep put-away off and give the test exclusive access to the module.

Copy [the counter](../evidence/phase-1/scripts/counter.c),
[the image builder](../evidence/phase-1/scripts/root.sh) and
[the preparation script](../evidence/phase-1/scripts/prepare.sh) to a new
`~/phase1` directory in the overlay. Take the kernel from the installed
[0.1.25 guest bundle](../evidence/phase-0/logs/install.log). Keep the stock
clock test and module under `~/phase0` as above. Power off, checkpoint the
outer host, then boot the overlay and run inside Ubuntu with KVM available.

```bash
cd ~/phase1
cp /usr/share/virtax/guest/bzImage vmlinuz
bash root.sh
bash prepare.sh
```

The [image build](../evidence/phase-1/logs/root.log) puts a static init in
a fresh ext4 filesystem. Its UUID varies per build. The child checks that
root is read-only, keeps a 64 MiB file in tmpfs and reports its PID,
count, checksum and monotonic time over serial. Send `w` to increment the
count and change every word, `r` to recheck it, or `s` to time a one-second
sleep and check again.

The [clock preflight](../evidence/phase-1/logs/prepare.log) selects TSC in
Ubuntu and runs the stock KVM clock test before loading the module. A
`LACKING` result stops the script. Keep TSC selected for the entire run.
When the test process exits, unload the module with `sudo rmmod virtax_host`
and restore Ubuntu's previous clocksource (kvm-clock on this machine).

## Run the rewind test

Build the tests from [the rewind checkout](https://github.com/hicksonhaziel/virtax/tree/2072fe5831fdff80d1d40b5da2e0d74bb1e814ba).
Use the compiler environment above. Install erofs-utils for the library
tests and qemu-storage-daemon for the disk export. Run in the source root.

```bash
cargo fmt -p virtax-vmm --check
cargo clippy --locked --tests -p virtax-vmm -- -D warnings
cargo test --locked -p virtax-vmm --lib
cargo test --locked -p virtax-vmm
cargo test --locked --release -p virtax-vmm --no-run \
  --message-format=json-render-diagnostics --test rewind_lab --test carry > lab.json
jq -r 'select(.executable != null) | [.target.name,.executable] | @tsv' lab.json
```

Copy those two test executables into `~/phase1` in the overlay, named
`rewind_lab` and `carry`. Copy [run.sh](../evidence/phase-1/scripts/run.sh)
there too. Use a fresh root image for each independent reproduction and
keep it unchanged across cases. Run one process at a time inside Ubuntu.

```bash
cd ~/phase1
bash run.sh memory the_counter
bash run.sh release release_walks
bash run.sh gate the_same
bash run.sh release-error the_same
bash run.sh tlb the_same
```

For each of `page`, `register`, `wall`, `still` and `offset`, run
`bash run.sh CASE the_same` separately. Each intentionally fails the Rust
test. Check the refusal and round in the [results](../evidence/phase-1/README.md).
Capture stdout and stderr for each case in `logs/CASE.log` in a separate
copy of the evidence directory. Run `python3 scripts/check.py` there.
The script requires the same binaries and boot inputs for all cases.

The existing carry suite uses the separate Ubuntu try guest. Run it after
the rewind cases. It has a writable disk and a temporary tap interface.

```bash
cd ~/phase0
sudo env VIRTAX_TRY_KERNEL="$PWD/guest/vmlinuz" VIRTAX_TRY_ROOT="$PWD/guest/root.ext4" \
  VIRTAX_TRY_MODULE=1 timeout 180 ../phase1/carry --ignored --nocapture --test-threads=1
```

## Run under load

For the [wider interruption window and console checks](../evidence/phase-2/closing/README.md#reproduce),
use the revision and scripts linked there with the same build commands
below. The earlier short-delay experiment uses its own launcher and image.
Both regression runs use the separate guest from the original KVM suite.
The current regression launcher also needs [host.sh](../evidence/phase-2/closing/scripts/host.sh)
in `~/phase2`.

Keep the stock module and the TSC preflight from the counter lab. The
[preflight log](../evidence/phase-2/logs/preflight.log) identifies the module
and release guest kernel. Keep the counter image in `~/phase1`. Build from
[ec9ddf2d3](https://github.com/hicksonhaziel/virtax/tree/ec9ddf2d33091091e7a2fd5250215bfc45930406)
with the same headers and tools as above. Test builds enable the rewind
feature. For a standalone VMM use `--features rewind` at build time.

```bash
cd ~/virtax
export CARGO_PROFILE_TEST_DEBUG=0 CARGO_BUILD_JOBS=6
cargo test --locked -p virtax-vmm --no-run --lib --test rewind_lab --test carry --test save_cost
```

Copy the four printed executables to `~/phase2/` inside Ubuntu. Drop the
hash suffixes and name the library test `virtax_vmm`. Copy
[load.c](../evidence/phase-2/scripts/load.c),
[root.sh](../evidence/phase-2/scripts/root.sh) and
[run.sh](../evidence/phase-2/scripts/run.sh) there. With a static BusyBox
and static libc installed, run the following in that directory.

```bash
file /usr/bin/busybox
bash root.sh
bash run.sh short
bash run.sh load
```

The [image build](../evidence/phase-2/logs/root.log) uses a fresh ext4
filesystem. Its UUID and creation time vary. Keep one image across all
cases. The guest mounts it read-only, exchanges messages over two local
sockets, verifies direct reads and exercises a timer and fork. The only
commands it accepts come from the harness. Run one case at a time.

## Compare the two KVM hosts

Build [first.c](../evidence/phase-2/scripts/first.c) once on the outer VM.
Run the same executable there and inside Ubuntu, with access to /dev/kvm.
It uses anonymous memory without the Virtax module or a guest kernel.

```bash
cc -std=c11 -static -Wall -Wextra -Werror -O2 first.c -o first
uname -r
sha256sum first
timeout 45 ./first
```

## Exercise a writable root

Use the [disk revision and evidence](../evidence/phase-3/README.md).
Build the four executables as in [the load lab](#run-under-load) and
copy them to the same paths. Keep the stock module, kernel and
`~/phase2/host.sh`. On the outer build machine run the independent
model, the reader cases and the volume socket check.

```bash
cargo test --locked -p virtax-storage --lib vhost::scratch:: -- --nocapture --test-threads=1
cargo test --locked -p virtax-vmm --test rewind_lab reader::
cargo test --locked -p virtax-vmm --lib storage_confirms
```

Copy [these scripts](../evidence/phase-3/scripts/) to `~/phase3` in the
isolated Ubuntu VM. Build once with `bash root.sh` as UID 1000, with
static BusyBox, static libc, e2fsprogs, timezone data and Ubuntu 24.04
PostgreSQL 16 packages available. The script creates a new regular file
without mounting it. Keep it unchanged across cases.

Before the Virtax cases, copy the image, `~/phase1/vmlinuz` and
`dry-run.py` to a directory on the outer QEMU host. Check both hashes
against the build output and use a new QEMU snapshot per sequence.

```bash
set -e
sha256sum vmlinuz template.ext4
for step in i vi vd vm vf vku live-i live-vi live-vku; do
    python3 dry-run.py vmlinuz template.ext4 "$step"
done
sha256sum template.ext4
```

After all sequences answer, run the TSC preflight in Ubuntu, then
the [cases in order](../evidence/phase-3/README.md#checks) from
`~/phase3`. Each case creates a new backing file. The guest initializer
is PID 1 **only inside the disposable guest**. It checks the marker,
boot arguments, root device, label and size before accepting orders.
Never give it a real disk. Keep the original backing file intact.
The unfrozen case replays only the journal on a separate copy before
the read-only filesystem check. If only the global totals are stale,
the checker refreshes them on that copy and requires a clean second scan.

## Run jobs from the guest

Follow the [notebook checks](../evidence/phase-4/README.md#reproduce)
with the same stock module, kernel and TSC preflight. Start with the
process test and plain QEMU. The ordinary disk control needs the database
template above. The notebook guest uses a separate image containing
only the static agent. Keep both templates unchanged.

## Measure retained pages

Use the [recorded revisions](../evidence/phase-5/README.md#reproduce).
Run the [local process tests](notebook.md#run-without-a-vm) first, then
repeat the static musl build at the revision with the paired guest.
Use the [image script](../evidence/phase-4/scripts/image.sh) with the
new static binaries and a copy of the release kernel as `vmlinuz`.
In the same directory run the [plain QEMU checks](../evidence/phase-5/scripts/dry.py).

```bash
bash image.sh
python3 dry.py
```

The two-processor TCG controls run here with QEMU
[11.1.4](../evidence/phase-5/logs/paired.log) and again on the outer VM
with [8.2.2](../evidence/phase-5/logs/dry.log). Preserve the latter
image unchanged for all the nested runs. Build the optimized tests on
the outer VM with the [same headers](#run-under-load) and Cargo cache.

```bash
cd ~/virtax
cargo test --release --locked --offline -p virtax-vmm --no-run \
  --lib --test rewind_lab --message-format=json-render-diagnostics > lab.json
for name in virtax_vmm rewind_lab; do
  cp "$(jq -r --arg n "$name" 'select(.target.name==$n and .executable!=null) | .executable' lab.json)" "$name"
done
./virtax_vmm 'vm::rewind::hot::tests::' --nocapture --test-threads=1
./virtax_vmm 'vm::notebook::tests::' --nocapture --test-threads=1
./rewind_lab 'reader::tests::' --nocapture --test-threads=1
```

In Ubuntu use the stock module, TSC preflight and warning checks
from [the load lab](#run-under-load). Keep its `~/phase2/host.sh`,
`load.ext4`, `framed.ext4`, the [database template](#exercise-a-writable-root)
and `~/phase1/vmlinuz`. Put both test binaries, `mulligan-host`,
`notebook.ext4`, [run.sh](../evidence/phase-5/scripts/run.sh) and
[root_check.py](../evidence/phase-3/scripts/root_check.py) in
`~/phase5`. This lab requires an isolated host with an empty module.
Run the [cases](../evidence/phase-5/README.md#reproduce) one at a time.
Every writable image lives in its own temporary directory. Keep the
original and the resulting copies separate. For the later VMM build,
repeat the build steps and use a sibling directory `~/phase5-default`.
The launcher uses its own directory. Reuse the guest image unchanged.
