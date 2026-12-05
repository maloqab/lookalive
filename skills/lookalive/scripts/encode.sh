#!/bin/sh
# Turn build.py's PNGs into the files the page loads.   sh encode.sh <build dir> <public dir>
#
# "exact" keeps the colour under transparent pixels, and sharp YUV keeps dark hair from picking up the
# skin tone next to it. Without the two of them a pale line shows around the hair when the head moves.
# The motion fields are data, not colour: grey, and never resized.
set -e
src="$1"; dst="$2"
[ -n "$src" ] && [ -n "$dst" ] || { echo "usage: sh encode.sh <build dir> <public dir>"; exit 2; }
command -v magick >/dev/null || { echo "ImageMagick (magick) is needed: brew install imagemagick"; exit 1; }
mkdir -p "$dst"
alpha="-define webp:alpha-quality=100 -define webp:use-sharp-yuv=1 -define webp:exact=true -define webp:method=6"
magick "$src/still.png" -quality 90 $alpha "$dst/still.webp"
magick "$src/still.png" -resize 50% -quality 88 $alpha "$dst/still-sm.webp"
for name in head head-sm lids lids-sm; do magick "$src/$name.png" -quality 84 $alpha "$dst/$name.webp"; done
magick "$src/flow.png" -quality 88 -define webp:method=6 "$dst/flow.webp"
[ -f "$src/avatar.png" ] && magick "$src/avatar.png" -quality 86 -define webp:method=6 "$dst/avatar.webp"
cp "$src/rig.json" "$dst/rig.json"
ls -la "$dst" | awk 'NR>1 && $9 !~ /^\.+$/ {printf "%8.0f kB  %s\n", $5/1024, $9}'
