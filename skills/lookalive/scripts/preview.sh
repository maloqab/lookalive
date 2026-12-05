#!/bin/sh
# Put a built character on the bare demo page, to look at before it goes into a real site.
#
#   sh preview.sh <build dir> <site dir> [port]
#
# Encodes the build into <site dir>/assets and copies the page and its three modules beside it. It does
# not start a server: it prints the command for one (port 8000 unless another is given).
set -e
src="$1"; site="$2"; port="${3:-8000}"
[ -n "$src" ] && [ -n "$site" ] || { echo "usage: sh preview.sh <build dir> <site dir> [port]"; exit 2; }
here="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$site"
cp "$here/../web/face.js" "$here/../web/mind.js" "$here/../web/character.js" "$here/../web/demo.html" "$site/"
sh "$here/encode.sh" "$src" "$site/assets"
echo "Serve it, as a background command:   python3 -m http.server $port --directory $site"
echo "Then open or check:                  http://localhost:$port/demo.html"
