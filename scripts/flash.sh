#!/bin/sh
# Write an ISO to a USB stick on macOS and read it back.  sudo scripts/flash.sh /dev/diskN
set -eu
disk="${1:?usage: sudo scripts/flash.sh /dev/diskN   (see: diskutil list external physical)}"
iso="${2:-$(cd "$(dirname "$0")/.." && pwd)/lethe-amd64.iso}"
[ "$(id -u)" = 0 ] || { echo "run with sudo" >&2; exit 1; }
[ -f "$iso" ] || { echo "no such image: $iso" >&2; exit 1; }
echo "$disk" | grep -qE '^/dev/disk[0-9]+$' || { echo "give a whole disk, such as /dev/disk4" >&2; exit 1; }
diskutil list external physical | grep -q "^$disk " || { echo "$disk is not an external disk, refusing" >&2; exit 1; }
diskutil info "$disk" | grep -E "Media Name|Disk Size"
# The flasher window asks its own question.
root="$(cd "$(dirname "$0")/.." && pwd)"
# Is this the image that was built? And, if you made a release key, did you sign it?
if [ -f "$iso.sha256" ]; then
	[ "$(cut -d' ' -f1 < "$iso.sha256")" = "$(shasum -a 256 < "$iso" | cut -d' ' -f1)" ] ||
		{ echo "$iso does not match its recorded checksum, refusing" >&2; exit 1; }
else
	echo "warning: no $iso.sha256, cannot tell whether this is the image you built" >&2
fi
if [ -f "$root/release.pub" ]; then
	signer=$(mktemp)
	printf 'lethe %s\n' "$(cat "$root/release.pub")" > "$signer"
	ssh-keygen -Y verify -f "$signer" -I lethe -n lethe-iso -s "$iso.sig" < "$iso" ||
		{ echo "signature check failed (scripts/sign.sh signs an image), refusing" >&2; rm -f "$signer"; exit 1; }
	rm -f "$signer"
fi
if [ "${LETHE_CONFIRMED:-}" != "$disk" ]; then
	printf 'This ERASES %s. Type yes to go on: ' "$disk"
	read -r answer
	[ "$answer" = yes ] || exit 1
fi
raw="/dev/r${disk#/dev/}"
size=$(stat -f %z "$iso")
diskutil unmountDisk force "$disk" >/dev/null
echo "writing..."
dd if="$iso" of="$raw" bs=4m status=progress
sync
diskutil unmountDisk force "$disk" >/dev/null
echo "verifying..."
want=$(shasum -a 256 < "$iso")
got=$(dd if="$raw" bs=4m count=$(((size + 4194303) / 4194304)) status=progress | head -c "$size" | shasum -a 256)
[ "$want" = "$got" ] || { echo "VERIFY FAILED: do not use this stick" >&2; exit 1; }
diskutil eject "$disk" >/dev/null
echo "Done and verified. You can unplug the stick."
