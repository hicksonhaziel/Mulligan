#!/bin/bash
# Build with the release profile in the checked-out fork. No running worker.
set -euo pipefail
(
    cd virtax
    (cd worker/images && go mod download)
    cargo build --locked --release -p virtax-worker
    cargo build --locked --release -p virtax-vmm --features rewind \
        --bin virtax-vmm --example rewind
)
rustup target add x86_64-unknown-linux-musl
cargo build --locked --release --target x86_64-unknown-linux-musl
mkdir out
cp virtax/target/release/{virtax-vmm,virtax-worker,examples/rewind} out/
cp target/x86_64-unknown-linux-musl/release/mulligan-{host,agent} out/
cp virtax/installer/single-node.example.toml out/
(cd out && sha256sum ./* >../programs.sha256)
tar czf programs.tar.gz -C out .
