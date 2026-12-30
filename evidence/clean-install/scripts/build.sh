#!/bin/bash
# each step of docs/install.md section 1, in a fresh login shell, as written
L=~/lab/ci/logs
step() { # name, dir, command
  local t0=$(date +%s)
  echo "\$ $3" >"$L/$1.log"
  docker exec -u u -w "$2" ci bash -lc "$3" >>"$L/$1.log" 2>&1; local rc=$?
  echo "$1 rc=$rc $(( $(date +%s)-t0 ))s" | tee -a "$L/steps.txt"
  return $rc
}
case $1 in
all)
step 01-clone /home/u 'git clone -b main /logs/m.bundle mulligan
git clone --branch mulligan https://github.com/hicksonhaziel/virtax mulligan/virtax
cd mulligan && git log --oneline -1 && git -C virtax log --oneline -1' &&
step 02-setup /home/u/mulligan/virtax './setup --without-go-modules' &&
step 03-gomod /home/u/mulligan/virtax '(cd worker/images && go mod download)' &&
step 04-worker /home/u/mulligan/virtax 'cargo build --locked --release -p virtax-worker' &&
step 05-vmm /home/u/mulligan/virtax 'cargo build --locked --release -p virtax-vmm --features rewind \
  --bin virtax-vmm --example rewind' &&
step 06-target /home/u/mulligan 'rustup target add x86_64-unknown-linux-musl' &&
step 07-static /home/u/mulligan 'cargo build --locked --release --target x86_64-unknown-linux-musl' &&
step 08-collect /home/u/mulligan 'mkdir -p out
cp virtax/target/release/{virtax-vmm,virtax-worker,examples/rewind} out/ &&
cp target/x86_64-unknown-linux-musl/release/mulligan-{host,agent} out/ &&
cp install/worker.sh evidence/phase-6/scripts/quiet.sh out/ && ls -l out && sha256sum out/*'
echo "end $(date)" >>"$L/steps.txt";;
*) step "$1" "$2" "$3";;
esac
