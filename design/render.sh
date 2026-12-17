#!/bin/sh
# Draw the drafts here, rasterize them in the build VM.
set -eu
cd "$(dirname "$0")"
python3 wallpapers.py
COPYFILE_DISABLE=1 tar --no-xattrs -cf - out/*.svg | ../scripts/vm.sh ssh '
	rm -rf /root/design && mkdir /root/design && cd /root/design && tar -xf - &&
	{ command -v rsvg-convert >/dev/null || DEBIAN_FRONTEND=noninteractive apt-get install -y -q librsvg2-bin >/dev/null; } &&
	for f in out/*.svg; do rsvg-convert "$f" -o "${f%.svg}.png"; done && tar -cf - out/*.png' | tar -xf -
