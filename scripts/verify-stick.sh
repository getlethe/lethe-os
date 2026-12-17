#!/bin/sh
# Has the system on a stick been changed since it was flashed? Run on a computer you trust:
#   sudo scripts/verify-stick.sh /dev/diskN        (the ISO it was flashed from must be here)
set -eu
disk="${1:?usage: sudo scripts/verify-stick.sh /dev/diskN}"
iso="${2:-$(cd "$(dirname "$0")/.." && pwd)/lethe-amd64.iso}"
[ -f "$iso" ] || { echo "no such image: $iso" >&2; exit 1; }
[ -e "$disk" ] || { echo "no such disk: $disk" >&2; exit 1; }
raw=$disk
case "$disk" in /dev/disk*) raw="/dev/r${disk#/dev/}"; diskutil unmountDisk force "$disk" >/dev/null ;; esac
size=$(($(wc -c < "$iso")))
# Mnemosyne adds one entry to the partition table (bytes 478-493). Everything else must match.
mask() { perl -e 'read STDIN,$h,512; substr($h,478,16)="\0"x16; print $h; print $b while read STDIN,$b,1<<20'; }
want=$(mask < "$iso" | shasum -a 256)
got=$(dd if="$raw" bs=1048576 count=$(((size + 1048575) / 1048576)) 2>/dev/null | head -c "$size" | mask | shasum -a 256)
if [ "$want" = "$got" ]; then
	echo "The system on $disk matches $iso."
else
	echo "CHANGED: $disk does not match $iso. Do not boot it; flash it again." >&2
	exit 1
fi
