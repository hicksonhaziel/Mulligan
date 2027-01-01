#!/usr/bin/env bash
# A copy of the page for any plain web server. It opens even when the machines
# are off, and then shows recordings and says so.
#
#     demo/static.sh OUT [SERVER]
#
# SERVER is where the machines are. Without it the copy only has recordings.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=${1:?give a folder to write to}
server=${2:-}

mkdir -p "$out"
cp -R "$here/page/." "$out"
cp "$here/shop/changes.json" "$out"
cp "$here/page/recorded/files.json" "$out"
if [[ -z $server ]]; then
    # Use the same labels the controls will restore after a recording.
    # They must already be visible while the modules are still loading.
    sed -E '
        s|<meta charset="utf-8">|&\n  <meta name="recordings" content="only">|
        s|data-phase="ready"|data-phase="off"|
        s|(data-recorded="([^"]+)">)[^<]*<|\1\2<|g
    ' "$here/page/index.html" >"$out/index.html"
else
    sed "s|<meta charset=\"utf-8\">|&\n  <meta name=\"live\" content=\"$server\">|" \
        "$here/page/index.html" >"$out/index.html"
fi
