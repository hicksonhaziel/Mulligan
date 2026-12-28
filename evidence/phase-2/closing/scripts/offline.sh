#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
here=$PWD
reader=worker/vmm/tests/support/reader.rs
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python3 test_check.py
for file in *.sh ../../scripts/regress.sh; do bash -n "$file"; done
cp ../../scripts/load.c load.patch "$tmp/"
(cd "$tmp"; patch -o framed.c load.c < load.patch; cc -std=c11 -Wall -Wextra -Werror -O2 -fsyntax-only framed.c; sha256sum framed.c)
cd ../../../../virtax
line=$(sed -n '1825p' "$here/../logs/trial-wide.log")
test -n "$line"
grep -F "const REAL: &str = \"$line\";" "$reader"
rustc --version
rustc --edition 2024 --test "$reader" -o "$tmp/reader"
"$tmp/reader" --test-threads=1
